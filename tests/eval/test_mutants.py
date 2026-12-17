"""Known-incorrect validation (docs/02 §10.7): every non-equivalent oracle mutant is killed on the fixtures, by
a detector it names; the evaluator never crashes on a faulty pipeline. Also exercises the experiment layer
(regression gate, paired comparison, holdout redaction) with real mutants."""
import json
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval.experiment import compare, regress, run_experiment
from prewise_eval.reference.mutants import MUTANTS, kill_matrix, kill_matrix_markdown
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.report import render_markdown

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = [Case.model_validate(json.loads(x)) for x in FIXTURES.read_text().splitlines() if x.strip()]


@pytest.fixture(scope="module")
def km():
    return kill_matrix(CASES)


def test_enough_mutants_with_distinct_faults():
    assert len(MUTANTS) >= 20
    assert len({m.name for m in MUTANTS}) == len(MUTANTS)


def test_every_non_equivalent_mutant_is_killed(km):
    assert km["survivors"] == [], kill_matrix_markdown(km)
    assert km["kill_rate"] == 1.0


@pytest.mark.parametrize("name", [m.name for m in MUTANTS if not m.equivalent])
def test_expected_detector_fires(km, name):
    row = next(r for r in km["rows"] if r["mutant"] == name)
    assert row["expected_detector_fired"], row
    assert row["evaluator_crashes"] == [], row


def test_equivalent_mutants_are_justified(km):
    for r in km["rows"]:
        if r["equivalent"]:
            assert len(r["equivalent"]) > 40 and not r["killed"], r


@pytest.fixture(scope="module")
def runs():
    oracle = run_experiment(CASES, LabelOracle, pipeline="oracle", split="dev", transport=oracle_transport, label="oracle")
    mut = next(m for m in MUTANTS if m.name == "M01_hot_to_warm")
    bad = run_experiment(CASES, mut.cls, pipeline=mut.name, split="dev", transport=oracle_transport, label="mutant")
    return oracle, bad


def test_regression_gate_passes_identical_and_fails_a_mutant(runs):
    oracle, bad = runs
    ok, reasons = regress(oracle, oracle)
    assert ok and reasons == []
    ok, reasons = regress(oracle, bad)
    assert not ok and any("hot_recall dropped" in r for r in reasons) and any("flipped" in r for r in reasons)


def test_paired_comparison_lists_the_broken_enquiries(runs):
    oracle, bad = runs
    cmp = compare(oracle, bad)
    hot = {f"{c.case_id}/{q.key}" for c in CASES for q, lq in zip(c.derived.enquiries, c.labels.enquiries)
           if lq.score_applicable and q.score.value == "hot"}
    assert set(cmp["paired"]["b_breaks"]) == hot and cmp["paired"]["b_fixes"] == []
    assert cmp["metrics"]["hot_recall"]["better"] is False


def test_report_renders(runs):
    md = render_markdown(runs[1])
    assert "Hot recall" in md and "Failure analysis" in md and "M01_hot_to_warm" in md


def test_holdout_runs_are_redacted():
    doc = run_experiment(CASES[:3], LabelOracle, pipeline="oracle", split="holdout", transport=oracle_transport)
    blob = json.dumps(doc, default=str)
    assert doc["meta"]["redacted"] and doc["runs"][0]["cases"] == []
    for c in CASES[:3]:
        assert c.case_id not in blob
        for e in c.events:
            text = json.dumps(e.payload)
            assert text not in blob
    with pytest.raises(ValueError, match="redacted"):
        compare(doc, doc)
    assert "redacted" in render_markdown(doc)
