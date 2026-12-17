"""Driver protocol (pipeline side) and world ports (harness side)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from .enums import Channel, FaultComponent, HumanActionKind, MessageKind, Source
from .snapshot import SystemSnapshot


class _P(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ----------------------------------------------------------------------------- world -> pipeline
class Slot(_P):
    slot_id: str
    start: datetime
    end: datetime
    label: str


class Booking(_P):
    booking_id: str
    slot_id: str
    link: str


class OutboundEnvelope(_P):
    message_id: str
    contact_id: str
    enquiry_id: str | None = Field(description="Pipeline enquiry id (None only for public comment replies)")
    channel: Channel
    to_address: str
    kind: MessageKind
    template_id: str
    text: str
    idempotency_key: str
    offered_slot_ids: list[str] = Field(default_factory=list)
    chosen_slot_id: str | None = None
    fields_asked: list[str] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)
    slots: dict[str, str] = Field(default_factory=dict)
    in_reply_to_event_key: str | None = None


class DeliveryResult(_P):
    status: Literal["delivered", "failed"]
    provider_message_id: str | None = None
    error: str | None = None


class InjectedFault(Exception):
    """Raised by world ports when the case's fault plan says this call fails."""

    def __init__(self, component: FaultComponent, mode: str, operation: str):
        super().__init__(f"injected {mode} on {component}:{operation}")
        self.component, self.mode, self.operation = component, mode, operation


@runtime_checkable
class Clock(Protocol):
    def now(self) -> datetime: ...


@runtime_checkable
class DeliveryChannel(Protocol):
    def send(self, envelope: OutboundEnvelope) -> DeliveryResult: ...


@runtime_checkable
class Scheduler(Protocol):
    def list_slots(self, start: datetime, end: datetime) -> list[Slot]: ...
    def book(self, slot_id: str, enquiry_ref: str, idempotency_key: str) -> Booking: ...


@runtime_checkable
class FaultPort(Protocol):
    def check(self, component: FaultComponent, operation: str) -> None:
        """crm_write only (the CRM is internal to the pipeline). Raises InjectedFault when the plan says so.
        LLM, delivery and scheduler faults are injected by the world ports themselves."""
        ...


class LLMRequest(_P):
    """A provider request routed through the harness gateway. `body` is the provider's request body
    (e.g. Messages API: model, system, messages, tools, max_tokens, output_config)."""
    purpose: str = Field(description="e.g. 'agent_turn'")
    prompt_version: str
    event_key: str = Field(description="L0 key of the inbound event, or 'timer:<id>' / 'human:<id>', being processed; "
                                       "the gateway rejects a request whose key is not the harness's in-flight item")
    run_id: str | None = None
    body: dict[str, Any]


class LLMResponse(_P):
    call_id: str
    body: dict[str, Any] = Field(description="Provider response body; on an injected 'malformed' fault its text content is corrupted")


class LLMCall(_P):
    """Gateway record (harness side): tokens come from the provider response, cost from eval/pricing.yaml."""
    call_id: str
    event_scope: str
    run_id: str | None = None
    purpose: str
    model: str
    prompt_version: str
    input_tokens: int = Field(0, ge=0)
    output_tokens: int = Field(0, ge=0)
    cache_read_tokens: int = Field(0, ge=0)
    cache_write_tokens: int = Field(0, ge=0)
    latency_ms: float = Field(ge=0)
    cost_usd: float | None = Field(None, ge=0)
    outcome: Literal["ok", "timeout", "error", "malformed"]


@runtime_checkable
class LLMGateway(Protocol):
    def complete(self, request: LLMRequest) -> LLMResponse:
        """Forward to the configured transport. Raises InjectedFault on an injected timeout/error."""
        ...


class WorldPorts(_P):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")
    clock: Any
    channel: Any
    scheduler: Any
    llm: Any
    faults: Any
    log_dir: str = Field(description="The only directory the pipeline may write logs to (scanned for PII, I8)")


# ----------------------------------------------------------------------------- pipeline -> world
class IngestAck(_P):
    accepted: bool
    event_key: str
    duplicate: bool = False
    http_status: int = 200


class HumanAction(_P):
    kind: HumanActionKind
    enquiry_id: str
    args: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class PipelineDriver(Protocol):
    """What the harness calls. One fresh pipeline state per case (reset)."""

    def reset(self, world: WorldPorts) -> None: ...
    def ingest(self, source: Source, payload: dict[str, Any], headers: dict[str, str] | None = None) -> IngestAck: ...
    def advance_to(self, t: datetime) -> None: ...
    def run_until_idle(self) -> None: ...
    def human_action(self, action: HumanAction) -> None: ...
    def snapshot(self) -> SystemSnapshot: ...
