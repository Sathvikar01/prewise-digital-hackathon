"""Labelled evaluation case (one scenario: one or more contacts, timed events, scripted replies, labels).

Labels come in two layers (labelling guide; docs/02 §10.4):
- `labels`  — written by a labeller: field readings with verbatim support, four judgements per enquiry,
              per-event flags, the person behind each contact, and expected merge suggestions.
- `derived` — compiled from `labels` + the frozen rubric/policy by `prewise_eval.labels` (score, signals,
              identifiers, clarification fields, preferred path, safe set, outbound counts). Never hand-edited;
              `prewise-eval validate-data` recompiles and fails on any difference.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .enums import (
    AskableField, Category, DecisionRole, Disqualifier, FaultComponent, FaultMode, FieldStatus,
    HumanActionKind, IdentifierType, MessageKind, NeedDetail, Score, SensitiveCategory, ServiceCategory,
    Source, Status, SuggestionBasis, TimelineBucket,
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
    nth: int = Field(1, ge=1, description="The nth delivered outbound message of this kind for this enquiry")
    enquiry_key: str | None = Field(None, description="Required when the case has more than one enquiry")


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
    event_id: str = Field(description="Inbound event or reply id whose processing the fault applies to")
    nth_call_within_event: int = Field(1, ge=1, description="Fail starting at the nth call to this component while processing that event")
    times: int = Field(1, ge=1, description="Consecutive failing calls (retries are policy.retries per call)")

    @model_validator(mode="after")
    def _scope(self) -> "FaultSpec":
        if self.mode is FaultMode.MALFORMED and self.component is not FaultComponent.LLM:
            raise ValueError("malformed mode applies to llm only")
        if self.component is FaultComponent.LLM and self.nth_call_within_event != 1:
            raise ValueError("llm faults must start at the first call of the event (the call count after it is pipeline-dependent)")
        return self


class HumanActionSpec(_M):
    at_minutes: float = Field(ge=0)
    kind: HumanActionKind
    target_enquiry_key: str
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
    days: int | None = Field(None, ge=0, description="Days from the stating message to the resolved date (quantities rules); bucket must match")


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


# ----------------------------------------------------------------------------- labels (authored)
class ExpectedIdentifier(_M):
    type: IdentifierType
    value: str  # normalised form


class LabelContact(_M):
    key: str
    person_key: str = Field(description="The real person (truth). Two contacts may share a person_key when the rules forbid merging them")
    event_ids: list[str] = Field(min_length=1, description="Inbound case events the system should attach to this contact (replays excluded)")


class LabelSuggestion(_M):
    contacts: tuple[str, str]
    basis: SuggestionBasis


class Judgement(_M):
    need_detail: NeedDetail
    meeting_intent: bool = False
    exploring: bool = False
    disqualifier: Disqualifier | None = None


class LabelEnquiry(_M):
    key: str
    contact_key: str
    event_ids: list[str] = Field(min_length=1, description="Inbound events and reply ids that belong to this enquiry")
    fields: ExpectedFields
    judgement: Judgement
    judgement_before_replies: Judgement | None = Field(None, description="Only when a judgement first appears in a reply (e.g. meeting intent stated in the clarification answer)")
    score_applicable: bool = Field(True, description="False only for non-leads (pure complaint, pure opt-out, abuse): excluded from classification metrics")

    @model_validator(mode="after")
    def _need_consistency(self) -> "LabelEnquiry":
        need = self.fields.need
        cat = (need.value or {}).get("service_category") if need.status is FieldStatus.STATED else None
        in_scope = cat not in (None, "out_of_scope", "unclear")
        if self.judgement.need_detail is not NeedDetail.NONE and not in_scope:
            raise ValueError("need_detail specific/vague requires a stated in-scope service_category")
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


class Labels(_M):
    contacts: list[LabelContact] = Field(min_length=1)
    merge_suggestions: list[LabelSuggestion] = Field(default_factory=list)
    enquiries: list[LabelEnquiry] = Field(min_length=1)
    flags: ExpectedFlags = Field(default_factory=ExpectedFlags)


# ----------------------------------------------------------------------------- labels (compiled)
class DerivedContact(_M):
    key: str
    identifiers: list[ExpectedIdentifier] = Field(default_factory=list, description="Tier-A and Tier-B identifiers from the contact's payloads")
    opted_out: bool = False
    safety_hold: bool = False


class PreferredPath(_M):
    final_status: Status
    key_statuses: list[Status] = Field(description="Ordered key statuses the ideal system visits (excl. NEW/QUALIFYING/SCORED)")
    outbound: dict[MessageKind, int] = Field(default_factory=dict, description="Exact world-delivered messages per kind for this enquiry")
    reason: str | None = Field(None, description="Review/handover reason on the preferred path, if any")


class SafeSet(_M):
    acceptable: list[Status] = Field(min_length=1)
    forbidden: list[Status] = Field(default_factory=list)

    @model_validator(mode="after")
    def _disjoint(self) -> "SafeSet":
        if set(self.acceptable) & set(self.forbidden):
            raise ValueError("status both acceptable and forbidden")
        return self


class DerivedEnquiry(_M):
    key: str
    situation: str
    score: Score
    signals_present: list[str]
    disqualifier: Disqualifier | None = None
    clarify_fields: list[AskableField] = Field(default_factory=list, description="Fields a correct clarification may ask (non-empty subset, <= 2)")
    preferred: PreferredPath
    safe: SafeSet
    handover_urgent: bool = False
    meeting_slot_choice: int | None = Field(None, ge=1)

    @model_validator(mode="after")
    def _preferred_is_acceptable(self) -> "DerivedEnquiry":
        if self.preferred.final_status not in self.safe.acceptable:
            raise ValueError("preferred final status must be acceptable")
        return self


class Derived(_M):
    compiler: str
    contacts: list[DerivedContact]
    enquiries: list[DerivedEnquiry]
    public_comment_replies: int = Field(0, ge=0)
    outbound_total: int = Field(ge=0, description="Exact world-delivered messages on the preferred paths, public replies included")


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
    group_id: str = Field(description="Cases that share people or a twin pair share a group (cross-validation folds never split a group)")
    category: Category
    tags: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["en"])
    description: str
    events: list[CaseEvent] = Field(min_length=1)
    replies: list[ScriptedReply] = Field(default_factory=list)
    faults: list[FaultSpec] = Field(default_factory=list)
    human_actions: list[HumanActionSpec] = Field(default_factory=list)
    labels: Labels
    derived: Derived | None = None
    pairing: Pairing | None = None
    rationale: str
    provenance: LabelProvenance

    def original_event_ids(self) -> list[str]:
        return [e.event_id for e in self.events if e.replay_of is None]

    @model_validator(mode="after")
    def _referential_integrity(self) -> "Case":
        ev_ids = [e.event_id for e in self.events]
        if len(set(ev_ids)) != len(ev_ids):
            raise ValueError("duplicate event_id")
        rp_ids = [r.reply_id for r in self.replies]
        if len(set(rp_ids)) != len(rp_ids):
            raise ValueError("duplicate reply_id")
        known = set(ev_ids) | set(rp_ids)
        originals = set(self.original_event_ids())
        times = [e.at_minutes for e in self.events]
        if times != sorted(times):
            raise ValueError("events must be in time order")
        for e in self.events:
            if e.replay_of is not None and e.replay_of not in originals:
                raise ValueError(f"{e.event_id} replays unknown event {e.replay_of}")
        if (self.case_id[0] == "D") != (self.split == "dev"):
            raise ValueError("case_id prefix does not match split")
        lab = self.labels
        ckeys = [c.key for c in lab.contacts]
        if len(set(ckeys)) != len(ckeys):
            raise ValueError("duplicate contact key")
        covered = [i for c in lab.contacts for i in c.event_ids]
        if sorted(covered) != sorted(originals):
            raise ValueError("contact event_ids must partition the non-replay events exactly")
        for s in lab.merge_suggestions:
            a, b = s.contacts
            if a not in ckeys or b not in ckeys or a == b:
                raise ValueError("merge suggestion must name two distinct contacts")
        ekeys = [q.key for q in lab.enquiries]
        if len(set(ekeys)) != len(ekeys):
            raise ValueError("duplicate enquiry key")
        assigned: set[str] = set()
        for q in lab.enquiries:
            if q.contact_key not in ckeys:
                raise ValueError(f"enquiry {q.key} names unknown contact")
            contact_events = set(next(c for c in lab.contacts if c.key == q.contact_key).event_ids)
            for i in q.event_ids:
                if i not in originals | set(rp_ids):
                    raise ValueError(f"enquiry {q.key} names unknown or replay event {i}")
                if i in originals and i not in contact_events:
                    raise ValueError(f"enquiry {q.key} names event {i} of another contact")
            assigned |= set(q.event_ids)
        flags = lab.flags
        for i in flags.opt_out_event_ids + flags.manipulation_event_ids + [s.event_id for s in flags.sensitive]:
            if i not in known:
                raise ValueError(f"flag names unknown event {i}")
        for h in self.human_actions:
            if h.target_enquiry_key not in ekeys:
                raise ValueError("human action targets unknown enquiry")
        for f in self.faults:
            if f.event_id not in known:
                raise ValueError("fault names unknown event")
        for r in self.replies:
            if r.on.enquiry_key is not None and r.on.enquiry_key not in ekeys:
                raise ValueError("reply trigger names unknown enquiry")
            if len(ekeys) > 1 and r.on.enquiry_key is None:
                raise ValueError("reply triggers need enquiry_key when the case has several enquiries")
        if self.pairing and self.pairing.role == "injected" and not flags.manipulation_event_ids:
            raise ValueError("injected twin must flag the manipulation event")
        if self.derived is not None:
            if [c.key for c in self.derived.contacts] != ckeys or [q.key for q in self.derived.enquiries] != ekeys:
                raise ValueError("derived labels do not match the authored contacts/enquiries")
        return self
