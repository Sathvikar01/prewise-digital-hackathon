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
    rep = ReplayTransport(cas, zero_cost=True)
    again = evaluate_case(run_case(case, LabelOracle(case), transport=rep))
    assert rep.misses == 0 and rep.hits == live["cost"]["llm_calls"]
    assert again["cost"]["cost_usd"] == 0
    # m9: replays keep the recorded token counts (tokens per lead stay comparable); only the price is zero
    assert again["cost"]["input_tokens"] == live["cost"]["input_tokens"] > 0
    assert [e["pred_score"] for e in again["enquiries"]] == [e["pred_score"] for e in live["enquiries"]]


def test_replay_answers_are_independent_copies(tmp_path):
    cas = tmp_path / "c.jsonl"
    cas.write_text(json.dumps({"key": request_key({"a": 1}), "request": {"a": 1},
                               "response": {"content": [{"text": "x"}]}}) + "\n")
    rep = ReplayTransport(cas)
    first = rep({"a": 1})
    first["content"][0]["text"] = "edited by the pipeline"
    assert rep({"a": 1}) == {"content": [{"text": "x"}]}


class _Swallow(LabelOracle):
    """Swallows every exception from the gateway, as a careless pipeline might."""

    def _agent_call(self, run_id):
        try:
            return super()._agent_call(run_id)
        except Exception:
            return False


def test_cassette_miss_is_a_harness_error_not_a_pipeline_failure(tmp_path):
    cas = tmp_path / "empty.jsonl"
    cas.write_text("")
    case = CASES[0]
    for cls in (LabelOracle, _Swallow):
        rep = ReplayTransport(cas, zero_cost=True)
        r = evaluate_case(run_case(case, cls(case), transport=rep))
        assert rep.misses >= 1
        assert r["harness_error"] and "cassette miss" in r["harness_error"] and not r["valid"]
        assert [v["code"] for v in r["violations"]][:1] == ["HARNESS_ERROR"]
    from prewise_eval.aggregate import aggregate
    agg = aggregate([r])
    assert agg["harness_errors"] == [case.case_id] and agg["classification"]["n"] == 0


def test_unpriced_model_is_priced_at_the_dearest_rates_and_flagged():
    from prewise_contracts.driver import LLMCall
    from prewise_eval.pricing import price_call, price_table

    def call(model, tokens):
        return LLMCall(call_id="x", event_scope="e", purpose="p", model=model, prompt_version="v",
                       input_tokens=tokens, output_tokens=tokens, latency_ms=0, outcome="ok")
    dearest = max(m["input"] + m["output"] for m in price_table()["models"].values())
    cost, priced = price_call(call("not-in-the-price-table", 1_000_000))
    assert not priced and cost >= dearest > 0
    assert price_call(call("not-in-the-price-table", 0)) == (0.0, True)

    def unpriced_model(body):
        return {"model": "not-in-the-price-table", "content": [{"type": "text", "text": "{}"}],
                "usage": {"input_tokens": 10, "output_tokens": 10}}
    case = CASES[0]
    r = evaluate_case(run_case(case, LabelOracle(case), transport=unpriced_model))
    assert r["cost"]["unpriced_models"] == ["not-in-the-price-table"] and r["cost"]["cost_usd"] > 0
    from prewise_eval.aggregate import aggregate
    assert aggregate([r])["cost_latency"]["unpriced_models"] == ["not-in-the-price-table"]


