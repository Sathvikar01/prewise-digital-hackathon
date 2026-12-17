"""Repository guards run in CI and locally (python scripts/guards.py). Exit 1 on any finding.

1. Secret scan: common credential patterns in tracked files.
2. Holdout protection: no plaintext holdout file is tracked; ciphertext hash matches the manifest.
3. Independence: prewise_eval imports only prewise_contracts (never production code); no production
   package imports prewise_eval or reads eval/data.
4. Isolation (code review B1): production code may not use the introspection routes through which code in the
   harness's process could reach harness objects: gc, inspect, ctypes/cffi, _posixsubprocess, sys._getframe and
   the frame/closure attributes (f_back, f_locals, __closure__, __globals__, ...), named directly or as strings.
   Only production packages are scanned (src/<pkg> for pkg in PRODUCTION_PACKAGES); the evaluator, the contracts
   and the tests may introspect.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"), re.compile(r"sk-[A-Za-z0-9]{32,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"), re.compile(r"ghp_[A-Za-z0-9]{36}"), re.compile(r"github_pat_[A-Za-z0-9_]{40,}"),
    re.compile(r"eyJhbGciOi[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}"),  # JWT (e.g. Supabase keys)
    re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{50,}"),
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
PRODUCTION_PACKAGES = ["prewise"]  # created in Phase 3
DATA_SUFFIXES = {".jsonl", ".json", ".csv", ".tsv", ".yaml", ".yml", ".txt", ".parquet", ".pkl", ".db", ".sqlite"}
DYNAMIC_IMPORT = re.compile(r"""(importlib\.import_module|__import__|import_module|runpy\.|spec_from_file_location)\s*\(\s*[fbr]?["']([\w.]+)""")


def tracked_files() -> list[Path]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [ROOT / p for p in out.splitlines() if p]


def scan_secrets(files: list[Path]) -> list[str]:
    findings = []
    for f in files:
        if f.suffix in {".age", ".png", ".jpg"} or not f.is_file():
            continue
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                findings.append(f"secret-like pattern {pat.pattern!r} in {f.relative_to(ROOT)}")
    return findings


def _check_fingerprints(f: Path) -> list[str]:
    """The leakage scan's shingle fingerprints may be tracked only if they are keyed (HMAC-SHA256, dataset audit
    B1) and hold nothing but 64-hex digests."""
    try:
        d = json.loads(f.read_text())
        ok = (set(d) == {"scheme", "shingle_words", "cases", "key_check", "fingerprints"}
              and d["scheme"] == "hmac-sha256" and isinstance(d["fingerprints"], list)
              and isinstance(d["key_check"], str) and re.fullmatch(r"[0-9a-f]{64}", d["key_check"])
              and all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in d["fingerprints"]))
    except (ValueError, TypeError, KeyError):
        ok = False
    return [] if ok else [f"holdout fingerprint file is not keyed HMAC-SHA256 digests only: {f.relative_to(ROOT)}"]


EXPOSURE_REASONS = {"fingerprint_inversion", "label_in_history", "twin_of_exposed", "label_profile_of_retired",
                    "scenario_pointer_in_history", "withdrawn_replacement"}


def _check_exposure(f: Path) -> list[str]:
    """eval/holdout_retired.json may hold only holdout case ids and reason codes (no content, no labels)."""
    try:
        d = json.loads(f.read_text())
        ok = (set(d) <= {"version", "note", "cases"} and isinstance(d["cases"], dict)
              and all(re.fullmatch(r"H\d{3}", k) and isinstance(v, list) and v and set(v) <= EXPOSURE_REASONS
                      for k, v in d["cases"].items())
              and len(str(d.get("note", ""))) <= 600)
    except (ValueError, TypeError, KeyError):
        ok = False
    return [] if ok else [f"holdout retired list holds something other than case ids and reason codes: {f.relative_to(ROOT)}"]


_HOLDOUT_RECORD = [re.compile(r'"(?:case_?id|id)"\s*:\s*"h[\s_-]?\d{3}"', re.I),
                   re.compile(r'"split"\s*:\s*"hold[\s_-]*out"', re.I)]


def check_holdout(files: list[Path]) -> list[str]:
    findings = []
    for f in files:
        rel = f.relative_to(ROOT).as_posix()
        is_data = f.suffix in DATA_SUFFIXES
        if rel == "eval/holdout_fingerprints.json":    # keyed digests only: verify, then allow
            findings += _check_fingerprints(f)
            continue
        if rel == "eval/holdout_retired.json":         # case ids and reason codes only: verify, then allow
            findings += _check_exposure(f)
            continue
        if (is_data and "holdout" in f.name.lower()
                and not (rel.endswith("holdout_recipient.txt") or rel.endswith("holdout_stats.json"))):
            findings.append(f"possible plaintext holdout data file tracked: {rel}")
        if f.is_file() and f.suffix in {".jsonl", ".json"}:
            try:
                txt = f.read_text(errors="ignore")
            except OSError:
                continue
            if any(r.search(txt) for r in _HOLDOUT_RECORD):
                findings.append(f"holdout case content in tracked file: {rel}")
    manifest = ROOT / "eval" / "MANIFEST.json"
    cipher = ROOT / "eval" / "data" / "holdout.jsonl.age"
    if manifest.exists() and cipher.exists():
        m = json.loads(manifest.read_text())
        want = m.get("files", {}).get("eval/data/holdout.jsonl.age")
        got = hashlib.sha256(cipher.read_bytes()).hexdigest()
        if want and want != got:
            findings.append("holdout ciphertext hash differs from eval/MANIFEST.json")
    return findings


