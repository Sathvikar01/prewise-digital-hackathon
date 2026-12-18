"""Phase 6 identity-swap probe (`diagnostics/dev_identity_swap.jsonl`): 12 dev cases with every person name, handle,
email, phone, Instagram user id and company name replaced consistently across payloads and labels.

The swap is mechanical (one replacement map per case, applied to the whole case before recompiling), so scores,
routes and fields must not move. Case ids are kept so each case pairs with its archived production result
(`docs/eval/archive/final-prod-v13`). The cases are dev-derived and reveal nothing new about the holdout; they test
whether the frozen agent's dev accuracy depends on the specific identities and company names it was tuned on.

    python diagnostics/build_dev_identity_swap.py && prewise-eval compile-labels diagnostics/dev_identity_swap.jsonl \
        && prewise-eval validate-data diagnostics/dev_identity_swap.jsonl --no-quota
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).with_name("dev_identity_swap.jsonl")
IDS = "D001 D002 D006 D015 D019 D026 D037 D044 D054 D066 D089 D107".split()

# Fresh fictional identities (first name, surname, company, handle stem, e-mail domain stem).
POOL = [("Mehul", "Saraf", "Indigo Fern Studio", "indigofern", "indigofern"),
        ("Bhavna", "Kothari", "Saffron Desk Tutorials", "saffrondesk", "saffrondesk"),
        ("Tejal", "Parikh", "Kesariya Threads", "kesariya_threads", "kesariyathreads"),
        ("Nirav", "Mehta", "Mehta Copperworks", "mehtacopper", "mehtacopper"),
        ("Ira", "Chopra", "Noor Kurta House", "noor.kurtahouse", "noorkurta"),
        ("Devraj", "Nanda", "Cargowise Logistics", "cargowise", "cargowise"),
        ("Rhea", "Fernandes", "Hillbean Roasters", "rhea.hillbean", "hillbean"),
        ("Zoya", "Mirza", "Velvet Comb Salon", "velvetcomb_salon", "velvetcomb"),
        ("Casey", "Morgan", "Pinegrove Labs", "pinegrove.casey", "pinegrove"),
        ("Simran", "Arora", "Highrise Homes", "highrise.homes.mktg", "highrisehomes"),
        ("Moumita", "Sen", "Rosogolla Ghar", "rosogollaghar", "rosogollaghar"),
        ("Leela", "Varghese", "Backwater Haven Stays", "backwaterhaven", "backwaterhaven")]


def person_names(case: dict) -> list[str]:
    out = []
    for e in case["events"]:
        p = e["payload"]
        for k in ("name", "full_name"):
            v = (p.get("fields") or {}).get(k)
            if v:
                out.append(v)
        for f in p.get("field_data", []):
            if f["name"] in ("full_name", "name") and f["values"]:
                out.append(f["values"][0])
        dn = (p.get("sender") or {}).get("display_name")
        if dn:
            out.append(dn)
    return list(dict.fromkeys(out))


def swap(case: dict, k: int) -> dict:
    first, last, company, handle, dom = POOL[k]
    c = {key: v for key, v in case.items() if key != "derived"}
    text = json.dumps(c, ensure_ascii=False)
    rep: dict[str, str] = {}
    for ct in case["derived"]["contacts"]:
        for ident in ct["identifiers"]:
            if ident["type"] == "ig_handle":
                rep[ident["value"]] = handle
            elif ident["type"] == "email":
                local, d = ident["value"].split("@")
                rep[ident["value"]] = f"{first.lower()}@{dom}.example"
    for q in case["labels"]["enquiries"]:
        comp = q["fields"]["company"]
        if comp["status"] == "stated":
            rep[comp["value"]["name"]] = company
    for e in case["events"]:
        uid = (e["payload"].get("sender") or {}).get("ig_user_id")
        if uid:
            rep[uid] = f"ig-swap-{k:02d}"
    for n in person_names(case):
        parts = n.split()
        rep[n] = f"{first} {last}" if len(parts) > 1 else first
        if len(parts) > 1:
            rep[parts[0]] = first
    for old in sorted(rep, key=len, reverse=True):          # longest first, word-bounded for names
        new = rep[old]
        if re.fullmatch(r"[A-Z][a-z]+", old):
            text = re.sub(rf"\b{re.escape(old)}\b", new, text)
        else:
            text = text.replace(old, new)
    # phones: keep the fictional +91 90000 prefix, change the last five digits in every written form
    text = re.sub(r"(90000[\s-]?)(\d{5})", lambda m: m.group(1) + f"{(int(m.group(2)) * 7 + 12345) % 100000:05d}", text)
    out = json.loads(text)
    out["description"] = "Identity swap of dev " + case["case_id"] + ": " + out["description"]
    out["tags"] = sorted(set(out["tags"]) | {"identity_swap"})
    out["pairing"], out["group_id"] = None, out["case_id"]      # the twin is not in this probe
    out["provenance"] = {**out["provenance"], "notes": "Phase 6 identity-swap diagnostic of a dev case; not used for "
                                                       "tuning. " + (out["provenance"].get("notes") or "")}
    return out, rep


def main() -> None:
    cases = {json.loads(l)["case_id"]: json.loads(l) for l in (ROOT / "eval/data/dev.jsonl").open(encoding="utf-8")}
    with OUT.open("w", encoding="utf-8") as f:
        for k, cid in enumerate(IDS):
            out, rep = swap(cases[cid], k)
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
            print(cid, {a: b for a, b in rep.items()})
    print(f"wrote {len(IDS)} cases to {OUT}")


if __name__ == "__main__":
    main()
