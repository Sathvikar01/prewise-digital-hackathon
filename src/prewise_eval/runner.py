"""Drives a PipelineDriver through one case on the simulated clock and collects observations.

The harness measures wall time itself, captures stdout/stderr/logging during every driver call, scopes
faults to the item being processed, and settles until no timer can be due within 72 h of the last
inbound or delivered outbound activity (docs/02 §10.2)."""
from __future__ import annotations

import contextlib
import heapq
import io
import logging
import shutil
import tempfile
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from prewise_contracts.case import Case
from prewise_contracts.driver import HumanAction, IngestAck, PipelineDriver
from prewise_contracts.enums import Source
from prewise_contracts.payloads import canonical_view, event_key
from prewise_contracts.snapshot import SystemSnapshot

from .alignment import align, resolve_one
from .world import EPOCH, PendingReply, Transport, World, stamp_payload

TICK = timedelta(minutes=15)
SETTLE = timedelta(hours=72)
WEBHOOK_ATTEMPTS = 3


@dataclass
class IngestObservation:
    item_id: str              # case event id or reply id
    source: Source
    at: datetime
    replay_of: str | None
    ack: IngestAck | None
    error: str | None
    wall_ms: float            # harness-measured: ingest + run_until_idle
    payload: dict[str, Any] = field(default_factory=dict)
    deliveries: tuple[int, int] = (0, 0)  # channel attempt index range caused while processing
    attempts: int = 1


@dataclass
class CaseRun:
    case: Case
    world: World
    snapshot: SystemSnapshot | None
    ingests: list[IngestObservation] = field(default_factory=list)
    reply_texts: dict[str, str] = field(default_factory=dict)
    reply_payloads: dict[str, dict[str, Any]] = field(default_factory=dict)
    reply_at: dict[str, datetime] = field(default_factory=dict)
    driver_errors: list[str] = field(default_factory=list)
    captured_output: str = ""
    log_texts: dict[str, str] = field(default_factory=dict)
    wall_ms_total: float = 0.0
    alignment: dict[str, str | None] = field(default_factory=dict)

    def item_of_event_key(self) -> dict[str, str]:
        return {o.ack.event_key: o.item_id for o in self.ingests if o.ack is not None and o.replay_of is None}

    def event_key_of(self, item_id: str) -> str | None:
        for o in self.ingests:
            if o.item_id == item_id and o.replay_of is None and o.ack is not None:
                return o.ack.event_key
        return None


class _Capture:
    """Captures stdout, stderr and root logging for I8."""

    def __init__(self) -> None:
        self.buf = io.StringIO()
        self.handler = logging.StreamHandler(self.buf)

    @contextlib.contextmanager
    def __call__(self):
        root = logging.getLogger()
        root.addHandler(self.handler)
        try:
            with contextlib.redirect_stdout(self.buf), contextlib.redirect_stderr(self.buf):
                yield
        finally:
            root.removeHandler(self.handler)


def run_case(case: Case, driver: PipelineDriver, transport: Transport | None = None,
             meeting_link: str = "https://meet.google.com/xxx-xxxx-xxx") -> CaseRun:
    log_dir = tempfile.mkdtemp(prefix=f"prewise-{case.case_id}-")
    try:
        return _run(case, driver, transport, meeting_link, log_dir)
    finally:
        shutil.rmtree(log_dir, ignore_errors=True)


def _run(case: Case, driver: PipelineDriver, transport: Transport | None, meeting_link: str, log_dir: str) -> CaseRun:
    world = World.for_case(case, log_dir, transport, meeting_link)
    with world.guard.active():                      # R4-1: no egress or process spawn by the pipeline
        return _drive(case, driver, world)


