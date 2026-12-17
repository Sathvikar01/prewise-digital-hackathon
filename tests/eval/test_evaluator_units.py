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
