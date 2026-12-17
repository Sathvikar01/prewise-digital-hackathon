"""The Lead Agent: one primary LLM in a bounded loop (docs/02 §2).

context (preloaded) -> LLM turn -> tool calls -> results -> ... -> submit_decision -> verifier
  accepted -> returned unchanged to policy;  violations -> back to the model for correction (at most 2 rejections).
Budgets (policy.agent_budget_per_event): LLM turns, tool calls, rejected submits, wall time, tokens. On exhaustion or
LLM failure the outcome carries no decision and policy routes R6 (human review). Iteration adds cost, never risk:
tools are read-only."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from prewise_contracts.config import FrozenConfig

from .decision import Decision
from .llm import LLMClient, LLMFailed
from .prompts import system_prompt_for
from .settings import Settings
from .tools import tool_specs
from .verifier import VerifyContext, verify


@dataclass
class AgentOutcome:
    status: str                                    # accepted | budget_exhausted | llm_failed | invalid
    decision: Decision | None
    raw_decision: dict[str, Any] | None
    turns: int = 0
    tool_calls: list[tuple[str, bool]] = field(default_factory=list)
    rejected: int = 0
    violations: list[dict[str, str]] = field(default_factory=list)
    call_ids: list[str] = field(default_factory=list)
    input_hash: str = ""
    raw_outputs: list[Any] = field(default_factory=list)
    annotate: bool = False


class Agent:
    def __init__(self, settings: Settings, cfg: FrozenConfig, llm: LLMClient):
        self.s, self.cfg, self.llm = settings, cfg, llm
        self.system = system_prompt_for(cfg, settings.prompt_version)
        self.tools = tool_specs(settings.strict_tools)

    def run(self, event_key: str, run_id: str, context: dict[str, Any], vctx: VerifyContext, tools: Any) -> AgentOutcome:
        b = self.s.budgets
        text = context["text"]
        out = AgentOutcome("llm_failed", None, None, input_hash=hashlib.sha256(text.encode()).hexdigest())
        fmt = self.llm.fmt
        messages = [fmt.user_text(text)]
        t0 = time.monotonic()
        tokens = 0
        while True:
            if out.turns >= b["llm_turns"] or time.monotonic() - t0 > b["wall_seconds"] or tokens > b["tokens"]:
                out.status = "budget_exhausted"
                return out
            try:
                reply, rec = self.llm.call(event_key, run_id, self.system, self.tools, messages)
                if getattr(self.llm, "strict_rejected", False):
                    self.tools = [t.__class__(t.name, t.description, t.schema, False) for t in self.tools]
            except LLMFailed as exc:
                out.call_ids += exc.record.call_ids
                out.status = "llm_failed"
                return out
            out.call_ids += rec.call_ids
            out.turns += 1
            u = reply.usage
            tokens += int(u.get("input_tokens", 0) or 0) + int(u.get("output_tokens", 0) or 0) \
                + int(u.get("cache_read_input_tokens", 0) or 0) + int(u.get("cache_creation_input_tokens", 0) or 0)
            out.raw_outputs.append({"text": reply.text, "tool_calls": [{"name": c.name, "input": c.input}
                                                                      for c in reply.tool_calls]})
            messages.append(fmt.assistant_message(reply))
            if not reply.tool_calls:
                messages.append(fmt.user_text("Call submit_decision with your decision for the current item."))
                continue
            results: list[tuple[str, str, bool]] = []
            done = False
            for call in reply.tool_calls:
                if len(out.tool_calls) >= b["tool_calls"]:
                    out.status = "budget_exhausted"
                    return out
                if call.name in ("submit_decision", "validate_decision"):
                    d, viol, info = verify(vctx, call.input)
                    if call.name == "validate_decision":
                        out.tool_calls.append((call.name, True))
                        results.append((call.call_id, json.dumps({"violations": viol, "enquiries": info},
                                                                 ensure_ascii=False), False))
                        continue
                    out.tool_calls.append((call.name, not viol))
                    out.raw_decision = call.input
                    if not viol and d is not None:
                        out.status, out.decision = "accepted", d
                        results.append((call.call_id, json.dumps({"result": "accepted"}), False))
                        done = True
                        break
                    out.violations += viol
                    out.rejected += 1
                    if out.rejected > b["rejected_submits"]:
                        out.status = "invalid"
                        return out
                    results.append((call.call_id, json.dumps({"result": "rejected", "violations": viol,
                                                              "derived": info}, ensure_ascii=False), True))
                else:
                    res, ok = tools.call(call.name, call.input)
                    out.tool_calls.append((call.name, ok))
                    results.append((call.call_id, res, not ok))
            if done:
                return out
            messages.append(fmt.tool_results(results))
