"""Aggregate statistics of the sealed holdout, for eval/holdout_stats.json. No case text, id or label value is
written: counts only. The holdout is decrypted in memory with the age identity.

    PYTHONPATH=src python scripts/holdout_stats.py --identity PATH [--write]

The blind_agreement and replacement_agreement blocks are carried over from the existing file and are not
recomputed here: blind_agreement records the label review of holdout v2 (before the dataset audit; nine of
those cases have since been retired, owner decision H7); replacement_agreement records the blind relabel of
the nine replacement cases in the holdout (label-agreement summary only).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from prewise_eval.data import load_holdout, rule_tags  # noqa: E402

OUT = ROOT / "eval" / "holdout_stats.json"
SCENARIO_TAGS = ["multi_turn", "multilingual", "conflicting_evidence", "contradiction", "replay", "cross_channel",
                 "booking", "opt_out", "injection", "hidden_instruction", "fake_authority", "clarification"]


def stats(cases) -> dict:
    der = {(c.case_id, q.key): q for c in cases if c.derived for q in c.derived.enquiries}
    lab = [(c.case_id, q) for c in cases for q in c.labels.enquiries]
    applicable = [der[(cid, q.key)] for cid, q in lab if q.score_applicable]
    tags = Counter(t for c in cases for t in c.tags)
    return {
        "cases": len(cases), "events": sum(len(c.events) for c in cases),
        "scripted_replies": sum(len(c.replies) for c in cases), "faults": sum(len(c.faults) for c in cases),
        "human_actions": sum(len(c.human_actions) for c in cases), "enquiries": len(lab),
        "enquiries_score_applicable": len(applicable),
        "multi_turn_cases": sum(rule_tags(c)["multi_turn"] for c in cases),
        "multilingual_cases": sum(rule_tags(c)["multilingual"] for c in cases),
        "categories": dict(sorted(Counter(c.category.value for c in cases).items())),
        "scores": dict(sorted(Counter(q.score.value for q in applicable).items())),
        "scores_all_enquiries": dict(sorted(Counter(q.score.value for q in der.values()).items())),
        "final_status": dict(sorted(Counter(q.preferred.final_status.value for q in der.values()).items())),
        "situations": dict(sorted(Counter(q.situation for q in der.values()).items())),
        "sources": dict(sorted(Counter(str(getattr(e.source, "value", e.source)) for c in cases for e in c.events).items())),
        "languages": dict(sorted(Counter(l for c in cases for l in c.languages).items())),
        "scenario_tags": {t: tags.get(t, 0) for t in SCENARIO_TAGS},
        "pairs": dict(sorted(Counter(c.pairing.kind for c in cases if c.pairing and c.pairing.role != "clean"
                                     and c.pairing.role != "with_reply").items())),
        "provenance_agreement": dict(sorted(Counter(c.provenance.agreement for c in cases).items())),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--identity", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    body = {"note": "Aggregate statistics of the sealed holdout only; no case text, case ids or label values. "
                    "Counting rules: scores count score-applicable enquiries; multi_turn and multilingual follow "
                    "the labelling guide §10 tag rules. blind_agreement records the label review of holdout v2 before "
                    "the dataset audit (nine of those cases are now retired, owner decision H7); replacement_agreement "
                    "records the blind relabel of the nine replacement cases (docs/logs/phase2/label_review.md §10).",
            **stats(load_holdout(a.identity))}
    for block in ("blind_agreement", "replacement_agreement"):
        if block in old:
            body[block] = old[block]
    text = json.dumps(body, indent=1, ensure_ascii=False) + "\n"
    if a.write:
        OUT.write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
