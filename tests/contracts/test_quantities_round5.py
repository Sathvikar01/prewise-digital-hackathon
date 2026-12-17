"""labels-1.4.0 / rubric-1.4.0 resolver amendments from the blind label review (docs/logs/phase2/label_review.md)."""
from datetime import date

import pytest

from prewise_contracts.quantities import EPOCH_DATE, parse_budget, resolve_relative


@pytest.mark.parametrize("text,expected", [
    ("1.2 lakh tak", (None, 120000)), ("budget 2 lakh paryant", (None, 200000)), ("50k porjonto", (None, 50000)),
    ("80k sudhi", (None, 80000)), ("₹3 लाख तक", (None, 300000)), ("we can stretch to 90k", (None, 90000)),
    ("2 lakh se upar", (200000, None)), ("4 लाख", (400000, 400000)), ("S$20,000", (1240000, 1240000)),
    ("A$10k", (550000, 550000)), ("US$5,000", (415000, 415000)), ("$3k", (249000, 249000)),
    ("5 lakh", (500000, 500000)), ("20k per month", None),
])
def test_budget_round5(text, expected):
    assert parse_budget(text) == expected


@pytest.mark.parametrize("text,days", [
    ("20 din mein", 20), ("3 hafte me chahiye", 21), ("2 mahine madhe", 61), ("in 3 weeks", 21),
    ("Holi ke baad", None), ("after Holi", None), ("after March", None), ("Gudi Padwa nantar", None),
    ("after Diwali is fine", 251), ("before Diwali", 251),
])
def test_timeline_round5(text, days):
    d = resolve_relative(text, EPOCH_DATE)
    assert (None if d is None else (d - EPOCH_DATE).days) == days
