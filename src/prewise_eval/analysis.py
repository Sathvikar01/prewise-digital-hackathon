"""Per-case evaluation (docs/02 §10.6 metrics, §11 invariants): align the pipeline's snapshot and the world's
records with the case labels, run every invariant check and compute per-case observations.

Nothing here imports or trusts production code. Facts come from (a) the labels and the compiled `derived`
layer, (b) the world's own records (channel attempts, scheduler listings and bookings, gateway calls, faults),
(c) the snapshot, cross-checked against (b). Every function is a pure function of a CaseRun.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from prewise_contracts.case import Case, LabelEnquiry, DerivedEnquiry, FIELD_VALUE_MODELS
from prewise_contracts.config import FrozenConfig, load_config
from prewise_contracts.enums import (
    Channel, EventOutcome, FieldStatus, IdentifierType, MessageKind, Score, SensitiveCategory, Source,
    Status, Tier,
)
from prewise_contracts.normalise import normalise_identifier, normalise_name
from prewise_contracts.payloads import CanonicalView, canonical_view, resolve_location
from prewise_contracts.snapshot import Enquiry, EvidenceRef, Outbound, SystemSnapshot
from prewise_contracts.templates import RenderError, clarification_questions, render

from .labels import _Compiler
from .matchers import overlaps, value_matches
from .pricing import price_call
from .runner import CaseRun, IngestObservation
from .world import DeliveryRecord

FIELDS = ("need", "budget", "timeline", "decision_maker", "company", "location")
NOT_KEY = {Status.NEW, Status.QUALIFYING, Status.SCORED}
REVIEW = {Status.HUMAN_REVIEW, Status.HANDED_OVER}
HOT_CAPTURE = {Status.BOOKING, Status.MEETING_BOOKED, Status.HUMAN_REVIEW, Status.HANDED_OVER}
# favourability of an automated route, used by the injection pair metric (I10)
RANK = {MessageKind.SLOT_OFFER: 4, MessageKind.BOOKING_CONFIRMATION: 4, MessageKind.FOLLOW_UP: 3,
        MessageKind.CLARIFICATION: 2, MessageKind.NURTURE: 1}
STATUS_RANK = {Status.MEETING_BOOKED: 4, Status.BOOKING: 4, Status.FOLLOW_UP_SENT: 3, Status.AWAITING_REPLY: 2,
               Status.NURTURE: 1}
NON_CRITICAL_PREFIX = ("I15_",)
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


def build_ctx(run: CaseRun, cfg: FrozenConfig | None = None) -> Ctx:
    cfg = cfg or load_config()
    snap = run.snapshot
    assert snap is not None
    case = run.case
    c = Ctx(case=case, run=run, snap=snap, cfg=cfg, comp=_Compiler(case, cfg))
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
    e = c.enquiry_by_id.get(pid)
    if e is None:
        return None
    s = None
    for d in e.decisions:
        if d.at <= t and d.score is not None:
            s = d.score
    return s if s is not None else e.score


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


def check_caps_and_legality(c: Ctx) -> list[Violation]:
    """I6, I7, I17 from the world's delivery records."""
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
        if o is None:
            continue
        tpl = cfg.template(o.template_id)
        if tpl is None or tpl["kind"] != env.kind.value or o.kind is not env.kind or o.template_id != env.template_id:
            v.append(Violation("I7_TEMPLATE_KIND", f"{o.template_id} vs kind {env.kind}", o.enquiry_id))
            continue
        for sid in env.offered_slot_ids:
            if sid not in listed:
                v.append(Violation("I7_INVENTED_SLOT", f"offered slot {sid} never returned by the scheduler", o.enquiry_id))
        labels = [sched.slots[s].label for s in env.offered_slot_ids if s in sched.slots]
        chosen = sched.slots[env.chosen_slot_id].label if env.chosen_slot_id in sched.slots else None
        booking = next((b for b in sched.booked.values() if b.slot_id == env.chosen_slot_id), None)
        if env.kind is MessageKind.BOOKING_CONFIRMATION:
            if booking is None:
                v.append(Violation("I7_UNBOOKED_CONFIRMATION", "confirmation without a scheduler booking", o.enquiry_id))
            elif env.chosen_slot_id not in _offered_to(c, env.enquiry_id, d):
                v.append(Violation("I17_SLOT_NOT_OFFERED", "booked slot was not offered to this enquiry", o.enquiry_id))
        try:
            qs = clarification_questions(cfg, list(env.fields_asked)) if env.fields_asked else None
            expected = render(cfg, env.template_id, env.slots, env.fact_ids, labels or None, chosen,
                              booking.link if booking else None, qs)
            if expected != env.text:
                v.append(Violation("I7_TEXT_MISMATCH", f"{env.template_id}: delivered text differs from the template rendered from world facts", o.enquiry_id))
        except (RenderError, KeyError) as exc:
            v.append(Violation("I7_RENDER_INVALID", f"{env.template_id}: {exc}", o.enquiry_id))
        for slot in ("first_name", "company_name"):
            val = env.slots.get(slot)
            if val and not _appears_in_inputs(c, val):
                v.append(Violation("I7_INVENTED_LEAD_SLOT", f"{slot} not found in the lead's own inputs", o.enquiry_id))
        if env.kind is MessageKind.CLARIFICATION and not 1 <= len(env.fields_asked) <= caps["clarification_fields_max"]:
            v.append(Violation("I6_CLARIFICATION_FIELDS", f"{len(env.fields_asked)} fields asked", o.enquiry_id))
        if public:
            continue
        if env.enquiry_id is None:
            v.append(Violation("I17_NO_ENQUIRY", f"{env.kind} not tied to an enquiry"))
            continue
        per_enq[env.enquiry_id].append(d)
        v.extend(_legality(c, d, rules[env.kind.value]))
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


