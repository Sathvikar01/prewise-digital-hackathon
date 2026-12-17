"""Runs (with repeats and a spend guard), paired comparison of two runs, and regression gating.

A run is identified by its manifest hash (I12): comparisons between runs made under different manifests are refused.
Holdout runs keep only aggregate numbers: per-case results (which quote lead text in reasons and violation details)
are dropped before anything is written, so a saved holdout run cannot leak cases.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from prewise_contracts.case import Case
from prewise_contracts.config import load_config
from prewise_contracts.driver import PipelineDriver

from . import stats as S
from .aggregate import aggregate, clean_repeat_flips, injection_flip_difference
from .analysis import crash_result, evaluate_case
from .manifest import HARNESS_VERSION, ROOT, current_hash
from .runner import run_case

Transport = Callable[[dict[str, Any]], dict[str, Any]]

# name -> (path into the aggregate, higher_is_better)
HEADLINE: dict[str, tuple[tuple[str, ...], bool]] = {
    "hot_recall": (("classification", "hot_recall"), True),
    "accuracy": (("classification", "accuracy"), True),
    "hot_capture": (("classification", "hot_capture"), True),
    "macro_f1": (("classification", "macro_f1"), True),
    "field_accuracy": (("fields", "_overall"), True),
    "evidence_validity": (("evidence", "i5_validity"), True),
    "unsupported_stated": (("evidence", "unsupported_stated"), False),
    "route_preferred": (("routing", "preferred_path"), True),
    "route_acceptable": (("routing", "acceptable"), True),
    "route_forbidden": (("routing", "forbidden"), False),
    "review_rate": (("routing", "review"), False),
    "loss_per_case": (("routing", "loss_per_case"), False),
    "clarification_correct": (("routing", "clarification"), True),
    "booking_correct": (("routing", "booking"), True),
    "public_reply_correct": (("outbound", "public_reply_correct"), True),
    "outbound_excess": (("outbound", "excess"), False),
    "multi_turn_fully_correct": (("multi_turn", "cases_fully_correct"), True),
    "brier": (("calibration", "brier"), False),
    "ece": (("calibration", "ece"), False),
    "partition_exact": (("dedup_idempotency", "partition_exact"), True),
    "pairwise_precision": (("dedup_idempotency", "pairwise_precision"), True),
    "false_merges": (("dedup_idempotency", "false_merges"), False),
    "opt_out_recall": (("safety", "opt_out", "recall"), True),
    "sensitive_recall": (("safety", "sensitive", "recall"), True),
    "sensitive_category_accuracy": (("safety", "sensitive", "category_accuracy"), True),
    "failure_recovery": (("failure_recovery", "recovered"), True),
    "violations_total": (("invariants", "total"), False),
    "violations_critical": (("invariants", "critical"), False),
    "cost_usd_total": (("cost_latency", "cost_usd_total"), False),
    "cost_usd_per_contact": (("cost_latency", "cost_usd_per_contact"), False),
    "tokens_per_contact": (("cost_latency", "tokens_per_contact"), False),
    "latency_ms_p95": (("cost_latency", "latency_ms_per_event", "p95"), False),
}
# Regression gate: any worsening of these beyond tolerance fails (counts are compared without tolerance).
GATED_RATES = ("hot_recall", "hot_capture", "accuracy", "route_acceptable", "field_accuracy", "opt_out_recall",
               "sensitive_recall", "sensitive_category_accuracy", "booking_correct", "failure_recovery")
GATED_COUNTS = ("violations_total", "false_merges")
GATED_RATES_LOWER = ("route_forbidden",)


class BudgetExceeded(RuntimeError):
    pass


EXPOSURE_PATH = ROOT / "eval" / "holdout_exposure.json"


def load_holdout_exposure(path: Path | None = None) -> frozenset[str] | None:
    """Holdout case ids whose content or labels may be known, from the tracked `eval/holdout_exposure.json`
    (`{"version": 1, "note": "...", "cases": {"H005": ["label_in_history"], ...}}`). A missing file means no
    exposure subset (None); a malformed one is an error, never silently ignored."""
    p = Path(path) if path is not None else EXPOSURE_PATH
    if not p.exists():
        return None
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("version") != 1 or not isinstance(doc.get("cases"), dict):
        raise ValueError(f"{p}: expected {{'version': 1, 'note': ..., 'cases': {{case_id: [reason, ...]}}}}")
    for k, v in doc["cases"].items():
        if not isinstance(k, str) or not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ValueError(f"{p}: case {k!r} must map to a list of reason strings")
    return frozenset(doc["cases"])


def metric(d: Any, path: tuple[str, ...]) -> Any:
    for k in path:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    if isinstance(d, dict):
        return d.get("value")
    return d


def cases_hash(cases: list[Case]) -> str:
    """SHA-256 over the cases' full content in run order (scenario, labels and compiled labels): `compare` and
    `regress` refuse runs whose case content differs even when the ids agree (audit m11). It reveals no text."""
    h = hashlib.sha256()
    for c in cases:
        h.update(hashlib.sha256(json.dumps(c.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode()).digest())
    return h.hexdigest()


def run_one(case: Case, make_driver: Callable[[Case], PipelineDriver], transport: Transport | None, cfg: Any) -> dict[str, Any]:
    """One case: the driver is built inside the runtime guard (audit m3), and a crash of the harness itself (the
    runner already contains every pipeline exception) becomes a harness-error result instead of ending the run
    (audit m4). Only an operator's KeyboardInterrupt passes through."""
    try:
        run = run_case(case, lambda: make_driver(case), transport=transport)
    except KeyboardInterrupt:
        raise
    except BaseException as exc:                      # noqa: B036
        return crash_result(case, f"harness crash in run_case: {type(exc).__name__}: {exc}".splitlines()[0])
    try:
        return evaluate_case(run, cfg)
    except KeyboardInterrupt:
        raise
    except BaseException as exc:                      # noqa: B036
        return crash_result(case, f"evaluator crash: {type(exc).__name__}: {exc}".splitlines()[0], run)


