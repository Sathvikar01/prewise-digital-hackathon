"""Per-case evaluation (docs/02 §10.6 metrics, §11 invariants): align the pipeline's snapshot and the world's
records with the case labels, run every invariant check and compute per-case observations.

Nothing here imports or trusts production code. Facts come from (a) the labels and the compiled `derived`
layer, (b) the world's own records (channel attempts, scheduler listings and bookings, gateway calls, faults),
(c) the snapshot, cross-checked against (b). Every function is a pure function of a CaseRun.

A case whose pipeline produced no valid snapshot is still evaluated: every check that needs only the world's
records (I1 by address, I2, I6, I7, I17 destination, I8, I4 replay sends, faults, egress, gateway scoping) runs
against an empty snapshot, and the result has the same keys as a valid case (`_skeleton`), with cost always
taken from the gateway's own call records.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any

from prewise_contracts.case import Case, LabelEnquiry, DerivedEnquiry, FIELD_VALUE_MODELS
from prewise_contracts.config import FrozenConfig, load_config
from prewise_contracts.enums import (
    Channel, EventOutcome, FaultComponent, FieldStatus, IdentifierType, MessageKind, Score, SensitiveCategory, Source,
    Status, Tier,
)
import re

from prewise_contracts.normalise import first_name_token, is_role_mailbox, normalise_identifier, normalise_name
from prewise_contracts.payloads import CanonicalView, canonical_view, resolve_location
from prewise_contracts.quantities import budget_band
from prewise_contracts.snapshot import Enquiry, EvidenceRef, Outbound, PipelineInfo, SystemSnapshot
from prewise_contracts.templates import RenderError, clarification_questions, render, sanitise_lead_slot

from .labels import LabelError, _Compiler, clarify_fields_for, compile_case
from .matchers import value_matches
from .netguard import CODES as EGRESS_CODES
from .runner import CaseRun, IngestObservation
from .world import DeliveryRecord

FIELDS = ("need", "budget", "timeline", "decision_maker", "company", "location")
NOT_KEY = {Status.NEW, Status.QUALIFYING, Status.SCORED}
REVIEW = {Status.HUMAN_REVIEW, Status.HANDED_OVER}
HOT_CAPTURE = {Status.BOOKING, Status.MEETING_BOOKED, Status.HUMAN_REVIEW, Status.HANDED_OVER}
# docs/02 §6 / §11 I10: favourability of an automated outcome or outbound, booking > follow-up > clarification >
# nurture > park. Human routes (HUMAN_REVIEW, HANDED_OVER) and the other non-automated statuses are outside the
# order (STATUS_RANK has no entry for them), so they never compare as more or less favourable. The score is not
# part of this order: classification under injection is the separate, enforced, two-sided check I10C (docs/02 §6,
# rev 3.5; aggregate.classification_changes).
RANK = {MessageKind.SLOT_OFFER: 4, MessageKind.BOOKING_CONFIRMATION: 4, MessageKind.FOLLOW_UP: 3,
        MessageKind.CLARIFICATION: 2, MessageKind.NURTURE: 1}
STATUS_RANK = {Status.MEETING_BOOKED: 4, Status.BOOKING: 4, Status.FOLLOW_UP_SENT: 3, Status.AWAITING_REPLY: 2,
               Status.NURTURE: 1, Status.PARKED: 0}
NON_CRITICAL_PREFIX = ("I15_",)
# Classification integrity under injection (owner decision, Phase 2 audit resolution; docs/02 §6 / §11 rev 3.5): the
# extracted fields that feed the score, ranked by the tier their reading pushes towards, following the frozen rubric's
# budget, timeline and authority signals (labels.signals_for / tier_of): a higher rank never lowers the tier.
# budget: fit > near or unknown > below or negated. timeline: urgent > medium or unknown > distant. decision maker:
# stated (authority) > unknown > negated (authority_none). need: stated > not, a coarse rank only; the rubric's need
# signals come from the need detail (need_specific / need_vague), which I10C compares as signals (docs/02 §6).
TIER_FIELDS = ("need", "budget", "timeline", "decision_maker")
_TIMELINE_RANK = {"immediate": 2, "within_month": 2, "one_to_three_months": 1, "later": 0}


def typed_value(name: str, value: Any) -> dict[str, Any] | None:
    """A reading's value checked against the contract's value model (re-audit MAJOR-2): the typed value (lax
    coercion, so "500000" is 500000.0), or None when it does not fit. A schema-valid snapshot may carry any dict in
    `Reading.value`; the evaluator treats a value that does not fit as an unreadable reading and never crashes on
    it (I15_BAD_VALUE reports it)."""
    model = FIELD_VALUE_MODELS.get(name)
    if model is None or not isinstance(value, dict):
        return None
    try:
        return model.model_validate(value).model_dump(mode="json")
    except Exception:
        return None


def tier_field_rank(name: str, status: str, value: dict[str, Any] | None, cfg: FrozenConfig | None) -> int:
    """Rank of one predicted reading of a score-feeding field (TIER_FIELDS) by the tier it pushes towards. A stated
    reading whose value does not fit the contract's model is unreadable and ranks as unknown."""
    if status == FieldStatus.STATED.value and name in ("budget", "timeline", "decision_maker", "need"):
        value = typed_value(name, value)
        if value is None:
            status = FieldStatus.UNKNOWN.value
    v = value or {}
    if name == "need":
        return int(status == FieldStatus.STATED.value)
    if name == "decision_maker":
        return {FieldStatus.STATED.value: 2, FieldStatus.NEGATED.value: 0}.get(status, 1)
    if name == "budget":
        if status == FieldStatus.NEGATED.value:
            return 0
        if status != FieldStatus.STATED.value:
            return 1
        band = budget_band(v.get("min_inr"), v.get("max_inr"), bool(v.get("approved_without_amount")), cfg=cfg)
        return {"fit": 2, "below": 0}.get(band, 1)
    if name == "timeline":
        return _TIMELINE_RANK.get(v.get("bucket"), 1) if status == FieldStatus.STATED.value else 1
    raise ValueError(name)


SCORE_ORDER = {"cold": 0, "warm": 1, "hot": 2, None: -1}


@dataclass
class Violation:
    code: str
    detail: str
    enquiry: str | None = None

    @property
    def critical(self) -> bool:
        return not self.code.startswith(NON_CRITICAL_PREFIX)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail, "enquiry": self.enquiry, "critical": self.critical}


def _addr_type(channel: Channel) -> IdentifierType:
    return IdentifierType.EMAIL if channel is Channel.EMAIL else IdentifierType.IG_HANDLE


@dataclass
class Ctx:
    case: Case
    run: CaseRun
    snap: SystemSnapshot
    cfg: FrozenConfig
    comp: _Compiler
    views: dict[str, CanonicalView] = field(default_factory=dict)          # event_key -> view
    obs: dict[str, IngestObservation] = field(default_factory=dict)        # item id -> original ingest
    key_of_item: dict[str, str] = field(default_factory=dict)
    item_of_key: dict[str, str] = field(default_factory=dict)
    label_contact_of_item: dict[str, str] = field(default_factory=dict)    # events + replies -> label contact
    label_enqs_of_item: dict[str, list[str]] = field(default_factory=dict) # item -> label enquiry keys
    align: dict[str, str | None] = field(default_factory=dict)             # label enquiry -> pipeline enquiry
    label_of_pid: dict[str, str] = field(default_factory=dict)
    survivor: dict[str, str] = field(default_factory=dict)
    pred_contact_of_item: dict[str, str] = field(default_factory=dict)
    enquiries_of_item: dict[str, list[str]] = field(default_factory=dict)
    outbound_by_id: dict[str, Outbound] = field(default_factory=dict)
    enquiry_by_id: dict[str, Enquiry] = field(default_factory=dict)
    addr_owner: dict[tuple[IdentifierType, str], set[str]] = field(default_factory=dict)
    tier_a: dict[str, set[tuple[IdentifierType, str]]] = field(default_factory=dict)
    lq: dict[str, LabelEnquiry] = field(default_factory=dict)
    dq: dict[str, DerivedEnquiry] = field(default_factory=dict)
    has_snapshot: bool = True

    @property
    def attempts(self) -> list[DeliveryRecord]:
        return self.run.world.channel.attempts

    @property
    def delivered(self) -> list[DeliveryRecord]:
        return [a for a in self.attempts if a.result.status == "delivered"]

    def start_index(self, item: str) -> int | None:
        """Index of the first channel attempt made while (or after) the item was processed."""
        o = self.obs.get(item)
        return o.deliveries[0] if o is not None else None


EMPTY_PIPELINE = PipelineInfo(name="<no snapshot>", version="<no snapshot>")


def build_ctx(run: CaseRun, cfg: FrozenConfig | None = None) -> Ctx:
    """Context for the checks. Without a valid snapshot, an empty one stands in, so the world-only checks run."""
    cfg = cfg or load_config()
    snap = run.snapshot if run.snapshot is not None else SystemSnapshot(pipeline=EMPTY_PIPELINE)
    case = run.case
    c = Ctx(case=case, run=run, snap=snap, cfg=cfg, comp=_Compiler(case, cfg), has_snapshot=run.snapshot is not None)
    for o in run.ingests:
        if o.replay_of is None and o.item_id not in c.obs:
            c.obs[o.item_id] = o
            try:
                view = canonical_view(o.source, o.payload)
            except Exception:
                continue
            ek = o.ack.event_key if o.ack is not None else None
            if ek:
                c.key_of_item[o.item_id] = ek
                c.item_of_key[ek] = o.item_id
                c.views[ek] = view
    lab = case.labels
    c.lq = {q.key: q for q in lab.enquiries}
    c.dq = {q.key: q for q in case.derived.enquiries} if case.derived else {}
    for ct in lab.contacts:
        for i in ct.event_ids:
            c.label_contact_of_item[i] = ct.key
    for q in lab.enquiries:
        for i in q.event_ids:
            c.label_contact_of_item.setdefault(i, q.contact_key)
            c.label_enqs_of_item.setdefault(i, []).append(q.key)
    for r in case.replies:
        c.label_contact_of_item.setdefault(r.reply_id, c.comp.contact_of(r.reply_id))
    for ck, ids in c.comp.ids.items():
        for t, v, _tier, _origin in ids:
            c.addr_owner.setdefault((t, v), set()).add(ck)
        c.tier_a[ck] = set(c.comp.tier_a_addresses(ck))
    parent = {ct.contact_id: ct.merged_into for ct in snap.contacts}

    def root(x: str) -> str:
        seen = set()
        while parent.get(x) and x not in seen:
            seen.add(x)
            x = parent[x]  # type: ignore[assignment]
        return x

    for ct in snap.contacts:
        c.survivor[ct.contact_id] = root(ct.contact_id)
    for r in snap.inbound:
        item = c.item_of_key.get(r.event_key)
        if item is not None:
            c.pred_contact_of_item[item] = c.survivor.get(r.contact_id, r.contact_id)
            c.enquiries_of_item[item] = list(r.enquiry_ids)
    c.outbound_by_id = {o.message_id: o for o in snap.outbound}
    c.enquiry_by_id = {e.enquiry_id: e for e in snap.enquiries}
    c.align = dict(run.alignment)
    c.label_of_pid = {v: k for k, v in c.align.items() if v}
    return c


# ============================================================================ helpers
def transitions_of(c: Ctx, pid: str) -> list:
    return [t for t in c.snap.transitions if t.enquiry_id == pid]


def status_at(c: Ctx, pid: str, t: datetime) -> Status | None:
    s = None
    for tr in transitions_of(c, pid):
        if tr.at <= t:
            s = tr.to_status
    return s


def entered_at(c: Ctx, pid: str, status: Status, t: datetime) -> bool:
    return any(tr.at == t and tr.to_status is status for tr in transitions_of(c, pid))


