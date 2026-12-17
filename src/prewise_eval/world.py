"""The simulated world owned by the harness: clock, channel, scheduler, LLM gateway, faults, lead simulator.

The pipeline under test receives WorldPorts (docs/02 §10.2) made of narrow facades (`make_ports`): each port
object exposes only its protocol methods (`now`, `send`, `list_slots`, `book`, `complete`, `check`) and holds no
attribute through which the record lists, the transport, the fault plan or the run guard can be reached. The
records themselves are append-only `Ledger`s of frozen records, and everything handed across the boundary
(envelopes, results, bookings, slots, LLM responses) is a copy. Everything the world records (deliveries, slots
listed, bookings, LLM calls with tokens and latency, faults fired) is ground truth for the checks: the harness
never relies on the pipeline's own account of what it sent, booked or spent.

Residual risk: the pipeline runs in the harness's process, so a pipeline that walks closures, frames or the
garbage collector can still reach these objects (see netguard.py; scripts/guards.py bans those names in
production code, and the runtime guard blocks the audited routes).
"""
from __future__ import annotations

import copy
import os
import sys
import time
from collections.abc import Generator
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Generic, Iterator, TypeVar
from zoneinfo import ZoneInfo

from prewise_contracts.case import Case, ScriptedReply
from prewise_contracts.driver import (
    Booking, DeliveryResult, InjectedFault, LLMCall, LLMRequest, LLMResponse, OutboundEnvelope, Slot,
    WorldPorts,
)
from prewise_contracts.enums import Channel, FaultComponent, FaultMode, IdentifierType, Source
from prewise_contracts.normalise import normalise_identifier
from prewise_contracts.payloads import canonical_view

from .netguard import RunGuard
from .pricing import price_call
from .transports import CassetteMiss

EPOCH = datetime(2026, 3, 2, 4, 30, tzinfo=timezone.utc)  # Monday 2 March 2026, 10:00 IST
IST = ZoneInfo("Asia/Kolkata")
T = TypeVar("T")


_HARNESS_DIRS = tuple(os.path.realpath(d) + os.sep for d in (
    os.path.dirname(os.path.realpath(__file__)),
    os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "prewise_contracts")))


def _append_counter(append_code: Any, harness_dirs: tuple[str, ...]) -> Generator[int, Any, None]:
    """Counts a ledger's genuine appends (re-check N-4). Ledger._append sends each record here; it counts only when
    the sender is Ledger._append itself (its code object, taken when the ledger was made) called from harness code
    (the world's own methods, which the ports call). Anything else that sends (pipeline code, or a replacement
    `_append`) only reads the count. Its state lives in this generator's frame, which pipeline code cannot reach
    (frame access is blocked), so the runner's witness compares the ledger's length with this count and reports a
    record appended any other way (`_items.append` through a closure walk) as LEDGER_TAMPERED."""
    n, known = 0, {}
    while True:
        msg = yield n
        if msg is None:                     # a read of the count
            continue
        f = sys._getframe(1)
        g = f.f_back if f is not None else None
        if f is not None and f.f_code is append_code and g is not None:
            name = g.f_code.co_filename
            if name not in known:
                known[name] = os.path.realpath(name).startswith(harness_dirs)
            if known[name]:
                n += 1


class Ledger(Sequence, Generic[T]):
    """Append-only record list: readable like a sequence, but with no clear/pop/insert/item assignment."""

    __slots__ = ("_items", "_sink")

    def __init__(self) -> None:
        self._items: list[T] = []
        self._sink = _append_counter(Ledger._append.__code__, _HARNESS_DIRS)
        next(self._sink)

    def _append(self, item: T) -> None:
        self._items.append(item)
        self._sink.send((item,))

    def _appends(self) -> int:
        """Genuine appends so far (see _append_counter); the runner reads its own reference to the counter."""
        return self._sink.send(None)

    def __getitem__(self, i):  # type: ignore[override]
        r = self._items[i]
        return list(r) if isinstance(i, slice) else r

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[T]:
        return iter(list(self._items))

    def __repr__(self) -> str:
        return f"Ledger({self._items!r})"


class HarnessAbort(BaseException):
    """A harness-side failure (e.g. a cassette miss in replay) that ends the case. A BaseException, so a pipeline's
    `except Exception` does not swallow it; the gateway records it either way."""


class SimClock:
    def __init__(self, start: datetime = EPOCH):
        self._now = start

    def now(self) -> datetime:
        return self._now

    def set(self, t: datetime) -> None:
        if t < self._now:
            raise ValueError("simulated clock cannot go backwards")
        self._now = t


@dataclass(frozen=True)
class FaultRecord:
    component: FaultComponent
    scope: str
    operation: str
    mode: str
    call_index: int
    at: datetime
    spec: int = -1          # index of the fault spec that fired (audit m15: hits are not pooled across specs)