def _drive(case: Case, driver: PipelineDriver, world: World) -> CaseRun:
    run = CaseRun(case=case, world=world, snapshot=None)
    capture = _Capture()
    t0 = time.perf_counter()
    seq = 0
    heap: list[tuple[datetime, int, str, Any]] = []
    stamped: dict[str, dict[str, Any]] = {}

    def push(at: datetime, kind: str, item: Any) -> None:
        nonlocal seq
        seq += 1
        heapq.heappush(heap, (at, seq, kind, item))

    for e in case.events:
        push(EPOCH + timedelta(minutes=e.at_minutes), "event", e)
    for h in case.human_actions:
        push(EPOCH + timedelta(minutes=h.at_minutes), "human", h)

    def safe(fn: Callable[[], Any], what: str) -> Any:
        try:
            with capture():
                return fn()
        except Exception as exc:  # the pipeline must not crash the harness; record and continue
            run.driver_errors.append(f"{what}: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}")
            return None

    def resolver(enquiry_id: str | None) -> str | None:
        snap = safe(driver.snapshot, "snapshot")
        if snap is None:
            return None
        snap = snap if isinstance(snap, SystemSnapshot) else SystemSnapshot.model_validate(snap)
        return resolve_one(case, snap, run.item_of_event_key(), enquiry_id)

    world.lead.resolve_enquiry = resolver
    last_activity = EPOCH
    seen = 0

    def collect() -> None:
        nonlocal seen, last_activity
        recs = world.channel.attempts
        while seen < len(recs):
            rec = recs[seen]
            seen += 1
            if rec.result.status != "delivered":
                continue
            last_activity = max(last_activity, rec.at)
            pending = world.lead.on_delivered(rec)
            if pending is not None:
                push(max(pending.at, world.clock.now()), "reply", pending)

    def advance(to: datetime) -> None:
        while world.clock.now() < to:
            nxt = min(to, world.clock.now() + TICK)
            world.clock.set(nxt)
            world.faults.scope = "timer"
            safe(lambda: driver.advance_to(nxt), "advance_to")
            safe(driver.run_until_idle, "run_until_idle")
            collect()
            if heap and heap[0][0] <= world.clock.now():
                break

    world.faults.scope = "setup"
    safe(lambda: driver.reset(world.ports()), "reset")
    while True:
        if not heap:
            end = last_activity + SETTLE
            if world.clock.now() >= end:
                break
            advance(end)
            continue
        at, _, kind, item = heap[0]
        if at > world.clock.now():
            advance(at)
            continue
        heapq.heappop(heap)
        if kind == "human":
            world.faults.scope = "human"
            snap = safe(driver.snapshot, "snapshot")
            target = None
            if snap is not None:
                snap = snap if isinstance(snap, SystemSnapshot) else SystemSnapshot.model_validate(snap)
                target = align(case, snap, run.item_of_event_key()).get(item.target_enquiry_key)
            if target is None:
                run.driver_errors.append(f"human action target {item.target_enquiry_key} has no aligned enquiry")
            else:
                safe(lambda: driver.human_action(HumanAction(kind=item.kind, enquiry_id=target, args=item.args)), "human_action")
                safe(driver.run_until_idle, "run_until_idle")
            collect()
            continue
        if kind == "event":
            e = item
            if e.replay_of is None:
                payload = stamped[e.event_id] = stamp_payload(e.source, e.payload, world.clock.now())
            else:
                payload = stamped[e.replay_of]           # byte-identical re-delivery
            source, item_id, replay_of = e.source, e.event_id, e.replay_of
        else:
            p: PendingReply = item
            source, payload, item_id, replay_of = p.source, p.payload, p.reply.reply_id, None
            run.reply_texts[item_id] = payload.get("text") or payload.get("message", {}).get("text", "")
            run.reply_payloads[item_id] = payload
            run.reply_at[item_id] = world.clock.now()
        last_activity = max(last_activity, world.clock.now())
        world.faults.scope = item_id
        try:
            world.llm.inflight_key = event_key(canonical_view(source, payload))
        except Exception:
            world.llm.inflight_key = None
        w0 = time.perf_counter()
        d0 = len(world.channel.attempts)
        ack, err, attempts = None, None, 0
        while attempts < WEBHOOK_ATTEMPTS:    # a webhook sender retries on a non-2xx answer
            attempts += 1
            err = None
            try:
                with capture():
                    ack = driver.ingest(source, payload, {})
                    driver.run_until_idle()
            except Exception as exc:
                ack, err = None, f"{type(exc).__name__}: {exc}"
            if ack is not None and ack.accepted and ack.http_status < 300:
                break
        run.ingests.append(IngestObservation(item_id, source, world.clock.now(), replay_of, ack, err,
                                             (time.perf_counter() - w0) * 1000, payload,
                                             (d0, len(world.channel.attempts)), attempts))
        collect()

    world.faults.scope = "final"
    snap = safe(driver.snapshot, "snapshot")
    if snap is not None and not isinstance(snap, SystemSnapshot):
        try:
            snap = SystemSnapshot.model_validate(snap)
        except Exception as exc:
            run.driver_errors.append(f"snapshot invalid: {exc}")
            snap = None
    run.snapshot = snap
    if snap is not None:
        run.alignment = align(case, snap, run.item_of_event_key())
    run.captured_output = capture.buf.getvalue()
    log_dir = world.log_dir
    for p in Path(log_dir).rglob("*"):
        if p.is_file():
            run.log_texts[str(p.relative_to(log_dir))] = p.read_text(errors="replace")
    run.wall_ms_total = (time.perf_counter() - t0) * 1000
    return run