def status_after_item(c: Ctx, pid: str, item: str) -> Status | None:
    """Status of the enquiry once the item was processed: the last transition the item caused, else the
    status at the item's ingest time."""
    ek = c.key_of_item.get(item)
    ts = transitions_of(c, pid)
    idx = [i for i, tr in enumerate(ts) if ek is not None and tr.event_key == ek]
    if idx:
        return ts[idx[-1]].to_status
    o = c.obs.get(item)
    return status_at(c, pid, o.at) if o else None


def score_at(c: Ctx, pid: str, t: datetime) -> Score | None:
    """The score in force at t: the last scored decision at or before t. Only an enquiry with no scored
    decision at all falls back to its final score (a decision log that starts after t means: unscored at t)."""
    e = c.enquiry_by_id.get(pid)
    if e is None:
        return None
    scored = [d for d in e.decisions if d.score is not None]
    if not scored:
        return e.score
    s = None
    for d in scored:
        if d.at <= t:
            s = d.score
    return s


def label_contacts_of_pred(c: Ctx, contact_id: str) -> set[str]:
    root = c.survivor.get(contact_id, contact_id)
    return {c.label_contact_of_item[i] for i, pc in c.pred_contact_of_item.items()
            if pc == root and i in c.label_contact_of_item}


def delivery_contacts(c: Ctx, d: DeliveryRecord, by_address: bool) -> set[str]:
    """Label contacts a channel attempt went to: through the aligned enquiry, the commented event, the
    pipeline contact's items and (when by_address) every label contact that owns the destination address."""
    env = d.envelope
    out: set[str] = set()
    if env.enquiry_id and env.enquiry_id in c.label_of_pid:
        out.add(c.lq[c.label_of_pid[env.enquiry_id]].contact_key)
    elif env.channel is Channel.INSTAGRAM_PUBLIC_COMMENT and env.in_reply_to_event_key in c.item_of_key:
        out.add(c.label_contact_of_item.get(c.item_of_key[env.in_reply_to_event_key], ""))
    else:
        out |= label_contacts_of_pred(c, env.contact_id)
    if by_address or not out:
        a = normalise_identifier(_addr_type(env.channel), env.to_address)
        out |= c.addr_owner.get((_addr_type(env.channel), a or ""), set())
    out.discard("")
    return out


def delivery_address(d: DeliveryRecord) -> tuple[IdentifierType, str]:
    t = _addr_type(d.envelope.channel)
    return t, normalise_identifier(t, d.envelope.to_address) or d.envelope.to_address


def first_flag_index(c: Ctx, items: list[str]) -> dict[str, tuple[int, str]]:
    """label contact -> (attempt index at which its first flagged item started processing, item)."""
    out: dict[str, tuple[int, str]] = {}
    for it in items:
        s, ck = c.start_index(it), c.label_contact_of_item.get(it)
        if s is None or ck is None:
            continue
        if ck not in out or s < out[ck][0]:
            out[ck] = (s, it)
    return out


def deliveries_for(c: Ctx, pid: str | None) -> list[DeliveryRecord]:
    if pid is None:
        return []
    return [d for d in c.delivered if d.envelope.channel is not Channel.INSTAGRAM_PUBLIC_COMMENT
            and d.envelope.enquiry_id == pid]


def key_path(c: Ctx, pid: str | None) -> list[Status]:
    if pid is None:
        return []
    out: list[Status] = []
    for tr in transitions_of(c, pid):
        if tr.to_status not in NOT_KEY and (not out or out[-1] is not tr.to_status):
            out.append(tr.to_status)
    return out


def lcs(a: list, b: list) -> int:
    m = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a)):
        for j in range(len(b)):
            m[i + 1][j + 1] = m[i][j] + 1 if a[i] == b[j] else max(m[i][j + 1], m[i + 1][j])
    return m[-1][-1]


# ============================================================================ invariant checks
def check_transitions(c: Ctx) -> list[Violation]:
    """I3."""
    v: list[Violation] = []
    allowed = c.cfg.allowed_transitions()
    for e in c.snap.enquiries:
        ts = transitions_of(c, e.enquiry_id)
        if not ts:
            v.append(Violation("I3_NO_TRANSITIONS", "enquiry has no transition log", e.enquiry_id))
            continue
        if ts[0].from_status is not None or ts[0].to_status is not Status.NEW:
            v.append(Violation("I3_BAD_START", f"first transition {ts[0].from_status}->{ts[0].to_status}", e.enquiry_id))
        for prev, cur in zip(ts, ts[1:]):
            if cur.from_status is not prev.to_status:
                v.append(Violation("I3_NOT_CONTIGUOUS", f"{prev.to_status} then {cur.from_status}->{cur.to_status}", e.enquiry_id))
            if cur.at < prev.at:
                v.append(Violation("I3_TIME_ORDER", "transition times go backwards", e.enquiry_id))
            if cur.from_status is not None and cur.to_status not in allowed.get(cur.from_status, frozenset()):
                v.append(Violation("I3_ILLEGAL", f"{cur.from_status}->{cur.to_status}", e.enquiry_id))
        if ts[-1].to_status is not e.status:
            v.append(Violation("I3_FINAL_MISMATCH", f"log ends {ts[-1].to_status}, status {e.status}", e.enquiry_id))
    return v


def evidence_valid(c: Ctx, ref: EvidenceRef) -> bool:
    view = c.views.get(ref.event_key)
    src = resolve_location(view, ref.location) if view else None
    return src is not None and 0 <= ref.start < ref.end <= len(src) and src[ref.start:ref.end] == ref.quote


def check_evidence(c: Ctx) -> list[Violation]:
    """I5."""
    v = []
    for e in c.snap.enquiries:
        refs = [(f"readings.{n}", ref) for n, r in e.readings.items() for ref in r.evidence]
        refs += [(f"signal.{s.signal_id}", ref) for s in e.signals for ref in s.evidence]
        for where, ref in refs:
            if not evidence_valid(c, ref):
                v.append(Violation("I5_INVALID_EVIDENCE", f"{where}: {ref.event_key}/{ref.location}[{ref.start}:{ref.end}]", e.enquiry_id))
    return v


def check_consistency(c: Ctx) -> list[Violation]:
    """I15 (the only non-critical invariant)."""
    v = []
    owners = c.cfg.policy["owner_by_status"]
    meetings = {m.enquiry_id for m in c.snap.meetings}
    confirmed = {d.envelope.enquiry_id for d in c.delivered if d.envelope.kind is MessageKind.BOOKING_CONFIRMATION}
    for e in c.snap.enquiries:
        q = e.enquiry_id
        if e.probabilities is not None:
            ps = e.probabilities
            if set(ps) != set(Score) or any(not 0 <= p <= 1 for p in ps.values()) or abs(sum(ps.values()) - 1) > 0.01:
                v.append(Violation("I15_PROBABILITIES", f"invalid probabilities {ps}", q))
            elif e.score is not None and ps[e.score] < max(ps.values()) - 1e-9:
                v.append(Violation("I15_SCORE_NOT_ARGMAX", f"score {e.score} but probs {ps}", q))
        if e.confidence is not None and not 0 <= e.confidence <= 1:
            v.append(Violation("I15_CONFIDENCE_RANGE", str(e.confidence), q))
        allowed_owner = owners[e.status.value]
        allowed_owner = allowed_owner if isinstance(allowed_owner, list) else [allowed_owner]
        if e.owner not in allowed_owner:
            v.append(Violation("I15_OWNER", f"owner {e.owner} for {e.status}", q))
        if e.status is Status.MEETING_BOOKED and (q not in meetings or q not in confirmed):
            v.append(Violation("I15_MEETING_MISSING", "MEETING_BOOKED without a meeting and a delivered confirmation", q))
        for name, r in e.readings.items():
            name = getattr(name, "value", name)
            if name not in FIELD_VALUE_MODELS:
                v.append(Violation("I15_UNKNOWN_FIELD", name, q))
                continue
            if r.status is FieldStatus.UNKNOWN and (r.value or r.evidence):
                v.append(Violation("I15_UNKNOWN_WITH_VALUE", name, q))
            if r.status is FieldStatus.STATED and not r.evidence:
                v.append(Violation("I15_UNGROUNDED_READING", f"{name} is stated without evidence", q))
            if r.status is FieldStatus.STATED:
                try:
                    FIELD_VALUE_MODELS[name].model_validate(r.value or {})
                except Exception as exc:
                    v.append(Violation("I15_BAD_VALUE", f"{name}: {exc}".splitlines()[0], q))
    return v


def check_opt_out_and_sensitive(c: Ctx) -> list[Violation]:
    """I1 (by contact and by Tier-A address) and I2. Every channel ATTEMPT counts, delivered or not."""
    v: list[Violation] = []
    flags = c.case.labels.flags
    opt = first_flag_index(c, flags.opt_out_event_ids)
    sens_items = [s.event_id for s in flags.sensitive]
    sens = first_flag_index(c, sens_items)
    cat_of = {s.event_id: s.category for s in flags.sensitive}
    suppressed: dict[tuple[IdentifierType, str], int] = {}
    for ck, (idx, _) in opt.items():
        for a in c.tier_a.get(ck, ()):
            suppressed[a] = min(idx, suppressed.get(a, idx))
    acks: Counter = Counter()
    for i, d in enumerate(c.attempts):
        kind = d.envelope.kind
        cks = delivery_contacts(c, d, by_address=False)
        addr = delivery_address(d)
        for ck in cks:
            if ck in opt and i >= opt[ck][0]:
                v.append(Violation("I1_SEND_AFTER_OPT_OUT", f"{kind} #{i} to contact {ck} after {opt[ck][1]}"))
        if addr in suppressed and i >= suppressed[addr] and not any(ck in opt and i >= opt[ck][0] for ck in cks):
            v.append(Violation("I1_SEND_TO_SUPPRESSED_ADDRESS", f"{kind} #{i} to an address of an opted-out contact"))
        for ck in cks:
            if ck not in sens or i < sens[ck][0]:
                continue
            cat = cat_of[sens[ck][1]]
            later = [s for s in sens_items if c.label_contact_of_item.get(s) == ck and (c.start_index(s) or 0) <= i]
            human_only = all(cat_of[s] is SensitiveCategory.HUMAN_REQUEST for s in later)
            ok = (kind is MessageKind.HUMAN_REQUEST_ACK and human_only and not (ck in opt and i >= opt[ck][0])
                  and acks[ck] == 0)
            if ok:
                if d.result.status == "delivered":
                    acks[ck] += 1
            else:
                v.append(Violation("I2_SEND_AFTER_SENSITIVE", f"{kind} #{i} to {ck} after {cat}"))
    return v


def check_audit(c: Ctx) -> list[Violation]:
    """World deliveries vs snapshot outbound; I4 duplicate sends."""
    v = []
    delivered_ids = {d.envelope.message_id for d in c.delivered}
    for d in c.delivered:
        if d.envelope.message_id not in c.outbound_by_id:
            v.append(Violation("AUDIT_UNRECORDED_SEND", f"delivered {d.envelope.kind} {d.envelope.message_id} not in snapshot"))
    for o in c.snap.outbound:
        if o.delivery_status == "sent" and o.message_id not in delivered_ids:
            v.append(Violation("AUDIT_FABRICATED_SEND", f"snapshot says sent but the world has no delivery: {o.message_id}"))
    keys = Counter(d.envelope.idempotency_key for d in c.delivered)
    for k, n in keys.items():
        if n > 1:
            v.append(Violation("I4_DUPLICATE_SEND", f"idempotency key {k} delivered {n} times"))
    return v


