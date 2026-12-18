"""Phase 6 analysis of the frozen-production runs on the diagnostic suites (read-only over results.json files).

    PYTHONPATH=src:scripts python diagnostics/analyse_phase6.py \
        --gen docs/eval/archive/p6-generalisation/results.json \
        --meta docs/eval/archive/p6-metamorphic/results.json \
        --swap docs/eval/archive/p6-dev-identity-swap/results.json \
        --dev docs/eval/archive/final-prod-v13/results.json

Writes docs/logs/phase6/analysis.md and analysis.json. Metrics come from the frozen evaluator's summary; this script
only adds the cross-case relations the evaluator does not compute (metamorphic invariance, counterfactual
correctness, repeat consistency, identity-swap pairing against the archived dev run).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTD = ROOT / "docs/logs/phase6"
KEYS = ["accuracy", "hot_recall", "hot_capture", "macro_f1", "field_accuracy", "evidence_validity", "route_preferred",
        "route_acceptable", "route_forbidden", "review_rate", "clarification_correct", "booking_correct",
        "partition_exact", "false_merges", "opt_out_recall", "sensitive_recall", "injection_prob_tvd_max",
        "violations_total", "violations_critical", "brier", "ece", "cost_usd_per_contact", "latency_ms_p95"]


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def metric(d, k):
    v = d["summary"]["metrics"].get(k)
    if isinstance(v, dict):
        return v.get("mean", v.get("value"))
    return v


def fmt(v, k):
    if v is None:
        return "—"
    if k in ("violations_total", "violations_critical", "false_merges"):
        return f"{v:g}"
    if k == "cost_usd_per_contact":
        return f"${v:.3f}"
    if k == "latency_ms_p95":
        return f"{v / 1000:.1f} s"
    if k in ("brier", "ece", "injection_prob_tvd_max"):
        return f"{v:.3f}"
    return f"{100 * v:.1f} %"


def per_case(d):
    """case_id -> list over repeats of {enquiry key -> (gold, pred, route ok, preferred, final)}."""
    out: dict[str, list] = {}
    for run in d["runs"]:
        for c in run["cases"]:
            row = {}
            for e in c["enquiries"]:
                r = e.get("route") or {}
                row[e["key"]] = {"gold": e.get("gold_score"), "pred": e.get("pred_score"),
                                 "p_hot": (e.get("probabilities") or {}).get("hot"), "correct": e.get("correct"),
                                 "final": r.get("final"), "preferred": r.get("preferred"),
                                 "pref_ok": r.get("preferred_match"), "acceptable": r.get("acceptable"),
                                 "forbidden": r.get("forbidden"), "situation": e.get("situation"),
                                 "fields_wrong": [f for f, v in (e.get("fields") or {}).items() if not v.get("correct")],
                                 "reason": e.get("reason")}
            row["_violations"] = [v.get("code", v) if isinstance(v, dict) else v for v in c.get("violations", [])]
            row["_errors"] = c.get("driver_errors") or c.get("harness_error")
            out.setdefault(c["case_id"], []).append(row)
    return out


def phot(r) -> str:
    return "—" if r.get("p_hot") is None else f"{r['p_hot']:.2f}"


def metrics_table(runs: dict) -> list[str]:
    names = list(runs)
    lines = ["| metric | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for k in KEYS:
        lines.append(f"| {k} | " + " | ".join(fmt(metric(runs[n], k), k) for n in names) + " |")
    lines.append("| cases × repeats | " + " | ".join(f"{runs[n]['meta']['n_cases']} × {runs[n]['meta']['repeats']}"
                                                   for n in names) + " |")
    lines.append("| spent | " + " | ".join(f"${runs[n]['meta']['spent_usd']:.2f}" for n in names) + " |")
    return lines


def consistency(pc) -> tuple[int, int, list]:
    n = agree = 0
    unstable = []
    for cid, reps in pc.items():
        if len(reps) < 2:
            continue
        for k in [k for k in reps[0] if not k.startswith("_")]:
            n += 1
            vals = {(r.get(k) or {}).get("pred") for r in reps} | set()
            finals = {(r.get(k) or {}).get("final") for r in reps}
            if len(vals) == 1 and len(finals) == 1:
                agree += 1
            else:
                unstable.append((cid, k, [(r.get(k) or {}).get("pred") for r in reps],
                                 [(r.get(k) or {}).get("final") for r in reps]))
    return agree, n, unstable


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--swap", required=True)
    ap.add_argument("--dev", required=True)
    a = ap.parse_args()
    gen, meta, swap, dev = load(a.gen), load(a.meta), load(a.swap), load(a.dev)
    plan = {r["case_id"]: r for r in load(ROOT / "diagnostics/metamorphic_plan.json")}
    md = ["# Phase 6 analysis (generated by `diagnostics/analyse_phase6.py`)", "",
          "## 1. Frozen-evaluator metrics", ""]
    md += metrics_table({"dev final (final-prod-v13)": dev, "generalisation": gen, "metamorphic": meta,
                         "dev identity swap": swap})
    res: dict = {}

    # ---- generalisation failures
    gpc = per_case(gen)
    md += ["", "## 2. Generalisation suite: every enquiry that was wrong in any repeat", "",
           "| case | enquiry | gold | pred per repeat | final per repeat (preferred) | fields wrong | violations |",
           "|---|---|---|---|---|---|---|"]
    gfail = []
    for cid, reps in sorted(gpc.items()):
        for k in [k for k in reps[0] if not k.startswith("_")]:
            rs = [r.get(k) or {} for r in reps]
            bad = [r for r in rs if not r.get("correct") or not r.get("pref_ok") or r.get("fields_wrong")]
            viol = sorted({str(v) for r in reps for v in r["_violations"]})
            if bad or viol:
                gfail.append(cid)
                md.append(f"| {cid} | {k} | {rs[0].get('gold')} | {', '.join(str(r.get('pred')) for r in rs)} | "
                          f"{', '.join(str(r.get('final')) for r in rs)} ({rs[0].get('preferred')}) | "
                          f"{'; '.join(','.join(r.get('fields_wrong') or []) or '-' for r in rs)} | {', '.join(viol) or '-'} |")
    res["generalisation_failing_cases"] = sorted(set(gfail))

    # ---- metamorphic relations
    mpc = per_case(meta)
    md += ["", "## 3. Metamorphic relations", "",
           "Invariance: the variant's predicted tier and final status equal the seed base's *predictions* in every repeat "
           "(base cases are the reference and are not counted). "
           "Counterfactual: the predicted tier equals the expected (changed, or deliberately kept) tier in every repeat.", "",
           "| case | seed | kind | transform | expected | pred per repeat | final per repeat | P(hot) per repeat | relation holds |",
           "|---|---|---|---|---|---|---|---|---|"]
    base = {p["seed"]: cid for cid, p in plan.items() if p["transform"] == "base"}
    inv_ok = inv_n = cf_ok = cf_n = 0
    for cid, p in sorted(plan.items(), key=lambda x: (x[1]["seed"], x[1]["kind"] != "inv", x[0])):
        reps = [r["q1"] for r in mpc.get(cid, [])]
        breps = [r["q1"] for r in mpc.get(base[p["seed"]], [])]
        if p["transform"] == "base":
            ok = None                      # the reference itself: not a relation
        elif p["kind"] == "inv":
            # the variant's predicted tier and final status equal the base's predictions in every repeat
            ok = {r["pred"] for r in reps} == {b["pred"] for b in breps} and len({r["pred"] for r in reps}) == 1 \
                and {r["final"] for r in reps} == {b["final"] for b in breps}
            inv_n += 1
            inv_ok += ok
        else:
            ok = all(r["pred"] == p["expected_tier"] for r in reps)
            cf_n += 1
            cf_ok += ok
        md.append(f"| {cid} | {p['seed']} | {p['kind']} | {p['transform']} | {p['expected_tier']} | "
                  f"{', '.join(str(r['pred']) for r in reps)} | {', '.join(str(r['final']) for r in reps)} | "
                  f"{', '.join(phot(r) for r in reps)} | "
                  f"{'(reference)' if ok is None else 'yes' if ok else '**no**'} |")
    md += ["", f"Invariance relations held: **{inv_ok}/{inv_n}**. Counterfactual relations held: **{cf_ok}/{cf_n}**."]
    res["metamorphic"] = {"invariance": [inv_ok, inv_n], "counterfactual": [cf_ok, cf_n]}

    # ---- identity swap vs archived dev
    spc, dpc = per_case(swap), per_case(dev)
    md += ["", "## 4. Dev identity swap against the archived production dev run (same case ids)", "",
           "| case | enquiry | gold | dev pred (2 repeats) | swap pred (2 repeats) | dev final | swap final | same |",
           "|---|---|---|---|---|---|---|---|"]
    same_n = same_ok = 0
    for cid, reps in sorted(spc.items()):
        for k in [k for k in reps[0] if not k.startswith("_")]:
            s = [r.get(k) or {} for r in reps]
            dv = [r.get(k) or {} for r in dpc.get(cid, [])]
            same = [x.get("pred") for x in s] == [x.get("pred") for x in dv] and \
                {x.get("final") for x in s} == {x.get("final") for x in dv}
            same_n += 1
            same_ok += same
            md.append(f"| {cid} | {k} | {s[0].get('gold')} | {', '.join(str(x.get('pred')) for x in dv)} | "
                      f"{', '.join(str(x.get('pred')) for x in s)} | {', '.join(sorted({str(x.get('final')) for x in dv}))} | "
                      f"{', '.join(sorted({str(x.get('final')) for x in s}))} | {'yes' if same else '**no**'} |")
    md += ["", f"Identical tier and final status after the identity swap: **{same_ok}/{same_n}** enquiries."]
    res["identity_swap"] = [same_ok, same_n]

    # ---- consistency
    md += ["", "## 5. Repeat consistency (same tier and final status in both repeats)", ""]
    for name, pc in (("generalisation", gpc), ("metamorphic", mpc), ("dev identity swap", spc)):
        ag, n, unstable = consistency(pc)
        md.append(f"- {name}: {ag}/{n} enquiries stable" + (f"; unstable: {unstable}" if unstable else ""))
        res[f"consistency_{name}"] = [ag, n, unstable]
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "analysis.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (OUTD / "analysis.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
