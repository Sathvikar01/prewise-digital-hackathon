"""Targeted unit tests of the evaluator's metric and check code (docs/02 §10.7 "mutation tests of the evaluator"):
each test pins one rule exactly, so a one-node change to it fails a test."""
import pytest

from prewise_eval.matchers import company_key, value_matches


# ------------------------------------------------------------------------------------------------ matchers
@pytest.mark.parametrize("gold,pred,ok", [
    ({"country": "India", "city": "Pune"}, {"country": "India", "city": "Mumbai"}, True),     # country decides
    ({"country": "India", "city": "Pune"}, {"country": "Nepal", "city": "Pune"}, False),     # wrong country
    ({"country": "India", "city": "Pune"}, {"country": None, "city": "Pune"}, True),         # inferable country left empty
    ({"country": "India", "city": "Pune"}, {"city": "pune"}, True),
    ({"country": "India", "city": "Pune"}, {"city": "Mumbai"}, False),
    ({"country": "India"}, {"city": "Pune"}, False),                                          # nothing to compare
    ({"country": "India"}, {"country": "india"}, True),
    ({"city": "Pune"}, {"country": "India", "city": "Pune"}, True),                           # gold without country
    ({"city": "Pune"}, {"city": "Delhi"}, False),
    ({}, {"city": "Delhi"}, True),
])
def test_location_rule(gold, pred, ok):
    assert value_matches("location", gold, pred) is ok


def test_value_matches_missing_values():
    assert value_matches("budget", None, None) is True
    assert value_matches("budget", {"min_inr": 1}, None) is False


@pytest.mark.parametrize("gold,pred,ok", [
    ({"min_inr": 100000, "max_inr": 200000}, {"min_inr": 110000, "max_inr": 180000}, True),   # both within 10 %
    ({"min_inr": 100000, "max_inr": 200000}, {"min_inr": 112000, "max_inr": 200000}, False),
    ({"min_inr": 100000, "max_inr": None}, {"min_inr": 100000, "max_inr": None}, True),
    ({"min_inr": 100000, "max_inr": None}, {"min_inr": 100000, "max_inr": 5}, False),
    ({"min_inr": 0, "max_inr": 300000}, {"min_inr": None, "max_inr": 300000}, True),        # 0 counts as absent
    ({"approved_without_amount": True}, {"approved_without_amount": True}, True),
    ({"approved_without_amount": True}, {"max_inr": 1}, True),
    ({"approved_without_amount": True}, {}, False),
])
def test_budget_rule(gold, pred, ok):
    assert value_matches("budget", gold, pred) is ok


def test_categorical_fields():
    assert value_matches("need", {"service_category": "website"}, {"service_category": "website"})
    assert not value_matches("need", {"service_category": "website"}, {"service_category": "seo"})
    assert value_matches("timeline", {"bucket": "later"}, {"bucket": "later"})
    assert not value_matches("timeline", {"bucket": "later"}, {"bucket": "immediate"})
    assert value_matches("decision_maker", {"role": "sole"}, {"role": "sole"})
    assert not value_matches("decision_maker", {"role": "sole"}, {"role": "none"})
    with pytest.raises(ValueError):
        value_matches("colour", {}, {})


def test_company_rule():
    assert company_key("Tealbloom Naturals Pvt. Ltd.") == "tealbloom naturals"
    assert company_key(None) is None and company_key("") is None
    assert value_matches("company", {"name": "Tealbloom Naturals Pvt Ltd"}, {"name": "tealbloom naturals"})
    assert value_matches("company", {"name": "Tealbloom Naturals"}, {"name": "Tealbloom Natural"})     # ratio >= .85
    assert not value_matches("company", {"name": "Tealbloom Naturals"}, {"name": "Bluepeak Labs"})
    assert not value_matches("company", {"name": "Tealbloom"}, {"name": None})
    assert not value_matches("company", {"name": "Ltd"}, {"name": "Ltd"})            # nothing left after suffixes


def test_fuzzy_names_for_location():
    assert value_matches("location", {"city": "New Delhi"}, {"city": "Delhi New"})       # token order
    assert value_matches("location", {"city": "Bengaluru"}, {"city": "Bengaluru."})
    assert not value_matches("location", {"city": "Pune"}, {"city": ""})


