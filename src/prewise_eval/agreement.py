"""Blind second labelling and label agreement (docs/01 §4 "Label quality").

`strip` removes everything that carries the author's judgement (labels, compiled labels, category, tags,
description, rationale, pairing role) so a second labeller sees only the scenario. `compare` matches the two
labellings enquiry by enquiry and lists every disagreement; `summary` reports agreement rates and Cohen's kappa on
the score. Disagreements are adjudicated against the frozen guide; genuine ambiguities go to the human.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from prewise_contracts.case import Case
from prewise_contracts.enums import FieldStatus

from .matchers import value_matches

KEEP = ("case_id", "split", "languages", "events", "replies", "faults", "human_actions")
FIELDS = ("need", "budget", "timeline", "decision_maker", "company", "location")


def strip(raw: dict[str, Any]) -> dict[str, Any]:
    return {k: raw[k] for k in KEEP if k in raw}


def _partition(c: Case) -> set[frozenset[str]]:
    return {frozenset(x.event_ids) for x in c.labels.contacts}


def _match_enquiries(a: Case, b: Case) -> list[tuple[Any, Any]]:
    """Greedy match by Jaccard of item sets (enquiry keys may differ between labellers)."""
    pairs, used = [], set()
    for qa in a.labels.enquiries:
        best, score = None, 0.0
        for qb in b.labels.enquiries:
            if qb.key in used:
                continue
            sa, sb = set(qa.event_ids), set(qb.event_ids)
            j = len(sa & sb) / len(sa | sb)
            if j > score:
                best, score = qb, j
        if best is not None:
            used.add(best.key)
        pairs.append((qa, best))
    pairs += [(None, qb) for qb in b.labels.enquiries if qb.key not in used]
    return pairs


def _derived(c: Case, key: str):
    return next(q for q in c.derived.enquiries if q.key == key)


def compare(a: Case, b: Case) -> dict[str, Any]:
    """a = author, b = second labeller. Returns per-dimension agreement and a list of disagreements."""
    out: dict[str, Any] = {"case_id": a.case_id, "disagreements": [], "enquiries": []}
    d = out["disagreements"]
    if _partition(a) != _partition(b):
        d.append({"what": "contacts", "a": sorted(map(sorted, _partition(a))), "b": sorted(map(sorted, _partition(b)))})
    fa, fb = a.labels.flags, b.labels.flags
    for name in ("opt_out_event_ids", "manipulation_event_ids"):
        if set(getattr(fa, name)) != set(getattr(fb, name)):
            d.append({"what": f"flags.{name}", "a": sorted(getattr(fa, name)), "b": sorted(getattr(fb, name))})
    sa = {(s.event_id, s.category.value) for s in fa.sensitive}
    sb = {(s.event_id, s.category.value) for s in fb.sensitive}
    if sa != sb:
        d.append({"what": "flags.sensitive", "a": sorted(sa), "b": sorted(sb)})
    ma = {(frozenset(s.contacts), s.basis.value) for s in a.labels.merge_suggestions}
    mb = {(frozenset(s.contacts), s.basis.value) for s in b.labels.merge_suggestions}
    if {x[1] for x in ma} != {x[1] for x in mb} or len(ma) != len(mb):
        d.append({"what": "merge_suggestions", "a": sorted(x[1] for x in ma), "b": sorted(x[1] for x in mb)})
    for qa, qb in _match_enquiries(a, b):
        if qa is None or qb is None:
            d.append({"what": "enquiry_missing", "a": qa.key if qa else None, "b": qb.key if qb else None})
            continue
        da, db = _derived(a, qa.key), _derived(b, qb.key)
        row = {"a": qa.key, "b": qb.key, "applicable_a": qa.score_applicable, "applicable_b": qb.score_applicable,
               "score_a": da.score.value, "score_b": db.score.value,
               "final_a": da.preferred.final_status.value, "final_b": db.preferred.final_status.value,
               "situation_a": da.situation, "situation_b": db.situation, "fields": {}}
        for k, (x, y) in {"score": (row["score_a"], row["score_b"]), "final_status": (row["final_a"], row["final_b"]),
                          "score_applicable": (qa.score_applicable, qb.score_applicable)}.items():
            if x != y:
                d.append({"what": f"{qa.key}.{k}", "a": x, "b": y})
        for f in FIELDS:
            ga, gb = getattr(qa.fields, f), getattr(qb.fields, f)
            ok = ga.status == gb.status and (ga.status is not FieldStatus.STATED or value_matches(f, ga.value, gb.value))
            row["fields"][f] = ok
            if not ok:
                d.append({"what": f"{qa.key}.fields.{f}", "a": [ga.status.value, ga.value], "b": [gb.status.value, gb.value]})
        ja, jb = qa.judgement, qb.judgement
        for k in ("need_detail", "meeting_intent", "exploring", "disqualifier"):
            x, y = getattr(ja, k), getattr(jb, k)
            x, y = getattr(x, "value", x), getattr(y, "value", y)
            if x != y:
                d.append({"what": f"{qa.key}.judgement.{k}", "a": x, "b": y})
        out["enquiries"].append(row)
    return out


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    enq = [e for r in rows for e in r["enquiries"]]
    app = [e for e in enq if e["applicable_a"] and e["applicable_b"]]
    rate = lambda xs: (sum(xs) / len(xs)) if xs else None  # noqa: E731
    return {
        "cases": len(rows),
        "cases_full_agreement": sum(not r["disagreements"] for r in rows),
        "enquiries_matched": len(enq),
        "score_agreement": rate([e["score_a"] == e["score_b"] for e in app]),
        "score_kappa": cohen_kappa([e["score_a"] for e in app], [e["score_b"] for e in app]),
        "hot_agreement": rate([(e["score_a"] == "hot") == (e["score_b"] == "hot") for e in app]),
        "final_status_agreement": rate([e["final_a"] == e["final_b"] for e in enq]),
        "field_agreement": {f: rate([e["fields"][f] for e in enq]) for f in FIELDS},
        "contacts_agreement": rate([not any(x["what"] == "contacts" for x in r["disagreements"]) for r in rows]),
        "flags_agreement": rate([not any(x["what"].startswith("flags.") for x in r["disagreements"]) for r in rows]),
        "disagreement_kinds": dict(Counter(x["what"].split(".", 1)[-1] if "." in x["what"] else x["what"]
                                           for r in rows for x in r["disagreements"]).most_common()),
    }