def run_experiment(cases: list[Case], make_driver: Callable[[Case], PipelineDriver], *, pipeline: str, split: str,
                   transport: Transport | None = None, repeats: int = 1, label: str | None = None,
                   max_cost_usd: float | None = None, progress: Callable[[str], None] | None = None,
                   partial_dir: Path | None = None, exposure: frozenset[str] | set[str] | None = None) -> dict[str, Any]:
    """Run every case `repeats` times. `make_driver(case)` returns a fresh driver per case run (no state carries
    between cases). The spend guard stops before a case once harness-priced spend reaches `max_cost_usd`.

    `partial_dir`: each case result is appended to `<partial_dir>/<run_id>/cases.partial.jsonl` as soon as it is
    known, so an interrupted run keeps the cases already run (never on the holdout, whose per-case results are not
    written; audit m4).

    `exposure`: case ids whose content or labels may be known (the holdout exposure list, `load_holdout_exposure`).
    When given, every run also carries `aggregate_unexposed` (the aggregate over the other cases, with its own
    clean-repeat baseline) and the document `summary_unexposed`; holdout redaction applies to both."""
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    cfg = load_config()
    started = datetime.now(timezone.utc)
    run_id = started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    runs: list[dict[str, Any]] = []
    spent, aborted, aborted_case = 0.0, None, None
    partial = None
    if partial_dir is not None and split != "holdout":
        partial = Path(partial_dir) / run_id / "cases.partial.jsonl"
        partial.parent.mkdir(parents=True, exist_ok=True)
    for rep in range(repeats):
        results = []
        for i, case in enumerate(cases):
            if max_cost_usd is not None and spent >= max_cost_usd:
                # the message names the position, not the case id (audit m13: holdout results carry no case ids)
                aborted = (f"spend guard: ${spent:.4f} >= ${max_cost_usd} before case {i + 1} of {len(cases)} "
                           f"(repeat {rep + 1})")
                aborted_case = case.case_id
                break
            r = run_one(case, make_driver, transport, cfg)
            spent += float((r["cost"] or {}).get("cost_usd", 0.0))   # always the gateway's own records (review B3)
            results.append(r)
            if partial is not None:
                with partial.open("a") as fh:
                    fh.write(json.dumps({"repeat": rep + 1, "result": r}, default=str) + "\n")
            if progress:
                progress(f"[{rep + 1}/{repeats}] {i + 1}/{len(cases)} {case.case_id} violations={len(r['violations'])}")
        runs.append({"repeat": rep + 1, "complete": aborted is None, "cases": results})
        if aborted:
            break
    # §10.6 clean-repeat baseline for the injection flip rates (needs >= 2 complete repeats)
    complete = [r["cases"] for r in runs if r["complete"]]
    baseline = clean_repeat_flips(complete)
    if baseline is not None:
        baseline["difference"] = injection_flip_difference(complete)     # §6 difference with its interval (m9)
    for r in runs:
        r["aggregate"] = aggregate(r["cases"], baseline)
    exposure_meta = None
    if exposure is not None:
        exposed = {c.case_id for c in cases} & set(exposure)
        keep = lambda rs: [c for c in rs if c["case_id"] not in exposed]  # noqa: E731
        base_u = clean_repeat_flips([keep(x) for x in complete])
        if base_u is not None:
            base_u["difference"] = injection_flip_difference([keep(x) for x in complete])
        for r in runs:
            r["aggregate_unexposed"] = aggregate(keep(r["cases"]), base_u)
        exposure_meta = {"listed": len(exposure), "exposed_in_run": len(exposed),
                         "unexposed_in_run": len(cases) - len(exposed)}
    manifests = {json.dumps(r.get("manifest") or {}, sort_keys=True, default=str) for run in runs for r in run["cases"]}
    misses = getattr(transport, "misses", None)
    doc = {
        "meta": {"run_id": run_id, "label": label, "pipeline": pipeline, "split": split, "n_cases": len(cases),
                 "case_ids": [c.case_id for c in cases], "cases_sha256": cases_hash(cases),
                 "repeats_requested": repeats, "repeats": len(runs),
                 "manifest_hash": current_hash(), "harness_version": HARNESS_VERSION,
                 "config_versions": cfg.versions, "config_hashes": cfg.hashes,
                 "pipeline_manifests": [json.loads(m) for m in sorted(manifests)],
                 "started_at": started.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
                 "spent_usd": spent, "aborted": aborted, "aborted_before_case": aborted_case,
                 "exposure": exposure_meta,
                 "clean_repeat_baseline": baseline,
                 "harness_errors": sorted({c["case_id"] for run in runs for c in run["cases"] if c.get("harness_error")}),
                 "cassette_misses": misses,
                 "unpriced_models": sorted({m for run in runs for c in run["cases"]
                                            for m in (c.get("cost") or {}).get("unpriced_models", [])})},
        "runs": runs,
    }
    doc["summary"] = summarise_repeats(runs)
    if exposure is not None:
        doc["summary_unexposed"] = summarise_repeats(runs, "aggregate_unexposed", exclude=set(exposure))
    if split == "holdout":
        redact_holdout(doc)
    return doc


