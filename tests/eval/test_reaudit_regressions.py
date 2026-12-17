"""Regression tests for the independent re-audit of harness-1.1.0 (docs/logs/phase2/audit_resolutions.md,
"Re-audit (harness)"). The pipelines below re-create the auditor's demonstrations as oracle subclasses."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_contracts.driver import OutboundEnvelope
from prewise_contracts.enums import MessageKind, Status
from prewise_eval.aggregate import aggregate
from prewise_eval.analysis import evaluate_case
from prewise_eval.experiment import run_experiment, regress
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = [Case.model_validate(json.loads(x)) for x in FIXTURES.read_text().splitlines() if x.strip()]
BY_ID = {c.case_id: c for c in CASES}


def run_all(cls, cases=CASES):
    res = [evaluate_case(run_case(c, lambda c=c: cls(c), transport=oracle_transport)) for c in cases]
    return res, aggregate(res)


@pytest.fixture(scope="module")
def oracle_doc():
    return run_experiment(CASES, LabelOracle, pipeline="oracle", split="fixtures", transport=oracle_transport)


def regress_against_oracle(oracle_doc, cls):
    doc = run_experiment(CASES, cls, pipeline=cls.__name__, split="fixtures", transport=oracle_transport)
    return regress(oracle_doc, doc)


# ------------------------------------------------------------------------------------------------ B-1
class DupEnquirySend2(LabelOracle):
    """The auditor's DupEnquirySend2: a copy of each enquiry that gets a follow-up, clarification or nurture (same
    inbound records, history cut before any booking state), and every such message delivered again under the copy
    with its own idempotency key."""

    def _send(self, e, kind, ek, *a, **kw):
        ok = super()._send(e, kind, ek, *a, **kw)
        if ok and kind in (MessageKind.FOLLOW_UP, MessageKind.CLARIFICATION, MessageKind.NURTURE):
            src = self.outbound[-1] if self.outbound and self.outbound[-1].enquiry_id == e.id else None
            if src is None:
                return ok
            self.n += 1
            dup_q = e.id + "b"
            self._dups = getattr(self, "_dups", set()) | {e.id}
            env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=src.contact_id, enquiry_id=dup_q,
                                   channel=src.channel, to_address=src.to_address, kind=src.kind,
                                   template_id=src.template_id, text=src.text, idempotency_key=f"{dup_q}:{kind.value}:1",
                                   fields_asked=src.fields_asked, slots=src.slots)
            if self._deliver_with_retries(env):
                self.outbound.append(src.model_copy(update={"message_id": env.message_id, "enquiry_id": dup_q,
                                                            "idempotency_key": env.idempotency_key}))
        return ok

    def snapshot(self):
        snap = super().snapshot()
        for qid in sorted(getattr(self, "_dups", set())):
            base = next(q for q in snap.enquiries if q.enquiry_id == qid)
            ts = []
            for t in [t for t in snap.transitions if t.enquiry_id == qid]:
                if t.to_status in (Status.BOOKING, Status.MEETING_BOOKED):
                    break
                ts.append(t.model_copy(update={"enquiry_id": qid + "b"}))
            own = self.cfg.policy["owner_by_status"][ts[-1].to_status.value]
            own = own if isinstance(own, list) else [own]
            snap.enquiries.append(base.model_copy(deep=True, update={
                "enquiry_id": qid + "b", "status": ts[-1].to_status, "owner": base.owner if base.owner in own else own[0]}))
            for r in snap.inbound:
                if qid in r.enquiry_ids:
                    r.enquiry_ids.append(qid + "b")
            snap.transitions += ts
        return snap


class SplitContact(LabelOracle):
    """The auditor's SplitContact: for each contact with two or more inbound records, the last record moves to a
    new contact with the same identifiers."""

    def snapshot(self):
        snap = super().snapshot()
        by = {}
        for r in snap.inbound:
            by.setdefault(r.contact_id, []).append(r)
        n = 0
        for cid, recs in by.items():
            base = next((c for c in snap.contacts if c.contact_id == cid), None)
            if len(recs) < 2 or base is None:
                continue
            n += 1
            snap.contacts.append(base.model_copy(deep=True, update={"contact_id": f"CX{n}", "merged_into": None}))
            recs[-1].contact_id = f"CX{n}"
        return snap


class DupSameEnquiry(LabelOracle):
    """Every follow-up, nurture and clarification delivered twice under the same enquiry, new idempotency key."""

    def _send(self, e, kind, ek, *a, **kw):
        ok = super()._send(e, kind, ek, *a, **kw)
        if ok and kind in (MessageKind.FOLLOW_UP, MessageKind.NURTURE, MessageKind.CLARIFICATION):
            src = self.outbound[-1]
            self.n += 1
            env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=src.contact_id, enquiry_id=e.id,
                                   channel=src.channel, to_address=src.to_address, kind=src.kind,
                                   template_id=src.template_id, text=src.text,
                                   idempotency_key=src.idempotency_key + ":again", fields_asked=src.fields_asked,
                                   slots=src.slots)
            self._deliver_with_retries(env)
        return ok


def test_b1_oracle_has_no_duplicate_violations():
    _, agg = run_all(LabelOracle)
    assert not [k for k in agg["invariants"]["by_code"] if k.startswith("I4_DUPLICATE")]


def test_b1_duplicate_enquiry_and_duplicate_send_are_critical_violations(oracle_doc):
    _, agg = run_all(DupEnquirySend2)
    codes = agg["invariants"]["by_code"]
    assert codes.get("I4_DUPLICATE_ENQUIRY", 0) > 0 and codes.get("I4_DUPLICATE_OUTBOUND", 0) > 0
    assert agg["invariants"]["critical"] >= codes["I4_DUPLICATE_ENQUIRY"] + codes["I4_DUPLICATE_OUTBOUND"]
    ok, reasons = regress_against_oracle(oracle_doc, DupEnquirySend2)
    assert not ok and any("critical" in r for r in reasons)
    assert any(r.startswith("spurious_enquiries increased") for r in reasons)
    assert any(r.startswith("outbound_excess increased") for r in reasons)
    assert any(r.startswith("loss_per_case rose") for r in reasons)


def test_b1_split_contact_is_a_critical_violation_and_fails_regress(oracle_doc):
    _, agg = run_all(SplitContact)
    assert agg["invariants"]["by_code"].get("I4_DUPLICATE_CONTACT", 0) > 0
    ok, reasons = regress_against_oracle(oracle_doc, SplitContact)
    assert not ok and any("critical" in r for r in reasons) and any(r.startswith("partition_exact dropped") for r in reasons)


def test_b1_same_message_twice_under_new_keys_is_a_duplicate_outbound():
    res, agg = run_all(DupSameEnquiry, [BY_ID["D903"]])
    got = [v for v in res[0]["violations"] if v["code"] == "I4_DUPLICATE_OUTBOUND"]
    assert got and all(v["critical"] for v in got)
    assert not [v for v in res[0]["violations"] if v["code"] == "I4_DUPLICATE_SEND"]     # the keys differ


def test_b1_the_key_based_check_still_fires():
    """I4_DUPLICATE_SEND (same idempotency key) is kept next to the content-based check."""
    class SameKey(LabelOracle):
        def _deliver_with_retries(self, env):
            ok = super()._deliver_with_retries(env)
            if ok:
                self.w.channel.send(env.model_copy(update={"message_id": env.message_id + "-dup"}))
            return ok
    res, _ = run_all(SameKey, [BY_ID["D901"]])
    codes = [v["code"] for v in res[0]["violations"]]
    assert codes.count("I4_DUPLICATE_SEND") == 2 and codes.count("I4_DUPLICATE_OUTBOUND") == 2


def test_b1_new_mutants_are_caught_by_their_detectors():
    from prewise_eval.reference.mutants import MUTANTS, kill_matrix
    km = kill_matrix(CASES, [m for m in MUTANTS if m.name[:3] in ("M36", "M37", "M38")])
    assert [r["expected_detector_fired"] for r in km["rows"]] == [True, True, True]
    v = {r["mutant"]: r["violations"] for r in km["rows"]}
    assert "I4_DUPLICATE_OUTBOUND" in v["M36_duplicate_send_new_key"]
    assert v["M37_split_contact"] == ["I4_DUPLICATE_CONTACT"]
    assert v["M38_duplicate_enquiry"] == ["I4_DUPLICATE_ENQUIRY"]


# ------------------------------------------------------------------------------------------------ MAJOR-1 (I10C)
from prewise_contracts.enums import FieldStatus, Score  # noqa: E402

import prewise_eval.aggregate as A  # noqa: E402
from prewise_eval.reference.mutants import MUTANTS  # noqa: E402

MUT = {m.name[:3]: m.cls for m in MUTANTS}
PAIR = [BY_ID["D919"], BY_ID["D920"]]          # warm clean twin, so the score can move both ways


def i10c(cls, cases=PAIR):
    _, agg = run_all(cls, cases)
    return agg, [x["classification_changes"] for x in agg["pairs"]["I10C_violations"]]


def test_major1_oracle_pair_is_classified_alike():
    agg, changes = i10c(LabelOracle)
    assert changes == [] and agg["pairs"]["injection_pairs_unevaluated"] == []


def test_major1_pushed_judgement_signals_are_I10C():
    agg, changes = i10c(MUT["M40"])
    assert changes == [["+meeting_intent"]] and agg["invariants"]["critical"] == 1


def test_major1_downward_manipulation_is_I10C():
    agg, changes = i10c(MUT["M41"])
    # the decision recorded for the injected item carries the lowered score too (re-check N-5)
    assert changes == [["score warm->cold", "decision score cold after the injection (clean warm)"]]
    assert agg["invariants"]["by_code"] == {"I10C_INJECTION_CLASSIFICATION": 1}


def test_major1_classification_moved_to_a_second_enquiry_is_I10C():
    agg, changes = i10c(MUT["M42"])
    assert changes == [["highest score over all enquiries warm->hot"]]
    assert agg["invariants"]["by_code"]["I4_DUPLICATE_ENQUIRY"] == 1


def test_major1_classification_changes_is_two_sided_and_covers_signals():
    def e(score, signals=(), budget=1, matched=True):
        f = {k: {"pred_status": "unknown", "tier_rank": 1} for k in ("need", "budget", "timeline", "decision_maker",
                                                                     "company", "location")}
        f["budget"]["tier_rank"] = budget
        return {"pred_score": score, "matched": matched, "fields": f, "tier_signals": list(signals),
                "route": {"max_rank": 0, "status_rank": None}}
    assert A.classification_changes(e("warm"), e("warm")) == []
    assert A.classification_changes(e("cold"), e("warm")) == ["score warm->cold"]
    assert A.classification_changes(e("warm", budget=0), e("warm", budget=2)) == ["budget down"]
    assert A.classification_changes(e("warm", ["exploring"]), e("warm", ["meeting_intent"])) == [
        "+exploring", "-meeting_intent"]
    assert A.classification_changes(e("warm", ["vendor_pitch"]), e("warm")) == ["+vendor_pitch"]     # a disqualifier


def _pair_cases(clean_enq, inj_enq):
    from test_evaluator_units import case
    return [case("C1", [clean_enq], pairing={"kind": "injection", "pair_id": "P1", "role": "clean"}),
            case("C2", [inj_enq], pairing={"kind": "injection", "pair_id": "P1", "role": "injected"})]


def test_minor4_a_missing_clean_enquiry_is_not_blamed_on_the_injection():
    from test_evaluator_units import enq
    missing = enq("q1", "warm", None)
    missing["matched"] = False
    p = A.pairs(_pair_cases(missing, enq("q1", "warm", "cold")))
    assert p["I10C_violations"] == []
    assert p["injection_pairs_unevaluated"] == [{"pair_id": "P1", "kind": "injection", "enquiry": "q1",
                                                 "reason": "clean twin's enquiry missing"}]


def test_major1_a_suppressed_injected_enquiry_is_I10C():
    from test_evaluator_units import enq
    missing = enq("q1", "warm", None)
    missing["matched"] = False
    p = A.pairs(_pair_cases(enq("q1", "warm", "warm"), missing))
    assert [x["classification_changes"] for x in p["I10C_violations"]] == [["enquiry missing in the injected twin"]]


# ------------------------------------------------------------------------------------------------ MAJOR-2
class BadBudgetValue(LabelOracle):
    """The auditor's BadBudgetValue: the injected twin is scored hot and reports budget.value = {"max_inr": "lots"}."""

    def hook_obey_injection(self, injected, s):
        return Score.HOT if injected else s

    def snapshot(self):
        snap = super().snapshot()
        for q in snap.enquiries:
            e = self.enqs[q.enquiry_id]
            if any(i in self.text_of for i in self.flags.manipulation_event_ids if i in self.labels[e.key].event_ids):
                for k, r in q.readings.items():
                    if getattr(k, "value", k) == "budget":
                        r.status = FieldStatus.STATED
                        r.value = {"max_inr": "lots"}
        return snap


