"""Holdout sealing and leakage scanning.

Sealing encrypts the holdout JSONL to an age X25519 recipient (the identity is held by the human approver, never
committed) and writes keyed fingerprints of every 8-word shingle of the holdout lead texts: HMAC-SHA256 under a
random 256-bit fingerprint key. The key is committed only encrypted to the same recipient
(eval/keys/fingerprint_key.age); CI may receive it as the secret PREWISE_FP_KEY if the owner chooses to set one.

Why keyed (dataset audit B1): plain SHA-256 shingle hashes can be inverted by a dictionary search seeded with
public text (the audit recovered 66 of 1741 shingles from repository vocabulary) and work as a membership oracle
for guessed phrases. Without the key a keyed fingerprint supports neither. Whoever holds the key can still test
guessed phrases, so the key is protected like the age identity.

What the scan finds, and what it does not: it is a VERBATIM detector. It flags any run of at least 8 words (case
and punctuation ignored) copied from a holdout text into a scanned file, plaintext holdout records, an age secret
key, and a sealed file that is not age ciphertext. It does not find paraphrases, translations, encodings
(base64, compression), text broken up by inserted words or zero-width characters, or untracked files unless they
are passed explicitly. Labels of holdout cases written in prose are not text matches either; those are kept out
of tracked files by review (docs/logs/phase2/label_review.md §7).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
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
FP_KEY_CIPHER = ROOT / "eval" / "keys" / "fingerprint_key.age"
FP_KEY_ENV = "PREWISE_FP_KEY"
SCHEME = "hmac-sha256"
_KEY_CHECK_MSG = b"prewise holdout fingerprint key check v1"
SHINGLE = 8
# Words: \w plus combining marks, the Indic blocks (Devanagari to Sinhala, dandas excluded) and ZWJ/ZWNJ, so that
# an Indic word with vowel signs or a virama is one token, not several (re-audit D m2).
_TOKEN = re.compile(r"[\w\u0300-\u036f\u0900-\u0963\u0966-\u0dff\u200c\u200d]+", re.UNICODE)
_SECRET = re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{20,}")
_HOLDOUT_LINE = re.compile(r'"split"\s*:\s*"hold[\s_-]*out"|"(?:case_?id|id)"\s*:\s*"h[\s_-]?\d{3}"', re.I)


def _tokens(text: str) -> list[str]:
    return [t.casefold() for t in _TOKEN.findall(text)]


def _shingle_strings(text: str, k: int = SHINGLE) -> set[str]:
    toks = _tokens(text)
    return {" ".join(toks[i:i + k]) for i in range(len(toks) - k + 1)}


def shingles(text: str, k: int = SHINGLE) -> set[str]:
    """Unkeyed shingle digests, for in-memory comparisons only (the dev/holdout overlap check). Never persist
    these for holdout text: use keyed_shingles."""
    return {hashlib.sha256(s.encode()).hexdigest() for s in _shingle_strings(text, k)}


def keyed_shingles(text: str, key: bytes, k: int = SHINGLE) -> set[str]:
    return {hmac.new(key, s.encode(), hashlib.sha256).hexdigest() for s in _shingle_strings(text, k)}


def key_check(key: bytes) -> str:
    return hmac.new(key, _KEY_CHECK_MSG, hashlib.sha256).hexdigest()


def load_fp_key(identity: str | Path | None = None) -> bytes | None:
    """The fingerprint key from $PREWISE_FP_KEY (64 hex digits) or, given the age identity, from
    eval/keys/fingerprint_key.age. None if neither is available."""
    env = os.environ.get(FP_KEY_ENV, "").strip()
    if env:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", env):
            raise ValueError(f"${FP_KEY_ENV} must be 64 hex digits")
        return bytes.fromhex(env)
    if identity and FP_KEY_CIPHER.exists():
        age = shutil.which("age")
        if not age:
            raise RuntimeError("the `age` binary is required")
        out = subprocess.run([age, "-d", "-i", str(identity), str(FP_KEY_CIPHER)], capture_output=True, check=True)
        return bytes.fromhex(out.stdout.decode().strip())
    return None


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


def fingerprints(cases: list[Case], key: bytes) -> list[str]:
    return sorted({h for c in cases for t in case_texts(c) for h in keyed_shingles(t, key)})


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


def seal(plaintext: Path, recipient: str, cipher: Path = HOLDOUT_CIPHER, key: bytes | None = None) -> dict[str, Any]:
    """Encrypt the holdout, write keyed fingerprints and the fingerprint key encrypted to the recipient. A fresh
    key is drawn unless one is given (or set in $PREWISE_FP_KEY). The key itself is never printed or returned."""
    age = shutil.which("age")
    if not age:
        raise RuntimeError("the `age` binary is required")
    cases = parse_cases(plaintext.read_text(encoding="utf-8"))
    if any(c.split != "holdout" for c in cases):
        raise ValueError("every sealed case must have split 'holdout'")
    key = key or load_fp_key() or secrets.token_bytes(32)
    cipher.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([age, "-r", recipient, "-o", str(cipher), str(plaintext)], check=True)
    FP_KEY_CIPHER.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([age, "-r", recipient, "-o", str(FP_KEY_CIPHER)], input=key.hex().encode(), check=True)
    fps = fingerprints(cases, key)
    FINGERPRINTS.write_text(json.dumps({"scheme": SCHEME, "shingle_words": SHINGLE, "cases": len(cases),
                                        "key_check": key_check(key), "fingerprints": fps}, indent=0) + "\n")
    RECIPIENT.write_text(recipient.strip() + "\n")
    return {"cases": len(cases), "fingerprints": len(fps), "cipher": str(cipher),
            "cipher_sha256": hashlib.sha256(cipher.read_bytes()).hexdigest(), "key_check": key_check(key)}


def tracked_files(root: Path = ROOT) -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout.decode()
    return [root / p for p in out.split("\0") if p]


def history_blobs(root: Path = ROOT) -> list[tuple[str, str, bytes]]:
    """Every blob reachable from any ref (all branches, tags, and the HEADs of all worktrees): (blob id, a path it
    had, content). For the controlled pre-freeze verification: holdout text must not appear anywhere in history."""
    lst = subprocess.run(["git", "rev-list", "--all", "--objects"], cwd=root, capture_output=True, check=True,
                         text=True).stdout.splitlines()
    out = []
    for line in lst:
        oid, _, path = line.partition(" ")
        if not path:
            continue
        kind = subprocess.run(["git", "cat-file", "-t", oid], cwd=root, capture_output=True, text=True).stdout.strip()
        if kind == "blob":
            out.append((oid, path, subprocess.run(["git", "cat-file", "blob", oid], cwd=root, capture_output=True,
                                                  check=True).stdout))
    return out


def scan_history(key: bytes, fingerprint_file: Path = FINGERPRINTS, root: Path = ROOT) -> tuple[int, list[str]]:
    """(blobs scanned, findings) over all of git history, with the fingerprint key. Ciphertext and the fingerprint
    files themselves are skipped; binary blobs are skipped."""
    d = json.loads(fingerprint_file.read_text())
    if d.get("scheme") != SCHEME or not hmac.compare_digest(key_check(key), d.get("key_check", "")):
        raise ValueError("fingerprint key does not match a keyed fingerprint file")
    fps = set(d["fingerprints"])
    blobs, findings = 0, []
    for oid, path, raw in history_blobs(root):
        if path.endswith(".age") or path.endswith("holdout_fingerprints.json"):
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        blobs += 1
        if _SECRET.search(text):
            findings.append(f"history {oid[:10]} {path}: contains an age secret key")
        if any(_HOLDOUT_LINE.search(line) for line in text.splitlines() if line.lstrip().startswith("{")):
            findings.append(f"history {oid[:10]} {path}: contains plaintext holdout records")
        hits = len(keyed_shingles(text, key) & fps)
        if hits:
            findings.append(f"history {oid[:10]} {path}: {hits} shingles match holdout text")
    return blobs, findings


def scan(paths: list[Path] | None = None, fingerprint_file: Path = FINGERPRINTS,
         cipher: Path = HOLDOUT_CIPHER, min_hits: int = 1, key: bytes | None = None,
         require_key: bool = False) -> list[str]:
    """Findings for the files given (default: every git-tracked file). One matching shingle (8 consecutive words)
    is a finding. Without the fingerprint key the shingle comparison is skipped (the caller reports that), unless
    `require_key`, which makes the missing key a finding."""
    fps: set[str] = set()
    findings = []
    if fingerprint_file.exists():
        d = json.loads(fingerprint_file.read_text())
        if d.get("scheme") != SCHEME:
            findings.append(f"{fingerprint_file.name}: fingerprints are not keyed ({SCHEME} required)")
        elif key is None:
            if require_key:
                findings.append(f"fingerprint key unavailable (${FP_KEY_ENV} or --fp-key-identity)")
        elif not hmac.compare_digest(key_check(key), d.get("key_check", "")):
            findings.append("fingerprint key does not match the fingerprint file")
        else:
            fps = set(d["fingerprints"])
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
            hits = len(keyed_shingles(text, key) & fps)       # type: ignore[arg-type]
            if hits >= min_hits:
                findings.append(f"{rel}: {hits} shingles match holdout text")
    return findings
