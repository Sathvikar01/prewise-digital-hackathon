"""Field-value matchers used to compare readings with labels (docs/02 §10.6 rules). The evidence support overlap
is positional and lives in analysis.support_overlap."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

from prewise_contracts.normalise import normalise_name

BUDGET_TOLERANCE = 0.10
FUZZY_THRESHOLD = 0.85
_COMPANY_SUFFIX = re.compile(r"\b(pvt|private|ltd|limited|llp|inc|co|company|corp|llc)\b\.?", re.I)


def _num_close(a: float | None, b: float | None) -> bool:
    a = None if a in (None, 0) else float(a)
    b = None if b in (None, 0) else float(b)
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= BUDGET_TOLERANCE * max(abs(a), abs(b))


def _fuzzy(a: str | None, b: str | None) -> bool:
    na, nb = normalise_name(a), normalise_name(b)
    if not na or not nb:
        return False
    if na == nb or sorted(na.split()) == sorted(nb.split()):
        return True
    return SequenceMatcher(None, na, nb).ratio() >= FUZZY_THRESHOLD


def company_key(s: str | None) -> str | None:
    if not s:
        return None
    return normalise_name(_COMPANY_SUFFIX.sub(" ", s))


def value_matches(field: str, gold: dict[str, Any] | None, pred: dict[str, Any] | None) -> bool:
    if gold is None:
        return True
    if pred is None:
        return False
    if field == "need":
        return gold.get("service_category") == pred.get("service_category")
    if field == "budget":
        if gold.get("approved_without_amount") and gold.get("min_inr") is None and gold.get("max_inr") is None:
            return bool(pred.get("approved_without_amount")) or pred.get("max_inr") is not None
        return _num_close(gold.get("min_inr"), pred.get("min_inr")) and _num_close(gold.get("max_inr"), pred.get("max_inr"))
    if field == "timeline":
        # labels-1.6.0 (owner decision at Phase 2 approval): bucket equal AND hedged equal, a missing `hedged` being
        # false on either side. `days_max` is not compared: the bucket is derived from the interval it bounds, so a
        # meaningful difference already changes the bucket (docs/02 §10.6). `.get` keeps values without the keys valid.
        return (gold.get("bucket") == pred.get("bucket")
                and bool(gold.get("hedged") or False) == bool(pred.get("hedged") or False))
    if field == "decision_maker":
        return gold.get("role") == pred.get("role")
    if field == "company":
        a, b = company_key(gold.get("name")), company_key(pred.get("name"))
        return bool(a and b) and (a == b or SequenceMatcher(None, a, b).ratio() >= FUZZY_THRESHOLD)
    if field == "location":
        # docs/02 §10.6: country equal, else city equal. A prediction that leaves the country empty matches on the
        # city (labels fill the country from an unambiguous city; leaving an inferable country empty is not wrong).
        if gold.get("country") and pred.get("country"):
            return _fuzzy(gold.get("country"), pred.get("country"))
        if gold.get("city"):
            return _fuzzy(gold.get("city"), pred.get("city"))
        return not gold.get("country")
    raise ValueError(field)
