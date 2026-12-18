"""Unified, provider-neutral LLM interface.

The agent speaks in neutral terms (`ChatTurn`: system text, tool specs, a message list; `ModelReply`: text, tool
calls, raw content, usage). A `ProviderFormat` translates to and from one provider's wire format; the request goes
through `WorldPorts.llm` (the harness gateway in evaluation), which owns credentials, metering and fault injection.
`LLMClient.call` adds bounded retries (policy.retries.llm) on timeouts, provider errors and malformed output
(repair = re-ask the same request). Only the Anthropic Messages format is implemented; another provider is one more
`ProviderFormat`."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from prewise_contracts.driver import InjectedFault, LLMRequest


@dataclass
class ToolSpec:
    name: str
    description: str
    schema: dict[str, Any]
    strict: bool = False


@dataclass
class ToolCall:
    call_id: str
    name: str
    input: dict[str, Any]


@dataclass
class ModelReply:
    text: str
    tool_calls: list[ToolCall]
    raw_content: list[dict[str, Any]]
    stop_reason: str | None
    usage: dict[str, Any] = field(default_factory=dict)


class MalformedOutput(ValueError):
    pass


class ProviderFormat(Protocol):
    def request_body(self, model: str, system: str, tools: list[ToolSpec], messages: list[dict[str, Any]],
                     max_tokens: int, effort: str | None) -> dict[str, Any]: ...
    def parse(self, body: dict[str, Any]) -> ModelReply: ...
    def assistant_message(self, reply: ModelReply) -> dict[str, Any]: ...
    def tool_results(self, results: list[tuple[str, str, bool]]) -> dict[str, Any]: ...
    def user_text(self, text: str) -> dict[str, Any]: ...


class AnthropicMessagesFormat:
    """Anthropic Messages API: cached system prompt and tools, adaptive thinking, strict tool schemas."""

    def request_body(self, model, system, tools, messages, max_tokens, effort):
        body: dict[str, Any] = {
            "model": model, "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "tools": [self._tool(t) for t in tools],
            "tool_choice": {"type": "auto"},
            "messages": messages,
            "thinking": {"type": "adaptive"},
            "cache_control": {"type": "ephemeral"},
        }
        if effort:
            body["output_config"] = {"effort": effort}
        return body

    @staticmethod
    def _tool(t: ToolSpec) -> dict[str, Any]:
        d = {"name": t.name, "description": t.description, "input_schema": t.schema}
        if t.strict:
            d["strict"] = True
        return d

    def parse(self, body: dict[str, Any]) -> ModelReply:
        content = body.get("content") or []
        if not isinstance(content, list):
            raise MalformedOutput("content is not a list")
        text, calls = [], []
        for b in content:
            if not isinstance(b, dict):
                raise MalformedOutput("content block is not an object")
            if b.get("type") == "text":
                t = b.get("text", "")
                if "\x00" in t:
                    raise MalformedOutput("corrupted text block")
                text.append(t)
            elif b.get("type") == "tool_use":
                inp = b.get("input")
                if not isinstance(inp, dict) or inp.get("__malformed__"):
                    raise MalformedOutput(f"tool input for {b.get('name')} is not valid JSON")
                calls.append(ToolCall(b.get("id", ""), b.get("name", ""), inp))
        if body.get("stop_reason") == "refusal":
            raise MalformedOutput("model refused")
        return ModelReply("".join(text), calls, content, body.get("stop_reason"), body.get("usage") or {})

    def assistant_message(self, reply: ModelReply) -> dict[str, Any]:
        return {"role": "assistant", "content": reply.raw_content}   # thinking blocks passed back unchanged

    def tool_results(self, results):
        return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": cid, "content": text,
                                             **({"is_error": True} if err else {})} for cid, text, err in results]}

    def user_text(self, text: str) -> dict[str, Any]:
        return {"role": "user", "content": [{"type": "text", "text": text}]}


@dataclass
class CallRecord:
    call_ids: list[str]
    attempts: int
    failures: list[str]


class LLMFailed(RuntimeError):
    def __init__(self, msg: str, record: CallRecord):
        super().__init__(msg)
        self.record = record


class LLMClient:
    def __init__(self, gateway: Any, fmt: ProviderFormat, model: str, prompt_version: str, retries: int,
                 max_tokens: int, effort: str | None):
        self.gateway, self.fmt, self.model = gateway, fmt, model
        self.prompt_version, self.retries, self.max_tokens, self.effort = prompt_version, retries, max_tokens, effort

    def call(self, event_key: str, run_id: str, system: str, tools: list[ToolSpec],
             messages: list[dict[str, Any]], purpose: str = "agent_turn") -> tuple[ModelReply, CallRecord]:
        rec = CallRecord([], 0, [])
        log = self.__dict__.setdefault("call_log", {}).setdefault(run_id, [])
        body = self.fmt.request_body(self.model, system, tools, messages, self.max_tokens, self.effort)
        for _ in range(1 + self.retries):
            rec.attempts += 1
            try:
                resp = self.gateway.complete(LLMRequest(purpose=purpose, prompt_version=self.prompt_version,
                                                        event_key=event_key, run_id=run_id, body=body))
            except InjectedFault as exc:
                rec.failures.append(f"{exc.mode}")
                continue
            except Exception as exc:                     # provider error (rate limit, 5xx, transport)
                rec.failures.append(f"error:{type(exc).__name__}")
                if type(exc).__name__ == "BadRequestError" and any(t.strict for t in tools) and "strict" in str(exc):
                    # the provider rejected the strict tool schema: keep the same schema unenforced (the verifier
                    # still validates every decision) for this and later calls
                    tools = [ToolSpec(t.name, t.description, t.schema, False) for t in tools]
                    self.strict_rejected = True
                    body = self.fmt.request_body(self.model, system, tools, messages, self.max_tokens, self.effort)
                continue
            rec.call_ids.append(resp.call_id)
            log.append(resp.call_id)
            try:
                return self.fmt.parse(resp.body), rec
            except MalformedOutput as exc:
                rec.failures.append(f"malformed:{exc}")
                continue
        raise LLMFailed("LLM call failed after retries: " + ", ".join(rec.failures), rec)


def dumps(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str, sort_keys=True)
