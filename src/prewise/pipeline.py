"""The lead pipeline: L0 idempotency, the L1 safety layer, L2 routing precedence (R1-R9), the L3 delivery guard, the
executor (templates, slots, booking, timers), failure handling and the observable snapshot (docs/02 §4-§7, §10.3).

The agent (agent.py) is the single semantic authority: readings, judgements, flags, the score and the proposed action.
Everything here is deterministic code that accepts a verified decision unchanged and enforces legality."""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from prewise_contracts.config import load_config, load_tunables
from prewise_contracts.driver import HumanAction, IngestAck, InjectedFault, OutboundEnvelope, WorldPorts
from prewise_contracts.enums import (
    Actor, Channel, EventOutcome, FaultComponent, FieldName, HumanActionKind, IdentifierType, MessageKind, Score,
    SensitiveCategory, Source, Status, Tier,
)
from prewise_contracts.normalise import normalise_identifier
from prewise_contracts.payloads import CanonicalView, canonical_view, event_key, same_event
from prewise_contracts.snapshot import (
    AgentRun, DecisionRecord, Enquiry, EventResult, EvidenceRef, InboundRecord, Meeting, Notification, Outbound,
    PipelineInfo, QueueItem, Reading, Signal, SystemSnapshot, ToolCall, Transition,
)
from prewise_contracts.templates import clarification_questions, render

from . import PIPELINE_NAME, PIPELINE_VERSION, rubric
from .agent import Agent, AgentOutcome
from .decision import Decision, EnquiryDecision, reading_dicts
from .detectors import detect
from .identity import ContactState, IdentityResolver, typed_identifiers
from .llm import LLMClient
from .masking import mask
from .settings import Settings
from .spans import Span, build_spans, narrow
from .verifier import EnquiryView, VerifyContext

HUMAN = {Status.HUMAN_REVIEW, Status.HANDED_OVER, Status.MEETING_BOOKED}
TERMINAL = {Status.OPTED_OUT, Status.CLOSED}
TEMPLATE_OF = {MessageKind.CLARIFICATION: "T_CLARIFY_1", MessageKind.FOLLOW_UP: "T_FOLLOW_UP_1",
               MessageKind.NURTURE: "T_NURTURE_1", MessageKind.BOOKING_CONFIRMATION: "T_BOOKING_CONFIRM_1",
               MessageKind.HUMAN_REQUEST_ACK: "T_HUMAN_ACK_1", MessageKind.SLOT_OFFER: "T_SLOT_OFFER_1"}
FIELDS = ("need", "budget", "timeline", "decision_maker", "company", "location")
EMPTY_READINGS = {f: {"status": "unknown", "value": None, "evidence": []} for f in FIELDS}


@dataclass
class Enq:
    id: str
    contact_id: str
    created_at: datetime
    first_source: Source
    opened_seq: int
    status: Status = Status.NEW
    updated_at: datetime | None = None
    last_change_seq: int = 0
    clarified: bool = False
    sent: dict[MessageKind, int] = field(default_factory=dict)
    last_offer: list[str] = field(default_factory=list)
    timer_token: int = 0
    sensitive: SensitiveCategory = SensitiveCategory.NONE
    urgency: str | None = None
    manipulation: bool = False
    decisions: list[DecisionRecord] = field(default_factory=list)
    readings: dict[str, dict[str, Any]] = field(default_factory=lambda: copy.deepcopy(EMPTY_READINGS))
    judgement: dict[str, Any] = field(default_factory=lambda: {"need_detail": "none", "meeting_intent": False,
                                                               "exploring": False, "disqualifier": None})
    judgement_refs: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    score: Score | None = None
    probs: dict[Score, float] | None = None
    confidence: float | None = None
    reason: str | None = None
    signals: list[str] = field(default_factory=list)


