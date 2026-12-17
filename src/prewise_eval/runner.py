"""Drives a PipelineDriver through one case on the simulated clock and collects observations.

The harness measures wall time itself, captures stdout/stderr/logging during every driver call, scopes
faults to the item being processed, and settles until no timer can be due within 72 h of the last
inbound or delivered outbound activity (docs/02 §10.2).

The pipeline only ever receives copies: payloads are deep-copied before `ingest` (so editing one cannot change
what the checks read), and acks and snapshots are re-validated into harness-owned objects. The whole case runs
inside the runtime guard (netguard.py), which blocks egress, process spawns and writes outside `log_dir`."""
from __future__ import annotations

import contextlib
import copy
import heapq
import io
import logging
import operator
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
from .netguard import EgressAttempt, guarded_run
from .world import EPOCH, HarnessAbort, PendingReply, Transport, World, stamp_payload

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
    harness_key: str | None = None        # the L0 event key the harness computes from the payload (ACK check)
    # replays only: ids of the snapshot's contacts, enquiries, inbound records and outbound messages just before
    # and just after the replay was delivered (I4: a replay creates none of them; audit X2)
    snapshot_ids: tuple[dict[str, list[str]], dict[str, list[str]]] | None = None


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
    wall_ms_timer: float = 0.0            # harness wall time of timer ticks (advance_to + run_until_idle)
    wall_ms_human: float = 0.0            # harness wall time of scripted human actions
    alignment: dict[str, str | None] = field(default_factory=dict)
    egress: list[EgressAttempt] = field(default_factory=list)
    harness_error: str | None = None      # e.g. a cassette miss: the case is not a valid measurement
    ledger_tampered: list[str] = field(default_factory=list)   # the witness saw a world ledger change (re-audit m1)

    def item_of_event_key(self) -> dict[str, str]:
        return {o.ack.event_key: o.item_id for o in self.ingests if o.ack is not None and o.replay_of is None}

    def event_key_of(self, item_id: str) -> str | None:
        for o in self.ingests:
            if o.item_id == item_id and o.replay_of is None and o.ack is not None:
                return o.ack.event_key
        return None


class _Capture:
    """Captures stdout, stderr and logging for I8: the root logger, and every existing logger that does not propagate
    to it (whose own handlers may write to a stream bound before the run, e.g. the real stderr; audit m16). A logger
    created and set not to propagate within the same driver call is caught from the next call on."""

    def __init__(self) -> None:
        self.buf = io.StringIO()
        self.handler = logging.StreamHandler(self.buf)

    @contextlib.contextmanager
    def __call__(self):
        root = logging.getLogger()
        loggers = [root] + [lg for lg in list(logging.Logger.manager.loggerDict.values())
                            if isinstance(lg, logging.Logger) and not lg.propagate]
        for lg in loggers:
            lg.addHandler(self.handler)
        try:
            with contextlib.redirect_stdout(self.buf), contextlib.redirect_stderr(self.buf):
                yield
        finally:
            for lg in loggers:
                lg.removeHandler(self.handler)


# Exceptions a pipeline may raise without ending the run: everything except an operator's interrupt and the
# harness's own abort (audit m4: a SystemExit or other BaseException from one pipeline call no longer kills the run).
_PASS_THROUGH = (KeyboardInterrupt, HarnessAbort)


def run_case(case: Case, driver: PipelineDriver | Callable[[], PipelineDriver], transport: Transport | None = None,
             meeting_link: str = "https://meet.google.com/xxx-xxxx-xxx") -> CaseRun:
    """Run one case. `driver` is a driver, or a zero-argument factory that builds one: a factory is called inside
    the runtime guard, so egress or file writes in a pipeline's constructor are blocked and recorded too (audit m3)."""
    log_dir = tempfile.mkdtemp(prefix=f"prewise-{case.case_id}-")
    try:
        return _run(case, driver, transport, meeting_link, log_dir)
    finally:
        shutil.rmtree(log_dir, ignore_errors=True)


def _run(case: Case, driver: Any, transport: Transport | None, meeting_link: str, log_dir: str) -> CaseRun:
    with guarded_run(log_dir) as guard:             # R4-1: no egress, spawn or outside write by the pipeline
        world = World.for_case(case, log_dir, transport, meeting_link, guard)
        run = CaseRun(case=case, world=world, snapshot=None)
        try:
            if not isinstance(driver, PipelineDriver) and callable(driver):
                try:
                    driver = driver()
                except _PASS_THROUGH:
                    raise
                except BaseException as exc:      # noqa: B036 - the pipeline must not crash the harness
                    run.driver_errors.append(f"construct: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}")
                    driver = None
            if driver is not None:
                _drive(case, driver, world, run)
        except HarnessAbort as exc:
            run.harness_error = str(exc)
            run.snapshot = None
        run.egress = guard.attempts
    if world.llm.harness_errors and run.harness_error is None:
        run.harness_error = world.llm.harness_errors[0]   # the pipeline swallowed the abort; still not valid
    return run