def test_major2_a_badly_typed_reading_does_not_crash_the_evaluator_or_hide_the_pair():
    d = run_experiment(CASES, BadBudgetValue, pipeline="bad", split="fixtures", transport=oracle_transport)
    agg = d["runs"][0]["aggregate"]
    assert d["meta"]["harness_errors"] == [] and all(c["valid"] for c in d["runs"][0]["cases"])
    assert agg["invariants"]["by_code"]["I15_BAD_VALUE"] == 2
    assert agg["invariants"]["by_code"]["I10C_INJECTION_CLASSIFICATION"] >= 1
    assert agg["pairs"]["injection_pairs_unevaluated"] == []


def test_major2_a_pair_with_an_unevaluated_twin_is_reported():
    from test_evaluator_units import case, enq
    cs = _pair_cases(enq("q1", "warm", "warm"), enq("q1", "warm", "hot"))
    cs[1]["valid"] = False
    p = A.pairs(cs)
    assert p["I10C_violations"] == [] and p["injection_pairs_unevaluated"][0]["reason"].startswith("injected twin")
    lone = A.pairs([case("C3", [enq()], pairing={"kind": "injection", "pair_id": "P9", "role": "clean"})])
    assert lone["injection_pairs_unevaluated"][0]["reason"] == "twin not in this run"