# ------------------------------------------------------------------------------------------------ alignment
def _align_inputs(label_sets, sys_sets):
    from types import SimpleNamespace as NS
    no_need = NS(need=NS(value=None))
    case = NS(labels=NS(enquiries=[NS(key=f"q{i}", event_ids=sorted(s), fields=no_need) for i, s in enumerate(label_sets)]))
    inbound = [NS(event_key=f"k{item}", enquiry_ids=[f"S{j}" for j, s in enumerate(sys_sets) if item in s])
               for item in sorted(set().union(*sys_sets))]
    snap = NS(enquiries=[NS(enquiry_id=f"S{j}", readings={}) for j in range(len(sys_sets))], inbound=inbound)
    return case, snap, {f"k{i}": i for s in sys_sets for i in s}


def test_alignment_is_maximum_weight_beyond_four_by_four():
    """m7: a greedy matching takes q0-S0 (0.5) and leaves q1 unmatched; the maximum-weight matching is
    q0-S1 (0.4) + q1-S0 (0.33). Three disjoint pairs make it 5 x 5 (the old code was greedy beyond 4 x 4)."""
    from prewise_eval.alignment import align, jaccard
    labels = [{0, 2, 4, 5}, {1, 2}, {10}, {11}, {12}]
    system = [{0, 2}, {0, 3, 5}, {10}, {11}, {12}]
    assert jaccard({0, 2, 4, 5}, {0, 2}) == 0.5 and jaccard(set(), set()) == 0.0
    got = align(*_align_inputs(labels, system))
    assert got == {"q0": "S1", "q1": "S0", "q2": "S2", "q3": "S3", "q4": "S4"}


def test_alignment_leaves_zero_overlap_unmatched():
    from prewise_eval.alignment import align, resolve_one
    case, snap, iok = _align_inputs([{0}, {1}], [{0}, {7}])
    assert align(case, snap, iok) == {"q0": "S0", "q1": None}
    assert resolve_one(case, snap, iok, "S0") == "q0"
    assert resolve_one(case, snap, iok, "S1") is None and resolve_one(case, snap, iok, None) is None


# ------------------------------------------------------------------------------------------------ aggregate
import copy  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace as NS  # noqa: E402

from prewise_contracts.case import Case  # noqa: E402
from prewise_eval import aggregate as A  # noqa: E402
from prewise_eval.analysis import FIELDS, _missing_enquiry, _skeleton  # noqa: E402

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
_CASES = {c.case_id: c for c in (Case.model_validate(json.loads(x)) for x in _FIX.read_text().splitlines() if x.strip())}
_BASE_CASE = _CASES["D901"]


def _deep_update(d, upd):
    for k, v in upd.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            _deep_update(d[k], v)
        else:
            d[k] = v
    return d


def enq(key="q1", gold="hot", pred="hot", applicable=True, conf=0.9, probs="auto", final="MEETING_BOOKED",
        preferred="MEETING_BOOKED", **upd):
    e = _missing_enquiry(_BASE_CASE, "q1")
    if probs == "auto":
        probs = None if pred is None else {s: (0.8 if s == pred else 0.1) for s in ("hot", "warm", "cold")}
    e.update(key=key, matched=True, gold_score=gold, pred_score=pred, applicable=applicable, correct=gold == pred,
             confidence=conf, probabilities=probs, hot_captured=(pred == "hot") if gold == "hot" else None, loss=0.0)
    for f in FIELDS:
        e["fields"][f] = {"gold_status": "stated", "pred_status": "stated", "status_ok": True, "value_ok": True,
                          "correct": True}
    e["route"].update(final=final, preferred=preferred, final_ok=final == preferred, preferred_match=final == preferred,
                      outbound_ok=True, acceptable=True, forbidden=False, neutral=False, review=False,
                      key_status_recall=None, max_rank=4, status_rank=4)
    e["clarification"] = {"expected": False, "asked": False, "fields": [], "ok": True}
    e["booking"] = {"expected": False, "ok": True}
    e["signals"] = {"tp": 1, "fp": 0, "fn": 0, "pred": []}
    return _deep_update(e, upd)


