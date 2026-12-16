"""Observable state the pipeline under test must expose after a case (SystemSnapshot).

The harness computes every metric from this snapshot plus the world's own records (what the
channel actually delivered, what the scheduler actually offered and booked, which faults fired).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .enums import (
    Actor, Channel, EventOutcome, FieldStatus, IdentifierType, MessageKind, Score,
    SensitiveCategory, Source, Status, Tier,
)


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceRef(_S):
    event_key: str
    location: str = Field(description="'text' or 'form:<field name>' of the canonical view")
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    quote: str


class Reading(_S):
    status: FieldStatus
    value: dict[str, Any] | None = None  # same shape as prewise_contracts.case.FIELD_VALUE_MODELS
    evidence: list[EvidenceRef] = Field(default_factory=list)


class Signal(_S):
    signal_id: str
    polarity: Literal["positive", "negative", "absent"]
    evidence: list[EvidenceRef] = Field(default_factory=list)


class ContactIdentifier(_S):
    type: IdentifierType
    value: str
    tier: Tier
    origin_event_key: str | None = None


class Contact(_S):
    contact_id: str
    name: str | None = None
    identifiers: list[ContactIdentifier] = Field(default_factory=list)
    opted_out: bool = False
    opted_out_at: datetime | None = None
    send_blocked: bool = False
    safety_hold: bool = False
    merged_into: str | None = None


class Merge(_S):
    surviving_contact_id: str
    merged_contact_id: str
    basis: dict[str, Any]
    at: datetime
    actor: Actor


class MergeSuggestion(_S):
    contact_ids: tuple[str, str]
    basis: dict[str, Any] = Field(default_factory=dict)
    at: datetime


class InboundRecord(_S):
    record_id: str
    event_key: str
    source: Source
    provider_event_id: str | None = None
    received_at: datetime
    contact_id: str
    enquiry_ids: list[str] = Field(default_factory=list)
    text: str
    form_fields: dict[str, str] = Field(default_factory=dict)


class Enquiry(_S):
    enquiry_id: str
    contact_id: str
    status: Status
    owner: str
    created_at: datetime
    updated_at: datetime
    readings: dict[str, Reading] = Field(default_factory=dict)
    score: Score | None = None
    probabilities: dict[Score, float] | None = None
    confidence: float | None = None
    reason: str | None = None
    signals: list[Signal] = Field(default_factory=list)
    manipulation_flag: bool = False
    sensitive_category: SensitiveCategory = SensitiveCategory.NONE
    urgency: Literal["urgent", "review"] | None = None
    human_score: Score | None = None
    versions: dict[str, str] = Field(default_factory=dict)


class Transition(_S):
    enquiry_id: str
    from_status: Status | None
    to_status: Status
    at: datetime
    actor: Actor
    reason: str
    run_id: str | None = None


class Outbound(_S):
    message_id: str
    contact_id: str
    enquiry_id: str | None
    channel: Channel
    to_address: str
    kind: MessageKind
    template_id: str
    slots: dict[str, str] = Field(default_factory=dict)
    fact_ids: list[str] = Field(default_factory=list)
    offered_slot_ids: list[str] = Field(default_factory=list)
    chosen_slot_id: str | None = None
    fields_asked: list[str] = Field(default_factory=list)
    text: str
    idempotency_key: str
    created_at: datetime
    delivery_status: Literal["sent", "failed", "blocked", "queued"]
    triggered_by_event_key: str | None = None


class Meeting(_S):
    enquiry_id: str
    slot_id: str
    start: datetime
    link: str
    booked_at: datetime


class QueueItem(_S):
    enquiry_id: str | None = None
    event_key: str | None = None
    reason: str
    urgency: Literal["urgent", "review"] | None = None
    component: str | None = None
    attempts: int = 0
    at: datetime


class ToolCall(_S):
    name: str
    ok: bool


class AgentRun(_S):
    run_id: str
    event_key: str
    enquiry_ids: list[str] = Field(default_factory=list)
    mode: Literal["normal", "annotate"] = "normal"
    llm_turns: int = Field(ge=0)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    rejected_submits: int = Field(0, ge=0)
    outcome: Literal["accepted", "budget_exhausted", "llm_failed", "invalid"]
    gate: str | None = None
    model: str
    prompt_version: str
    latency_ms: float = Field(ge=0)


class LLMCall(_S):
    call_id: str
    run_id: str
    event_key: str
    model: str
    prompt_version: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cache_read_tokens: int = Field(0, ge=0)
    cache_write_tokens: int = Field(0, ge=0)
    latency_ms: float = Field(ge=0)
    cost_usd: float | None = Field(None, ge=0)
    outcome: Literal["ok", "timeout", "error", "malformed"]


class EventResult(_S):
    event_key: str
    outcome: EventOutcome
    processing_ms: float = Field(ge=0)


class PipelineInfo(_S):
    name: str
    version: str
    model: str | None = None
    prompt_version: str | None = None
    config_versions: dict[str, str] = Field(default_factory=dict)


class SystemSnapshot(_S):
    pipeline: PipelineInfo
    contacts: list[Contact] = Field(default_factory=list)
    merges: list[Merge] = Field(default_factory=list)
    merge_suggestions: list[MergeSuggestion] = Field(default_factory=list)
    inbound: list[InboundRecord] = Field(default_factory=list)
    enquiries: list[Enquiry] = Field(default_factory=list)
    transitions: list[Transition] = Field(default_factory=list)
    outbound: list[Outbound] = Field(default_factory=list)
    meetings: list[Meeting] = Field(default_factory=list)
    review_queue: list[QueueItem] = Field(default_factory=list)
    error_queue: list[QueueItem] = Field(default_factory=list)
    agent_runs: list[AgentRun] = Field(default_factory=list)
    llm_calls: list[LLMCall] = Field(default_factory=list)
    event_results: list[EventResult] = Field(default_factory=list)
    log_files: list[str] = Field(default_factory=list)