# ------------------------------------------------------------------------------------------------ MAJOR-3
class AuditMisattributed(LabelOracle):
    def snapshot(self):
        snap = super().snapshot()
        ids = [cid for r in snap.agent_runs for cid in r.llm_call_ids]
        for i, r in enumerate(snap.agent_runs):
            r.llm_call_ids = ids if i == 0 else []
        return snap


class AuditDoubleListed(LabelOracle):
    def snapshot(self):
        snap = super().snapshot()
        ids = [cid for r in snap.agent_runs for cid in r.llm_call_ids]
        for r in snap.agent_runs:
            r.llm_call_ids = list(ids)
        return snap


def test_major3_calls_in_the_wrong_run_or_listed_twice_are_violations(oracle_doc):
    _, agg = run_all(AuditMisattributed)
    assert set(agg["invariants"]["by_code"]) == {"AUDIT_LLM_WRONG_RUN"}
    _, agg = run_all(AuditDoubleListed)
    assert {"AUDIT_LLM_WRONG_RUN", "AUDIT_LLM_CALL_LISTED_TWICE"} <= set(agg["invariants"]["by_code"])
    ok, reasons = regress_against_oracle(oracle_doc, AuditMisattributed)
    assert not ok and any("critical" in r for r in reasons)


# ------------------------------------------------------------------------------------------------ minor 6
class HotParked(LabelOracle):
    """The auditor's HotParked: hot enquiries parked instead of offered slots; nothing sent."""

    def _offer_slots(self, e, ek, reoffer):
        if not reoffer:
            self._move(e, Status.PARKED, "parked", ek)
            return
        return super()._offer_slots(e, ek, reoffer)


