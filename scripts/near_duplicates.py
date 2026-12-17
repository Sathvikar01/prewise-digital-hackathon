"""Near-duplicate check between the holdout and the development set (re-audit D, MAJOR-2 and m7).

The leakage scan finds verbatim runs only. This check flags reworded copies and identity reuse:
- scenario similarity: token-set Jaccard over each case's message, form and reply text (words of four or more
  letters, a few stop words removed), holdout case against its nearest dev case. The threshold is the 90th
  percentile of dev-to-nearest-other-dev similarity (twins excluded), computed from dev itself.
- identity reuse: any person name, company, email, phone or handle that occurs in both splits.

It needs the holdout identity, so it runs only in the controlled environment, like the keyed leakage scan:

    PYTHONPATH=src python scripts/near_duplicates.py --identity PATH [--cases H060,H061,...]

- retired-profile clones (with --retired-rev): a current holdout case whose label profile (per enquiry: score,
  situation, preferred final status, need category, budget signals, timeline bucket, authority, disqualifier; plus
  the first event's source) equals that of a retired case, decrypted in memory from the holdout cipher at that
  git revision. A replacement must not carry a retired case's exposed label information (re-audit D, MAJOR-1).

It prints case ids and scores only, never case text. Exit 1 on any flag among the cases checked (default: all).
"""
from __future__ import annotations

import argparse
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from prewise_contracts.payloads import canonical_view  # noqa: E402
import subprocess  # noqa: E402

from prewise_eval.data import load_cases_file, load_holdout, parse_cases, retired_ids  # noqa: E402

STOP = set("that this with your have from what will want need also only just them they their there about would like "
           "into some been were when much more than very".split())
_WORD = re.compile(r"[a-z\u0900-\u0dff]+")


def case_text(c) -> str:
    out: list[str] = []
    for e in c.events:
        v = canonical_view(e.source, e.payload)
        out += [v.text or "", *[str(x) for x in v.form_fields.values()], v.sender_name or ""]
    out += [r.text or "" for r in c.replies]
    return " ".join(out)


def tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) >= 4 and w not in STOP}


def identities(c) -> set[tuple[str, str]]:
    s: set[tuple[str, str]] = set()
    for e in c.events:
        v = canonical_view(e.source, e.payload)
        for i in v.identifiers:
            s.add((i.type.value, i.value.lower()))
        if v.sender_name:
            s.add(("name", v.sender_name.lower()))
        for k in ("name", "full_name", "company", "company_name"):
            val = v.form_fields.get(k)
            if val:
                s.add(("company" if "company" in k else "name", str(val).lower()))
    for q in c.labels.enquiries:
        if q.fields.company.value:
            s.add(("company", q.fields.company.value["name"].lower()))
    return s


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def dev_threshold(dev) -> float:
    toks = {c.case_id: tokens(case_text(c)) for c in dev}
    twin = {c.case_id: c.pairing.pair_id for c in dev if c.pairing}
    nearest = []
    for c in dev:
        others = [jaccard(toks[c.case_id], toks[d.case_id]) for d in dev
                  if d.case_id != c.case_id and not (c.case_id in twin and twin.get(d.case_id) == twin[c.case_id])]
        nearest.append(max(others))
    nearest.sort()
    return nearest[int(0.9 * len(nearest))]


def check(holdout, dev, only: set[str] | None = None) -> tuple[float, list[str]]:
    thr = dev_threshold(dev)
    dtoks = {d.case_id: tokens(case_text(d)) for d in dev}
    dids = {d.case_id: identities(d) for d in dev}
    flags = []
    for h in holdout:
        if only is not None and h.case_id not in only:
            continue
        ht, hi = tokens(case_text(h)), identities(h)
        score, near = max((jaccard(ht, t), d) for d, t in dtoks.items())
        if score > thr:
            flags.append(f"{h.case_id}: nearest dev {near} similarity {score:.3f} > threshold {thr:.3f}")
        for d, ids in dids.items():
            shared = sorted({t for t, _ in hi & ids})
            if shared:
                flags.append(f"{h.case_id}: shares {shared} with dev {d}")
    return thr, flags


def profile(c) -> tuple:
    enq = []
    for q, d in zip(c.labels.enquiries, c.derived.enquiries):
        f = q.fields
        enq.append((d.score.value, d.situation, d.preferred.final_status.value,
                    (f.need.value or {}).get("service_category") if f.need.value else f.need.status.value,
                    tuple(sorted(x for x in d.signals_present if x.startswith("budget"))),
                    (f.timeline.value or {}).get("bucket") if f.timeline.value else f.timeline.status.value,
                    (f.decision_maker.value or {}).get("role") if f.decision_maker.value else f.decision_maker.status.value,
                    d.disqualifier))
    src = c.events[0].source
    return (getattr(src, "value", src), tuple(enq))


def retired_clones(holdout, identity: str, rev: str, only: set[str] | None = None) -> list[str]:
    blob = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:eval/data/holdout.jsonl.age"],
                          capture_output=True, check=True).stdout
    plain = subprocess.run(["age", "-d", "-i", identity], input=blob, capture_output=True, check=True).stdout
    retired = retired_ids()
    old = {c.case_id: profile(c) for c in parse_cases(plain.decode()) if c.case_id in retired}
    flags = []
    for h in holdout:
        if only is not None and h.case_id not in only:
            continue
        hp = profile(h)
        for rid, rp in old.items():
            if hp == rp:
                flags.append(f"{h.case_id}: label profile equals retired case {rid}")
    return flags


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--identity", required=True)
    ap.add_argument("--cases", help="comma-separated holdout ids to check (default: all)")
    ap.add_argument("--dev", default=str(ROOT / "eval" / "data" / "dev.jsonl"))
    ap.add_argument("--holdout", help="a plaintext holdout file to check instead of the sealed one (controlled use)")
    ap.add_argument("--retired-rev", help="git revision whose sealed holdout holds the retired cases")
    a = ap.parse_args()
    only = set(a.cases.split(",")) if a.cases else None
    holdout = load_cases_file(Path(a.holdout)) if a.holdout else load_holdout(a.identity)
    thr, flags = check(holdout, load_cases_file(Path(a.dev)), only)
    if a.retired_rev:
        flags += retired_clones(holdout, a.identity, a.retired_rev, only)
    for f in flags:
        print("FLAG:", f)
    print(f"near-duplicates: threshold {thr:.3f} (dev nearest-neighbour p90), {len(flags)} flags")
    return 1 if flags else 0


if __name__ == "__main__":
    raise SystemExit(main())