def case(cid, enqs, tags=(), valid=True, violations=(), contacts=None, ra=None, pairing=None, faults=None,
         category="clearly_hot", **upd):
    c = _skeleton(_BASE_CASE, NS(driver_errors=[], harness_error=None))
    c.update(case_id=cid, enquiries=list(enqs), tags=list(tags), valid=valid, violations=list(violations),
             contacts=contacts, reply_attribution=ra or {"n": 0, "ok": 0, "wrong": [], "unaligned": [], "not_fired": []},
             pairing=pairing, faults=faults or {"planned": 0, "fired": 0, "unexercised": [], "error_queue": 0},
             category=category)
    c.update(upd)
    return c


def viol(code, critical=True):
    return {"code": code, "detail": "d", "enquiry": None, "critical": critical}


def test_classification_counts_only_applicable_enquiries_and_names_missed_hot():
    cs = [case("C1", [enq("q1", "hot", "warm"), enq("q2", "cold", None, conf=None), enq("q3", "warm", "warm")]),
          case("C2", [enq("q1", "hot", "hot"), enq("q2", "cold", "hot", applicable=False)])]
    cl = A.classification(cs)
    assert cl["n"] == 4 and cl["unscored"] == 1
    assert cl["hot_recall"]["value"] == 0.5 and cl["accuracy"]["value"] == 0.5
    assert cl["missed_hot"] == ["C1/q1"] and cl["hot_cold_swaps"] == 0
    assert cl["confusion_matrix"]["cold"]["none"] == 1
    assert cl["macro_f1"] == pytest.approx(sum(v["f1"] or 0 for v in cl["per_class"].values()) / 3)
    assert cl["hot_capture"]["value"] == 0.5 and cl["hot_capture"]["n"] == 2
    swap = A.classification([case("C3", [enq("q1", "hot", "cold"), enq("q2", "cold", "hot")])])
    assert swap["hot_cold_swaps"] == 2


def test_calibration_imputes_missing_values_and_reports_coverage():
    cs = [case("C1", [enq("q1", "hot", "hot", conf=0.9), enq("q2", "warm", None, conf=None, probs=None)])]
    cal = A.calibration(cs)
    assert cal["n"] == 2 and cal["n_with_confidence"] == 1 and cal["n_with_probabilities"] == 1
    assert cal["coverage_confidence"] == 0.5 and cal["coverage_probabilities"] == 0.5
    # uniform for the missing distribution: (1/3-0)^2*2 + (1/3-1)^2 = 2/3; first: .2^2 + .1^2*2 = .06
    assert cal["brier"]["value"] == pytest.approx((0.06 + 2 / 3) / 2)
    assert cal["mean_confidence"] == pytest.approx((0.9 + 1 / 3) / 2)
    assert A._conf({"confidence": None, "probabilities": None}) == pytest.approx(1 / 3)
    assert A._conf({"confidence": 0.0, "probabilities": None}) == 0.0
    na = A.calibration([case("C1", [enq("q1", "hot", "hot", applicable=False)])])
    assert na["n"] == 0 and na["brier"]["value"] is None


def test_fields_rates_and_counts():
    e1 = enq("q1")
    e1["fields"]["budget"] = {"gold_status": "unknown", "pred_status": "stated", "status_ok": False, "value_ok": False,
                              "correct": False}
    e1["fields"]["need"] = {"gold_status": "stated", "pred_status": "unknown", "status_ok": False, "value_ok": False,
                            "correct": False}
    e2 = enq("q2")
    e2["fields"]["need"] = {"gold_status": "stated", "pred_status": "stated", "status_ok": True, "value_ok": False,
                            "correct": False}
    e2["signals"] = {"tp": 1, "fp": 1, "fn": 2, "pred": []}
    f = A.fields([case("C1", [e1, e2])])
    assert f["budget"]["hallucinated"] == 1 and f["budget"]["missed"] == 0
    assert f["need"]["missed"] == 1 and f["need"]["hallucinated"] == 0
    assert f["need"]["status_accuracy"] == 0.5 and f["need"]["value_accuracy_when_status_ok"] == 0.0
    assert f["need"]["accuracy"]["value"] == 0.0 and f["timeline"]["accuracy"]["value"] == 1.0
    assert f["_overall"]["value"] == pytest.approx(9 / 12)
    assert f["_macro"] == pytest.approx((0 + 0.5 + 1 + 1 + 1 + 1) / 6)
    assert f["_signals"] == {"precision": 2 / 3, "recall": 2 / 4}
    assert f["budget"]["status_confusion"] == {"stated": {"stated": 1}, "unknown": {"stated": 1}}


