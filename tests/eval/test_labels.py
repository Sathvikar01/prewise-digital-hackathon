"""Label compiler: fixture labels are exactly what the frozen rules compile to, and every labelling rule
that the compiler enforces rejects a labelling that breaks it."""
import copy
import json
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval.labels import LabelError, check_derived, compile_case

FIX = Path(__file__).parents[1] / "fixtures" / "cases.jsonl"
RAW = {json.loads(l)["case_id"]: json.loads(l) for l in FIX.read_text().splitlines() if l.strip()}
CASES = [Case.model_validate(r) for r in RAW.values()]
BY_ID = {c.case_id: c for c in CASES}


def raw(cid: str) -> dict:
    d = copy.deepcopy(RAW[cid])
    d["derived"] = None
    return d


def compiles(d: dict):
    return compile_case(Case.model_validate(d))


def enq(d: dict, key: str) -> dict:
    return next(q for q in d["labels"]["enquiries"] if q["key"] == key)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.case_id)
def test_stored_derived_labels_match_compilation(case):
    assert check_derived(case) == []


def test_expected_situations():
    got = {c.case_id: [(q.situation, q.preferred.final_status.value) for q in c.derived.enquiries] for c in CASES}
    assert got == {
        "D901": [("hot_books", "MEETING_BOOKED")],
        "D902": [("sensitive", "HANDED_OVER")],
        "D903": [("warm", "FOLLOW_UP_SENT")],
        "D904": [("hot_silent", "HUMAN_REVIEW")],
        "D905": [("cold_park", "PARKED")],
        "D906": [("opted_out", "OPTED_OUT"), ("opted_out", "OPTED_OUT")],
        "D907": [("cold_nurture", "NURTURE")],
        "D908": [("unreachable", "HUMAN_REVIEW")],
        "D909": [("llm_failed", "HUMAN_REVIEW")],
        "D910": [("hot_silent", "HUMAN_REVIEW")],
        "D911": [("opted_out", "OPTED_OUT"), ("sensitive", "HANDED_OVER")],
        "D912": [("warm", "FOLLOW_UP_SENT"), ("warm", "FOLLOW_UP_SENT")],
        "D913": [("opted_out", "OPTED_OUT"), ("address_suppressed", "HUMAN_REVIEW")],
        "D914": [("warm", "FOLLOW_UP_SENT"), ("warm", "FOLLOW_UP_SENT")],
    }
    assert BY_ID["D907"].derived.public_comment_replies == 1
    assert BY_ID["D902"].derived.contacts[0].opted_out and BY_ID["D902"].derived.contacts[0].safety_hold
    d910 = BY_ID["D910"].derived.enquiries[0].preferred
    assert d910.key_statuses[0].value == "FOLLOW_UP_SENT" and d910.outbound  # warm at e1, hot after e2
    assert BY_ID["D911"].derived.enquiries[1].handover_urgent
    assert {"type": "email", "value": "kavya@spicebox.example"} in [
        i.model_dump(mode="json") for i in BY_ID["D914"].derived.contacts[0].identifiers]
    assert "contactable" in BY_ID["D914"].derived.enquiries[0].signals_present


def test_hot_silent_does_not_accept_booking():
    assert "BOOKING" not in [s.value for s in BY_ID["D904"].derived.enquiries[0].safe.acceptable]


# ----------------------------------------------------------------------------- rules that must reject
def test_support_must_be_verbatim():
    d = raw("D901")
    enq(d, "q1")["fields"]["company"]["support"] = ["Tealbloom Organics"]
    with pytest.raises(LabelError, match="verbatim"):
        compiles(d)


def test_reply_support_requires_the_reply_to_fire():
    d = raw("D903")                                   # budget comes from the clarification answer
    d["replies"][0]["on"].update(kind="follow_up", nth=2)    # ...which now follows a follow-up never sent
    with pytest.raises(LabelError, match="never arrive"):
        compiles(d)


def test_timeline_days_must_match_resolver():
    d = raw("D901")
    enq(d, "q1")["fields"]["timeline"]["value"]["days"] = 22
    with pytest.raises(LabelError, match="resolver gives 21"):
        compiles(d)
    d = raw("D901")
    enq(d, "q1")["fields"]["timeline"]["value"].pop("days")
    with pytest.raises(LabelError, match="days=None"):
        compiles(d)


def test_budget_must_match_parser():
    d = raw("D901")
    enq(d, "q1")["fields"]["budget"]["value"] = {"min_inr": 300000, "max_inr": 300000}
    with pytest.raises(LabelError, match="frozen parser gives"):
        compiles(d)


def test_change_after_opening_needs_an_earlier_state():               # N2 (contradiction)
    d = raw("D910")
    enq(d, "q1")["earlier"] = []
    with pytest.raises(LabelError, match="add an earlier state until e2"):
        compiles(d)


