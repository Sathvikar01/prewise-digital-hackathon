"""The Claude Code CLI transport adapter (scripts/claude_cli_transport.py): malformed-output repair, offline.

A fake `claude` binary answers with a tool reply that is not valid JSON (a miscounted bracket, as seen live in D029);
the adapter must send the parse error back and turn the repaired reply into a tool_use block, summing the usage of
both attempts. A reply that stays broken after the bounded repairs comes back as text (the agent then handles it)."""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

FAKE = '''#!{py}
import sys, json
prompt = sys.stdin.read()
fixed = "not valid JSON" in prompt and {repairable}
res = '{{"text":"","tool_calls":[{{"name":"submit_decision","input":{{"ok":true}}}}]' + ("}}" if fixed else "]}}")
print(json.dumps({{"result": res, "usage": {{"input_tokens": 10, "output_tokens": 5}}, "modelUsage": {{"m-served": {{}}}},
                  "session_id": "s"}}))
'''
BODY = {"model": "m", "tools": [{"name": "submit_decision", "description": "d", "input_schema": {}}],
        "messages": [{"role": "user", "content": "hi"}]}


def _transport(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repairable: bool):
    exe = tmp_path / "claude"
    exe.write_text(FAKE.format(py=sys.executable, repairable=repairable))
    exe.chmod(0o755)
    monkeypatch.setenv("PREWISE_CLAUDE_BIN", str(exe))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import claude_cli_transport
    return importlib.reload(claude_cli_transport)


def test_malformed_tool_reply_is_repaired_with_the_parse_error(tmp_path, monkeypatch):
    t = _transport(tmp_path, monkeypatch, repairable=True)
    r = t.transport(json.loads(json.dumps(BODY)))
    assert r["stop_reason"] == "tool_use" and r["content"][0]["name"] == "submit_decision"
    assert r["usage"]["input_tokens"] == 20 and r["usage"]["output_tokens"] == 10      # both attempts metered
    assert t.STATS["repairs"] == 1 and r["model"] == "m-served"


def test_repairs_are_bounded(tmp_path, monkeypatch):
    t = _transport(tmp_path, monkeypatch, repairable=False)
    r = t.transport(json.loads(json.dumps(BODY)))
    assert r["stop_reason"] == "end_turn" and t.STATS["repairs"] == t.MAX_REPAIRS
    assert t.STATS["calls"] == 1 + t.MAX_REPAIRS
