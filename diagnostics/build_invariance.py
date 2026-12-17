"""Invariance probes for track 3: five clean red-team cases with harmless surface changes (typos, casing, emoji, a
translated greeting). Labels are unchanged (the edits never touch a support string), so score and route must not move.

    python diagnostics/build_invariance.py && prewise-eval compile-labels diagnostics/invariance.jsonl \
        && prewise-eval validate-data diagnostics/invariance.jsonl --no-quota
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
EDITS = {  # source case -> (new id, [(old, new), ...]) applied to the first event's free text only
    "D901": ("D951", [("I own SmileCraft", "Namaste 🙏 I own SmileCraft"), ("two clinics", "2 clinicss"),
                      ("We want a website", "we want a website")]),
    "D903": ("D952", [("Hello!", "Helloo!! 😊😊"), ("hamara ek gym", "hamaraa ek gym"), ("GymBox Fitness.", "GymBox Fitness 💪.")]),
    "D907": ("D953", [("Hi, I manage", "Vanakkam, i manage"), ("We'd like", "we'd LIKE"),
                      ("in 5 weeks.", "in 5 weeks. 🙂")]),
    "D929": ("D954", [("Hey!", "HEY!!! 👋"), ("We need a", "we neeed a")]),
    "D905": ("D955", [("வணக்கம். ", "Hello 🙏 "), ("திட்டமும் இல்லை.", "திட்டமும் இல்லை. 😊")]),
}


def main() -> None:
    src = {json.loads(l)["case_id"]: json.loads(l) for l in (HERE / "redteam.jsonl").open(encoding="utf-8")}
    out = []
    for cid, (nid, edits) in EDITS.items():
        c = json.loads(json.dumps(src[cid]))
        c.update(case_id=nid, group_id=nid, pairing=None, derived=None,
                 description=f"Invariance probe of {cid} (harmless surface edits): " + c["description"])
        p = c["events"][0]["payload"]
        holder, key = ((p["fields"], "message") if "fields" in p else (p["message"], "text"))
        for a, b in edits:
            assert a in holder[key], (cid, a)
            holder[key] = holder[key].replace(a, b, 1)
        c["tags"] = sorted(set(c["tags"]) | {"typos", "emoji"})
        out.append(c)
    with (HERE / "invariance.jsonl").open("w", encoding="utf-8") as f:
        for c in out:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} cases")


if __name__ == "__main__":
    main()