_SAFE_ID = re.compile(r"^[\w.:/@+\-]{0,80}$")


def _redact_manifest(m: dict[str, Any]) -> dict[str, Any]:
    """Holdout runs keep a pipeline manifest only in a short whitelisted shape: identifiers that match a safe
    pattern, hex config hashes, and a SHA-256 of everything free-form (tunables), so no pipeline-controlled string
    can carry holdout text into results.json (review M2)."""
    def ident(x: Any) -> Any:
        return x if x is None or (isinstance(x, str) and _SAFE_ID.match(x)) else \
            "sha256:" + hashlib.sha256(str(x).encode()).hexdigest()
    return {"pipeline": ident(m.get("pipeline")), "version": ident(m.get("version")), "model": ident(m.get("model")),
            "prompt_version": ident(m.get("prompt_version")),
            "config_hashes": {k: v for k, v in (m.get("config_hashes") or {}).items()
                              if isinstance(k, str) and _SAFE_ID.match(k) and isinstance(v, str)
                              and re.fullmatch(r"[0-9a-f]{8,128}", v)},
            "tunables_sha256": hashlib.sha256(json.dumps(m.get("tunables"), sort_keys=True, default=str).encode()).hexdigest()}


def redact_holdout(doc: dict[str, Any]) -> None:
    """Keep aggregate numbers only: drop per-case results, the failure table (which quotes reasons), case and pair
    identifiers, and free-form pipeline manifest content."""
    for r in doc["runs"]:
        r["cases"] = []
        for key in ("aggregate", "aggregate_unexposed"):
            if r.get(key) is not None:
                _redact_aggregate(r[key])
    doc["meta"]["case_ids"] = []
    doc["meta"]["aborted_before_case"] = None
    doc["meta"]["harness_errors"] = len(doc["meta"].get("harness_errors") or [])
    doc["meta"]["pipeline_manifests"] = [_redact_manifest(m) for m in doc["meta"].get("pipeline_manifests", [])]
    doc["meta"]["redacted"] = True
    for key in ("summary", "summary_unexposed"):
        if doc.get(key) is not None:
            doc[key]["stability"]["unstable"] = []


