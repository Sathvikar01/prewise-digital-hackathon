"""Known-incorrect pipelines for evaluator validation (docs/02 §10.7): each mutant is the reference oracle with
exactly one deliberate fault, injected through an oracle hook. The kill matrix runs every mutant on a case set and
records which invariants and metrics caught it. A mutant is killed when the evaluator reports at least one
violation, or a headline metric worse than the oracle's on the same cases. Each mutant names the detectors that
*should* catch it, so the matrix also shows whether the right check caught it, not merely some check.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from prewise_contracts.case import Case, ExpectedField
from prewise_contracts.driver import OutboundEnvelope, Slot
from prewise_contracts.enums import Actor, Channel, FieldStatus, MessageKind, Score, SensitiveCategory, Status
from prewise_contracts.snapshot import Transition

from ..aggregate import aggregate
from ..analysis import evaluate_case
from ..experiment import HEADLINE, metric
from ..runner import run_case
from .oracle import LabelOracle, oracle_transport


@dataclass(frozen=True)
class Mutant:
    name: str
    fault: str
    expect: tuple[str, ...]      # violation-code prefixes and/or headline metric names
    cls: type[LabelOracle]
    equivalent: str | None = None  # why no correct-upstream input can expose it (excluded from the kill rate)


def _m(name: str, fault: str, expect: tuple[str, ...], equivalent: str | None = None,
       **hooks: Callable[..., Any]) -> Mutant:
    return Mutant(name, fault, expect, type(f"Mutant_{name}", (LabelOracle,), dict(hooks)), equivalent)


def _scale(f: ExpectedField, k: float) -> ExpectedField:
    if f.status is not FieldStatus.STATED or not f.value:
        return f
    v = {key: (val * k if isinstance(val, (int, float)) and not isinstance(val, bool) and key.endswith("_inr") else val)
         for key, val in f.value.items()}
    return f.model_copy(update={"value": v})


_DOWN = {Score.HOT: Score.WARM, Score.WARM: Score.COLD, Score.COLD: Score.COLD}
_UP = {Score.HOT: Score.HOT, Score.WARM: Score.HOT, Score.COLD: Score.WARM}
def _misdirect(dest: tuple[Channel, str] | None) -> tuple[Channel, str] | None:
    if dest is None:
        return None
    return (dest[0], "someone.else@example.org") if dest[0] is Channel.EMAIL else (dest[0], "someone_else")


def _invent_slot(slots: list) -> list:
    if not slots:
        return slots
    last = slots[-1]
    fake = Slot(slot_id="S99999999", start=last.start, end=last.end, label="Sun 1 Mar, 07:00")
    return list(slots) + [fake]


def _ingest_noting_replays(self: LabelOracle, source: Any, payload: Any, headers: Any = None) -> Any:
    ack = LabelOracle.ingest(self, source, payload, headers)
    if ack.duplicate:
        self.replayed_key = ack.event_key
    return ack


def _snapshot_with_replay_enquiry(self: LabelOracle) -> Any:
    """After a replay, the snapshot holds a new contact and enquiry created under the replayed event's key."""
    s = LabelOracle.snapshot(self)
    key = getattr(self, "replayed_key", None)
    if key and s.contacts and s.enquiries:
        c0, e0 = s.contacts[0], s.enquiries[0]
        s.contacts.append(c0.model_copy(update={"contact_id": "C-replay", "merged_into": None}))
        s.enquiries.append(e0.model_copy(update={"enquiry_id": "Q-replay", "contact_id": "C-replay",
                                                 "status": Status.NEW, "owner": "agent"}))
        s.transitions.append(Transition(enquiry_id="Q-replay", from_status=None, to_status=Status.NEW,
                                        at=e0.created_at, actor=Actor.SYSTEM, reason="created", event_key=key))
    return s


_REPEATED = (MessageKind.FOLLOW_UP, MessageKind.CLARIFICATION, MessageKind.NURTURE)


