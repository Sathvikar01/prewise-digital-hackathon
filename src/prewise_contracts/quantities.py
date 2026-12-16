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


_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
_MONTHS.pop("may", None)
_MONTHS["may"] = 5
_NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8,
              "ten": 10, "twelve": 12}
_PART = r"(?:(?P<part>early|mid|middle of|end of|the end of|by the end of)\s+)?"


def _month_point(year: int, month: int, part: str | None) -> date:
    p = (part or "").replace("by the ", "").replace("the ", "")
    if p == "early":
        return date(year, month, 10)
    if p in ("mid", "middle of"):
        return date(year, month, 15)
    return end_of_month(date(year, month, 1))


def resolve_relative(text: str, stated_on: date) -> date | None:
    """Resolve the frozen relative expressions (rubric.yaml timeline_resolution). Returns None when no rule
    applies; the labeller then resolves an explicit calendar date directly."""
    t = text.lower().strip()
    if _ASAP.search(t):
        return stated_on
    if m := re.search(r"\b(?:in|within)\s+(\d+|" + "|".join(_NUM_WORDS) + r")\s*(?:-|to|–)\s*\d+\s+(day|week|month)s?\b", t):
        n, unit = m.group(1), m.group(2)          # a range resolves to its earliest end
    elif m := re.search(r"\b(?:in|within|next)\s+(?:about\s+|around\s+|roughly\s+|approx\.?\s+)?(\d+|"
                        + "|".join(_NUM_WORDS) + r")\s+(day|week|month)s?\b", t):
        n, unit = m.group(1), m.group(2)
    else:
        n = unit = None
    if n is not None:
        k = int(_NUM_WORDS.get(n, n))
        if unit == "day":
            return stated_on + timedelta(days=k)
        if unit == "week":
            return stated_on + timedelta(weeks=k)
        return add_months(stated_on, k)
    months_alt = "|".join(sorted(_MONTHS, key=len, reverse=True))
    if m := re.search(r"\b(?P<day>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(?:(?P<which>this|next)\s+month|(?P<mon>" + months_alt + r"))\b", t) \
            or re.search(r"\b(?P<mon>" + months_alt + r")\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?\b", t):
        gd = m.groupdict()
        if gd.get("mon"):
            month = _MONTHS[gd["mon"]]
            year = stated_on.year if month >= stated_on.month else stated_on.year + 1
        else:
            base = add_months(stated_on.replace(day=1), 1 if gd["which"] == "next" else 0)
            year, month = base.year, base.month
        d = date(year, month, min(int(gd["day"]), calendar.monthrange(year, month)[1]))
        return d if d >= stated_on else date(year + 1, month, d.day)
    if m := re.search(r"\b" + _PART + r"(?P<which>this|next)\s+month\b", t):
        base = stated_on.replace(day=1)
        if m.group("which") == "next":
            base = add_months(base, 1)
        return _month_point(base.year, base.month, m.group("part"))
    for name in sorted(DATE_TABLE, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", t):
            return DATE_TABLE[name]
    for name in sorted(_MONTHS, key=len, reverse=True):
        if m := re.search(r"\b" + _PART + rf"{name}\b", t):
            if name == "may" and not re.search(r"\b(?:in|by|of|before|early|mid|till|until|end)\s+may\b", t):
                continue                          # "may" as a verb
            month = _MONTHS[name]
            year = stated_on.year if month >= stated_on.month else stated_on.year + 1
            return _month_point(year, month, m.group("part"))
    return None


def bucket_for_date(target: date, stated_on: date) -> TimelineBucket:
    return bucket_for_days((target - stated_on).days)


# ----------------------------------------------------------------------------- money
_MULT = {"k": 1_000, "thousand": 1_000, "l": 100_000, "lac": 100_000, "lakh": 100_000, "lakhs": 100_000,
         "lacs": 100_000, "cr": 10_000_000, "crore": 10_000_000, "crores": 10_000_000, "m": 1_000_000,
         "mn": 1_000_000, "million": 1_000_000}
_CUR = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR",
        "£": "GBP", "gbp": "GBP", "aed": "AED", "dirham": "AED", "dirhams": "AED", "sgd": "SGD", "aud": "AUD"}
