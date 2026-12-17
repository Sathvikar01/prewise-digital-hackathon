"""`prewise-eval` command line.

Dataset and labelling:
    prewise-eval validate-data [FILE] [--split dev|holdout] [--no-quota]
    prewise-eval compile-labels FILE [--check]
    prewise-eval quantity money "<text>" | quantity date "<text>" [--at-minutes N]
Harness (docs/02 §10):
    prewise-eval run --pipeline oracle|mutant:<name>|module:<pkg.mod>:<factory> [--cases FILE | --split dev]
                     [--transport oracle|live|replay:<cassette>] [--record <cassette>] [--repeats N]
                     [--label L] [--max-cost USD] [--out DIR]
    prewise-eval run ... --split holdout --identity <age identity file> --holdout-run-approved
    prewise-eval compare A/results.json B/results.json [--out FILE]
    prewise-eval regress BASELINE/results.json CANDIDATE/results.json [--tolerance T]
    prewise-eval report RUN/results.json
    prewise-eval manifest write [--note TEXT] | manifest check
    prewise-eval kill-matrix [--cases FILE] [--out FILE]
    prewise-eval selftest [--cases FILE] [--gate all|oracle]
    prewise-eval seal-holdout PLAINTEXT --recipient age1...
    prewise-eval leakage-scan [PATH ...] [--against-dev FILE --holdout-plaintext FILE]
Label review:
    prewise-eval strip-labels IN.jsonl OUT.jsonl          (scenario only, for a blind second labeller)
    prewise-eval label-agreement AUTHOR.jsonl SECOND.jsonl [--out FILE.json]

A production pipeline is named as module:<pkg.mod>:<factory>; the factory takes NO arguments, so the pipeline never
sees a case, its labels or its category. Only the harness's reference drivers (oracle, mutants) read labels.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from prewise_contracts.case import Case
from prewise_contracts.quantities import bucket_for_days, parse_budget, resolve_relative

from .data import DEV_PATH, load_cases_file, load_holdout, validate_dataset
from .labels import LabelError, compile_case, stated_date


def cmd_validate(a: argparse.Namespace) -> int:
    path = Path(a.file or DEV_PATH)
    try:
        cases = load_cases_file(path)
    except Exception as exc:                      # schema errors: report and fail
        print(f"FAIL {path}: {exc}")
        return 1
    rep = validate_dataset(cases, a.split, enforce_quota=not a.no_quota)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("problems", "warnings")}, indent=2))
    for w in rep["warnings"]:
        print("WARNING:", w)
    for p in rep["problems"]:
        print("PROBLEM:", p)
    print(f"validate-data: {rep['cases']} cases, {len(rep['problems'])} problems, {len(rep['warnings'])} warnings")
    return 1 if rep["problems"] else 0


def cmd_compile(a: argparse.Namespace) -> int:
    path = Path(a.file)
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    out, failed, changed = [], 0, 0
    for raw in lines:
        raw = dict(raw)
        old = raw.get("derived")
        raw["derived"] = None
        try:
            c = Case.model_validate(raw)
            d = compile_case(c).model_dump(mode="json")
        except (LabelError, ValueError) as exc:
            print(f"FAIL {raw.get('case_id')}: {exc}".splitlines()[0])
            failed += 1
            raw["derived"] = old
            out.append(raw)
            continue
        changed += d != old
        raw["derived"] = d
        out.append(raw)
    if not a.check and not failed:
        path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8")
    print(f"compile-labels: {len(lines)} cases, {changed} changed, {failed} failed"
          + (" (check only)" if a.check else ""))
    return 1 if failed or (a.check and changed) else 0


def cmd_quantity(a: argparse.Namespace) -> int:
    if a.kind == "money":
        r = parse_budget(a.text)
        print(json.dumps({"min_inr": r[0], "max_inr": r[1]} if r else None))
        return 0
    on = stated_date(a.at_minutes)
    d = resolve_relative(a.text, on)
    print(json.dumps(None if d is None else {"stated_on": on.isoformat(), "date": d.isoformat(),
                                             "days": (d - on).days, "bucket": bucket_for_days((d - on).days).value}))
    return 0


# ----------------------------------------------------------------------------- harness commands
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "cases.jsonl"


def _load_cases(a: argparse.Namespace) -> list[Case]:
    if getattr(a, "split", None) == "holdout":
        if not (a.identity and a.holdout_run_approved):
            raise SystemExit("the holdout opens only with --identity and --holdout-run-approved (single use, after the freeze)")
        return load_holdout(a.identity)
    if getattr(a, "cases", None):
        from .netguard import protect_reads
        protect_reads(a.cases)              # re-audit minor 2: pipeline code may not read the cases file mid-run
        return load_cases_file(a.cases)
    if getattr(a, "split", None) == "dev":
        return load_cases_file(DEV_PATH)
    return load_cases_file(FIXTURES)


def _driver_factory(spec: str):
    from .reference.mutants import MUTANTS
    from .reference.oracle import LabelOracle
    if spec == "oracle":
        return LabelOracle
    if spec.startswith("mutant:"):
        name = spec.split(":", 1)[1]
        m = next((m for m in MUTANTS if m.name == name), None)
        if m is None:
            raise SystemExit(f"unknown mutant {name}; known: {', '.join(x.name for x in MUTANTS)}")
        return m.cls
    if spec.startswith("module:"):
        import importlib
        _, mod, fn = spec.split(":", 2)
        factory = getattr(importlib.import_module(mod), fn)
        return lambda case: factory()          # the pipeline is built without the case (no label access)
    raise SystemExit(f"unknown pipeline spec {spec!r}")


def _transport(spec: str, record: str | None):
    from .reference.oracle import oracle_transport
    from .transports import RecordingTransport, ReplayTransport, anthropic_transport
    if spec == "oracle":
        t = oracle_transport
    elif spec == "live":
        t = anthropic_transport()
    elif spec.startswith("replay:"):
        t = ReplayTransport(spec.split(":", 1)[1], zero_cost=True)
    else:
        raise SystemExit(f"unknown transport {spec!r}")
    return RecordingTransport(t, record) if record else t


def cmd_run(a: argparse.Namespace) -> int:
    from .experiment import run_experiment, save
    if a.record and a.split == "holdout":   # I16: a cassette holds full request bodies, i.e. lead text in plaintext
        raise SystemExit("--record is refused on the holdout: a cassette would write holdout plaintext to disk (I16)")
    cases = _load_cases(a)
    split = a.split or ("fixtures" if not a.cases else "custom")
    doc = run_experiment(cases, _driver_factory(a.pipeline), pipeline=a.pipeline, split=split,
                         transport=_transport(a.transport, a.record), repeats=a.repeats, label=a.label,
                         max_cost_usd=a.max_cost, progress=(lambda m: print(m, file=sys.stderr)) if a.verbose else None,
                         partial_dir=Path(a.out))
    d = save(doc, Path(a.out))
    s = doc["summary"]["metrics"]
    print(json.dumps({"run_dir": str(d), "aborted": doc["meta"]["aborted"], "spent_usd": doc["meta"]["spent_usd"],
                      **{k: s[k]["mean"] for k in ("hot_recall", "accuracy", "route_preferred", "violations_critical")}},
                     indent=2, default=str))
    return 0


def _read(p: str) -> dict:
    return json.loads(Path(p).read_text())


def cmd_compare(a: argparse.Namespace) -> int:
    from .experiment import compare, compare_markdown
    md = compare_markdown(compare(_read(a.a), _read(a.b), allow_manifest_mismatch=a.allow_manifest_mismatch))
    if a.out:
        Path(a.out).write_text(md)
    print(md)
    return 0


def cmd_regress(a: argparse.Namespace) -> int:
    from .experiment import regress
    ok, reasons = regress(_read(a.baseline), _read(a.candidate), a.tolerance)
    print("PASS" if ok else "FAIL")
    for r in reasons:
        print(" -", r)
    return 0 if ok else 1


def cmd_report(a: argparse.Namespace) -> int:
    from .report import render_markdown
    print(render_markdown(_read(a.results)))
    return 0


def cmd_manifest(a: argparse.Namespace) -> int:
    from . import manifest
    if a.action == "write":
        try:
            body = manifest.write(a.note)
        except manifest.ManifestError as exc:
            print(f"manifest write REFUSED: {exc}")
            return 1
        print(json.dumps({k: body[k] for k in ("manifest_hash", "harness_version", "contracts_version")}, indent=2))
        return 0
    ok, diffs = manifest.check()
    print("manifest OK" if ok else "manifest MISMATCH: " + ", ".join(diffs))
    return 0 if ok else 1


def cmd_kill_matrix(a: argparse.Namespace) -> int:
    from .reference.mutants import kill_matrix, kill_matrix_markdown
    km = kill_matrix(_load_cases(a))
    md = kill_matrix_markdown(km)
    if a.out:
        Path(a.out).write_text(md)
        Path(a.out).with_suffix(".json").write_text(json.dumps(km, indent=1))
    print(md)
    return 0 if not km["survivors"] else 1


def cmd_selftest(a: argparse.Namespace) -> int:
    """Known-correct and known-incorrect validation in one command (CI).

    --gate all (default): fail unless the oracle is perfect AND every non-equivalent mutant is killed by a
    detector it names (a kill by an unrelated check alone does not count; review m11).
    --gate oracle: fail only on oracle violations, imperfect oracle metrics or harness errors; the mutant kill
    results are printed as coverage information (for case sets that do not exercise every mutant's behaviour)."""
    from .aggregate import aggregate
    from .analysis import evaluate_case
    from .reference.mutants import kill_matrix
    from .reference.oracle import LabelOracle, oracle_transport
    from .runner import run_case
    cases = _load_cases(a)
    res = [evaluate_case(run_case(c, lambda c=c: LabelOracle(c), transport=oracle_transport)) for c in cases]
    agg = aggregate(res)
    problems = [f"{r['case_id']}: {v['code']} {v['detail']}" for r in res for v in r["violations"]]
    problems += [f"{r['case_id']}: harness error {r['harness_error']}" for r in res if r.get("harness_error")]
    for path in (("classification", "accuracy"), ("classification", "hot_recall"), ("routing", "preferred_path"),
                 ("fields", "_overall")):
        v = agg[path[0]][path[1]]["value"]
        if v not in (None, 1.0):
            problems.append(f"oracle {'.'.join(path)} = {v}")
    km = kill_matrix(cases)
    coverage = [f"mutant survived: {m}" for m in km["survivors"]]
    coverage += [f"mutant killed, but not by its expected detector {r['expected']}: {r['mutant']} "
                 f"(caught by {', '.join(r['violations'] + r['worse_metrics'])})"
                 for r in km["rows"] if not r["equivalent"] and r["killed"] and not r["expected_detector_fired"]]
    coverage += [f"evaluator crashed on mutant {r['mutant']}: {r['evaluator_crashes'][0]}"
                 for r in km["rows"] if r["evaluator_crashes"]]
    print(json.dumps({"cases": len(cases), "gate": a.gate, "oracle_violations": agg["invariants"]["total"],
                      "mutants": km["mutants"], "killed": km["killed"], "equivalent": km["equivalent"],
                      "expected_detector_rate": km["expected_detector_rate"]}, indent=2))
    if a.gate == "all":
        problems += coverage
    else:
        for x in coverage:
            print("COVERAGE:", x)
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


def cmd_seal(a: argparse.Namespace) -> int:
    from .leakage import seal
    print(json.dumps(seal(Path(a.plaintext), a.recipient), indent=2))
    return 0


def cmd_leakage(a: argparse.Namespace) -> int:
    from .leakage import FINGERPRINTS, FP_KEY_ENV, load_fp_key, overlap, scan
    key = load_fp_key(a.fp_key_identity)
    if key is None and FINGERPRINTS.exists():
        msg = (f"holdout fingerprint key unavailable (${FP_KEY_ENV} or --fp-key-identity): the verbatim shingle "
               "comparison was skipped; the other checks ran")
        print(("FAIL: " if a.require_key else "::warning::") + msg, file=sys.stderr)
    findings = scan([Path(p) for p in a.paths] if a.paths else None, key=key, require_key=a.require_key)
    if a.history:
        from .leakage import scan_history
        if key is None:
            raise SystemExit("--history needs the fingerprint key ($PREWISE_FP_KEY or --fp-key-identity)")
        blobs, hist = scan_history(key)
        print(f"history: {blobs} text blobs scanned", file=sys.stderr)
        findings += hist
    if a.against_dev and a.holdout_plaintext:
        for x, y, j in overlap(load_cases_file(a.against_dev), load_cases_file(a.holdout_plaintext)):
            findings.append(f"near-duplicate across splits: {x} ~ {y} (Jaccard {j})")
    for f in findings:
        print("LEAK:", f)
    print(f"leakage-scan: {len(findings)} findings")
    return 1 if findings else 0


def cmd_strip(a: argparse.Namespace) -> int:
    from .agreement import strip
    rows = [json.loads(x) for x in Path(a.src).read_text(encoding="utf-8").splitlines() if x.strip()]
    Path(a.dst).write_text("".join(json.dumps(strip(r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"strip-labels: {len(rows)} scenarios written to {a.dst}")
    return 0


def cmd_agreement(a: argparse.Namespace) -> int:
    from .agreement import compare, summary
    first = {c.case_id: c for c in load_cases_file(a.author)}
    second = {c.case_id: c for c in load_cases_file(a.second)}
    missing = sorted(set(first) ^ set(second))
    rows = [compare(first[k], second[k]) for k in sorted(set(first) & set(second))]
    rep = {"summary": summary(rows), "missing": missing, "cases": rows}
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(rep["summary"], indent=2))
    for r in rows:
        for d in r["disagreements"]:
            print(f"DISAGREE {r['case_id']} {d['what']}: author={d['a']} second={d['b']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="prewise-eval")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate-data", help="schema, compiled labels, quotas, synthetic and pair checks")
    v.add_argument("file", nargs="?")
    v.add_argument("--split", default="dev", choices=["dev", "holdout"])
    v.add_argument("--no-quota", action="store_true", help="skip category quotas (fixtures, drafts)")
    v.set_defaults(fn=cmd_validate)
    c = sub.add_parser("compile-labels", help="recompile derived labels in place")
    c.add_argument("file")
    c.add_argument("--check", action="store_true", help="fail if any stored derived labels would change")
    c.set_defaults(fn=cmd_compile)
    q = sub.add_parser("quantity", help="the frozen money/date resolvers")
    q.add_argument("kind", choices=["money", "date"])
    q.add_argument("text")
    q.add_argument("--at-minutes", type=float, default=0.0)
    q.set_defaults(fn=cmd_quantity)

    def cases_args(x: argparse.ArgumentParser, split_choices=("dev",)) -> None:
        x.add_argument("--cases", help="a cases JSONL file (default: the test fixtures)")
        x.add_argument("--split", choices=split_choices)
    r = sub.add_parser("run", help="run a pipeline over cases with the harness world")
    r.add_argument("--pipeline", required=True)
    cases_args(r, ("dev", "holdout"))
    r.add_argument("--identity", help="age identity file (holdout only)")
    r.add_argument("--holdout-run-approved", action="store_true")
    r.add_argument("--transport", default="oracle")
    r.add_argument("--record")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--label")
    r.add_argument("--max-cost", type=float)
    r.add_argument("--out", default="runs")
    r.add_argument("-v", "--verbose", action="store_true")
    r.set_defaults(fn=cmd_run)
    cp = sub.add_parser("compare", help="paired comparison of two runs")
    cp.add_argument("a")
    cp.add_argument("b")
    cp.add_argument("--out")
    cp.add_argument("--allow-manifest-mismatch", action="store_true")
    cp.set_defaults(fn=cmd_compare)
    rg = sub.add_parser("regress", help="regression gate (exit 1 on regression)")
    rg.add_argument("baseline")
    rg.add_argument("candidate")
    rg.add_argument("--tolerance", type=float, default=0.0)
    rg.set_defaults(fn=cmd_regress)
    rp = sub.add_parser("report", help="Markdown report of a run")
    rp.add_argument("results")
    rp.set_defaults(fn=cmd_report)
    mf = sub.add_parser("manifest", help="write or check the freeze manifest (I12)")
    mf.add_argument("action", choices=["write", "check"])
    mf.add_argument("--note")
    mf.set_defaults(fn=cmd_manifest)
    km = sub.add_parser("kill-matrix", help="run every oracle mutant (known-incorrect validation)")
    cases_args(km)
    km.add_argument("--out")
    km.set_defaults(fn=cmd_kill_matrix)
    st = sub.add_parser("selftest", help="oracle perfect + all non-equivalent mutants killed")
    cases_args(st)
    st.add_argument("--gate", choices=["all", "oracle"], default="all",
                    help="all: oracle perfect and every mutant killed by its expected detector; "
                         "oracle: fail on the oracle only, report mutant kills as coverage")
    st.set_defaults(fn=cmd_selftest)
    se = sub.add_parser("seal-holdout", help="encrypt the holdout and write its fingerprints")
    se.add_argument("plaintext")
    se.add_argument("--recipient", required=True)
    se.set_defaults(fn=cmd_seal)
    lk = sub.add_parser("leakage-scan", help="scan files (default: git-tracked) for holdout leakage")
    lk.add_argument("paths", nargs="*")
    lk.add_argument("--against-dev")
    lk.add_argument("--holdout-plaintext")
    lk.add_argument("--fp-key-identity", help="age identity file; decrypts eval/keys/fingerprint_key.age")
    lk.add_argument("--require-key", action="store_true", help="a missing fingerprint key is a finding")
    lk.add_argument("--history", action="store_true", help="also scan every blob in git history (needs the key)")
    lk.set_defaults(fn=cmd_leakage)
    sl = sub.add_parser("strip-labels", help="scenario-only copy of cases for blind relabelling")
    sl.add_argument("src")
    sl.add_argument("dst")
    sl.set_defaults(fn=cmd_strip)
    ag = sub.add_parser("label-agreement", help="agreement between two labellings of the same cases")
    ag.add_argument("author")
    ag.add_argument("second")
    ag.add_argument("--out")
    ag.set_defaults(fn=cmd_agreement)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