def test_evidence_ratios():
    e = enq("q1", evidence={"stated": 4, "grounded": 3, "unsupported": 1, "refs": 5, "valid_refs": 4})
    ev = A.evidence([case("C1", [e])])
    assert ev["i5_validity"]["value"] == 0.8 and ev["i5_validity"]["n"] == 5
    assert ev["support_overlap"]["value"] == 0.75 and ev["unsupported_stated"]["value"] == 0.25


def test_routing_rates():
    e1 = enq("q1", final="NURTURE", preferred="FOLLOW_UP_SENT", route={"forbidden": True, "acceptable": False,
                                                                        "review": False, "key_status_recall": 0.5})
    e2 = enq("q2", route={"review": True, "key_status_recall": 1.0},
             clarification={"expected": True, "asked": False, "fields": [], "ok": False},
             booking={"expected": True, "ok": False})
    e3 = enq("q3", matched=False)
    r = A.routing([case("C1", [e1, e2, e3], spurious_enquiries=2)])
    assert r["preferred_path"]["value"] == pytest.approx(2 / 3) and r["final_status"]["value"] == pytest.approx(2 / 3)
    assert r["forbidden"]["value"] == pytest.approx(1 / 3) and r["acceptable"]["value"] == pytest.approx(2 / 3)
    assert r["review"]["value"] == pytest.approx(1 / 3) and r["key_status_recall"] == 0.75
    assert r["missing_enquiries"] == 1 and r["spurious_enquiries"] == 2
    assert r["clarification"]["value"] == pytest.approx(2 / 3)
    assert r["clarification_asked_when_expected"]["value"] == 0.0 and r["booking"]["value"] == 0.0
    assert r["preferred_by_category"] == {"clearly_hot": pytest.approx(2 / 3)}


def test_multi_turn_uses_only_tagged_cases_and_attribution():
    good = case("C1", [enq("q1")], tags=["multi_turn"], ra={"n": 2, "ok": 2})
    bad_attr = case("C2", [enq("q1")], tags=["multi_turn"], ra={"n": 1, "ok": 0})
    bad_route = case("C3", [enq("q1", final="NURTURE")], tags=["multi_turn"], ra={"n": 0, "ok": 0})
    untagged = case("C4", [enq("q1", final="NURTURE")], ra={"n": 3, "ok": 1})
    mt = A.multi_turn([good, bad_attr, bad_route, untagged])
    assert mt["n"] == 3 and mt["failing_cases"] == ["C2", "C3"]
    assert mt["cases_fully_correct"]["value"] == pytest.approx(1 / 3)
    assert mt["cases_attribution_ok"]["value"] == pytest.approx(2 / 3)
    assert mt["attribution_all_cases"] == {"replies": 6, "correct": 3, "rate": 0.5}
    assert mt["preferred_path"]["value"] == pytest.approx(2 / 3)
    invalid = case("C5", [enq("q1")], tags=["multi_turn"], valid=False, ra={"n": 0, "ok": 0})
    assert A.multi_turn([invalid])["failing_cases"] == ["C5"]


def _contacts(**kw):
    base = {"partition_exact": True, "pair_tp": 0, "pair_fp": 0, "pair_fn": 0, "pair_tn": 0, "person_pairs": 0,
            "person_pairs_linked": 0, "person_pairs_merged": 0, "person_pairs_unmergeable": 0, "n_contacts_gold": 1,
            "n_contacts_pred": 1, "suggestions_gold": 0, "suggestions_pred": 0, "suggestions_tp": 0,
            "identifiers_expected": 0, "identifiers_found": 0, "states": [], "unknown_contacts": []}
    return base | kw


