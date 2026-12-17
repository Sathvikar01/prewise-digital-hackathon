"""LLM transports for the harness gateway (docs/01 §4 "record/replay of LLM calls").

A transport maps a provider request body to a provider response body. The gateway (world.LLMGateway) owns the
transport, prices the usage it reports and injects faults, so the pipeline never holds provider credentials.

- `anthropic_transport()` calls the Messages API through the official SDK (optional `live` extra). Credentials are
  read by the SDK from the environment or profile; the harness never stores them.
- `RecordingTransport` wraps another transport and appends every (request, response) to a JSONL cassette.
- `ReplayTransport` answers from a cassette: identical request bodies replay in recorded order, so deterministic
  ablations reuse recorded model outputs. With `zero_cost=True` the gateway keeps the recorded token counts (so
  tokens per lead stay comparable) but prices the calls at 0. Each answer is a deep copy, so a pipeline editing a
  response cannot change later replays. An unrecorded request raises `CassetteMiss`, which the gateway turns into
  a harness error that aborts the case (it is not a pipeline LLM failure).

Cassettes are keyed by the SHA-256 of the canonical request body. They contain lead text from the cases they were
recorded on: holdout cassettes must stay outside the repository (leakage-scan checks this).
"""
from __future__ import annotations

import copy
import hashlib
import json
import threading
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Callable

Transport = Callable[[dict[str, Any]], dict[str, Any]]


class CassetteMiss(KeyError):
    pass


def request_key(body: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def anthropic_transport(client: Any = None) -> Transport:
    """Live Messages API transport. Imported lazily: the evaluator does not depend on the SDK."""
    if client is None:
        import anthropic                                  # optional dependency: pip install .[live]
        client = anthropic.Anthropic()

    def call(body: dict[str, Any]) -> dict[str, Any]:
        msg = client.messages.create(**body)
        return msg.model_dump(mode="json") if hasattr(msg, "model_dump") else dict(msg)

    return call


class RecordingTransport:
    def __init__(self, inner: Transport, cassette: str | Path):
        self.inner, self.path = inner, Path(cassette)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        resp = self.inner(body)
        rec = {"key": request_key(body), "request": body, "response": resp}
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        return resp


class ReplayTransport:
    def __init__(self, cassette: str | Path, zero_cost: bool = False):
        """`zero_cost`: the gateway prices replayed calls at their true marginal cost (0) and keeps their tokens."""
        self.queues: dict[str, deque[dict[str, Any]]] = defaultdict(deque)
        for line in Path(cassette).read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                self.queues[rec["key"]].append(rec["response"])
        self.zero_cost, self.hits, self.misses = zero_cost, 0, 0

    def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        q = self.queues.get(request_key(body))
        if not q:
            self.misses += 1
            raise CassetteMiss(f"no recorded response for request {request_key(body)[:12]}")
        self.hits += 1
        resp = q.popleft() if len(q) > 1 else q[0]       # the last recording answers any further repeats
        return copy.deepcopy(resp)
