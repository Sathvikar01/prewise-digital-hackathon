"""CI guards (scripts/guards.py): independence and gateway-only model access, on throwaway source trees."""
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("guards", Path(__file__).parents[2] / "scripts" / "guards.py")
guards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guards)


def findings(tmp_path, monkeypatch, files: dict[str, str]) -> list[str]:
    for rel, text in files.items():
        p = tmp_path / "src" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    monkeypatch.setattr(guards, "ROOT", tmp_path)
    return guards.check_independence()


@pytest.mark.parametrize("src", [
    "import anthropic", "from openai import OpenAI", "import litellm", "import urllib.request",
    "from http.client import HTTPSConnection", "import socket", "import importlib\nimportlib.import_module('groq')",
])
def test_network_access_outside_the_adapter_is_flagged(tmp_path, monkeypatch, src):
    assert any("outside the gateway adapter" in f for f in findings(tmp_path, monkeypatch, {"prewise/agent.py": src}))


def test_adapter_may_use_the_sdk_and_only_the_root_may_import_it(tmp_path, monkeypatch):
    out = findings(tmp_path, monkeypatch, {
        "prewise/llm_adapter.py": "import anthropic\n",
        "prewise/driver.py": "from .llm_adapter import transport\n",
        "prewise/agent.py": "from . import llm_adapter\n",
        "prewise/tools.py": "from prewise.llm_adapter import transport\n",
    })
    assert sorted(f.split(": ")[-1] for f in out) == ["src/prewise/agent.py", "src/prewise/tools.py"]


def test_evaluator_must_not_import_production(tmp_path, monkeypatch):
    assert any("evaluator imports production" in f
               for f in findings(tmp_path, monkeypatch, {"prewise_eval/x.py": "import prewise.agent\n"}))


def test_production_must_not_reference_eval_data(tmp_path, monkeypatch):
    assert any("evaluation data" in f
               for f in findings(tmp_path, monkeypatch, {"prewise/x.py": "P = 'eval/data/dev.jsonl'\n"}))


def test_holdout_fingerprints_are_allowed_only_as_keyed_digests(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(guards, "ROOT", tmp_path)
    f = tmp_path / "eval" / "holdout_fingerprints.json"
    f.parent.mkdir(parents=True)
    good = {"scheme": "hmac-sha256", "shingle_words": 8, "cases": 1, "key_check": "b" * 64, "fingerprints": ["a" * 64]}
    f.write_text(json.dumps(good))
    assert guards.check_holdout([f]) == []
    f.write_text(json.dumps(dict(good, fingerprints=["a" * 64, "hello world leaked text"])))
    assert any("HMAC" in x for x in guards.check_holdout([f]))
    f.write_text(json.dumps({"shingle_words": 8, "cases": 1, "fingerprints": ["a" * 64]}))   # unkeyed (audit B1)
    assert any("HMAC" in x for x in guards.check_holdout([f]))
    other = tmp_path / "eval" / "holdout_labels.json"
    other.write_text("{}")
    assert any("plaintext holdout" in x for x in guards.check_holdout([other]))


def test_holdout_retired_list_holds_ids_and_reasons_only(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(guards, "ROOT", tmp_path)
    f = tmp_path / "eval" / "holdout_retired.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"version": 1, "note": "n", "cases": {"H905": ["label_in_history"]}}))
    assert guards.check_holdout([f]) == []
    f.write_text(json.dumps({"version": 1, "cases": {"H905": ["authority negated"]}}))
    assert any("retired list" in x for x in guards.check_holdout([f]))
    f.write_text(json.dumps({"version": 1, "cases": {"H905": ["label_in_history"]}, "labels": {"H905": "hot"}}))
    assert any("retired list" in x for x in guards.check_holdout([f]))


@pytest.mark.parametrize("rec", ['{"split": "hold-out"}', '{"case_id": "h917"}', '{"caseId": "H 917"}'])
def test_variant_holdout_records_are_flagged(tmp_path, monkeypatch, rec):
    monkeypatch.setattr(guards, "ROOT", tmp_path)
    f = tmp_path / "notes.json"
    f.write_text(rec)
    assert any("holdout case content" in x for x in guards.check_holdout([f]))


@pytest.mark.parametrize("src", [
    "import gc\ngc.get_referrers(1)", "import inspect", "import ctypes", "from _posixsubprocess import fork_exec",
    "import sys\nsys._getframe(1).f_locals", "def f(g):\n    return g.__closure__[0].cell_contents",
    "x = getattr(f, '__globals__')", "import sys\nframe = sys.exc_info()[2].tb_frame.f_back",
])
def test_production_introspection_is_flagged(tmp_path, monkeypatch, src):
    assert any("introspection" in f for f in findings(tmp_path, monkeypatch, {"prewise/agent.py": src}))


def test_evaluator_may_introspect(tmp_path, monkeypatch):
    assert findings(tmp_path, monkeypatch, {"prewise_eval/x.py": "import gc\nimport inspect\n"}) == []