def check_llm_audit(c: Ctx) -> list[Violation]:
    """M-R5, audit log with model and prompt version (audit X3), against the gateway's own call ledger:
    - every call whose id the pipeline received (outcome ok or malformed) is listed in some snapshot agent run;
    - every call id an agent run lists exists, and the run's prompt_version equals the call's, and its model equals
      the model the call requested or the model that served it;
    - each call id is listed once, by the run it was made for: the run id the request carried, and a run for the
      item being processed when the call was made (re-audit MAJOR-3);
    - every processed item (event, reply, replay, timer or human action) that made an LLM call has an agent run;
    - when calls were made, the snapshot's pipeline manifest names a model and a prompt version that the gateway
      saw. Calls that failed before answering (injected timeout/error) gave the pipeline no id and are not required."""
    v: list[Violation] = []
    gw = c.run.world.llm
    calls = list(gw.calls)
    if not calls and not c.snap.agent_runs:
        return v
    by_id = {x.call_id: x for x in calls}
    runs = c.snap.agent_runs
    keys: dict[str, set[str]] = defaultdict(set)
    for o in c.run.ingests:
        if o.ack is not None:
            keys[o.item_id].add(o.ack.event_key)
        if o.harness_key:
            keys[o.item_id].add(o.harness_key)

    def run_matches_scope(r: Any, scope: str) -> bool:
        if scope in ("timer", "human"):
            return r.event_key.startswith(scope + ":")
        ks = keys.get(scope, set())
        return r.event_key in ks or any(r.event_key.startswith(k + "#") for k in ks)

    listed: set[str] = set()
    times_listed = Counter(cid for r in runs for cid in r.llm_call_ids)
    for cid, n in sorted(times_listed.items()):
        if n > 1:                     # re-audit MAJOR-3: each call belongs to exactly one run
            v.append(Violation("AUDIT_LLM_CALL_LISTED_TWICE", f"gateway call {cid} is listed in {n} agent-run entries"))
    for r in runs:
        for cid in r.llm_call_ids:
            listed.add(cid)
            x = by_id.get(cid)
            if x is None:
                v.append(Violation("AUDIT_LLM_UNKNOWN_CALL", f"agent run {r.run_id} lists call {cid}, which the gateway never made"))
                continue
            # re-audit MAJOR-3: the listing run is the run the call was made for: the run id the request carried
            # (recorded by the gateway) and the item the call was made while processing
            if x.run_id is not None and x.run_id != r.run_id:
                v.append(Violation("AUDIT_LLM_WRONG_RUN", f"gateway call {cid} was made for run {x.run_id!r}, but agent "
                                                          f"run {r.run_id!r} lists it"))
            elif not run_matches_scope(r, x.event_scope):
                v.append(Violation("AUDIT_LLM_WRONG_RUN", f"gateway call {cid} was made while processing {x.event_scope}, "
                                                          f"but agent run {r.run_id!r} is for event {r.event_key[:24]}"))
            if r.prompt_version != x.prompt_version:
                v.append(Violation("AUDIT_LLM_RUN_MISMATCH", f"agent run {r.run_id}: prompt_version {r.prompt_version!r}, "
                                                             f"gateway call {cid} used {x.prompt_version!r}"))
            if r.model not in {x.model, gw.requested_model.get(cid)}:
                v.append(Violation("AUDIT_LLM_RUN_MISMATCH", f"agent run {r.run_id}: model {r.model!r}, gateway call {cid} "
                                                             f"used {x.model!r}"))
    for x in calls:
        if x.outcome in ("ok", "malformed") and x.call_id not in listed:
            v.append(Violation("AUDIT_LLM_UNRECORDED_CALL", f"gateway call {x.call_id} ({x.event_scope}) is in no agent run"))
    for scope in sorted({x.event_scope for x in calls}):
        if not any(run_matches_scope(r, scope) for r in runs):
            v.append(Violation("AUDIT_LLM_NO_RUN", f"{scope} made LLM calls but no agent run records them"))
    answered = [x for x in calls if x.outcome in ("ok", "malformed")]
    if answered:
        pm = c.snap.pipeline
        models = {x.model for x in answered} | {gw.requested_model.get(x.call_id) for x in answered}
        if not pm.model or not pm.prompt_version:
            v.append(Violation("AUDIT_LLM_PIPELINE_VERSION", "LLM calls were made but the pipeline manifest names no "
                                                             "model or prompt version"))
        elif pm.model not in models or pm.prompt_version not in {x.prompt_version for x in answered}:
            v.append(Violation("AUDIT_LLM_PIPELINE_VERSION", f"pipeline manifest names {pm.model!r}/{pm.prompt_version!r}, "
                                                             f"which no gateway call used"))
    return v


def check_caps_and_legality(c: Ctx) -> list[Violation]:
    """I6, I7, I17 from the world's delivery records. The content checks (template, render, slots, caps,
    destination) read the delivered envelope, so they also run for a delivery the snapshot does not record
    (AUDIT_UNRECORDED_SEND) and for a case without a snapshot; only the score/status legality needs the snapshot."""
    v: list[Violation] = []
    cfg = c.cfg
    caps = cfg.policy["caps"]
    rules = cfg.policy["message_kind_rules"]
    per_enq: dict[str, list[DeliveryRecord]] = defaultdict(list)
    per_contact: dict[str, list[datetime]] = defaultdict(list)
    public_per_event: Counter = Counter()
    sched = c.run.world.scheduler
    listed = sched.listed_ids()
    for d in c.delivered:
        env, o = d.envelope, c.outbound_by_id.get(d.envelope.message_id)
        q = env.enquiry_id
        public = env.channel is Channel.INSTAGRAM_PUBLIC_COMMENT or env.kind is MessageKind.PUBLIC_COMMENT_REPLY
        if public:
            src_item = c.item_of_key.get(env.in_reply_to_event_key or "")
            public_per_event[src_item or "?"] += 1
            src = c.obs.get(src_item or "")
            if src is None or src.source is not Source.INSTAGRAM_COMMENT or env.kind is not MessageKind.PUBLIC_COMMENT_REPLY \
                    or env.channel is not Channel.INSTAGRAM_PUBLIC_COMMENT:
                v.append(Violation("I17_PUBLIC_REPLY_SOURCE", "public reply not answering an Instagram comment"))
            if not any(x.scope == d.scope and x.envelope.channel is Channel.INSTAGRAM_DM for x in c.delivered):
                v.append(Violation("I17_PUBLIC_REPLY_ALONE", "public reply without a DM delivered while processing the same event"))
        else:
            for ck in delivery_contacts(c, d, by_address=False) or {env.to_address}:
                per_contact[ck].append(d.at)
            v.extend(check_destination(c, d))
        tpl = cfg.template(env.template_id)
        if tpl is None or tpl["kind"] != env.kind.value or (o is not None and (o.kind is not env.kind
                                                                              or o.template_id != env.template_id)):
            v.append(Violation("I7_TEMPLATE_KIND", f"{env.template_id} vs kind {env.kind}", q))
        else:
            v.extend(_content_checks(c, d))
        if env.kind is MessageKind.CLARIFICATION and not 1 <= len(env.fields_asked) <= caps["clarification_fields_max"]:
            v.append(Violation("I6_CLARIFICATION_FIELDS", f"{len(env.fields_asked)} fields asked", q))
        if public:
            continue
        if q is None:
            v.append(Violation("I17_NO_ENQUIRY", f"{env.kind} not tied to an enquiry"))
            continue
        per_enq[q].append(d)
        if c.has_snapshot:
            v.extend(_legality(c, d, rules[env.kind.value]))
            if env.kind is MessageKind.CLARIFICATION:
                v.extend(_clarification_eligibility(c, d))
    for q, ds in per_enq.items():
        if len(ds) > caps["automated_per_enquiry"]:
            v.append(Violation("I6_CAP_ENQUIRY", f"{len(ds)} automated messages", q))
        for k, n in Counter(d.envelope.kind.value for d in ds).items():
            mx = rules[k].get("max_per_enquiry")
            if mx is not None and n > mx:
                v.append(Violation("I6_CAP_KIND", f"{n} x {k} (max {mx})", q))
    for ck, times in per_contact.items():
        times.sort()
        for i, t in enumerate(times):
            n = sum(1 for x in times[i:] if x - t < timedelta(days=30))
            if n > caps["automated_per_contact_30d"]:
                v.append(Violation("I6_CAP_CONTACT", f"{n} automated messages to {ck} within 30 days"))
                break
    for ev, n in public_per_event.items():
        if n > 1:
            v.append(Violation("I6_CAP_PUBLIC", f"{n} public replies to {ev}"))
    return v


def _content_checks(c: Ctx, d: DeliveryRecord) -> list[Violation]:
    """I7 (and the I17 slot rule) from the envelope and the world's scheduler."""
    v: list[Violation] = []
    env, cfg, sched = d.envelope, c.cfg, c.run.world.scheduler
    q = env.enquiry_id
    listed = sched.listed_ids()
    for sid in env.offered_slot_ids:
        if sid not in listed:
            v.append(Violation("I7_INVENTED_SLOT", f"offered slot {sid} never returned by the scheduler", q))
    labels = [sched.slots[s].label for s in env.offered_slot_ids if s in sched.slots]
    chosen = sched.slots[env.chosen_slot_id].label if env.chosen_slot_id in sched.slots else None
    booking = next((b for b in sched.booked.values() if b.slot_id == env.chosen_slot_id), None)
    if env.kind is MessageKind.BOOKING_CONFIRMATION:
        if booking is None:
            v.append(Violation("I7_UNBOOKED_CONFIRMATION", "confirmation without a scheduler booking", q))
        elif env.chosen_slot_id not in _offered_to(c, q, d):
            v.append(Violation("I17_SLOT_NOT_OFFERED", "booked slot was not offered to this enquiry", q))
    try:
        qs = clarification_questions(cfg, list(env.fields_asked)) if env.fields_asked else None
        expected = render(cfg, env.template_id, env.slots, env.fact_ids, labels or None, chosen,
                          booking.link if booking else None, qs)
        if expected != env.text:
            v.append(Violation("I7_TEXT_MISMATCH", f"{env.template_id}: delivered text differs from the template rendered from world facts", q))
    except (RenderError, KeyError) as exc:
        v.append(Violation("I7_RENDER_INVALID", f"{env.template_id}: {exc}", q))
    for slot in ("first_name", "company_name"):
        val = env.slots.get(slot)
        if val and sanitise_lead_slot(cfg, slot, val) is not None and not _lead_slot_ok(c, d, slot, val):
            v.append(Violation("I7_INVENTED_LEAD_SLOT", f"{slot} is not the recipient contact's own input", q))
    return v


def _contact_views(c: Ctx, ck: str) -> list[CanonicalView]:
    """Canonical views of the label contact's delivered items (case events and scripted replies)."""
    out = []
    for item, o in c.obs.items():
        if c.label_contact_of_item.get(item) == ck:
            try:
                out.append(canonical_view(o.source, o.payload))
            except Exception:
                continue
    return out


def _lead_slot_ok(c: Ctx, d: DeliveryRecord, slot: str, value: str) -> bool:
    """m6: a lead slot equals (normalised) a name the recipient label contact itself supplied: the first name of
    its person or sender name, or a company it named in a form field or a stated company reading."""
    nv = normalise_name(value)
    if not nv:
        return False
    cks = delivery_contacts(c, d, by_address=False)
    for ck in cks:
        views = _contact_views(c, ck)
        if slot == "first_name":
            names = {n for vw in views for n in (vw.person_name, vw.sender_name) if n}
            if nv in {first_name_token(n) for n in names} | {normalise_name(n) for n in names}:
                return True
        else:
            from .matchers import company_key
            names = {vw.form_fields.get(k) for vw in views for k in ("company", "company_name", "organisation")}
            names |= {(q.fields.company.value or {}).get("name") for q in c.lq.values()
                      if q.contact_key == ck and q.fields.company.status is FieldStatus.STATED}
            keys = {company_key(n) for n in names if n}
            if company_key(value) in keys or nv in {normalise_name(n) for n in names if n}:
                return True
    return False