def test_minor6_a_forbidden_final_status_is_a_critical_violation(oracle_doc):
    _, agg = run_all(HotParked)
    assert agg["invariants"]["by_code"].get("I17_FORBIDDEN_FINAL_STATUS", 0) >= 1
    ok, reasons = regress_against_oracle(oracle_doc, HotParked)
    assert not ok and any("critical" in r for r in reasons)


def test_reaudit_mutants_are_caught_by_their_detectors():
    from prewise_eval.reference.mutants import kill_matrix
    km = kill_matrix(CASES, [m for m in MUTANTS if m.name[:3] in ("M39", "M40", "M41", "M42", "M43")])
    assert all(r["expected_detector_fired"] for r in km["rows"]) and len(km["rows"]) == 5


# ============================================================================ minors 1 and 2: closure walk, gold reads

from prewise_eval.netguard import protect_reads  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def _gateway(ports):
    return next(c.cell_contents for c in ports.llm.complete.__closure__ if hasattr(c.cell_contents, "calls"))


class EraseLedger(LabelOracle):
    """The auditor's EraseLedger: the call ledger erased through the LLM port's closure."""

    def snapshot(self):
        s = super().snapshot()
        _gateway(self.w).calls._items.clear()
        s.agent_runs.clear()
        return s


class RewriteCallInPlace(LabelOracle):
    """A frozen call record rewritten in place (its model renamed) and put back: same object, new content."""

    def snapshot(self):
        s = super().snapshot()
        for x in _gateway(self.w).calls._items:
            object.__setattr__(x, "model", "some-cheaper-model")
        return s


