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
HARNESS_VERSION = "harness-1.2.0"
# Everything a result depends on, except production tunables (config/tunables.yaml), which the pipeline under
# test may change between runs without changing what the results mean. Every TRACKED file must exist: `write`
# refuses and `check` fails when one is missing (audit m11; no silent skips).
TRACKED = [
    "eval/data/dev.jsonl", "eval/data/holdout.jsonl.age", "eval/keys/holdout_recipient.txt",
    "eval/holdout_fingerprints.json", "eval/holdout_retired.json", "eval/holdout_stats.json", "eval/keys/fingerprint_key.age",
    "eval/pricing.yaml",
    "tests/fixtures/cases.jsonl",
    "config/business_profile.yaml", "config/rubric.yaml", "config/policy.yaml", "config/templates.yaml",
    "config/transitions.yaml", "docs/labelling_guide.md",
    # the guards, the evaluator mutation runner and CI decide what "passes"; pyproject and the lock pin dependencies
    "scripts/guards.py", "scripts/mutate_evaluator.py", "pyproject.toml", "requirements.lock",
    ".github/workflows/ci.yml",
]
# Hashed when present and recorded as absent otherwise, so creating, changing or deleting one changes the manifest.
OPTIONAL: list[str] = []
# Directory trees hashed file by file: every file of the code packages (not only *.py: py.typed and any data file
# count too), and the test suite's Python files (the tests decide what the evaluator mutation score means).
CODE_DIRS = ["src/prewise_contracts", "src/prewise_eval"]
TEST_DIRS = ["tests"]


class ManifestError(RuntimeError):
    pass


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _tree_files(rel_dir: str, pattern: str) -> list[Path]:
    return sorted(p for p in (ROOT / rel_dir).rglob(pattern)
                  if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")


def tree_hash(rel_dir: str, pattern: str = "*") -> str:
    h = hashlib.sha256()
    for p in _tree_files(rel_dir, pattern):
        h.update(p.relative_to(ROOT).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def missing() -> list[str]:
    return [rel for rel in TRACKED if not (ROOT / rel).exists()]


def compute() -> dict[str, Any]:
    files: dict[str, str | None] = {rel: _sha(ROOT / rel) for rel in TRACKED if (ROOT / rel).exists()}
    files |= {rel: _sha(ROOT / rel) if (ROOT / rel).exists() else None for rel in OPTIONAL}
    code = {d: tree_hash(d) for d in CODE_DIRS} | {d: tree_hash(d, "*.py") for d in TEST_DIRS}
    body = {"harness_version": HARNESS_VERSION, "contracts_version": CONTRACTS_VERSION, "files": files, "code": code}
    body["manifest_hash"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return body


def write(amendment_note: str | None = None) -> dict[str, Any]:
    gone = missing()
    if gone:
        raise ManifestError(f"tracked files are missing, refusing to write the manifest: {', '.join(gone)}")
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
    diffs = [f"missing file {k}" for k in missing()]
    diffs += [f"file {k}" for k in sorted(set(saved["files"]) | set(cur["files"]))
              if saved["files"].get(k) != cur["files"].get(k) and k not in missing()]
    diffs += [f"code {k}" for k in sorted(set(saved["code"]) | set(cur["code"])) if saved["code"].get(k) != cur["code"].get(k)]
    if saved.get("harness_version") != cur["harness_version"]:
        diffs.append(f"harness_version {saved.get('harness_version')} -> {cur['harness_version']}")
    return (not diffs), diffs


def current_hash() -> str:
    return compute()["manifest_hash"]
