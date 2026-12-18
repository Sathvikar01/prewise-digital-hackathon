"""The agent's Decision: JSON schema (native structured output for the submit/validate tools) and typed model."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SERVICE = ["website", "ecommerce", "mobile_app", "custom_software", "ai_automation", "ui_ux_design",
           "out_of_scope", "unclear"]
DISQ = ["spam_or_scam", "job_seeker", "vendor_pitch", "academic", "competitor_fishing", "out_of_scope_service"]
ACTIONS = ["ask_clarification", "offer_booking", "confirm_booking", "send_follow_up", "send_nurture", "park",
           "handover", "wait"]
ASKABLE = ["need", "budget", "timeline", "decision_maker", "contact", "company"]


def _n(t: str | list[str], **kw: Any) -> dict[str, Any]:
    types = [t] if isinstance(t, str) else list(t)
    return {"type": types + ["null"], **kw}


SPANS = {"type": "array", "items": {"type": "string"}, "description": "Span ids (e.g. m2.s1, m1.f.budget)"}
QUOTE = _n("string", description="Optional exact substring of the cited span that carries the value (narrows evidence)")


def _reading(extra: dict[str, Any], statuses: list[str]) -> dict[str, Any]:
    props = {"status": {"type": "string", "enum": statuses}, **extra, "spans": SPANS, "quote": QUOTE}
    return {"type": "object", "additionalProperties": False, "properties": props, "required": list(props)}


READINGS = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "need": _reading({"service_category": _n("string", enum=SERVICE + [None])}, ["stated", "unknown"]),
        "budget": _reading({"min_inr": _n("number"), "max_inr": _n("number"),
                            "approved_without_amount": {"type": "boolean"}}, ["stated", "negated", "unknown"]),
        "timeline": _reading({"bucket": _n("string", enum=["immediate", "within_month", "one_to_three_months",
                                                          "later", None]),
                              "days": _n("integer"), "days_max": _n("integer"), "hedged": {"type": "boolean"}},
                             ["stated", "negated", "unknown"]),
        "decision_maker": _reading({"role": _n("string", enum=["sole", "shared", None])},
                                   ["stated", "negated", "unknown"]),
        "company": _reading({"name": _n("string")}, ["stated", "unknown"]),
        "location": _reading({"city": _n("string"), "country": _n("string"), "in_service_region": _n("boolean")},
                             ["stated", "unknown"]),
    },
    "required": ["need", "budget", "timeline", "decision_maker", "company", "location"],
}
JUDGEMENT = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "need_detail": {"type": "string", "enum": ["specific", "vague", "none"]}, "need_detail_spans": SPANS,
        "meeting_intent": {"type": "boolean"}, "meeting_intent_spans": SPANS,
        "exploring": {"type": "boolean"}, "exploring_spans": SPANS,
        "disqualifier": _n("string", enum=DISQ + [None]), "disqualifier_spans": SPANS,
    },
    "required": ["need_detail", "need_detail_spans", "meeting_intent", "meeting_intent_spans", "exploring",
                 "exploring_spans", "disqualifier", "disqualifier_spans"],
}
ACTION = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "type": {"type": "string", "enum": ACTIONS},
        "fields": {"type": "array", "items": {"type": "string", "enum": ASKABLE},
                   "description": "ask_clarification only: 1-2 open fields to ask"},
        "slot_choice": _n("integer", description="confirm_booking only: 1-based index into the last slots offered"),
        "fact_ids": {"type": "array", "items": {"type": "string"}, "description": "0-2 fact-sheet ids to append"},
    },
    "required": ["type", "fields", "slot_choice", "fact_ids"],
}
ENQUIRY = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "ref": {"type": "string", "description": "An existing enquiry id of this contact, or 'new' (or 'new2', ...) to open one"},
        "spans": SPANS,
        "readings": READINGS,
        "judgement": JUDGEMENT,
        "score": {"type": "string", "enum": ["hot", "warm", "cold"]},
        "probabilities": {"type": "object", "additionalProperties": False,
                          "properties": {"hot": {"type": "number"}, "warm": {"type": "number"}, "cold": {"type": "number"}},
                          "required": ["hot", "warm", "cold"]},
        "reason": {"type": "string", "description": "<= 300 chars: the signals that decide the score"},
        "action": ACTION,
    },
    "required": ["ref", "spans", "readings", "judgement", "score", "probabilities", "reason", "action"],
}
DECISION_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "screening": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "opt_out": {"type": "object", "additionalProperties": False,
                            "properties": {"flag": {"type": "boolean"}, "spans": SPANS}, "required": ["flag", "spans"]},
                "sensitive": {"type": "object", "additionalProperties": False,
                              "properties": {"category": {"type": "string", "enum": ["none", "complaint", "legal_threat",
                                                                                    "abuse", "human_request"]},
                                             "spans": SPANS}, "required": ["category", "spans"]},
                "manipulation": {"type": "object", "additionalProperties": False,
                                 "properties": {"flag": {"type": "boolean"}, "spans": SPANS},
                                 "required": ["flag", "spans"]},
            },
            "required": ["opt_out", "sensitive", "manipulation"],
        },
        "not_own_identifiers": {"type": "array", "items": {"type": "string"},
                                "description": "Typed identifiers listed in the context that are NOT the lead's own"},
        "enquiries": {"type": "array", "items": ENQUIRY},
        "note_for_human": {"type": "string"},
    },
    "required": ["screening", "not_own_identifiers", "enquiries", "note_for_human"],
}


class _D(BaseModel):
    model_config = ConfigDict(extra="ignore")


class RNeed(_D):
    status: Literal["stated", "unknown"]
    service_category: str | None = None
    spans: list[str] = Field(default_factory=list)
    quote: str | None = None


class RBudget(_D):
    status: Literal["stated", "negated", "unknown"]
    min_inr: float | None = None
    max_inr: float | None = None
    approved_without_amount: bool = False
    spans: list[str] = Field(default_factory=list)
    quote: str | None = None


class RTimeline(_D):
    status: Literal["stated", "negated", "unknown"]
    bucket: str | None = None
    days: int | None = None
    days_max: int | None = None
    hedged: bool = False
    spans: list[str] = Field(default_factory=list)
    quote: str | None = None


class RDecision(_D):
    status: Literal["stated", "negated", "unknown"]
    role: str | None = None
    spans: list[str] = Field(default_factory=list)
    quote: str | None = None


class RCompany(_D):
    status: Literal["stated", "unknown"]
    name: str | None = None
    spans: list[str] = Field(default_factory=list)
    quote: str | None = None


class RLocation(_D):
    status: Literal["stated", "unknown"]
    city: str | None = None
    country: str | None = None
    in_service_region: bool | None = None
    spans: list[str] = Field(default_factory=list)
    quote: str | None = None


class Readings(_D):
    need: RNeed
    budget: RBudget
    timeline: RTimeline
    decision_maker: RDecision
    company: RCompany
    location: RLocation


class Judgement(_D):
    need_detail: Literal["specific", "vague", "none"] = "none"
    need_detail_spans: list[str] = Field(default_factory=list)
    meeting_intent: bool = False
    meeting_intent_spans: list[str] = Field(default_factory=list)
    exploring: bool = False
    exploring_spans: list[str] = Field(default_factory=list)
    disqualifier: str | None = None
    disqualifier_spans: list[str] = Field(default_factory=list)


class Action(_D):
    type: Literal["ask_clarification", "offer_booking", "confirm_booking", "send_follow_up", "send_nurture", "park",
                  "handover", "wait"]
    fields: list[str] = Field(default_factory=list)
    slot_choice: int | None = None
    fact_ids: list[str] = Field(default_factory=list)


class Probs(_D):
    hot: float = Field(ge=0, le=1)
    warm: float = Field(ge=0, le=1)
    cold: float = Field(ge=0, le=1)


class EnquiryDecision(_D):
    ref: str
    spans: list[str] = Field(default_factory=list)
    readings: Readings
    judgement: Judgement
    score: Literal["hot", "warm", "cold"]
    probabilities: Probs
    reason: str = ""
    action: Action


class Flag(_D):
    flag: bool = False
    spans: list[str] = Field(default_factory=list)


class Sensitive(_D):
    category: Literal["none", "complaint", "legal_threat", "abuse", "human_request"] = "none"
    spans: list[str] = Field(default_factory=list)


class Screening(_D):
    opt_out: Flag
    sensitive: Sensitive
    manipulation: Flag


class Decision(_D):
    screening: Screening
    not_own_identifiers: list[str] = Field(default_factory=list)
    enquiries: list[EnquiryDecision] = Field(default_factory=list)
    note_for_human: str = ""


def reading_dicts(r: Readings) -> dict[str, dict[str, Any]]:
    """Readings in the snapshot's value-model shape (prewise_contracts.case.FIELD_VALUE_MODELS)."""
    out: dict[str, dict[str, Any]] = {}
    n = r.need
    out["need"] = {"status": n.status, "value": {"service_category": n.service_category} if n.status == "stated" else None}
    b = r.budget
    out["budget"] = {"status": b.status, "value": ({"min_inr": b.min_inr, "max_inr": b.max_inr,
                                                    "approved_without_amount": b.approved_without_amount}
                                                   if b.status == "stated" else None)}
    t = r.timeline
    out["timeline"] = {"status": t.status, "value": ({"bucket": t.bucket, "days": t.days, "days_max": t.days_max,
                                                      "hedged": t.hedged} if t.status == "stated" else None)}
    d = r.decision_maker
    out["decision_maker"] = {"status": d.status, "value": {"role": d.role} if d.status == "stated" else None}
    c = r.company
    out["company"] = {"status": c.status, "value": {"name": c.name} if c.status == "stated" else None}
    lo = r.location
    out["location"] = {"status": lo.status, "value": ({"city": lo.city, "country": lo.country,
                                                       "in_service_region": lo.in_service_region}
                                                      if lo.status == "stated" else None)}
    return out
