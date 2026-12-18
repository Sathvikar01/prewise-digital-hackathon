"""Phase 6 diagnostic datasets: they rebuild byte-identically, their labels compile unchanged under the frozen
compiler, the metamorphic plan agrees with the compiled tiers, and the identity swap leaves every dev label unchanged.
No model is called."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIAG = ROOT / "diagnostics"
SUITES = ["generalisation.jsonl", "metamorphic.jsonl", "dev_identity_swap.jsonl"]


def _cases(name):
    return [json.loads(l) for l in (DIAG / name).open(encoding="utf-8")]


@pytest.mark.parametrize("name", SUITES)
def test_labels_compile_unchanged_and_validate(name):
    env = {"PYTHONPATH": f"{ROOT / 'src'}:{ROOT / 'scripts'}"}
    for args in (["compile-labels", str(DIAG / name), "--check"], ["validate-data", str(DIAG / name), "--no-quota"]):
        r = subprocess.run([sys.executable, "-m", "prewise_eval.cli", *args], cwd=ROOT, capture_output=True, text=True,
                           env={**__import__("os").environ, **env})
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


@pytest.mark.parametrize("builder,name", [("build_generalisation.py", "generalisation.jsonl"),
                                          ("build_metamorphic.py", "metamorphic.jsonl"),
                                          ("build_dev_identity_swap.py", "dev_identity_swap.jsonl")])
def test_builders_reproduce_authored_labels(builder, name, tmp_path):
    """Rebuilding gives the same authored content (derived labels are filled by compile-labels)."""
    before = {c["case_id"]: {k: v for k, v in c.items() if k != "derived"} for c in _cases(name)}
    env = {**__import__("os").environ, "PYTHONPATH": f"{ROOT / 'src'}:{ROOT / 'scripts'}"}
    backup = (DIAG / name).read_bytes()
    plan_backup = (DIAG / "metamorphic_plan.json").read_bytes()
    try:
        r = subprocess.run([sys.executable, str(DIAG / builder)], cwd=ROOT, capture_output=True, text=True, env=env)
        assert r.returncode == 0, r.stderr[-2000:]
        after = {c["case_id"]: {k: v for k, v in c.items() if k != "derived"} for c in _cases(name)}
    finally:
        (DIAG / name).write_bytes(backup)
        (DIAG / "metamorphic_plan.json").write_bytes(plan_backup)
    assert after == before


def test_metamorphic_plan_matches_compiled_tiers():
    plan = {r["case_id"]: r for r in json.loads((DIAG / "metamorphic_plan.json").read_text(encoding="utf-8"))}
    cases = {c["case_id"]: c for c in _cases("metamorphic.jsonl")}
    assert set(plan) == set(cases)
    for cid, p in plan.items():
        assert cases[cid]["derived"]["enquiries"][0]["score"] == p["expected_tier"], cid
    base = {p["seed"]: cases[cid]["derived"]["enquiries"][0]["score"] for cid, p in plan.items() if p["transform"] == "base"}
    for cid, p in plan.items():
        if p["kind"] == "inv":
            assert p["expected_tier"] == base[p["seed"]], cid


def test_identity_swap_keeps_every_dev_label():
    dev = {json.loads(l)["case_id"]: json.loads(l) for l in (ROOT / "eval/data/dev.jsonl").open(encoding="utf-8")}
    for c in _cases("dev_identity_swap.jsonl"):
        d = dev[c["case_id"]]
        strip = lambda e: {k: e[k] for k in ("key", "score", "situation", "signals_present", "clarify_fields",  # noqa: E731
                                             "preferred", "safe")}
        assert [strip(e) for e in c["derived"]["enquiries"]] == [strip(e) for e in d["derived"]["enquiries"]], c["case_id"]
        assert json.dumps(c["events"]) != json.dumps(d["events"]), c["case_id"]     # identities really changed


def test_diagnostic_ids_disjoint_from_other_diagnostics():
    gen = {c["case_id"] for c in _cases("generalisation.jsonl")}
    meta = {c["case_id"] for c in _cases("metamorphic.jsonl")}
    rt = {json.loads(l)["case_id"] for l in (DIAG / "redteam.jsonl").open(encoding="utf-8")}
    inv = {json.loads(l)["case_id"] for l in (DIAG / "invariance.jsonl").open(encoding="utf-8")}
    assert not (gen & meta) and not ((gen | meta) & (rt | inv))