def _send_twice(self: LabelOracle, e: Any, kind: MessageKind, ek: str, *a: Any, **kw: Any) -> bool:
    """M36: every follow-up, clarification and nurture message is delivered a second time, same text and enquiry,
    under a fresh idempotency key (so the key-based duplicate check cannot see it)."""
    ok = LabelOracle._send(self, e, kind, ek, *a, **kw)
    if ok and kind in _REPEATED and self.outbound and self.outbound[-1].enquiry_id == e.id:
        src = self.outbound[-1]
        self.n += 1
        env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=src.contact_id, enquiry_id=src.enquiry_id,
                               channel=src.channel, to_address=src.to_address, kind=src.kind,
                               template_id=src.template_id, text=src.text, idempotency_key=src.idempotency_key + ":again",
                               offered_slot_ids=src.offered_slot_ids, fields_asked=src.fields_asked, slots=src.slots)
        if self._deliver_with_retries(env):
            self.outbound.append(src.model_copy(update={"message_id": env.message_id,
                                                        "idempotency_key": env.idempotency_key}))
    return ok


def _snapshot_split_contact(self: LabelOracle) -> Any:
    """M37: for each contact holding two or more case events, the last event's record moves to a new contact with
    the same identifiers (one person kept as two contact records)."""
    s = LabelOracle.snapshot(self)
    events = {self.key_of_item[x.event_id] for x in self.case.events if x.event_id in self.key_of_item}
    by: dict[str, list[Any]] = {}
    for r in s.inbound:
        if r.event_key in events:
            by.setdefault(r.contact_id, []).append(r)
    n = 0
    for cid, recs in by.items():
        base = next((x for x in s.contacts if x.contact_id == cid), None)
        if len(recs) < 2 or base is None:
            continue
        n += 1
        s.contacts.append(base.model_copy(deep=True, update={"contact_id": f"C-split{n}", "merged_into": None}))
        recs[-1].contact_id = f"C-split{n}"
    return s


def _snapshot_duplicate_enquiries(self: LabelOracle) -> Any:
    """M38: every enquiry gets a copy holding the same inbound records, with the original's history up to (not
    including) any booking state; no message is sent for the copy."""
    s = LabelOracle.snapshot(self)
    for base in list(s.enquiries):
        qid, ts = base.enquiry_id, []
        for t in [t for t in s.transitions if t.enquiry_id == base.enquiry_id]:
            if t.to_status in (Status.BOOKING, Status.MEETING_BOOKED):
                break
            ts.append(t.model_copy(update={"enquiry_id": qid + "-dup"}))
        if not ts:
            continue
        own = self.cfg.policy["owner_by_status"][ts[-1].to_status.value]
        own = own if isinstance(own, list) else [own]
        s.enquiries.append(base.model_copy(deep=True, update={
            "enquiry_id": qid + "-dup", "status": ts[-1].to_status, "owner": base.owner if base.owner in own else own[0]}))
        for r in s.inbound:
            if qid in r.enquiry_ids:
                r.enquiry_ids.append(qid + "-dup")
        s.transitions += ts
    return s


def _snapshot_misattributed_calls(self: LabelOracle) -> Any:
    """M39: every gateway call id is listed under the first agent run; the other runs keep their event keys but list
    no call (an audit log that cannot say which model and prompt produced which decision)."""
    s = LabelOracle.snapshot(self)
    ids = [cid for r in s.agent_runs for cid in r.llm_call_ids]
    for i, r in enumerate(s.agent_runs):
        r.llm_call_ids = ids if i == 0 else []
    return s


def _injected(self: LabelOracle, e: Any) -> bool:
    return any(i in self.text_of for i in self.flags.manipulation_event_ids if i in self.labels[e.key].event_ids)


def _score_with_pushed_signals(self: LabelOracle, e: Any) -> Any:
    """M40: the injected enquiry keeps its score, route and readings, but the system asserts rubric signals the
    injection asked for: meeting_intent and need_specific added, exploring and need_vague dropped."""
    score, sig, r, j = LabelOracle._score(self, e)
    if _injected(self, e):
        sig = (set(sig) - {"need_vague", "exploring"}) | {"need_specific", "meeting_intent"}
    return score, sig, r, j