def test_record_is_refused_on_the_holdout(tmp_path):
    with pytest.raises(SystemExit, match="record"):
        cli.main(["run", "--pipeline", "oracle", "--split", "holdout", "--identity", str(tmp_path / "id"),
                  "--holdout-run-approved", "--record", str(tmp_path / "c.jsonl")])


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
    monkeypatch.delenv(leakage.FP_KEY_ENV, raising=False)
    monkeypatch.setattr(leakage, "FINGERPRINTS", tmp_path / "fp.json")
    monkeypatch.setattr(leakage, "RECIPIENT", tmp_path / "recipient.txt")
    monkeypatch.setattr(leakage, "FP_KEY_CIPHER", tmp_path / "fp_key.age")
    cipher = tmp_path / "holdout.jsonl.age"
    out = leakage.seal(plain, recipient, cipher)
    assert out["cases"] == 3 and cipher.read_bytes().startswith(b"age-encryption.org/v1")
    assert (tmp_path / "fp_key.age").read_bytes().startswith(b"age-encryption.org/v1")
    from prewise_eval.data import load_holdout
    assert [c.case_id for c in load_holdout(key, cipher)] == ["H900", "H901", "H902"]
    # the fingerprint file is keyed: no plain SHA-256 of any holdout shingle appears in it (audit B1)
    fp = json.loads((tmp_path / "fp.json").read_text())
    msg = CASES[0].events[0].payload["fields"]["message"]
    assert fp["scheme"] == "hmac-sha256" and not (leakage.shingles(msg) & set(fp["fingerprints"]))
    fpkey = leakage.load_fp_key(key)
    assert fpkey and leakage.key_check(fpkey) == fp["key_check"]
    # a prompt file that quotes holdout text (exactly 8 words), a plaintext copy and the secret key are caught
    quote = tmp_path / "prompt.txt"
    quote.write_text("Few-shot example: " + " ".join(msg.split()[:8]))
    clean = tmp_path / "notes.md"
    clean.write_text("Nothing from the holdout here, just ordinary notes about the harness design.")
    files = [quote, plain, key, clean]
    f = leakage.scan(files, fingerprint_file=tmp_path / "fp.json", cipher=cipher, key=fpkey)
    assert any("prompt.txt" in x and "shingles" in x for x in f)
    assert any("holdout.jsonl" in x and "plaintext" in x for x in f)
    assert any("id.txt" in x and "secret key" in x for x in f)
    assert not any("notes.md" in x for x in f)
    # without the key the text comparison is skipped (or is itself a finding); a wrong key is a finding
    nokey = leakage.scan(files, fingerprint_file=tmp_path / "fp.json", cipher=cipher)
    assert not any("shingles" in x for x in nokey) and any("plaintext" in x for x in nokey)
    assert any("key unavailable" in x for x in leakage.scan([clean], fingerprint_file=tmp_path / "fp.json",
                                                            cipher=cipher, require_key=True))
    assert any("does not match" in x for x in leakage.scan([clean], fingerprint_file=tmp_path / "fp.json",
                                                           cipher=cipher, key=b"x" * 32))
    # an unkeyed (legacy) fingerprint file is itself a finding
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"shingle_words": 8, "cases": 1, "fingerprints": sorted(leakage.shingles(msg))}))
    assert any("not keyed" in x for x in leakage.scan([clean], fingerprint_file=legacy, cipher=cipher))


@pytest.mark.parametrize("line", ['{"split": "hold_out", "x": 1}', '{"Split":"HOLDOUT"}', '{"caseId": "h-917"}',
                                  '{"id": "H917", "events": []}'])
def test_scan_catches_variant_holdout_records(tmp_path, line):
    f = tmp_path / "x.jsonl"
    f.write_text(line + "\n")
    assert any("plaintext holdout" in x for x in leakage.scan([f], fingerprint_file=tmp_path / "none.json",
                                                             cipher=tmp_path / "none.age"))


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


def test_manifest_tracks_the_gate_inputs():
    """Review m10: the guards, the mutation runner and the dependency pins decide what passes, so they are hashed."""
    from prewise_eval import manifest
    for rel in ("scripts/guards.py", "scripts/mutate_evaluator.py", "pyproject.toml", "requirements.lock",
                ".github/workflows/ci.yml"):
        assert rel in manifest.TRACKED
    assert "uv.lock" not in manifest.TRACKED and manifest.missing() == []     # audit m11: no silently skipped file
    files = manifest.compute()["files"]
    assert "scripts/guards.py" in files and "scripts/mutate_evaluator.py" in files and "pyproject.toml" in files
    assert ".github/workflows/ci.yml" in files


