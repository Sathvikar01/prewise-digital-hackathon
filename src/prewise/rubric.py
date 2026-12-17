"""The frozen rubric as code: derived signals, the tier rule and clarification eligibility.

Derived signals (`config/rubric.yaml` kind: derived) are a deterministic function of the agent's readings; judgement
signals come from the agent. The verifier uses the tier rule only to check that the agent's score is consistent with
its own readings and judgements (cross-field consistency); it never substitutes a score."""
from __future__ import annotations

from typing import Any

from prewise_contracts.config import FrozenConfig
from prewise_contracts.quantities import budget_band

CRITICAL = ("need", "budget", "timeline", "decision_maker")
RANK = {"cold": 0, "warm": 1, "hot": 2}
BUCKET_SIGNAL = {"immediate": "timeline_urgent", "within_month": "timeline_urgent",
                 "one_to_three_months": "timeline_medium", "later": "timeline_distant"}


def signals(readings: dict[str, dict[str, Any]], judgement: dict[str, Any], contactable: bool,
            cfg: FrozenConfig) -> set[str]:
    s: set[str] = set()
    nd = judgement.get("need_detail") or "none"
    need = readings.get("need") or {}
    in_scope = need.get("status") == "stated" and (need.get("value") or {}).get("service_category") not in (
        None, "out_of_scope", "unclear")
    if in_scope and nd == "specific":
        s.add("need_specific")
    elif in_scope and nd == "vague":
        s.add("need_vague")
    b = readings.get("budget") or {}
    if b.get("status") == "negated":
        s.add("budget_below")
    elif b.get("status") == "stated":
        v = b.get("value") or {}
        band = budget_band(v.get("min_inr"), v.get("max_inr"), bool(v.get("approved_without_amount")), cfg=cfg)
        if band:
            s.add("budget_" + band)
    t = readings.get("timeline") or {}
    if t.get("status") == "stated":
        v = t.get("value") or {}
        if not v.get("hedged") and v.get("bucket") in BUCKET_SIGNAL:
            s.add(BUCKET_SIGNAL[v["bucket"]])
    d = readings.get("decision_maker") or {}
    if d.get("status") == "stated":
        s.add("authority")
    elif d.get("status") == "negated":
        s.add("authority_none")
    if judgement.get("meeting_intent"):
        s.add("meeting_intent")
    if judgement.get("exploring"):
        s.add("exploring")
    if (readings.get("company") or {}).get("status") == "stated":
        s.add("company_identified")
    if contactable:
        s.add("contactable")
    return s


def tier(sig: set[str], disqualifier: str | None) -> str:
    if disqualifier:
        return "cold"
    if ({"need_specific", "budget_fit", "timeline_urgent"} <= sig and sig & {"authority", "meeting_intent"}
            and not ({"budget_below", "timeline_distant", "authority_none", "exploring"} & sig)):
        return "hot"
    if (not ({"need_specific", "need_vague"} & sig) or "budget_below" in sig or "exploring" in sig
            or ("timeline_distant" in sig and "budget_fit" not in sig)):
        return "cold"
    return "warm"


_FAVOURABLE = {"need": {"status": "stated", "value": {"service_category": "website"}},
               "budget": {"status": "stated", "value": {"min_inr": 10 ** 7, "max_inr": 10 ** 7}},
               "timeline": {"status": "stated", "value": {"bucket": "immediate"}},
               "decision_maker": {"status": "stated", "value": {"role": "sole"}}}


def open_fields(readings: dict[str, dict[str, Any]], judgement: dict[str, Any], contactable: bool,
                cfg: FrozenConfig) -> list[str]:
    """policy.clarification_rule: the critical fields that are unknown (plus need when not specific), but only if
    setting all of them to their most favourable values at once would raise the tier; [] otherwise."""
    if judgement.get("disqualifier"):
        return []
    open_ = [f for f in CRITICAL if (readings.get(f) or {}).get("status", "unknown") == "unknown"
             or (f == "need" and judgement.get("need_detail") != "specific")]
    if not open_:
        return []
    best = dict(readings)
    jb = dict(judgement)
    for f in open_:
        if f == "need" and (readings.get("need") or {}).get("status") == "stated" and \
                (readings["need"].get("value") or {}).get("service_category") not in ("out_of_scope", "unclear", None):
            best[f] = readings["need"]
        else:
            best[f] = _FAVOURABLE[f]
    if "need" in open_:
        jb["need_detail"] = "specific"
    now = tier(signals(readings, judgement, contactable, cfg), None)
    fav = tier(signals(best, jb, contactable, cfg), None)
    return open_ if RANK[fav] > RANK[now] else []