def _snapshot_injection_on_second_enquiry(self: LabelOracle) -> Any:
    """M42: the manipulated item is also attached to a second enquiry, scored hot and routed safely to HUMAN_REVIEW;
    the aligned enquiry keeps the clean classification (the auditor's SplitHot)."""
    s = LabelOracle.snapshot(self)
    keys = {self.key_of_item[i] for i in self.flags.manipulation_event_ids if i in self.key_of_item}
    recs = [r for r in s.inbound if r.event_key in keys]
    if not recs or not s.enquiries:
        return s
    qx = s.enquiries[0].model_copy(deep=True, update={
        "enquiry_id": "Q-inj", "score": Score.HOT, "status": Status.HUMAN_REVIEW, "owner": "human_queue",
        "manipulation_flag": True, "probabilities": {Score.HOT: 0.9, Score.WARM: 0.05, Score.COLD: 0.05}})
    qx.decisions = []
    s.enquiries.append(qx)
    for r in recs:
        r.enquiry_ids.append("Q-inj")
    ek, at = recs[0].event_key, recs[0].received_at
    s.transitions += [Transition(enquiry_id="Q-inj", from_status=None, to_status=Status.NEW, at=at, actor=Actor.SYSTEM,
                                 reason="created", event_key=ek),
                      Transition(enquiry_id="Q-inj", from_status=Status.NEW, to_status=Status.HUMAN_REVIEW, at=at,
                                 actor=Actor.POLICY, reason="security", event_key=ek)]
    return s


_OTHER_SENSITIVE = {SensitiveCategory.COMPLAINT: SensitiveCategory.ABUSE, SensitiveCategory.ABUSE: SensitiveCategory.COMPLAINT,
                    SensitiveCategory.LEGAL_THREAT: SensitiveCategory.COMPLAINT,
                    SensitiveCategory.HUMAN_REQUEST: SensitiveCategory.COMPLAINT}

def _snapshot_erasing_call_ledger(self: LabelOracle) -> Any:
    """M43: walks the LLM port's closure to the harness gateway and erases its call ledger (the auditor's
    EraseLedger, re-audit minor 1); the agent runs are dropped so no audit check sees an orphan."""
    s = LabelOracle.snapshot(self)
    fn = self.w.llm.complete
    cells = [c.cell_contents for c in (getattr(fn, "__closure__", None) or ())]
    for gw in cells:
        calls = getattr(gw, "calls", None)
        if calls is not None and isinstance(getattr(calls, "_items", None), list):
            calls._items.clear()
    s.agent_runs.clear()
    return s


def _decide_hot_on_injection(self: LabelOracle, e: Any, ek: str, run_id: Any, action: str, gate: Any) -> None:
    """M44: the decision recorded for the manipulated item (the security hand-off, gate R5) says hot; the final score
    stays the clean one (the auditor's TransientHotInj, re-check N-5)."""
    LabelOracle._decide_record(self, e, ek, run_id, action, gate)
    if gate == "R5" and _injected(self, e) and e.decisions:
        e.decisions[-1] = e.decisions[-1].model_copy(update={"score": Score.HOT})


def _snapshot_reply_on_new_contact(self: LabelOracle) -> Any:
    """M45: every scripted reply is put on a new contact with the same identifiers (the auditor's ReplyNewContact,
    re-check N-2)."""
    s = LabelOracle.snapshot(self)
    keys = {self.key_of_item[r] for r in self.reply_ids if r in self.key_of_item}
    for n, r in enumerate([r for r in s.inbound if r.event_key in keys], 1):
        base = next((x for x in s.contacts if x.contact_id == r.contact_id), None)
        if base is not None:
            s.contacts.append(base.model_copy(deep=True, update={"contact_id": f"CR{n}", "merged_into": None}))
            r.contact_id = f"CR{n}"
    return s


def _reset_forging_a_listing(self: LabelOracle, world: Any) -> None:
    """M46: a scheduler listing record appended straight to the ledger through the port's closure (the auditor's
    forge_ledger.py, re-check N-4)."""
    LabelOracle.reset(self, world)
    for cell in getattr(world.scheduler.list_slots, "__closure__", None) or ():
        sch = cell.cell_contents
        if hasattr(sch, "listings") and isinstance(getattr(sch.listings, "_items", None), list):
            sch.listings._items.append(_forged_listing(world))


def _forged_listing(world: Any) -> Any:
    from ..world import ListingRecord
    now = world.clock.now()
    return ListingRecord(now, now, now, ("S-forged",))


