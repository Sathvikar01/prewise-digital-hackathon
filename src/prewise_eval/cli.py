"""`prewise-eval` command line (labelling and dataset commands; harness commands are added in T2.5).

    prewise-eval validate-data [FILE] [--split dev|holdout] [--no-quota]
    prewise-eval compile-labels FILE [--check]
    prewise-eval quantity money "<text>"
    prewise-eval quantity date "<text>" [--at-minutes N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from prewise_contracts.case import Case
from prewise_contracts.quantities import bucket_for_days, parse_budget, resolve_relative

from .data import DEV_PATH, load_cases_file, validate_dataset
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
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
