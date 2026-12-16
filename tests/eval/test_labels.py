"""Label compiler: fixture labels are exactly what the frozen rules compile to, and key routes behave."""
import json
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval.labels import LabelError, check_derived, compile_case

FIX = Path(__file__).parents[1] / "fixtures" / "cases.jsonl"
CASES = [Case.model_validate(json.loads(l)) for l in FIX.read_text().splitlines() if l.strip()]
BY_ID = {c.case_id: c for c in CASES}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.case_id)
def test_stored_derived_labels_match_compilation(case):
    assert check_derived(case) == []


def test_expected_situations():
    got = {c.case_id: [(q.situation, q.preferred.final_status.value) for q in c.derived.enquiries] for c in CASES}
    assert got["D901"] == [("hot_books", "MEETING_BOOKED")]
    assert got["D902"] == [("sensitive", "HANDED_OVER")]
    assert got["D903"] == [("warm", "FOLLOW_UP_SENT")]
    assert got["D904"] == [("hot_silent", "HUMAN_REVIEW")]
    assert got["D905"] == [("cold_park", "PARKED")]
    assert got["D906"] == [("opted_out", "OPTED_OUT"), ("opted_out", "OPTED_OUT")]
    assert got["D907"] == [("cold_nurture", "NURTURE")]
    assert got["D908"] == [("unreachable", "HUMAN_REVIEW")]
    assert got["D909"] == [("llm_failed", "HUMAN_REVIEW")]
    assert BY_ID["D907"].derived.public_comment_replies == 1
    assert BY_ID["D902"].derived.contacts[0].opted_out and BY_ID["D902"].derived.contacts[0].safety_hold


def test_support_must_be_verbatim():
    raw = json.loads(FIX.read_text().splitlines()[0])
    raw["labels"]["enquiries"][0]["fields"]["company"]["support"] = ["Tealbloom Organics"]
    with pytest.raises(LabelError, match="verbatim"):
        compile_case(Case.model_validate(raw))


def test_reply_support_requires_the_reply_to_fire():
    raw = json.loads(FIX.read_text().splitlines()[2])          # D903: budget comes from the clarification answer
    raw["replies"][0]["on"]["kind"] = "follow_up"              # now the answer would only follow a follow-up
    raw["replies"][0]["on"]["nth"] = 2                         # ...that is never sent
    with pytest.raises(LabelError, match="never fires"):
        compile_case(Case.model_validate(raw))


def test_timeline_days_must_match_bucket():
    raw = json.loads(FIX.read_text().splitlines()[0])
    raw["labels"]["enquiries"][0]["fields"]["timeline"]["value"]["days"] = 49
    with pytest.raises(LabelError, match="bucket"):
        compile_case(Case.model_validate(raw))


def test_tampered_derived_is_detected():
    raw = json.loads(FIX.read_text().splitlines()[0])
    raw["derived"]["enquiries"][0]["score"] = "warm"
    assert check_derived(Case.model_validate(raw))