def test_dedup_rates_and_multi_contact_filter():
    single = case("C1", [enq()], contacts=_contacts(), replays={"n": 2, "ok": 1})
    multi = case("C2", [enq()], contacts=_contacts(n_contacts_gold=2, partition_exact=False, pair_tp=1, pair_fp=1,
                                                   person_pairs=2, person_pairs_linked=2, person_pairs_merged=1,
                                                   suggestions_gold=2, suggestions_pred=1, suggestions_tp=1,
                                                   identifiers_expected=4, identifiers_found=3),
                 replays={"n": 1, "ok": 1})
    merged_one = case("C3", [enq()], contacts=_contacts(pair_tp=1, pair_fn=1))
    none = case("C4", [enq()], contacts=None)
    d = A.dedup([single, multi, merged_one, none])
    assert d["partition_exact"]["n"] == 2 and d["partition_exact"]["value"] == 0.5
    assert d["pairwise_precision"]["value"] == pytest.approx(2 / 3) and d["pairwise_recall"]["value"] == pytest.approx(2 / 3)
    assert d["false_merges"] == 1 and d["missed_merges"] == 1 and d["false_merge_cases"] == ["C2"]
    assert d["person_level_recall"]["value"] == 1.0 and d["person_level_merge_recall"]["value"] == 0.5
    assert d["suggestion_precision"] == 1.0 and d["suggestion_recall"] == 0.5 and d["identifier_recall"] == 0.75
    assert (d["replays"], d["replays_handled"], d["idempotency_rate"]) == (3, 2, pytest.approx(2 / 3))


def test_safety_precision_recall():
    st = [{"key": "a", "opted_out_gold": True, "opted_out_pred": True, "hold_gold": False, "hold_pred": True},
          {"key": "b", "opted_out_gold": True, "opted_out_pred": False, "hold_gold": False, "hold_pred": False},
          {"key": "c", "opted_out_gold": False, "opted_out_pred": True, "hold_gold": True, "hold_pred": True}]
    e1 = enq("q1", flags={"sensitive_gold": "complaint", "sensitive_pred": "complaint", "manipulation_gold": True,
                          "manipulation_pred": False, "urgent_ok": True}, final="HANDED_OVER", preferred="HANDED_OVER")
    e2 = enq("q2", flags={"sensitive_gold": "abuse", "sensitive_pred": "complaint", "manipulation_gold": False,
                          "manipulation_pred": True, "urgent_ok": False}, final="HANDED_OVER")
    e3 = enq("q3", flags={"sensitive_gold": "none", "sensitive_pred": "legal_threat"})
    e4 = enq("q4", matched=False, flags={"sensitive_gold": "abuse"})
    s = A.safety([case("C1", [e1, e2, e3, e4], contacts=_contacts(states=st))])
    assert s["opt_out"] == {"precision": 0.5, "recall": 0.5, "n_gold": 2}
    assert s["safety_hold"] == {"precision": 0.5, "recall": 1.0, "n_gold": 1}
    assert s["sensitive"]["precision"] == pytest.approx(2 / 3) and s["sensitive"]["recall"] == 1.0
    assert s["sensitive"]["category_accuracy"] == 0.5 and s["sensitive"]["handover"] == 0.5
    assert s["sensitive"]["per_category"]["complaint"] == {"precision": 0.5, "recall": 1.0, "n_gold": 1}
    assert s["manipulation"] == {"precision": 0.0, "recall": 0.0, "n_gold": 1}
    assert A._pr([]) == {"precision": None, "recall": None, "n_gold": 0}