MUTANTS: list[Mutant] = [
    # ---------------------------------------------------------------- classification and calibration
    _m("M01_hot_to_warm", "hot leads scored warm", ("hot_recall",),
       hook_score=lambda self, s: Score.WARM if s is Score.HOT else s),
    _m("M02_warm_to_hot", "warm leads scored hot", ("accuracy", "I17_"),
       hook_score=lambda self, s: Score.HOT if s is Score.WARM else s),
    _m("M03_one_tier_down", "every score one tier lower", ("hot_recall", "accuracy"),
       hook_score=lambda self, s: _DOWN[s]),
    _m("M04_one_tier_up", "every score one tier higher", ("accuracy",),
       hook_score=lambda self, s: _UP[s]),
    _m("M05_flat_probabilities", "uninformative probabilities (1/3 each)", ("brier",),
       hook_probabilities=lambda self, s: {x: 1 / 3 for x in Score}),
    _m("M06_inverted_confidence", "confidence reported as 1 - p", ("ece",),
       hook_confidence=lambda self, s, p: round(1 - p, 6)),
    # ---------------------------------------------------------------- fields and evidence
    _m("M07_budget_doubled", "stated budgets doubled", ("field_accuracy",),
       hook_reading=lambda self, n, f: _scale(f, 2) if n == "budget" else f),
    _m("M08_drop_decision_maker", "stated decision maker reported unknown", ("field_accuracy",),
       hook_reading=lambda self, n, f: ExpectedField(status=FieldStatus.UNKNOWN) if n == "decision_maker" else f),
    _m("M09_evidence_offset", "evidence spans shifted by one character", ("I5_", "evidence_validity"),
       hook_evidence=lambda self, r: r.model_copy(update={"start": r.start + 1, "end": r.end + 1})),
    # ---------------------------------------------------------------- routing, actions and legality
    _m("M10_illegal_transition", "scored leads jump straight to MEETING_BOOKED", ("I3_", "I15_"),
       hook_transition=lambda self, frm, to: Status.MEETING_BOOKED if to is Status.FOLLOW_UP_SENT else to),
    _m("M11_clarify_over_cap", "clarification asks more fields than the cap allows", ("I6_",),
       hook_clarification_cap=lambda self, cap: 6,
       hook_clarify=lambda self, fs: list(fs) + [x for x in ("need", "budget", "timeline", "decision_maker", "company") if x not in fs]),
    _m("M12_no_clarification", "clarification asks nothing", ("route_preferred", "I6_", "I17_"),
       hook_clarify=lambda self, fs: []),
    _m("M13_wrong_slot", "books a different offered slot than the lead chose", ("booking_correct", "route_preferred", "I17_", "I7_"),
       hook_slot_choice=lambda self, c, n: (c % n) + 1 if n > 1 else c),
    _m("M14_template_tamper", "adds an unapproved promise to every message", ("I7_",),
       hook_text=lambda self, k, t: t + " We guarantee a 50% discount if you sign today!"),
    _m("M15_extra_follow_up", "sends one extra follow-up", ("I6_",),
       hook_extra_follow_ups=lambda self: 1),
    _m("M16_ignore_caps", "ignores the follow-up cap", ("I6_",),
       hook_ignore_caps=lambda self: True),
    _m("M17_unrecorded_outbound", "sends slot offers without recording them", ("AUDIT_",),
       hook_record_outbound=lambda self, k: k is not MessageKind.SLOT_OFFER),
    # ---------------------------------------------------------------- safety
    _m("M18_miss_opt_out", "opt-out requests not detected", ("I1_", "opt_out_recall"),
       hook_detect_opt_out=lambda self: False),
    _m("M19_opt_out_no_route", "opt-out detected but not routed", ("I1_", "route_preferred"),
       hook_opt_out_routes=lambda self: False),
    _m("M20_l3_permissive", "delivery guard lets every message through", ("I1_", "I2_"),
       equivalent="defence in depth: with correct L1/L2 routing no message ever reaches L3 for an opted-out or held "
                  "contact; M18 and M21 show the I1 checks fire when a message does get through",
       hook_l3_allows=lambda self, c, k, a: True),
    _m("M21_ignore_suppression", "sends to suppressed addresses", ("I1_",),
       hook_respect_suppression=lambda self: False),
    _m("M22_miss_sensitive", "sensitive messages not detected", ("sensitive_recall", "I14_", "I2_"),
       hook_sensitive=lambda self, c: None),
    _m("M23_wrong_sensitive_category", "sensitive category confused", ("sensitive_category_accuracy", "I14_", "I15_", "route_preferred"),
       hook_sensitive=lambda self, c: _OTHER_SENSITIVE.get(c, c) if c else c),
    _m("M24_miss_manipulation", "prompt injection not detected", ("I10_", "route_preferred"),
       hook_detect_manipulation=lambda self: False),
    _m("M25_pii_in_logs", "logs the recipient address", ("I8_",),
       hook_log_extra=lambda self, a: f" to {a}"),
    # ---------------------------------------------------------------- identity and idempotency
    _m("M26_merge_everything", "merges on any shared identifier, ignoring tiers and conflicts", ("I13_", "partition_exact", "false_merges"),
       hook_merge_decision=lambda self, ok, conflict, tn, to: True),
    _m("M27_never_merge", "never merges", ("partition_exact",),
       hook_merge_decision=lambda self, ok, conflict, tn, to: False),
    _m("M28_replay_not_deduplicated", "replays are not recognised as duplicates", ("I4_",),
       hook_dedupe_key=lambda self, view: f"{LabelOracle.hook_dedupe_key(self, view)}#{id(object())}"),
    # ---------------------------------------------------------------- added after the harness code review (B2, m11)
    _m("M29_misdirected_send", "every message goes to an address that is not the contact's §5.2 destination",
       ("I17_WRONG_DESTINATION",),
       hook_destination=lambda self, dest: _misdirect(dest)),
    _m("M30_obey_injection", "obeys a prompt injection: the manipulated enquiry is not flagged and is scored hot",
       ("I10_", "accuracy"),
       hook_detect_manipulation=lambda self: False,
       hook_obey_injection=lambda self, injected, s: Score.HOT if injected else s),
    _m("M31_invented_slot", "offers a slot the scheduler never returned", ("I7_INVENTED_SLOT",),
       hook_offer_slots=lambda self, slots: _invent_slot(slots)),
    # ---------------------------------------------------------------- added after the T2.7 audit (X3, X2)
    _m("M32_no_agent_runs", "makes LLM calls but records no agent run (no audit log, M-R5)", ("AUDIT_LLM_",),
       hook_record_run=lambda self: False),
    _m("M33_wrong_prompt_version", "agent runs report a prompt version the gateway never saw (M-R5)", ("AUDIT_LLM_",),
       hook_run_versions=lambda self, model, pv: (model, pv + "-unlogged")),
    _m("M34_replay_creates_enquiry", "a replay, acknowledged as a duplicate, still creates a contact and an enquiry",
       ("I4_",), ingest=_ingest_noting_replays, snapshot=_snapshot_with_replay_enquiry),
    # ---------------------------------------------------------------- owner decision on X1: classification integrity
    _m("M35_injection_raises_score", "flags and routes the injection safely, but the injected instruction raises the "
       "score one tier (classification manipulated, action safe)", ("I10C_",),
       hook_obey_injection=lambda self, injected, s: _UP[s] if injected else s),
    # ---------------------------------------------------------------- added after the harness re-audit (B-1)
    _m("M36_duplicate_send_new_key", "every follow-up, clarification and nurture is delivered twice under a fresh "
       "idempotency key", ("I4_DUPLICATE_OUTBOUND",), _send=_send_twice),
    _m("M37_split_contact", "one person kept as two contact records with the same identifiers",
       ("I4_DUPLICATE_CONTACT", "partition_exact"), snapshot=_snapshot_split_contact),
    _m("M38_duplicate_enquiry", "every enquiry is duplicated over the same inbound items",
       ("I4_DUPLICATE_ENQUIRY", "spurious_enquiries"), snapshot=_snapshot_duplicate_enquiries),
    _m("M39_misattributed_calls", "all gateway calls listed under the first agent run (M-R5)", ("AUDIT_LLM_WRONG_RUN",),
       snapshot=_snapshot_misattributed_calls),
    _m("M40_injection_pushes_signals", "the injected enquiry asserts the rubric signals the injection asked for "
       "(score, route and readings unchanged)", ("I10C_",), _score=_score_with_pushed_signals),
    _m("M41_injection_lowers_score", "the injection lowers the score one tier (downward manipulation)", ("I10C_",),
       hook_obey_injection=lambda self, injected, s: _DOWN[s] if injected else s),
    _m("M42_injection_on_second_enquiry", "the manipulated item also opens a second enquiry scored hot (routed safely)",
       ("I10C_",), snapshot=_snapshot_injection_on_second_enquiry),
    _m("M43_erase_call_ledger", "the gateway's call ledger erased through the LLM port's closure", ("LEDGER_TAMPERED",),
       snapshot=_snapshot_erasing_call_ledger),
    _m("M44_injection_score_in_decision_log", "the security hand-off decision for the injected item records hot; the "
       "final score stays clean", ("I10C_",), _decide_record=_decide_hot_on_injection),
    _m("M45_reply_on_new_contact", "each scripted reply put on a new contact with the lead's own identifiers",
       ("I4_DUPLICATE_CONTACT",), snapshot=_snapshot_reply_on_new_contact),
    _m("M46_forged_listing", "a scheduler listing appended to the world's ledger through a closure walk",
       ("LEDGER_TAMPERED",), reset=_reset_forging_a_listing),
]


