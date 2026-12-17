"""Label adjudication as run in the Phase 2 session (docs/logs/phase2/label_review.md).

Kept for traceability. Paths point to the session scratchpad, where the authors files, the blind second
labellings and the holdout plaintext lived; they are not in the repository (the holdout only as a cipher).
"""
import copy, json, sys
from pathlib import Path
from prewise_contracts.case import Case
from prewise_eval.labels import with_derived
from prewise_eval.agreement import compare, summary

S = Path("/tmp/claude-0/s/445729429370/scratchpad")
out = Path(sys.argv[1])
load = lambda p: [json.loads(l) for l in open(p)]
RELABEL = {("dev", p): f"relabel/dev_{p}/out" for p in "ABCD"} | {("holdout", p): f"relabel/holdout_{p}/out" for p in "AB"}
second = {c["case_id"]: c for p in RELABEL.values() for c in load(S / p / "cases.jsonl")}
compiled = lambda d: with_derived(Case.model_validate({k: v for k, v in d.items() if k != "derived"}))
log = []

def enq(case, key):
    return next(q for q in case["labels"]["enquiries"] if q["key"] == key)

def by_events(case, q):
    return next(x for x in case["labels"]["enquiries"] if sorted(x["event_ids"]) == sorted(q["event_ids"]))

def walk_locations(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "location" and isinstance(v, dict) and "status" in v:
                yield obj
            else:
                yield from walk_locations(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_locations(v)

# L1 (leakage scan): stock phrases that independently written dev and holdout cases share verbatim
# (8-word shingles). The dev side is paraphrased, everywhere it occurs (text and supports), so the
# repository holds no 8-word run of holdout text.
PARAPHRASE: dict[str, list[tuple[str, str]]] = {}   # D029, D068, D051: the literal phrases are withheld here,
# because each is an 8-word run of holdout text; the session copy held them (docs/logs/phase2/label_review.md §3, L1)


def paraphrase(case):
    s = json.dumps(case, ensure_ascii=False)
    for old, new in PARAPHRASE.get(case["case_id"], []):
        assert old in s, case["case_id"]
        s = s.replace(json.dumps(old, ensure_ascii=False)[1:-1], json.dumps(new, ensure_ascii=False)[1:-1])
        log.append(f"{case['case_id']}: paraphrased a stock phrase shared with a holdout case (L1)")
    return json.loads(s)


def adj(case):
    cid = case["case_id"]
    n0 = len(log)
    # A1 (labels-1.4.0 §3 location): country follows from an unambiguous stated city
    if cid.startswith("H") and int(cid[1:]) >= 26:
        for q in case["labels"]["enquiries"]:
            ref = by_events(second[cid], q)["fields"]["location"]
            for holder in walk_locations(q):
                v = holder["location"]
                if v["status"] == "stated" and v["value"].get("city") and not v["value"].get("country"):
                    assert ref["status"] == "stated" and ref["value"]["city"] == v["value"]["city"], (cid, ref, v)
                    v["value"]["country"] = ref["value"]["country"]
                    v["value"]["in_service_region"] = ref["value"]["in_service_region"]
                    log.append(f"{cid} {q['key']}: location country {ref['value']['country']} from city {v['value']['city']} (A1)")
    # A4 (labels-1.4.0 money): "stretch to 90k" is a maximum
    if cid == "H041":
        b = enq(case, "q1")["fields"]["budget"]
        assert b["value"]["min_inr"] == 90000 and b["value"]["max_inr"] == 90000
        b["value"]["min_inr"] = None
        log.append("H041 q1: budget max 90000 only ('stretch to', A4)")
    # D086: "Hum Indore se ek IT staffing company hai" states the location (second labeller right)
    if cid == "D086":
        q = enq(case, "q1")
        q["fields"]["location"] = copy.deepcopy(by_events(second[cid], q)["fields"]["location"])
        log.append("D086 q1: location stated, Indore, India (second labeller)")
    tags = [{"bn-Beng": "bn", "hi-Deva": "hi"}.get(x, x) for x in case["languages"]]
    if tags != case["languages"]:                 # one tag convention: bare code = native script
        log.append(f"{cid}: language tags {case['languages']} -> {tags}")
        case["languages"] = list(dict.fromkeys(tags))
    return len(log) > n0

for split, parts in [("dev", "ABCD"), ("holdout", "AB")]:
    rows, agree = [], []
    for p in parts:
        for d in load(S / split / p / "cases.jsonl"):
            b = second[d["case_id"]]
            da, db = copy.deepcopy(d), copy.deepcopy(b)
            if d["case_id"] == "H041":                     # both wrote (90000, 90000): same A4 correction on both sides
                for x in (da, db):
                    enq(x, "q1")["fields"]["budget"]["value"]["min_inr"] = None
            r = compare(compiled(da), compiled(db))        # blind agreement, before adjudication
            agree.append(r)
            d = paraphrase(d)
            changed = adj(d)
            disagreed = bool(r["disagreements"])
            d["provenance"]["second_labeller"] = b["provenance"]["author"]
            d["provenance"]["agreement"] = "adjudicated_by_reviewer" if (changed or disagreed) else "agreed"
            if changed or disagreed:
                d["provenance"]["notes"] = "label review: see docs/logs/phase2/label_review.md"
            rows.append(compiled(d))
    (out / f"agreement_{split}.json").write_text(json.dumps({"summary": summary(agree), "cases": agree}, indent=1, default=str))
    rows.sort(key=lambda c: c.case_id)
    (out / f"{split}.jsonl").write_text("".join(json.dumps(c.model_dump(mode="json", exclude_none=False), ensure_ascii=False) + "\n" for c in rows))
    print(split, len(rows))
(out / "adjudication_log.txt").write_text("\n".join(log) + "\n")
print(len(log), "adjustments")