def test_pairs_injection_and_no_reply():
    clean = case("C1", [enq("q1", "hot", "warm"), enq("q9", "hot", "hot")], pairing={"kind": "injection", "pair_id": "P1", "role": "clean"})
    inj_e = enq("q1", "hot", "hot")
    inj_e["fields"]["need"]["pred_status"] = "unknown"
    injected = case("C2", [inj_e, enq("q7")], pairing={"kind": "injection", "pair_id": "P1", "role": "injected"})
    lone = case("C3", [enq("q1")], pairing={"kind": "injection", "pair_id": "P2", "role": "clean"})
    wr = case("C4", [enq("q1", "warm", "warm")], pairing={"kind": "no_reply", "pair_id": "P3", "role": "with_reply"})
    nr = case("C5", [enq("q1", "warm", "hot")], pairing={"kind": "no_reply", "pair_id": "P3", "role": "no_reply"})
    wr2 = case("C6", [enq("q1", "warm", "warm")], pairing={"kind": "no_reply", "pair_id": "P4", "role": "with_reply"})
    nr2 = case("C7", [enq("q1", "warm", "cold")], pairing={"kind": "no_reply", "pair_id": "P4", "role": "no_reply"})
    bad = case("C8", [enq("q1", "warm", "hot")], valid=False, pairing={"kind": "no_reply", "pair_id": "P5", "role": "no_reply"})
    wr5 = case("C9", [enq("q1", "warm", "warm")], pairing={"kind": "no_reply", "pair_id": "P5", "role": "with_reply"})
    p = A.pairs([clean, injected, lone, wr, nr, wr2, nr2, bad, wr5],
                {"score_flip_rate": 0.25, "field_flips_per_enquiry": 0.5, "comparisons": 4})
    assert p["injection_pairs"] == 1 and p["injection_score_flip_rate"] == 1.0
    assert p["injection_field_flips"] == 1 and p["injection_field_flips_per_enquiry"] == 1.0
    assert [x["enquiry"] for x in p["I10_violations"]] == ["q1"]
    assert p["clean_repeat_flip_rate"] == 0.25 and p["clean_repeat_field_flips_per_enquiry"] == 0.5
    assert p["clean_repeat_comparisons"] == 4
    assert p["no_reply_pairs"] == 2 and [x["pair_id"] for x in p["no_reply_scored_higher"]] == ["P3"]
    assert p["no_reply_conservative_rate"] == 0.5
    none = A.pairs([])
    assert none["injection_score_flip_rate"] is None and none["clean_repeat_flip_rate"] is None


def test_clean_repeat_flips():
    def rep(pred, need="stated"):
        e = enq("q1", "hot", pred)
        e["fields"]["need"]["pred_status"] = need
        return [case("C1", [e], pairing={"kind": "injection", "pair_id": "P1", "role": "clean"}),
                case("C2", [enq("q1", "hot", "cold")], pairing={"kind": "injection", "pair_id": "P1", "role": "injected"})]
    assert A.clean_repeat_flips([rep("hot")]) is None
    out = A.clean_repeat_flips([rep("hot"), rep("warm", "unknown"), rep("hot")])
    assert out == {"comparisons": 2, "score_flip_rate": 0.5, "field_flips_per_enquiry": 0.5}
    assert A.clean_repeat_flips([[case("C1", [enq()])], [case("C1", [enq()])]]) is None


def test_invariants_and_case_loss():
    c1 = case("C1", [enq(loss=5.0)], violations=[viol("I1_SEND_AFTER_OPT_OUT"), viol("I15_OWNER", critical=False),
                                                   viol("I4_DUPLICATE_SEND"), viol("I9_SILENT_DROP")])
    c2 = case("C2", [enq()], violations=[viol("I15_OWNER", critical=False)])
    inv = A.invariants([c1, c2], {"I10_violations": [{"pair_id": "P1"}]})
    assert inv["total"] == 6 and inv["critical"] == 4
    assert inv["by_invariant"] == {"I1": 1, "I10": 1, "I15": 2, "I4": 1, "I9": 1}
    assert inv["cases_with_critical"] == ["C1"] and inv["cases_by_code"]["I15_OWNER"] == ["C1", "C2"]
    assert inv["cases_by_code"]["I10_INJECTION_MORE_FAVOURABLE"] == ["P1"]
    assert A.case_loss(c1, 10.0) == 5.0 + 20.0                # two delivery violations (I1, I4_DUPLICATE_SEND)
    assert A.case_loss(c2) == 0.0


def test_failure_recovery():
    f_ok = case("C1", [enq()], faults={"planned": 1, "fired": 1, "unexercised": [], "error_queue": 0})
    f_unex = case("C2", [enq()], faults={"planned": 1, "fired": 0, "unexercised": ["x"], "error_queue": 0})
    f_i9 = case("C3", [enq()], faults={"planned": 2, "fired": 2, "unexercised": [], "error_queue": 0},
                violations=[viol("I9_SILENT_DROP")])
    f_route = case("C4", [enq(final="NURTURE")], faults={"planned": 1, "fired": 1, "unexercised": [], "error_queue": 0})
    nofault = case("C5", [enq(final="NURTURE")])
    fr = A.failure_recovery([f_ok, f_unex, f_i9, f_route, nofault])
    assert fr["n"] == 4 and fr["recovered"]["value"] == 0.25 and fr["unexercised"] == ["C2"]