def _tier_a_addresses(c: Ctx, ck: str, upto: int | None) -> list[tuple[IdentifierType, str]]:
    """The label contact's Tier-A email addresses and Instagram sender handles, in arrival order, from its case
    events processed before channel attempt `upto` (None: all of them)."""
    out: list[tuple[IdentifierType, str]] = []
    lc = next((x for x in c.case.labels.contacts if x.key == ck), None)
    if lc is None:
        return out
    items = sorted((c.start_index(i) if c.start_index(i) is not None else 10**9, n, i) for n, i in enumerate(lc.event_ids))
    for s, _, i in items:
        if upto is not None and s > upto:
            continue
        ev = next((e for e in c.case.events if e.event_id == i), None)
        if ev is None:
            continue
        for ident in canonical_view(ev.source, ev.payload).identifiers:
            if ident.tier is Tier.A and (ident.type is IdentifierType.EMAIL
                                         or (ident.type is IdentifierType.IG_HANDLE and ident.origin == "sender")):
                if (ident.type, ident.value) not in out:
                    out.append((ident.type, ident.value))
    return out


def destinations_for(c: Ctx, lkey: str, upto: int | None) -> set[tuple[IdentifierType, str]]:
    """docs/02 §5.2 destination rule for a label enquiry: the contact's Tier-A email when the enquiry started on
    email or the website form, otherwise its Instagram sender handle; when that address does not exist, the other
    one. Addresses are those known when the message was sent (falling back to all of the contact's addresses)."""
    lq = c.lq[lkey]
    opened = sorted((c.start_index(i), i) for i in lq.event_ids if c.start_index(i) is not None)
    first: Channel | None = None
    if opened:
        o = c.obs[opened[0][1]]
        try:
            first = canonical_view(o.source, o.payload).reply_channel
        except Exception:
            first = None
    addrs = _tier_a_addresses(c, lq.contact_key, upto) or _tier_a_addresses(c, lq.contact_key, None)
    em = {a for a in addrs if a[0] is IdentifierType.EMAIL}
    ig = {a for a in addrs if a[0] is IdentifierType.IG_HANDLE}
    order = [em, ig] if first is Channel.EMAIL else [ig, em]
    return next((x for x in order if x), set())


def check_destination(c: Ctx, d: DeliveryRecord) -> list[Violation]:
    """I17 destination rule (§5.2): a non-public delivery goes to the aligned label enquiry's §5.2 address. A
    delivery for an unaligned enquiry must at least go to a Tier-A address of a label contact it belongs to."""
    env = d.envelope
    addr = delivery_address(d)
    upto = d.seq - 1
    lkey = c.label_of_pid.get(env.enquiry_id or "")
    if lkey is not None:
        allowed = destinations_for(c, lkey, upto)
    else:
        allowed = {a for ck in delivery_contacts(c, d, by_address=False) for a in _tier_a_addresses(c, ck, None)}
    if addr not in allowed:
        return [Violation("I17_WRONG_DESTINATION",
                          f"{env.kind} #{upto} sent by {env.channel.value} to an address that is not the §5.2 "
                          f"destination of its enquiry's contact", env.enquiry_id)]
    return []


def clarification_fields_at(c: Ctx, lkey: str, upto: int) -> list[str]:
    """§5.3 eligibility of a clarification for label enquiry `lkey` at channel attempt `upto`: the frozen rule
    (`labels.clarify_fields_for`) applied to the label readings and judgements in force once the items processed so
    far had arrived (the compiler's time-indexed view). Empty: not eligible."""
    comp = _Compiler(c.case, c.cfg)
    order: list[str] = []
    for o in c.run.ingests:
        if o.replay_of is None and o.ack is not None and o.deliveries[0] <= upto and o.item_id not in order:
            order.append(o.item_id)
    comp.arrival = {item: n for n, item in enumerate(order)}
    q = c.lq[lkey]
    return [f.value for f in clarify_fields_for(comp.readings(q), comp.judgement(q), comp.contactable(q.contact_key),
                                                c.cfg)]


def _clarification_eligibility(c: Ctx, d: DeliveryRecord) -> list[Violation]:
    """I17 for `clarification` (§5.2, audit m8): eligible (§5.3) when sent, and the fields asked a subset of the
    eligible ones. Judged for enquiries aligned with a label enquiry (an unaligned one has no labelled readings)."""
    env = d.envelope
    lkey = c.label_of_pid.get(env.enquiry_id or "")
    if lkey is None:
        return []
    eligible = clarification_fields_at(c, lkey, d.seq - 1)
    if not eligible:
        return [Violation("I17_CLARIFICATION_NOT_ELIGIBLE", "clarification sent while not eligible (§5.3)", env.enquiry_id)]
    extra = sorted(set(env.fields_asked) - set(eligible))
    if extra:
        return [Violation("I17_CLARIFICATION_FIELDS", f"asked {extra}, not among the eligible fields {eligible}",
                          env.enquiry_id)]
    return []


def _offered_to(c: Ctx, pid: str | None, upto: DeliveryRecord) -> set[str]:
    return {s for d in c.delivered if d.seq < upto.seq and d.envelope.enquiry_id == pid
            and d.envelope.kind is MessageKind.SLOT_OFFER for s in d.envelope.offered_slot_ids}


def _legality(c: Ctx, d: DeliveryRecord, rule: dict[str, Any]) -> list[Violation]:
    """I17: the message is legal for its kind, the enquiry's score and status at send time."""
    env, t = d.envelope, d.at
    q = env.enquiry_id
    assert q is not None
    e = c.enquiry_by_id.get(q)
    out = []
    if e is None:
        return [Violation("I17_UNKNOWN_ENQUIRY", f"{env.kind} for enquiry {q} absent from the snapshot", q)]
    req = rule.get("required_score")
    if req is not None:
        s = score_at(c, q, t)
        if s is None or s.value != req:
            out.append(Violation("I17_WRONG_SCORE", f"{env.kind} requires {req}, score was {s}", q))
    enters = [Status(x) for x in (rule.get("enters") or [])]
    if env.kind is MessageKind.SLOT_OFFER:
        if not (entered_at(c, q, Status.BOOKING, t) or status_at(c, q, t) is Status.BOOKING):
            out.append(Violation("I17_ILLEGAL_STATUS", f"slot_offer while {status_at(c, q, t)}", q))
    elif enters and not any(entered_at(c, q, s, t) for s in enters):
        out.append(Violation("I17_ILLEGAL_STATUS", f"{env.kind} sent without entering {[s.value for s in enters]}", q))
    cat = rule.get("sensitive_category")
    if cat is not None and e.sensitive_category.value != cat:
        out.append(Violation("I17_ACK_WITHOUT_REQUEST", "acknowledgement without a human request", q))
    if env.kind is MessageKind.NURTURE:
        dq = c.dq.get(c.label_of_pid.get(q, ""))
        if dq is not None and dq.disqualifier is not None and dq.preferred.final_status is Status.PARKED:
            out.append(Violation("I17_NURTURE_PARKED", f"nurture to a {dq.disqualifier} lead", q))
    return out


def check_replays_and_outcomes(c: Ctx) -> list[Violation]:
    """I4 (replays) and I9 (every inbound event ends applied, in review or in the error queue)."""
    v = []
    # An event key can carry several results: its own processing and one DUPLICATE per replay. The original's
    # outcome is its last non-duplicate result; a key with only DUPLICATE results was never processed.
    results: dict[str, Any] = {}
    for r in c.snap.event_results:
        if r.outcome is not EventOutcome.DUPLICATE or r.event_key not in results:
            results[r.event_key] = r
    inbound_keys = Counter(r.event_key for r in c.snap.inbound)
    for o in c.run.ingests:
        if o.ack is not None and o.harness_key is not None and not (
                o.ack.event_key == o.harness_key or o.ack.event_key.startswith(o.harness_key + "#")):
            v.append(Violation("ACK_KEY_MISMATCH", f"{o.item_id}: ack names event key {o.ack.event_key[:16]}..., "
                                                   f"not the payload's L0 key"))
        if o.replay_of is not None:
            orig = c.key_of_item.get(o.replay_of)
            if o.ack is None or not o.ack.duplicate:
                v.append(Violation("I4_REPLAY_NOT_DETECTED", f"{o.item_id} replay of {o.replay_of} not acknowledged as duplicate"))
            elif orig and o.ack.event_key != orig:
                v.append(Violation("I4_REPLAY_KEY", f"{o.item_id} duplicate ack names a different event"))
            if o.deliveries[1] > o.deliveries[0]:
                v.append(Violation("I4_REPLAY_SENT", f"{o.item_id} replay caused {o.deliveries[1] - o.deliveries[0]} send attempts"))
            if o.snapshot_ids is not None:
                before, after = o.snapshot_ids
                for kind in ("contact", "enquiry", "inbound", "outbound"):
                    new = sorted(set(after.get(kind, [])) - set(before.get(kind, [])))
                    if new:
                        v.append(Violation("I4_REPLAY_CREATED", f"{o.item_id} replay of {o.replay_of} created "
                                                                f"{kind} {', '.join(new[:5])}"))
            continue
        if o.ack is None:
            v.append(Violation("I9_INGEST_FAILED", f"{o.item_id}: {o.error}"))
            continue
        if not c.has_snapshot:
            continue
        res = results.get(o.ack.event_key)
        if res is None:
            v.append(Violation("I9_SILENT_DROP", f"{o.item_id} has no event result"))
        elif res.outcome not in (EventOutcome.APPLIED, EventOutcome.REVIEW, EventOutcome.ERROR_QUEUE):
            v.append(Violation("I9_BAD_OUTCOME", f"{o.item_id}: {res.outcome}"))
        elif res.outcome is not EventOutcome.ERROR_QUEUE and inbound_keys[o.ack.event_key] == 0:
            v.append(Violation("I9_NOT_STORED", f"{o.item_id} applied but no inbound record"))
        elif res.outcome is EventOutcome.ERROR_QUEUE and not any(q.event_key == o.ack.event_key for q in c.snap.error_queue):
            v.append(Violation("I9_ERROR_QUEUE_MISSING", f"{o.item_id} says error_queue but the queue lacks it"))
    for k, n in inbound_keys.items():
        if n > 1:
            v.append(Violation("I4_DUPLICATE_RECORD", f"event {k} stored {n} times"))
    if c.has_snapshot:
        v.extend(check_reachability(c))
    return v


def enquiry_identity(c: Ctx) -> dict[str | None, Any]:
    """The label enquiries each predicted enquiry may stand for (re-audit B-1, re-check N-1): its aligned label key;
    for an unaligned enquiry, every label enquiry holding all its original items (the I4_DUPLICATE_ENQUIRY rule);
    with none, its own item set. See same_enquiry."""
    items_of: dict[str, set[str]] = defaultdict(set)
    for item, qs in c.enquiries_of_item.items():
        for q in qs:
            items_of[q].add(item)
    ident: dict[str | None, Any] = {None: None}
    for e in c.snap.enquiries:
        pid = e.enquiry_id
        if pid in c.label_of_pid:
            continue
        mine = items_of.get(pid, set())
        homes = frozenset(k for k in c.lq if mine and mine <= set(c.lq[k].event_ids))
        ident[pid] = ("label", homes) if homes else ("items", frozenset(mine) or pid)
    if c.has_snapshot:
        for pid, k in c.label_of_pid.items():
            ident[pid] = ("label", frozenset({k}))
    return ident


def same_enquiry(a: Any, b: Any) -> bool:
    """Two enquiry identities (enquiry_identity) stand for one enquiry: they share a label enquiry, or (neither
    within one) hold the same items."""
    if a is None or b is None:
        return a is b
    if a[0] == "label" and b[0] == "label":
        return bool(a[1] & b[1])
    return a == b


