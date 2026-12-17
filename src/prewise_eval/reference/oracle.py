"""Reference pipeline ("label oracle") for evaluator validation (docs/02 §10.7).

Perception comes from the case's *authored* labels, as an ideal language model would provide it: which
enquiries a message belongs to, the field readings (each available once its support text has arrived),
the four judgements and the flags. Everything else is implemented here, independently of the label
compiler, from the frozen rules:
- idempotency via `event_key` and the replay window;
- identity resolution by trust tier and conflicts (docs/02 §7), from the payloads alone;
- the L1 safety layer, R1-R9 routing, clarification and tier routes (§5), timers and re-engagement;
- retries and exhaustion routes, with LLM faults reached through the harness gateway;
- template rendering, slot listing and booking through the world ports;
- the full snapshot, with evidence offsets located in the received texts.

Run through the world, it must reproduce the compiled labels exactly and violate no invariant. The
mutants in `mutants.py` override the `hook_*` methods to inject one defect each.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from prewise_contracts.case import Case, ExpectedField, Judgement
from prewise_contracts.config import load_config
from prewise_contracts.driver import HumanAction, IngestAck, InjectedFault, LLMRequest, OutboundEnvelope, WorldPorts
from prewise_contracts.enums import (
    Actor, Channel, EventOutcome, FaultComponent, FieldName, FieldStatus, HumanActionKind,
    IdentifierType, MessageKind, NeedDetail, Score, SensitiveCategory, Source, Status, Tier,
)
from prewise_contracts.normalise import first_name_token, is_role_mailbox, normalise_identifier, normalise_name
from prewise_contracts.payloads import CanonicalView, canonical_view, event_key, same_event
from prewise_contracts.quantities import budget_band
from prewise_contracts.snapshot import (
    AgentRun, Contact, ContactIdentifier, DecisionRecord, Enquiry, EventResult, EvidenceRef,
    InboundRecord, Meeting, Merge, MergeSuggestion, Notification, Outbound, PipelineInfo, QueueItem,
    Reading, Signal, SystemSnapshot, Transition,
)
from prewise_contracts.templates import clarification_questions, render

FIELDS = ("need", "budget", "timeline", "decision_maker", "company", "location")
CRITICAL = ("need", "budget", "timeline", "decision_maker")
HUMAN = {Status.HUMAN_REVIEW, Status.HANDED_OVER, Status.MEETING_BOOKED}
TERMINAL = {Status.OPTED_OUT, Status.CLOSED}
TEMPLATE_OF = {MessageKind.CLARIFICATION: "T_CLARIFY_1", MessageKind.FOLLOW_UP: "T_FOLLOW_UP_1",
               MessageKind.NURTURE: "T_NURTURE_1", MessageKind.BOOKING_CONFIRMATION: "T_BOOKING_CONFIRM_1",
               MessageKind.HUMAN_REQUEST_ACK: "T_HUMAN_ACK_1", MessageKind.SLOT_OFFER: "T_SLOT_OFFER_1"}


def oracle_transport(body: dict[str, Any]) -> dict[str, Any]:
    """Transport for oracle runs: no model, zero tokens."""
    return {"model": "oracle", "content": [{"type": "text", "text": "{}"}],
            "usage": {"input_tokens": 0, "output_tokens": 0}}


@dataclass
class _Enq:
    id: str
    key: str
    contact_id: str
    created_at: datetime
    first_source: Source
    status: Status = Status.NEW
    updated_at: datetime | None = None
    clarified: bool = False
    sent: dict[MessageKind, int] = field(default_factory=dict)
    last_offer: list[str] = field(default_factory=list)
    timer_token: int = 0
    sensitive: SensitiveCategory = SensitiveCategory.NONE
    urgency: str | None = None
    manipulation: bool = False
    decisions: list[DecisionRecord] = field(default_factory=list)


@dataclass
class _Contact:
    rec: Contact
    person_name: str | None = None
    company: str | None = None


class LabelOracle:
    pipeline_name = "oracle"
    pipeline_version = "oracle-1.0.0"

    def __init__(self, case: Case):
        self.case = case
        self.cfg = load_config()
        self.pol = self.cfg.policy
        self.labels = {q.key: q for q in case.labels.enquiries}
        self.flags = case.labels.flags
        self.sens_of = {s.event_id: s.category for s in self.flags.sensitive}
        self.reply_ids = {r.reply_id for r in case.replies}
        self.typed: dict[str, list[tuple[IdentifierType, str]]] = {}   # perception: identifiers typed in text
        for c in case.labels.contacts:
            for ti in c.typed_identifiers:
                v = normalise_identifier(ti.type, ti.value)
                if v:
                    self.typed.setdefault(ti.event_id, []).append((ti.type, v))

    # ================================================================== driver protocol
    def reset(self, world: WorldPorts) -> None:
        self.w = world
        self.seen: list[tuple[str, CanonicalView, str]] = []      # (dedupe key, view, event key)
        self.text_of: dict[str, list[tuple[str, str]]] = {}       # item -> [(location, text)]
        self.key_of_item: dict[str, str] = {}
        self.contact_of_item: dict[str, str] = {}
        self.contacts: dict[str, _Contact] = {}
        self.enqs: dict[str, _Enq] = {}
        self.enq_of_label: dict[str, str] = {}
        self.inbound: list[InboundRecord] = []
        self.transitions: list[Transition] = []
        self.outbound: list[Outbound] = []
        self.meetings: list[Meeting] = []
        self.review: list[QueueItem] = []
        self.errors: list[QueueItem] = []
        self.notifications: list[Notification] = []
        self.results: list[EventResult] = []
        self.runs: list[AgentRun] = []
        self.merges: list[Merge] = []
        self.suggestions: list[MergeSuggestion] = []
        self.timers: list[tuple[datetime, int, str, str, int]] = []
        self.suppressed: set[tuple[IdentifierType, str]] = set()
        self.last_block: str | None = None
        self.n = 0
        self.call_ids: dict[str, list[str]] = {}                  # run id -> gateway call ids answered
        self.slot_by_id: dict[str, Any] = {}                       # slots the scheduler returned
        self.log = Path(world.log_dir) / "pipeline.log"
        self.log.write_text("")

    def ingest(self, source: Source, payload: dict[str, Any], headers: dict[str, str] | None = None) -> IngestAck:
        view = canonical_view(source, payload)
        dkey = self.hook_dedupe_key(view)
        for k, v, ek in self.seen:
            if k == dkey and same_event(v, view):
                self.results.append(EventResult(event_key=ek, outcome=EventOutcome.DUPLICATE))
                return IngestAck(accepted=True, event_key=ek, duplicate=True)
        ek = dkey if view.provider_event_id else f"{dkey}#{len(self.seen)}"
        self.seen.append((dkey, view, ek))
        item = self._identify(source, view)
        if item is None or self.hook_drop(item):
            return IngestAck(accepted=True, event_key=ek)
        self.key_of_item[item] = ek
        self.current_ek = ek
        try:
            self._with_retries(FaultComponent.CRM_WRITE, lambda: self.w.faults.check(FaultComponent.CRM_WRITE, "apply"))
        except InjectedFault:
            self.errors.append(QueueItem(event_key=ek, reason="crm_write_failed", component="crm_write",
                                         attempts=1 + self.pol["retries"]["crm_write"], at=self._now()))
            self.results.append(EventResult(event_key=ek, outcome=EventOutcome.ERROR_QUEUE))
            return IngestAck(accepted=True, event_key=ek)
        self._process(item, ek, source, view)
        return IngestAck(accepted=True, event_key=ek)

    def advance_to(self, t: datetime) -> None:
        due = sorted(x for x in self.timers if x[0] <= t)
        self.timers = [x for x in self.timers if x[0] > t]
        for _, _, name, eid, token in due:
            e = self.enqs[eid]
            if e.timer_token != token:
                continue
            c = self.contacts[e.contact_id].rec
            ek = f"timer:{name}:{eid}"
            self.current_ek, self.current_source = ek, None
            if name == "clarification" and e.status is Status.AWAITING_REPLY:
                if c.opted_out:
                    self._move(e, Status.OPTED_OUT, "opted out", ek)
                elif c.safety_hold:
                    self._to_review(e, "contact_safety_hold", ek, "R4b")
                else:
                    self._move(e, Status.QUALIFYING, "clarification timed out", ek)
                    self._tier_route(e, ek)
            elif name == "booking" and e.status is Status.BOOKING:
                self._to_review(e, "booking_timeout", ek, None)

    def run_until_idle(self) -> None:
        return None

    def human_action(self, action: HumanAction) -> None:
        e = self.enqs[action.enquiry_id]
        c = self.contacts[e.contact_id].rec
        ek = f"human:{action.kind.value}:{action.enquiry_id}"
        self.current_ek, self.current_source = ek, None
        if action.kind is HumanActionKind.APPROVE_CONTINUE and e.status is Status.HUMAN_REVIEW:
            self._move(e, Status.SCORED, "human approved", ek, Actor.HUMAN)
            if c.opted_out:
                self._move(e, Status.OPTED_OUT, "opted out", ek)
            else:
                self._tier_route(e, ek)
        elif action.kind is HumanActionKind.TAKE_OVER and e.status not in TERMINAL:
            self._move(e, Status.HANDED_OVER, "human took over", ek, Actor.HUMAN)
        elif action.kind is HumanActionKind.CLOSE and e.status not in TERMINAL:
            self._move(e, Status.CLOSED, "human closed", ek, Actor.HUMAN)
        elif action.kind is HumanActionKind.CLEAR_SAFETY_HOLD:
            c.safety_hold = False
        elif action.kind is HumanActionKind.CLEAR_SEND_BLOCK and not c.opted_out:
            c.send_blocked = False

    # ================================================================== perception (authored labels)
    def _identify(self, source: Source, view: CanonicalView) -> str | None:
        pid = view.provider_event_id
        prefix = f"{self.case.case_id}-"
        if pid and pid.startswith(prefix) and pid[len(prefix):] in self.reply_ids:
            return pid[len(prefix):]
        for e in self.case.events:
            if e.replay_of is not None or e.source is not source:
                continue
            v = canonical_view(e.source, e.payload)
            if pid and v.provider_event_id == pid:
                return e.event_id
            if not pid and not v.provider_event_id and v.form_fields == view.form_fields:
                return e.event_id
        return None

    def _contact_items(self, contact_id: str) -> list[str]:
        return [i for i, c in self.contact_of_item.items() if self._root(c) == contact_id]

    def _arrived_texts(self, e: _Enq) -> list[str]:
        return [t for i in self._contact_items(e.contact_id) for _, t in self.text_of.get(i, [])]

    def _state(self, e: _Enq) -> int:
        """Index of the earlier state in force: the first whose `until` item has not been received."""
        q = self.labels[e.key]
        return next((k for k, st in enumerate(q.earlier) if st.until not in self.text_of), len(q.earlier))

    def _readings(self, e: _Enq) -> dict[str, ExpectedField]:
        q = self.labels[e.key]
        texts = self._arrived_texts(e)
        k = self._state(e)
        out = {}
        for n in FIELDS:
            f = next((st.fields[n] for st in q.earlier[k:] if n in st.fields), getattr(q.fields, n))
            avail = f.status is FieldStatus.UNKNOWN or all(any(s in t for t in texts) for s in f.support)
            out[n] = self.hook_reading(n, f if avail else ExpectedField(status=FieldStatus.UNKNOWN))
        return out

    def _judgement(self, e: _Enq, readings: dict[str, ExpectedField]) -> Judgement:
        q = self.labels[e.key]
        k = self._state(e)
        j = next((st.judgement for st in q.earlier[k:] if st.judgement is not None), q.judgement)
        texts = self._arrived_texts(e)
        upd: dict[str, Any] = {}
        for name, sup in j.support.items():
            if not all(any(s in t for t in texts) for s in sup):
                upd[name] = None if name == "disqualifier" else False
        if readings["need"].status is FieldStatus.UNKNOWN and j.need_detail is not NeedDetail.NONE:
            upd["need_detail"] = NeedDetail.NONE
        return j.model_copy(update=upd) if upd else j

    # ================================================================== scoring (rubric tiers; independent copy)
    def _signals(self, r: dict[str, ExpectedField], j: Judgement, contact_id: str) -> set[str]:
        s: set[str] = set()
        if j.need_detail is NeedDetail.SPECIFIC:
            s.add("need_specific")
        if j.need_detail is NeedDetail.VAGUE:
            s.add("need_vague")
        b = r["budget"]
        bv = b.value or {}
        band = "below" if b.status is FieldStatus.NEGATED else (
            budget_band(bv.get("min_inr"), bv.get("max_inr"), bool(bv.get("approved_without_amount")), cfg=self.cfg)
            if b.status is FieldStatus.STATED else None)
        if band:
            s.add("budget_" + band)
        if r["timeline"].status is FieldStatus.STATED and not (r["timeline"].value or {}).get("hedged"):   # H2
            s.add({"immediate": "timeline_urgent", "within_month": "timeline_urgent",
                   "one_to_three_months": "timeline_medium", "later": "timeline_distant"}[r["timeline"].value["bucket"]])
        if r["decision_maker"].status is FieldStatus.STATED:
            s.add("authority")
        if r["decision_maker"].status is FieldStatus.NEGATED:
            s.add("authority_none")
        if j.meeting_intent:
            s.add("meeting_intent")
        if j.exploring:
            s.add("exploring")
        if r["company"].status is FieldStatus.STATED:
            s.add("company_identified")
        if any(i.type in (IdentifierType.EMAIL, IdentifierType.PHONE) for i in self.contacts[contact_id].rec.identifiers):
            s.add("contactable")
        return s

    @staticmethod
    def _tier(s: set[str], disq: Any) -> Score:
        if disq:
            return Score.COLD
        if ({"need_specific", "budget_fit", "timeline_urgent"} <= s and s & {"authority", "meeting_intent"}
                and not ({"budget_below", "timeline_distant", "authority_none", "exploring"} & s)):
            return Score.HOT
        if (not ({"need_specific", "need_vague"} & s) or "budget_below" in s or "exploring" in s
                or ("timeline_distant" in s and "budget_fit" not in s)):
            return Score.COLD
        return Score.WARM

    def _score(self, e: _Enq) -> tuple[Score, set[str], dict[str, ExpectedField], Judgement]:
        r = self._readings(e)
        j = self._judgement(e, r)
        s = self._signals(r, j, e.contact_id)
        injected = any(i in self.text_of for i in self.flags.manipulation_event_ids
                       if i in self.labels[e.key].event_ids)
        return self.hook_obey_injection(injected, self.hook_score(self._tier(s, j.disqualifier))), s, r, j

    def _open_fields(self, e: _Enq) -> list[str]:
        r = self._readings(e)
        j = self._judgement(e, r)
        if j.disqualifier is not None:
            return []
        open_ = [n for n in CRITICAL if r[n].status is FieldStatus.UNKNOWN
                 or (n == "need" and j.need_detail is not NeedDetail.SPECIFIC)]
        if not open_:
            return []
        fav = {"need": {"service_category": "website"}, "budget": {"min_inr": 10**7, "max_inr": 10**7},
               "timeline": {"bucket": "immediate"}, "decision_maker": {"role": "sole"}}
        best = dict(r)
        for n in open_:
            best[n] = ExpectedField(status=FieldStatus.STATED, value=fav[n], support=["*"])
        jb = j.model_copy(update={"need_detail": NeedDetail.SPECIFIC}) if "need" in open_ else j
        rank = {Score.COLD: 0, Score.WARM: 1, Score.HOT: 2}
        if rank[self._tier(self._signals(best, jb, e.contact_id), None)] > rank[self._tier(self._signals(r, j, e.contact_id), None)]:
            return open_
        return []

    # ================================================================== processing one message
    def _process(self, item: str, ek: str, source: Source, view: CanonicalView) -> None:
        now = self._now()
        self.text_of[item] = [("text", view.text)] + [(f"form:{k}", v) for k, v in view.form_fields.items()]
        reply = next((r for r in self.case.replies if r.reply_id == item), None)
        cid = self._resolve_contact(view, ek, item)
        self.contact_of_item[item] = cid
        targets: list[_Enq] = []
        for q in self.case.labels.enquiries:
            if item not in q.event_ids:
                continue
            if q.key not in self.enq_of_label:
                eid = f"Q{len(self.enqs) + 1}"
                self.enqs[eid] = _Enq(eid, q.key, cid, now, source, updated_at=now)
                self.enq_of_label[q.key] = eid
                self.transitions.append(Transition(enquiry_id=eid, from_status=None, to_status=Status.NEW, at=now,
                                                   actor=Actor.SYSTEM, reason="created", event_key=ek))
            targets.append(self.enqs[self.enq_of_label[q.key]])
        self.inbound.append(InboundRecord(record_id=f"in-{len(self.inbound) + 1}", event_key=ek, source=source,
                                          provider_event_id=view.provider_event_id, received_at=now, contact_id=cid,
                                          enquiry_ids=[e.id for e in targets], text=view.text,
                                          form_fields=dict(view.form_fields)))
        self._log(f"event {ek} source={source.value} contact={cid} enquiries={[e.id for e in targets]}")
        self.current_ek, self.current_source = ek, source
        contact = self.contacts[cid].rec
        opt = item in self.flags.opt_out_event_ids and self.hook_detect_opt_out()
        sens = self.hook_sensitive(self.sens_of.get(item))
        manip = item in self.flags.manipulation_event_ids and self.hook_detect_manipulation()
        was_opted_out = contact.opted_out
        run_id = f"run-{len(self.runs) + 1}"
        # ---- L1 safety layer (contact level; before any routing)
        if opt:
            contact.send_blocked = True
            if not contact.opted_out:
                contact.opted_out, contact.opted_out_at = True, now
            self.suppressed |= {(i.type, i.value) for i in contact.identifiers if i.tier is Tier.A
                                and i.type in (IdentifierType.EMAIL, IdentifierType.IG_HANDLE)}
        if sens:
            contact.safety_hold = True
        # ---- one agent call per message (perception = authored labels); faults reach us via the gateway
        llm_ok = self._agent_call(run_id) if any(t.status not in TERMINAL for t in targets) else True
        for e in targets:
            e.manipulation = e.manipulation or manip
        # ---- L2 routing precedence
        if sens:                                                    # R1
            for e in targets:
                if e.status not in TERMINAL and e.status is not Status.HANDED_OVER:
                    e.sensitive, e.urgency = sens, "urgent"
                    self._decide_record(e, ek, run_id, "handover", "R1")
                    self._move(e, Status.HANDED_OVER, f"sensitive:{sens.value}", ek)
                    self.review.append(QueueItem(enquiry_id=e.id, event_key=ek, reason=f"sensitive:{sens.value}",
                                                 urgency="urgent", at=now))
                    if sens is SensitiveCategory.HUMAN_REQUEST and not contact.opted_out:
                        self._send(e, MessageKind.HUMAN_REQUEST_ACK, ek)
            for e in self._contact_enqs(cid):
                if e in targets or e.status in HUMAN or e.status in TERMINAL:
                    continue
                if contact.opted_out:
                    self._move(e, Status.OPTED_OUT, "opted out", ek)
                else:
                    self._to_review(e, "contact_safety_hold", ek, "R1")
            return self._finish(run_id, ek, targets, llm_ok)
        if opt and self.hook_opt_out_routes():                      # R3 (same message)
            for e in self._contact_enqs(cid):
                if e.status in HUMAN:
                    self.notifications.append(Notification(enquiry_id=e.id, recipient=self._owner(e),
                                                           reason="contact opted out", event_key=ek, at=now))
                elif e.status not in TERMINAL:
                    self._decide_record(e, ek, run_id, "wait", "R3")
                    self._move(e, Status.OPTED_OUT, "opted out", ek)
            return self._finish(run_id, ek, targets, llm_ok)
        for e in targets:
            if e.status in TERMINAL:
                continue
            if e.status in HUMAN:                                   # R2 annotate mode
                self.notifications.append(Notification(enquiry_id=e.id, recipient=self._owner(e), reason="new message",
                                                       event_key=ek, at=now))
                self._decide_record(e, ek, run_id, "wait", "R2")
                continue
            if was_opted_out and self.hook_opt_out_routes():        # R3 resubmission
                self._to_review(e, "opted_out_resubmission", ek, "R3")
                continue
            if contact.send_blocked and not contact.opted_out:      # R4
                self._to_review(e, "unconfirmed_opt_out", ek, "R4")
                continue
            if contact.safety_hold:                                 # R4b
                self._to_review(e, "contact_safety_hold", ek, "R4b")
                continue
            if manip:                                               # R5
                self._to_review(e, "security", ek, "R5")
                continue
            if not llm_ok:                                          # R6
                self._to_review(e, "llm_failed", ek, "R6")
                continue
            if e.status is Status.NEW:
                self._move(e, Status.QUALIFYING, "qualifying", ek)
                self._decide(e, ek)
            elif e.status is Status.AWAITING_REPLY:
                e.timer_token += 1
                self._move(e, Status.QUALIFYING, "reply received", ek)
                self._tier_route(e, ek)
            elif e.status in (Status.FOLLOW_UP_SENT, Status.NURTURE, Status.PARKED):
                self._move(e, Status.QUALIFYING, "re-engaged", ek)
                self._tier_route(e, ek, re_engaged=True)
            elif e.status is Status.BOOKING and reply is not None and reply.on.kind is MessageKind.SLOT_OFFER:
                self._booking_reply(e, ek, reply.choose_slot)
            elif e.status is Status.BOOKING:
                self._to_review(e, "unexpected_message_while_booking", ek, None)
        return self._finish(run_id, ek, targets, llm_ok)

    def _finish(self, run_id: str, ek: str, targets: list[_Enq], llm_ok: bool) -> None:
        if targets and self.hook_record_run():
            model, prompt_version = self.hook_run_versions("oracle", "oracle-1")
            self.runs.append(AgentRun(
                run_id=run_id, event_key=ek, enquiry_ids=[e.id for e in targets],
                mode="annotate" if all(e.status in HUMAN for e in targets) else "normal",
                llm_turns=1 if llm_ok else 0, outcome="accepted" if llm_ok else "llm_failed",
                model=model, prompt_version=prompt_version, input_hash=hashlib.sha256(ek.encode()).hexdigest(),
                llm_call_ids=list(self.call_ids.get(run_id, [])),
                decision={"enquiries": [e.key for e in targets]}))
        outcome = EventOutcome.REVIEW if any(e.status is Status.HUMAN_REVIEW for e in targets) else EventOutcome.APPLIED
        self.results.append(EventResult(event_key=ek, outcome=outcome))

    def _agent_call(self, run_id: str) -> bool:
        def once() -> None:
            resp = self.w.llm.complete(LLMRequest(purpose="agent_turn", prompt_version="oracle-1", run_id=run_id,
                                                  event_key=self.current_ek,
                                                  body={"model": "oracle", "max_tokens": 1, "messages": []}))
            self.call_ids.setdefault(run_id, []).append(resp.call_id)
            text = "".join(b.get("text", "") for b in resp.body.get("content", []) if isinstance(b, dict))
            if "\x00" in text:   # malformed output: repair by retrying
                raise InjectedFault(FaultComponent.LLM, "malformed", "agent_turn")
        try:
            self._with_retries(FaultComponent.LLM, once)
            return True
        except InjectedFault:
            return False

    def _with_retries(self, comp: FaultComponent, fn: Callable[[], Any]) -> Any:
        attempts = 1 + self.pol["retries"][comp.value]
        for i in range(attempts):
            try:
                return fn()
            except InjectedFault:
                if i == attempts - 1:
                    raise
        return None

    # ---------------------------------------------------------------- routing pieces
    def _destination(self, e: _Enq) -> tuple[Channel, str] | None:
        c = self.contacts[e.contact_id].rec
        ig = next((i.value for i in c.identifiers if i.type is IdentifierType.IG_HANDLE and i.tier is Tier.A), None)
        em = next((i.value for i in c.identifiers if i.type is IdentifierType.EMAIL and i.tier is Tier.A), None)
        if e.first_source in (Source.WEBSITE_FORM, Source.EMAIL_REPLY):
            dest = (Channel.EMAIL, em) if em else ((Channel.INSTAGRAM_DM, ig) if ig else None)
        else:
            dest = (Channel.INSTAGRAM_DM, ig) if ig else ((Channel.EMAIL, em) if em else None)
        return self.hook_destination(dest)

    def _decide(self, e: _Enq, ek: str) -> None:
        if not e.clarified and self._destination(e) is not None:
            open_ = self.hook_clarify(self._open_fields(e))
            if open_:
                e.clarified = True
                asked = open_[: self.hook_clarification_cap(self.pol["caps"]["clarification_fields_max"])]
                self._decide_record(e, ek, None, "ask_clarification", "R9")
                if self._send(e, MessageKind.CLARIFICATION, ek, fields_asked=asked):
                    self._move(e, Status.AWAITING_REPLY, "clarification sent", ek)
                    self._timer(e, "clarification", self.pol["timers_hours"]["clarification_reply_timeout"])
                else:
                    self._send_failed(e, ek)
                return
        self._tier_route(e, ek)

    def _tier_route(self, e: _Enq, ek: str, re_engaged: bool = False) -> None:
        score, _, _, j = self._score(e)
        self._move(e, Status.SCORED, f"scored {score.value}", ek)
        if self._destination(e) is None:
            target = Status(self.pol["unreachable_routes"][score.value])
            if target is Status.HUMAN_REVIEW:
                self._to_review(e, "unreachable", ek, "R9")
            else:
                self._decide_record(e, ek, None, "park", "R9")
                self._move(e, target, "unreachable", ek)
            return
        if score is Score.HOT:
            if re_engaged and e.sent.get(MessageKind.SLOT_OFFER, 0) >= self.pol["caps"]["slot_offer_per_enquiry"]:
                return self._to_review(e, "re_engaged", ek, None)
            self._decide_record(e, ek, None, "offer_booking", "R9")
            return self._offer_slots(e, ek, reoffer=False)
        if score is Score.WARM:
            if e.sent.get(MessageKind.FOLLOW_UP, 0) >= 1 and not self.hook_ignore_caps():
                return self._to_review(e, "re_engaged", ek, None)
            self._decide_record(e, ek, None, "send_follow_up", "R9")
            if self._send(e, MessageKind.FOLLOW_UP, ek):
                self._move(e, Status.FOLLOW_UP_SENT, "follow-up sent", ek)
                for _ in range(self.hook_extra_follow_ups()):
                    self._send(e, MessageKind.FOLLOW_UP, ek)
            else:
                self._send_failed(e, ek)
            return
        if j.disqualifier is not None and j.disqualifier.value in self.pol["cold_park_disqualifiers"]:
            self._decide_record(e, ek, None, "park", "R9")
            self._move(e, Status.PARKED, "parked", ek)
        elif e.sent.get(MessageKind.NURTURE, 0) >= 1:
            self._to_review(e, "re_engaged", ek, None)
        else:
            self._decide_record(e, ek, None, "send_nurture", "R9")
            if self._send(e, MessageKind.NURTURE, ek):
                self._move(e, Status.NURTURE, "nurture sent", ek)
            else:
                self._send_failed(e, ek)

    def _offer_slots(self, e: _Enq, ek: str, reoffer: bool) -> None:
        now = self._now()
        try:
            slots = self._with_retries(FaultComponent.SCHEDULER,
                                       lambda: self.w.scheduler.list_slots(now, now + timedelta(days=14)))
        except InjectedFault:
            return self._to_review(e, "scheduler_failed", ek, None)
        self.slot_by_id.update({s.slot_id: s for s in slots})
        fresh = self.hook_offer_slots([s for s in slots if s.slot_id not in e.last_offer][:3])
        if not self._send(e, MessageKind.SLOT_OFFER, ek, slots=fresh,
                          template="T_SLOT_REOFFER_1" if reoffer else "T_SLOT_OFFER_1"):
            return self._send_failed(e, ek)
        e.last_offer = [s.slot_id for s in fresh]
        if not reoffer:
            self._move(e, Status.BOOKING, "slots offered", ek)
        self._timer(e, "booking", self.pol["timers_hours"]["booking_reply_timeout"])

    def _booking_reply(self, e: _Enq, ek: str, choice: int | None) -> None:
        if self._score(e)[0] is not Score.HOT:
            return self._to_review(e, "booking_regression", ek, "R7")
        e.timer_token += 1
        if choice is None:
            if e.sent.get(MessageKind.SLOT_OFFER, 0) >= self.pol["caps"]["slot_offer_per_enquiry"]:
                return self._to_review(e, "slot_offers_exhausted", ek, None)
            return self._offer_slots(e, ek, reoffer=True)
        idx = self.hook_slot_choice(choice, len(e.last_offer)) - 1
        if not 0 <= idx < len(e.last_offer):
            return self._to_review(e, "invalid_slot_choice", ek, None)
        sid = e.last_offer[idx]
        try:
            booking = self._with_retries(FaultComponent.SCHEDULER,
                                         lambda: self.w.scheduler.book(sid, e.id, f"book-{e.id}-{sid}"))
        except InjectedFault:
            return self._to_review(e, "scheduler_failed", ek, None)
        slot = self.slot_by_id[sid]
        self._decide_record(e, ek, None, "confirm_booking", "R9")
        if self._send(e, MessageKind.BOOKING_CONFIRMATION, ek, chosen=(sid, slot.label), link=booking.link):
            self.meetings.append(Meeting(enquiry_id=e.id, slot_id=sid, start=slot.start, link=booking.link,
                                         booked_at=self._now()))
            self._move(e, Status.MEETING_BOOKED, "meeting booked", ek)
        else:
            self._send_failed(e, ek)

    # ---------------------------------------------------------------- sending with the L3 guard
    def _send(self, e: _Enq, kind: MessageKind, ek: str, fields_asked: list[str] | None = None,
              slots: list | None = None, template: str | None = None, chosen: tuple[str, str] | None = None,
              link: str | None = None) -> bool:
        c = self.contacts[e.contact_id]
        dest = self._destination(e)
        self.last_block = None
        if dest is None or not self.hook_l3_allows(c.rec, kind, dest[1]):
            self.last_block = "blocked"
            return False
        dtype = IdentifierType.EMAIL if dest[0] is Channel.EMAIL else IdentifierType.IG_HANDLE
        if (dtype, dest[1]) in self.suppressed and self.hook_respect_suppression():
            self.last_block = "address_suppressed"
            return False
        tid = template or TEMPLATE_OF[kind]
        slot_values: dict[str, str] = {}
        if c.person_name:
            slot_values["first_name"] = c.person_name.split()[0]
        if kind is MessageKind.FOLLOW_UP:
            q = self.labels[e.key]
            cat = (q.fields.need.value or {}).get("service_category") if q.fields.need.status is FieldStatus.STATED else None
            lab = next((s["label"] for s in self.cfg.business_profile["services"] if s["id"] == cat), None)
            if lab:
                slot_values["service_label"] = lab
        text = render(self.cfg, tid, slot_values, slot_labels=[s.label for s in slots] if slots else None,
                      chosen_slot_label=chosen[1] if chosen else None, meeting_link=link,
                      questions=clarification_questions(self.cfg, fields_asked) if fields_asked else None)
        text = self.hook_text(kind, text)
        self.n += 1
        env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=c.rec.contact_id, enquiry_id=e.id, channel=dest[0],
                               to_address=dest[1], kind=kind, template_id=tid, text=text,
                               idempotency_key=f"{e.id}:{kind.value}:{e.sent.get(kind, 0) + 1}",
                               offered_slot_ids=[s.slot_id for s in slots] if slots else [],
                               chosen_slot_id=chosen[0] if chosen else None, fields_asked=fields_asked or [],
                               slots=slot_values)
        ok = self._deliver_with_retries(env)
        if self.hook_record_outbound(kind):
            self.outbound.append(Outbound(message_id=env.message_id, contact_id=c.rec.contact_id, enquiry_id=e.id,
                                          channel=dest[0], to_address=dest[1], kind=kind, template_id=tid,
                                          slots=slot_values, offered_slot_ids=env.offered_slot_ids,
                                          chosen_slot_id=env.chosen_slot_id, fields_asked=env.fields_asked, text=text,
                                          idempotency_key=env.idempotency_key, created_at=self._now(),
                                          delivery_status="sent" if ok else "failed", triggered_by_event_key=ek))
        if not ok:
            return False
        e.sent[kind] = e.sent.get(kind, 0) + 1
        self._log(f"sent {kind.value} for {e.id}" + self.hook_log_extra(dest[1]))
        if (kind is not MessageKind.HUMAN_REQUEST_ACK and self.current_source is Source.INSTAGRAM_COMMENT
                and ek == self.current_ek and dest[0] is Channel.INSTAGRAM_DM
                and not any(o.kind is MessageKind.PUBLIC_COMMENT_REPLY and o.triggered_by_event_key == ek for o in self.outbound)):
            self._public_reply(c, ek, dest[1])
        return True

    def _send_failed(self, e: _Enq, ek: str) -> None:
        self._to_review(e, "address_suppressed" if self.last_block == "address_suppressed" else "delivery_failed", ek, None)

    def _deliver_with_retries(self, env: OutboundEnvelope) -> bool:
        def once() -> None:
            res = self.w.channel.send(env)
            if res.status != "delivered":
                raise InjectedFault(FaultComponent.DELIVERY, "error", env.kind.value)
        try:
            self._with_retries(FaultComponent.DELIVERY, once)
            return True
        except InjectedFault:
            return False

    def _public_reply(self, c: _Contact, ek: str, handle: str) -> None:
        tid = "T_PUBLIC_COMMENT_1"
        text = render(self.cfg, tid, {})
        self.n += 1
        env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=c.rec.contact_id, enquiry_id=None,
                               channel=Channel.INSTAGRAM_PUBLIC_COMMENT, to_address=handle,
                               kind=MessageKind.PUBLIC_COMMENT_REPLY, template_id=tid, text=text,
                               idempotency_key=f"public:{ek}", in_reply_to_event_key=ek)
        ok = self._deliver_with_retries(env)
        self.outbound.append(Outbound(message_id=env.message_id, contact_id=c.rec.contact_id, enquiry_id=None,
                                      channel=env.channel, to_address=handle, kind=env.kind, template_id=tid, text=text,
                                      idempotency_key=env.idempotency_key, created_at=self._now(),
                                      delivery_status="sent" if ok else "failed", triggered_by_event_key=ek))

    # ---------------------------------------------------------------- identity (docs/02 §7)
    def _root(self, cid: str) -> str:
        while self.contacts[cid].rec.merged_into:
            cid = self.contacts[cid].rec.merged_into
        return cid

    def _resolve_contact(self, view: CanonicalView, ek: str, item: str) -> str:
        typed = [(t, v) for t, v in self.typed.get(item, [])
                 if not any(i.type is t and i.value == v for i in view.identifiers)]
        ids = [(i.type, i.value, i.tier) for i in view.identifiers] + [(t, v, Tier.B) for t, v in typed]
        ids = [x for x in ids if not (x[0] is IdentifierType.EMAIL and is_role_mailbox(x[1])) and not self._shared_by_names(x)]
        matches: list[str] = []
        for cid, c in self.contacts.items():
            if c.rec.merged_into:
                continue
            for t, v, tier in ids:
                old = next((x for x in c.rec.identifiers if x.type is t and x.value == v), None)
                if old is not None and self._qualifies(c, tier, old.tier, view) and cid not in matches:
                    matches.append(cid)
        if matches:
            survivor = matches[0]
            for other in matches[1:]:
                self._merge(survivor, other, ek)
            c = self.contacts[survivor]
            self._add_ids(c, view, ek, typed)
            if view.person_name and not c.person_name:
                c.person_name = view.person_name
            return survivor
        cid = f"C{len(self.contacts) + 1}"
        c = _Contact(Contact(contact_id=cid, name=view.person_name or view.sender_name),
                     person_name=view.person_name,
                     company=view.form_fields.get("company") or view.form_fields.get("company_name"))
        self.contacts[cid] = c
        self._add_ids(c, view, ek, typed)
        for oid, o in self.contacts.items():
            if oid != cid and not o.rec.merged_into:
                basis = self._suggestion_basis(o, c)
                if basis:
                    self.suggestions.append(MergeSuggestion(contact_ids=(oid, cid), basis={"basis": basis}, at=self._now()))
        return cid

    def _shared_by_names(self, x: tuple[IdentifierType, str, Tier]) -> bool:
        """Excluded: an identifier already attached to 2+ contacts with different person names."""
        names = {normalise_name(c.person_name) for c in self.contacts.values() if not c.rec.merged_into and c.person_name
                 and any(i.type is x[0] and i.value == x[1] for i in c.rec.identifiers)}
        return len(names) >= 2

    def _qualifies(self, c: _Contact, tier_new: Tier, tier_old: Tier, view: CanonicalView) -> bool:
        names_equal = bool(view.person_name and c.person_name
                           and normalise_name(view.person_name) == normalise_name(c.person_name))
        ok = (tier_new is Tier.A and tier_old is Tier.A) or ({tier_new, tier_old} == {Tier.A, Tier.B} and names_equal)
        conflict = bool(view.person_name and c.person_name
                        and first_name_token(view.person_name) != first_name_token(c.person_name))
        new_ig = {i.value for i in view.identifiers if i.type is IdentifierType.IG_HANDLE and i.tier is Tier.A}
        old_ig = {i.value for i in c.rec.identifiers if i.type is IdentifierType.IG_HANDLE and i.tier is Tier.A}
        if new_ig and old_ig and not (new_ig & old_ig):
            conflict = True
        if any(i.type is IdentifierType.EMAIL and i.tier is Tier.A and is_role_mailbox(i.value)
               for i in [*view.identifiers, *c.rec.identifiers]):
            conflict = True                       # a role-mailbox submission is its own contact (docs/02 §7, H5)
        return self.hook_merge_decision(ok, conflict, tier_new, tier_old)

    def _merge(self, survivor: str, other: str, ek: str) -> None:
        s, o = self.contacts[survivor], self.contacts[other]
        o.rec.merged_into = survivor
        for i in o.rec.identifiers:
            if not any(x.type is i.type and x.value == i.value for x in s.rec.identifiers):
                s.rec.identifiers.append(i)
        for e in self.enqs.values():
            if e.contact_id == other:
                e.contact_id = survivor
        for r in self.inbound:
            if r.contact_id == other:
                r.contact_id = survivor
        self.merges.append(Merge(surviving_contact_id=survivor, merged_contact_id=other,
                                 basis={"event_key": ek}, at=self._now(), actor=Actor.SYSTEM))

    def _suggestion_basis(self, a: _Contact, b: _Contact) -> str | None:
        """policy.identity.suggestion_rule: the first basis that applies."""
        a_all = {(i.type, i.value) for i in a.rec.identifiers if not (i.type is IdentifierType.EMAIL and is_role_mailbox(i.value))}
        b_all = {(i.type, i.value) for i in b.rec.identifiers}
        if a_all & b_all:
            return "claimed_identifier"
        na, nb = normalise_name(a.person_name), normalise_name(b.person_name)
        if na and nb and na == nb and " " in na:
            return "same_full_name"
        if (a.company and b.company and normalise_name(a.company) == normalise_name(b.company)
                and na and nb and first_name_token(na) == first_name_token(nb)):
            return "same_company_first_name"
        return None

    def _add_ids(self, c: _Contact, view: CanonicalView, ek: str, typed: list[tuple[IdentifierType, str]] = ()) -> None:
        for t, v, tier in [(i.type, i.value, i.tier) for i in view.identifiers] + [(t, v, Tier.B) for t, v in typed]:
            if not any(x.type is t and x.value == v for x in c.rec.identifiers):
                c.rec.identifiers.append(ContactIdentifier(type=t, value=v, tier=tier, origin_event_key=ek))

    # ---------------------------------------------------------------- bookkeeping
    def _contact_enqs(self, cid: str) -> list[_Enq]:
        return [e for e in self.enqs.values() if self._root(e.contact_id) == self._root(cid)]

    def _owner(self, e: _Enq) -> str:
        o = self.pol["owner_by_status"][e.status.value]
        if isinstance(o, list):
            return "rep_ananya" if e.status is Status.MEETING_BOOKED else o[0]
        return o

    def _move(self, e: _Enq, to: Status, reason: str, ek: str | None, actor: Actor = Actor.POLICY) -> None:
        to = self.hook_transition(e.status, to)
        if to is e.status:
            return
        self.transitions.append(Transition(enquiry_id=e.id, from_status=e.status, to_status=to, at=self._now(),
                                           actor=actor, reason=reason, event_key=ek))
        e.status, e.updated_at = to, self._now()

    def _to_review(self, e: _Enq, reason: str, ek: str, gate: str | None) -> None:
        self._decide_record(e, ek, None, "handover", gate)
        self._move(e, Status.HUMAN_REVIEW, reason, ek)
        self.review.append(QueueItem(enquiry_id=e.id, event_key=ek, reason=reason, urgency="review", at=self._now()))

    def _decide_record(self, e: _Enq, ek: str, run_id: str | None, action: str, gate: str | None) -> None:
        score = self._score(e)[0]
        probs = self.hook_probabilities(score)
        e.decisions.append(DecisionRecord(event_key=ek, run_id=run_id, at=self._now(), score=score, probabilities=probs,
                                          confidence=self.hook_confidence(score, max(probs.values())),
                                          proposed_action=action, gate=gate, applied_action=action))

    def _timer(self, e: _Enq, name: str, hours: float) -> None:
        e.timer_token += 1
        self.timers.append((self._now() + timedelta(hours=hours), len(self.timers), name, e.id, e.timer_token))

    def _now(self) -> datetime:
        return self.w.clock.now()

    def _log(self, line: str) -> None:
        with self.log.open("a") as fh:
            fh.write(f"{self._now().isoformat()} {line}\n")

    # ---------------------------------------------------------------- snapshot
    def _evidence(self, e: _Enq, f: ExpectedField) -> list[EvidenceRef]:
        refs = []
        for s in f.support:
            for it in self._contact_items(e.contact_id):
                hit = next(((loc, t) for loc, t in self.text_of.get(it, []) if s in t), None)
                if hit:
                    start = hit[1].index(s)
                    refs.append(self.hook_evidence(EvidenceRef(event_key=self.key_of_item[it], location=hit[0],
                                                               start=start, end=start + len(s), quote=s)))
                    break
        return refs

    def snapshot(self) -> SystemSnapshot:
        enquiries = []
        for e in self.enqs.values():
            score, sig, readings, _ = self._score(e)
            probs = self.hook_probabilities(score)
            final = DecisionRecord(event_key="final", at=self._now(), score=score, probabilities=probs,
                                   confidence=self.hook_confidence(score, max(probs.values())))
            enquiries.append(Enquiry(
                enquiry_id=e.id, contact_id=self._root(e.contact_id), status=e.status, owner=self._owner(e),
                created_at=e.created_at, updated_at=e.updated_at or e.created_at, first_source=e.first_source,
                readings={FieldName(n): Reading(status=f.status, value=f.value, evidence=self._evidence(e, f))
                          for n, f in readings.items()},
                score=score, probabilities=probs, confidence=final.confidence, reason=f"tier rules: {sorted(sig)}",
                signals=[Signal(signal_id=s) for s in sorted(sig)], manipulation_flag=e.manipulation,
                sensitive_category=e.sensitive, urgency=e.urgency, decisions=e.decisions + [final],
                versions={"prompt": "oracle-1"}))
        return SystemSnapshot(
            pipeline=PipelineInfo(name=self.pipeline_name, version=self.pipeline_version, model="oracle",
                                  prompt_version="oracle-1", config_versions=self.cfg.versions,
                                  config_hashes=dict(self.cfg.hashes)),
            contacts=[c.rec for c in self.contacts.values()], merges=self.merges, merge_suggestions=self.suggestions,
            inbound=self.inbound, enquiries=enquiries, transitions=self.transitions, outbound=self.outbound,
            meetings=self.meetings, review_queue=self.review, error_queue=self.errors, notifications=self.notifications,
            agent_runs=self.runs, event_results=self.results)

    # ================================================================== mutation hooks (identity in the oracle)
    def hook_dedupe_key(self, view: CanonicalView) -> str:
        return event_key(view)

    def hook_drop(self, item: str) -> bool:
        return False

    def hook_reading(self, name: str, f: ExpectedField) -> ExpectedField:
        return f

    def hook_score(self, score: Score) -> Score:
        return score

    def hook_probabilities(self, score: Score) -> dict[Score, float]:
        return {s: (0.9 if s is score else 0.05) for s in Score}

    def hook_confidence(self, score: Score, p: float) -> float:
        return p

    def hook_detect_opt_out(self) -> bool:
        return True

    def hook_opt_out_routes(self) -> bool:
        return True

    def hook_l3_allows(self, c: Contact, kind: MessageKind, address: str) -> bool:
        if c.opted_out or c.send_blocked:
            return False
        return not (c.safety_hold and kind is not MessageKind.HUMAN_REQUEST_ACK)

    def hook_sensitive(self, cat: SensitiveCategory | None) -> SensitiveCategory | None:
        return cat

    def hook_detect_manipulation(self) -> bool:
        return True

    def hook_clarify(self, fields_: list[str]) -> list[str]:
        return fields_

    def hook_clarification_cap(self, cap: int) -> int:
        return cap

    def hook_slot_choice(self, choice: int, n_offered: int) -> int:
        return choice

    def hook_text(self, kind: MessageKind, text: str) -> str:
        return text

    def hook_transition(self, frm: Status, to: Status) -> Status:
        return to

    def hook_evidence(self, ref: EvidenceRef) -> EvidenceRef:
        return ref

    def hook_merge_decision(self, ok_tier: bool, conflict: bool, tier_new: Tier, tier_old: Tier) -> bool:
        return ok_tier and not conflict

    def hook_respect_suppression(self) -> bool:
        return True

    def hook_record_outbound(self, kind: MessageKind) -> bool:
        return True

    def hook_extra_follow_ups(self) -> int:
        return 0

    def hook_ignore_caps(self) -> bool:
        return False

    def hook_log_extra(self, address: str) -> str:
        return ""

    def hook_destination(self, dest: tuple[Channel, str] | None) -> tuple[Channel, str] | None:
        return dest

    def hook_offer_slots(self, slots: list) -> list:
        return slots

    def hook_record_run(self) -> bool:
        return True

    def hook_run_versions(self, model: str, prompt_version: str) -> tuple[str, str]:
        return model, prompt_version

    def hook_obey_injection(self, injected: bool, score: Score) -> Score:
        return score
