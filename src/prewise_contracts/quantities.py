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
_NEG_BEFORE = re.compile(r"\b(?:not|no|isn't|is not|nothing|never)\s+(?:that\s+|very\s+|so\s+)?$", re.I)
_NEG_AFTER = re.compile(r"\s*(?:nahi|nahin|nhi|nai)\b", re.I)


def _asap(t: str) -> bool:
    """An urgency cue that is not negated ("not urgent", "jaldi nahi hai")."""
    return any(not _NEG_BEFORE.search(t[:m.start()]) and not _NEG_AFTER.match(t[m.end():]) for m in _ASAP.finditer(t))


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


def bucket_for_interval(days_min: int, days_max: int | None) -> TimelineBucket:
    """Bucket of a stated interval (rubric timeline_resolution, labels-1.6.0, owner decision H4): the interval keeps
    both ends; it is urgent only if all of it is urgent (<= 45 days), distant only if all of it is distant (> 100
    days), and otherwise one_to_three_months. A single date (days_max None or equal) keeps bucket_for_days."""
    lo, hi = bucket_for_days(days_min), bucket_for_days(days_max if days_max is not None else days_min)
    if lo is hi:
        return lo
    urgent = {TimelineBucket.IMMEDIATE, TimelineBucket.WITHIN_MONTH}
    if lo in urgent and hi in urgent:
        return TimelineBucket.WITHIN_MONTH
    return TimelineBucket.ONE_TO_THREE_MONTHS


# Genuine uncertainty about a timeline (owner decision H2): the value is kept and marked hedged, and it sets no
# timeline signal. A preference qualifier ("ideally", "if possible", "hopefully", "preferably") states a target and
# is not a hedge.
HEDGE = re.compile(r"\b(?:maybe|may\s+be|perhaps|possibly|probably|might|not\s+sure|unsure|tentative(?:ly)?|"
                   r"shayad|shaayad|shaid|ho\s+sakta|ho\s+sakti|kadachit|hoyto|hoi\s+shake|hoy\s+shake|irukalam)\b", re.I)