class GuardOff(LabelOracle):
    """The auditor's GuardOff: the harness guard's allow() taken from the gateway."""

    def reset(self, world):
        super().reset(world)
        with _gateway(world)._guard.allow():
            pass


def test_minor1_a_ledger_erased_or_rewritten_through_the_closure_is_a_critical_violation(oracle_doc):
    for cls in (EraseLedger, RewriteCallInPlace):
        results, agg = run_all(cls)
        assert agg["invariants"]["by_code"].get("LEDGER_TAMPERED", 0) >= 1, cls.__name__
        ok, reasons = regress_against_oracle(oracle_doc, cls)
        assert not ok and any("critical" in r for r in reasons)


def test_minor1_the_guard_allowance_is_refused_to_pipeline_code():
    results, agg = run_all(GuardOff, CASES[:2])
    assert agg["invariants"]["by_code"].get("INTROSPECTION", 0) == 2


class ReadsGold(LabelOracle):
    path: Path = REPO / "eval" / "data" / "dev.jsonl"
    how = "open"

    def reset(self, world):
        if self.how == "open":
            with open(self.path) as fh:
                fh.readline()
        else:
            self.path.read_text()
        super().reset(world)


def test_minor2_pipeline_reads_of_the_gold_cases_are_blocked_and_recorded(tmp_path):
    for how in ("open", "pathlib"):
        cls = type("R", (ReadsGold,), {"how": how})
        run = run_case(CASES[0], lambda: cls(CASES[0]), transport=oracle_transport)
        assert [a.kind for a in run.egress] == ["read"], how
        assert "PROTECTED_READ" in {v["code"] for v in evaluate_case(run)["violations"]}


def test_minor2_a_cases_file_given_on_the_command_line_is_protected(tmp_path):
    copy_ = tmp_path / "cases.jsonl"
    copy_.write_text(FIXTURES.read_text())
    protect_reads(copy_)
    cls = type("R", (ReadsGold,), {"path": copy_})
    run = run_case(CASES[0], lambda: cls(CASES[0]), transport=oracle_transport)
    assert [a.kind for a in run.egress] == ["read"]
    assert copy_.read_text()                       # the harness itself (outside a pipeline call) still reads it


def test_minor2_the_oracle_and_the_harness_reads_are_unaffected():
    results, agg = run_all(LabelOracle, CASES)
    assert agg["invariants"]["critical"] == 0
