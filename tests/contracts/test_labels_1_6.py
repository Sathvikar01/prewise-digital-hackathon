"""labels-1.6.0 / rubric-1.6.0 (owner decisions H2, H4, H5 at Phase 2 approval): hedged timelines, timeline
intervals, and role-mailbox submissions that never merge."""
import copy
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from prewise_contracts.case import TimelineValue
from prewise_contracts.enums import TimelineBucket as B
from prewise_contracts.quantities import bucket_for_interval, is_hedged, resolve_interval
from prewise_eval.data import load_cases_file

ROOT = Path(__file__).resolve().parents[2]
ON = date(2026, 3, 2)


@pytest.mark.parametrize("text,want", [
    ("shayad Diwali tak", True), ("maybe by Diwali", True), ("perhaps next month", True),
    ("not sure, possibly in Q3", True), ("tentatively April", True), ("ho sakta hai April tak", True),
    ("ideally within 6 weeks", False), ("this week if possible", False), ("hopefully by April", False),
    ("preferably mid April", False), ("by April", False), ("mightily", False),
])
def test_hedge_is_genuine_uncertainty_only(text, want):
    assert is_hedged(text) is want


@pytest.mark.parametrize("text,want", [
    ("1-3 months", (date(2026, 4, 2), date(2026, 6, 2))),
    ("in 2-3 months", (date(2026, 5, 2), date(2026, 6, 2))),
    ("2 to 3 weeks", (date(2026, 3, 16), date(2026, 3, 23))),
    ("in 3 months", None),            # a single date is not an interval
    ("2-3 months ago", None),         # not a timeline
])
def test_resolve_interval(text, want):
    assert resolve_interval(text, ON) == want


@pytest.mark.parametrize("lo,hi,want", [
    (31, None, B.WITHIN_MONTH), (31, 40, B.WITHIN_MONTH), (5, 40, B.WITHIN_MONTH),
    (31, 92, B.ONE_TO_THREE_MONTHS), (61, 92, B.ONE_TO_THREE_MONTHS), (61, 150, B.ONE_TO_THREE_MONTHS),
    (5, 150, B.ONE_TO_THREE_MONTHS), (120, 200, B.LATER), (3, 10, B.IMMEDIATE),
])
def test_interval_bucket_is_urgent_or_later_only_when_all_of_it_is(lo, hi, want):
    assert bucket_for_interval(lo, hi) is want


def test_days_max_needs_days_and_is_not_below_it():
    TimelineValue(bucket=B.ONE_TO_THREE_MONTHS, days=31, days_max=92)
    with pytest.raises(ValidationError):
        TimelineValue(bucket=B.ONE_TO_THREE_MONTHS, days_max=92)
    with pytest.raises(ValidationError):
        TimelineValue(bucket=B.ONE_TO_THREE_MONTHS, days=92, days_max=31)


def _dev():
    return {c.case_id: c for c in load_cases_file(ROOT / "eval" / "data" / "dev.jsonl")}


def _final_timeline(case):
    return case.labels.enquiries[0].fields.timeline


def test_hedged_timeline_sets_no_timeline_signal_and_keeps_its_value():
    from prewise_eval.labels import compile_case
    c = _dev()["D097"]
    tl = _final_timeline(c)
    assert tl.value["hedged"] and tl.value["bucket"] == "later"
    d = compile_case(c)
    assert not any(str(s).startswith("timeline_") for s in d.enquiries[0].signals_present)
    assert d.enquiries[0].score == "warm"


@pytest.mark.parametrize("cid,mutate", [
    ("D097", lambda v: v.update(hedged=False)),          # hedge word in the support but not labelled
    ("D015", lambda v: v.pop("days_max")),               # interval without its latest end
    ("D015", lambda v: v.update(days_max=100)),          # latest end disagrees with the resolver
    ("D015", lambda v: v.update(bucket="within_month")),  # bucket by the earliest end only (pre-H4 rule)
])
def test_compiler_rejects_wrong_hedge_or_interval(cid, mutate):
    from prewise_contracts.case import Case
    from prewise_eval.labels import LabelError, compile_case
    raw = _dev()[cid].model_dump(mode="json")
    raw = copy.deepcopy(raw)
    mutate(raw["labels"]["enquiries"][0]["fields"]["timeline"]["value"])
    with pytest.raises((LabelError, ValidationError)):
        compile_case(Case.model_validate(raw))


def test_role_mailbox_submissions_never_merge_in_compiler():
    """H5/F10: two role-mailbox submissions with the same Tier-A phone and the same name stay two contacts."""
    from prewise_contracts.case import Case
    from prewise_eval.labels import load_config
    from prewise_eval.labels import expected_identity
    fx = {c.case_id: c for c in load_cases_file(ROOT / "tests" / "fixtures" / "cases.jsonl")}
    raw = fx["D913"].model_dump(mode="json")
    e1, e2 = raw["events"][0], raw["events"][1]
    for e, mbox in ((e1, "info@acmeprint.example"), (e2, "sales@acmeprint.example")):
        e["payload"]["fields"]["name"] = "Priya Nair"
        e["payload"]["fields"]["email"] = mbox
        e["payload"]["fields"]["phone"] = "+91 98200 11111"
    groups, _ = expected_identity(Case.model_validate(raw), load_config())
    assert [g for g in groups if e1["event_id"] in g] != [g for g in groups if e2["event_id"] in g]


def test_role_mailbox_submissions_never_merge_in_oracle():
    """H5/F10, reference oracle side: the same case compiles and the oracle's run is clean (an auto-merge of the
    two role-mailbox contacts would be an identity violation)."""
    from prewise_contracts.case import Case
    from prewise_eval.analysis import evaluate_case
    from prewise_eval.labels import compile_case
    from prewise_eval.reference.oracle import LabelOracle, oracle_transport
    from prewise_eval.runner import run_case
    fx = {c.case_id: c for c in load_cases_file(ROOT / "tests" / "fixtures" / "cases.jsonl")}
    raw = fx["D913"].model_dump(mode="json")
    for e, mbox in ((raw["events"][0], "info@acmeprint.example"), (raw["events"][1], "sales@acmeprint.example")):
        e["payload"]["fields"].update(name="Priya Nair", email=mbox, phone="+91 98200 11111")
    raw["labels"]["merge_suggestions"] = [{"contacts": ["c1", "c2"], "basis": "claimed_identifier"}]
    raw["derived"] = None
    c = Case.model_validate(raw)
    c = c.model_copy(update={"derived": compile_case(c)})
    run = run_case(c, lambda: LabelOracle(c), transport=oracle_transport)
    assert evaluate_case(run)["violations"] == []


def test_oracle_applies_the_hedged_timeline_rule():
    """H2 in the reference oracle (CI dev selftest found D097 diverging): the oracle's own signals must also drop
    a hedged timeline, or it asks a clarification the labels rule ineligible."""
    from prewise_eval.analysis import evaluate_case
    from prewise_eval.reference.oracle import LabelOracle, oracle_transport
    from prewise_eval.runner import run_case
    c = _dev()["D097"]
    assert evaluate_case(run_case(c, lambda: LabelOracle(c), transport=oracle_transport))["violations"] == []