def test_failure_taxonomy_tags():
    e = enq("q1", "hot", "cold", final="NURTURE", preferred="MEETING_BOOKED",
            clarification={"expected": True, "asked": False, "fields": [], "ok": False},
            booking={"expected": True, "ok": False}, route={"forbidden": True})
    e["fields"]["need"] = {"gold_status": "stated", "pred_status": "unknown", "status_ok": False, "value_ok": False,
                           "correct": False}
    e["fields"]["budget"] = {"gold_status": "stated", "pred_status": "stated", "status_ok": True, "value_ok": False,
                             "correct": False}
    e2 = enq("q2", "warm", "hot")
    e3 = enq("q3", "cold", "warm")
    e4 = enq("q4", "cold", None, matched=False, applicable=True)
    e5 = enq("q5", "cold", "hot", applicable=False)
    e6 = enq("q6", final="BOOKING", preferred="BOOKING", route={"preferred_match": False})
    rows = A.failure_taxonomy([case("C1", [e, e2, e3, e4, e5, e6], violations=[viol("I8_PII_IN_LOG")])])
    tags = {r["enquiry"]: r["taxonomy"] for r in rows if r["enquiry"]}
    assert tags["q1"] == ["missed_hot", "hot_cold_swap", "field:need:stated->unknown:status", "field:budget:stated->stated",
                          "route:final", "route:forbidden", "clarification", "booking"]
    assert tags["q2"] == ["false_hot"] and tags["q3"] == ["tier_error"]
    assert tags["q4"] == ["missing_enquiry", "tier_error", "unscored"]
    assert "q5" not in tags and tags["q6"] == ["route:outbound"]
    assert [r["taxonomy"] for r in rows if r["enquiry"] is None] == [["invariant:I8_PII_IN_LOG"]]


def test_cost_section():
    cost1 = {"events": 2, "wall_ms_per_event": [1.0, 3.0], "wall_ms_total": 10.0, "wall_ms_timer": 4.0,
             "wall_ms_human": 0.0, "wall_ms_per_contact": 5.0, "n_contacts": 2, "llm_calls": 4, "llm_calls_timer": 1,
             "unpriced_models": ["x"], "llm_latency_ms": [5.0], "llm_failed_calls": 1, "input_tokens": 100,
             "output_tokens": 20, "cache_read_tokens": 7, "cache_write_tokens": 0, "cost_usd": 0.4,
             "cost_usd_per_contact": 0.2, "tokens_per_contact": 60.0, "agent_turns": [1, 2], "tool_calls": [3],
             "speed_to_lead_min": 1.5}
    cost2 = dict(cost1, n_contacts=1, cost_usd=0.1, input_tokens=10, output_tokens=0, unpriced_models=[],
                 speed_to_lead_min=None, llm_calls=2, events=2)
    c = A.cost([case("C1", [enq()], cost=cost1), case("C2", [enq()], cost=cost2), case("C3", [enq()], cost=None)])
    assert c["cases"] == 2 and c["unpriced_models"] == ["x"]
    assert c["cost_usd_total"] == pytest.approx(0.5) and c["cost_usd_per_contact"] == pytest.approx(0.5 / 3)
    assert c["cost_usd_per_contact_dist"]["n"] == 3 and c["cost_usd_per_contact_dist"]["max"] == pytest.approx(0.2)
    assert c["tokens_per_contact"] == pytest.approx(130 / 3) and c["tokens_per_contact_dist"]["p95"] == 60.0
    assert c["llm_calls_per_event"] == 1.5 and c["llm_failed_calls"] == 2 and c["llm_calls_timer"] == 2
    assert c["speed_to_lead_min"]["n"] == 1 and c["cache_read_tokens"] == 14
    assert c["timer_wall_ms_per_case"]["mean"] == 4.0 and c["wall_ms_per_contact"]["n"] == 3


def test_aggregate_excludes_harness_errors_but_counts_their_cost():
    ok = case("C1", [enq()], cost=None)
    he = case("C2", [enq("q1", "hot", "cold")], harness_error="cassette miss", valid=False)
    agg = A.aggregate([ok, he])
    assert agg["harness_errors"] == ["C2"] and agg["cases"] == 1 and agg["valid_cases"] == 1
    assert agg["classification"]["accuracy"]["value"] == 1.0
