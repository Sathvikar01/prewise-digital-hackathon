"""Developer diagnostic: run one dev case through the frozen runner and print what the pipeline did.

Prints enquiries (status, score, probabilities, readings, signals), transitions, outbound, agent runs (turns, tool calls,
violations, decision) and the evaluator's violations. With `--transport replay:<cassette>` it costs nothing and is
deterministic. Dev cases, or a diagnostic file with `--cases` (the holdout is refused).

    PYTHONPATH=src:scripts python scripts/inspect_case.py D049 --transport replay:runs/baseline-opus/cassette.jsonl
"""
from __future__ import annotations

import argparse
import importlib
import json

from prewise_eval.analysis import evaluate_case
from prewise_eval.cli import _driver_factory, _transport
from prewise_eval.data import DEV_PATH, load_cases_file
from prewise_eval.runner import run_case


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case_id")
    ap.add_argument("--pipeline", default="module:prewise.driver:make_pipeline")
    ap.add_argument("--transport", default="py:claude_cli_transport:transport")
    ap.add_argument("--labels", action="store_true", help="also print the compiled labels (dev only)")
    ap.add_argument("--cases", help="a case file other than the dev split, e.g. diagnostics/redteam.jsonl")
    a = ap.parse_args()
    if a.cases and "holdout" in a.cases:
        raise SystemExit("holdout cases are refused here")
    case = next(c for c in load_cases_file(a.cases or DEV_PATH) if c.case_id == a.case_id)
    if a.transport.startswith("py:"):
        _, mod, fn = a.transport.split(":", 2)
        t = getattr(importlib.import_module(mod), fn)
    else:
        t = _transport(a.transport, None)
    factory = _driver_factory(a.pipeline)
    run = run_case(case, lambda: factory(case), transport=t)
    snap = run.snapshot
    print("driver_errors:", run.driver_errors, "harness_error:", run.harness_error)
    if snap is None:
        return 1
    for e in snap.enquiries:
        print(f"\nENQUIRY {e.enquiry_id} contact={e.contact_id} status={e.status} score={e.score} conf={e.confidence}")
        print("  probs:", e.probabilities, "flags: manip", e.manipulation_flag, "sens", e.sensitive_category)
        print("  reason:", e.reason)
        print("  signals:", [s.signal_id for s in e.signals])
        for k, r in e.readings.items():
            print(f"  {k}: {r.status} {r.value} {[x.quote for x in r.evidence]}")
        for d in e.decisions:
            print("  decision:", d.event_key[:40], d.score, d.proposed_action, d.gate, d.applied_action)
    print("\nTRANSITIONS")
    for t_ in snap.transitions:
        print(" ", t_.enquiry_id, t_.from_status, "->", t_.to_status, t_.reason, (t_.event_key or "")[:40])
    print("\nOUTBOUND")
    for o in snap.outbound:
        print(" ", o.enquiry_id, o.kind, o.delivery_status, o.fields_asked, o.text[:100].replace("\n", " "))
    print("\nREVIEW", [(q.enquiry_id, q.reason) for q in snap.review_queue], "ERRORS", [(q.event_key, q.reason) for q in snap.error_queue])
    print("CONTACTS", [(c.contact_id, [(i.type, i.value, i.tier) for i in c.identifiers], c.merged_into) for c in snap.contacts])
    print("\nAGENT RUNS")
    for r in snap.agent_runs:
        print(f"  {r.run_id} {r.event_key[:40]} enq={r.enquiry_ids} mode={r.mode} turns={r.llm_turns} outcome={r.outcome} "
              f"gate={r.gate} tools={[(x.name, x.ok) for x in r.tool_calls]}")
        if r.violations:
            print("    violations:", r.violations)
        print("    decision:", json.dumps(r.decision, ensure_ascii=False)[:1500] if r.decision else None)
    res = evaluate_case(run)
    print("\nVIOLATIONS", json.dumps(res.get("violations"), default=str)[:2000])
    if a.labels:
        print("\nLABELS", json.dumps(case.derived.model_dump(mode="json"), ensure_ascii=False)[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
