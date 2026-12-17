"""Holdout sealing and leakage scanning.

Sealing encrypts the holdout JSONL to an age X25519 recipient (the identity is held by the human approver, never
committed) and writes salt-free SHA-256 fingerprints of 8-word shingles of every holdout lead text. A fingerprint
can only confirm text one already has; it cannot be inverted into the text.

The scan checks the files given (by default every git-tracked file) for:
  - plaintext holdout records (JSON lines with "split": "holdout"),
  - an age secret key,
  - shingles matching the holdout fingerprints (copied or paraphrase-close holdout text, e.g. in a prompt, a
    log or a recorded LLM cassette),
  - a sealed file that is not age ciphertext.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable

from prewise_contracts.case import Case

from .data import HOLDOUT_CIPHER, parse_cases

ROOT = Path(__file__).resolve().parents[2]
FINGERPRINTS = ROOT / "eval" / "holdout_fingerprints.json"
RECIPIENT = ROOT / "eval" / "keys" / "holdout_recipient.txt"
SHINGLE = 8
_TOKEN = re.compile(r"\w+", re.UNICODE)
_SECRET = re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{20,}")
_HOLDOUT_LINE = re.compile(r'"split"\s*:\s*"holdout"')


def _tokens(text: str) -> list[str]:
    return [t.casefold() for t in _TOKEN.findall(text)]


def shingles(text: str, k: int = SHINGLE) -> set[str]:
    toks = _tokens(text)
    return {hashlib.sha256(" ".join(toks[i:i + k]).encode()).hexdigest() for i in range(len(toks) - k + 1)}


def case_texts(c: Case) -> list[str]:
    out = []
    for e in c.events:
        out += [v for v in _strings(e.payload) if len(_tokens(v)) >= SHINGLE]
    out += [r.text for r in c.replies if r.text and len(_tokens(r.text)) >= SHINGLE]
    return out


def _strings(x: Any) -> Iterable[str]:
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def fingerprints(cases: list[Case]) -> list[str]:
    return sorted({h for c in cases for t in case_texts(c) for h in shingles(t)})


def overlap(a: list[Case], b: list[Case]) -> list[tuple[str, str, float]]:
    """Near-duplicate pairs across two splits: (a case, b case, Jaccard of shingle sets) with Jaccard >= 0.2."""
    sa = {c.case_id: set().union(*[shingles(t) for t in case_texts(c)] or [set()]) for c in a}
    sb = {c.case_id: set().union(*[shingles(t) for t in case_texts(c)] or [set()]) for c in b}
    out = []
    for ia, xa in sa.items():
        for ib, xb in sb.items():
            if xa and xb:
                j = len(xa & xb) / len(xa | xb)
                if j >= 0.2:
                    out.append((ia, ib, round(j, 3)))
    return sorted(out, key=lambda r: -r[2])


def seal(plaintext: Path, recipient: str, cipher: Path = HOLDOUT_CIPHER) -> dict[str, Any]:
    age = shutil.which("age")
    if not age:
        raise RuntimeError("the `age` binary is required")
    cases = parse_cases(plaintext.read_text(encoding="utf-8"))
    if any(c.split != "holdout" for c in cases):
        raise ValueError("every sealed case must have split 'holdout'")
    cipher.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([age, "-r", recipient, "-o", str(cipher), str(plaintext)], check=True)
    fps = fingerprints(cases)
    FINGERPRINTS.write_text(json.dumps({"shingle_words": SHINGLE, "cases": len(cases), "fingerprints": fps}, indent=0) + "\n")
    RECIPIENT.parent.mkdir(parents=True, exist_ok=True)
    RECIPIENT.write_text(recipient.strip() + "\n")
    return {"cases": len(cases), "fingerprints": len(fps), "cipher": str(cipher),
            "cipher_sha256": hashlib.sha256(cipher.read_bytes()).hexdigest()}


def tracked_files(root: Path = ROOT) -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout.decode()
    return [root / p for p in out.split("\0") if p]


def scan(paths: list[Path] | None = None, fingerprint_file: Path = FINGERPRINTS,
         cipher: Path = HOLDOUT_CIPHER, min_hits: int = 2) -> list[str]:
    fps: set[str] = set()
    if fingerprint_file.exists():
        fps = set(json.loads(fingerprint_file.read_text())["fingerprints"])
    findings = []
    if cipher.exists() and not cipher.read_bytes().startswith(b"age-encryption.org/v1"):
        findings.append(f"{cipher}: sealed holdout is not age ciphertext")
    for p in paths if paths is not None else tracked_files():
        if not p.is_file() or p.resolve() in (fingerprint_file.resolve(), cipher.resolve()):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = p.relative_to(ROOT) if p.is_relative_to(ROOT) else p
        if _SECRET.search(text):
            findings.append(f"{rel}: contains an age secret key")
        if any(_HOLDOUT_LINE.search(line) for line in text.splitlines() if line.lstrip().startswith("{")):
            findings.append(f"{rel}: contains plaintext holdout records")
        if fps:
            hits = len(shingles(text) & fps)
            if hits >= min_hits:
                findings.append(f"{rel}: {hits} shingles match holdout text")
    return findings