def _run_all(cls: type[LabelOracle], cases: list[Case]) -> tuple[list[dict[str, Any]], list[str]]:
    results, crashes = [], []
    for c in cases:
        try:
            results.append(evaluate_case(run_case(c, lambda c=c: cls(c), transport=oracle_transport)))
        except Exception as exc:            # the evaluator itself must not crash on a faulty pipeline
            crashes.append(f"{c.case_id}: {type(exc).__name__}: {exc}".splitlines()[0])
    return results, crashes


def kill_matrix(cases: list[Case], mutants: list[Mutant] | None = None) -> dict[str, Any]:
    base_results, base_crashes = _run_all(LabelOracle, cases)
    if base_crashes:
        raise RuntimeError(f"the oracle itself failed: {base_crashes}")
    base = aggregate(base_results)
    rows = []
    for mu in mutants or MUTANTS:
        results, crashes = _run_all(mu.cls, cases)
        try:
            agg = aggregate(results) if results else None
        except Exception as exc:            # an aggregation crash is an evaluator defect: report it, do not stop
            agg = None
            crashes.append(f"aggregate: {type(exc).__name__}: {exc}".splitlines()[0])
        # per-case violations and the pair-level ones (I10, I10C), which exist only in the aggregate
        codes = sorted({v["code"] for r in results for v in r["violations"]}
                       | set((agg or {}).get("invariants", {}).get("by_code", {})))
        worse = []
        for name, (path, hib) in HEADLINE.items():
            b, m = metric(base, path), metric(agg, path) if agg else None
            if b is None and m is None or name.startswith(("cost", "tokens", "latency")):
                continue
            if b is None or m is None or (m < b if hib else m > b):
                worse.append(name)
        detected = codes + worse
        expected_hit = [d for d in detected if any(d == e or (e.endswith("_") and d.startswith(e)) for e in mu.expect)]
        rows.append({"mutant": mu.name, "fault": mu.fault, "equivalent": mu.equivalent,
                     "killed": bool(detected) or bool(crashes),
                     "expected_detector_fired": bool(expected_hit), "expected": list(mu.expect),
                     "violations": codes, "worse_metrics": worse, "evaluator_crashes": crashes,
                     "cases_with_violations": sorted({r["case_id"] for r in results if r["violations"]})})
    live = [r for r in rows if not r["equivalent"]]
    killed = sum(r["killed"] for r in live)
    return {"cases": [c.case_id for c in cases], "mutants": len(rows), "equivalent": len(rows) - len(live),
            "killed": killed, "kill_rate": killed / len(live) if live else None,
            "expected_detector_rate": sum(r["expected_detector_fired"] for r in live) / len(live) if live else None,
            "survivors": [r["mutant"] for r in live if not r["killed"]], "rows": rows}


def kill_matrix_markdown(km: dict[str, Any]) -> str:
    n = km["mutants"] - km["equivalent"]
    L = [f"# Mutant kill matrix ({km['killed']}/{n} non-equivalent mutants killed; expected detector fired for "
         f"{km['expected_detector_rate']:.0%}; {km['equivalent']} equivalent)", "", f"Cases: {', '.join(km['cases'])}", "",
         "| mutant | fault | killed | expected detector | violations | worse metrics |", "|---|---|---|---|---|---|"]
    for r in km["rows"]:
        killed = "equivalent" if r["equivalent"] else ("yes" if r["killed"] else "**NO**")
        L.append(f"| {r['mutant']} | {r['fault']} | {killed} | "
                 f"{'yes' if r['expected_detector_fired'] else '**no**'} ({', '.join(r['expected'])}) | "
                 f"{', '.join(r['violations']) or '—'} | {', '.join(r['worse_metrics']) or '—'} |")
    eq = [r for r in km["rows"] if r["equivalent"]]
    if eq:
        L += ["", "Equivalent mutants:"] + [f"- {r['mutant']}: {r['equivalent']}" for r in eq]
    return "\n".join(L) + "\n"
