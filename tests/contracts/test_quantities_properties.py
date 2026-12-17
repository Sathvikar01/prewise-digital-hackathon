"""Property tests of the frozen resolvers (Hypothesis): the money parser and the date resolver obey the rubric
prose for every number, multiplier and offset, not just the pinned regression strings."""
from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from prewise_contracts.quantities import parse_budget, resolve_relative

ON = date(2026, 3, 2)
lakhs = st.integers(1, 99)
thousands = st.integers(1, 999)


@settings(max_examples=150)
@given(lakhs)
def test_lakh_amounts(n):
    assert parse_budget(f"budget {n} lakh") == (n * 100000, n * 100000)
    assert parse_budget(f"Budget is around {n}L") == (n * 100000, n * 100000)


@settings(max_examples=150)
@given(thousands)
def test_k_amounts_and_qualifiers(n):
    v = n * 1000
    assert parse_budget(f"{n}k") == (v, v)
    assert parse_budget(f"up to {n}k") == (None, v)
    assert parse_budget(f"at least {n}k") == (v, None)
    assert parse_budget(f"{n}k+") == (v, None)


@settings(max_examples=150)
@given(lakhs, lakhs)
def test_ranges_are_ordered_as_written(a, b):
    assert parse_budget(f"{a}-{b} lakh") == (a * 100000, b * 100000)
    assert parse_budget(f"between {a} and {b} lakh") == (a * 100000, b * 100000)


@settings(max_examples=150)
@given(thousands, st.integers(1, 36))
def test_recurring_amounts_need_a_duration(n, months):
    v = n * 1000
    assert parse_budget(f"{n}k per month for {months} months") == (v * months, v * months)
    assert parse_budget(f"{n}k per month") is None


@settings(max_examples=150)
@given(st.integers(1, 365))
def test_in_n_days(n):
    assert resolve_relative(f"need it in {n} days", ON) == ON + timedelta(days=n)


@settings(max_examples=150)
@given(st.integers(1, 52))
def test_in_n_weeks_and_ranges(n):
    assert resolve_relative(f"within {n} weeks", ON) == ON + timedelta(days=7 * n)
    assert resolve_relative(f"in {n}-{n + 1} weeks", ON) == ON + timedelta(days=7 * n)


@settings(max_examples=60)
@given(st.integers(1, 28), st.integers(1, 12))
def test_dd_mm_is_the_next_occurrence(d, m):
    got = resolve_relative(f"by {d:02d}/{m:02d}", ON)
    want = date(2026, m, d)
    assert got == (want if want >= ON else date(2027, m, d))


@settings(max_examples=60)
@given(st.sampled_from(["not urgent", "no rush", "jaldi nahi hai", "koi jaldi nahi"]))
def test_negated_urgency_never_resolves_to_today(t):
    assert resolve_relative(t, ON) != ON
