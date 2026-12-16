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
    channel: Channel
    to_address: str
    kind: MessageKind
    template_id: str
    text: str
    idempotency_key: str
    offered_slot_ids: list[str] = Field(default_factory=list)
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
    def check(self, component: FaultComponent, operation: str) -> str | None:
        """Raise InjectedFault for timeout/error; return 'malformed' when the LLM output must be corrupted."""
        ...


class WorldPorts(_P):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")
    clock: Any
    channel: Any
    scheduler: Any
    faults: Any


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
