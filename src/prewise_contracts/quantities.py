"""Frozen quantity and date rules (rubric.yaml `budget_resolution`, `timeline_resolution`).

Used by labellers (through `prewise-eval quantity`), by the label compiler to derive band and bucket
signals, and available to the pipeline's `parse_quantity` tool, so all three resolve "5 lakh",
"$3k" or "before Diwali" identically.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from .config import FrozenConfig, load_config
from .enums import TimelineBucket

# Scenario epoch date (labelling guide §1): Monday 2 March 2026, IST.
EPOCH_DATE = date(2026, 3, 2)

# Named dates and periods (resolved to a date, or to the last day of a period). Frozen.
DATE_TABLE: dict[str, date] = {
    "holi": date(2026, 3, 4),
    "eid": date(2026, 3, 20),
    "eid al-fitr": date(2026, 3, 20),
    "ugadi": date(2026, 3, 19),
    "gudi padwa": date(2026, 3, 19),
    "financial year end": date(2026, 3, 31),
    "fy end": date(2026, 3, 31),
    "march end": date(2026, 3, 31),
    "akshaya tritiya": date(2026, 4, 20),
    "independence day": date(2026, 8, 15),
    "onam": date(2026, 8, 26),
    "ganesh chaturthi": date(2026, 9, 14),
    "navratri": date(2026, 10, 11),
    "dussehra": date(2026, 10, 20),
    "diwali": date(2026, 11, 8),
    "black friday": date(2026, 11, 27),
    "christmas": date(2026, 12, 25),
    "new year": date(2027, 1, 1),
    "q1": date(2026, 6, 30),   # Indian FY quarters (Apr-Mar): Q1 = Apr-Jun 2026
    "q2": date(2026, 9, 30),
    "q3": date(2026, 12, 31),
    "q4": date(2027, 3, 31),
    "this quarter": date(2026, 3, 31),   # from the epoch, the current FY quarter ends 31 Mar
    "next quarter": date(2026, 6, 30),
    "this year": date(2026, 12, 31),
    "next year": date(2027, 12, 31),     # resolves to the period's last day -> later
}

_ASAP = re.compile(r"\b(asap|urgent(ly)?|right away|immediately|jaldi|turant)\b", re.I)


def bucket_for_days(days: int) -> TimelineBucket:
    if days < 0:
        raise ValueError("timeline date before the stating message")
    if days <= 14:
        return TimelineBucket.IMMEDIATE
    if days <= 45:
        return TimelineBucket.WITHIN_MONTH
    if days <= 100:
        return TimelineBucket.ONE_TO_THREE_MONTHS
    return TimelineBucket.LATER


def end_of_month(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def resolve_relative(text: str, stated_on: date) -> date | None:
    """Resolve the frozen relative expressions. Returns None when no rule applies (labeller resolves
    explicit calendar dates directly)."""
    t = text.lower().strip()
    if _ASAP.search(t):
        return stated_on
    for name in sorted(DATE_TABLE, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", t):
            return DATE_TABLE[name]
    if re.search(r"\bthis month\b", t):
        return end_of_month(stated_on)
    if re.search(r"\bnext month\b", t):
        return end_of_month(add_months(stated_on.replace(day=1), 1))
    if m := re.search(r"\b(?:in|within)\s+(\d+)\s*(?:-|to|–)\s*\d+\s+(day|week|month)s?\b", t):
        n, unit = int(m.group(1)), m.group(2)  # a range resolves to its earliest end
    elif m := re.search(r"\b(?:in|within)\s+(\d+|a|one|two|three|four|six)\s+(day|week|month)s?\b", t):
        words = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "six": 6}
        n, unit = int(words.get(m.group(1), m.group(1)) if m.group(1) in words else m.group(1)), m.group(2)
    else:
        return None
    if unit == "day":
        return stated_on + timedelta(days=n)
    if unit == "week":
        return stated_on + timedelta(weeks=n)
    return add_months(stated_on, n)


def bucket_for_date(target: date, stated_on: date) -> TimelineBucket:
    return bucket_for_days((target - stated_on).days)


# ----------------------------------------------------------------------------- money
_MULT = {"k": 1_000, "thousand": 1_000, "l": 100_000, "lac": 100_000, "lakh": 100_000, "lakhs": 100_000,
         "lacs": 100_000, "cr": 10_000_000, "crore": 10_000_000, "crores": 10_000_000, "m": 1_000_000,
         "mn": 1_000_000, "million": 1_000_000}
_CUR = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR",
        "£": "GBP", "gbp": "GBP", "aed": "AED", "dirham": "AED", "dirhams": "AED", "sgd": "SGD", "aud": "AUD"}
_AMOUNT = re.compile(
    r"(?P<cur>₹|rs\.?|inr|\$|usd|€|eur|£|gbp|aed|sgd|aud)?\s*"
    r"(?P<num>\d+(?:[.,]\d+)*)\s*"
    r"(?P<mult>k|thousand|lakhs?|lacs?|l|crores?|cr|million|mn|m)?\b\s*"
    r"(?P<cur2>inr|usd|eur|gbp|aed|dirhams?|sgd|aud|rupees)?", re.I)


def to_inr(amount: float, currency: str, cfg: FrozenConfig | None = None) -> float:
    cfg = cfg or load_config()
    return amount * cfg.business_profile["fx_to_inr"][currency]


def parse_amounts(text: str, cfg: FrozenConfig | None = None) -> list[float]:
    """All money amounts in the text, in INR, in order of appearance. A bare number under 1,000 with no
    multiplier or currency is ignored (quantities, days, pages)."""
    out: list[float] = []
    for m in _AMOUNT.finditer(text):
        num = m.group("num").replace(",", "")
        try:
            v = float(num)
        except ValueError:
            continue
        mult = (m.group("mult") or "").lower()
        cur_raw = (m.group("cur") or m.group("cur2") or "").lower()
        if not mult and not cur_raw and v < 1000:
            continue
        v *= _MULT.get(mult, 1)
        cur = "INR" if cur_raw in ("", "rupees") else _CUR[cur_raw.rstrip("s") if cur_raw.startswith("dirham") else cur_raw]
        out.append(to_inr(v, cur, cfg))
    return out


_RANGE = re.compile(r"(?P<a>\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(?P<b>\d+(?:\.\d+)?)\s*(?P<mult>k|thousand|lakhs?|lacs?|l|crores?|cr|million|mn|m)\b", re.I)


def parse_budget(text: str, cfg: FrozenConfig | None = None) -> tuple[float | None, float | None] | None:
    """(min_inr, max_inr) for 'X', 'X-Y' (a shared multiplier applies to both), 'up to X',
    'at least X'/'X+'; None if no amount."""
    if m := _RANGE.search(text):
        mult = _MULT[m.group("mult").lower()]
        prefix = text[:m.start()].lower()
        cur = next((_CUR[c] for c in ("$", "usd", "€", "eur", "£", "gbp", "aed", "sgd", "aud") if prefix.rstrip().endswith(c)), "INR")
        return to_inr(float(m.group("a")) * mult, cur, cfg), to_inr(float(m.group("b")) * mult, cur, cfg)
    amounts = parse_amounts(text, cfg)
    if not amounts:
        return None
    t = text.lower()
    if len(amounts) >= 2:
        return min(amounts[:2]), max(amounts[:2])
    a = amounts[0]
    if re.search(r"\b(up ?to|max(imum)?|under|below|within|not more than)\b", t):
        return None, a
    if re.search(r"\b(at least|minimum|min|above|over|more than)\b", t) or re.search(r"\d\s*\+", t):
        return a, None
    return a, a


def budget_band(min_inr: float | None, max_inr: float | None, approved_without_amount: bool = False,
                negated: bool = False, cfg: FrozenConfig | None = None) -> str | None:
    """'fit' | 'near' | 'below' | None (unknown). Bands on max, else min."""
    cfg = cfg or load_config()
    if negated:
        return "below"
    if approved_without_amount:
        return "fit"
    v = max_inr if max_inr is not None else min_inr
    if v is None:
        return None
    floor = cfg.business_profile["minimum_engagement_inr"]
    if v >= floor:
        return "fit"
    if v >= floor / 2:
        return "near"
    return "below"
