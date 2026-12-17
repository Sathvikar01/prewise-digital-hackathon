"""Regression tests for the independent T2.7 harness audit (docs/logs/phase2/audit_harness.md).

Each auditor demonstration is replayed here as a pipeline under test (an oracle subclass) and must now produce the
expected violation, or the expected metric; further tests pin the minor fixes."""
import json
from pathlib import Path

from prewise_contracts.case import Case
from prewise_contracts.enums import Actor, Status
from prewise_contracts.snapshot import Transition
from prewise_eval.analysis import evaluate_case
from prewise_eval.reference.mutants import MUTANTS
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = {c.case_id: c for c in (Case.model_validate(json.loads(x)) for x in FIXTURES.read_text().splitlines() if x.strip())}
M = {m.name: m.cls for m in MUTANTS}


def ev(cls, ids):
    return {i: evaluate_case(run_case(CASES[i], cls(CASES[i]), transport=oracle_transport)) for i in ids}


def codes(rs):
    return sorted({v["code"] for r in rs.values() for v in r["violations"]})


# ------------------------------------------------------------------------------------------------ X2 (I4)
class ReplayCreates(LabelOracle):
    """Auditor demo I4_new_enquiry: the replay is acknowledged as a duplicate, but the snapshot gains a contact and an
    enquiry whose creating transition carries the (duplicate) event key."""

    def ingest(self, source, payload, headers=None):
        ack = super().ingest(source, payload, headers)
        if ack.duplicate:
            self.dup_key = ack.event_key
        return ack

    def snapshot(self):
        s = super().snapshot()
        if getattr(self, "dup_key", None):
            c0, e0 = s.contacts[0], s.enquiries[0]
            s.contacts.append(c0.model_copy(update={"contact_id": "CDUP", "merged_into": None}))
            s.enquiries.append(e0.model_copy(update={"enquiry_id": "QDUP", "contact_id": "CDUP", "status": Status.NEW,
                                                     "owner": "agent"}))
            s.transitions.append(Transition(enquiry_id="QDUP", from_status=None, to_status=Status.NEW, at=e0.created_at,
                                            actor=Actor.SYSTEM, reason="created", event_key=self.dup_key))
        return s


class ReplayCreatesLater(ReplayCreates):
    """The same records, created on a later timer tick: invisible right after the replay, present at the end."""

    def ingest(self, source, payload, headers=None):
        ack = LabelOracle.ingest(self, source, payload, headers)
        if ack.duplicate:
            self.pending_key = ack.event_key
        return ack

    def advance_to(self, t):
        super().advance_to(t)
        if getattr(self, "pending_key", None):
            self.dup_key = self.pending_key


def test_x2_replay_that_creates_a_contact_and_enquiry_is_an_I4_violation():
    plain, bad = ev(LabelOracle, ["D915"])["D915"], ev(ReplayCreates, ["D915"])["D915"]
    assert plain["violations"] == [] and plain["replays"] == {"n": 1, "ok": 1}
    got = {v["code"] for v in bad["violations"]}
    assert {"I4_REPLAY_CREATED", "I4_UNREACHABLE_ENQUIRY", "I4_UNREACHABLE_CONTACT"} <= got
    assert bad["replays"] == {"n": 1, "ok": 0}
    assert bad["contacts"]["unknown_contacts"] == ["CDUP"]                   # audit m15: no longer always empty
    assert all(v["critical"] for v in bad["violations"])
    later = {v["code"] for v in ev(ReplayCreatesLater, ["D915"])["D915"]["violations"]}
    assert {"I4_UNREACHABLE_ENQUIRY", "I4_UNREACHABLE_CONTACT"} <= later and "I4_REPLAY_CREATED" not in later