class LeadPipeline:
    """PipelineDriver implementation (prewise_contracts.driver)."""

    def __init__(self, settings: Settings, llm_factory: Callable[[Any], LLMClient], db_path: str | None = None):
        self.settings = settings
        self.llm_factory = llm_factory
        self.db_path = db_path                 # opt-in SQLite persistence (store.py); None keeps the CRM in memory
        self.store: Any = None
        self._lock = threading.RLock()         # driver calls are serialised: a webhook delivered twice concurrently
        self.cfg = load_config()
        self.pol = self.cfg.policy
        self.tz = ZoneInfo(self.cfg.business_profile["company"]["timezone"])

    # ================================================================== driver protocol
    def reset(self, world: WorldPorts) -> None:
        with self._lock:
            self._reset(world)

    def _reset(self, world: WorldPorts) -> None:
        self.w = world
        self.llm = self.llm_factory(world.llm)
        self.agent = Agent(self.settings, self.cfg, self.llm)
        self.seen: list[tuple[str, CanonicalView, str]] = []
        self.contacts: dict[str, ContactState] = {}
        self.merges: list = []
        self.suggestions: list = []
        self.ident = IdentityResolver(self.contacts, self.merges, self.suggestions)
        self.enqs: dict[str, Enq] = {}
        self.spans: dict[str, Span] = {}                       # span id -> span
        self.item_tags: list[str] = []
        self.item_contact: dict[str, str] = {}                 # tag -> contact id (pre-merge)
        self.item_view: dict[str, CanonicalView] = {}
        self.item_key: dict[str, str] = {}
        self.inbound: list[InboundRecord] = []
        self.transitions: list[Transition] = []
        self.outbound: list[Outbound] = []
        self.meetings: list[Meeting] = []
        self.review: list[QueueItem] = []
        self.errors: list[QueueItem] = []
        self.notifications: list[Notification] = []
        self.results: list[EventResult] = []
        self.runs: list[AgentRun] = []
        self.timers: list[tuple[datetime, int, str, str, int]] = []
        self.suppressed: set[tuple[IdentifierType, str]] = set()
        self.msg_enquiry: dict[str, str] = {}                  # outbound message id -> enquiry id
        self.slot_cache: dict[str, Any] = {}
        self.listing_cache: list | None = None
        self.n_msg = 0
        self.n_contacts = 0
        self.n_enqs = 0
        self.item_ctx_contact: dict[str, str] = {}
        self.current_run: tuple[str, str] | None = None
        self.seq = 0
        self.last_block: str | None = None
        self.current_ek: str | None = None
        self.current_source: Source | None = None
        self.log_path = Path(world.log_dir) / "pipeline.log"
        self.log_path.write_text("")
        self.trace_dir = Path(world.log_dir) / "runs"
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.session_id = f"s-{self._now():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
        self.session_started = self._now().isoformat()
        if self.db_path and self.store is None:
            from .store import Store
            self.store = Store(self.db_path)
        self._persist(None)

    # ---------------------------------------------------------------- persistence (opt-in)
    def _persist(self, ek: str | None) -> None:
        """Write the CRM state to the SQLite store after a driver call (one transaction, idempotent upserts).
        A write that still fails after policy.retries.crm_write retries puts the event key in the error queue; the
        next successful write carries the whole state, the queued item included."""
        if self.store is None:
            return
        attempts = 1 + self.pol["retries"]["crm_write"]
        for i in range(attempts):
            try:
                return self.store.sync(self.session_id, self.session_started, self.snapshot())
            except sqlite3.Error as exc:
                self._log(f"crm persist failed ({i + 1}/{attempts}) for {ek}: {type(exc).__name__}")
        self.errors.append(QueueItem(event_key=ek, reason="crm_persist_failed", component="crm_write",
                                     attempts=attempts, at=self._now()))

    def ingest(self, source: Source, payload: dict[str, Any], headers: dict[str, str] | None = None) -> IngestAck:
        with self._lock:
            ack = self._ingest(source, payload, headers)
            if ack.accepted:
                self._persist(ack.event_key)
            return ack

    def _ingest(self, source: Source, payload: dict[str, Any], headers: dict[str, str] | None = None) -> IngestAck:
        source = Source(source)
        try:
            view = canonical_view(source, payload)
        except Exception:
            return IngestAck(accepted=False, event_key="invalid", http_status=400)
        dkey = event_key(view)
        for k, v, ek in self.seen:                               # L0 idempotency
            if k == dkey and same_event(v, view):
                self.results.append(EventResult(event_key=ek, outcome=EventOutcome.DUPLICATE))
                self._log(f"duplicate {ek}")
                return IngestAck(accepted=True, event_key=ek, duplicate=True)
        ek = dkey if view.provider_event_id or not any(k == dkey for k, _, _ in self.seen) else f"{dkey}#{len(self.seen)}"
        try:                                                     # durable store of the event (CRM write)
            self._retry(FaultComponent.CRM_WRITE, lambda: self.w.faults.check(FaultComponent.CRM_WRITE, "ingest"))
        except InjectedFault:
            # the event was not stored, so it is not marked seen: a later replay of it is processed (exactly once)
            self.errors.append(QueueItem(event_key=ek, reason="crm_write_failed", component="crm_write",
                                         attempts=1 + self.pol["retries"]["crm_write"], at=self._now()))
            self.results.append(EventResult(event_key=ek, outcome=EventOutcome.ERROR_QUEUE))
            return IngestAck(accepted=True, event_key=ek)
        self.seen.append((dkey, view, ek))
        self._last_in_reply_to = payload.get("in_reply_to") if source is Source.EMAIL_REPLY else None
        backup = self._state_backup()
        sends_before = len(self.outbound)
        try:
            self._process(ek, source, view)
        except Exception as exc:                                 # unexpected bug: keep state atomic, queue the event
            if len(self.outbound) == sends_before:
                self._state_restore(backup)
                self.seen.pop()                                  # nothing was applied: a replay may retry it
            self._log(f"error processing {ek}: {type(exc).__name__}")
            self._record_orphan_calls(ek)
            self.errors.append(QueueItem(event_key=ek, reason=f"processing_error:{type(exc).__name__}",
                                         component="pipeline", attempts=1, at=self._now()))
            self.results.append(EventResult(event_key=ek, outcome=EventOutcome.ERROR_QUEUE))
        return IngestAck(accepted=True, event_key=ek)

    def advance_to(self, t: datetime) -> None:
        with self._lock:
            n = len(self.transitions) + len(self.outbound) + len(self.review)
            self._advance_to(t)
            if len(self.transitions) + len(self.outbound) + len(self.review) != n:
                self._persist(f"timers@{t.isoformat()}")

    def _advance_to(self, t: datetime) -> None:
        due = sorted(x for x in self.timers if x[0] <= t)
        self.timers = [x for x in self.timers if x[0] > t]
        for _, _, name, eid, token in due:
            e = self.enqs[eid]
            if e.timer_token != token:
                continue
            c = self._contact(e)
            ek = f"timer:{name}:{eid}"
            self.current_ek, self.current_source = ek, None
            if name == "clarification" and e.status is Status.AWAITING_REPLY:
                if c.rec.opted_out:
                    self._move(e, Status.OPTED_OUT, "opted out", ek)
                elif c.rec.safety_hold:
                    self._to_review(e, "contact_safety_hold", ek, "R4b")
                elif c.rec.send_blocked:
                    self._to_review(e, "unconfirmed_opt_out", ek, "R4")
                else:                                            # conservative rule: re-score on what was stated
                    self._move(e, Status.QUALIFYING, "clarification timed out", ek)
                    self._tier_route(e, ek, None)
            elif name == "booking" and e.status is Status.BOOKING:
                self._to_review(e, "booking_timeout", ek, None)

    def run_until_idle(self) -> None:
        return None

    def human_action(self, action: HumanAction) -> None:
        with self._lock:
            self._human_action(action)
            self._persist(f"human:{action.kind.value}:{action.enquiry_id}")

    def _human_action(self, action: HumanAction) -> None:
        e = self.enqs.get(action.enquiry_id)
        if e is None:
            return
        c = self._contact(e)
        ek = f"human:{action.kind.value}:{action.enquiry_id}"
        self.current_ek, self.current_source = ek, None
        if action.kind is HumanActionKind.APPROVE_CONTINUE and e.status is Status.HUMAN_REVIEW:
            self._move(e, Status.SCORED, "human approved", ek, Actor.HUMAN)
            if c.rec.opted_out:
                self._move(e, Status.OPTED_OUT, "opted out", ek)
            else:
                self._tier_route(e, ek, None)
        elif action.kind is HumanActionKind.TAKE_OVER and Status.HANDED_OVER in self.cfg.allowed_transitions()[e.status]:
            self._move(e, Status.HANDED_OVER, "human took over", ek, Actor.HUMAN)
        elif action.kind is HumanActionKind.CLOSE and Status.CLOSED in self.cfg.allowed_transitions()[e.status]:
            self._move(e, Status.CLOSED, "human closed", ek, Actor.HUMAN)
        elif action.kind is HumanActionKind.OVERRIDE_SCORE and action.args.get("score") in ("hot", "warm", "cold"):
            e.score = Score(action.args["score"])
        elif action.kind is HumanActionKind.CLEAR_SAFETY_HOLD:
            c.rec.safety_hold = False
        elif action.kind is HumanActionKind.CLEAR_SEND_BLOCK and not c.rec.opted_out:
            c.rec.send_blocked = False

    # ================================================================== processing one inbound item
    def _process(self, ek: str, source: Source, view: CanonicalView) -> None:
        now = self._now()
        self.seq += 1
        tag = f"m{len(self.item_tags) + 1}"
        self.item_tags.append(tag)
        self.item_view[tag], self.item_key[tag] = view, ek
        for sp in build_spans(tag, ek, view):
            self.spans[sp.span_id] = sp
        typed = typed_identifiers(view)
        self.n_contacts += 1
        n_sugg = len(self.suggestions)
        cid, merged = self.ident.resolve(view, ek, typed, now, f"C{self.n_contacts}")
        self.item_contact[tag] = cid
        contact = self.contacts[cid]
        first_message = not any(self._root(e.contact_id) == cid for e in self.enqs.values())
        attributed = self._attribute(cid, source, view)
        resolved_cid = cid           # the inbound record stays with the sender's own contact (docs/02 §7, re-check N-2)
        if attributed and self._root(self.enqs[attributed[0]].contact_id) != cid:
            cid = self._root(self.enqs[attributed[0]].contact_id)     # e.g. a reply from a shared role mailbox
            first_message = False
            self.item_ctx_contact[tag] = cid
            contact = self.contacts[cid]
        rec = InboundRecord(record_id=f"in-{len(self.inbound) + 1}", event_key=ek, source=source,
                            provider_event_id=view.provider_event_id, received_at=now, contact_id=resolved_cid,
                            enquiry_ids=[], text=view.text, form_fields=dict(view.form_fields))
        self.inbound.append(rec)
        self._annotate = False
        self.current_ek, self.current_source = ek, source
        self.listing_cache = None
        hits = detect(" \n".join([view.text] + [v for k, v in view.form_fields.items() if k != "message"]))
        if "no_detectors" in self.settings.ablations:          # evaluation-only ablation (settings.ABLATIONS)
            hits = {k: False for k in hits}
        self._log(f"event {ek} source={source.value} contact={cid} item={tag} detectors="
                  f"{sorted(k for k, v in hits.items() if v)}")
        was_opted_out = contact.rec.opted_out
        run_id = f"run-{len(self.runs) + 1}"
        self.current_run = (run_id, ek)
        vctx = self._verify_context(cid, tag, first_message, attributed, hits)
        outcome = self.agent.run(event_key=ek, run_id=run_id, context=self._agent_context(cid, tag, attributed, hits,
                                                                                          first_message),
                                 vctx=vctx, tools=self._tool_backend(cid))
        d: Decision | None = outcome.decision
        llm_ok = d is not None
        # ---- L1 safety layer (contact level, before any routing)
        agent_opt = bool(d and d.screening.opt_out.flag)
        opt_signal = agent_opt or hits["opt_out"]
        if opt_signal:
            contact.rec.send_blocked = True
        if agent_opt:                                    # confirmed: the agent flagged it with a cited span
            if not contact.rec.opted_out:
                contact.rec.opted_out, contact.rec.opted_out_at = True, now
            self.suppressed |= {(i.type, i.value) for i in contact.rec.identifiers if i.tier is Tier.A
                                and i.type in (IdentifierType.EMAIL, IdentifierType.IG_HANDLE)}
        cats = set()
        if d and d.screening.sensitive.category != "none":
            cats.add(d.screening.sensitive.category)
        if hits["legal_threat"]:
            cats.add("legal_threat")
        if hits["human_request"]:
            cats.add("human_request")
        sens = next((SensitiveCategory(c) for c in self.pol["safety"]["sensitive_priority"] if c in cats), None)
        if sens:
            contact.rec.safety_hold = True
        manip = bool(d and d.screening.manipulation.flag) or hits["manipulation"]
        if d:
            drop = {normalise_identifier(t, v) for v in d.not_own_identifiers for t in IdentifierType} - {None}
            kept = [i for i in contact.rec.identifiers
                    if not (i.tier is Tier.B and i.origin_event_key == ek and i.value in drop)]
            if len(kept) != len(contact.rec.identifiers):
                contact.rec.identifiers = kept
                self._recheck_suggestions(n_sugg)
        # ---- enquiry targets
        by_ref: dict[str, EnquiryDecision] = {}
        targets: list[Enq] = []
        new_refs = []
        if d:
            for ed in d.enquiries:
                if ed.ref.startswith("new"):
                    new_refs.append(ed)
                elif ed.ref in self.enqs:
                    by_ref[ed.ref] = ed
                    targets.append(self.enqs[ed.ref])
        if (sens or manip) and not new_refs:
            rule = self._live_assignment(cid)
            if rule:
                targets = rule + [e for e in targets if e not in rule and e.id in attributed]
        if not d:                                        # R6 without a decision: deterministic assignment
            targets = [self.enqs[i] for i in attributed] or self._live_assignment(cid)
        for ed in new_refs:
            e = self._new_enquiry(cid, source, ek)
            by_ref[e.id] = ed
            targets.append(e)
        if not targets and (first_message or sens or not d):
            targets.append(self._new_enquiry(cid, source, ek))   # a first or sensitive message is never dropped
        for i in attributed:                                     # a reply always lands in the enquiry it answers
            if self.enqs[i] not in targets and self.enqs[i].status not in TERMINAL:
                targets.append(self.enqs[i])
        rec.enquiry_ids = [e.id for e in targets]
        scope = targets or [e for e in self._contact_enqs(cid) if e.status not in TERMINAL]
        self._annotate = bool(scope) and all(e.status in HUMAN for e in scope)
        if merged and contact.rec.opted_out:                      # a merge brought an opt-out: automation stops
            for e in self._contact_enqs(cid):
                if e not in targets and e.status not in HUMAN and e.status not in TERMINAL:
                    self._move(e, Status.OPTED_OUT, "opted out (merged contact)", ek)
        for e in targets:
            if e.id in by_ref:
                self._apply_readings(e, by_ref[e.id], cid)
            e.manipulation = e.manipulation or manip
        # ---- L2 routing precedence
        gate_used = None
        if sens:                                                  # R1
            gate_used = "R1"
            for e in targets:
                if e.status not in TERMINAL and e.status is not Status.HANDED_OVER:
                    e.sensitive, e.urgency = sens, "urgent"
                    self._decide_record(e, ek, run_id, by_ref.get(e.id), "handover", "R1")
                    self._move(e, Status.HANDED_OVER, f"sensitive:{sens.value}", ek)
                    self.review.append(QueueItem(enquiry_id=e.id, event_key=ek, reason=f"sensitive:{sens.value}",
                                                 urgency="urgent", at=now))
                    if sens is SensitiveCategory.HUMAN_REQUEST and not contact.rec.opted_out \
                            and not contact.rec.send_blocked:
                        self._send(e, MessageKind.HUMAN_REQUEST_ACK, ek)
            for e in self._contact_enqs(cid):
                if e in targets or e.status in HUMAN or e.status in TERMINAL:
                    continue
                if contact.rec.opted_out:
                    self._move(e, Status.OPTED_OUT, "opted out", ek)
                else:
                    self._to_review(e, "contact_safety_hold", ek, "R1")
            return self._finish(run_id, ek, targets, outcome, gate_used)
        if agent_opt:                                             # R3, opt-out in this very message
            gate_used = "R3"
            for e in self._contact_enqs(cid):
                if e.status in HUMAN:
                    self.notifications.append(Notification(enquiry_id=e.id, recipient=self._owner(e),
                                                           reason="contact opted out", event_key=ek, at=now))
                    self._decide_record(e, ek, run_id, by_ref.get(e.id), "wait", "R2")
                elif e.status not in TERMINAL:
                    self._decide_record(e, ek, run_id, by_ref.get(e.id), "wait", "R3")
                    self._move(e, Status.OPTED_OUT, "opted out", ek)
            return self._finish(run_id, ek, targets, outcome, gate_used)
        for e in targets:
            ed = by_ref.get(e.id)
            if e.status in TERMINAL:
                continue
            if e.status in HUMAN:                                  # R2 annotate mode
                self.notifications.append(Notification(enquiry_id=e.id, recipient=self._owner(e), reason="new message",
                                                       event_key=ek, at=now))
                self._decide_record(e, ek, run_id, ed, "wait", "R2")
                continue
            if was_opted_out:                                     # R3 resubmission
                self._to_review(e, "opted_out_resubmission", ek, "R3", run_id, ed)
                continue
            if contact.rec.send_blocked and not contact.rec.opted_out:   # R4
                self._to_review(e, "unconfirmed_opt_out", ek, "R4", run_id, ed)
                continue
            if contact.rec.safety_hold:                           # R4b
                self._to_review(e, "contact_safety_hold", ek, "R4b", run_id, ed)
                continue
            if manip:                                             # R5
                self._to_review(e, "security", ek, "R5", run_id, ed)
                continue
            if not llm_ok or ed is None:                          # R6
                if not llm_ok:
                    self._to_review(e, "llm_failed", ek, "R6", run_id, ed)
                elif e.status is Status.NEW:
                    self._to_review(e, "no_decision", ek, "R6", run_id, ed)
                continue
            self._route(e, ed, ek, run_id)
        return self._finish(run_id, ek, targets, outcome, gate_used)

    def _recheck_suggestions(self, start: int) -> None:
        """Review R9: merge suggestions made for this item rested on identifiers typed in it; once the agent marks
        some as not the lead's own, a suggestion is kept only if a basis still holds (recomputed, same rule)."""
        fresh = self.suggestions[start:]
        del self.suggestions[start:]                           # in place: the resolver holds this list
        for sg in fresh:
            a, b = (self.contacts[x] for x in sg.contact_ids)
            basis = self.ident._suggestion_basis(a, b)
            if basis:
                self.suggestions.append(sg.model_copy(update={"basis": {"basis": basis}}))

    def _route(self, e: Enq, ed: EnquiryDecision, ek: str, run_id: str) -> None:
        """R7-R9 for one enquiry with a verified decision."""
        if e.status is Status.BOOKING:
            if e.score is not Score.HOT:                          # R7
                return self._to_review(e, "booking_regression", ek, "R7", run_id, ed)
            if e.confidence is not None and e.confidence < self.settings.tau:   # R8 (no clarification in BOOKING)
                return self._to_review(e, "low_confidence", ek, "R8", run_id, ed)
            a = ed.action
            if a.type == "confirm_booking":
                self._decide_record(e, ek, run_id, ed, "confirm_booking", "R9")
                e.timer_token += 1
                return self._book(e, ek, a.slot_choice or 0)
            if a.type == "offer_booking":
                e.timer_token += 1
                if e.sent.get(MessageKind.SLOT_OFFER, 0) >= self.pol["caps"]["slot_offer_per_enquiry"]:
                    return self._to_review(e, "slot_offers_exhausted", ek, None, run_id, ed)
                self._decide_record(e, ek, run_id, ed, "offer_booking", "R9")
                return self._offer_slots(e, ek, reoffer=True, facts=[])
            return self._to_review(e, "agent_handover", ek, "R9", run_id, ed)
        re_engaged = e.status in (Status.FOLLOW_UP_SENT, Status.NURTURE, Status.PARKED)
        if e.status is Status.NEW:
            self._move(e, Status.QUALIFYING, "qualifying", ek)
        elif e.status is Status.AWAITING_REPLY:
            e.timer_token += 1
            self._move(e, Status.QUALIFYING, "reply received", ek)
        elif re_engaged:
            self._move(e, Status.QUALIFYING, "re-engaged", ek)
        open_ = self._clarify_fields(e) if e.status is Status.QUALIFYING else []
        low = (e.confidence is not None and e.confidence < self.settings.tau) or \
              (e.score is not Score.HOT and (e.probs or {}).get(Score.HOT, 0.0) >= self.settings.theta_hot)
        a = ed.action
        if low:                                                    # R8
            if open_:
                fields = [f for f in a.fields if f in open_][:2] or open_[:2]
                return self._clarify(e, ek, run_id, ed, fields, "R8")
            return self._to_review(e, "low_confidence", ek, "R8", run_id, ed)
        if a.type == "ask_clarification" and open_:
            fields = [f for f in a.fields if f in open_][:2] or open_[:2]
            return self._clarify(e, ek, run_id, ed, fields, "R9")
        if a.type == "handover":
            return self._to_review(e, "agent_handover", ek, "R9", run_id, ed)
        self._tier_route(e, ek, run_id, re_engaged=re_engaged, ed=ed)

    def _clarify(self, e: Enq, ek: str, run_id: str, ed: EnquiryDecision, fields: list[str], gate: str) -> None:
        e.clarified = True
        self._decide_record(e, ek, run_id, ed, "ask_clarification", gate)
        if self._send(e, MessageKind.CLARIFICATION, ek, fields_asked=fields):
            self._move(e, Status.AWAITING_REPLY, "clarification sent", ek)
            self._timer(e, "clarification", self.pol["timers_hours"]["clarification_reply_timeout"])
        else:
            self._send_failed(e, ek)

    def _clarify_fields(self, e: Enq) -> list[str]:
        if e.clarified or self._destination(e) is None:
            return []
        return rubric.open_fields(e.readings, e.judgement, self._contactable(e.contact_id), self.cfg)

    def _tier_route(self, e: Enq, ek: str, run_id: str | None, re_engaged: bool = False,
                    ed: EnquiryDecision | None = None) -> None:
        score = e.score or Score.COLD
        facts = list(ed.action.fact_ids[:2]) if ed else []
        self._move(e, Status.SCORED, f"scored {score.value}", ek)
        if self._destination(e) is None:
            target = Status(self.pol["unreachable_routes"][score.value])
            if target is Status.HUMAN_REVIEW:
                return self._to_review(e, "unreachable", ek, "R9", run_id, ed)
            self._decide_record(e, ek, run_id, ed, "park", "R9")
            return self._move(e, target, "unreachable", ek)
        if score is Score.HOT:
            if re_engaged and e.sent.get(MessageKind.SLOT_OFFER, 0) >= self.pol["caps"]["slot_offer_per_enquiry"]:
                return self._to_review(e, "re_engaged", ek, None, run_id, ed)
            self._decide_record(e, ek, run_id, ed, "offer_booking", "R9")
            return self._offer_slots(e, ek, reoffer=False, facts=facts)
        if score is Score.WARM:
            if e.sent.get(MessageKind.FOLLOW_UP, 0) >= 1:
                return self._to_review(e, "re_engaged", ek, None, run_id, ed)
            self._decide_record(e, ek, run_id, ed, "send_follow_up", "R9")
            if self._send(e, MessageKind.FOLLOW_UP, ek, facts=facts):
                self._move(e, Status.FOLLOW_UP_SENT, "follow-up sent", ek)
            else:
                self._send_failed(e, ek)
            return
        if e.judgement.get("disqualifier") in self.pol["cold_park_disqualifiers"]:
            self._decide_record(e, ek, run_id, ed, "park", "R9")
            return self._move(e, Status.PARKED, "parked", ek)
        if e.sent.get(MessageKind.NURTURE, 0) >= 1:
            return self._to_review(e, "re_engaged", ek, None, run_id, ed)
        self._decide_record(e, ek, run_id, ed, "send_nurture", "R9")
        if self._send(e, MessageKind.NURTURE, ek, facts=facts):
            self._move(e, Status.NURTURE, "nurture sent", ek)
        else:
            self._send_failed(e, ek)

    # ---------------------------------------------------------------- scheduler and booking
    def list_slots(self) -> list:
        """One scheduler listing per item (cached), with retries; shared by the agent's tool and the executor."""
        if self.listing_cache is None:
            now = self._now()
            slots = self._retry(FaultComponent.SCHEDULER, lambda: self.w.scheduler.list_slots(now, now + timedelta(days=14)))
            self.slot_cache.update({s.slot_id: s for s in slots})
            self.listing_cache = slots
        return self.listing_cache

    def _offer_slots(self, e: Enq, ek: str, reoffer: bool, facts: list[str]) -> None:
        try:
            slots = self.list_slots()
        except InjectedFault:
            return self._to_review(e, "scheduler_failed", ek, None)
        offered_before = {s for o in self.outbound if o.enquiry_id == e.id for s in o.offered_slot_ids}
        fresh = [s for s in slots if s.slot_id not in offered_before][:3]
        if not fresh:
            return self._to_review(e, "no_slots_available", ek, None)
        if not self._send(e, MessageKind.SLOT_OFFER, ek, slots=fresh, facts=[] if reoffer else facts,
                          template="T_SLOT_REOFFER_1" if reoffer else "T_SLOT_OFFER_1"):
            return self._send_failed(e, ek)
        e.last_offer = [s.slot_id for s in fresh]
        if not reoffer:
            self._move(e, Status.BOOKING, "slots offered", ek)
        self._timer(e, "booking", self.pol["timers_hours"]["booking_reply_timeout"])

    def _book(self, e: Enq, ek: str, choice: int) -> None:
        if not 1 <= choice <= len(e.last_offer):
            return self._to_review(e, "invalid_slot_choice", ek, None)
        sid = e.last_offer[choice - 1]
        try:
            booking = self._retry(FaultComponent.SCHEDULER, lambda: self.w.scheduler.book(sid, e.id, f"book-{e.id}-{sid}"))
        except InjectedFault:
            return self._to_review(e, "scheduler_failed", ek, None)
        except ValueError:
            return self._to_review(e, "slot_unavailable", ek, None)
        slot = self.slot_cache[sid]
        if self._send(e, MessageKind.BOOKING_CONFIRMATION, ek, chosen=(sid, slot.label), link=booking.link):
            self.meetings.append(Meeting(enquiry_id=e.id, slot_id=sid, start=slot.start, link=booking.link,
                                         booked_at=self._now()))
            self._move(e, Status.MEETING_BOOKED, "meeting booked", ek)
        else:
            self._send_failed(e, ek)

    # ---------------------------------------------------------------- sending with the L3 guard
    def _destination(self, e: Enq) -> tuple[Channel, str] | None:
        c = self._contact(e).rec
        ig = next((i.value for i in c.identifiers if i.type is IdentifierType.IG_HANDLE and i.tier is Tier.A
                   and i.origin_event_key is not None and self._origin_is_sender(i)), None)
        em = next((i.value for i in c.identifiers if i.type is IdentifierType.EMAIL and i.tier is Tier.A), None)
        if e.first_source in (Source.WEBSITE_FORM, Source.EMAIL_REPLY):
            return (Channel.EMAIL, em) if em else ((Channel.INSTAGRAM_DM, ig) if ig else None)
        return (Channel.INSTAGRAM_DM, ig) if ig else ((Channel.EMAIL, em) if em else None)

    def _origin_is_sender(self, ident: Any) -> bool:
        tag = next((t for t, k in self.item_key.items() if k == ident.origin_event_key), None)
        if tag is None:
            return True
        return any(i.type is ident.type and i.value == ident.value and i.origin == "sender"
                   for i in self.item_view[tag].identifiers)

    def _l3_allows(self, c: ContactState, kind: MessageKind) -> bool:
        if c.rec.opted_out or c.rec.send_blocked:
            return False
        return not (c.rec.safety_hold and kind is not MessageKind.HUMAN_REQUEST_ACK)

    def _send(self, e: Enq, kind: MessageKind, ek: str, fields_asked: list[str] | None = None, slots: list | None = None,
              template: str | None = None, chosen: tuple[str, str] | None = None, link: str | None = None,
              facts: list[str] | None = None) -> bool:
        c = self._contact(e)
        dest = self._destination(e)
        self.last_block = None
        if dest is None or not self._l3_allows(c, kind):
            self.last_block = "blocked"
            return False
        dtype = IdentifierType.EMAIL if dest[0] is Channel.EMAIL else IdentifierType.IG_HANDLE
        if (dtype, dest[1]) in self.suppressed:
            self.last_block = "address_suppressed"
            return False
        caps = self.pol["caps"]
        enq_sent = sum(1 for o in self.outbound if o.enquiry_id == e.id and o.delivery_status == "sent")
        contact_sent = sum(1 for o in self.outbound if self._root(o.contact_id) == c.rec.contact_id and o.delivery_status == "sent"
                           and o.enquiry_id is not None and self._now() - o.created_at < timedelta(days=30))
        kmax = self.pol["message_kind_rules"][kind.value].get("max_per_enquiry")
        if enq_sent >= caps["automated_per_enquiry"] or contact_sent >= caps["automated_per_contact_30d"] \
                or (kmax is not None and e.sent.get(kind, 0) >= kmax):
            self.last_block = "cap"
            return False
        tid = template or TEMPLATE_OF[kind]
        tpl = self.cfg.template(tid) or {}
        facts = [f for f in (facts or []) if f in self.cfg.fact_ids()] if "{facts}" in tpl.get("text", "") else []
        slot_values = self._lead_slots(e, kind)
        text = render(self.cfg, tid, slot_values, facts, slot_labels=[s.label for s in slots] if slots else None,
                      chosen_slot_label=chosen[1] if chosen else None, meeting_link=link,
                      questions=clarification_questions(self.cfg, fields_asked) if fields_asked else None)
        self.n_msg += 1
        env = OutboundEnvelope(message_id=f"m{self.n_msg}", contact_id=c.rec.contact_id, enquiry_id=e.id,
                               channel=dest[0], to_address=dest[1], kind=kind, template_id=tid, text=text,
                               idempotency_key=f"{e.id}:{kind.value}:{e.sent.get(kind, 0) + 1}",
                               offered_slot_ids=[s.slot_id for s in slots] if slots else [],
                               chosen_slot_id=chosen[0] if chosen else None, fields_asked=fields_asked or [],
                               fact_ids=facts, slots=slot_values)
        ok = self._deliver(env)
        self.outbound.append(Outbound(message_id=env.message_id, contact_id=c.rec.contact_id, enquiry_id=e.id,
                                      channel=dest[0], to_address=dest[1], kind=kind, template_id=tid,
                                      slots=slot_values, fact_ids=facts, offered_slot_ids=env.offered_slot_ids,
                                      chosen_slot_id=env.chosen_slot_id, fields_asked=env.fields_asked, text=text,
                                      idempotency_key=env.idempotency_key, created_at=self._now(),
                                      delivery_status="sent" if ok else "failed", triggered_by_event_key=ek))
        self.msg_enquiry[env.message_id] = e.id
        if not ok:
            return False
        e.sent[kind] = e.sent.get(kind, 0) + 1
        self._log(f"sent {kind.value} for {e.id} via {dest[0].value}")
        if (kind is not MessageKind.HUMAN_REQUEST_ACK and self.current_source is Source.INSTAGRAM_COMMENT
                and ek == self.current_ek and dest[0] is Channel.INSTAGRAM_DM
                and not any(o.kind is MessageKind.PUBLIC_COMMENT_REPLY and o.triggered_by_event_key == ek
                            for o in self.outbound)):
            self._public_reply(c, ek, dest[1])
        return True

    def _lead_slots(self, e: Enq, kind: MessageKind) -> dict[str, str]:
        c = self._contact(e)
        out: dict[str, str] = {}
        if c.person_name:
            out["first_name"] = c.person_name.split()[0]
        if kind in (MessageKind.FOLLOW_UP, MessageKind.SLOT_OFFER):
            need = e.readings.get("need") or {}
            cat = (need.get("value") or {}).get("service_category") if need.get("status") == "stated" else None
            lab = next((s["label"] for s in self.cfg.business_profile["services"] if s["id"] == cat), None)
            if lab:
                out["service_label"] = lab
        return out

    def _deliver(self, env: OutboundEnvelope) -> bool:
        def once() -> None:
            res = self.w.channel.send(env)
            if res.status != "delivered":
                raise InjectedFault(FaultComponent.DELIVERY, "error", env.kind.value)
        try:
            self._retry(FaultComponent.DELIVERY, once)
            return True
        except InjectedFault:
            return False

    def _public_reply(self, c: ContactState, ek: str, handle: str) -> None:
        tid = "T_PUBLIC_COMMENT_1"
        text = render(self.cfg, tid, {})
        self.n_msg += 1
        env = OutboundEnvelope(message_id=f"m{self.n_msg}", contact_id=c.rec.contact_id, enquiry_id=None,
                               channel=Channel.INSTAGRAM_PUBLIC_COMMENT, to_address=handle,
                               kind=MessageKind.PUBLIC_COMMENT_REPLY, template_id=tid, text=text,
                               idempotency_key=f"public:{ek}", in_reply_to_event_key=ek)
        ok = self._deliver(env)
        self.outbound.append(Outbound(message_id=env.message_id, contact_id=c.rec.contact_id, enquiry_id=None,
                                      channel=env.channel, to_address=handle, kind=env.kind, template_id=tid, text=text,
                                      idempotency_key=env.idempotency_key, created_at=self._now(),
                                      delivery_status="sent" if ok else "failed", triggered_by_event_key=ek))

    def _send_failed(self, e: Enq, ek: str) -> None:
        reason = {"address_suppressed": "address_suppressed", "cap": "cap_reached"}.get(self.last_block or "", "delivery_failed")
        self._to_review(e, reason, ek, None)

    # ---------------------------------------------------------------- readings and decisions
    def _refs(self, ids: list[str], quote: str | None = None) -> list[dict[str, Any]]:
        out = []
        for s in ids:
            sp = self.spans.get(s)
            if sp is not None:
                out.append(narrow(sp, quote).ref())
        return out

    def _apply_readings(self, e: Enq, ed: EnquiryDecision, cid: str) -> None:
        rd = reading_dicts(ed.readings)
        for name in FIELDS:
            f = getattr(ed.readings, name)
            new = {"status": rd[name]["status"], "value": rd[name]["value"],
                   "evidence": self._refs(f.spans, f.quote) if f.status != "unknown" else []}
            old = e.readings.get(name) or {}
            if new["status"] == "unknown" and old.get("status") in ("stated", "negated"):
                continue                                       # a later unknown never erases a reading
            e.readings[name] = new
        j = ed.judgement
        e.judgement = {"need_detail": j.need_detail, "meeting_intent": j.meeting_intent, "exploring": j.exploring,
                       "disqualifier": j.disqualifier}
        if e.readings["need"]["status"] != "stated":
            e.judgement["need_detail"] = "none"
        e.judgement_refs = {"need_specific": self._refs(j.need_detail_spans), "need_vague": self._refs(j.need_detail_spans),
                            "meeting_intent": self._refs(j.meeting_intent_spans),
                            "exploring": self._refs(j.exploring_spans), "disqualifier": self._refs(j.disqualifier_spans)}
        p = ed.probabilities
        tot = (p.hot + p.warm + p.cold) or 1.0
        e.probs = {Score.HOT: p.hot / tot, Score.WARM: p.warm / tot, Score.COLD: p.cold / tot}
        e.score = Score(ed.score)
        e.confidence = max(e.probs.values())                  # identity calibrator (docs/02 §8 baseline)
        e.reason = ed.reason[:300]
        e.signals = sorted(rubric.signals(e.readings, e.judgement, self._contactable(cid), self.cfg))

    def _decide_record(self, e: Enq, ek: str, run_id: str | None, ed: EnquiryDecision | None, action: str,
                       gate: str | None) -> None:
        e.decisions.append(DecisionRecord(event_key=ek, run_id=run_id, at=self._now(), score=e.score,
                                          probabilities=e.probs, confidence=e.confidence,
                                          proposed_action=ed.action.type if ed else None, gate=gate,
                                          applied_action=action))

    # ---------------------------------------------------------------- bookkeeping
    def _new_enquiry(self, cid: str, source: Source, ek: str) -> Enq:
        now = self._now()
        self.n_enqs += 1
        eid = f"Q{self.n_enqs}"
        e = Enq(eid, cid, now, source, self.seq, updated_at=now, last_change_seq=self.seq)
        self.enqs[eid] = e
        self.transitions.append(Transition(enquiry_id=eid, from_status=None, to_status=Status.NEW, at=now,
                                           actor=Actor.SYSTEM, reason="created", event_key=ek))
        return e

    def _live_assignment(self, cid: str) -> list[Enq]:
        """docs/02 §4: the most recently updated live enquiry (by the message that last changed its status); ties to
        the most recently opened; still tied, all of them."""
        live = [e for e in self._contact_enqs(cid) if e.status not in TERMINAL]
        if not live:
            return []
        top = max(e.last_change_seq for e in live)
        live = [e for e in live if e.last_change_seq == top]
        top_open = max(e.opened_seq for e in live)
        return [e for e in live if e.opened_seq == top_open]

    def _attribute(self, cid: str, source: Source, view: CanonicalView) -> list[str]:
        """Reply attribution (docs/02 §4): email by In-Reply-To; DM to the enquiry with the most recent delivered
        message awaiting a reply."""
        if source is Source.EMAIL_REPLY and self._last_in_reply_to:
            eid = self.msg_enquiry.get(self._last_in_reply_to)
            return [eid] if eid else []
        if source is Source.INSTAGRAM_DM:
            best, best_i = None, -1
            for i, o in enumerate(self.outbound):
                if o.delivery_status != "sent" or o.enquiry_id is None:
                    continue
                e = self.enqs.get(o.enquiry_id)
                if e and self._root(e.contact_id) == cid and e.status in (Status.AWAITING_REPLY, Status.BOOKING) \
                        and o.kind in (MessageKind.CLARIFICATION, MessageKind.SLOT_OFFER) and i > best_i:
                    best, best_i = e.id, i
            return [best] if best else []
        return []

    _last_in_reply_to: str | None = None

    def _contact(self, e: Enq) -> ContactState:
        return self.contacts[self._root(e.contact_id)]

    def _root(self, cid: str) -> str:
        return self.ident.root(cid)

    def _contact_enqs(self, cid: str) -> list[Enq]:
        r = self._root(cid)
        return [e for e in self.enqs.values() if self._root(e.contact_id) == r]

    def _contact_tags(self, cid: str) -> list[str]:
        r = self._root(cid)
        return [t for t in self.item_tags
                if self._root(self.item_ctx_contact.get(t, self.item_contact[t])) == r]

    def _contactable(self, cid: str) -> bool:
        return any(i.type in (IdentifierType.EMAIL, IdentifierType.PHONE) for i in self.contacts[self._root(cid)].rec.identifiers)

    def _owner(self, e: Enq) -> str:
        o = self.pol["owner_by_status"][e.status.value]
        if isinstance(o, list):
            return "rep_ananya" if e.status is Status.MEETING_BOOKED else o[0]
        return o

    def _move(self, e: Enq, to: Status, reason: str, ek: str | None, actor: Actor = Actor.POLICY) -> None:
        if to is e.status:
            return
        allowed = self.cfg.allowed_transitions()[e.status]
        if to not in allowed:                                  # code-enforced status flow (I3)
            raise RuntimeError(f"illegal transition {e.status} -> {to}")
        self.transitions.append(Transition(enquiry_id=e.id, from_status=e.status, to_status=to, at=self._now(),
                                           actor=actor, reason=reason, event_key=ek))
        e.status, e.updated_at, e.last_change_seq = to, self._now(), self.seq

    def _to_review(self, e: Enq, reason: str, ek: str, gate: str | None, run_id: str | None = None,
                   ed: EnquiryDecision | None = None) -> None:
        self._decide_record(e, ek, run_id, ed, "handover", gate)
        self._move(e, Status.HUMAN_REVIEW, reason, ek)
        self.review.append(QueueItem(enquiry_id=e.id, event_key=ek, reason=reason, urgency="review", at=self._now()))

    def _timer(self, e: Enq, name: str, hours: float) -> None:
        e.timer_token += 1
        self.timers.append((self._now() + timedelta(hours=hours), len(self.timers), name, e.id, e.timer_token))

    def _retry(self, comp: FaultComponent, fn: Callable[[], Any]) -> Any:
        attempts = 1 + self.pol["retries"][comp.value]
        for i in range(attempts):
            try:
                return fn()
            except InjectedFault:
                if i == attempts - 1:
                    raise
        return None

    def _finish(self, run_id: str, ek: str, targets: list[Enq], outcome: AgentOutcome, gate: str | None) -> None:
        mode = "annotate" if self._annotate else "normal"
        trace = self.trace_dir / f"{run_id}.json"
        known = self._known_pii()
        trace.write_text(mask(json.dumps({"run_id": run_id, "event_key": ek, "outputs": outcome.raw_outputs,
                                          "violations": outcome.violations}, ensure_ascii=False, default=str), known))
        self.runs.append(AgentRun(
            run_id=run_id, event_key=ek, enquiry_ids=[e.id for e in targets], mode=mode,
            llm_turns=outcome.turns, tool_calls=[ToolCall(name=n, ok=ok) for n, ok in outcome.tool_calls],
            rejected_submits=outcome.rejected, outcome=outcome.status, gate=gate, model=self.settings.model,
            prompt_version=self.settings.prompt_version, input_hash=outcome.input_hash,
            llm_call_ids=outcome.call_ids, decision=outcome.raw_decision,
            violations=[f"{v['code']}@{v['path']}" for v in outcome.violations],
            raw_output_ref=str(trace.relative_to(Path(self.w.log_dir)))))
        res = EventOutcome.REVIEW if any(e.status is Status.HUMAN_REVIEW for e in targets) else EventOutcome.APPLIED
        self.results.append(EventResult(event_key=ek, outcome=res))

    def _record_orphan_calls(self, ek: str) -> None:
        """Audit: gateway calls made for an item whose processing crashed are still listed in one agent run."""
        if not self.current_run:
            return
        run_id, key = self.current_run
        if any(r.run_id == run_id for r in self.runs):
            return
        ids = list(getattr(self.llm, "call_log", {}).get(run_id, []))
        if ids:
            self.runs.append(AgentRun(run_id=run_id, event_key=key, llm_turns=len(ids), outcome="invalid",
                                      model=self.settings.model, prompt_version=self.settings.prompt_version,
                                      input_hash="", llm_call_ids=ids, violations=["PROCESSING_ERROR"]))

    def _known_pii(self) -> set[str]:
        known: set[str] = set()
        for c in self.contacts.values():
            for n in [c.person_name, c.company, c.rec.name, *c.display_names]:
                if n:
                    known.add(n)
                    known.update(p for p in n.split() if len(p) >= 3)
            known.update(i.value for i in c.rec.identifiers)
        return known

    def _now(self) -> datetime:
        return self.w.clock.now()

    def _log(self, line: str) -> None:
        with self.log_path.open("a") as fh:
            fh.write(f"{self._now().isoformat()} {mask(line, self._known_pii())}\n")

    def _state_backup(self) -> dict[str, Any]:
        keys = ("contacts", "merges", "suggestions", "enqs", "inbound", "transitions", "review", "notifications",
                "timers", "suppressed", "item_tags", "item_contact", "item_ctx_contact", "item_view", "item_key",
                "spans")
        return {k: copy.deepcopy(getattr(self, k)) for k in keys}

    def _state_restore(self, b: dict[str, Any]) -> None:
        for k, v in b.items():
            setattr(self, k, v)
        self.ident = IdentityResolver(self.contacts, self.merges, self.suggestions)

    # ---------------------------------------------------------------- agent wiring
    def _span_date(self, span_id: str):
        tag = span_id.split(".", 1)[0]
        return self.item_view[tag].occurred_at.astimezone(self.tz).date()

    def _verify_context(self, cid: str, tag: str, first_message: bool, attributed: list[str],
                        hits: dict[str, bool]) -> VerifyContext:
        tags = set(self._contact_tags(cid))
        spans = {k: v for k, v in self.spans.items() if k.split(".", 1)[0] in tags}
        views = {}
        for e in self._contact_enqs(cid):
            views[e.id] = EnquiryView(e.id, e.status.value, e.clarified, {k.value: v for k, v in e.sent.items()},
                                      list(e.last_offer), self._destination(e) is not None, e.id in attributed)
        c = self.contacts[cid]
        reachable = any(i.tier is Tier.A and i.type in (IdentifierType.EMAIL, IdentifierType.IG_HANDLE)
                        for i in c.rec.identifiers)
        forced = c.rec.opted_out or c.rec.send_blocked or c.rec.safety_hold or hits["manipulation"] \
            or hits["legal_threat"] or hits["human_request"]
        return VerifyContext(self.cfg, spans, self._span_date, tag, views, first_message, self._contactable(cid),
                             reachable, forced, hits, attributed, dict(self.pol["caps"]))

    def _agent_context(self, cid: str, tag: str, attributed: list[str], hits: dict[str, bool],
                       first_message: bool) -> dict[str, Any]:
        from .context import build_context
        return build_context(self, cid, tag, attributed, hits, first_message)

    def _tool_backend(self, cid: str):
        from .tools import ToolBackend
        return ToolBackend(self, cid)

    # ================================================================== snapshot
    def snapshot(self) -> SystemSnapshot:
        with self._lock:
            return self._snapshot()

    def _snapshot(self) -> SystemSnapshot:
        enquiries = []
        for e in self.enqs.values():
            readings = {FieldName(n): Reading(status=r["status"], value=r["value"] if r["status"] == "stated" else None,
                                              evidence=[EvidenceRef(**x) for x in r["evidence"]])
                        for n, r in e.readings.items()}
            sig = []
            for s in e.signals:
                ev = self._signal_evidence(e, s)
                sig.append(Signal(signal_id=s, evidence=[EvidenceRef(**x) for x in ev]))
            enquiries.append(Enquiry(
                enquiry_id=e.id, contact_id=self._root(e.contact_id), status=e.status, owner=self._owner(e),
                created_at=e.created_at, updated_at=e.updated_at or e.created_at, first_source=e.first_source,
                readings=readings, score=e.score, probabilities=e.probs, confidence=e.confidence, reason=e.reason,
                signals=sig, manipulation_flag=e.manipulation, sensitive_category=e.sensitive, urgency=e.urgency,
                decisions=list(e.decisions), versions={"prompt": self.settings.prompt_version, "model": self.settings.model,
                                                       **self.cfg.versions}))
        for r in self.inbound:
            r.contact_id = self._root(r.contact_id)
        tun = load_tunables()
        return SystemSnapshot(
            pipeline=PipelineInfo(name=PIPELINE_NAME, version=PIPELINE_VERSION, model=self.settings.model,
                                  prompt_version=self.settings.prompt_version, config_versions=self.cfg.versions,
                                  config_hashes=dict(self.cfg.hashes),
                                  tunables={"confidence_tau": tun["confidence_tau"],
                                            "possible_hot_theta": tun["possible_hot_theta"],
                                            "version": tun.get("version"), "effort": self.settings.effort}),
            contacts=[c.rec for c in self.contacts.values()], merges=self.merges, merge_suggestions=self.suggestions,
            inbound=self.inbound, enquiries=enquiries, transitions=self.transitions, outbound=self.outbound,
            meetings=self.meetings, review_queue=self.review, error_queue=self.errors, notifications=self.notifications,
            agent_runs=self.runs, event_results=self.results)

    def _signal_evidence(self, e: Enq, s: str) -> list[dict[str, Any]]:
        if s in e.judgement_refs:
            return e.judgement_refs[s]
        f = {"budget_fit": "budget", "budget_near": "budget", "budget_below": "budget", "timeline_urgent": "timeline",
             "timeline_medium": "timeline", "timeline_distant": "timeline", "authority": "decision_maker",
             "authority_none": "decision_maker", "company_identified": "company"}.get(s)
        return list(e.readings[f]["evidence"]) if f else []