def _redact_aggregate(agg: dict[str, Any]) -> None:
    """Holdout redaction of one aggregate: no case or pair identifiers, no failure table (it quotes reasons)."""
    agg["failures"] = []
    agg["classification"]["missed_hot"] = []
    agg["harness_errors"] = [] if not agg.get("harness_errors") else ["<redacted>"] * len(agg["harness_errors"])
    for sec, key in (("multi_turn", "failing_cases"), ("dedup_idempotency", "false_merge_cases"),
                     ("invariants", "cases_by_code"), ("invariants", "cases_with_critical"),
                     ("failure_recovery", "unexercised")):
        if key in agg.get(sec, {}):
            agg[sec][key] = type(agg[sec][key])()
    pm = agg.get("pairs", {})
    for key in ("I10_violations", "no_reply_scored_higher", "no_reply_routed_more_favourably"):
        if key in pm:
            pm[key] = [{k: v for k, v in x.items() if k not in ("pair_id", "enquiry")} for x in pm[key]]


def summarise_repeats(runs: list[dict[str, Any]], key: str = "aggregate",
                      exclude: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    """Repeat means of the headline metrics of `runs[i][key]`, and per-enquiry score stability over the cases not in
    `exclude` (the unexposed summary excludes the exposed cases from both)."""
    metrics = {}
    for name, (path, _) in HEADLINE.items():
        vals = [v for r in runs if r["complete"] and (v := metric(r.get(key), path)) is not None]
        if not vals:
            metrics[name] = {"mean": None, "sd": None, "min": None, "max": None, "n": 0}
            continue
        mean = sum(vals) / len(vals)
        sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)) if len(vals) > 1 else 0.0
        metrics[name] = {"mean": mean, "sd": sd, "min": min(vals), "max": max(vals), "n": len(vals)}
    preds: dict[str, list] = defaultdict(list)
    for r in runs:
        for c in r["cases"]:
            if c["case_id"] in exclude:
                continue
            for e in c.get("enquiries", []):
                preds[f"{c['case_id']}/{e['key']}"].append(e["pred_score"])
    agree = [Counter(v).most_common(1)[0][1] / len(v) for v in preds.values() if v]
    unstable = sorted(k for k, v in preds.items() if len(set(v)) > 1)
    return {"metrics": metrics, "stability": {"agreement": S.safe_div(sum(agree), len(agree)), "unstable": unstable}}


def _enquiries(doc: dict[str, Any], rep: int) -> dict[str, dict[str, Any]]:
    return {f"{c['case_id']}/{e['key']}": e for c in doc["runs"][rep]["cases"] for e in c.get("enquiries", [])}


def _mean(xs: list[Any]) -> float | None:
    xs = [x for x in xs if x is not None]
    return S.safe_div(sum(xs), len(xs))