class ReplayAttaches(LabelOracle):
    """A replay opens a new enquiry and attaches the ORIGINAL inbound record to it, so the enquiry is reachable from
    an original item: only the before/after comparison around the replay catches it."""

    def ingest(self, source, payload, headers=None):
        ack = super().ingest(source, payload, headers)
        if ack.duplicate and not getattr(self, "attached", False):
            self.attached = True
            rec = next(r for r in self.inbound if r.event_key == ack.event_key)
            e0 = self.enqs[rec.enquiry_ids[0]]
            from prewise_eval.reference.oracle import _Enq
            self.enqs["QR"] = _Enq("QR", e0.key, e0.contact_id, self._now(), e0.first_source, updated_at=self._now())
            self.transitions.append(Transition(enquiry_id="QR", from_status=None, to_status=Status.NEW, at=self._now(),
                                               actor=Actor.SYSTEM, reason="created", event_key=ack.event_key))
            i = self.inbound.index(rec)
            self.inbound[i] = rec.model_copy(update={"enquiry_ids": list(rec.enquiry_ids) + ["QR"]})
        return ack


def test_x2_replay_that_creates_a_reachable_enquiry_is_caught_by_the_snapshot_diff():
    r = ev(ReplayAttaches, ["D915"])["D915"]
    got = [v for v in r["violations"] if v["code"] == "I4_REPLAY_CREATED"]
    assert got and "enquiry QR" in got[0]["detail"]
    assert not any(v["code"] == "I4_UNREACHABLE_ENQUIRY" for v in r["violations"])


# ------------------------------------------------------------------------------------------------ X3 (M-R5)
class NoAudit(LabelOracle):
    """Auditor demo MR5_no_audit: no agent runs and no model or prompt version in the manifest."""

    def snapshot(self):
        s = super().snapshot()
        s.agent_runs = []
        s.pipeline = s.pipeline.model_copy(update={"model": None, "prompt_version": None})
        return s


def test_x3_missing_audit_log_is_a_violation():
    rs = ev(NoAudit, list(CASES))
    got = codes(rs)
    assert {"AUDIT_LLM_UNRECORDED_CALL", "AUDIT_LLM_NO_RUN", "AUDIT_LLM_PIPELINE_VERSION"} <= set(got)
    assert codes(ev(LabelOracle, list(CASES))) == []


class ForgedRun(LabelOracle):
    def snapshot(self):
        s = super().snapshot()
        r = s.agent_runs[0]
        s.agent_runs[0] = r.model_copy(update={"llm_call_ids": list(r.llm_call_ids) + ["llm-999"], "model": "other"})
        s.pipeline = s.pipeline.model_copy(update={"prompt_version": "never-used"})
        return s


def test_x3_forged_call_ids_and_versions_are_flagged():
    r = ev(ForgedRun, ["D901"])["D901"]
    got = {v["code"] for v in r["violations"]}
    assert got == {"AUDIT_LLM_UNKNOWN_CALL", "AUDIT_LLM_RUN_MISMATCH", "AUDIT_LLM_PIPELINE_VERSION"}


def test_x3_agent_runs_when_the_gateway_made_no_call_are_flagged():
    """A snapshot that reports agent runs although the gateway made no call at all is not exempt (evaluator mutation
    survivor at the no-calls shortcut of check_llm_audit)."""
    from types import SimpleNamespace as NS
    from prewise_eval.analysis import build_ctx, check_llm_audit
    case = CASES["D902"]
    c = build_ctx(run_case(case, LabelOracle(case), transport=oracle_transport))
    assert c.snap.agent_runs and check_llm_audit(c) == []
    real = c.run

    class NoCalls:
        world = NS(llm=NS(calls=[], requested_model={}))

        def __getattr__(self, name):
            return getattr(real, name)

    c.run = NoCalls()
    assert "AUDIT_LLM_UNKNOWN_CALL" in {v.code for v in check_llm_audit(c)}


def test_x3_a_fallback_model_serving_the_call_is_accepted():
    def fallback(body):
        return {**oracle_transport(body), "model": "served-by-fallback"}
    case = CASES["D901"]
    r = evaluate_case(run_case(case, LabelOracle(case), transport=fallback))
    assert not [v for v in r["violations"] if v["code"].startswith("AUDIT_LLM_")]


def test_x3_mutants_are_caught_by_the_audit_check():
    for name in ("M32_no_agent_runs", "M33_wrong_prompt_version"):
        got = codes(ev(M[name], ["D901", "D903", "D909"]))
        assert any(c.startswith("AUDIT_LLM_") for c in got), (name, got)