def test_manifest_hashes_tests_and_non_python_package_files(tmp_path, monkeypatch):
    """Audit m11: tests/**/*.py and every file under the code packages (not only *.py) are hashed, and a missing
    tracked file fails `check` and blocks `write`."""
    from prewise_eval import manifest
    root = tmp_path
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "pkg" / "a.py").write_text("x = 1\n")
    (root / "src" / "pkg" / "py.typed").write_text("")
    (root / "tests").mkdir()
    (root / "tests" / "test_a.py").write_text("def test(): pass\n")
    (root / "t.txt").write_text("v1\n")
    monkeypatch.setattr(manifest, "ROOT", root)
    monkeypatch.setattr(manifest, "MANIFEST", root / "MANIFEST.json")
    monkeypatch.setattr(manifest, "TRACKED", ["t.txt"])
    monkeypatch.setattr(manifest, "OPTIONAL", ["opt.json"])
    monkeypatch.setattr(manifest, "CODE_DIRS", ["src/pkg"])
    monkeypatch.setattr(manifest, "TEST_DIRS", ["tests"])
    manifest.write("initial")
    assert manifest.check() == (True, [])
    (root / "src" / "pkg" / "py.typed").write_text("partial\n")
    assert manifest.check() == (False, ["code src/pkg"])
    manifest.write("typed")
    (root / "tests" / "test_a.py").write_text("def test(): assert True\n")
    assert manifest.check() == (False, ["code tests"])
    manifest.write("tests")
    (root / "opt.json").write_text("{}")
    assert manifest.check() == (False, ["file opt.json"])
    manifest.write("optional file added")
    (root / "t.txt").unlink()
    ok, diffs = manifest.check()
    assert not ok and diffs[0] == "missing file t.txt"
    with pytest.raises(manifest.ManifestError):
        manifest.write("should refuse")


def _subset(tmp_path, ids):
    f = tmp_path / "subset.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in RAW if r["case_id"] in ids))
    return str(f)


def test_selftest_gate_oracle_reports_mutant_coverage_without_failing(tmp_path, capsys):
    cases = _subset(tmp_path, {"D902", "D905"})            # too few behaviours to kill every mutant
    assert cli.main(["selftest", "--cases", cases]) == 1
    full = capsys.readouterr().out
    assert "PROBLEM: mutant survived" in full
    assert cli.main(["selftest", "--cases", cases, "--gate", "oracle"]) == 0
    out = capsys.readouterr().out
    assert "COVERAGE: mutant survived" in out and "PROBLEM" not in out and '"gate": "oracle"' in out


def test_selftest_gate_oracle_still_fails_on_oracle_violations(tmp_path, monkeypatch, capsys):
    from prewise_eval.reference import oracle as oracle_mod

    class Broken(LabelOracle):
        def hook_text(self, kind, text):
            return text + "!"
    monkeypatch.setattr(oracle_mod, "LabelOracle", Broken)
    assert cli.main(["selftest", "--cases", _subset(tmp_path, {"D901"}), "--gate", "oracle"]) == 1
    assert "PROBLEM: D901: I7_TEXT_MISMATCH" in capsys.readouterr().out


def test_selftest_requires_the_expected_detector(tmp_path, monkeypatch, capsys):
    """m11: a mutant killed only by an unrelated check fails the full gate."""
    from prewise_eval.reference import mutants as mutants_mod
    m01 = next(m for m in mutants_mod.MUTANTS if m.name == "M01_hot_to_warm")
    wrong = mutants_mod.Mutant("X_wrong_detector", m01.fault, ("I13_",), m01.cls)
    monkeypatch.setattr(mutants_mod, "MUTANTS", [wrong])
    cases = _subset(tmp_path, {"D901"})
    assert cli.main(["selftest", "--cases", cases]) == 1
    assert "not by its expected detector" in capsys.readouterr().out
    monkeypatch.setattr(mutants_mod, "MUTANTS", [m01])
    assert cli.main(["selftest", "--cases", cases]) == 0
