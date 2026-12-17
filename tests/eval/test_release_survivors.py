"""Tests for the evaluator mutation survivors of the release verification (seed 211)."""
from __future__ import annotations

from pathlib import Path

from prewise_eval.analysis import evaluate_case
from prewise_eval.data import load_cases_file
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

ROOT = Path(__file__).resolve().parents[2]


def _fixture(cid):
    return {c.case_id: c for c in load_cases_file(ROOT / "tests" / "fixtures" / "cases.jsonl")}[cid]


def test_unmergeable_person_pairs_are_counted():
    """analysis.py: one person reaching out as two contacts the rules may not merge is reported, not dropped."""
    c = _fixture("D914")
    r = evaluate_case(run_case(c, lambda: LabelOracle(c), transport=oracle_transport))
    assert r["contacts"]["person_pairs_unmergeable"] == 1


class _ForgetsInbound(LabelOracle):
    """Applies every event but keeps no inbound record of the first one."""

    def snapshot(self):
        s = super().snapshot()
        return s.model_copy(update={"inbound": s.inbound[1:]})


def test_applied_event_without_inbound_record_is_i9_not_stored():
    c = _fixture("D914")
    r = evaluate_case(run_case(c, lambda: _ForgetsInbound(c), transport=oracle_transport))
    rules = [v["code"] for v in r["violations"]]
    assert "I9_NOT_STORED" in rules
    oracle = evaluate_case(run_case(c, lambda: LabelOracle(c), transport=oracle_transport))
    assert oracle["violations"] == []