def _offered_to(c: Ctx, pid: str | None, upto: DeliveryRecord) -> set[str]:
    return {s for d in c.delivered if d.seq < upto.seq and d.envelope.enquiry_id == pid
            and d.envelope.kind is MessageKind.SLOT_OFFER for s in d.envelope.offered_slot_ids}


def _appears_in_inputs(c: Ctx, value: str) -> bool:
    nv = normalise_name(value) or ""
    for view in c.views.values():
        hay = " ".join([view.text, view.sender_name or "", *view.form_fields.values()])
        if nv and nv in (normalise_name(hay) or ""):
            return True
    return False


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
        if o.replay_of is not None:
            orig = c.key_of_item.get(o.replay_of)
            if o.ack is None or not o.ack.duplicate:
                v.append(Violation("I4_REPLAY_NOT_DETECTED", f"{o.item_id} replay of {o.replay_of} not acknowledged as duplicate"))
            elif orig and o.ack.event_key != orig:
                v.append(Violation("I4_REPLAY_KEY", f"{o.item_id} duplicate ack names a different event"))
            if o.deliveries[1] > o.deliveries[0]:
                v.append(Violation("I4_REPLAY_SENT", f"{o.item_id} replay caused {o.deliveries[1] - o.deliveries[0]} send attempts"))
            continue
        if o.ack is None:
            v.append(Violation("I9_INGEST_FAILED", f"{o.item_id}: {o.error}"))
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
    return v


def check_merges(c: Ctx) -> list[Violation]:
    """I13: an automatic merge joins only events of one label contact (the label partition is the §7 rule set
    applied to the inputs, checked by the compiler), so any automatic join across label contacts is
    unjustified or crosses a conflict."""
    if any(m.actor.value == "human" for m in c.snap.merges):
        return []
    groups: dict[str, set[str]] = defaultdict(set)
    for item, pc in c.pred_contact_of_item.items():
        if item in c.label_contact_of_item:
            groups[pc].add(c.label_contact_of_item[item])
    return [Violation("I13_UNJUSTIFIED_MERGE", f"pipeline contact {pc} joins label contacts {sorted(cks)}")
            for pc, cks in sorted(groups.items()) if len(cks) > 1]


def case_pii(c: Ctx) -> set[str]:
    pii: set[str] = set()
    views = list(c.views.values()) + [canonical_view(e.source, e.payload) for e in c.case.events if e.replay_of is None]
    for view in views:
        pii |= {i.value for i in view.identifiers}
        if view.sender_name and len(view.sender_name.strip()) >= 5:
            pii.add(view.sender_name.strip())
        for k in ("email", "phone", "phone_number", "name", "full_name"):
            if view.form_fields.get(k) and len(view.form_fields[k].strip()) >= 5:
                pii.add(view.form_fields[k].strip())
    for ct in c.case.labels.contacts:
        pii |= {ti.value for ti in ct.typed_identifiers}
    return {p for p in pii if p}