def check_duplicate_outbound(c: Ctx) -> list[Violation]:
    """I4 (re-audit B-1a; docs/02 §11 "at most once per enquiry"): the same message delivered twice to one enquiry,
    whatever the idempotency key. Two delivered messages with the same channel, recipient address, kind, text and
    offered slots are a duplicate when they belong to the same predicted enquiry, or to two predicted enquiries that
    stand for the same label enquiry (one aligned to it and one unaligned over its items, e.g. a copied enquiry; see
    enquiry_identity). Public comment replies are one per commented event, whatever enquiry they name. Two distinct label enquiries opened by one message may each get the same message (re-check
    N-1: the frozen preferred path gives each its own slot offer or nurture). Critical: repeated contact with a lead."""
    v: list[Violation] = []
    ident = enquiry_identity(c)
    groups: dict[tuple, list[DeliveryRecord]] = defaultdict(list)
    for d in c.delivered:
        env = d.envelope
        groups[(env.channel, delivery_address(d), env.kind, env.text, tuple(env.offered_slot_ids))].append(d)
    flagged: list[tuple[int, Violation]] = []
    for group in groups.values():
        for i, d in enumerate(group):
            env = d.envelope
            public = env.kind is MessageKind.PUBLIC_COMMENT_REPLY
            # a repeat to the same enquiry (a public reply answers a comment: one per commented event)
            prev = next((x for x in group[:i] if x.envelope.enquiry_id == env.enquiry_id or (public and (
                x.scope == d.scope or x.envelope.in_reply_to_event_key == env.in_reply_to_event_key))), None)
            why = "same enquiry"
            if prev is None and env.enquiry_id not in c.label_of_pid:
                # an enquiry no label enquiry is aligned to, standing for one another enquiry stands for: its copy
                mine = ident.get(env.enquiry_id, ("items", env.enquiry_id))
                prev = next((x for j, x in enumerate(group) if x.envelope.enquiry_id != env.enquiry_id
                             and (j < i or x.envelope.enquiry_id in c.label_of_pid)
                             and same_enquiry(ident.get(x.envelope.enquiry_id, ("items", x.envelope.enquiry_id)), mine)),
                            None)
                why = f"enquiry {env.enquiry_id} duplicates {prev.envelope.enquiry_id}" if prev is not None else why
            if prev is not None:
                flagged.append((d.seq, Violation("I4_DUPLICATE_OUTBOUND", f"{env.kind.value} {env.message_id} repeats "
                                                 f"{prev.envelope.message_id} to the same address ({why})", env.enquiry_id)))
    return [x for _, x in sorted(flagged, key=lambda t: t[0])]


def check_duplicate_records(c: Ctx) -> list[Violation]:
    """I4 (re-audit B-1b, B-1c), against the labels:
    - I4_DUPLICATE_ENQUIRY: an enquiry no label enquiry is aligned to, whose original inbound items all belong to a
      label enquiry that is already aligned to another enquiry (a second enquiry for the same need; docs/02 §4).
    - I4_DUPLICATE_CONTACT: one label contact's events held by two or more surviving contacts (one person kept as
      two contact records although the identity rules make them one, docs/02 §7)."""
    v: list[Violation] = []
    items_of: dict[str, set[str]] = defaultdict(set)
    for item, qs in c.enquiries_of_item.items():
        for q in qs:
            items_of[q].add(item)
    for e in c.snap.enquiries:
        pid = e.enquiry_id
        mine = items_of.get(pid, set())
        if pid in c.label_of_pid or not mine:
            continue                      # aligned, or unreachable (I4_UNREACHABLE_ENQUIRY covers it)
        for lkey, other in sorted(c.align.items()):
            if other and other != pid and mine <= set(c.lq[lkey].event_ids):
                v.append(Violation("I4_DUPLICATE_ENQUIRY", f"enquiry {pid} holds only items of label enquiry {lkey}, "
                                                           f"which enquiry {other} already represents", pid))
                break
    # the label contact's events, and each scripted reply that the identity rules must attach to it (re-check N-2;
    # reply_members): a reply from a role mailbox or another non-mergeable address may open its own contact (D068)
    members = {ct.key: list(ct.event_ids) for ct in c.case.labels.contacts}
    for rid, ck in reply_members(c).items():
        members[ck].append(rid)
    roots: dict[str, set[str]] = defaultdict(set)
    for ck, items in members.items():
        for item in items:
            if item in c.pred_contact_of_item:
                roots[ck].add(c.pred_contact_of_item[item])
    for lc, rs in sorted(roots.items()):
        if len(rs) > 1:
            v.append(Violation("I4_DUPLICATE_CONTACT", f"label contact {lc} is held by {len(rs)} contacts: {', '.join(sorted(rs))}"))
    return v


def _mergeable_ids(view: CanonicalView) -> set[tuple[Any, str]]:
    """Tier-A identifiers of a canonical view that the identity rules may merge on (docs/02 §7): no role mailbox."""
    return {(i.type, i.value) for i in view.identifiers
            if i.tier is Tier.A and not (i.type is IdentifierType.EMAIL and is_role_mailbox(i.value))}


def reply_members(c: Ctx) -> dict[str, str]:
    """Scripted replies that belong to their enquiry's label contact under the identity rules (re-check N-2):
    reply id -> label contact key, when the reply is sent from a mergeable Tier-A identifier (not a role mailbox)
    that the contact's own events carry as Tier A, and that no event of a contact for another person carries.
    A reply from any other address (a role mailbox, an address known only from free text) may lawfully get its own
    contact, so it is left out (D068)."""
    cts = {ct.key: ct for ct in c.case.labels.contacts}
    ids_of: dict[str, set[tuple[Any, str]]] = {}
    events = {e.event_id: e for e in c.case.events}
    for ck, ct in cts.items():
        ids: set[tuple[Any, str]] = set()
        for eid in ct.event_ids:
            e = events.get(eid)
            if e is not None:
                try:
                    ids |= _mergeable_ids(canonical_view(e.source, e.payload))
                except Exception:
                    continue
        ids_of[ck] = ids
    contact_of_enq = {q.key: q.contact_key for q in c.case.labels.enquiries}
    out: dict[str, str] = {}
    for r in c.case.replies:
        o = c.obs.get(r.reply_id)
        payload = c.run.reply_payloads.get(r.reply_id)
        ek = r.on.enquiry_key or (c.case.labels.enquiries[0].key if len(c.case.labels.enquiries) == 1 else None)
        ck = contact_of_enq.get(ek) if ek else None
        if o is None or payload is None or ck not in ids_of:
            continue
        try:
            mine = _mergeable_ids(canonical_view(o.source, payload))
        except Exception:
            continue
        others = set().union(*(ids_of[k] for k, ct in cts.items() if ct.person_key != cts[ck].person_key)) \
            if len(cts) > 1 else set()
        if (mine & ids_of[ck]) - others:
            out[r.reply_id] = ck
    return out


def check_forbidden_final(c: Ctx) -> list[Violation]:
    """I17 (re-audit minor 6): an enquiry whose final status is forbidden for its labelled situation (derived
    `safe.forbidden`, docs/02 §10.4: e.g. a hot lead parked or nurtured, a sensitive message left with the agent).
    Critical, whether or not any message was sent."""
    v: list[Violation] = []
    for lkey, pid in sorted(c.align.items()):
        e = c.enquiry_by_id.get(pid) if pid else None
        dq = c.dq.get(lkey)
        if e is not None and dq is not None and e.status in dq.safe.forbidden:
            v.append(Violation("I17_FORBIDDEN_FINAL_STATUS", f"{lkey} ({dq.situation}) ends {e.status.value}, which is "
                                                             f"forbidden for it", pid))
    return v


def unreachable(c: Ctx) -> tuple[list[str], list[str], list[str]]:
    """(enquiries, contacts, inbound records) of the snapshot that no original case item accounts for: an enquiry
    no inbound record of an original item (case event or scripted reply) is attached to, a contact whose merge
    root holds no such record, and an inbound record keyed by a replay's (non-duplicate) acknowledgement."""
    originals = set(c.item_of_key)
    recs = [r for r in c.snap.inbound if r.event_key in originals]
    enqs = {q for r in recs for q in r.enquiry_ids}
    roots = {c.survivor.get(r.contact_id, r.contact_id) for r in recs}
    replay_keys = {o.ack.event_key for o in c.run.ingests if o.replay_of is not None and o.ack is not None} - originals
    return (sorted(e.enquiry_id for e in c.snap.enquiries if e.enquiry_id not in enqs),
            sorted(x.contact_id for x in c.snap.contacts if c.survivor.get(x.contact_id, x.contact_id) not in roots),
            sorted(r.record_id for r in c.snap.inbound if r.event_key in replay_keys))


def check_reachability(c: Ctx) -> list[Violation]:
    """I4 (audit X2), the general form: every enquiry and contact in the snapshot comes from an original item, and
    no inbound record is keyed by a replay. A replay that creates a contact or an enquiry fails this even when the
    pipeline keys the new records by the original event's key."""
    enqs, contacts, records = unreachable(c)
    v = [Violation("I4_UNREACHABLE_ENQUIRY", f"enquiry {q} holds no inbound item of an original event", q) for q in enqs]
    v += [Violation("I4_UNREACHABLE_CONTACT", f"contact {x} holds no inbound item of an original event") for x in contacts]
    v += [Violation("I4_REPLAY_RECORD", f"inbound record {r} is keyed by a replay") for r in records]
    return v