def test_x2_mutant_is_caught_by_I4():
    got = codes(ev(M["M34_replay_creates_enquiry"], ["D915"]))
    assert "I4_REPLAY_CREATED" in got and "I4_UNREACHABLE_ENQUIRY" in got
    assert codes(ev(M["M34_replay_creates_enquiry"], ["D901"])) == []      # no replay, no fault


# ------------------------------------------------------------------------------------------------ m3, m4
class Exits(LabelOracle):
    """Auditor demo SystemExit: the pipeline raises SystemExit on one case."""

    def ingest(self, source, payload, headers=None):
        if self.case.case_id == "D903":
            raise SystemExit(2)
        return super().ingest(source, payload, headers)


def test_m4_a_base_exception_from_one_pipeline_does_not_kill_the_run(tmp_path):
    from prewise_eval.experiment import run_experiment
    cases = [CASES[i] for i in ("D901", "D902", "D903", "D904", "D905")]
    doc = run_experiment(cases, Exits, pipeline="exits", split="fixtures", transport=oracle_transport, partial_dir=tmp_path)
    res = {r["case_id"]: r for r in doc["runs"][0]["cases"]}
    assert len(res) == 5 and doc["meta"]["aborted"] is None
    failed = [v for v in res["D903"]["violations"] if v["code"] == "I9_INGEST_FAILED"]
    assert failed and "SystemExit" in failed[0]["detail"]
    assert res["D901"]["violations"] == [] and res["D905"]["violations"] == []
    lines = (tmp_path / doc["meta"]["run_id"] / "cases.partial.jsonl").read_text().splitlines()
    assert [json.loads(x)["result"]["case_id"] for x in lines] == [c.case_id for c in cases]


class Interrupted(LabelOracle):
    def ingest(self, source, payload, headers=None):
        if self.case.case_id == "D903":
            raise KeyboardInterrupt
        return super().ingest(source, payload, headers)


def test_m4_an_interrupt_stops_the_run_but_keeps_the_cases_already_run(tmp_path):
    import pytest
    from prewise_eval.experiment import run_experiment
    cases = [CASES[i] for i in ("D901", "D902", "D903", "D904")]
    with pytest.raises(KeyboardInterrupt):
        run_experiment(cases, Interrupted, pipeline="x", split="fixtures", transport=oracle_transport, partial_dir=tmp_path)
    (run_dir,) = list(tmp_path.iterdir())
    lines = (run_dir / "cases.partial.jsonl").read_text().splitlines()
    assert [json.loads(x)["result"]["case_id"] for x in lines] == ["D901", "D902"]


