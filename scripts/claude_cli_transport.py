"""Messages-API transport backed by the Claude Code CLI (`claude -p`).

Why this exists
- The frozen harness gateway forwards each pipeline request body to a *transport*. Its built-in `live` transport uses
  the Anthropic SDK and needs `ANTHROPIC_API_KEY`. In the cloud environment this project was built in, no API key can
  be supplied to a running session, but the pre-installed, authenticated Claude Code CLI is available. This module is a
  transport that answers Messages-API request bodies by running one non-interactive `claude -p` turn per call.
- It is loaded by `scripts/run_parallel.py --transport py:claude_cli_transport:transport` (PYTHONPATH=scripts). No
  frozen harness file is changed: the gateway still meters tokens, latency and cost, injects faults and checks audit
  records exactly as it does for the SDK transport.

Fidelity (stated in every report that uses it)
- Tool use is *emulated*: the tool definitions and a JSON reply protocol are appended to the system prompt, the
  conversation (user text, earlier tool calls, tool results) is rendered as a transcript, and the model's JSON reply
  is converted back into Messages-API `tool_use` blocks. `strict` schemas are therefore not enforced by the provider;
  the pipeline's verifier validates every field regardless.
- `model` and `output_config.effort` are passed to the CLI (`--model`, `--effort`). The served model is read back from
  the CLI's `modelUsage` and reported in the response body.
- Token counts come from the CLI's `usage` (input, output, cache read, cache creation), so the gateway prices them
  with `eval/pricing.yaml` like any other call. Latency includes CLI start-up (~1-2 s per call), so it overstates the
  latency of a direct API call; reports say so.
- Malformed-output repair: a reply that attempts a tool call but is not valid JSON is sent back to the model with the
  exact parse error, at most MAX_REPAIRS (2) times; tokens of every attempt are summed into the call's usage. (Added in
  Phase 4 after D029: the native API's strict tool schemas guarantee valid JSON, this emulation did not.)
- A CLI error, timeout or unparseable reply raises, which the gateway records as an LLM error and the pipeline treats
  as a provider failure (bounded retries, then R6 human review).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
from typing import Any

CLAUDE_BIN = os.environ.get("PREWISE_CLAUDE_BIN", "claude")
TIMEOUT_S = float(os.environ.get("PREWISE_CLI_TIMEOUT", "150"))
_CWD = tempfile.mkdtemp(prefix="prewise-cli-")          # empty working dir: no project files or CLAUDE.md
_LOCK = threading.Lock()
STATS = {"calls": 0, "errors": 0, "unparsed": 0, "repairs": 0}
MAX_REPAIRS = int(os.environ.get("PREWISE_CLI_MAX_REPAIRS", "2"))

PROTOCOL = """