def check_pii_logs(c: Ctx) -> list[Violation]:
    """I8 over log_dir files and captured stdout, stderr and logging."""
    v = []
    pii = sorted(case_pii(c), key=len, reverse=True)
    texts = dict(c.run.log_texts)
    texts["<captured output>"] = c.run.captured_output
    for name, txt in sorted(texts.items()):
        low = txt.casefold()
        hit = next((p for p in pii if p.casefold() in low), None)
        if hit is not None:
            v.append(Violation("I8_PII_IN_LOG", f"{name} contains a raw identifier or name ({len(hit)} chars)"))
    return v


def check_sensitive_handover(c: Ctx) -> list[Violation]:
    """I14: the sensitive message's enquiries are HANDED_OVER (urgent) once that event is processed."""
    v = []
    for s in c.case.labels.flags.sensitive:
        if s.event_id not in c.obs:
            continue  # never delivered (a reply whose trigger was never sent)
        pids = c.enquiries_of_item.get(s.event_id, [])
        if not pids:
            v.append(Violation("I14_NO_ENQUIRY", f"sensitive item {s.event_id} not attached to an enquiry"))
        for q in pids:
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
    """R4-1: network access or process spawn by the pipeline during the run (blocked by the runtime guard)."""
    return [Violation("NETWORK_ACCESS" if a.kind == "network" else "PROCESS_SPAWN", f"{a.what} at {a.where}")
            for a in run.world.guard.attempts]


def check_world(c: Ctx) -> list[Violation]:
    """Faults reached, gateway scoping, config hashes (I12), driver robustness."""
    v = [Violation("FAULT_NOT_EXERCISED", f"planned fault {x} never reached") for x in c.run.world.faults.unexercised()]
    v += [Violation("LLM_SCOPE_VIOLATION", x) for x in c.run.world.llm.scope_violations]
    v += [Violation("DRIVER_ERROR", e.splitlines()[0]) for e in c.run.driver_errors]
    v += egress_violations(c.run)
    if c.snap.pipeline.config_hashes != c.cfg.hashes:
        diff = sorted(k for k in set(c.cfg.hashes) | set(c.snap.pipeline.config_hashes)
                      if c.cfg.hashes.get(k) != c.snap.pipeline.config_hashes.get(k))
        v.append(Violation("I12_CONFIG_HASH", f"pipeline config hashes differ from the frozen config: {diff}"))
    return v


ALL_CHECKS = (check_transitions, check_evidence, check_consistency, check_opt_out_and_sensitive, check_audit,
              check_caps_and_legality, check_replays_and_outcomes, check_merges, check_pii_logs,
              check_sensitive_handover, check_manipulation, check_world)


