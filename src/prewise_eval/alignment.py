"""Label <-> system enquiry alignment (docs/02 §10.6): maximum-weight bipartite matching on the Jaccard
overlap of inbound item sets (case event ids and reply ids), tie-broken by service category.

The matching is exact for any size (scipy's Hungarian solver, `linear_sum_assignment`). Remaining exact ties are
broken deterministically by input order: label enquiries in label order, system enquiries in snapshot order
(then enquiries seen only on inbound records, in record order)."""
from __future__ import annotations

from scipy.optimize import linear_sum_assignment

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
    """label enquiry key -> system enquiry id (or None): a maximum-weight matching; zero-weight pairs stay unmatched."""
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
    rows, cols = linear_sum_assignment(W, maximize=True)
    for i, j in zip(rows, cols):
        if W[i][j] > 0:
            result[labels[i].key] = sys_ids[j]
    return result


def resolve_one(case: Case, snap: SystemSnapshot, item_of_key: dict[str, str], enquiry_id: str | None) -> str | None:
    if enquiry_id is None:
        return None
    for k, v in align(case, snap, item_of_key).items():
        if v == enquiry_id:
            return k
    return None