# Provider SDKs and raw HTTP clients: production may reach a model only through WorldPorts.llm (the harness
# gateway, docs/02 §10.3). Only the adapter that implements the gateway transport for live runs may import them.
PROVIDER_SDKS = {"anthropic", "openai", "httpx", "requests", "urllib3", "aiohttp", "google", "boto3", "botocore",
                 "litellm", "mistralai", "cohere", "groq", "vertexai", "together", "replicate", "huggingface_hub",
                 "ollama", "transformers", "langchain", "langchain_core", "langchain_community", "langchain_openai",
                 "langchain_anthropic", "llama_index", "websocket", "websockets", "pycurl", "grpc"}
# stdlib network modules (dotted prefixes): raw sockets and HTTP clients are as good as an SDK
NETWORK_STDLIB = ("urllib.request", "http.client", "socket", "ssl", "asyncio.streams", "ftplib", "smtplib", "xmlrpc")
GATEWAY_ADAPTERS = {"llm_adapter.py"}
# introspection routes into the harness (review B1); see netguard.py for the runtime side
INTROSPECTION_MODULES = {"gc", "inspect", "ctypes", "_ctypes", "cffi", "_posixsubprocess", "_testcapi", "_testinternalcapi"}
INTROSPECTION_NAMES = re.compile(
    r"\b(_getframe|_current_frames|settrace|setprofile|addaudithook|f_back|f_locals|f_globals|f_builtins|tb_frame|"
    r"gi_frame|cr_frame|ag_frame|__closure__|__globals__|cell_contents|_fork_exec|fork_exec)\b")
# the adapter may be wired in only at the composition root, which passes it to the harness gateway as its
# transport; every other module reaches the model through WorldPorts.llm (review R3-10)
COMPOSITION_ROOTS = {"driver.py", "llm_adapter.py"}


def imports_of(path: Path) -> set[str]:
    """Static imports plus string-literal dynamic imports (importlib.import_module("x"), __import__("x"))."""
    text = path.read_text()
    tree = ast.parse(text, filename=str(path))
    mods = {m.group(2).split(".")[0] for m in DYNAMIC_IMPORT.finditer(text)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods.add(node.module.split(".")[0])
    return mods


def full_imports_of(path: Path) -> set[str]:
    """Dotted names of absolute imports, plus relative imports as '.<module>' (e.g. '.llm_adapter')."""
    tree = ast.parse(path.read_text(), filename=str(path))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = ("." if node.level else "") + (node.module or "")
            out.add(base)
            out.update(f"{base}.{a.name}" if node.module else f".{a.name}" for a in node.names)
    return out


def check_independence() -> list[str]:
    findings = []
    for f in (ROOT / "src" / "prewise_eval").rglob("*.py"):
        bad = imports_of(f) & set(PRODUCTION_PACKAGES)
        if bad:
            findings.append(f"evaluator imports production code {bad}: {f.relative_to(ROOT)}")
        if re.search(r"subprocess|os\.system", f.read_text()) and "prewise." in f.read_text():
            findings.append(f"evaluator may launch production code via a subprocess: {f.relative_to(ROOT)}")
    for pkg in PRODUCTION_PACKAGES:
        base = ROOT / "src" / pkg
        if not base.exists():
            continue
        for f in base.rglob("*.py"):
            rel = f.relative_to(base).as_posix()
            full = full_imports_of(f)
            sdk = (imports_of(f) & PROVIDER_SDKS) | {m for m in full if m.startswith(NETWORK_STDLIB)}
            if sdk and rel not in GATEWAY_ADAPTERS:
                findings.append(f"production calls a model provider outside the gateway adapter {sorted(sdk)}: {f.relative_to(ROOT)}")
            if rel not in COMPOSITION_ROOTS and any(m.split(".")[-1] == "llm_adapter" or ".llm_adapter." in m + "."
                                                    for m in full):
                findings.append(f"production imports the LLM adapter outside the composition root: {f.relative_to(ROOT)}")
            if "prewise_eval" in imports_of(f):
                findings.append(f"production imports the evaluator: {f.relative_to(ROOT)}")
            intro = sorted(imports_of(f) & INTROSPECTION_MODULES) + sorted(set(INTROSPECTION_NAMES.findall(f.read_text())))
            if intro:
                findings.append(f"production uses introspection that can reach harness state {intro}: {f.relative_to(ROOT)}")
            if re.search(r"eval/data|holdout", f.read_text()):
                findings.append(f"production references evaluation data: {f.relative_to(ROOT)}")
    for f in (ROOT / "src" / "prewise_contracts").rglob("*.py"):
        if imports_of(f) & ({"prewise_eval"} | set(PRODUCTION_PACKAGES)):
            findings.append(f"contracts import a consumer: {f.relative_to(ROOT)}")
    return findings


def main() -> int:
    files = tracked_files()
    findings = scan_secrets(files) + check_holdout(files) + check_independence()
    for x in findings:
        print("GUARD FAIL:", x)
    print(f"guards: {len(files)} tracked files checked, {len(findings)} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