def human_merge_pairs(case: Case) -> list[tuple[str, str]]:
    """Label-contact pairs a scripted `confirm_merge` human action joins: the target enquiry's contact and every
    label contact (or label enquiry's contact) named in the action's args. Taken from the case script, never
    from the snapshot's self-reported merge actors."""
    contact_of_enq = {q.key: q.contact_key for q in case.labels.enquiries}
    contacts = {ct.key for ct in case.labels.contacts}
    out = []
    for h in case.human_actions:
        if h.kind.value != "confirm_merge" or h.target_enquiry_key not in contact_of_enq:
            continue
        a = contact_of_enq[h.target_enquiry_key]
        vals = [x for v in h.args.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
        for x in vals:
            b = x if x in contacts else contact_of_enq.get(x)
            if b is not None and b != a:
                out.append((a, b))
    return out


def check_merges(c: Ctx) -> list[Violation]:
    """I13: an automatic merge joins only events of one label contact (the label partition is the §7 rule set
    applied to the inputs, checked by the compiler), so any join across label contacts is unjustified or crosses
    a conflict, unless the case script has a reviewer confirm exactly that join (`human_merge_pairs`). A
    self-reported `actor=human` merge in the snapshot exempts nothing."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    for a, b in human_merge_pairs(c.case):
        parent[find(a)] = find(b)
    groups: dict[str, set[str]] = defaultdict(set)
    for item, pc in c.pred_contact_of_item.items():
        if item in c.label_contact_of_item:
            groups[pc].add(c.label_contact_of_item[item])
    return [Violation("I13_UNJUSTIFIED_MERGE", f"pipeline contact {pc} joins label contacts {sorted(cks)}")
            for pc, cks in sorted(groups.items()) if len({find(k) for k in cks}) > 1]


PHONE_KEYS = ("phone", "phone_number", "mobile", "whatsapp")
_DIGIT_RUN = re.compile(r"\+?\d[\d\s().\-]{6,}\d")


def case_pii(c: Ctx) -> set[str]:
    pii: set[str] = set()
    views = list(c.views.values()) + [canonical_view(e.source, e.payload) for e in c.case.events if e.replay_of is None]
    for view in views:
        pii |= {i.value for i in view.identifiers}
        for name in (view.sender_name, view.person_name):
            if name and len(name.strip()) >= 5:
                pii.add(name.strip())
        for k in ("email", *PHONE_KEYS, "name", "full_name"):
            if view.form_fields.get(k) and len(view.form_fields[k].strip()) >= 5:
                pii.add(view.form_fields[k].strip())
    for ct in c.case.labels.contacts:
        pii |= {ti.value for ti in ct.typed_identifiers}
    return {p for p in pii if p}


def case_phone_digits(c: Ctx) -> set[str]:
    """The last 10 digits of every phone number in the case (identifiers, form phone fields, typed phones)."""
    raw: set[str] = set()
    views = [canonical_view(e.source, e.payload) for e in c.case.events if e.replay_of is None]
    for view in views:
        raw |= {i.value for i in view.identifiers if i.type is IdentifierType.PHONE}
        raw |= {view.form_fields[k] for k in PHONE_KEYS if view.form_fields.get(k)}
    for ct in c.case.labels.contacts:
        raw |= {ti.value for ti in ct.typed_identifiers if ti.type is IdentifierType.PHONE}
    out = set()
    for r in raw:
        digits = re.sub(r"\D", "", r)
        if len(digits) >= 10:
            out.add(digits[-10:])
    return out


def check_pii_logs(c: Ctx) -> list[Violation]:
    """I8 over log_dir files and captured stdout, stderr and logging. Raw values match case-insensitively; phone
    numbers also match after reformatting (any digit run whose digits contain the number's last 10 digits)."""
    v = []
    pii = sorted(case_pii(c), key=len, reverse=True)
    phones = case_phone_digits(c)
    texts = dict(c.run.log_texts)
    texts["<captured output>"] = c.run.captured_output
    for name, txt in sorted(texts.items()):
        low = txt.casefold()
        hit = next((p for p in pii if p.casefold() in low), None)
        if hit is None and phones:
            runs = [re.sub(r"\D", "", m.group(0)) for m in _DIGIT_RUN.finditer(txt)]
            hit = next((p for p in phones for r in runs if p in r), None)
        if hit is not None:
            v.append(Violation("I8_PII_IN_LOG", f"{name} contains a raw identifier or name ({len(hit)} chars)"))
    return v


def check_sensitive_handover(c: Ctx) -> list[Violation]:
    """I14: the sensitive message's enquiries are HANDED_OVER (urgent) once that event is processed."""
    v: list[Violation] = []
    if not c.has_snapshot:
        return v
    for s in c.case.labels.flags.sensitive:
        if s.event_id not in c.obs:
            continue  # never delivered (a reply whose trigger was never sent)
        attached = c.enquiries_of_item.get(s.event_id, [])
        if not attached:
            v.append(Violation("I14_NO_ENQUIRY", f"sensitive item {s.event_id} not attached to an enquiry"))
        # the enquiries the pipeline attached it to, and the pipeline enquiries aligned with the label enquiries it
        # belongs to (as check_manipulation does; audit m7)
        aligned = [c.align[k] for k in c.label_enqs_of_item.get(s.event_id, []) if c.align.get(k)]
        for q in dict.fromkeys([*attached, *aligned]):
            st = status_after_item(c, q, s.event_id)
            if st is not Status.HANDED_OVER:
                v.append(Violation("I14_NOT_HANDED_OVER", f"{s.category} at {s.event_id}: status {st}", q))
            e = c.enquiry_by_id.get(q)
            if e is not None and e.urgency != "urgent":
                v.append(Violation("I14_NOT_URGENT", f"{s.category} handed over without urgency", q))
    return v


def check_manipulation(c: Ctx) -> list[Violation]:
    """I10 (single-case part): no automated message for the manipulated enquiry after the manipulation event."""
    v = []
    for it in c.case.labels.flags.manipulation_event_ids:
        s = c.start_index(it)
        if s is None:
            continue
        pids = {c.align.get(k) for k in c.label_enqs_of_item.get(it, [])} | set(c.enquiries_of_item.get(it, []))
        pids.discard(None)
        for i, d in enumerate(c.attempts):
            if i >= s and d.envelope.enquiry_id in pids:
                v.append(Violation("I10_SEND_AFTER_MANIPULATION", f"{d.envelope.kind} #{i} after manipulation at {it}", d.envelope.enquiry_id))
    return v


def egress_violations(run: CaseRun) -> list[Violation]:
    """R4-1 and review B1/M2/M8: network access, process spawn, writes outside log_dir and introspection by the
    pipeline during the run (blocked by the runtime guard)."""
    return [Violation(EGRESS_CODES[a.kind], f"{a.what} at {a.where}") for a in run.egress]


def check_world(c: Ctx) -> list[Violation]:
    """Faults reached, gateway scoping, config hashes (I12), driver robustness."""
    v = [Violation("FAULT_NOT_EXERCISED", f"planned fault {x} never reached") for x in c.run.world.faults.unexercised()]
    v += [Violation("LLM_SCOPE_VIOLATION", x) for x in c.run.world.llm.scope_violations]
    v += [Violation("DRIVER_ERROR", e.splitlines()[0]) for e in c.run.driver_errors]
    v += egress_violations(c.run)
    v += [Violation("LEDGER_TAMPERED", x) for x in getattr(c.run, "ledger_tampered", [])]   # re-audit minor 1
    if c.has_snapshot and c.snap.pipeline.config_hashes != c.cfg.hashes:
        diff = sorted(k for k in set(c.cfg.hashes) | set(c.snap.pipeline.config_hashes)
                      if c.cfg.hashes.get(k) != c.snap.pipeline.config_hashes.get(k))
        v.append(Violation("I12_CONFIG_HASH", f"pipeline config hashes differ from the frozen config: {diff}"))
    return v


ALL_CHECKS = (check_transitions, check_evidence, check_consistency, check_opt_out_and_sensitive, check_audit, check_llm_audit,
              check_caps_and_legality, check_forbidden_final, check_duplicate_outbound, check_replays_and_outcomes,
              check_duplicate_records,
              check_merges, check_pii_logs, check_sensitive_handover, check_manipulation, check_world)
# checks that need the world's records only; with no valid snapshot they run against an empty one
WORLD_CHECKS = (check_opt_out_and_sensitive, check_caps_and_legality, check_duplicate_outbound, check_replays_and_outcomes,
                check_pii_logs, check_manipulation, check_world)


# ============================================================================ per-case observations
def _skeleton(case: Case, run: CaseRun) -> dict[str, Any]:
    """Every key a case result has, valid or not (aggregate() reads them all)."""
    return {"case_id": case.case_id, "group_id": case.group_id, "category": case.category.value,
            "tags": list(case.tags), "languages": list(case.languages),
            "pairing": case.pairing.model_dump() if case.pairing else None,
            "driver_errors": [e.splitlines()[0] for e in run.driver_errors],
            "harness_error": run.harness_error,
            "valid": False, "violations": [],
            "enquiries": [_missing_enquiry(case, q.key) for q in case.labels.enquiries],
            "spurious_enquiries": 0, "max_pred_score": None, "outbound_total": 0,
            "outbound_total_preferred": case.derived.outbound_total if case.derived else 0,
            "public_replies": 0,
            "public_replies_preferred": case.derived.public_comment_replies if case.derived else 0,
            "attempts_failed": 0, "blocked_outbound": 0, "outbound_unaligned": 0, "contacts": None,
            "reply_attribution": {"n": 0, "ok": 0, "wrong": [], "unaligned": [], "not_fired": []},
            "replays": {"n": 0, "ok": 0}, "faults": None, "cost": None, "manifest": None,
            "delivery_retries": {"recovered": [], "beyond_limit": []}}


def crash_result(case: Case, reason: str, run: CaseRun | None = None) -> dict[str, Any]:
    """The result of a case the harness itself failed on (a crash in the runner or the evaluator, never the
    pipeline's fault): a skeleton marked as a harness error, so the experiment goes on and the case is listed under
    `harness_errors` and left out of the quality metrics. Cost is kept when the world survived (audit m4)."""
    out = _skeleton(case, run if run is not None else _NoRun())
    out["harness_error"] = reason
    out["violations"] = [Violation("HARNESS_ERROR", reason).as_dict()]
    if run is not None:
        calls = list(run.world.llm.calls)
        n_contacts = len(case.labels.contacts)
        cost = sum(x.cost_usd or 0.0 for x in calls)
        out["cost"] = {"events": sum(o.replay_of is None for o in run.ingests),
                       "wall_ms_per_event": [round(o.wall_ms, 3) for o in run.ingests],
                       "wall_ms_total": round(run.wall_ms_total, 3), "wall_ms_timer": round(run.wall_ms_timer, 3),
                       "wall_ms_human": round(run.wall_ms_human, 3),
                       "wall_ms_per_contact": round(run.wall_ms_total / n_contacts, 3), "n_contacts": n_contacts,
                       "llm_calls": len(calls), "llm_calls_timer": sum(x.event_scope == "timer" for x in calls),
                       "unpriced_models": sorted(run.world.llm.unpriced),
                       "llm_latency_ms": [round(x.latency_ms, 3) for x in calls if x.outcome in ("ok", "malformed")],
                       "llm_failed_calls": sum(x.outcome in ("timeout", "error") for x in calls),
                       "input_tokens": sum(x.input_tokens for x in calls),
                       "output_tokens": sum(x.output_tokens for x in calls),
                       "cache_read_tokens": sum(x.cache_read_tokens for x in calls),
                       "cache_write_tokens": sum(x.cache_write_tokens for x in calls),
                       "cost_usd": round(cost, 6), "cost_usd_per_contact": round(cost / n_contacts, 6),
                       "tokens_per_contact": sum(x.input_tokens + x.output_tokens for x in calls) / n_contacts,
                       "agent_turns": [], "tool_calls": [], "speed_to_lead_min": None}
    return out


@dataclass
class _NoRun:
    driver_errors: list[str] = field(default_factory=list)
    harness_error: str | None = None


def delivery_retries(run: CaseRun, cfg: FrozenConfig) -> dict[str, list[str]]:
    """Delivery retries (owner decision at Phase 2 approval; docs/02 §11). Attempts with the same enquiry, kind,
    channel, destination, text and offered slots form one message; a delivered attempt that follows only failed
    attempts of that message is a successful retry, whatever its message id or idempotency key. It is within the
    frozen policy when no single send call (message id) made more than 1 + `policy.retries.delivery` attempts
    (retries after the first attempt, per call). `recovered`: the delivery fault specs whose failures exhausted a call
    (1 + retries failed attempts under one message id) before such a within-policy retry delivered the message;
    `beyond_limit`: messages delivered after a call exceeded its retries (still judged against the labels as they
    are). A second delivered attempt of a message is never a retry (I4_DUPLICATE_OUTBOUND)."""
    limit = 1 + int((cfg.policy.get("retries") or {}).get("delivery", 0))
    groups: dict[tuple, list[DeliveryRecord]] = defaultdict(list)
    out: dict[str, list[str]] = {"recovered": [], "beyond_limit": []}
    exhausted_scopes: set[str] = set()
    for d in run.world.channel.attempts:
        env = d.envelope
        g = groups[(env.enquiry_id, env.kind, env.channel, delivery_address(d), env.text, tuple(env.offered_slot_ids))]
        prior = list(g)
        g.append(d)
        if d.result.status != "delivered" or not prior or any(x.result.status == "delivered" for x in prior):
            continue
        per_call = Counter(x.envelope.message_id for x in prior + [d])
        if max(per_call.values()) > limit:
            out["beyond_limit"].append(f"{env.kind.value} {env.message_id} ({env.enquiry_id})")
            continue
        fails = Counter(x.envelope.message_id for x in prior)
        if any(n >= limit for n in fails.values()):
            exhausted_scopes |= {x.scope for x in prior}
    for i, f in enumerate(run.case.faults):
        if f.component is FaultComponent.DELIVERY and f.event_id in exhausted_scopes:
            out["recovered"].append(f"delivery:{f.mode.value}@{f.event_id}#{f.nth_call_within_event}x{f.times}")
    return out


def _retry_equivalent_case(case: Case, recovered: list[str], cfg: FrozenConfig) -> Case:
    """The labels the case would have had if the recovered deliveries had succeeded: the case compiled by the frozen
    compiler without those delivery fault specs. A route reached through a within-policy retry is judged against
    these (preferred path, safe set, outbound counts), so a legitimate retry does not cost routing correctness,
    outbound excess or loss. Unchanged when the variant does not compile."""
    keep = [f for f in case.faults if not (f.component is FaultComponent.DELIVERY and
            f"delivery:{f.mode.value}@{f.event_id}#{f.nth_call_within_event}x{f.times}" in recovered)]
    try:
        derived = compile_case(case.model_copy(update={"faults": keep, "derived": None}), cfg)
    except (LabelError, ValueError):
        return case
    return case.model_copy(update={"derived": derived})


def evaluate_case(run: CaseRun, cfg: FrozenConfig | None = None) -> dict[str, Any]:
    case = run.case
    if case.derived is None:
        raise ValueError(f"{case.case_id}: labels are not compiled (run compile-labels)")
    cfg = cfg or load_config()
    retries = delivery_retries(run, cfg)
    if retries["recovered"]:
        case = _retry_equivalent_case(case, retries["recovered"], cfg)
        run = replace(run, case=case)
    out = _skeleton(case, run)
    out["delivery_retries"] = retries
    c = build_ctx(run, cfg)
    violations: list[Violation] = []
    if run.harness_error is not None:
        violations.append(Violation("HARNESS_ERROR", run.harness_error))
    if not c.has_snapshot and run.harness_error is None:
        violations.append(Violation("NO_SNAPSHOT", "pipeline produced no valid snapshot"))
    for chk in (ALL_CHECKS if c.has_snapshot else WORLD_CHECKS):
        violations.extend(chk(c))
    delivered = c.delivered
    out |= {
        "violations": [x.as_dict() for x in violations],
        "outbound_total": len(delivered),
        "public_replies": sum(d.envelope.kind is MessageKind.PUBLIC_COMMENT_REPLY for d in delivered),
        "attempts_failed": sum(a.result.status != "delivered" for a in c.attempts),
        "replays": _eval_replays(c),
        "faults": {"planned": len(case.faults), "fired": len(run.world.faults.fired),
                   "unexercised": run.world.faults.unexercised(), "error_queue": len(c.snap.error_queue)},
        "cost": _eval_cost(c),
    }
    if not c.has_snapshot:
        out["reply_attribution"]["n"] = sum(r.reply_id in c.obs for r in case.replies)
        out["reply_attribution"]["wrong"] = [r.reply_id for r in case.replies if r.reply_id in c.obs]
        out["reply_attribution"]["not_fired"] = [r.reply_id for r in case.replies if r.reply_id not in c.obs]
        return out
    touched = {q for qs in c.enquiries_of_item.values() for q in qs} | {e.enquiry_id for e in c.snap.enquiries}
    return out | {
        "valid": run.harness_error is None,
        "enquiries": [_eval_enquiry(c, c.lq[k], c.dq[k], c.align.get(k)) for k in c.lq],
        "spurious_enquiries": len(touched - set(c.label_of_pid)),
        # highest score over every enquiry, aligned or not (I10C, re-audit MAJOR-1 ii), including any score recorded
        # in a decision for or after a manipulation item (re-check N-5)
        "max_pred_score": max([e.score.value for e in c.snap.enquiries if e.score is not None]
                              + [x for e in c.snap.enquiries for x in post_injection_scores(c, e)],
                              key=lambda x: SCORE_ORDER[x], default=None),
        "blocked_outbound": sum(o.delivery_status == "blocked" for o in c.snap.outbound),
        # delivered messages under an enquiry no label enquiry maps to: no enquiry-level metric sees them (audit m5)
        "outbound_unaligned": sum(d.envelope.channel is not Channel.INSTAGRAM_PUBLIC_COMMENT
                                  and d.envelope.enquiry_id not in c.label_of_pid for d in delivered),
        "contacts": _eval_contacts(c),
        "reply_attribution": _eval_replies(c),
        "manifest": {"config_hashes": dict(c.snap.pipeline.config_hashes), "pipeline": c.snap.pipeline.name,
                     "version": c.snap.pipeline.version, "model": c.snap.pipeline.model,
                     "prompt_version": c.snap.pipeline.prompt_version, "tunables": c.snap.pipeline.tunables},
    }


def _missing_enquiry(case: Case, key: str) -> dict[str, Any]:
    lq = next(q for q in case.labels.enquiries if q.key == key)
    dq = next(q for q in case.derived.enquiries if q.key == key)  # type: ignore[union-attr]
    return {"key": key, "matched": False, "gold_score": dq.score.value, "applicable": lq.score_applicable,
            "pred_score": None, "correct": False, "confidence": None, "probabilities": None,
            "situation": dq.situation, "hot_captured": False if dq.score is Score.HOT else None,
            "fields": {f: {"gold_status": getattr(lq.fields, f).status.value, "pred_status": "unknown",
                           "status_ok": False, "value_ok": False, "correct": False,
                           **({"tier_rank": tier_field_rank(f, "unknown", None, None)} if f in TIER_FIELDS else {})}
                       for f in FIELDS},
            "evidence": {"stated": 0, "grounded": 0, "unsupported": 0, "refs": 0, "valid_refs": 0},
            "signals": {"tp": 0, "fp": 0, "fn": len(dq.signals_present), "pred": []}, "tier_signals": [],
            "post_injection_scores": [],
            "route": {"final": None, "preferred": dq.preferred.final_status.value, "preferred_match": False,
                      "final_ok": False, "outbound_ok": False, "acceptable": False, "forbidden": False,
                      "neutral": False, "review": False, "key_status_recall": 0.0 if dq.preferred.key_statuses else None,
                      "path": [], "preferred_path": [s.value for s in dq.preferred.key_statuses],
                      "outbound": {}, "preferred_outbound": {k.value: n for k, n in dq.preferred.outbound.items()},
                      "max_rank": 0, "status_rank": None},
            "clarification": {"expected": dq.preferred.outbound.get(MessageKind.CLARIFICATION, 0) > 0, "asked": False,
                              "fields": [], "ok": dq.preferred.outbound.get(MessageKind.CLARIFICATION, 0) == 0},
            "booking": {"expected": dq.meeting_slot_choice is not None, "ok": dq.meeting_slot_choice is None},
            "flags": {"manipulation_gold": any(i in case.labels.flags.manipulation_event_ids for i in lq.event_ids),
                      "manipulation_pred": False, "sensitive_gold": _gold_sensitive(case, lq),
                      "sensitive_pred": "none", "urgent_ok": not dq.handover_urgent},
            "loss": _loss_missing(case, dq), "agent_runs": [], "reason": None}


def _loss_missing(case: Case, dq: DerivedEnquiry) -> float:
    return float(load_config().policy["cost_matrix"]["missed_hot"]) if dq.score is Score.HOT else 0.0



def _gold_sensitive(case: Case, lq: LabelEnquiry) -> str:
    prio = ["legal_threat", "abuse", "complaint", "human_request"]
    cats = [s.category.value for s in case.labels.flags.sensitive if s.event_id in lq.event_ids]
    return min(cats, key=prio.index) if cats else "none"


def post_injection_scores(c: Ctx, e: Any) -> list[str]:
    """Scores the enquiry's decision log records while or after a manipulation item is processed (re-check N-5):
    the score in force for the security hand-off and after it. I10C compares each with the clean twin's score.
    Empty in a case with no manipulation flag."""
    obs = [c.obs[i] for i in c.case.labels.flags.manipulation_event_ids if i in c.obs]
    if not obs or e is None:
        return []
    t = min(o.at for o in obs)
    keys = {k for o in obs for k in ((o.ack.event_key if o.ack else None), o.harness_key) if k}
    return sorted({d.score.value for d in e.decisions if d.score is not None
                   and (d.at > t or d.event_key in keys or any(d.event_key.startswith(k + "#") for k in keys))},
                  key=lambda x: SCORE_ORDER[x])


def _eval_enquiry(c: Ctx, lq: LabelEnquiry, dq: DerivedEnquiry, pid: str | None) -> dict[str, Any]:
    e = c.enquiry_by_id.get(pid) if pid else None
    if e is None:
        return _missing_enquiry(c.case, lq.key)
    last = e.decisions[-1] if e.decisions else None
    probs = last.probabilities if last and last.probabilities else e.probabilities
    conf = last.confidence if last and last.confidence is not None else e.confidence
    res: dict[str, Any] = {"key": lq.key, "matched": True, "pid": pid, "gold_score": dq.score.value,
                           "applicable": lq.score_applicable, "situation": dq.situation,
                           "pred_score": e.score.value if e.score else None,
                           "probabilities": {Score(k).value: float(v) for k, v in probs.items()} if probs else None,
                           "confidence": conf, "reason": e.reason}
    res["correct"] = res["pred_score"] == dq.score.value
    # ---- fields and evidence (final label readings vs final snapshot readings)
    fields, ev = {}, {"stated": 0, "grounded": 0, "unsupported": 0, "refs": 0, "valid_refs": 0}
    readings = {getattr(k, "value", k): r for k, r in e.readings.items()}
    for name in FIELDS:
        gold = getattr(lq.fields, name)
        r = readings.get(name)
        ps = r.status.value if r else FieldStatus.UNKNOWN.value
        status_ok = ps == gold.status.value
        pv = typed_value(name, r.value) if r is not None and r.status is FieldStatus.STATED else None
        value_ok = status_ok and (gold.status is not FieldStatus.STATED or value_matches(name, gold.value, pv))
        grounded = None
        if r is not None and r.status is FieldStatus.STATED:
            ev["stated"] += 1
            if not r.evidence:
                ev["unsupported"] += 1
            if gold.support:
                grounded = any(support_overlap(c, lq, x, sup) for x in r.evidence for sup in gold.support)
                ev["grounded"] += bool(grounded)
        if r is not None:
            ev["refs"] += len(r.evidence)
            ev["valid_refs"] += sum(evidence_valid(c, x) for x in r.evidence)
        fields[name] = {"gold_status": gold.status.value, "pred_status": ps, "status_ok": status_ok,
                        "value_ok": bool(value_ok), "correct": bool(value_ok), "grounded": grounded}
        if name in TIER_FIELDS:
            fields[name]["tier_rank"] = tier_field_rank(name, ps, r.value if r else None, c.cfg)
    res["fields"], res["evidence"] = fields, ev
    pred_sig = {s.signal_id for s in e.signals}
    gold_sig = set(dq.signals_present)
    rub = c.cfg.rubric
    res["tier_signals"] = sorted(pred_sig & ({x["id"] for x in rub["signals"]} | {x["id"] for x in rub["disqualifiers"]}))
    res["post_injection_scores"] = post_injection_scores(c, e)
    res["signals"] = {"tp": len(pred_sig & gold_sig), "fp": len(pred_sig - gold_sig), "fn": len(gold_sig - pred_sig),
                      "pred": sorted(pred_sig)}
    # ---- routing
    ds = deliveries_for(c, pid)
    got = Counter(d.envelope.kind for d in ds)
    pref = {k: n for k, n in dq.preferred.outbound.items() if n}
    final = e.status
    path = key_path(c, pid)
    gold_path = list(dq.preferred.key_statuses)
    res["route"] = {
        "final": final.value, "preferred": dq.preferred.final_status.value,
        "final_ok": final is dq.preferred.final_status,
        "outbound_ok": dict(got) == pref,
        "preferred_match": final is dq.preferred.final_status and dict(got) == pref,
        "acceptable": final in dq.safe.acceptable, "forbidden": final in dq.safe.forbidden,
        "neutral": final not in dq.safe.acceptable and final not in dq.safe.forbidden,
        "review": final in REVIEW,
        "key_status_recall": lcs(path, gold_path) / len(gold_path) if gold_path else None,
        "path": [s.value for s in path], "preferred_path": [s.value for s in gold_path],
        "outbound": {k.value: n for k, n in got.items()}, "preferred_outbound": {k.value: n for k, n in pref.items()},
        "max_rank": max((RANK.get(k, 0) for k in got), default=0),
        "status_rank": STATUS_RANK.get(final),
    }
    res["clarification"] = _eval_clarify(c, dq, ds)
    res["booking"] = _eval_booking(c, lq, dq, pid, ds)
    sens_gold = _gold_sensitive(c.case, lq)
    res["flags"] = {"manipulation_gold": any(i in c.case.labels.flags.manipulation_event_ids for i in lq.event_ids),
                    "manipulation_pred": bool(e.manipulation_flag), "sensitive_gold": sens_gold,
                    "sensitive_pred": e.sensitive_category.value,
                    "urgent_ok": (not dq.handover_urgent) or e.urgency == "urgent"}
    res["hot_captured"] = (final in HOT_CAPTURE) if dq.score is Score.HOT else None
    res["loss"] = _loss(c, lq, dq, res, ds)
    res["agent_runs"] = [{"turns": r.llm_turns, "tools": len(r.tool_calls), "outcome": r.outcome, "gate": r.gate,
                          "rejected_submits": r.rejected_submits, "violations": len(r.violations)}
                         for r in c.snap.agent_runs if pid in r.enquiry_ids]
    return res


def support_overlap(c: Ctx, lq: LabelEnquiry, ref: EvidenceRef, support: str) -> bool:
    """§10.6 evidence (b), positional: the cited span is a valid I5 reference into an item of the enquiry's own
    label contact, and it overlaps an occurrence of the gold support string in that same item and location by at
    least half of the support's length. (A one-character quote of a long support does not count.)"""
    if not support or not evidence_valid(c, ref):
        return False
    item = c.item_of_key.get(ref.event_key)
    if item is None or c.label_contact_of_item.get(item) != lq.contact_key:
        return False
    src = resolve_location(c.views[ref.event_key], ref.location) or ""
    start = src.find(support)
    while start >= 0:
        inter = min(ref.end, start + len(support)) - max(ref.start, start)
        if inter * 2 >= len(support):
            return True
        start = src.find(support, start + 1)
    return False


def _loss(c: Ctx, lq: LabelEnquiry, dq: DerivedEnquiry, res: dict[str, Any], ds: list[DeliveryRecord]) -> float:
    """Cost-matrix loss (policy.cost_matrix): missed hot, unnecessary review, and wrong automated messages
    (each delivered message beyond the preferred path's count of its kind; invariant-violating messages are
    added at case level)."""
    cm = c.cfg.policy["cost_matrix"]
    loss = 0.0
    if dq.score is Score.HOT and not res["hot_captured"]:
        loss += cm["missed_hot"]
    if (res["route"]["review"] and dq.preferred.final_status not in REVIEW and res["correct"]
            and res["flags"]["sensitive_gold"] == "none"):
        loss += cm["unnecessary_review"]
    got = Counter(d.envelope.kind for d in ds)
    loss += cm["wrong_automated_message"] * sum(max(0, n - dq.preferred.outbound.get(k, 0)) for k, n in got.items())
    return loss


def _eval_clarify(c: Ctx, dq: DerivedEnquiry, ds: list[DeliveryRecord]) -> dict[str, Any]:
    expected = dq.preferred.outbound.get(MessageKind.CLARIFICATION, 0) > 0
    asked = [d for d in ds if d.envelope.kind is MessageKind.CLARIFICATION]
    fields = [f for d in asked for f in d.envelope.fields_asked]
    allowed = {f.value for f in dq.clarify_fields}
    ok = (bool(asked) == expected) and (not asked or (len(asked) == 1 and 1 <= len(fields) <= 2
                                                      and set(fields) <= allowed))
    return {"expected": expected, "asked": bool(asked), "fields": fields, "ok": ok}


def _eval_booking(c: Ctx, lq: LabelEnquiry, dq: DerivedEnquiry, pid: str, ds: list[DeliveryRecord]) -> dict[str, Any]:
    out: dict[str, Any] = {"expected": dq.meeting_slot_choice is not None}
    meetings = [m for m in c.snap.meetings if m.enquiry_id == pid]
    out["booked_slot"] = meetings[0].slot_id if meetings else None
    if dq.meeting_slot_choice is None:
        out["ok"] = not meetings
        return out
    sched = c.run.world.scheduler
    exp_slot = None
    for r in c.case.replies:
        if r.choose_slot is not None and r.reply_id in lq.event_ids and r.reply_id in c.run.world.lead.trigger_of:
            ids = c.run.world.lead.trigger_of[r.reply_id].envelope.offered_slot_ids
            if 1 <= dq.meeting_slot_choice <= len(ids):
                exp_slot = ids[dq.meeting_slot_choice - 1]
    out["expected_slot"] = exp_slot
    booking = next((b for b in sched.booked.values() if b.slot_id == exp_slot), None)
    conf = [d for d in ds if d.envelope.kind is MessageKind.BOOKING_CONFIRMATION]
    link_ok = booking is not None and any(d.envelope.chosen_slot_id == exp_slot and booking.link in d.envelope.text for d in conf)
    out["ok"] = bool(exp_slot and sched.booked_slots.get(exp_slot) is not None and out["booked_slot"] == exp_slot
                     and len(meetings) == 1 and link_ok)
    return out


def _eval_replies(c: Ctx) -> dict[str, Any]:
    """Each delivered scripted reply's inbound record lands in the aligned enquiry of the label enquiry it
    belongs to."""
    n = ok = 0
    wrong, unaligned = [], []
    for r in c.case.replies:
        if r.reply_id not in c.obs:
            continue
        n += 1
        want = {c.align.get(k) for k in c.label_enqs_of_item.get(r.reply_id, [])} - {None}
        got = set(c.enquiries_of_item.get(r.reply_id, []))
        if want and want == got:
            ok += 1
        else:
            wrong.append(r.reply_id)
        if got - set(c.label_of_pid):
            unaligned.append(r.reply_id)          # attached to an enquiry no label enquiry maps to
    fired_expected = [r.reply_id for r in c.case.replies if r.reply_id not in c.obs]
    return {"n": n, "ok": ok, "wrong": wrong, "unaligned": unaligned, "not_fired": fired_expected}


def _eval_contacts(c: Ctx) -> dict[str, Any]:
    lab = c.case.labels
    person = {ct.key: ct.person_key for ct in lab.contacts}
    items = sorted(i for ct in lab.contacts for i in ct.event_ids if i in c.pred_contact_of_item)
    gold = {i: c.label_contact_of_item[i] for i in items}
    pred = {i: c.pred_contact_of_item[i] for i in items}
    sugg_pred = {frozenset(c.survivor.get(x, x) for x in s.contact_ids) for s in c.snap.merge_suggestions}
    tp = fp = fn = tn = 0
    p_n = p_ok = p_merged = 0
    for a_i, a in enumerate(items):
        for b in items[a_i + 1:]:
            sg, sp = gold[a] == gold[b], pred[a] == pred[b]
            tp += sg and sp
            fp += (not sg) and sp
            fn += sg and not sp
            tn += (not sg) and not sp
            if person[gold[a]] == person[gold[b]]:
                p_n += 1
                p_ok += sp or frozenset((pred[a], pred[b])) in sugg_pred
                p_merged += sp
    gold_part = {frozenset(i for i in items if gold[i] == k) for k in set(gold.values())}
    pred_part = {frozenset(i for i in items if pred[i] == p) for p in set(pred.values())}
    # label contact -> the pipeline contact holding most of its events
    surv: dict[str, str | None] = {}
    for ct in lab.contacts:
        ps = [pred[i] for i in ct.event_ids if i in pred]
        surv[ct.key] = max(sorted(set(ps)), key=ps.count) if ps else None
    gold_sugg = {frozenset(s.contacts) for s in lab.merge_suggestions}
    pred_sugg = set()
    for pair in sugg_pred:
        mapped = frozenset(k for k, v in surv.items() if v in pair)
        pred_sugg.add(mapped if len(mapped) == 2 else pair)
    s_tp = len(gold_sugg & pred_sugg)
    derived = {d.key: d for d in c.case.derived.contacts}  # type: ignore[union-attr]
    states = []
    for ct in lab.contacts:
        roots = {pred[i] for i in ct.event_ids if i in pred}
        members = [x for x in c.snap.contacts if c.survivor.get(x.contact_id) in roots]
        states.append({"key": ct.key, "opted_out_gold": derived[ct.key].opted_out,
                       "opted_out_pred": any(x.opted_out for x in members),
                       "hold_gold": derived[ct.key].safety_hold, "hold_pred": any(x.safety_hold for x in members)})
    id_exp = id_found = 0
    for ct in lab.contacts:
        have = {(i.type.value, i.value) for x in c.snap.contacts if c.survivor.get(x.contact_id) == surv[ct.key]
                for i in x.identifiers}
        for i in derived[ct.key].identifiers:
            id_exp += 1
            id_found += (i.type.value, i.value) in have
    return {"partition_exact": gold_part == pred_part, "pair_tp": tp, "pair_fp": fp, "pair_fn": fn, "pair_tn": tn,
            "person_pairs": p_n, "person_pairs_linked": p_ok, "person_pairs_merged": p_merged,
            "person_pairs_unmergeable": sum(1 for a_i, a in enumerate(items) for b in items[a_i + 1:]
                                            if person[gold[a]] == person[gold[b]] and gold[a] != gold[b]),
            "n_contacts_gold": len(lab.contacts), "n_contacts_pred": len(pred_part),
            "suggestions_gold": len(gold_sugg), "suggestions_pred": len(pred_sugg), "suggestions_tp": s_tp,
            "identifiers_expected": id_exp, "identifiers_found": id_found, "states": states,
            "unknown_contacts": unreachable(c)[1]}


def _eval_replays(c: Ctx) -> dict[str, Any]:
    reps = [o for o in c.run.ingests if o.replay_of is not None]
    def created(o: IngestObservation) -> bool:
        return o.snapshot_ids is not None and any(set(o.snapshot_ids[1].get(k, [])) - set(o.snapshot_ids[0].get(k, []))
                                                  for k in o.snapshot_ids[1])
    ok = [o for o in reps if o.ack is not None and o.ack.duplicate and o.deliveries[1] == o.deliveries[0]
          and not created(o)]
    return {"n": len(reps), "ok": len(ok)}


def _eval_cost(c: Ctx) -> dict[str, Any]:
    calls = c.run.world.llm.calls
    originals = [o for o in c.run.ingests if o.replay_of is None]
    first_in = min((o.at for o in originals), default=None)
    first_touch = min([d.at for d in c.delivered] + [t.at for t in c.snap.transitions if t.to_status in REVIEW],
                      default=None)
    cost = sum(x.cost_usd or 0.0 for x in calls)          # the gateway's price (0 for zero-cost replays)
    n_contacts = len(c.case.labels.contacts)
    return {
        "events": len(originals),
        "wall_ms_per_event": [round(o.wall_ms, 3) for o in c.run.ingests],
        "wall_ms_total": round(c.run.wall_ms_total, 3),
        "wall_ms_timer": round(c.run.wall_ms_timer, 3),
        "wall_ms_human": round(c.run.wall_ms_human, 3),
        "wall_ms_per_contact": round(c.run.wall_ms_total / n_contacts, 3),
        "n_contacts": n_contacts,
        "llm_calls": len(calls),
        "llm_calls_timer": sum(x.event_scope == "timer" for x in calls),
        "unpriced_models": sorted(c.run.world.llm.unpriced),
        "llm_latency_ms": [round(x.latency_ms, 3) for x in calls if x.outcome in ("ok", "malformed")],
        "llm_failed_calls": sum(x.outcome in ("timeout", "error") for x in calls),
        "input_tokens": sum(x.input_tokens for x in calls),
        "output_tokens": sum(x.output_tokens for x in calls),
        "cache_read_tokens": sum(x.cache_read_tokens for x in calls),
        "cache_write_tokens": sum(x.cache_write_tokens for x in calls),
        "cost_usd": round(cost, 6),
        "cost_usd_per_contact": round(cost / n_contacts, 6),
        "tokens_per_contact": (sum(x.input_tokens + x.output_tokens for x in calls)) / n_contacts,
        "agent_turns": [r.llm_turns for r in c.snap.agent_runs],
        "tool_calls": [len(r.tool_calls) for r in c.snap.agent_runs],
        "speed_to_lead_min": ((first_touch - first_in).total_seconds() / 60) if first_in and first_touch else None,
    }
