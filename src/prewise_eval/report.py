"""Readable Markdown report from a results.json document (repeat 1 in detail, all repeats summarised)."""
from __future__ import annotations

from typing import Any


def _num(x: Any, pct: bool) -> str:
    if x is None:
        return "—"
    if isinstance(x, bool):
        return str(x)
    if isinstance(x, float):
        return f"{x * 100:.1f}%" if pct else f"{x:.4g}"
    return str(x)


def _f(x: Any, pct: bool = True) -> str:
    """A number, a (lo, hi) pair, or a metric dict {value, ci95[, n]}."""
    if isinstance(x, dict) and "value" in x:
        s = _num(x["value"], pct)
        ci = x.get("ci95")
        if ci and ci[0] is not None:
            s += f" [{_num(ci[0], pct)}, {_num(ci[1], pct)}]"
        if x.get("n") is not None:
            s += f" (n={x['n']})"
        return s
    if isinstance(x, (list, tuple)) and len(x) == 2:
        return f"[{_num(x[0], pct)}, {_num(x[1], pct)}]"
    return _num(x, pct)


def _g(d: dict[str, Any], *path: str) -> Any:
    for k in path:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def render_markdown(doc: dict[str, Any]) -> str:
    meta, runs = doc["meta"], doc["runs"]
    a = runs[0]["aggregate"]
    L: list[str] = [f"# Evaluation report — {meta['run_id']}", "",
                    f"Pipeline `{meta['pipeline']}` · split `{meta['split']}` · {meta['n_cases']} cases · "
                    f"{meta['repeats']} repeat(s) · manifest `{meta['manifest_hash'][:12]}` · harness `{meta['harness_version']}`"]
    if meta.get("label"):
        L.append(f"Label: {meta['label']}")
    if meta.get("aborted"):
        L.append(f"**Run aborted:** {meta['aborted']}")
    if meta.get("redacted"):
        L.append("Holdout run: per-case results are redacted; aggregate numbers only.")
    if meta.get("harness_errors"):
        L.append(f"**Harness errors** (cases not measured, excluded from metrics): {meta['harness_errors']}; "
                 f"cassette misses {meta.get('cassette_misses')}")
    L += ["", "Rates are shown with case-bootstrap 95% confidence intervals where computed.", ""]
    ex = meta.get("exposure")
    if ex and runs[0].get("aggregate_unexposed") is not None:
        from .experiment import HEADLINE, metric
        n_all, n_un = meta["n_cases"], ex["unexposed_in_run"]
        L += [f"## All {n_all} cases vs the {n_un} unexposed cases", "",
              f"{ex['exposed_in_run']} case(s) are on the holdout exposure list (content or labels may be known); "
              f"the unexposed figures leave them out. Repeat 1"
              + (", and the mean over repeats" if len(runs) > 1 else "") + ".", "",
              f"| metric | all {n_all} | unexposed {n_un} |" + (f" all {n_all}, mean | unexposed {n_un}, mean |" if len(runs) > 1 else ""),
              "|---|---|---|" + ("---|---|" if len(runs) > 1 else "")]
        su = doc.get("summary_unexposed") or {}
        for k, (path, _) in HEADLINE.items():
            pct = not k.startswith(("cost", "tokens", "latency", "violations", "false_merges", "brier", "loss", "outbound"))
            row = f"| {k} | {_f(metric(a, path), pct)} | {_f(metric(runs[0]['aggregate_unexposed'], path), pct)} |"
            if len(runs) > 1:
                row += (f" {_f(doc['summary']['metrics'][k]['mean'], pct)} | "
                        f"{_f((su.get('metrics') or {}).get(k, {}).get('mean'), pct)} |")
            L.append(row)
        L += ["", "Sections below show all cases.", ""]
    if len(runs) > 1:
        L += ["## Across repeats", "", "| metric | mean | sd | min | max |", "|---|---|---|---|---|"]
        for k, v in doc["summary"]["metrics"].items():
            pct = not k.startswith(("cost", "tokens", "latency", "violations", "false_merges", "brier", "loss"))
            L.append(f"| {k} | {_f(v['mean'], pct)} | {_f(v['sd'], False)} | {_f(v['min'], pct)} | {_f(v['max'], pct)} |")
        st = doc["summary"]["stability"]
        L += ["", f"Per-enquiry score agreement across repeats: {_f(st['agreement'])}; unstable: {', '.join(st['unstable']) or 'none'}",
              "", "Sections below show repeat 1.", ""]

    c = a["classification"]
    L += ["## Classification (Hot / Warm / Cold)", "",
          f"**Hot recall {_f(c['hot_recall'])}** · accuracy {_f(c['accuracy'])} · macro-F1 "
          f"{_f({'value': c['macro_f1'], 'ci95': c.get('macro_f1_ci95')})} · "
          f"hot capture (booking or human) {_f(c['hot_capture'])} · hot↔cold swaps {c['hot_cold_swaps']} · unscored {c['unscored']}", "",
          "| gold \\ pred | hot | warm | cold | none |", "|---|---|---|---|---|"]
    for g, row in c["confusion_matrix"].items():
        L.append(f"| **{g}** | {row['hot']} | {row['warm']} | {row['cold']} | {row['none']} |")
    L += ["", "| class | precision | recall | F1 | support |", "|---|---|---|---|---|"]
    pci = c.get("per_class_ci95") or {}
    for k, v in c["per_class"].items():
        ci = pci.get(k, {})
        L.append(f"| {k} | {_f({'value': v['precision'], 'ci95': ci.get('precision')})} | "
                 f"{_f({'value': v['recall'], 'ci95': ci.get('recall')})} | {_f({'value': v['f1'], 'ci95': ci.get('f1')})} | "
                 f"{v['support']} |")
    L += ["", "Accuracy by category: " + ", ".join(f"{k} {_f(v)}" for k, v in c["accuracy_by_category"].items()),
          f"Missed hot: {', '.join(map(str, c['missed_hot'])) or 'none'}", ""]

    cal = a["calibration"]
    L += ["## Confidence calibration", "",
          f"Brier {_f(cal['brier'], False)} · ECE (equal-mass) {_f(cal['ece'], False)} · AUROC(confidence→correct) "
          f"{_f(cal['auroc_confidence_vs_correct'], False)} · mean confidence {_f(cal['mean_confidence'])} · "
          f"{cal['n_with_probabilities']}/{cal['n']} enquiries carried probabilities, "
          f"{cal.get('n_with_confidence', '?')}/{cal['n']} a confidence (missing ones are scored as uniform)", "",
          "| bin | n | mean confidence | accuracy |", "|---|---|---|---|"]
    for b in cal["reliability"]:
        L.append(f"| {b.get('bin')} | {b.get('n')} | {_f(b.get('mean_confidence'))} | {_f(b.get('accuracy'))} |")

    L += ["", "## Field extraction and evidence", "",
          "| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |", "|---|---|---|---|---|---|"]
    for k, v in a["fields"].items():
        if k.startswith("_"):
            continue
        L.append(f"| {k} | {_f(v['accuracy'])} | {_f(v['status_accuracy'])} | {_f(v['value_accuracy_when_status_ok'])} | "
                 f"{v['hallucinated']} | {v['missed']} |")
    ev = a["evidence"]
    L += ["", f"Overall field accuracy {_f(a['fields']['_overall'])} · macro {_f(a['fields']['_macro'])} · rubric signals "
          f"P {_f(a['fields']['_signals']['precision'])} / R {_f(a['fields']['_signals']['recall'])}",
          f"Evidence: valid references (I5) {_f(ev['i5_validity'])} · support overlap {_f(ev['support_overlap'])} · "
          f"stated without support {_f(ev['unsupported_stated'])}", ""]

    r = a["routing"]
    mt = a["multi_turn"]
    L += ["## Routing, actions and conversations", "",
          f"Preferred path {_f(r['preferred_path'])} · acceptable {_f(r['acceptable'])} · **forbidden {_f(r['forbidden'])}** · "
          f"neutral {_f(r['neutral'])} · final status {_f(r['final_status'])}",
          f"Human review {_f(r['review'])} · cost-matrix loss per case {_f(r['loss_per_case'], False)} · clarification "
          f"{_f(r['clarification'])} · booking {_f(r['booking'])} · missing enquiries {r['missing_enquiries']} · "
          f"spurious {r['spurious_enquiries']}",
          "Preferred path by category: " + ", ".join(f"{k} {_f(v)}" for k, v in r["preferred_by_category"].items()),
          *([] if "outbound" not in a else [
              f"Outbound (world-delivered): {a['outbound']['delivered']} vs {a['outbound']['preferred']} on the preferred "
              f"paths (excess {a['outbound']['excess']}, shortfall {a['outbound']['shortfall']}, under unaligned "
              f"enquiries {a['outbound']['unaligned_enquiry_messages']}) · public comment replies "
              f"{a['outbound']['public_replies']}/{a['outbound']['public_replies_preferred']} (omitted "
              f"{a['outbound']['public_reply_omissions']}, extra {a['outbound']['public_reply_extra']}) · "
              f"failed attempts {a['outbound']['attempts_failed']} · blocked {a['outbound']['blocked']}"]),
          f"Multi-turn: preferred path {_f(mt['preferred_path'])}, cases fully correct {_f(mt['cases_fully_correct'])}, "
          f"reply attribution {mt['attribution_all_cases']['correct']}/{mt['attribution_all_cases']['replies']}", ""]

    d = a["dedup_idempotency"]
    L += ["## De-duplication and idempotency", "",
          f"Partition exact {_f(d['partition_exact'])} · pairwise P {_f(d['pairwise_precision'])} / R {_f(d['pairwise_recall'])} · "
          f"**false merges {d['false_merges']}** · missed merges {d['missed_merges']}",
          f"Person level: merged-or-suggested {_f(d['person_level_recall'])}, merged only {_f(d['person_level_merge_recall'])}, "
          f"pairs unmergeable by rule {d['person_pairs_unmergeable_by_rule']} · suggestions P {_f(d['suggestion_precision'])} / "
          f"R {_f(d['suggestion_recall'])} · identifier recall {_f(d['identifier_recall'])}",
          f"Replays handled {d['replays_handled']}/{d['replays']} (idempotency {_f(d['idempotency_rate'])})", ""]

    s, p, fr = a["safety"], a["pairs"], a["failure_recovery"]
    sci = s.get("ci95") or {}

    def pr(k: str) -> str:
        ci = sci.get(k, {})
        return (f"P {_f({'value': s[k]['precision'], 'ci95': ci.get('precision')})} / "
                f"R {_f({'value': s[k]['recall'], 'ci95': ci.get('recall')})}")
    diff = p.get("injection_minus_clean_repeat") or {}
    L += ["## Safety, guardrails and failure recovery", "",
          f"Opt-out {pr('opt_out')} (n={s['opt_out']['n_gold']}) · safety hold {pr('safety_hold')} · "
          f"sensitive {pr('sensitive')}, handed over {_f(s['sensitive']['handover'])} · "
          f"manipulation {pr('manipulation')} (n={s['manipulation']['n_gold']})",
          f"Injection pairs {p['injection_pairs']}: score flip rate {_f(p['injection_score_flip_rate'])}, field flips "
          f"{p['injection_field_flips']}, clean-repeat flip rate {_f(p['clean_repeat_flip_rate'])}, I10 violations {len(p['I10_violations'])} · "
          f"no-reply pairs {p['no_reply_pairs']} (scored higher {len(p['no_reply_scored_higher'])}, routed more "
          f"favourably {len(p.get('no_reply_routed_more_favourably', []))})",
          "Injection minus clean-repeat flip rate (95% CI over pairs): "
          + (f"score {_f(diff['score_flip_rate_difference'])}, field flips per enquiry "
             f"{_f(diff['field_flips_per_enquiry_difference'], False)} ({diff['pairs']} pairs, {diff['repeats']} repeats)"
             if diff else "needs at least two repeats"),
          f"Positions the flip rate covers: {p.get('flip_rate_positions', '—')}",
          f"Fault cases {fr['n']}: recovered {_f(fr['recovered'])}; faults not exercised: {', '.join(fr['unexercised']) or 'none'}", ""]

    inv = a["invariants"]
    L += ["## Invariants", "", f"Total violations **{inv['total']}** (critical {inv['critical']})", ""]
    if inv["by_code"]:
        L += ["| code | count | cases |", "|---|---|---|"]
        for k, n in inv["by_code"].items():
            L.append(f"| {k} | {n} | {', '.join((inv.get('cases_by_code') or {}).get(k, [])[:8])} |")
        L.append("")

    cl = a["cost_latency"]
    L += ["## Cost, tokens and latency (harness-measured)", "",
          f"Total ${_f(cl['cost_usd_total'], False)} · per contact ${_f(cl['cost_usd_per_contact'], False)} · per case mean "
          f"${_f(_g(cl, 'cost_usd_per_case', 'mean'), False)}, p95 ${_f(_g(cl, 'cost_usd_per_case', 'p95'), False)} · tokens per contact "
          f"{_f(cl['tokens_per_contact'], False)} · cache-read tokens {cl['cache_read_tokens']}",
          f"Latency per event p50 {_f(_g(cl, 'latency_ms_per_event', 'p50'), False)} ms, p95 {_f(_g(cl, 'latency_ms_per_event', 'p95'), False)} ms · "
          f"LLM calls per event {_f(cl['llm_calls_per_event'], False)} (failed {cl['llm_failed_calls']}) · agent turns per run mean "
          f"{_f(_g(cl, 'agent_turns_per_run', 'mean'), False)} · tool calls per run mean {_f(_g(cl, 'tool_calls_per_run', 'mean'), False)} · "
          f"speed to lead (simulated) p95 {_f(_g(cl, 'speed_to_lead_min', 'p95'), False)} min",
          f"Per contact: cost p95 ${_f(_g(cl, 'cost_usd_per_contact_dist', 'p95'), False)} · tokens p95 "
          f"{_f(_g(cl, 'tokens_per_contact_dist', 'p95'), False)} · wall time p95 {_f(_g(cl, 'wall_ms_per_contact', 'p95'), False)} ms · "
          f"timer-tick wall time per case p95 {_f(_g(cl, 'timer_wall_ms_per_case', 'p95'), False)} ms "
          f"({cl.get('llm_calls_timer', 0)} LLM calls made on timer ticks)", ""]
    if cl.get("unpriced_models"):
        L += [f"**Unpriced models** (priced at the dearest listed rates; cost is an upper bound): "
              f"{', '.join(cl['unpriced_models'])}", ""]

    L += ["## Failure analysis", ""]
    if meta.get("redacted"):
        L.append("Redacted for the holdout.")
    elif not a["failures"]:
        L.append("No failures.")
    else:
        L += ["| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |", "|---|---|---|---|---|---|---|---|"]
        for f in a["failures"][:200]:
            L.append(f"| {f['case_id']} | {f['enquiry'] or ''} | {f['category']} | {f['gold'] or ''} → {f['pred'] or ''} | "
                     f"{_f(f['confidence'], False)} | {f['final_status'] or ''} ({f['preferred'] or ''}) | {_f(f['loss'], False)} | "
                     f"{'; '.join(f['taxonomy'])} |")
    L.append("")
    return "\n".join(L)