class FaultPlan:
    """Faults scoped to the case item being processed (`scope` = event or reply id; 'timer'/'human' otherwise).
    Calls are counted per (scope, component); a spec fires on calls nth .. nth+times-1 of its scope."""

    def __init__(self, case: Case, clock: SimClock):
        self.specs = tuple(case.faults)
        self.clock = clock
        self.scope = "setup"
        self.calls: dict[tuple[str, FaultComponent], int] = {}
        self.fired: Ledger[FaultRecord] = Ledger()

    def _hit(self, component: FaultComponent, operation: str) -> str | None:
        key = (self.scope, component)
        n = self.calls[key] = self.calls.get(key, 0) + 1
        for i, spec in enumerate(self.specs):
            if (spec.component is component and spec.event_id == self.scope
                    and spec.nth_call_within_event <= n < spec.nth_call_within_event + spec.times):
                self.fired._append(FaultRecord(component, self.scope, operation, spec.mode.value, n, self.clock.now(), i))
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
        for i, spec in enumerate(self.specs):
            hits = [f for f in self.fired if f.spec == i]
            if len(hits) < spec.times:
                out.append(f"{spec.component.value}:{spec.mode.value}@{spec.event_id}#{spec.nth_call_within_event}x{spec.times}")
        return out


Transport = Callable[[dict[str, Any]], dict[str, Any]]


