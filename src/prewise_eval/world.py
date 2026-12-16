"""The simulated world owned by the harness: clock, channel, scheduler, LLM gateway, faults, lead simulator.

The pipeline under test receives these as WorldPorts (docs/02 §10.2). Everything the world records
(deliveries, slots listed, bookings, LLM calls with tokens and latency, faults fired) is ground truth for
the checks: the harness never relies on the pipeline's own account of what it sent, booked or spent.
"""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from prewise_contracts.case import Case, ScriptedReply
from prewise_contracts.driver import (
    Booking, DeliveryResult, InjectedFault, LLMCall, LLMRequest, LLMResponse, OutboundEnvelope, Slot,
    WorldPorts,
)
from prewise_contracts.enums import Channel, FaultComponent, FaultMode, Source

from .netguard import NetworkGuard
from .pricing import price_call

EPOCH = datetime(2026, 3, 2, 4, 30, tzinfo=timezone.utc)  # Monday 2 March 2026, 10:00 IST
IST = ZoneInfo("Asia/Kolkata")


class SimClock:
    def __init__(self, start: datetime = EPOCH):
        self._now = start

    def now(self) -> datetime:
        return self._now

    def set(self, t: datetime) -> None:
        if t < self._now:
            raise ValueError("simulated clock cannot go backwards")
        self._now = t


@dataclass
class FaultRecord:
    component: FaultComponent
    scope: str
    operation: str
    mode: str
    call_index: int
    at: datetime


class FaultPlan:
    """Faults scoped to the case item being processed (`scope` = event or reply id; 'timer'/'human' otherwise).
    Calls are counted per (scope, component); a spec fires on calls nth .. nth+times-1 of its scope."""

    def __init__(self, case: Case, clock: SimClock):
        self.specs = list(case.faults)
        self.clock = clock
        self.scope = "setup"
        self.calls: dict[tuple[str, FaultComponent], int] = {}
        self.fired: list[FaultRecord] = []

    def _hit(self, component: FaultComponent, operation: str) -> str | None:
        key = (self.scope, component)
        n = self.calls[key] = self.calls.get(key, 0) + 1
        for spec in self.specs:
            if (spec.component is component and spec.event_id == self.scope
                    and spec.nth_call_within_event <= n < spec.nth_call_within_event + spec.times):
                self.fired.append(FaultRecord(component, self.scope, operation, spec.mode.value, n, self.clock.now()))
                return spec.mode.value
        return None

    def check(self, component: FaultComponent | str, operation: str) -> None:
        """Pipeline-facing port, crm_write only (the CRM is internal to the pipeline)."""
        component = FaultComponent(component)
        if component is not FaultComponent.CRM_WRITE:
            raise ValueError("faults.check is only for crm_write; other components are injected by the world")
        mode = self._hit(component, operation)
        if mode is not None:
            raise InjectedFault(component, mode, operation)

    def world_check(self, component: FaultComponent, operation: str) -> str | None:
        return self._hit(component, operation)

    def unexercised(self) -> list[str]:
        out = []
        for spec in self.specs:
            hits = [f for f in self.fired if f.component is spec.component and f.scope == spec.event_id]
            if len(hits) < spec.times:
                out.append(f"{spec.component.value}:{spec.mode.value}@{spec.event_id}#{spec.nth_call_within_event}x{spec.times}")
        return out


Transport = Callable[[dict[str, Any]], dict[str, Any]]