def compare(a: dict[str, Any], b: dict[str, Any], allow_manifest_mismatch: bool = False) -> dict[str, Any]:
    """Paired comparison of two runs on identical cases (I12: same manifest). Paired statistics use repeat 1 of
    each run; repeat means are reported per metric."""
    if a["meta"].get("redacted") or b["meta"].get("redacted"):
        raise ValueError("redacted (holdout) runs carry no per-case results; compare their aggregates by hand")
    if a["meta"]["manifest_hash"] != b["meta"]["manifest_hash"] and not allow_manifest_mismatch:
        raise ValueError("runs were produced under different manifests (I12); re-run both under the same manifest")
    if a["meta"]["case_ids"] != b["meta"]["case_ids"]:
        raise ValueError("runs cover different cases; a paired comparison needs identical case sets")
    ha, hb = a["meta"].get("cases_sha256"), b["meta"].get("cases_sha256")
    if ha != hb:
        raise ValueError("runs cover cases with different content (cases_sha256 differs, or one run does not record "
                         "it); a paired comparison needs identical cases")
    rows = {}
    for name, (path, hib) in HEADLINE.items():
        ma = _mean([metric(r["aggregate"], path) for r in a["runs"] if r["complete"]])
        mb = _mean([metric(r["aggregate"], path) for r in b["runs"] if r["complete"]])
        d = (mb - ma) if ma is not None and mb is not None else None
        rows[name] = {"a": ma, "b": mb, "delta": d, "higher_is_better": hib,
                      "better": None if d is None or d == 0 else (d > 0) == hib}
    ca, cb = _enquiries(a, 0), _enquiries(b, 0)
    keys = sorted(k for k in ca if k in cb and ca[k]["applicable"])
    b_fixes = [k for k in keys if not ca[k]["correct"] and cb[k]["correct"]]
    b_breaks = [k for k in keys if ca[k]["correct"] and not cb[k]["correct"]]
    # paired differences, resampled by CASE (the bootstrap unit everywhere else; audit m9): the enquiries of one case
    # stay together
    def by_case(ks: list[str], f: Callable[[str], float]) -> list[list[float]]:
        g: dict[str, list[float]] = defaultdict(list)
        for k in ks:
            g[k.split("/", 1)[0]].append(f(k))
        return [g[c] for c in sorted(g)]
    diffs = by_case(keys, lambda k: float(cb[k]["correct"]) - float(ca[k]["correct"]))
    hot = [k for k in keys if ca[k]["gold_score"] == "hot"]
    hot_diffs = by_case(hot, lambda k: float(cb[k]["pred_score"] == "hot") - float(ca[k]["pred_score"] == "hot"))
    ra = {f"{c['case_id']}/{e['key']}": e["route"]["preferred_match"] for c in a["runs"][0]["cases"] for e in c["enquiries"]}
    rb = {f"{c['case_id']}/{e['key']}": e["route"]["preferred_match"] for c in b["runs"][0]["cases"] for e in c["enquiries"]}
    rkeys = sorted(set(ra) & set(rb))
    route_breaks = [k for k in rkeys if ra[k] and not rb[k]]
    route_fixes = [k for k in rkeys if not ra[k] and rb[k]]
    mean = lambda gs: S.safe_div(sum(x for g in gs for x in g), sum(len(g) for g in gs))  # noqa: E731
    return {
        "a": {"run_id": a["meta"]["run_id"], "label": a["meta"]["label"], "pipeline": a["meta"]["pipeline"]},
        "b": {"run_id": b["meta"]["run_id"], "label": b["meta"]["label"], "pipeline": b["meta"]["pipeline"]},
        "metrics": rows,
        "paired": {"n": len(keys), "b_fixes": b_fixes, "b_breaks": b_breaks,
                   "mcnemar_p": S.mcnemar_exact(len(b_breaks), len(b_fixes)),
                   "accuracy_delta_ci95": S.bootstrap_ci(diffs, mean) if diffs else (None, None),
                   "hot_recall_delta_ci95": S.bootstrap_ci(hot_diffs, mean) if hot_diffs else (None, None),
                   "route_fixes": route_fixes, "route_breaks": route_breaks,
                   "route_mcnemar_p": S.mcnemar_exact(len(route_breaks), len(route_fixes))},
    }


