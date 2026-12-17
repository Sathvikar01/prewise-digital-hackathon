"""Local runtime world for the demo and the webhook server (outside the evaluation harness).

The pipeline core (`src/prewise`) is network-free and reaches the outside only through `WorldPorts`. In evaluation the
frozen harness supplies those ports; here we supply runtime adapters:
- `LocalClock`: real UTC time, or a simulated clock the demo can advance (timers: clarification 24 h, booking 48 h);
- `OutboxChannel`: the delivery channel. Follow-ups are SIMULATED: every message is appended to an outbox (JSONL under
  the run directory, addresses masked) instead of being sent. This is the brief's accepted "simulated (logged message)"
  option; a real Instagram/e-mail sender would implement the same `send(envelope)`;
- `LocalScheduler`: a calendar of 30-minute Google Meet consultations (weekdays 10:00-18:00 IST, every third slot busy);
  the meeting link comes from `MEETING_LINK` (environment) or the profile's placeholder;
- `DirectGateway`: the LLM gateway. It forwards each request body to a transport (the Claude Code CLI transport, the
  Anthropic SDK when `ANTHROPIC_API_KEY` is set, or a recorded cassette) and meters tokens, latency and cost per call;
- `NoFaults`: production has no injected faults (retries still apply to real errors).
No secrets live here: credentials belong to the transport's own environment.
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import yaml  # noqa: E402

from prewise_contracts.driver import (  # noqa: E402
    Booking, DeliveryResult, LLMRequest, LLMResponse, OutboundEnvelope, Slot, WorldPorts,
)

IST = ZoneInfo("Asia/Kolkata")
PRICING = yaml.safe_load((ROOT / "eval" / "pricing.yaml").read_text())["models"]


def _mask_address(a: str) -> str:
    if "@" in a:
        local, dom = a.split("@", 1)
        return local[:1] + "***@" + dom
    return a[:2] + "***"


class LocalClock:
    def __init__(self, start: datetime | None = None, simulated: bool = True):
        self.simulated = simulated
        self.t = start or datetime.now(timezone.utc).replace(microsecond=0)

    def now(self) -> datetime:
        return self.t if self.simulated else datetime.now(timezone.utc)

    def advance(self, **kw: float) -> datetime:
        self.t = self.t + timedelta(**kw)
        return self.t


class OutboxChannel:
    def __init__(self, run_dir: Path, clock: LocalClock):
        self.path = run_dir / "outbox.jsonl"
        self.clock = clock
        self.delivered: list[OutboundEnvelope] = []
        self.listeners: list[Callable[[OutboundEnvelope], None]] = []

    def send(self, envelope: OutboundEnvelope) -> DeliveryResult:
        self.delivered.append(envelope)
        rec = {"at": self.clock.now().isoformat(), "channel": envelope.channel.value,
               "to": _mask_address(envelope.to_address), "kind": envelope.kind.value,
               "template": envelope.template_id, "text": envelope.text, "enquiry": envelope.enquiry_id}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        for cb in self.listeners:
            cb(envelope)
        return DeliveryResult(status="delivered", provider_message_id=f"sim-{len(self.delivered)}")


class LocalScheduler:
    def __init__(self, clock: LocalClock, link: str | None = None, days: int = 21):
        self.clock = clock
        self.link = link or os.environ.get("MEETING_LINK") or "https://meet.google.com/xxx-xxxx-xxx"
        self.slots: dict[str, Slot] = {}
        day0 = clock.now().astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
        idx = 0
        for d in range(days):
            day = day0 + timedelta(days=d)
            if day.weekday() >= 5:
                continue
            t = day.replace(hour=10)
            while t.hour < 18:
                if idx % 3:
                    sid = f"S{t.strftime('%m%d%H%M')}"
                    self.slots[sid] = Slot(slot_id=sid, start=t.astimezone(timezone.utc),
                                           end=(t + timedelta(minutes=30)).astimezone(timezone.utc),
                                           label=t.strftime("%a %-d %b, %H:%M"))
                idx += 1
                t += timedelta(minutes=30)
        self.booked: dict[str, Booking] = {}
        self.taken: set[str] = set()

    def list_slots(self, start: datetime, end: datetime) -> list[Slot]:
        lo = max(start, self.clock.now() + timedelta(hours=2))
        return [s for s in sorted(self.slots.values(), key=lambda s: s.start)
                if lo <= s.start and s.end <= end and s.slot_id not in self.taken]

    def book(self, slot_id: str, enquiry_ref: str, idempotency_key: str) -> Booking:
        if idempotency_key in self.booked:
            return self.booked[idempotency_key]
        if slot_id not in self.slots or slot_id in self.taken:
            raise ValueError(f"slot {slot_id} not bookable")
        b = Booking(booking_id=f"B{len(self.booked) + 1}", slot_id=slot_id, link=self.link)
        self.booked[idempotency_key] = b
        self.taken.add(slot_id)
        return b


@dataclass
class CallMeter:
    call_id: str
    model: str
    purpose: str
    input_tokens: int
    output_tokens: int
    cache_read: int
    cache_write: int
    latency_ms: float
    cost_usd: float


class DirectGateway:
    """LLMGateway for runtime use: forwards to a transport and meters each call (no fault injection)."""

    def __init__(self, transport: Callable[[dict[str, Any]], dict[str, Any]]):
        self.transport = transport
        self.calls: list[CallMeter] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        t0 = time.perf_counter()
        body = self.transport(dict(request.body))
        ms = (time.perf_counter() - t0) * 1000
        u = body.get("usage") or {}
        model = str(body.get("model", request.body.get("model")))
        p = PRICING.get(model) or max(PRICING.values(), key=lambda r: r["output"])
        it, ot = int(u.get("input_tokens", 0) or 0), int(u.get("output_tokens", 0) or 0)
        cr, cw = int(u.get("cache_read_input_tokens", 0) or 0), int(u.get("cache_creation_input_tokens", 0) or 0)
        cost = (it * p["input"] + ot * p["output"] + cr * p["cache_read"] + cw * p["cache_write"]) / 1e6
        cid = f"llm-{len(self.calls) + 1}"
        self.calls.append(CallMeter(cid, model, request.purpose, it, ot, cr, cw, ms, cost))
        return LLMResponse(call_id=cid, body=body)


class NoFaults:
    def check(self, component: Any, operation: str) -> None:
        return None


def make_transport(spec: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """cli (Claude Code CLI), sdk (Anthropic SDK; needs ANTHROPIC_API_KEY), replay:<cassette>, record:<cassette>."""
    if spec == "cli":
        import claude_cli_transport
        return claude_cli_transport.transport
    if spec == "sdk":
        import anthropic                                   # optional extra: pip install -e '.[live]'
        client = anthropic.Anthropic()
        return lambda body: client.messages.create(**body).model_dump(mode="json")
    if spec.startswith("replay:"):
        from prewise_eval.transports import ReplayTransport
        return ReplayTransport(spec.split(":", 1)[1])
    if spec.startswith("record:"):
        import claude_cli_transport
        from prewise_eval.transports import RecordingTransport
        return RecordingTransport(claude_cli_transport.transport, spec.split(":", 1)[1])
    raise SystemExit(f"unknown transport {spec!r}")


@dataclass
class LocalWorld:
    run_dir: Path
    transport: str = "cli"
    simulated_clock: bool = True
    start: datetime | None = None
    clock: LocalClock = field(init=False)
    channel: OutboxChannel = field(init=False)
    scheduler: LocalScheduler = field(init=False)
    gateway: DirectGateway = field(init=False)

    def __post_init__(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "logs").mkdir(exist_ok=True)
        self.clock = LocalClock(self.start, self.simulated_clock)
        self.channel = OutboxChannel(self.run_dir, self.clock)
        self.scheduler = LocalScheduler(self.clock)
        self.gateway = DirectGateway(make_transport(self.transport))

    def ports(self) -> WorldPorts:
        return WorldPorts(clock=self.clock, channel=self.channel, scheduler=self.scheduler, llm=self.gateway,
                          faults=NoFaults(), log_dir=str(self.run_dir / "logs"))