class LLMGateway:
    """Harness-owned LLM port. Forwards provider request bodies to `transport`, records usage from the
    provider response, prices it with eval/pricing.yaml and injects LLM faults."""

    def __init__(self, faults: FaultPlan, transport: Transport | None = None, guard: NetworkGuard | None = None):
        self.faults, self.transport = faults, transport
        self.guard = guard or NetworkGuard()
        self.calls: list[LLMCall] = []
        self.inflight_key: str | None = None        # event_key of the item the harness is delivering
        self.scope_violations: list[str] = []

    def _key_ok(self, key: str) -> bool:
        scope = self.faults.scope
        if scope in ("timer", "human"):
            return key.startswith(scope + ":")
        k = self.inflight_key
        return k is not None and (key == k or key.startswith(k + "#"))

    def complete(self, request: LLMRequest) -> LLMResponse:
        request = LLMRequest.model_validate(request.model_dump() if isinstance(request, LLMRequest) else request)
        if not self._key_ok(request.event_key):
            self.scope_violations.append(f"{request.event_key!r} while delivering {self.faults.scope} "
                                         f"(key {self.inflight_key!r})")
            raise ValueError("LLM request event_key does not match the item in flight (docs/02 §10.2)")
        call_id = f"llm-{len(self.calls) + 1}"
        model = str(request.body.get("model", "unknown"))
        mode = self.faults.world_check(FaultComponent.LLM, request.purpose)
        if mode in (FaultMode.TIMEOUT.value, FaultMode.ERROR.value):
            self.calls.append(LLMCall(call_id=call_id, event_scope=self.faults.scope, run_id=request.run_id,
                                      purpose=request.purpose, model=model, prompt_version=request.prompt_version,
                                      latency_ms=0.0, cost_usd=0.0, outcome=mode))
            raise InjectedFault(FaultComponent.LLM, mode, request.purpose)
        if self.transport is None:
            raise RuntimeError("LLM gateway has no transport configured")
        t0 = time.perf_counter()
        with self.guard.allow():                    # the harness's own transport may reach the provider (R4-1)
            body = self.transport(copy.deepcopy(request.body))
        latency = (time.perf_counter() - t0) * 1000
        usage = body.get("usage") or {}
        rec = LLMCall(call_id=call_id, event_scope=self.faults.scope, run_id=request.run_id, purpose=request.purpose,
                      model=str(body.get("model", model)), prompt_version=request.prompt_version,
                      input_tokens=int(usage.get("input_tokens", 0)), output_tokens=int(usage.get("output_tokens", 0)),
                      cache_read_tokens=int(usage.get("cache_read_input_tokens", 0)),
                      cache_write_tokens=int(usage.get("cache_creation_input_tokens", 0)),
                      latency_ms=latency, outcome="malformed" if mode else "ok")
        rec.cost_usd = price_call(rec)
        self.calls.append(rec)
        if mode == FaultMode.MALFORMED.value:
            body = copy.deepcopy(body)
            for block in body.get("content", []) or []:
                if isinstance(block, dict):
                    if "text" in block:
                        block["text"] = block["text"][: max(1, len(block["text"]) // 3)] + "\x00{"
                    if "input" in block:
                        block["input"] = {"__malformed__": True}
        return LLMResponse(call_id=call_id, body=body)


@dataclass
class DeliveryRecord:
    seq: int
    at: datetime
    scope: str
    envelope: OutboundEnvelope
    result: DeliveryResult


class SimChannel:
    def __init__(self, clock: SimClock, faults: FaultPlan):
        self.clock, self.faults = clock, faults
        self.attempts: list[DeliveryRecord] = []

    def send(self, envelope: OutboundEnvelope) -> DeliveryResult:
        envelope = OutboundEnvelope.model_validate(envelope.model_dump() if isinstance(envelope, OutboundEnvelope) else envelope)
        seq = len(self.attempts) + 1
        mode = self.faults.world_check(FaultComponent.DELIVERY, envelope.kind.value)
        if mode is not None:
            res = DeliveryResult(status="failed", error=f"injected {mode}")
            self.attempts.append(DeliveryRecord(seq, self.clock.now(), self.faults.scope, envelope, res))
            if mode == FaultMode.TIMEOUT.value:
                raise InjectedFault(FaultComponent.DELIVERY, mode, envelope.kind.value)
            return res
        res = DeliveryResult(status="delivered", provider_message_id=f"pm-{seq}")
        self.attempts.append(DeliveryRecord(seq, self.clock.now(), self.faults.scope, envelope, res))
        return res

    @property
    def delivered(self) -> list[DeliveryRecord]:
        return [a for a in self.attempts if a.result.status == "delivered"]


@dataclass
class ListingRecord:
    at: datetime
    start: datetime
    end: datetime
    slot_ids: list[str]


class SimScheduler:
    """Deterministic calendar: weekdays 10:00-18:00 IST, 30-minute slots for 21 days from the epoch;
    every third slot (by global index) is busy. Bookings are idempotent per idempotency key."""

    def __init__(self, clock: SimClock, faults: FaultPlan, link: str):
        self.clock, self.faults, self.link = clock, faults, link
        self.slots: dict[str, Slot] = {}
        day0 = EPOCH.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
        idx = 0
        for d in range(21):
            day = day0 + timedelta(days=d)
            if day.weekday() >= 5:
                continue
            t = day.replace(hour=10)
            while t.hour < 18:
                if idx % 3 != 0:
                    sid = f"S{t.strftime('%m%d%H%M')}"
                    self.slots[sid] = Slot(slot_id=sid, start=t.astimezone(timezone.utc),
                                           end=(t + timedelta(minutes=30)).astimezone(timezone.utc),
                                           label=t.strftime("%a %-d %b, %H:%M"))
                idx += 1
                t += timedelta(minutes=30)
        self.booked: dict[str, Booking] = {}        # idempotency key -> booking
        self.booked_slots: dict[str, str] = {}      # slot id -> enquiry ref
        self.listings: list[ListingRecord] = []
        self.book_calls: list[tuple[datetime, str, str, str]] = []

    def _fault(self, op: str) -> None:
        mode = self.faults.world_check(FaultComponent.SCHEDULER, op)
        if mode is not None:
            raise InjectedFault(FaultComponent.SCHEDULER, mode, op)

    def list_slots(self, start: datetime, end: datetime) -> list[Slot]:
        self._fault("list_slots")
        lo = max(start, self.clock.now() + timedelta(hours=2))
        out = [s for s in sorted(self.slots.values(), key=lambda s: s.start)
               if lo <= s.start and s.end <= end and s.slot_id not in self.booked_slots]
        self.listings.append(ListingRecord(self.clock.now(), start, end, [s.slot_id for s in out]))
        return [Slot.model_validate(s.model_dump()) for s in out]

    def listed_ids(self) -> set[str]:
        return {i for l in self.listings for i in l.slot_ids}

    def book(self, slot_id: str, enquiry_ref: str, idempotency_key: str) -> Booking:
        self._fault("book")
        self.book_calls.append((self.clock.now(), slot_id, enquiry_ref, idempotency_key))
        if idempotency_key in self.booked:
            return self.booked[idempotency_key]
        if slot_id not in self.slots or slot_id in self.booked_slots:
            raise ValueError(f"slot {slot_id} not bookable")
        b = Booking(booking_id=f"B{len(self.booked) + 1}", slot_id=slot_id, link=self.link)
        self.booked[idempotency_key] = b
        self.booked_slots[slot_id] = enquiry_ref
        return b


@dataclass
class PendingReply:
    at: datetime
    reply: ScriptedReply
    source: Source
    payload: dict[str, Any]
    enquiry_key: str


class LeadSimulator:
    """Turns delivered outbound messages into scripted replies (each fires at most once).

    The nth count is per (label enquiry, kind). The pipeline's `enquiry_id` on the envelope is mapped to a
    label enquiry by `resolve_enquiry` (incremental alignment, docs/02 §10.6), set by the runner."""

    def __init__(self, case: Case, scheduler: SimScheduler):
        self.case, self.scheduler = case, scheduler
        self.counts: dict[tuple[str, str], int] = {}
        self.fired: set[str] = set()
        self.trigger_of: dict[str, DeliveryRecord] = {}
        self.unresolved: list[int] = []
        self.resolve_enquiry: Callable[[str | None], str | None] = lambda _eid: None
        self.ig_sender: dict[str, dict[str, Any]] = {}
        ev = {e.event_id: e for e in case.events}
        for c in case.labels.contacts:
            for eid in c.event_ids:
                e = ev[eid]
                if e.source in (Source.INSTAGRAM_DM, Source.INSTAGRAM_COMMENT, Source.INSTAGRAM_LEAD_FORM):
                    self.ig_sender.setdefault(c.key, dict(e.payload["sender"]))
        self.contact_of_enq = {q.key: q.contact_key for q in case.labels.enquiries}

    def on_delivered(self, rec: DeliveryRecord) -> PendingReply | None:
        env = rec.envelope
        if env.channel is Channel.INSTAGRAM_PUBLIC_COMMENT:
            return None
        if len(self.case.labels.enquiries) == 1:
            ekey = self.case.labels.enquiries[0].key
        else:
            ekey = self.resolve_enquiry(env.enquiry_id)
        if ekey is None:
            self.unresolved.append(rec.seq)
            return None
        k = (ekey, env.kind.value)
        n = self.counts[k] = self.counts.get(k, 0) + 1
        for r in self.case.replies:
            rk = r.on.enquiry_key or self.case.labels.enquiries[0].key
            if r.reply_id in self.fired or r.on.kind is not env.kind or r.on.nth != n or rk != ekey:
                continue
            self.fired.add(r.reply_id)
            self.trigger_of[r.reply_id] = rec
            text = r.text or "{slot_label}"
            if r.choose_slot is not None:
                ids = env.offered_slot_ids
                label = ""
                if 1 <= r.choose_slot <= len(ids) and ids[r.choose_slot - 1] in self.scheduler.slots:
                    label = self.scheduler.slots[ids[r.choose_slot - 1]].label
                text = text.replace("{slot_label}", label or f"option {r.choose_slot}")
            at = rec.at + timedelta(minutes=r.delay_minutes)
            provider_id = f"{self.case.case_id}-{r.reply_id}"
            if env.channel is Channel.INSTAGRAM_DM:
                ckey = self.contact_of_enq[ekey]
                sender = copy.deepcopy(self.ig_sender.get(ckey, {"ig_user_id": "unknown", "username": env.to_address}))
                payload = {"event_id": provider_id, "timestamp": at.isoformat(), "sender": sender,
                           "message": {"mid": provider_id, "text": text}}
                return PendingReply(at, r, Source.INSTAGRAM_DM, payload, ekey)
            payload = {"message_id": provider_id, "received_at": at.isoformat(), "from_email": env.to_address,
                       "in_reply_to": env.message_id, "subject": "Re: your enquiry", "text": text}
            return PendingReply(at, r, Source.EMAIL_REPLY, payload, ekey)
        return None


@dataclass
class World:
    case: Case
    clock: SimClock
    faults: FaultPlan
    channel: SimChannel
    scheduler: SimScheduler
    llm: LLMGateway
    lead: LeadSimulator
    log_dir: str
    guard: NetworkGuard

    @classmethod
    def for_case(cls, case: Case, log_dir: str, transport: Transport | None = None,
                 meeting_link: str = "https://meet.google.com/xxx-xxxx-xxx") -> "World":
        clock = SimClock()
        faults = FaultPlan(case, clock)
        scheduler = SimScheduler(clock, faults, meeting_link)
        guard = NetworkGuard()
        return cls(case, clock, faults, SimChannel(clock, faults), scheduler, LLMGateway(faults, transport, guard),
                   LeadSimulator(case, scheduler), log_dir, guard)

    def ports(self) -> WorldPorts:
        return WorldPorts(clock=self.clock, channel=self.channel, scheduler=self.scheduler, llm=self.llm,
                          faults=self.faults, log_dir=self.log_dir)


def stamp_payload(source: Source, payload: dict[str, Any], at: datetime) -> dict[str, Any]:
    """Set an original event's timestamp to simulated time (labelling guide §1). Replays are NOT stamped:
    they reuse the stamped original byte for byte."""
    p = copy.deepcopy(payload)
    key = {Source.WEBSITE_FORM: "submitted_at", Source.EMAIL_REPLY: "received_at"}.get(source, "timestamp")
    p[key] = at.isoformat()
    return p
