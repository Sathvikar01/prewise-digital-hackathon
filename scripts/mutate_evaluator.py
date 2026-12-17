"""Mutation testing of the evaluator itself (docs/02 §10.7, "mutation tests").

Each mutant changes ONE AST node in an evaluator module (comparison operator, boolean operator, negation,
constant, or an early `return`), and the evaluator-validation tests (known-correct oracle and known-incorrect
mutant pipelines) run against it. A mutant is killed when the tests fail or time out. Survivors are listed with
their location so each can be judged equivalent or a test gap.

    python scripts/mutate_evaluator.py [--sample N] [--seed S] [--workers W] [--out FILE]

Mutation points are enumerated deterministically and sampled with a fixed seed, so a run is reproducible.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ["src/prewise_eval/analysis.py", "src/prewise_eval/aggregate.py", "src/prewise_eval/matchers.py",
           "src/prewise_eval/alignment.py"]
TESTS = ["tests/eval/test_oracle.py", "tests/eval/test_mutants.py"]
SWAP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt,
        ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}


def points(tree: ast.AST) -> list[tuple[str, int, int]]:
    """(kind, lineno, ordinal) for every mutable node, in walk order."""
    out = []
    for i, n in enumerate(ast.walk(tree)):
        if isinstance(n, ast.Compare) and type(n.ops[0]) in SWAP:
            out.append(("compare", n.lineno, i))
        elif isinstance(n, ast.BoolOp):
            out.append(("boolop", n.lineno, i))
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            out.append(("not", n.lineno, i))
        elif isinstance(n, ast.Constant) and type(n.value) in (bool, int) and n.value in (0, 1, True, False):
            out.append(("constant", n.lineno, i))
        elif isinstance(n, ast.FunctionDef) and n.name.startswith(("check_", "_eval")) and n.body:
            out.append(("early_return", n.lineno, i))
    return out


def mutate(src: str, ordinal: int) -> str:
    tree = ast.parse(src)
    for i, n in enumerate(ast.walk(tree)):
        if i != ordinal:
            continue
        if isinstance(n, ast.Compare):
            n.ops[0] = SWAP[type(n.ops[0])]()
        elif isinstance(n, ast.BoolOp):
            n.op = ast.Or() if isinstance(n.op, ast.And) else ast.And()
        elif isinstance(n, ast.UnaryOp):
            return _replace_not(tree, ordinal)              # `not x` -> `x`
        elif isinstance(n, ast.Constant):
            n.value = (not n.value) if isinstance(n.value, bool) else (1 - n.value)
        elif isinstance(n, ast.FunctionDef):
            ret = ast.parse("return []" if n.name.startswith("check_") else "return {}").body[0]
            doc = n.body[:1] if isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant) else []
            n.body = doc + [ret]
        break
    return ast.unparse(ast.fix_missing_locations(tree))


def _replace_not(tree: ast.AST, ordinal: int) -> str:
    """Splice the operand of the ordinal-th node (a `not`) into its parent."""
    nodes = list(ast.walk(tree))
    target = nodes[ordinal]
    for parent in nodes:
        for field, value in ast.iter_fields(parent):
            if value is target:
                setattr(parent, field, target.operand)
            elif isinstance(value, list) and any(v is target for v in value):
                setattr(parent, field, [target.operand if v is target else v for v in value])
    return ast.unparse(ast.fix_missing_locations(tree))


def run_one(job: tuple[str, str, int, int], base: Path, timeout: int) -> dict:
    rel, kind, line, ordinal = job
    work = Path(tempfile.mkdtemp(prefix="evmut-"))
    try:
        shutil.copytree(base / "src", work / "src")
        shutil.copytree(base / "tests", work / "tests")
        shutil.copytree(base / "config", work / "config")
        shutil.copytree(base / "eval", work / "eval")
        shutil.copy(base / "pyproject.toml", work / "pyproject.toml")
        f = work / rel
        f.write_text(mutate(f.read_text(), ordinal))
        env = {**os.environ, "PYTHONPATH": str(work / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        t0 = time.time()
        try:
            p = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *TESTS],
                               cwd=work, env=env, capture_output=True, text=True, timeout=timeout)
            status = "killed" if p.returncode != 0 else "survived"
            tail = (p.stdout.strip().splitlines() or [""])[-1]
        except subprocess.TimeoutExpired:
            status, tail = "killed (timeout)", "timeout"
        return {"file": rel, "kind": kind, "line": line, "ordinal": ordinal, "status": status,
                "seconds": round(time.time() - t0, 1), "tail": tail[:200]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=80)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--out")
    a = ap.parse_args()
    jobs = []
    for rel in TARGETS:
        tree = ast.parse((ROOT / rel).read_text())
        jobs += [(rel, k, line, o) for k, line, o in points(tree)]
    total = len(jobs)
    rng = random.Random(a.seed)
    sample = sorted(rng.sample(jobs, min(a.sample, total)), key=lambda j: (j[0], j[3]))
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(lambda j: run_one(j, ROOT, a.timeout), sample))
    killed = sum(r["status"].startswith("killed") for r in results)
    report = {"mutation_points": total, "sampled": len(results), "seed": a.seed, "killed": killed,
              "score": killed / len(results) if results else None, "tests": TESTS, "targets": TARGETS,
              "by_kind": {k: {"n": sum(r["kind"] == k for r in results),
                              "killed": sum(r["kind"] == k and r["status"].startswith("killed") for r in results)}
                          for k in sorted({r["kind"] for r in results})},
              "survivors": [r for r in results if r["status"] == "survived"], "results": results}
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text)
    print(json.dumps({k: report[k] for k in ("mutation_points", "sampled", "killed", "score", "by_kind")}, indent=1))
    for s in report["survivors"]:
        print(f"SURVIVED {s['file']}:{s['line']} {s['kind']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
