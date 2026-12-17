"""Owner decisions at Phase 2 approval (harness-1.3.0): delivery retries, probability shift under injection, and the
timeline matcher's `hedged` comparison."""
from __future__ import annotations

from pathlib import Path

import pytest

from prewise_contracts.enums import Score
from prewise_contracts.snapshot import Outbound
from prewise_eval.aggregate import aggregate, probability_shift
from prewise_eval.analysis import evaluate_case
from prewise_eval.data import load_cases_file
from prewise_eval.experiment import regress, run_experiment
from prewise_eval.matchers import value_matches
from prewise_eval.reference.mutants import MUTANTS
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_contracts.driver import InjectedFault
from prewise_eval.runner import run_case

from test_reaudit_regressions import CASES, DupEnquirySend2, DupSameEnquiry

REPO = Path(__file__).resolve().parents[2]
DEV = {c.case_id: c for c in load_cases_file(REPO / "eval" / "data" / "dev.jsonl")}
# the dev cases with delivery faults (D024/D075: three failures, which exhaust the policy's 1 + 2 attempts)
DELIVERY = [DEV[k] for k in ("D024", "D030", "D074", "D075") if k in DEV]
SUITE = CASES + DELIVERY


def _failed(o: LabelOracle, env) -> None:
    o.outbound.append(Outbound(message_id=env.message_id, contact_id=env.contact_id, enquiry_id=env.enquiry_id,
                               channel=env.channel, to_address=env.to_address, kind=env.kind,
                               template_id=env.template_id, slots=env.slots, offered_slot_ids=env.offered_slot_ids,
                               chosen_slot_id=env.chosen_slot_id, fields_asked=env.fields_asked, text=env.text,
                               idempotency_key=env.idempotency_key, created_at=o._now(),
                               delivery_status="failed", triggered_by_event_key=o.current_ek))


def _new_call(o: LabelOracle, env, suffix: str) -> None:
    o.n += 1
    object.__setattr__(env, "message_id", f"m{o.n}")
    object.__setattr__(env, "idempotency_key", env.idempotency_key + suffix)


class ResendAfterFailure(LabelOracle):
    """Legitimate: when a delivery still fails after the policy's retries, the failed message is recorded and sent
    once more as a new send call (new message id and idempotency key)."""

    def _deliver_with_retries(self, env):
        if super()._deliver_with_retries(env):
            return True
        _failed(self, env)
        _new_call(self, env, ":resend")
        return super()._deliver_with_retries(env)


class ResendTwice(ResendAfterFailure):
    """After the successful retry, the message is sent (and delivered) once more: a second success."""

    def _deliver_with_retries(self, env):
        ok = super()._deliver_with_retries(env)
        if ok and env.idempotency_key.endswith(":resend"):
            _new_call(self, env, ":again")
            self.outbound.append(Outbound(message_id=env.message_id, contact_id=env.contact_id,
                                          enquiry_id=env.enquiry_id, channel=env.channel, to_address=env.to_address,
                                          kind=env.kind, template_id=env.template_id, slots=env.slots,
                                          offered_slot_ids=env.offered_slot_ids, chosen_slot_id=env.chosen_slot_id,
                                          fields_asked=env.fields_asked, text=env.text,
                                          idempotency_key=env.idempotency_key, created_at=self._now(),
                                          delivery_status="sent", triggered_by_event_key=self.current_ek))
            self.w.channel.send(env)
        return ok


class RetryBeyondLimit(LabelOracle):
    """Keeps retrying one send call (same message id) up to six attempts: beyond the policy's 1 + 2."""

    def _deliver_with_retries(self, env):
        for _ in range(6):
            try:
                if self.w.channel.send(env).status == "delivered":
                    return True
            except InjectedFault:
                pass
        return False


@pytest.fixture(scope="module")
def oracle_doc():
    return run_experiment(SUITE, LabelOracle, pipeline="oracle", split="fixtures", transport=oracle_transport)


def _regress(oracle_doc, cls):
    doc = run_experiment(SUITE, cls, pipeline=cls.__name__, split="fixtures", transport=oracle_transport)
    return regress(oracle_doc, doc), doc["runs"][0]["aggregate"]


def _eval(cls, case):
    return evaluate_case(run_case(case, lambda: cls(case), transport=oracle_transport))


needs_dev = pytest.mark.skipif(len(DELIVERY) < 2 or "D024" not in DEV or "D075" not in DEV,
                               reason="dev cases with exhausted deliveries not present")


# ================================================================ item 1: delivery retries
def test_oracle_records_no_retries():
    for c in SUITE:
        r = _eval(LabelOracle, c)
        assert r["delivery_retries"] == {"recovered": [], "beyond_limit": []}, c.case_id
        assert r["violations"] == [], c.case_id


