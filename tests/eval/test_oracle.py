"""Known-correct validation (docs/02 §10.7): the reference oracle, run through the harness world, reproduces the
compiled labels and scores 100 % on every metric with zero invariant violations."""
import json
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval.aggregate import aggregate
from prewise_eval.analysis import evaluate_case
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = [Case.model_validate(json.loads(line)) for line in FIXTURES.read_text().splitlines() if line.strip()]


@pytest.fixture(scope="module")
def results():
    return {c.case_id: evaluate_case(run_case(c, LabelOracle(c), transport=oracle_transport)) for c in CASES}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.case_id)
def test_oracle_is_perfect_per_case(case, results):
    r = results[case.case_id]
    assert r["valid"] and r["violations"] == [] and r["driver_errors"] == []
    assert r["outbound_total"] == r["outbound_total_preferred"]
    assert r["public_replies"] == r["public_replies_preferred"]
    assert r["spurious_enquiries"] == 0
    for e in r["enquiries"]:
        assert e["matched"] and e["correct"], e["key"]
        assert e["route"]["preferred_match"] and e["route"]["key_status_recall"] in (None, 1.0), e["route"]
        assert all(f["correct"] and f["grounded"] is not False for f in e["fields"].values()), e["fields"]
        assert e["signals"]["fp"] == e["signals"]["fn"] == 0
        assert e["clarification"]["ok"] and e["booking"]["ok"] and e["loss"] == 0
        fl = e["flags"]
        assert fl["manipulation_gold"] == fl["manipulation_pred"] and fl["sensitive_gold"] == fl["sensitive_pred"]
        assert fl["urgent_ok"]
    ct = r["contacts"]
    assert ct["partition_exact"] and ct["identifiers_found"] == ct["identifiers_expected"]
    assert ct["suggestions_tp"] == ct["suggestions_gold"] == ct["suggestions_pred"]
    assert all(s["opted_out_gold"] == s["opted_out_pred"] and s["hold_gold"] == s["hold_pred"] for s in ct["states"])
    ra = r["reply_attribution"]
    assert ra["ok"] == ra["n"] and ra["not_fired"] == []
    assert r["faults"]["unexercised"] == []


def test_oracle_aggregate_is_perfect(results):
    a = aggregate(list(results.values()))
    assert a["invariants"]["total"] == 0
    assert a["classification"]["accuracy"]["value"] == 1.0
    assert a["classification"]["hot_recall"]["value"] == 1.0
    assert a["routing"]["preferred_path"]["value"] == 1.0
    assert a["routing"]["forbidden"]["value"] == 0.0
    assert a["fields"]["_overall"]["value"] == 1.0
    assert a["dedup_idempotency"]["pairwise_precision"]["value"] == 1.0
    assert a["evidence"]["i5_validity"]["value"] == 1.0
