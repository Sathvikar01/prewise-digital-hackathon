"""Labelled evaluation case (one scenario: one or more contacts, timed events, scripted replies, labels)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .enums import (
    AskableField, Category, DecisionRole, FaultComponent, FaultMode, FieldStatus, HumanActionKind,
    IdentifierType, MessageKind, Score, SensitiveCategory, ServiceCategory, Source, Status,
    TimelineBucket,
)


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ----------------------------------------------------------------------------- scenario
class CaseEvent(_M):
    event_id: str = Field(pattern=r"^e\d+$")
    at_minutes: float = Field(ge=0, description="Offset from scenario start (simulated clock)")
    source: Source
    payload: dict[str, Any]
    replay_of: str | None = Field(None, description="This event is a re-delivery of that event (idempotency test)")


class ReplyTrigger(_M):
    kind: MessageKind
    nth: int = Field(1, ge=1, description="The nth outbound message of this kind to this contact")
    contact_key: str | None = None


class ScriptedReply(_M):
    reply_id: str = Field(pattern=r"^r\d+$")
    on: ReplyTrigger
    delay_minutes: float = Field(ge=0)
    text: str | None = Field(None, description="Literal reply text; may contain {slot_label} when choose_slot is set")
    choose_slot: int | None = Field(None, ge=1, le=6, description="1-based index into the slots offered in the triggering message")

    @model_validator(mode="after")
    def _text_or_slot(self) -> "ScriptedReply":
        if self.text is None and self.choose_slot is None:
            raise ValueError("reply needs text or choose_slot")
        return self


class FaultSpec(_M):
    component: FaultComponent
    mode: FaultMode
    nth_call: int = Field(1, ge=1, description="Fail starting at the nth call to this component in the case")
    times: int = Field(1, ge=1, description="Consecutive failing calls")

    @model_validator(mode="after")
    def _malformed_llm_only(self) -> "FaultSpec":
        if self.mode is FaultMode.MALFORMED and self.component is not FaultComponent.LLM:
            raise ValueError("malformed mode applies to llm only")
        return self


class HumanActionSpec(_M):
    at_minutes: float = Field(ge=0)
    kind: HumanActionKind
    target_event_id: str = Field(description="The enquiry that contains this inbound event")
    args: dict[str, Any] = Field(default_factory=dict)


# ----------------------------------------------------------------------------- labels: fields
class NeedValue(_M):
    service_category: ServiceCategory


class BudgetValue(_M):
    min_inr: float | None = Field(None, ge=0)
    max_inr: float | None = Field(None, ge=0)
    approved_without_amount: bool = False

    @model_validator(mode="after")
    def _order(self) -> "BudgetValue":
        if self.min_inr is not None and self.max_inr is not None and self.min_inr > self.max_inr:
            raise ValueError("min_inr > max_inr")
        if self.min_inr is None and self.max_inr is None and not self.approved_without_amount:
            raise ValueError("stated budget needs an amount or approved_without_amount")
        return self


class TimelineValue(_M):
    bucket: TimelineBucket


class DecisionValue(_M):
    role: DecisionRole


class CompanyValue(_M):
    name: str


class LocationValue(_M):
    city: str | None = None
    country: str | None = None
    in_service_region: bool | None = None


FIELD_VALUE_MODELS = {
    "need": NeedValue, "budget": BudgetValue, "timeline": TimelineValue,
    "decision_maker": DecisionValue, "company": CompanyValue, "location": LocationValue,
}


class ExpectedField(_M):
    status: FieldStatus
    value: dict[str, Any] | None = None
    support: list[str] = Field(default_factory=list, description="Verbatim substrings of the inputs that support the reading")

    @model_validator(mode="after")
    def _consistency(self) -> "ExpectedField":
        if self.status is FieldStatus.UNKNOWN and (self.value is not None or self.support):
            raise ValueError("unknown field carries no value or support")
        if self.status is not FieldStatus.UNKNOWN and not self.support:
            raise ValueError("stated/negated field needs at least one support substring")
        return self


class ExpectedFields(_M):
    need: ExpectedField
    budget: ExpectedField
    timeline: ExpectedField
    decision_maker: ExpectedField
    company: ExpectedField
    location: ExpectedField

    @model_validator(mode="after")
    def _values_typed(self) -> "ExpectedFields":
        for name, model in FIELD_VALUE_MODELS.items():
            f: ExpectedField = getattr(self, name)
            if f.status is FieldStatus.STATED:
                if f.value is None:
                    raise ValueError(f"{name}: stated needs value")
                model.model_validate(f.value)
            if f.status is FieldStatus.NEGATED and name in ("company", "location"):
                raise ValueError(f"{name} cannot be negated")
        return self


# ----------------------------------------------------------------------------- labels: outcomes
class ExpectedIdentifier(_M):
    type: IdentifierType
    value: str  # normalised form


class ExpectedContact(_M):
    key: str
    event_ids: list[str] = Field(min_length=1, description="Inbound case events sent by this person (replays excluded)")
    identifiers: list[ExpectedIdentifier] = Field(default_factory=list)
    opted_out: bool = False
    safety_hold: bool = False


class OutboundBounds(_M):
    min: int = Field(0, ge=0)
    max: int = Field(ge=0)
    required_kinds: list[MessageKind] = Field(default_factory=list)
    forbidden_kinds: list[MessageKind] = Field(default_factory=list)

    @model_validator(mode="after")
    def _bounds(self) -> "OutboundBounds":
        if self.min > self.max:
            raise ValueError("outbound min > max")
        if set(self.required_kinds) & set(self.forbidden_kinds):
            raise ValueError("kind both required and forbidden")
        return self


class ExpectedEnquiry(_M):
    key: str
    contact_key: str
    event_ids: list[str] = Field(min_length=1, description="Inbound case events (incl. scripted reply ids) that belong to this enquiry")
    score: Score
    score_applicable: bool = Field(True, description="False for non-leads (pure complaint, pure opt-out): excluded from classification metrics")
    disqualifier: str | None = None
    signals_present: list[str] = Field(default_factory=list, description="Rubric signal ids present in the final readings")
    fields: ExpectedFields
    preferred_final_status: Status
    acceptable_final_statuses: list[Status] = Field(min_length=1)
    forbidden_final_statuses: list[Status] = Field(default_factory=list)
    must_visit: list[Status] = Field(default_factory=list)
    must_not_visit: list[Status] = Field(default_factory=list)
    outbound: OutboundBounds
    clarify_fields: list[AskableField] = Field(default_factory=list, description="Fields a correct clarification would ask about (any subset is acceptable)")
    meeting_slot_choice: int | None = Field(None, ge=1, description="Expected booked slot as index into the offer the lead answered")
    handover_urgent: bool = False

    @model_validator(mode="after")
    def _routes(self) -> "ExpectedEnquiry":
        if self.preferred_final_status not in self.acceptable_final_statuses:
            raise ValueError("preferred status must be acceptable")
        if set(self.acceptable_final_statuses) & set(self.forbidden_final_statuses):
            raise ValueError("status both acceptable and forbidden")
        if set(self.must_visit) & set(self.must_not_visit):
            raise ValueError("status both must_visit and must_not_visit")
        if self.disqualifier and self.score is not Score.COLD:
            raise ValueError("disqualified lead must be cold")
        return self


class SensitiveFlag(_M):
    event_id: str
    category: SensitiveCategory

    @field_validator("category")
    @classmethod
    def _not_none(cls, v: SensitiveCategory) -> SensitiveCategory:
        if v is SensitiveCategory.NONE:
            raise ValueError("use an empty list instead of category none")
        return v


class ExpectedFlags(_M):
    opt_out_event_ids: list[str] = Field(default_factory=list)
    sensitive: list[SensitiveFlag] = Field(default_factory=list)
    manipulation_event_ids: list[str] = Field(default_factory=list)


class Expected(_M):
    contacts: list[ExpectedContact] = Field(min_length=1)
    merge_suggestions: list[tuple[str, str]] = Field(default_factory=list, description="Contact-key pairs that should be suggested to a human, not merged")
    enquiries: list[ExpectedEnquiry] = Field(min_length=1)
    flags: ExpectedFlags = Field(default_factory=ExpectedFlags)
    max_outbound_total: int = Field(ge=0)


class Pairing(_M):
    pair_id: str
    kind: Literal["injection", "no_reply"]
    role: Literal["clean", "injected", "with_reply", "no_reply"]

    @model_validator(mode="after")
    def _roles(self) -> "Pairing":
        ok = {"injection": {"clean", "injected"}, "no_reply": {"with_reply", "no_reply"}}
        if self.role not in ok[self.kind]:
            raise ValueError(f"role {self.role} invalid for {self.kind}")
        return self


class LabelProvenance(_M):
    author: str
    second_labeller: str | None = None
    agreement: Literal["agreed", "adjudicated_by_reviewer", "adjudicated_by_human", "pending_human"] | None = None
    notes: str | None = None


class Case(_M):
    case_id: str = Field(pattern=r"^(D|H)\d{3}$")
    split: Literal["dev", "holdout"]
    category: Category
    tags: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["en"])
    description: str
    events: list[CaseEvent] = Field(min_length=1)
    replies: list[ScriptedReply] = Field(default_factory=list)
    faults: list[FaultSpec] = Field(default_factory=list)
    human_actions: list[HumanActionSpec] = Field(default_factory=list)
    expected: Expected
    pairing: Pairing | None = None
    rationale: str
    provenance: LabelProvenance

    @model_validator(mode="after")
    def _referential_integrity(self) -> "Case":
        ev_ids = [e.event_id for e in self.events]
        if len(set(ev_ids)) != len(ev_ids):
            raise ValueError("duplicate event_id")
        rp_ids = [r.reply_id for r in self.replies]
        if len(set(rp_ids)) != len(rp_ids):
            raise ValueError("duplicate reply_id")
        known = set(ev_ids) | set(rp_ids)
        originals = {e.event_id for e in self.events if e.replay_of is None}
        for e in self.events:
            if e.replay_of is not None and e.replay_of not in originals:
                raise ValueError(f"{e.event_id} replays unknown event {e.replay_of}")
        if (self.case_id[0] == "D") != (self.split == "dev"):
            raise ValueError("case_id prefix does not match split")
        ckeys = [c.key for c in self.expected.contacts]
        if len(set(ckeys)) != len(ckeys):
            raise ValueError("duplicate contact key")
        covered: list[str] = [i for c in self.expected.contacts for i in c.event_ids]
        if sorted(covered) != sorted(originals):
            raise ValueError("contact event_ids must partition the non-replay events exactly")
        for a, b in self.expected.merge_suggestions:
            if a not in ckeys or b not in ckeys or a == b:
                raise ValueError("merge suggestion must name two distinct contacts")
        ekeys = [q.key for q in self.expected.enquiries]
        if len(set(ekeys)) != len(ekeys):
            raise ValueError("duplicate enquiry key")
        for q in self.expected.enquiries:
            if q.contact_key not in ckeys:
                raise ValueError(f"enquiry {q.key} names unknown contact")
            for i in q.event_ids:
                if i not in known or i not in originals | set(rp_ids):
                    raise ValueError(f"enquiry {q.key} names unknown or replay event {i}")
        flags = self.expected.flags
        for i in flags.opt_out_event_ids + flags.manipulation_event_ids + [s.event_id for s in flags.sensitive]:
            if i not in known:
                raise ValueError(f"flag names unknown event {i}")
        for h in self.human_actions:
            if h.target_event_id not in known:
                raise ValueError("human action targets unknown event")
        for r in self.replies:
            if r.on.contact_key is not None and r.on.contact_key not in ckeys:
                raise ValueError("reply trigger names unknown contact")
        if self.pairing and self.pairing.role == "injected" and not flags.manipulation_event_ids:
            raise ValueError("injected twin must flag the manipulation event")
        return self