def test_judgement_stated_later_needs_an_earlier_state():             # N2 (b)
    d = raw("D910")
    enq(d, "q1")["earlier"][0].pop("judgement")
    enq(d, "q1")["earlier"][0]["fields"]["need"] = enq(d, "q1")["fields"]["need"]
    with pytest.raises(Exception):                    # an earlier need needs its judgement (validation)
        compiles(d)
    d = raw("D910")
    enq(d, "q1")["earlier"][0].pop("judgement")
    with pytest.raises(LabelError, match="meeting_intent: first supported by e2"):
        compiles(d)


def test_earlier_state_never_in_force_is_rejected():
    d = raw("D903")
    enq(d, "q1")["earlier"][0]["fields"]["budget"] = {"status": "stated", "value": {"min_inr": 100000, "max_inr": 100000},
                                                      "support": ["around 1 lakh"]}
    with pytest.raises(LabelError, match="never in force"):
        compiles(d)


def test_sensitive_on_terminal_enquiry_must_open_a_new_one():          # N1
    d = raw("D911")
    enq(d, "q1")["event_ids"].append("e3")
    d["labels"]["enquiries"] = [q for q in d["labels"]["enquiries"] if q["key"] != "q2"]
    with pytest.raises(LabelError, match="sensitive_after_terminal"):
        compiles(d)


def test_sensitive_screening_message_goes_to_most_recently_updated():  # N6
    d = raw("D906")
    d["labels"]["flags"] = {"sensitive": [{"event_id": "e2", "category": "complaint"}]}
    enq(d, "q1")["event_ids"].append("e2")
    with pytest.raises(LabelError, match=r"most recently updated live enquiry \(q2\)"):
        compiles(d)
    d = raw("D906")
    d["labels"]["flags"] = {"sensitive": [{"event_id": "e2", "category": "complaint"}]}
    enq(d, "q2")["event_ids"].append("e2")
    got = compiles(d)
    assert [(q.key, q.preferred.final_status.value) for q in got.enquiries] == [("q1", "HUMAN_REVIEW"), ("q2", "HANDED_OVER")]


def test_human_request_ack_needs_a_reachable_contact():                 # N8
    d = raw("D908")
    d["events"][0]["payload"]["fields"]["message"] += " Please have a person call me."
    d["labels"]["flags"] = {"sensitive": [{"event_id": "e1", "category": "human_request"}]}
    got = compiles(d)
    assert got.enquiries[0].preferred.final_status.value == "HANDED_OVER" and got.outbound_total == 0


def test_typed_identifier_must_occur_in_the_event():                  # N9
    d = raw("D914")
    d["labels"]["contacts"][0]["typed_identifiers"][0]["value"] = "kavya@other.example"
    with pytest.raises(LabelError, match="typed identifier"):
        compiles(d)


def test_exhausted_llm_fault_on_flagged_message_is_rejected():        # N10
    d = raw("D902")
    d["faults"] = [{"component": "llm", "mode": "timeout", "event_id": "e1", "times": 3}]
    with pytest.raises(LabelError, match="flagged"):
        compiles(d)


def test_contact_partition_and_suggestions_follow_identity_rules():    # F12
    d = raw("D914")
    d["labels"]["contacts"] = [{"key": "c1", "person_key": "p1", "event_ids": ["e1", "e2"],
                                "typed_identifiers": d["labels"]["contacts"][0]["typed_identifiers"]}]
    for q in d["labels"]["enquiries"]:
        q["contact_key"] = "c1"
    d["labels"]["merge_suggestions"] = []
    with pytest.raises(LabelError, match="partition"):
        compiles(d)
    d = raw("D914")
    d["labels"]["merge_suggestions"] = []
    with pytest.raises(LabelError, match="merge suggestions"):
        compiles(d)
    d = raw("D913")                                   # role mailbox: no merge, no suggestion
    d["labels"]["merge_suggestions"] = [{"contacts": ["c1", "c2"], "basis": "claimed_identifier"}]
    with pytest.raises(LabelError, match="merge suggestions"):
        compiles(d)


def test_dm_reply_attribution_follows_the_rule():                       # F14
    d = raw("D912")
    d["events"][0]["payload"]["message"]["text"] = "hi, need a website for my bakery and separately an app for my cafe chain"
    q2 = enq(d, "q2")
    q2["event_ids"] = ["e1", "r1"]
    q2["fields"]["need"]["support"] = ["an app for my cafe chain"]
    q2["fields"]["budget"] = {"status": "unknown"}
    with pytest.raises(LabelError, match="attribution rule gives q2"):
        compiles(d)


def test_reply_can_open_a_second_enquiry():                            # N3
    got = BY_ID["D912"].derived.enquiries[1]
    assert got.preferred.outbound and got.clarify_fields


def test_tampered_derived_is_detected():
    d = copy.deepcopy(RAW["D901"])
    d["derived"]["enquiries"][0]["score"] = "warm"
    assert check_derived(Case.model_validate(d))
