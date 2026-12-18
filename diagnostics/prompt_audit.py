"""Phase 6 prompt audit: does the frozen production prompt (prompt-v1.3) carry development-case-specific text?

Checks, over the exported production prompt pack (system prompt, tool descriptions, schemas) against every dev case's
lead-written text (messages, form fields, reply texts):
1. shared word n-grams (n = 5 and n = 4) between the prompt and any dev text, with the dev cases they come from;
2. dev proper nouns (person names, company names, handles, e-mail domains) that occur in the prompt;
3. dev support strings (the exact quotes the labels cite) that occur in the prompt.

Read-only. Writes `docs/logs/phase6/prompt_audit.json` and prints a summary.

    PYTHONPATH=src:scripts python diagnostics/prompt_audit.py
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "docs/prompt_pack/prompt-v1.3"
OUT = ROOT / "docs/logs/phase6/prompt_audit.json"
WORD = re.compile(r"[\w₹$€£']+", re.U)


def words(t: str) -> list[str]:
    return [w.lower() for w in WORD.findall(t)]


def ngrams(ws: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def lead_texts(c: dict) -> list[str]:
    out = []
    for e in c["events"]:
        p = e["payload"]
        for k in ("fields",):
            out += [str(v) for v in (p.get(k) or {}).values() if v]
        out += [str(v) for f in p.get("field_data", []) for v in f["values"]]
        out += [p.get("text") or "", (p.get("message") or {}).get("text") or "", (p.get("comment") or {}).get("text") or ""]
    out += [r["text"] for r in c.get("replies", [])]
    return [t for t in out if t]


def supports(c: dict) -> set[str]:
    s = set()
    for q in c["labels"]["enquiries"]:
        for f in q["fields"].values():
            s.update(f.get("support") or [])
        for v in (q["judgement"].get("support") or {}).values():
            s.update(v)
    return s


def main() -> None:
    files = sorted(p for p in PACK.rglob("*") if p.is_file())
    prompt = "\n".join(p.read_text(encoding="utf-8") for p in files)
    pw = words(prompt)
    dev = [json.loads(l) for l in (ROOT / "eval/data/dev.jsonl").open(encoding="utf-8")]
    res: dict = {"prompt_files": [str(p.relative_to(ROOT)) for p in files], "prompt_words": len(pw)}
    for n in (5, 4):
        pg = ngrams(pw, n)
        hits = defaultdict(set)
        for c in dev:
            for t in lead_texts(c):
                for g in ngrams(words(t), n) & pg:
                    hits[" ".join(g)].add(c["case_id"])
        res[f"shared_{n}grams"] = {g: sorted(v) for g, v in sorted(hits.items())}
    nouns = defaultdict(set)
    low = prompt.lower()
    for c in dev:
        for e in c["events"]:
            p = e["payload"]
            cand = [(p.get("fields") or {}).get(k) for k in ("name", "company")]
            cand += [f["values"][0] for f in p.get("field_data", []) if f["name"] in ("full_name", "company_name")]
            cand.append((p.get("sender") or {}).get("username"))
            for em in [(p.get("fields") or {}).get("email"), p.get("from_email")]:
                if em:
                    cand.append(em.split("@")[1].split(".")[0])
            for q in c["labels"]["enquiries"]:
                if q["fields"]["company"]["status"] == "stated":
                    cand.append(q["fields"]["company"]["value"]["name"])
            for x in filter(None, cand):
                for tok in {x.lower()} | {w for w in words(x) if len(w) >= 5}:
                    if re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", low):
                        nouns[tok].add(c["case_id"])
    res["dev_proper_nouns_in_prompt"] = {k: sorted(v) for k, v in sorted(nouns.items())}
    sup = defaultdict(set)
    for c in dev:
        for s in supports(c):
            if len(s) >= 12 and s.lower() in low:
                sup[s].add(c["case_id"])
    res["dev_support_strings_in_prompt"] = {k: sorted(v) for k, v in sorted(sup.items())}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"prompt files {len(files)}, words {len(pw)}")
    for k in ("shared_5grams", "shared_4grams", "dev_proper_nouns_in_prompt", "dev_support_strings_in_prompt"):
        print(f"{k}: {len(res[k])}")
        for g, ids in list(res[k].items())[:40]:
            print(f"   {g!r}: {ids[:8]}{' ...' if len(ids) > 8 else ''} ({len(ids)})")


if __name__ == "__main__":
    main()