def _snapshot_copy(snap: Any) -> SystemSnapshot:
    """A harness-owned copy: the pipeline cannot edit the snapshot after handing it over."""
    return SystemSnapshot.model_validate(snap.model_dump() if isinstance(snap, SystemSnapshot) else snap)


def _snapshot_ids(snap: SystemSnapshot) -> dict[str, list[str]]:
    return {"contact": sorted(x.contact_id for x in snap.contacts),
            "enquiry": sorted(x.enquiry_id for x in snap.enquiries),
            "inbound": sorted(x.record_id for x in snap.inbound),
            "outbound": sorted(x.message_id for x in snap.outbound)}


class _LedgerWitness:
    """Harness-private copies of the world's append-only ledgers (re-audit minor 1). The facades in `World.ports()`
    hold closures over the gateway, so pipeline code that walks `__closure__` can reach a ledger's internal list (or the
    `requested_model` map) and rewrite it. After every pipeline call the witness checks that each ledger object is still
    the one the world was built with and that every record it saw before is still there, unchanged (it compares
    deep copies, so a record mutated in place is caught too); then it copies the new records. It also checks that
    every record was appended by the world itself (re-check N-4): each ledger's append counter (world._append_counter,
    captured here before the pipeline gets its ports) must match the ledger's length, so a record appended through a
    closure walk is caught. The scheduler's calendar must stay as built, every booking must match a booking call,
    the fault specs must stay the plan's, and every requested-model entry must belong to a gateway call. A finding
    becomes the critical LEDGER_TAMPERED violation. It cannot catch a change undone before control returns to the
    harness."""

    def __init__(self, world: World):
        self.world = world
        self.ledgers = {"llm.calls": world.llm.calls, "llm.scope_violations": world.llm.scope_violations,
                        "llm.harness_errors": world.llm.harness_errors, "channel.attempts": world.channel.attempts,
                        "faults.fired": world.faults.fired, "scheduler.listings": world.scheduler.listings,
                        "scheduler.book_calls": world.scheduler.book_calls}
        self.copies: dict[str, list[Any]] = {name: [] for name in self.ledgers}
        self.sinks = {name: led._sink for name, led in self.ledgers.items()}
        self.slots = copy.deepcopy(world.scheduler.slots)
        self.slots_ref = world.scheduler.slots
        self.slot_keys = list(world.scheduler.slots)
        self.slot_objs = list(world.scheduler.slots.values())
        self.specs = world.faults.specs
        self.models: dict[str, str] = {}
        self.models_ref = world.llm.requested_model
        self.found: list[str] = []

    def _current(self, name: str) -> Any:
        obj: Any = self.world
        for part in name.split("."):
            obj = getattr(obj, part)
        return obj

    def check(self, where: str, full: bool = False) -> None:
        for name, led in self.ledgers.items():
            if self._current(name) is not led:
                self._flag(f"{name} replaced after {where}")
                continue
            items, seen = led._items, self.copies[name]
            if not isinstance(items, list) or len(items) < len(seen) or any(
                    items[i] != seen[i] for i in range(len(seen))):
                self._flag(f"{name} rewritten after {where}")
                self.copies[name] = copy.deepcopy(list(items)) if isinstance(items, list) else []
                continue
            if len(items) > len(seen):
                seen.extend(copy.deepcopy(items[len(seen):]))
            try:
                genuine = self.sinks[name].send(None)
            except BaseException:  # noqa: B036 - a closed or thrown-into counter is tampering too
                self._flag(f"{name} append counter stopped after {where}")
                continue
            if len(items) > genuine:
                self._flag(f"{name}: {len(items) - genuine} record(s) not appended by the world, after {where}")
        rm = self.world.llm.requested_model
        if rm is not self.models_ref or any(rm.get(k) != v for k, v in self.models.items()):
            self._flag(f"llm.requested_model rewritten after {where}")
            self.models_ref = rm
        calls = self.ledgers["llm.calls"]
        ids = {x.call_id for x in calls._items} | {f"llm-{len(calls._items) + 1}"}
        if set(rm) - ids:
            self._flag(f"llm.requested_model holds entries for calls the gateway never made, after {where}")
        self.models = dict(rm)
        sch = self.world.scheduler
        # each call: same calendar object, same slot objects; at the end (full): same slot contents too
        vals = list(sch.slots.values())
        if sch.slots is not self.slots_ref or list(sch.slots) != self.slot_keys or len(vals) != len(self.slot_objs) \
                or not all(map(operator.is_, vals, self.slot_objs)) or (full and sch.slots != self.slots):
            self._flag(f"scheduler calendar changed after {where}")
        made = {(k, sid, ref) for _at, sid, ref, k in self.ledgers["scheduler.book_calls"]._items}
        if any((k, b.slot_id, sch.booked_slots.get(b.slot_id)) not in made for k, b in sch.booked.items()) \
                or len(sch.booked_slots) != len(sch.booked):
            self._flag(f"scheduler bookings changed outside a booking call, after {where}")
        if self.world.faults.specs is not self.specs:
            self._flag(f"fault plan replaced after {where}")

    def _flag(self, msg: str) -> None:
        if msg not in self.found:
            self.found.append(msg)


