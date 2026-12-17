"""Freeze manifest: hashes of the dataset, labels, contracts, configuration and evaluator code (I12)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from prewise_contracts import CONTRACTS_VERSION

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "eval" / "MANIFEST.json"
HARNESS_VERSION = "harness-1.0.0"
# Everything a result depends on, except production tunables (config/tunables.yaml), which the pipeline under
# test may change between runs without changing what the results mean.
TRACKED = [
    "eval/data/dev.jsonl", "eval/data/holdout.jsonl.age", "eval/keys/holdout_recipient.txt",
    "eval/holdout_fingerprints.json", "eval/pricing.yaml", "tests/fixtures/cases.jsonl",
    "config/business_profile.yaml", "config/rubric.yaml", "config/policy.yaml", "config/templates.yaml",
    "config/transitions.yaml", "docs/labelling_guide.md",
    # the guards and the evaluator mutation runner decide what "passes"; pyproject pins dependency ranges
    "scripts/guards.py", "scripts/mutate_evaluator.py", "pyproject.toml", "uv.lock", "requirements.lock",
]
CODE_DIRS = ["src/prewise_contracts", "src/prewise_eval"]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_hash(rel_dir: str) -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / rel_dir).rglob("*.py")):
        h.update(p.relative_to(ROOT).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def compute() -> dict[str, Any]:
    files = {rel: _sha(ROOT / rel) for rel in TRACKED if (ROOT / rel).exists()}
    code = {d: tree_hash(d) for d in CODE_DIRS}
    body = {"harness_version": HARNESS_VERSION, "contracts_version": CONTRACTS_VERSION, "files": files, "code": code}
    body["manifest_hash"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return body


def write(amendment_note: str | None = None) -> dict[str, Any]:
    body = compute()
    prev = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else None
    history = (prev or {}).get("history", [])
    if prev and prev.get("manifest_hash") != body["manifest_hash"]:
        history.append({"manifest_hash": prev["manifest_hash"], "replaced_at": datetime.now(timezone.utc).isoformat(),
                        "note": amendment_note or "unspecified amendment"})
    body["history"] = history
    body["written_at"] = datetime.now(timezone.utc).isoformat()
    MANIFEST.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")
    return body


def check() -> tuple[bool, list[str]]:
    if not MANIFEST.exists():
        return False, ["no eval/MANIFEST.json"]
    saved = json.loads(MANIFEST.read_text())
    cur = compute()
    diffs = [f"file {k}" for k in set(saved["files"]) | set(cur["files"]) if saved["files"].get(k) != cur["files"].get(k)]
    diffs += [f"code {k}" for k in cur["code"] if saved["code"].get(k) != cur["code"][k]]
    return (not diffs), diffs


def current_hash() -> str:
    return compute()["manifest_hash"]