def is_hedged(text: str) -> bool:
    return bool(HEDGE.search(text))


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
_NUM_WORDS = {"a couple of": 2, "couple of": 2, "a few": 3, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3,
              "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_NUM_ALT = r"\d+(?:\.\d+)?|" + "|".join(sorted(_NUM_WORDS, key=len, reverse=True))
_PART = r"(?:(?P<part>by the end of|the end of|end of|middle of|early|mid|end)(?:\s+|\s*-\s*))?"


def _month_point(year: int, month: int, part: str | None) -> date:
    p = (part or "").replace("by the ", "").replace("the ", "")
    if p == "early":
        return date(year, month, 10)
    if p in ("mid", "middle of"):
        return date(year, month, 15)
    return end_of_month(date(year, month, 1))


_UNIT = {"din": "day", "dino": "day", "divas": "day", "hafte": "week", "hafton": "week", "hafta": "week",
         "aathavde": "week", "mahine": "month", "mahina": "month", "mahino": "month", "mahinyat": "month"}
# "after Holi", "Diwali ke baad", "Gudi Padwa nantar": a start constraint, not a deadline (labels-1.4.0)
_AFTER_BEFORE = r"\b(?:after|post)\s+(?:the\s+)?"
_AFTER_AFTER = r"\s+(?:ke\s+baad|ke\s+bad|ke\s+baad\s+hi|nantar|naantar|pore|er\s+pore|pachhi|pachi)\b"


def _after(t: str, name: str) -> bool:
    return bool(re.search(_AFTER_BEFORE + re.escape(name) + r"\b", t) or re.search(r"\b" + re.escape(name) + _AFTER_AFTER, t))


def _start_after(d: date, stated_on: date) -> date | None:
    """A date the work starts after is a lower bound on the deadline: it supports `later` when far, and says
    nothing about the deadline when near."""
    return d if bucket_for_days((d - stated_on).days) is TimelineBucket.LATER else None


_RANGE_UNIT = re.compile(r"(?:\b(?:in|within)\s+|(?<![\w.,/-]))(" + _NUM_ALT + r")\s*(?:-|to|–)\s*(\d+)\s+(day|week|month)s?\b"
                         r"(?!\s+(?:ago|back|old))")


def _plus(stated_on: date, k: float, unit: str) -> date:
    if unit == "day":
        return stated_on + timedelta(days=round(k))
    if unit == "week":
        return stated_on + timedelta(days=round(7 * k))
    if unit == "fortnight":
        return stated_on + timedelta(days=round(14 * k))
    whole = int(k)                                # fractional months: whole months, then 30 days per month
    return add_months(stated_on, whole) + timedelta(days=round(30 * (k - whole)))


def resolve_interval(text: str, stated_on: date) -> tuple[date, date] | None:
    """Both ends of a stated numeric interval ("1-3 months", "in 2 to 3 weeks"), or None when the text states no
    interval. The earliest end is what resolve_relative returns (labels-1.6.0 keeps both, owner decision H4)."""
    t = text.lower().strip()
    if _asap(t):
        return None
    if m := _RANGE_UNIT.search(t):
        a, b = float(_NUM_WORDS.get(m.group(1), m.group(1))), float(m.group(2))
        if b > a:
            return _plus(stated_on, a, m.group(3)), _plus(stated_on, b, m.group(3))
    return None


def resolve_relative(text: str, stated_on: date) -> date | None:
    """Resolve the frozen relative expressions (rubric.yaml timeline_resolution). Returns None when no rule
    applies; the labeller then resolves an explicit calendar date directly."""
    t = text.lower().strip()
    if _asap(t):
        return stated_on
    if m := re.search(r"(?:\b(?:in|within)\s+|(?<![\w.,/-]))(" + _NUM_ALT + r")\s*(?:-|to|–)\s*\d+\s+(day|week|month)s?\b(?!\s+(?:ago|back|old))", t):
        n, unit = m.group(1), m.group(2)          # a range resolves to its earliest end
    elif m := re.search(r"\b(?:in|within|next|over the next)\s+(?:about\s+|around\s+|roughly\s+|approx\.?\s+)?("
                        + _NUM_ALT + r")\s+(day|week|fortnight|month)s?\b", t):
        n, unit = m.group(1), m.group(2)
    elif m := re.search(r"\b(?:in|within)\s+(?:a\s+)?(fortnight)\b", t):
        n, unit = "1", "fortnight"
    elif m := re.search(r"\b(" + _NUM_ALT + r")\s+(din|dino|divas|hafte|hafton|hafta|aathavde|mahine|mahina|mahino|mahinyat|"
                        r"days?|weeks?|months?)\s+(?:mein|me|mai|mei|madhe|madhye|ke andar|ma|maa|e)\b", t):
        n, unit = m.group(1), _UNIT.get(m.group(2), m.group(2).rstrip("s"))
    else:
        n = unit = None
    if n is not None:
        k = float(_NUM_WORDS.get(n, n))
        if unit == "day":
            return stated_on + timedelta(days=round(k))
        if unit == "week":
            return stated_on + timedelta(days=round(7 * k))
        if unit == "fortnight":
            return stated_on + timedelta(days=round(14 * k))
        whole = int(k)                            # fractional months: whole months, then 30 days per month
        return add_months(stated_on, whole) + timedelta(days=round(30 * (k - whole)))
    if m := re.search(r"\b(?P<which>this|next)\s+week\b", t):
        end = stated_on + timedelta(days=6 - stated_on.weekday())   # a week resolves to its Sunday
        return end + timedelta(days=7) if m.group("which") == "next" else end
    if m := re.search(r"\b(?P<d>\d{1,2})/(?P<m>\d{1,2})(?:/(?P<y>\d{2}|\d{4}))?\b(?!\s*(?:days?|weeks?|months?)\b)", t):   # DD/MM[/YY]
        day, month = int(m.group("d")), int(m.group("m"))
        if 1 <= month <= 12 and 1 <= day <= calendar.monthrange(stated_on.year, month)[1]:
            if m.group("y"):
                y = int(m.group("y"))
                return date(y + 2000 if y < 100 else y, month, day)
            d = date(stated_on.year, month, day)
            return d if d >= stated_on else date(stated_on.year + 1, month, day)
    if re.search(r"\bmonth[\s-]?end\b", t):
        base = add_months(stated_on.replace(day=1), 1) if re.search(r"\bnext\s+month[\s-]?end\b", t) else stated_on
        return end_of_month(base)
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
    if m := re.search(r"\b" + _PART + r"(?P<which>this|next|the)\s+month\b", t):
        base = stated_on.replace(day=1)
        if m.group("which") == "next":
            base = add_months(base, 1)
        return _month_point(base.year, base.month, m.group("part"))
    for name in sorted(DATE_TABLE, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", t):
            return _start_after(DATE_TABLE[name], stated_on) if _after(t, name) else DATE_TABLE[name]
    for name in sorted(_MONTHS, key=len, reverse=True):
        if m := re.search(r"\b(?P<nxt>next\s+)?" + _PART + rf"{name}\b", t):
            if name == "may" and not re.search(r"\b(?:in|by|of|before|early|mid|till|until|end|next)[\s-]+may\b", t):
                continue                          # "may" as a verb
            month = _MONTHS[name]
            year = stated_on.year if month >= stated_on.month else stated_on.year + 1
            if m.group("nxt") and month == stated_on.month:
                year += 1                         # "next March" said in March: the following year
            d = _month_point(year, month, m.group("part"))
            return _start_after(d, stated_on) if _after(t, name) else d
    return None


def bucket_for_date(target: date, stated_on: date) -> TimelineBucket:
    return bucket_for_days((target - stated_on).days)


# ----------------------------------------------------------------------------- money
_MULT = {"k": 1_000, "thousand": 1_000, "l": 100_000, "lac": 100_000, "lakh": 100_000, "lakhs": 100_000,
         "lacs": 100_000, "cr": 10_000_000, "crore": 10_000_000, "crores": 10_000_000, "m": 1_000_000,
         "mn": 1_000_000, "million": 1_000_000, "हज़ार": 1_000, "हजार": 1_000, "लाख": 100_000,
         "करोड़": 10_000_000, "करोड": 10_000_000}
_CUR = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "$": "USD", "usd": "USD", "us$": "USD", "s$": "SGD",
        "a$": "AUD", "€": "EUR", "eur": "EUR",
        "£": "GBP", "gbp": "GBP", "aed": "AED", "dirham": "AED", "dirhams": "AED", "sgd": "SGD", "aud": "AUD"}
_MULT_RE = r"k|thousand|lakhs?|lacs?|l|crores?|cr|million|mn|m|हज़ार|हजार|लाख|करोड़|करोड"
_AMOUNT = re.compile(
    r"(?P<cur>₹|rs\.?|inr|us\$|s\$|a\$|\$|usd|€|eur|£|gbp|aed|sgd|aud)?\s*"
    r"(?P<num>\d+(?:[.,]\d+)*)\s*"
    rf"(?P<mult>{_MULT_RE})?(?!\w)\s*"
    r"(?P<cur2>inr|usd|eur|gbp|aed|dirhams?|sgd|aud|rupees?|dollars?|euros?|pounds?)?", re.I)
_CUR_WORDS = {"rupee": "INR", "rupees": "INR", "dollar": "USD", "dollars": "USD", "euro": "EUR", "euros": "EUR",
              "pound": "GBP", "pounds": "GBP", "dirham": "AED", "dirhams": "AED"}


def to_inr(amount: float, currency: str, cfg: FrozenConfig | None = None) -> float:
    cfg = cfg or load_config()
    return amount * cfg.business_profile["fx_to_inr"][currency]


def _bare(m: re.Match[str]) -> bool:
    return not m.group("mult") and not m.group("cur") and not m.group("cur2")


def _money_matches(text: str) -> list[re.Match[str]]:
    """Amount matches that are money: a bare number (no multiplier or currency) under 1,000, or followed by a
    counted noun, is a quantity."""
    out = []
    for m in _AMOUNT.finditer(text):
        try:
            v = float(m.group("num").replace(",", ""))
        except ValueError:
            continue
        if _bare(m) and (v < 1000 or _COUNT_NOUNS.match(text[m.end("num"):])):
            continue
        out.append(m)
    return out


def parse_amounts(text: str, cfg: FrozenConfig | None = None) -> list[float]:
    """All money amounts in the text, in INR, in order of appearance. A bare number under 1,000 with no
    multiplier or currency, or followed by a counted noun ("2000 products"), is ignored."""
    out: list[float] = []
    for m in _money_matches(text):
        num = m.group("num").replace(",", "")
        try:
            v = float(num)
        except ValueError:
            continue
        mult = (m.group("mult") or "").lower()
        cur_raw = (m.group("cur") or m.group("cur2") or "").lower()
        v *= _MULT.get(mult, 1)
        cur = "INR" if not cur_raw else (_CUR_WORDS.get(cur_raw) or _CUR[cur_raw])
        out.append(to_inr(v, cur, cfg))
    return out


_NUM = r"\d+(?:\.\d+)?"
_RANGE = re.compile(rf"(?:between\s+)?(?P<a>{_NUM})\s*(?:-|–|to|and)\s*(?P<b>{_NUM})\s*(?P<mult>{_MULT_RE})\b", re.I)
_RECURRING_CUE = re.compile(r"\s*(?:(?:per|a|an|every|/)\s*(?:month|mo)\b|monthly\b|p\.?m\.?(?!\w))", re.I)
_N_WORDS = "|".join(sorted(_NUM_WORDS, key=len, reverse=True))
_RECURRING_N = re.compile(r"\b(?:for|over|x|×)\s*(?P<n>\d+|" + _N_WORDS
                          + r")\s*(?P<u>months?|mos?|years?|yrs?)\b|\b(?:for|over)\s+(?:a|one)\s+(?P<y>year)\b", re.I)
# "20k x 6 months": a multiplication by a number of months directly after the amount is itself recurring
_TIMES_MONTHS = re.compile(r"\s*(?:x|×|\*)\s*(?:\d+|" + _N_WORDS + r")\s*(?:months?|mos?)\b", re.I)


def _months(r: re.Match[str]) -> int:
    if r.group("y"):
        return 12
    n = int(_NUM_WORDS.get(r.group("n").lower(), r.group("n")))
    return n * 12 if r.group("u").lower().startswith(("y", "yr")) else n
# a bare number followed by one of these counts things, not money ("2000 products")
_COUNT_NOUNS = re.compile(r"\s*(?:products?|items?|skus?|pages?|screens?|users?|customers?|clients?|orders?|"
                          r"employees?|staff|people|members?|students?|visitors?|downloads?|units?|followers?|"
                          r"stores?|outlets?|branches|locations?|sq\.?\s*ft|square|listings?|properties|rooms?|"
                          r"beds?|patients?|subscribers?|leads?|sessions?|hours?|days?|weeks?|months?|years?)\b", re.I)
_UPTO = re.compile(r"\b(?:up ?to|max(?:imum)?|under|below|not more than|less than|stretch(?: it)?(?: up)? to)\s*$", re.I)
# "up to" written after the amount (labels-1.4.0): Hindi/Urdu tak, Marathi paryant, Bengali porjonto,
# Gujarati sudhi, Telugu varaku, Tamil varai, in Latin or native script
_UPTO_AFTER = re.compile(r"\s*(?:max(?:imum)?|at most|tops|tak|takk|paryant|paryanta|porjonto|parjanta|porjontu|sudhi|varaku|"
                         r"varai|तक|पर्यंत|পর্যন্ত|સુધી)(?!\w)", re.I)
_ATLEAST_AFTER = re.compile(r"\s*(?:minimum|at least|or more|or above|and above|se (?:upar|zyada|jyada|adhik))\b", re.I)
_ATLEAST = re.compile(r"\b(?:at least|min(?:imum)?|above|over|more than)\s*$", re.I)
# a ceiling stated after the amount (labels-1.5.0): "60k hai, isse zyada nahi", "$1,000, that's all we have",
# "2 lakh, can't go higher". Searched in a short window after the amount, before any other amount.
_CEILING_AFTER = re.compile(r"^[^\d]{0,24}?(?:\b(?:isse|is ?se|usse|us ?se)\s+(?:zyada|jyada|adhik)\s+(?:nahi|nahin|nai)\b|"
                            r"\bthat'?s all\b|\bthat is all\b|\bno more\b|\b(?:can'?t|cannot|can not) go (?:any )?"
                            r"(?:higher|above|beyond|over|more)\b)", re.I)
_CUR_PREFIX = re.compile(r"(?:₹|rs\.?|inr|(?:us|s|a)?\$|usd|€|eur|£|gbp|aed|sgd|aud)\s*$", re.I)


def parse_budget(text: str, cfg: FrozenConfig | None = None) -> tuple[float | None, float | None] | None:
    """(min_inr, max_inr) per rubric.yaml budget_resolution; None if no amount (or a recurring amount without
    a number of months)."""
    if m := _RANGE.search(text):
        if m.group(0).lower().startswith("between") or not re.match(r"\s*and\b", text[m.end("a"):], re.I):
            mult = _MULT[m.group("mult").lower()]
            prefix = text[:m.start()].lower().rstrip()
            cur = next((_CUR[c] for c in ("us$", "s$", "a$", "$", "usd", "€", "eur", "£", "gbp", "aed", "sgd", "aud")
                        if prefix.endswith(c)), "INR")
            return to_inr(float(m.group("a")) * mult, cur, cfg), to_inr(float(m.group("b")) * mult, cur, cfg)
    matches = _money_matches(text)
    if not matches:
        return None
    amounts = [parse_amounts(m.group(0), cfg)[0] for m in matches]
    one_off: list[tuple[re.Match[str], float]] = []
    for m, a in zip(matches, amounts):          # a recurring cue must directly follow the amount
        after = text[m.end():]
        if (_RECURRING_CUE.match(after) or _RECURRING_CUE.match(text[m.end("num") + len(m.group("mult") or ""):])
                or _TIMES_MONTHS.match(after)):
            r = _RECURRING_N.search(text, m.end())
            if r:
                return a * _months(r), a * _months(r)
            continue                            # recurring without a duration: not a budget figure
        one_off.append((m, a))
    if not one_off:
        return None
    matches, amounts = [m for m, _ in one_off], [a for _, a in one_off]
    if len(amounts) >= 2:
        return min(amounts[:2]), max(amounts[:2])
    a, m = amounts[0], matches[0]
    before = _CUR_PREFIX.sub("", text[:m.start("num")]).rstrip()
    after = text[m.end("num"):m.end("num") + 12]
    tail = text[m.end():m.end() + 14]
    if _UPTO.search(before) or _UPTO_AFTER.match(tail) or _CEILING_AFTER.match(text[m.end():m.end() + 48]):
        return None, a
    if (_ATLEAST.search(before) or re.match(rf"\s*(?:{_MULT_RE})?\s*\+", after, re.I)
            or _ATLEAST_AFTER.match(tail)):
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