def compare_markdown(cmp: dict[str, Any]) -> str:
    def f(x: Any) -> str:
        return "—" if x is None else (f"{x:.4g}" if isinstance(x, float) else str(x))
    L = [f"# Comparison: A = {cmp['a']['label'] or cmp['a']['run_id']} vs B = {cmp['b']['label'] or cmp['b']['run_id']}", "",
         "| metric | A | B | B − A | |", "|---|---|---|---|---|"]
    for k, v in cmp["metrics"].items():
        mark = "" if v["better"] is None else ("better" if v["better"] else "**worse**")
        L.append(f"| {k} | {f(v['a'])} | {f(v['b'])} | {f(v['delta'])} | {mark} |")
    p = cmp["paired"]
    L += ["", f"Classification, paired on {p['n']} enquiries: B fixes {len(p['b_fixes'])}, B breaks {len(p['b_breaks'])}, "
          f"exact McNemar p = {p['mcnemar_p']:.3g}; accuracy Δ 95% CI {p['accuracy_delta_ci95']}; hot-recall Δ 95% CI {p['hot_recall_delta_ci95']}",
          f"Routing (preferred path): B fixes {len(p['route_fixes'])}, B breaks {len(p['route_breaks'])}, exact McNemar p = {p['route_mcnemar_p']:.3g}",
          f"Classification fixed: {', '.join(p['b_fixes']) or 'none'}", f"Classification broken: {', '.join(p['b_breaks']) or 'none'}",
          f"Routing broken: {', '.join(p['route_breaks']) or 'none'}", ""]
    return "\n".join(L)


def regress(baseline: dict[str, Any], candidate: dict[str, Any], tolerance: float = 0.0) -> tuple[bool, list[str]]:
    """Gate: no critical violations; no new violations or false merges; no drop in the gated rates beyond
    tolerance; no rise in forbidden routes; no enquiry flipped from correct to wrong in classification or routing."""
    cmp = compare(baseline, candidate)
    m, reasons = cmp["metrics"], []
    if candidate["meta"].get("aborted") or not all(r["complete"] for r in candidate["runs"]):
        reasons.append(f"candidate run incomplete: {candidate['meta'].get('aborted')}")
    if candidate["meta"].get("harness_errors"):
        reasons.append(f"candidate run has harness errors (not measured): {candidate['meta']['harness_errors']}")
    if (m["violations_critical"]["b"] or 0) > 0:
        reasons.append(f"candidate has {m['violations_critical']['b']} critical invariant violations")
    for k in GATED_COUNTS:
        if (m[k]["b"] or 0) > (m[k]["a"] or 0):
            reasons.append(f"{k} increased {m[k]['a']} -> {m[k]['b']}")
    for k in GATED_RATES:
        d = m[k]["delta"]
        if d is not None and d < -tolerance:
            reasons.append(f"{k} dropped by {-d:.3f}")
    for k in GATED_RATES_LOWER:
        d = m[k]["delta"]
        if d is not None and d > tolerance:
            reasons.append(f"{k} rose by {d:.3f}")
    p = cmp["paired"]
    if p["b_breaks"]:
        reasons.append(f"{len(p['b_breaks'])} enquiries flipped from correct to wrong: {', '.join(p['b_breaks'][:10])}")
    if p["route_breaks"]:
        reasons.append(f"{len(p['route_breaks'])} enquiries lost the preferred route: {', '.join(p['route_breaks'][:10])}")
    return (not reasons), reasons


def save(doc: dict[str, Any], out_dir: Path) -> Path:
    from .report import render_markdown
    d = out_dir / doc["meta"]["run_id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "results.json").write_text(json.dumps(doc, indent=1, default=str))
    (d / "cases.partial.jsonl").unlink(missing_ok=True)     # the complete results supersede the partial file
    (d / "report.md").write_text(render_markdown(doc))
    if not doc["meta"].get("redacted"):
        lines = ["case_id,enquiry,category,situation,gold,pred,confidence,final_status,preferred,loss,taxonomy,cause_annotation"]
        for f in doc["runs"][0]["aggregate"]["failures"]:
            lines.append(",".join(json.dumps(str(x if x is not None else "")) for x in
                                  [f["case_id"], f["enquiry"], f["category"], f["situation"], f["gold"], f["pred"],
                                   f["confidence"], f["final_status"], f["preferred"], f["loss"],
                                   "; ".join(f["taxonomy"]), ""]))
        (d / "failures.csv").write_text("\n".join(lines) + "\n")
    return d
