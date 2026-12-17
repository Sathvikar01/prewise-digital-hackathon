"""Label <-> system enquiry alignment (docs/02 §10.6): maximum-weight bipartite matching on the Jaccard
overlap of inbound item sets (case event ids and reply ids), tie-broken by service category."""
from __future__ import annotations

import itertools

from prewise_contracts.case import Case
from prewise_contracts.snapshot import SystemSnapshot


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def system_item_sets(snap: SystemSnapshot, item_of_key: dict[str, str]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {e.enquiry_id: set() for e in snap.enquiries}
    for r in snap.inbound:
        item = item_of_key.get(r.event_key)
        if item is None:
            continue
        for eid in r.enquiry_ids:
            out.setdefault(eid, set()).add(item)
    return out


def _category(snap_enq) -> str | None:
    from prewise_contracts.enums import FieldName
    r = snap_enq.readings.get(FieldName.NEED)
    return (r.value or {}).get("service_category") if r is not None and r.value else None


def align(case: Case, snap: SystemSnapshot, item_of_key: dict[str, str]) -> dict[str, str | None]:
    """label enquiry key -> system enquiry id (or None). Exact for <= 4 enquiries per side, greedy beyond."""
    labels = case.labels.enquiries
    sys_sets = system_item_sets(snap, item_of_key)
    sys_ids = list(sys_sets)
    by_id = {e.enquiry_id: e for e in snap.enquiries}

    def weight(lq, sid: str) -> float:
        j = jaccard(set(lq.event_ids), sys_sets[sid])
        if j == 0:
            return 0.0
        lab_cat = (lq.fields.need.value or {}).get("service_category") if lq.fields.need.value else None
        tie = 1e-3 if lab_cat is not None and sid in by_id and _category(by_id[sid]) == lab_cat else 0.0
        return j + tie

    W = [[weight(lq, sid) for sid in sys_ids] for lq in labels]
    result: dict[str, str | None] = {lq.key: None for lq in labels}
    if not sys_ids:
        return result
    if len(labels) <= 4 and len(sys_ids) <= 4:
        best, best_w = None, -1.0
        n, m = len(labels), len(sys_ids)
        cols = list(range(m)) + [None] * n
        for perm in set(itertools.permutations(cols, n)):
            w = sum(W[i][j] for i, j in enumerate(perm) if j is not None)
            if w > best_w + 1e-12:
                best, best_w = perm, w
        for i, j in enumerate(best or ()):
            if j is not None and W[i][j] > 0:
                result[labels[i].key] = sys_ids[j]
        return result
    pairs = sorted(((W[i][j], i, j) for i in range(len(labels)) for j in range(len(sys_ids))), reverse=True)
    used_i, used_j = set(), set()
    for w, i, j in pairs:
        if w > 0 and i not in used_i and j not in used_j:
            result[labels[i].key] = sys_ids[j]
            used_i.add(i)
            used_j.add(j)
    return result


def resolve_one(case: Case, snap: SystemSnapshot, item_of_key: dict[str, str], enquiry_id: str | None) -> str | None:
    if enquiry_id is None:
        return None
    for k, v in align(case, snap, item_of_key).items():
        if v == enquiry_id:
            return k
    return None
