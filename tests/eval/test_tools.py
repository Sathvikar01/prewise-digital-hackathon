"""Record/replay transports, holdout sealing and leakage scanning, and the CLI gates (run/compare/regress)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval import cli, leakage
from prewise_eval.analysis import evaluate_case
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case
from prewise_eval.transports import CassetteMiss, RecordingTransport, ReplayTransport, request_key

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
RAW = [json.loads(x) for x in FIXTURES.read_text().splitlines() if x.strip()]
CASES = [Case.model_validate(r) for r in RAW]


def fake_model(body):
    return {"model": "claude-haiku-5-5", "content": [{"type": "text", "text": "{}"}],
            "usage": {"input_tokens": 1000, "output_tokens": 100}}


def test_record_then_replay_reproduces_the_run_at_zero_cost(tmp_path):
    cas = tmp_path / "cassette.jsonl"
    case = CASES[0]
    live = evaluate_case(run_case(case, LabelOracle(case), transport=RecordingTransport(fake_model, cas)))
    assert live["cost"]["cost_usd"] > 0 and cas.exists()
    rep = ReplayTransport(cas, zero_usage=True)
    again = evaluate_case(run_case(case, LabelOracle(case), transport=rep))
    assert rep.misses == 0 and rep.hits == live["cost"]["llm_calls"]
    assert again["cost"]["cost_usd"] == 0
    assert [e["pred_score"] for e in again["enquiries"]] == [e["pred_score"] for e in live["enquiries"]]


def test_replay_refuses_unrecorded_requests(tmp_path):
    cas = tmp_path / "c.jsonl"
    cas.write_text(json.dumps({"key": request_key({"a": 1}), "request": {"a": 1}, "response": {"ok": 1}}) + "\n")
    rep = ReplayTransport(cas)
    assert rep({"a": 1}) == {"ok": 1}
    with pytest.raises(CassetteMiss):
        rep({"a": 2})


@pytest.mark.skipif(not shutil.which("age-keygen"), reason="age not installed")
def test_seal_roundtrip_and_scan(tmp_path, monkeypatch):
    key = tmp_path / "id.txt"
    subprocess.run(["age-keygen", "-o", str(key)], check=True, capture_output=True)
    recipient = next(l.split(": ")[1] for l in key.read_text().splitlines() if l.startswith("# public key"))
    hold = [dict(r, split="holdout", case_id=f"H9{i:02d}") for i, r in enumerate(RAW[:3])]
    plain = tmp_path / "holdout.jsonl"
    plain.write_text("".join(json.dumps(h) + "\n" for h in hold))
    monkeypatch.setattr(leakage, "FINGERPRINTS", tmp_path / "fp.json")
    monkeypatch.setattr(leakage, "RECIPIENT", tmp_path / "recipient.txt")
    cipher = tmp_path / "holdout.jsonl.age"
    out = leakage.seal(plain, recipient, cipher)
    assert out["cases"] == 3 and cipher.read_bytes().startswith(b"age-encryption.org/v1")
    from prewise_eval.data import load_holdout
    assert [c.case_id for c in load_holdout(key, cipher)] == ["H900", "H901", "H902"]
    # a prompt file that quotes holdout text, a plaintext copy and the secret key are all caught
    quote = tmp_path / "prompt.txt"
    quote.write_text("Few-shot example: " + CASES[0].events[0].payload["fields"]["message"])
    clean = tmp_path / "notes.md"
    clean.write_text("Nothing from the holdout here, just ordinary notes about the harness design.")
    f = leakage.scan([quote, plain, key, clean], fingerprint_file=tmp_path / "fp.json", cipher=cipher)
    assert any("prompt.txt" in x and "shingles" in x for x in f)
    assert any("holdout.jsonl" in x and "plaintext" in x for x in f)
    assert any("id.txt" in x and "secret key" in x for x in f)
    assert not any("notes.md" in x for x in f)


def test_overlap_finds_near_duplicates_across_splits():
    a = [CASES[0]]
    b = [Case.model_validate(dict(RAW[0], case_id="H999", split="holdout")), CASES[4]]
    pairs = leakage.overlap(a, b)
    assert pairs and pairs[0][:2] == (CASES[0].case_id, "H999") and pairs[0][2] == 1.0
    assert all(p[1] != CASES[4].case_id for p in pairs)


def test_cli_run_compare_regress(tmp_path, capsys):
    out = tmp_path / "runs"
    assert cli.main(["run", "--pipeline", "oracle", "--out", str(out), "--label", "base"]) == 0
    assert cli.main(["run", "--pipeline", "mutant:M15_extra_follow_up", "--out", str(out), "--label", "cand"]) == 0
    base, cand = sorted(out.iterdir(), key=lambda p: json.loads((p / "results.json").read_text())["meta"]["label"])
    capsys.readouterr()
    assert cli.main(["regress", str(base / "results.json"), str(base / "results.json")]) == 0
    assert cli.main(["regress", str(base / "results.json"), str(cand / "results.json")]) == 1
    assert "violations_total increased" in capsys.readouterr().out
    assert cli.main(["compare", str(base / "results.json"), str(cand / "results.json")]) == 0
    assert cli.main(["report", str(cand / "results.json")]) == 0


def test_cli_holdout_requires_explicit_approval():
    with pytest.raises(SystemExit, match="holdout opens only"):
        cli.main(["run", "--pipeline", "oracle", "--split", "holdout"])


def test_production_factory_never_receives_the_case():
    seen = []
    import sys
    import types
    m = types.ModuleType("_fake_pipeline")
    m.make = lambda *args: seen.append(args) or LabelOracle(CASES[0])
    sys.modules["_fake_pipeline"] = m
    factory = cli._driver_factory("module:_fake_pipeline:make")
    factory(CASES[0])
    assert seen == [()]


def test_strip_removes_every_judgement_and_agreement_is_perfect_on_itself(tmp_path, capsys):
    from prewise_eval.agreement import strip
    s = strip(RAW[0])
    assert not {"labels", "derived", "category", "tags", "description", "rationale", "pairing", "group_id"} & set(s)
    assert cli.main(["label-agreement", str(FIXTURES), str(FIXTURES), "--out", str(tmp_path / "a.json")]) == 0
    rep = json.loads((tmp_path / "a.json").read_text())
    assert rep["summary"]["score_kappa"] == 1.0 and rep["summary"]["cases_full_agreement"] == len(RAW)


def test_manifest_detects_a_changed_tracked_file(tmp_path, monkeypatch):
    from prewise_eval import manifest
    f = tmp_path / "labels.jsonl"
    f.write_text("v1\n")
    monkeypatch.setattr(manifest, "MANIFEST", tmp_path / "MANIFEST.json")
    monkeypatch.setattr(manifest, "TRACKED", [str(f)])
    first = manifest.write("initial")
    assert manifest.check() == (True, [])
    f.write_text("v2\n")
    ok, diffs = manifest.check()
    assert not ok and diffs == [f"file {f}"]
    second = manifest.write("amendment: relabel")
    assert second["manifest_hash"] != first["manifest_hash"]
    assert second["history"][-1]["manifest_hash"] == first["manifest_hash"]
    assert second["history"][-1]["note"] == "amendment: relabel"