# Tool-calling protocol (transport adapter)
You have the tools listed below. You call them by replying with ONE JSON object and nothing else (no prose before or
after it, no code fences):
{"text": "<optional short note>", "tool_calls": [{"name": "<tool name>", "input": {<arguments matching the tool's input schema>}}]}
- "tool_calls" may hold several independent calls; they run in order and you receive all their results next turn.
- To finish, call submit_decision. Its input must match its schema exactly.
- Tool results arrive in the next user turn, labelled with the call id and tool name.

# Tools
"""


def _system_text(system: Any) -> str:
    if isinstance(system, str):
        return system
    return "\n\n".join(b.get("text", "") for b in system or [] if isinstance(b, dict))


def _render_tools(tools: list[dict[str, Any]]) -> str:
    out = []
    for t in tools:
        out.append(f"## {t['name']}\n{t.get('description', '')}\nInput schema (JSON Schema):\n"
                   + json.dumps(t.get("input_schema", {}), ensure_ascii=False, separators=(",", ":")))
    return "\n\n".join(out)


def _render_block(b: dict[str, Any], names: dict[str, str]) -> str:
    t = b.get("type")
    if t == "text":
        return b.get("text", "")
    if t == "tool_use":
        names[b.get("id", "")] = b.get("name", "")
        return json.dumps({"id": b.get("id"), "name": b.get("name"), "input": b.get("input")}, ensure_ascii=False)
    if t == "tool_result":
        content = b.get("content")
        if isinstance(content, list):
            content = "\n".join(x.get("text", "") for x in content if isinstance(x, dict))
        err = " (ERROR)" if b.get("is_error") else ""
        return f"[tool_result for {b.get('tool_use_id')} {names.get(b.get('tool_use_id', ''), '')}{err}]\n{content}"
    return ""


def _render_messages(messages: list[dict[str, Any]]) -> str:
    names: dict[str, str] = {}
    parts = []
    for m in messages:
        content = m.get("content")
        if isinstance(content, str):
            body = content
        else:
            body = "\n".join(_render_block(b, names) for b in content or [] if isinstance(b, dict))
        if m.get("role") == "assistant":
            parts.append("=== YOUR EARLIER REPLY (tool calls) ===\n" + body)
        else:
            parts.append("=== USER ===\n" + body)
    parts.append("=== NOW ===\nReply with the single JSON object described in the tool-calling protocol.")
    return "\n\n".join(parts)


def _run(cmd: list[str], prompt: str) -> tuple[dict[str, Any], dict[str, int]]:
    """One `claude -p` call: the CLI's JSON result and its token usage. Raises on CLI failure (the gateway retries)."""
    with _LOCK:
        STATS["calls"] += 1
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT_S, cwd=_CWD)
    except subprocess.TimeoutExpired as exc:
        with _LOCK:
            STATS["errors"] += 1
        raise TimeoutError(f"claude CLI timed out after {TIMEOUT_S}s") from exc
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        with _LOCK:
            STATS["errors"] += 1
        raise RuntimeError(f"claude CLI returned non-JSON (exit {proc.returncode})") from exc
    if out.get("is_error"):
        with _LOCK:
            STATS["errors"] += 1
        raise RuntimeError(f"claude CLI error: {str(out.get('result'))[:200]}")
    u = out.get("usage") or {}
    usage = {"input_tokens": int(u.get("input_tokens", 0) or 0), "output_tokens": int(u.get("output_tokens", 0) or 0),
             "cache_read_input_tokens": int(u.get("cache_read_input_tokens", 0) or 0),
             "cache_creation_input_tokens": int(u.get("cache_creation_input_tokens", 0) or 0)}
    return out, usage


def _looks_like_tool_reply(text: str) -> bool:
    return "tool_calls" in text or text.strip().startswith(("{", "```"))


def _json_error(text: str) -> str:
    try:
        json.loads(_FENCE.sub("", text.strip()))
        return "it is JSON but not one object with a tool_calls list"
    except json.JSONDecodeError as exc:
        return f"{exc.msg} at character {exc.pos}"


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)


def _extract_json(text: str) -> dict[str, Any] | None:
    s = _FENCE.sub("", text.strip())
    try:
        d = json.loads(s)
        return d if isinstance(d, dict) else None
    except json.JSONDecodeError:
        pass
    start = s.find("{")                                   # first balanced object in the reply
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(s)):
            c = s[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        d = json.loads(s[start:i + 1])
                        if isinstance(d, dict) and "tool_calls" in d:
                            return d
                    except json.JSONDecodeError:
                        pass
                    break
        start = s.find("{", start + 1)
    return None


def transport(body: dict[str, Any]) -> dict[str, Any]:
    model = str(body.get("model", "claude-haiku-5-5"))
    effort = (body.get("output_config") or {}).get("effort")
    tools = body.get("tools") or []
    system = _system_text(body.get("system")) + (PROTOCOL + _render_tools(tools) if tools else "")
    prompt = _render_messages(body.get("messages") or [])
    cmd = [CLAUDE_BIN, "-p", "--model", model, "--output-format", "json", "--tools", "",
           "--system-prompt", system, "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"]
    if effort:
        cmd += ["--effort", str(effort)]
    out, usage = _run(cmd, prompt)
    text = str(out.get("result") or "")
    parsed = _extract_json(text) if tools else None
    for _ in range(MAX_REPAIRS if tools else 0):            # malformed-output repair (emulates strict tool use)
        if parsed is not None or not _looks_like_tool_reply(text):
            break
        with _LOCK:
            STATS["repairs"] += 1
        repair = (prompt + "\n\n=== YOUR LAST REPLY (not valid JSON, so it was not executed) ===\n" + text
                  + "\n\n=== USER ===\nThat reply is not valid JSON: " + _json_error(text) + ". Send the same content "
                  "again as ONE valid JSON object following the tool-calling protocol (check every bracket).")
        out, u2 = _run(cmd, repair)
        usage = {k: usage[k] + u2[k] for k in usage}
        text = str(out.get("result") or "")
        parsed = _extract_json(text)
    served = next(iter(out.get("modelUsage") or {}), model)
    n_prev = sum(1 for m in body.get("messages") or [] if m.get("role") == "assistant")
    content: list[dict[str, Any]] = []
    if parsed is None:
        if tools:
            with _LOCK:
                STATS["unparsed"] += 1
        content.append({"type": "text", "text": text})
        stop = "end_turn"
    else:
        note = parsed.get("text")
        if isinstance(note, str) and note.strip():
            content.append({"type": "text", "text": note})
        calls = parsed.get("tool_calls") or []
        for i, c in enumerate(calls if isinstance(calls, list) else []):
            if isinstance(c, dict) and isinstance(c.get("name"), str):
                inp = c.get("input")
                content.append({"type": "tool_use", "id": f"toolu_{n_prev:02d}_{i:02d}", "name": c["name"],
                                "input": inp if isinstance(inp, dict) else {}})
        stop = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
        if not content:
            content.append({"type": "text", "text": ""})
    return {"id": f"cli-{out.get('session_id', '')}", "type": "message", "role": "assistant", "model": served,
            "content": content, "stop_reason": stop, "usage": usage,
            "transport": {"kind": "claude_cli", "duration_api_ms": out.get("duration_api_ms"),
                          "cost_usd_reported": out.get("total_cost_usd")}}