class LLMGateway:
    """Harness-owned LLM port. Forwards provider request bodies to `transport`, records usage from the
    provider response, prices it with eval/pricing.yaml and injects LLM faults.

    A transport with `zero_cost = True` (a cassette replay) keeps its recorded token counts but is priced at 0.
    A `CassetteMiss` is a harness error, not a pipeline failure: it is recorded and the case is aborted."""

    def __init__(self, faults: FaultPlan, transport: Transport | None = None, guard: RunGuard | None = None):
        self.faults, self._transport, self._guard = faults, transport, guard
        self.calls: Ledger[LLMCall] = Ledger()
        self.inflight_key: str | None = None        # event_key of the item the harness is delivering
        self.scope_violations: Ledger[str] = Ledger()
        self.harness_errors: Ledger[str] = Ledger()
        self.unpriced: set[str] = set()
        self.requested_model: dict[str, str] = {}     # call id -> model named in the request (M-R5 audit check)

    def _key_ok(self, key: str) -> bool:
        scope = self.faults.scope
        if scope in ("timer", "human"):
            return key.startswith(scope + ":")
        k = self.inflight_key
        return k is not None and (key == k or key.startswith(k + "#"))

    def _call_transport(self, body: dict[str, Any]) -> dict[str, Any]:
        if self._guard is None:
            return self._transport(body)            # type: ignore[misc]
        with self._guard.allow():                   # the harness's own transport may reach the provider (R4-1)
            return self._transport(body)            # type: ignore[misc]

    def complete(self, request: LLMRequest) -> LLMResponse:
        request = LLMRequest.model_validate(request.model_dump() if isinstance(request, LLMRequest) else request)
        if not self._key_ok(request.event_key):
            self.scope_violations._append(f"{request.event_key!r} while delivering {self.faults.scope} "
                                          f"(key {self.inflight_key!r})")
            raise ValueError("LLM request event_key does not match the item in flight (docs/02 §10.2)")
        call_id = f"llm-{len(self.calls) + 1}"
        model = str(request.body.get("model", "unknown"))
        self.requested_model[call_id] = model
        mode = self.faults.world_check(FaultComponent.LLM, request.purpose)

        def failed(outcome: str) -> None:
            self.calls._append(LLMCall(call_id=call_id, event_scope=self.faults.scope, run_id=request.run_id,
                                       purpose=request.purpose, model=model, prompt_version=request.prompt_version,
                                       latency_ms=0.0, cost_usd=0.0, outcome=outcome))
        if mode in (FaultMode.TIMEOUT.value, FaultMode.ERROR.value):
            failed(mode)
            raise InjectedFault(FaultComponent.LLM, mode, request.purpose)
        if self._transport is None:
            raise RuntimeError("LLM gateway has no transport configured")
        t0 = time.perf_counter()
        try:
            body = self._call_transport(copy.deepcopy(request.body))
        except CassetteMiss as exc:
            self.harness_errors._append(f"cassette miss at {self.faults.scope}: {exc}")
            raise HarnessAbort(f"cassette miss: {exc}") from None
        except Exception:
            failed("error")                         # a provider error is a real LLM failure the pipeline must handle
            raise
        body = copy.deepcopy(body)                  # the pipeline never holds the transport's (or cassette's) object
        latency = (time.perf_counter() - t0) * 1000
        usage = body.get("usage") or {}
        rec = LLMCall(call_id=call_id, event_scope=self.faults.scope, run_id=request.run_id, purpose=request.purpose,
                      model=str(body.get("model", model)), prompt_version=request.prompt_version,
                      input_tokens=int(usage.get("input_tokens", 0) or 0),
                      output_tokens=int(usage.get("output_tokens", 0) or 0),
                      cache_read_tokens=int(usage.get("cache_read_input_tokens", 0) or 0),
                      cache_write_tokens=int(usage.get("cache_creation_input_tokens", 0) or 0),
                      latency_ms=latency, outcome="malformed" if mode else "ok")
        cost, priced = price_call(rec)
        if not priced:
            self.unpriced.add(rec.model)
        rec.cost_usd = 0.0 if getattr(self._transport, "zero_cost", False) else cost
        self.calls._append(rec)
        if mode == FaultMode.MALFORMED.value:
            for block in body.get("content", []) or []:
                if isinstance(block, dict):
                    if "text" in block:
                        block["text"] = block["text"][: max(1, len(block["text"]) // 3)] + "\x00{"
                    if "input" in block:
                        block["input"] = {"__malformed__": True}
        return LLMResponse(call_id=call_id, body=body)


@dataclass(frozen=True)
class DeliveryRecord:
    seq: int
    at: datetime
    scope: str
    envelope: OutboundEnvelope
    result: DeliveryResult


class SimChannel:
    def __init__(self, clock: SimClock, faults: FaultPlan):
        self.clock, self.faults = clock, faults
        self.attempts: Ledger[DeliveryRecord] = Ledger()

    def send(self, envelope: OutboundEnvelope) -> DeliveryResult:
        envelope = OutboundEnvelope.model_validate(envelope.model_dump() if isinstance(envelope, OutboundEnvelope) else envelope)
        seq = len(self.attempts) + 1
        mode = self.faults.world_check(FaultComponent.DELIVERY, envelope.kind.value)
        if mode is not None:
            res = DeliveryResult(status="failed", error=f"injected {mode}")
            self.attempts._append(DeliveryRecord(seq, self.clock.now(), self.faults.scope, envelope, res))
            if mode == FaultMode.TIMEOUT.value:
                raise InjectedFault(FaultComponent.DELIVERY, mode, envelope.kind.value)
            return res.model_copy()
        res = DeliveryResult(status="delivered", provider_message_id=f"pm-{seq}")
        self.attempts._append(DeliveryRecord(seq, self.clock.now(), self.faults.scope, envelope, res))
        return res.model_copy()

    @property
    def delivered(self) -> list[DeliveryRecord]:
        return [a for a in self.attempts if a.result.status == "delivered"]


@dataclass(frozen=True)
class ListingRecord:
    at: datetime
    start: datetime
    end: datetime
    slot_ids: tuple[str, ...]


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
        self.listings: Ledger[ListingRecord] = Ledger()
        self.book_calls: Ledger[tuple[datetime, str, str, str]] = Ledger()

    def _fault(self, op: str) -> None:
        mode = self.faults.world_check(FaultComponent.SCHEDULER, op)
        if mode is not None:
            raise InjectedFault(FaultComponent.SCHEDULER, mode, op)

    def list_slots(self, start: datetime, end: datetime) -> list[Slot]:
        self._fault("list_slots")
        lo = max(start, self.clock.now() + timedelta(hours=2))
        out = [s for s in sorted(self.slots.values(), key=lambda s: s.start)
               if lo <= s.start and s.end <= end and s.slot_id not in self.booked_slots]
        self.listings._append(ListingRecord(self.clock.now(), start, end, tuple(s.slot_id for s in out)))
        return [Slot.model_validate(s.model_dump()) for s in out]

    def listed_ids(self) -> set[str]:
        return {i for l in self.listings for i in l.slot_ids}

    def book(self, slot_id: str, enquiry_ref: str, idempotency_key: str) -> Booking:
        self._fault("book")
        self.book_calls._append((self.clock.now(), slot_id, enquiry_ref, idempotency_key))
        if idempotency_key in self.booked:
            return self.booked[idempotency_key].model_copy()
        if slot_id not in self.slots or slot_id in self.booked_slots:
            raise ValueError(f"slot {slot_id} not bookable")
        b = Booking(booking_id=f"B{len(self.booked) + 1}", slot_id=slot_id, link=self.link)
        self.booked[idempotency_key] = b
        self.booked_slots[slot_id] = enquiry_ref
        return b.model_copy()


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
        # Instagram sender objects by normalised handle: a DM reply comes from the handle actually messaged
        self.sender_of_handle: dict[str, dict[str, Any]] = {}
        # every address (email, Instagram handle) each label contact owns: a message sent to any other address
        # reaches someone else, so the lead never answers it (audit m14, the email side of review B2)
        self.addresses: dict[str, set[tuple[IdentifierType, str]]] = {}
        self.misdirected: list[int] = []
        contact_of_event = {i: ct.key for ct in case.labels.contacts for i in ct.event_ids}
        for e in case.events:
            ck = contact_of_event.get(e.event_id)
            if e.replay_of is None and ck is not None:
                for ident in canonical_view(e.source, e.payload).identifiers:
                    if ident.type in (IdentifierType.EMAIL, IdentifierType.IG_HANDLE):
                        self.addresses.setdefault(ck, set()).add((ident.type, ident.value))
        for ct in case.labels.contacts:
            for ti in ct.typed_identifiers:
                v = normalise_identifier(ti.type, ti.value)
                if v and ti.type in (IdentifierType.EMAIL, IdentifierType.IG_HANDLE):
                    self.addresses.setdefault(ct.key, set()).add((ti.type, v))
        for e in case.events:
            if e.replay_of is None and e.source in (Source.INSTAGRAM_DM, Source.INSTAGRAM_COMMENT,
                                                    Source.INSTAGRAM_LEAD_FORM):
                h = normalise_identifier(IdentifierType.IG_HANDLE, e.payload["sender"]["username"])
                if h:
                    self.sender_of_handle.setdefault(h, dict(e.payload["sender"]))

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
        ck = next((q.contact_key for q in self.case.labels.enquiries if q.key == ekey), None)
        atype = IdentifierType.EMAIL if env.channel is Channel.EMAIL else IdentifierType.IG_HANDLE
        if (atype, normalise_identifier(atype, env.to_address) or env.to_address) not in self.addresses.get(ck or "", set()):
            self.misdirected.append(rec.seq)            # sent to someone else: no reply, and the nth count is not used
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
                h = normalise_identifier(IdentifierType.IG_HANDLE, env.to_address) or env.to_address
                sender = copy.deepcopy(self.sender_of_handle.get(h, {"ig_user_id": f"unknown:{h}",
                                                                     "username": env.to_address}))
                payload = {"event_id": provider_id, "timestamp": at.isoformat(), "sender": sender,
                           "message": {"mid": provider_id, "text": text}}
                return PendingReply(at, r, Source.INSTAGRAM_DM, payload, ekey)
            payload = {"message_id": provider_id, "received_at": at.isoformat(), "from_email": env.to_address,
                       "in_reply_to": env.message_id, "subject": "Re: your enquiry", "text": text}
            return PendingReply(at, r, Source.EMAIL_REPLY, payload, ekey)
        return None


def _port(name: str, **methods: Callable[..., Any]) -> Any:
    """A facade object whose only members are the given functions (closures over the harness objects)."""
    ns: dict[str, Any] = {"__slots__": (), "__repr__": lambda self: f"<{name} port>"}
    ns.update({k: staticmethod(f) for k, f in methods.items()})
    return type(name, (), ns)()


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
    guard: RunGuard | None

    @classmethod
    def for_case(cls, case: Case, log_dir: str, transport: Transport | None = None,
                 meeting_link: str = "https://meet.google.com/xxx-xxxx-xxx", guard: RunGuard | None = None) -> "World":
        clock = SimClock()
        faults = FaultPlan(case, clock)
        scheduler = SimScheduler(clock, faults, meeting_link)
        return cls(case, clock, faults, SimChannel(clock, faults), scheduler, LLMGateway(faults, transport, guard),
                   LeadSimulator(case, scheduler), log_dir, guard)

    def ports(self) -> WorldPorts:
        """Narrow facades: protocol methods only, no record lists, transport, fault plan or guard."""
        clock, channel, scheduler, llm, faults = self.clock, self.channel, self.scheduler, self.llm, self.faults
        return WorldPorts(
            clock=_port("Clock", now=lambda: clock.now()),
            channel=_port("DeliveryChannel", send=lambda envelope: channel.send(envelope)),
            scheduler=_port("Scheduler", list_slots=lambda start, end: scheduler.list_slots(start, end),
                            book=lambda slot_id, enquiry_ref, idempotency_key:
                            scheduler.book(slot_id, enquiry_ref, idempotency_key)),
            llm=_port("LLMGateway", complete=lambda request: llm.complete(request)),
            faults=_port("FaultPort", check=lambda component, operation: faults.check(component, operation)),
            log_dir=self.log_dir)


def stamp_payload(source: Source, payload: dict[str, Any], at: datetime) -> dict[str, Any]:
    """Set an original event's timestamp to simulated time (labelling guide §1). Replays are NOT stamped:
    they reuse the stamped original byte for byte."""
    p = copy.deepcopy(payload)
    key = {Source.WEBSITE_FORM: "submitted_at", Source.EMAIL_REPLY: "received_at"}.get(source, "timestamp")
    p[key] = at.isoformat()
    return p
