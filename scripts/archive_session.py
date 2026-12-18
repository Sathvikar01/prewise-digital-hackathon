"""Archive this session's agent records (Phase 4-5) from the local Claude Code transcript into docs/logs/archive/phase4.

Writes subagents.md (every Agent launch: description, isolation, full prompt; every subagent's final hand-back, verbatim)
and agent_responses.md (every text block the main agent wrote, in order). Applies the archive's redaction rules: the
user's e-mail address and anything shaped like a secret are replaced; holdout content never entered this session.

    python scripts/archive_session.py TRANSCRIPT.jsonl --since 2026-12-17T17:44 [--redact-email ADDRESS]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SECRET = re.compile(r"(sk-ant-[A-Za-z0-9_-]{8,}|AGE-SECRET-KEY-[A-Z0-9]+|ghp_[A-Za-z0-9]{20,}|xox[bp]-[A-Za-z0-9-]+)")
TRACKS = {"P4 track 1": "track 1", "P4 track 2": "track 2", "P4 track 3": "track 3", "P4 track 4": "track 4"}


def redact(t: str, email: str | None) -> str:
    t = SECRET.sub("[REDACTED-SECRET]", t)
    return t.replace(email, "[REDACTED-EMAIL]") if email else t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--since", required=True)
    ap.add_argument("--redact-email")
    ap.add_argument("--out", default="docs/logs/archive/phase4")
    a = ap.parse_args()
    launches, responses, handbacks, ids = [], [], {}, {}
    for line in open(a.transcript, encoding="utf-8"):
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = e.get("timestamp", "")
        if ts < a.since:
            continue
        c = (e.get("message") or {}).get("content")
        if e.get("type") == "assistant" and isinstance(c, list):
            for b in c:
                if b.get("type") == "text" and b.get("text", "").strip():
                    responses.append((ts, b["text"]))
                if b.get("type") == "tool_use" and b.get("name") == "Agent":
                    launches.append((ts, b["id"], b["input"]))
        if e.get("type") == "user" and isinstance(c, list):           # launch results name the agent id
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    s = json.dumps(b.get("content"))
                    m = re.search(r"agentId: ([0-9a-f]{17})|agent[_ ]id[\"': ]+([0-9a-f]{17})", s)
                    if m:
                        ids[b.get("tool_use_id")] = m.group(1) or m.group(2)
        if "[Subagent hand-back]" in line:
            for m in re.finditer(r'<agent-message from=\\"([0-9a-f]+)\\">(.*?)</agent-message>', line):
                aid = m.group(1)
                if aid not in handbacks:
                    handbacks[aid] = (ts, json.loads('"' + m.group(2) + '"'))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    md = ["# Phase 4-5 subagents (verbatim)", "",
          f"Every subagent launched by the main agent since {a.since} UTC: its full prompt, and its final report as "
          "handed back. Redaction: secrets and the owner's e-mail are replaced; no holdout content entered these "
          "sessions (each brief forbids it). Each research subagent worked in its own git worktree; the common brief "
          "they all read is `docs/logs/phase4/research_brief_common.md`; their own reports are "
          "`docs/logs/phase4/track*_*.md`.", ""]
    for ts, tid, inp in launches:
        aid = ids.get(tid, "unknown")
        md += [f"## {inp.get('description', '?')} (agent `{aid}`)", "",
               f"Launched {ts} · type `{inp.get('subagent_type', 'general-purpose')}` · isolation "
               f"`{inp.get('isolation', 'none')}`", "", "### Prompt", "", "````text", redact(inp.get("prompt", ""), a.redact_email),
               "````", ""]
        if aid in handbacks:
            hts, txt = handbacks.pop(aid)
            md += [f"### Final report ({hts})", "", "````text", redact(txt, a.redact_email), "````", ""]
        else:
            md += ["### Final report", "", "**Missing**: no hand-back found in the transcript.", ""]
    for aid, (hts, txt) in handbacks.items():
        md += [f"## Hand-back from agent `{aid}` (launch not matched)", "", "````text", redact(txt, a.redact_email), "````", ""]
    (out / "subagents.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    rs = ["# Phase 4-5 agent responses (verbatim)", "",
          f"Every text block the main agent wrote since {a.since} UTC, in order. Tool calls and their outputs are not "
          "included (their effects are in git history and the run archives). Text written before a context compaction is "
          "included as recorded in the transcript.", ""]
    for i, (ts, t) in enumerate(responses, 1):
        rs += [f"## R{i} · {ts}", "", redact(t, a.redact_email), ""]
    (out / "agent_responses.md").write_text("\n".join(rs) + "\n", encoding="utf-8")
    print(f"{len(launches)} launches, {len(responses)} responses -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
