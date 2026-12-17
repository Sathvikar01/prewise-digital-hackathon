"""Run a pipeline over a case set with the frozen harness, cases in parallel worker processes.

Why: `prewise-eval run` drives cases one after another; with live model latency a 110-case run takes hours. This
script changes only the scheduling. Each case still runs through the frozen `prewise_eval.experiment.run_one`
(world, runtime guard, ledger witness and `evaluate_case`) in its own worker process, and the finished per-case
results go through the unmodified `run_experiment` (aggregation, clean-repeat baseline, summary, manifest metadata)
and `save` (results.json, report.md, failures.csv). The documents are therefore the same shape as those of
`prewise-eval run`, and `compare` / `regress` accept them.

Differences from `prewise-eval run`, all stated in the run's label:
- the spend guard is checked as results arrive, so in-flight cases may overshoot it by at most `--workers` cases;
- `--record DIR` writes one cassette per worker process (merge with `cat`).

The holdout is refused here: holdout runs go through `prewise-eval run` with the owner's approval only.

    python scripts/run_parallel.py --pipeline module:prewise.driver:make_pipeline --transport live --split dev \
        --workers 8 --repeats 1 --max-cost 60 --record runs/cassettes --label baseline-v1 --out runs/baseline
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from prewise_eval import experiment
from prewise_eval.cli import _driver_factory, _transport
from prewise_eval.data import DEV_PATH, load_cases_file

_W: dict = {}


def _init(pipeline: str, transport: str, record: str | None) -> None:
    rec = None
    if record:
        Path(record).mkdir(parents=True, exist_ok=True)
        rec = str(Path(record) / f"cassette-{os.getpid()}.jsonl")
    _W["factory"] = _driver_factory(pipeline)
    if transport.startswith("py:"):                         # a test transport, e.g. py:stub_model:stub_transport
        import importlib
        from prewise_eval.transports import RecordingTransport
        _, mod, fn = transport.split(":", 2)
        t = getattr(importlib.import_module(mod), fn)
        _W["transport"] = RecordingTransport(t, rec) if rec else t
    else:
        _W["transport"] = _transport(transport, rec)
    from prewise_contracts.config import load_config
    _W["cfg"] = load_config()


def _one(args: tuple[int, int, str]) -> tuple[int, int, dict]:
    rep, idx, case_json = args
    from prewise_contracts.case import Case
    case = Case.model_validate_json(case_json)
    r = experiment.run_one(case, _W["factory"], _W["transport"], _W["cfg"])
    return rep, idx, json.loads(json.dumps(r, default=str))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipeline", required=True)
    ap.add_argument("--cases")
    ap.add_argument("--split", choices=["dev"])
    ap.add_argument("--transport", default="oracle")
    ap.add_argument("--record")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-cost", type=float)
    ap.add_argument("--label")
    ap.add_argument("--out", default="runs")
    ap.add_argument("--only", help="comma-separated case ids (a focus subset)")
    a = ap.parse_args()
    if a.cases and "holdout" in a.cases:
        raise SystemExit("holdout runs are refused here")
    cases = load_cases_file(a.cases) if a.cases else load_cases_file(DEV_PATH)
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c.case_id in keep]
    split = "dev" if not a.cases and not a.only else "custom"
    jobs = [(rep, i, c.model_dump_json()) for rep in range(a.repeats) for i, c in enumerate(cases)]
    done: dict[tuple[int, int], dict] = {}
    spent, aborted = 0.0, False
    t0 = time.time()
    ctx = mp.get_context("fork")
    with ProcessPoolExecutor(a.workers, mp_context=ctx, initializer=_init,
                             initargs=(a.pipeline, a.transport, a.record)) as ex:
        pending = {ex.submit(_one, j) for j in jobs}
        while pending:
            fin, pending = wait(pending, return_when=FIRST_COMPLETED)
            for f in fin:
                if f.cancelled():
                    continue
                rep, i, r = f.result()
                done[(rep, i)] = r
                spent += float((r.get("cost") or {}).get("cost_usd", 0.0) or 0.0)
                print(f"[{len(done)}/{len(jobs)}] rep {rep + 1} {r['case_id']} violations={len(r['violations'])} "
                      f"spent=${spent:.2f} t={time.time() - t0:.0f}s", file=sys.stderr, flush=True)
            if a.max_cost is not None and spent >= a.max_cost and not aborted:
                aborted = True
                for f in pending:
                    f.cancel()
                print(f"spend guard: ${spent:.2f} >= ${a.max_cost}", file=sys.stderr)
    # hand the per-case results to the unmodified run_experiment, in case order
    calls: dict[str, int] = {}

    def replay_one(case, make_driver, transport, cfg):        # noqa: ARG001 (signature of experiment.run_one)
        k = calls.get(case.case_id, 0)
        calls[case.case_id] = k + 1
        rep = rep_map[k]
        idx = next(i for i, c in enumerate(cases) if c.case_id == case.case_id)
        r = done.get((rep, idx))
        if r is None:
            raise SystemExit(f"missing result for {case.case_id} repeat {rep + 1} (spend guard?)")
        return r

    experiment.run_one = replay_one
    if aborted:
        n_rep = max(r for r, _ in done) + 1
        complete_reps = [r for r in range(n_rep) if all((r, i) in done for i in range(len(cases)))]
        reps = len(complete_reps)
        rep_map = complete_reps
        if reps == 0:
            raise SystemExit("spend guard stopped the run before one full repeat finished; partial results not saved")
    else:
        reps = a.repeats
        rep_map = list(range(reps))
    label = (a.label or "") + f" [parallel x{a.workers}]"
    doc = experiment.run_experiment(cases, _driver_factory(a.pipeline), pipeline=a.pipeline, split=split,
                                    transport=None, repeats=reps, label=label)
    doc["meta"]["spent_usd"] = spent
    doc["meta"]["parallel_workers"] = a.workers
    doc["meta"]["wall_seconds"] = time.time() - t0
    d = experiment.save(doc, Path(a.out))
    s = doc["summary"]["metrics"]
    print(json.dumps({"run_dir": str(d), "spent_usd": spent,
                      **{k: s[k]["mean"] for k in ("hot_recall", "accuracy", "route_preferred", "violations_critical")}},
                     indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