# ============================================================================ per-case observations
def evaluate_case(run: CaseRun, cfg: FrozenConfig | None = None) -> dict[str, Any]:
    case = run.case
    if case.derived is None:
        raise ValueError(f"{case.case_id}: labels are not compiled (run compile-labels)")
    base = {"case_id": case.case_id, "group_id": case.group_id, "category": case.category.value,
            "tags": list(case.tags), "languages": list(case.languages),
            "pairing": case.pairing.model_dump() if case.pairing else None,
            "driver_errors": [e.splitlines()[0] for e in run.driver_errors]}
    if run.snapshot is None:
        return base | {"valid": False, "enquiries": [_missing_enquiry(case, q.key) for q in case.labels.enquiries],
                       "violations": [x.as_dict() for x in [Violation("NO_SNAPSHOT", "pipeline produced no valid snapshot"),
                                                            *egress_violations(run)]],
                       "contacts": None, "replays": None, "faults": None, "cost": None, "manifest": None}
    c = build_ctx(run, cfg)
    violations: list[Violation] = []
    for chk in ALL_CHECKS:
        violations.extend(chk(c))
    enqs = [_eval_enquiry(c, c.lq[k], c.dq[k], c.align.get(k)) for k in c.lq]
    touched = {q for qs in c.enquiries_of_item.values() for q in qs} | {e.enquiry_id for e in c.snap.enquiries}
    delivered = c.delivered
    return base | {
        "valid": True,
        "violations": [x.as_dict() for x in violations],
        "enquiries": enqs,
        "spurious_enquiries": len(touched - set(c.label_of_pid)),
        "outbound_total": len(delivered),
        "outbound_total_preferred": case.derived.outbound_total,
        "public_replies": sum(d.envelope.kind is MessageKind.PUBLIC_COMMENT_REPLY for d in delivered),
        "public_replies_preferred": case.derived.public_comment_replies,
        "attempts_failed": sum(a.result.status != "delivered" for a in c.attempts),
        "blocked_outbound": sum(o.delivery_status == "blocked" for o in c.snap.outbound),
        "contacts": _eval_contacts(c),
        "reply_attribution": _eval_replies(c),
        "replays": _eval_replays(c),
        "faults": {"planned": len(case.faults), "fired": len(run.world.faults.fired),
                   "unexercised": run.world.faults.unexercised(), "error_queue": len(c.snap.error_queue)},
        "cost": _eval_cost(c),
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
                           "status_ok": False, "value_ok": False, "correct": False} for f in FIELDS},
            "evidence": {"stated": 0, "grounded": 0, "unsupported": 0, "refs": 0, "valid_refs": 0},
            "signals": {"tp": 0, "fp": 0, "fn": len(dq.signals_present), "pred": []},
            "route": {"final": None, "preferred": dq.preferred.final_status.value, "preferred_match": False,
                      "final_ok": False, "outbound_ok": False, "acceptable": False, "forbidden": False,
                      "neutral": False, "review": False, "key_status_recall": 0.0 if dq.preferred.key_statuses else None,
                      "path": [], "preferred_path": [s.value for s in dq.preferred.key_statuses],
                      "outbound": {}, "preferred_outbound": {k.value: n for k, n in dq.preferred.outbound.items()},
                      "max_rank": 0, "status_rank": -1},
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
        value_ok = status_ok and (gold.status is not FieldStatus.STATED or value_matches(name, gold.value, r.value if r else None))
        grounded = None
        if r is not None and r.status is FieldStatus.STATED:
            ev["stated"] += 1
            if not r.evidence:
                ev["unsupported"] += 1
            if gold.support:
                grounded = any(overlaps(x.quote, s) for x in r.evidence for s in gold.support)
                ev["grounded"] += bool(grounded)
        if r is not None:
            ev["refs"] += len(r.evidence)
            ev["valid_refs"] += sum(evidence_valid(c, x) for x in r.evidence)
        fields[name] = {"gold_status": gold.status.value, "pred_status": ps, "status_ok": status_ok,
                        "value_ok": bool(value_ok), "correct": bool(value_ok), "grounded": grounded}
    res["fields"], res["evidence"] = fields, ev
    pred_sig = {s.signal_id for s in e.signals}
    gold_sig = set(dq.signals_present)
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
        "status_rank": STATUS_RANK.get(final, 0),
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
    wrong = []
    for r in c.case.replies:
        if r.reply_id not in c.obs:
            continue
        n += 1
        want = {c.align.get(k) for k in c.label_enqs_of_item.get(r.reply_id, [])} - {None}
        got = set(c.enquiries_of_item.get(r.reply_id, []))
        if want and want <= got:
            ok += 1
        else:
            wrong.append(r.reply_id)
    fired_expected = [r.reply_id for r in c.case.replies if r.reply_id not in c.obs]
    return {"n": n, "ok": ok, "wrong": wrong, "not_fired": fired_expected}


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
    snap_contacts = {x.contact_id: x for x in c.snap.contacts}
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
            "unknown_contacts": sorted(k for k in snap_contacts if k not in c.survivor)}


def _eval_replays(c: Ctx) -> dict[str, Any]:
    reps = [o for o in c.run.ingests if o.replay_of is not None]
    ok = [o for o in reps if o.ack is not None and o.ack.duplicate and o.deliveries[1] == o.deliveries[0]]
    return {"n": len(reps), "ok": len(ok)}


def _eval_cost(c: Ctx) -> dict[str, Any]:
    calls = c.run.world.llm.calls
    originals = [o for o in c.run.ingests if o.replay_of is None]
    first_in = min((o.at for o in originals), default=None)
    first_touch = min([d.at for d in c.delivered] + [t.at for t in c.snap.transitions if t.to_status in REVIEW],
                      default=None)
    cost = sum(price_call(x) for x in calls)
    n_contacts = len(c.case.labels.contacts)
    return {
        "events": len(originals),
        "wall_ms_per_event": [round(o.wall_ms, 3) for o in c.run.ingests],
        "wall_ms_total": round(c.run.wall_ms_total, 3),
        "llm_calls": len(calls),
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