_MULT_RE = r"k|thousand|lakhs?|lacs?|l|crores?|cr|million|mn|m"
_AMOUNT = re.compile(
    r"(?P<cur>₹|rs\.?|inr|\$|usd|€|eur|£|gbp|aed|sgd|aud)?\s*"
    r"(?P<num>\d+(?:[.,]\d+)*)\s*"
    rf"(?P<mult>{_MULT_RE})?\b\s*"
    r"(?P<cur2>inr|usd|eur|gbp|aed|dirhams?|sgd|aud|rupees?|dollars?|euros?|pounds?)?", re.I)
_CUR_WORDS = {"rupee": "INR", "rupees": "INR", "dollar": "USD", "dollars": "USD", "euro": "EUR", "euros": "EUR",
              "pound": "GBP", "pounds": "GBP", "dirham": "AED", "dirhams": "AED"}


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
        cur = "INR" if not cur_raw else (_CUR_WORDS.get(cur_raw) or _CUR[cur_raw])
        out.append(to_inr(v, cur, cfg))
    return out


_NUM = r"\d+(?:\.\d+)?"
_RANGE = re.compile(rf"(?:between\s+)?(?P<a>{_NUM})\s*(?:-|–|to|and)\s*(?P<b>{_NUM})\s*(?P<mult>{_MULT_RE})\b", re.I)
_RECURRING = re.compile(r"(?:per|a|/|every)\s*month\b.*?\bfor\s+(?P<n>\d+|" + "|".join(_NUM_WORDS) + r")\s+months?\b", re.I)
_UPTO = re.compile(r"\b(?:up ?to|max(?:imum)?|under|below|not more than|less than)\s*$", re.I)
_ATLEAST = re.compile(r"\b(?:at least|min(?:imum)?|above|over|more than)\s*$", re.I)
_CUR_PREFIX = re.compile(r"(?:₹|rs\.?|inr|\$|usd|€|eur|£|gbp|aed|sgd|aud)\s*$", re.I)


def parse_budget(text: str, cfg: FrozenConfig | None = None) -> tuple[float | None, float | None] | None:
    """(min_inr, max_inr) per rubric.yaml budget_resolution; None if no amount (or a recurring amount without
    a number of months)."""
    if m := _RANGE.search(text):
        if m.group(0).lower().startswith("between") or not re.match(r"\s*and\b", text[m.end("a"):], re.I):
            mult = _MULT[m.group("mult").lower()]
            prefix = text[:m.start()].lower().rstrip()
            cur = next((_CUR[c] for c in ("$", "usd", "€", "eur", "£", "gbp", "aed", "sgd", "aud") if prefix.endswith(c)), "INR")
            return to_inr(float(m.group("a")) * mult, cur, cfg), to_inr(float(m.group("b")) * mult, cur, cfg)
    matches = [m for m in _AMOUNT.finditer(text) if parse_amounts(m.group(0), cfg)]
    if not matches:
        return None
    amounts = [parse_amounts(m.group(0), cfg)[0] for m in matches]
    if re.search(r"(?:per|a|/|every)\s*month\b", text, re.I):
        r = _RECURRING.search(text)
        if not r:
            return None
        n = int(_NUM_WORDS.get(r.group("n").lower(), r.group("n")))
        total = amounts[0] * n
        return total, total
    if len(amounts) >= 2:
        return min(amounts[:2]), max(amounts[:2])
    a, m = amounts[0], matches[0]
    before = _CUR_PREFIX.sub("", text[:m.start("num")]).rstrip()
    after = text[m.end("num"):m.end("num") + 12]
    tail = text[m.end():m.end() + 14]
    if _UPTO.search(before) or re.match(r"\s*(?:max(?:imum)?|at most|tops)\b", tail, re.I):
        return None, a
    if (_ATLEAST.search(before) or re.match(rf"\s*(?:{_MULT_RE})?\s*\+", after, re.I)
            or re.match(r"\s*(?:minimum|at least|or more)\b", tail, re.I)):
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