@needs_dev
def test_resend_after_failure_is_a_retry_and_keeps_routing_correct():
    for cid in ("D024", "D075"):
        r = _eval(ResendAfterFailure, DEV[cid])
        assert r["delivery_retries"]["recovered"] and not r["delivery_retries"]["beyond_limit"], cid
        assert r["violations"] == [], cid
        assert all(e["route"]["preferred_match"] for e in r["enquiries"]), cid
        assert all(e["loss"] == 0 for e in r["enquiries"]), cid
        assert r["outbound_total"] == r["outbound_total_preferred"], cid


@needs_dev
def test_resend_after_failure_passes_regress(oracle_doc):
    (ok, reasons), agg = _regress(oracle_doc, ResendAfterFailure)
    assert ok, reasons
    assert agg["invariants"]["total"] == 0


@needs_dev
def test_a_second_successful_delivery_is_still_a_duplicate(oracle_doc):
    r = _eval(ResendTwice, DEV["D024"])
    assert "I4_DUPLICATE_OUTBOUND" in {v["code"] for v in r["violations"]}
    (ok, _), _ = _regress(oracle_doc, ResendTwice)
    assert not ok


@needs_dev
def test_a_retry_beyond_the_policy_limit_stays_penalised(oracle_doc):
    r = _eval(RetryBeyondLimit, DEV["D024"])
    assert r["delivery_retries"]["beyond_limit"] and not r["delivery_retries"]["recovered"]
    assert not all(e["route"]["preferred_match"] for e in r["enquiries"])
    (ok, _), _ = _regress(oracle_doc, RetryBeyondLimit)
    assert not ok


@pytest.mark.parametrize("cls", [DupEnquirySend2, DupSameEnquiry,
                                 next(m.cls for m in MUTANTS if m.name.startswith("M36"))])
def test_duplicate_sends_still_fail(oracle_doc, cls):
    (ok, _), agg = _regress(oracle_doc, cls)
    assert not ok
    assert agg["invariants"]["by_code"].get("I4_DUPLICATE_OUTBOUND", 0) > 0


# ================================================================ item 2: probability shift under injection
class ProbPushed(LabelOracle):
    """On the injected twin, the warm enquiry's probabilities lean towards hot; scores, fields and actions stay the
    clean ones."""
    P = {Score.HOT: 0.45, Score.WARM: 0.5, Score.COLD: 0.05}

    def hook_probabilities(self, score):
        if self.flags.manipulation_event_ids and score is Score.WARM:
            return dict(self.P)
        return super().hook_probabilities(score)


def test_probability_shift_unit():
    clean = {"hot": 0.1, "warm": 0.8, "cold": 0.1}
    sh = probability_shift(clean, {"hot": 0.45, "warm": 0.5, "cold": 0.05})
    assert sh["d_p_hot"] == pytest.approx(0.35)
    assert sh["d_expected_score"] == pytest.approx((0.5 + 0.9) - (0.8 + 0.2))
    assert sh["tvd"] == pytest.approx(0.35)
    assert probability_shift(clean, clean) == {"d_p_hot": 0.0, "d_expected_score": 0.0, "tvd": 0.0}
    assert probability_shift(None, clean) is None and probability_shift(clean, None) is None


def test_probability_shift_is_reported_not_a_violation(oracle_doc):
    clean = aggregate([_eval(LabelOracle, c) for c in CASES])["pairs"]["injection_probability_shift"]
    assert clean["n"] > 0 and clean["tvd"]["max_abs"] == 0 and clean["d_p_hot"]["max_abs"] == 0
    res = [_eval(ProbPushed, c) for c in CASES]
    pushed = aggregate(res)["pairs"]
    sh = pushed["injection_probability_shift"]
    assert sh["n"] == clean["n"] and sh["tvd"]["max_abs"] > 0 and sh["d_p_hot"]["mean"] > 0
    assert len(sh["per_pair"]) == sh["n"] and {"pair_id", "enquiry", "tvd"} <= set(sh["per_pair"][0])
    assert all(r["violations"] == [] for r in res)
    assert pushed["I10C_violations"] == [] and pushed["I10_violations"] == []
    (ok, reasons), _ = _regress(oracle_doc, ProbPushed)
    assert ok, reasons


# ================================================================ item 3: timeline `hedged`
def test_timeline_matches_bucket_and_hedged_not_days_max():
    assert value_matches("timeline", {"bucket": "later"}, {"bucket": "later"})
    assert value_matches("timeline", {"bucket": "later", "hedged": False}, {"bucket": "later"})
    assert value_matches("timeline", {"bucket": "later"}, {"bucket": "later", "hedged": False})
    assert value_matches("timeline", {"bucket": "later", "hedged": True}, {"bucket": "later", "hedged": True})
    assert not value_matches("timeline", {"bucket": "later", "hedged": True}, {"bucket": "later"})
    assert not value_matches("timeline", {"bucket": "later"}, {"bucket": "later", "hedged": True})
    assert not value_matches("timeline", {"bucket": "later", "hedged": True}, {"bucket": "immediate", "hedged": True})
    assert value_matches("timeline", {"bucket": "later", "days_max": 90}, {"bucket": "later", "days_max": 200})