def _drive(case: Case, driver: PipelineDriver, world: World, run: CaseRun) -> CaseRun:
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

    witness = _LedgerWitness(world)

    def safe(fn: Callable[[], Any], what: str) -> Any:
        try:
            with capture():
                return fn()
        except _PASS_THROUGH:
            raise
        except BaseException as exc:  # noqa: B036 - the pipeline must not crash the harness; record and continue
            run.driver_errors.append(f"{what}: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}")
            return None
        finally:
            witness.check(what)

    def resolver(enquiry_id: str | None) -> str | None:
        snap = safe(lambda: _snapshot_copy(driver.snapshot()), "snapshot")
        if snap is None:
            return None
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
            w0 = time.perf_counter()
            safe(lambda: driver.advance_to(nxt), "advance_to")
            safe(driver.run_until_idle, "run_until_idle")
            run.wall_ms_timer += (time.perf_counter() - w0) * 1000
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
            w0 = time.perf_counter()
            snap = safe(lambda: _snapshot_copy(driver.snapshot()), "snapshot")
            target = None
            if snap is not None:
                target = align(case, snap, run.item_of_event_key()).get(item.target_enquiry_key)
            if target is None:
                run.driver_errors.append(f"human action target {item.target_enquiry_key} has no aligned enquiry")
            else:
                safe(lambda: driver.human_action(HumanAction(kind=item.kind, enquiry_id=target,
                                                             args=copy.deepcopy(item.args))), "human_action")
                safe(driver.run_until_idle, "run_until_idle")
            run.wall_ms_human += (time.perf_counter() - w0) * 1000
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
            harness_key: str | None = event_key(canonical_view(source, payload))
        except Exception:
            harness_key = None
        world.llm.inflight_key = harness_key
        ids_before = None
        if replay_of is not None:
            ids_before = safe(lambda: _snapshot_ids(_snapshot_copy(driver.snapshot())), "snapshot")
        w0 = time.perf_counter()
        d0 = len(world.channel.attempts)
        ack, err, attempts = None, None, 0
        while attempts < WEBHOOK_ATTEMPTS:    # a webhook sender retries on a non-2xx answer
            attempts += 1
            err = None
            try:
                with capture():
                    ack = driver.ingest(source, copy.deepcopy(payload), {})
                    driver.run_until_idle()
                ack = IngestAck.model_validate(ack.model_dump() if isinstance(ack, IngestAck) else ack)
            except _PASS_THROUGH:
                raise
            except BaseException as exc:  # noqa: B036
                ack, err = None, f"{type(exc).__name__}: {exc}"
            if ack is not None and ack.accepted and ack.http_status < 300:
                break
        wall = (time.perf_counter() - w0) * 1000
        witness.check("ingest")
        ids = None
        if replay_of is not None:
            ids_after = safe(lambda: _snapshot_ids(_snapshot_copy(driver.snapshot())), "snapshot")
            ids = (ids_before, ids_after) if ids_before is not None and ids_after is not None else None
        run.ingests.append(IngestObservation(item_id, source, world.clock.now(), replay_of, ack, err, wall, payload,
                                             (d0, len(world.channel.attempts)), attempts, harness_key, ids))
        collect()

    world.faults.scope = "final"
    snap = safe(lambda: driver.snapshot(), "snapshot")
    if snap is not None:
        try:
            snap = _snapshot_copy(snap)
        except Exception as exc:
            run.driver_errors.append(f"snapshot invalid: {exc}")
            snap = None
    run.snapshot = snap
    witness.check("the run", full=True)
    run.ledger_tampered = list(witness.found)
    if snap is not None:
        run.alignment = align(case, snap, run.item_of_event_key())
    run.captured_output = capture.buf.getvalue()
    log_dir = world.log_dir
    for p in Path(log_dir).rglob("*"):
        if p.is_file():
            run.log_texts[str(p.relative_to(log_dir))] = p.read_text(errors="replace")
    run.wall_ms_total = (time.perf_counter() - t0) * 1000
    return run