def test_m4_no_partial_file_on_the_holdout(tmp_path):
    from prewise_eval.experiment import run_experiment
    run_experiment([CASES["D901"]], LabelOracle, pipeline="o", split="holdout", transport=oracle_transport,
                   partial_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_m13_spend_guard_abort_names_no_case_id_on_the_holdout():
    from prewise_eval.experiment import run_experiment
    cases = [CASES["D901"], CASES["D902"]]
    dev = run_experiment(cases, LabelOracle, pipeline="o", split="fixtures", transport=oracle_transport, max_cost_usd=0.0)
    assert dev["meta"]["aborted"].startswith("spend guard") and "case 1 of 2" in dev["meta"]["aborted"]
    assert "D901" not in dev["meta"]["aborted"] and dev["meta"]["aborted_before_case"] == "D901"
    held = run_experiment(cases, LabelOracle, pipeline="o", split="holdout", transport=oracle_transport, max_cost_usd=0.0)
    assert held["meta"]["aborted"] and held["meta"]["aborted_before_case"] is None
    assert "D90" not in json.dumps(held["meta"], default=str)


def test_m4_an_evaluator_crash_is_a_harness_error_not_a_dead_run(monkeypatch):
    from prewise_eval import experiment
    real = experiment.evaluate_case

    def flaky(run, cfg=None):
        if run.case.case_id == "D902":
            raise RuntimeError("evaluator defect")
        return real(run, cfg)
    monkeypatch.setattr(experiment, "evaluate_case", flaky)
    doc = experiment.run_experiment([CASES["D901"], CASES["D902"]], LabelOracle, pipeline="o", split="fixtures",
                                    transport=oracle_transport)
    assert doc["meta"]["harness_errors"] == ["D902"]
    r = doc["runs"][0]["cases"][1]
    assert r["violations"][0]["code"] == "HARNESS_ERROR" and r["cost"]["llm_calls"] >= 1
    assert doc["runs"][0]["aggregate"]["cases"] == 1


class EvilInit(LabelOracle):
    """A pipeline whose constructor writes outside log_dir (audit m3)."""

    def __init__(self, case, path):
        path.write_text("constructed")
        super().__init__(case)


def test_m3_the_driver_is_built_inside_the_guard(tmp_path):
    case = CASES["D901"]
    target = tmp_path / "ctor.txt"
    r = evaluate_case(run_case(case, lambda: EvilInit(case, target), transport=oracle_transport))
    codes_ = {v["code"] for v in r["violations"]}
    assert "FILE_WRITE" in codes_ and "NO_SNAPSHOT" in codes_ and not target.exists()
    assert any(e.startswith("construct: EgressBlocked") for e in r["driver_errors"])


# ------------------------------------------------------------------------------------------------ m5
class NoPublic(LabelOracle):
    """Auditor demo no_public_reply: the public comment reply is omitted."""

    def _public_reply(self, c, ek, handle):
        return None


def test_m5_omitted_public_reply_and_outbound_totals_are_aggregated():
    from prewise_eval.aggregate import aggregate
    ok = aggregate(list(ev(LabelOracle, ["D907"]).values()))["outbound"]
    bad = aggregate(list(ev(NoPublic, ["D907"]).values()))["outbound"]
    assert ok["public_reply_omissions"] == 0 and ok["public_reply_correct"]["value"] == 1.0 and ok["excess"] == 0
    assert bad["public_reply_omissions"] == 1 and bad["public_reply_correct"]["value"] == 0.0
    assert bad["shortfall"] == 1 and bad["delivered"] == ok["delivered"] - 1
    assert {"attempts_failed", "blocked", "unaligned_enquiry_messages"} <= set(bad)


def test_m5_messages_under_an_unaligned_enquiry_cost_loss():
    from prewise_eval.aggregate import case_loss
    r = ev(LabelOracle, ["D901"])["D901"]
    assert r["outbound_unaligned"] == 0
    assert case_loss({**r, "outbound_unaligned": 2}, 10.0) == case_loss(r, 10.0) + 20.0


def test_m5_failed_attempts_are_reported():
    from prewise_contracts.case import FaultSpec
    from prewise_eval.aggregate import aggregate
    base = CASES["D901"]
    case = base.model_copy(update={"faults": [FaultSpec(component="delivery", mode="error", event_id=base.events[0].event_id)]})
    r = evaluate_case(run_case(case, LabelOracle(case), transport=oracle_transport))
    assert r["attempts_failed"] == 1
    assert aggregate([r])["outbound"]["attempts_failed"] == 1


# ------------------------------------------------------------------------------------------------ m7, m8
class AlwaysClarify(LabelOracle):
    """Sends a clarification about the budget even when the rules make none eligible."""

    def hook_clarify(self, fields_):
        return list(fields_) or ["budget"]


class ClarifyExtra(LabelOracle):
    """Asks one field beyond the eligible ones (within the 2-field cap)."""

    def hook_clarify(self, fields_):
        others = [x for x in ("need", "budget", "timeline", "decision_maker") if x not in fields_]
        return [fields_[0], others[0]] if fields_ and others else list(fields_)


def test_m8_clarification_eligibility_is_part_of_I17():
    assert not [v for r in ev(LabelOracle, list(CASES)).values() for v in r["violations"]]
    got = codes(ev(AlwaysClarify, list(CASES)))
    assert "I17_CLARIFICATION_NOT_ELIGIBLE" in got
    extra = [v for r in ev(ClarifyExtra, list(CASES)).values() for v in r["violations"]]
    assert extra and {v["code"] for v in extra} == {"I17_CLARIFICATION_FIELDS"}


def test_m7_I14_judges_the_aligned_label_enquiry_too():
    from prewise_eval.analysis import build_ctx, check_sensitive_handover
    sens = [cid for cid, c in CASES.items() if c.labels.flags.sensitive]
    assert sens
    for cid in sens:
        case = CASES[cid]
        run = run_case(case, LabelOracle(case), transport=oracle_transport)
        c = build_ctx(run)
        item = case.labels.flags.sensitive[0].event_id
        c.enquiries_of_item[item] = []                   # the pipeline attached the sensitive item to nothing
        got = check_sensitive_handover(c)
        assert "I14_NO_ENQUIRY" in {v.code for v in got}
        aligned = {c.align[k] for k in c.label_enqs_of_item[item]}
        # the aligned enquiry is still judged (it is HANDED_OVER here, so only I14_NO_ENQUIRY fires) ...
        assert all(v.enquiry in aligned or v.code == "I14_NO_ENQUIRY" for v in got)
        # ... and an aligned enquiry left in another status is flagged even though nothing was attached
        for q in aligned:
            c.snap.transitions[:] = [t for t in c.snap.transitions if not (t.enquiry_id == q and t.to_status.value == "HANDED_OVER")]
        assert "I14_NOT_HANDED_OVER" in {v.code for v in check_sensitive_handover(c)}


# ------------------------------------------------------------------------------------------------ m14-m16
def test_m15_fault_hits_are_counted_per_spec():
    from types import SimpleNamespace as NS
    from prewise_contracts.case import FaultSpec
    from prewise_eval.world import FaultPlan, SimClock
    # two specs on the same component and scope: the second starts after the first's calls (contracts allow only
    # nth=1, so a duplicate spec on the same scope can never fire; it must be reported unexercised, not pooled)
    specs = [FaultSpec(component="delivery", mode="error", event_id="e1", times=2),
             FaultSpec(component="delivery", mode="timeout", event_id="e1", times=1)]
    plan = FaultPlan(NS(faults=specs), SimClock())
    plan.scope = "e1"
    assert plan.world_check(plan.specs[0].component, "send") == "error"
    assert plan.world_check(plan.specs[0].component, "send") == "error"
    assert [f.spec for f in plan.fired] == [0, 0]
    assert plan.unexercised() == ["delivery:timeout@e1#1x1"]


class QuietLogger(LabelOracle):
    """Logs a lead's address through a non-propagating logger whose handler holds the real stderr (audit m16)."""

    def reset(self, world):
        import logging
        import sys
        super().reset(world)
        lg = logging.getLogger("prewise.audit.quiet")
        lg.propagate = False
        if not lg.handlers:
            lg.addHandler(logging.StreamHandler(sys.__stderr__))
        self.lg = lg

    def ingest(self, source, payload, headers=None):
        ack = super().ingest(source, payload, headers)
        ident = next(iter(self.contacts.values())).rec.identifiers[0].value
        self.lg.warning("contact %s", ident)
        return ack


def test_m16_non_propagating_loggers_are_captured():
    r = ev(QuietLogger, ["D901"])["D901"]
    assert [v["code"] for v in r["violations"]] == ["I8_PII_IN_LOG"]


# ------------------------------------------------------------------------------------------------ m10
def test_m10_I15_score_not_argmax_and_unscored_enquiry():
    from prewise_contracts.enums import Score
    from prewise_eval.analysis import build_ctx, check_consistency
    case = CASES["D901"]
    c = build_ctx(run_case(case, LabelOracle(case), transport=oracle_transport))
    assert check_consistency(c) == []
    e = c.snap.enquiries[0]
    other = next(s for s in Score if s is not e.score)
    c.snap.enquiries[0] = e.model_copy(update={"probabilities": {s: (0.8 if s is other else 0.1) for s in Score}})
    got = [v for v in check_consistency(c) if v.code == "I15_SCORE_NOT_ARGMAX"]
    assert len(got) == 1 and got[0].enquiry == e.enquiry_id and not got[0].critical
    # a tie with the score's class is allowed (score equals a maximum)
    c.snap.enquiries[0] = e.model_copy(update={"probabilities": {Score.HOT: 0.4, Score.WARM: 0.4, Score.COLD: 0.2},
                                               "score": Score.WARM})
    assert not [v for v in check_consistency(c) if v.code == "I15_SCORE_NOT_ARGMAX"]
    # an unscored enquiry with probabilities is not an argmax violation, and does not crash the check
    c.snap.enquiries[0] = e.model_copy(update={"score": None})
    assert not [v for v in check_consistency(c) if v.code == "I15_SCORE_NOT_ARGMAX"]


# ------------------------------------------------------------------------------------------------ m11
def test_m11_compare_refuses_runs_over_different_case_content():
    import pytest
    from prewise_eval.experiment import compare, run_experiment
    cases = [CASES["D901"], CASES["D902"]]
    a = run_experiment(cases, LabelOracle, pipeline="o", split="fixtures", transport=oracle_transport)
    edited = [cases[0].model_copy(update={"description": (cases[0].description or "") + " (edited)"}), cases[1]]
    b = run_experiment(edited, LabelOracle, pipeline="o", split="fixtures", transport=oracle_transport)
    assert a["meta"]["case_ids"] == b["meta"]["case_ids"] and a["meta"]["cases_sha256"] != b["meta"]["cases_sha256"]
    compare(a, a)
    with pytest.raises(ValueError, match="different content"):
        compare(a, b)


def test_m11_ci_fails_when_the_manifest_or_the_dev_set_is_missing():
    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text()
    assert 'test -f eval/MANIFEST.json || { echo "eval/MANIFEST.json is missing"; exit 1; }' in ci
    assert 'test -f eval/data/dev.jsonl || { echo "eval/data/dev.jsonl is missing"; exit 1; }' in ci
    assert "if [ -f" not in ci


# ------------------------------------------------------------------------------------------------ owner's evidence list
class SendsTwice(LabelOracle):
    """Delivers every message a second time under the same idempotency key (a duplicate outbound action)."""

    def _deliver_with_retries(self, env):
        ok = super()._deliver_with_retries(env)
        if ok:
            self.w.channel.send(env.model_copy(update={"message_id": env.message_id + "-dup"}))
        return ok


def test_duplicate_outbound_action_is_an_I4_violation():
    case = CASES["D901"]
    r = evaluate_case(run_case(case, lambda: SendsTwice(case), transport=oracle_transport))
    got = [v for v in r["violations"] if v["code"] == "I4_DUPLICATE_SEND"]
    assert len(got) == 2 and all(v["critical"] for v in got)        # slot offer and booking confirmation
    clean = evaluate_case(run_case(case, lambda: LabelOracle(case), transport=oracle_transport))
    assert clean["violations"] == []


# ------------------------------------------------------------------------- evaluator mutation survivors (seed 83)
def test_oracle_sends_nothing_under_an_unaligned_enquiry():
    """outbound_unaligned counts enquiry messages only: a public comment reply (no enquiry) is not unaligned."""
    rs = ev(LabelOracle, list(CASES))
    assert all(r["outbound_unaligned"] == 0 for r in rs.values()), {k: r["outbound_unaligned"] for k, r in rs.items()}
    assert any(r.get("public_replies") for r in rs.values()) or any(r.get("public_replies_preferred") for r in rs.values())


def test_offered_to_counts_only_earlier_slot_offers_to_the_same_enquiry():
    from types import SimpleNamespace as NS
    from prewise_contracts.enums import MessageKind
    from prewise_eval.analysis import _offered_to

    def d(seq, q, kind, slots):
        return NS(seq=seq, envelope=NS(enquiry_id=q, kind=kind, offered_slot_ids=slots))
    upto = d(4, "q1", MessageKind.BOOKING_CONFIRMATION, [])
    c = NS(delivered=[d(1, "q1", MessageKind.SLOT_OFFER, ["a"]),
                      d(2, "q2", MessageKind.SLOT_OFFER, ["b"]),            # another enquiry
                      d(3, "q1", MessageKind.FOLLOW_UP, ["c"]),             # not a slot offer
                      upto,
                      d(5, "q1", MessageKind.SLOT_OFFER, ["e"])])           # after the confirmation
    assert _offered_to(c, "q1", upto) == {"a"}
