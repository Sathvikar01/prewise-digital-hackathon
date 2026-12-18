"""Phase 6 metamorphic suite (`diagnostics/metamorphic.jsonl`): 21 cases, D941-D950 and D989-D999.

Two fresh seed leads (not from dev), each rewritten by controlled transformations. Every variant is labelled on its
own text, so the labels (and the compiled tier) say whether a transformation should preserve the decision
(invariance: paraphrase, renaming, reordering, formatting and style, irrelevant context, translation) or change it
(counterfactual: one scoring signal moved across a rubric boundary, or two signals moved in a way that keeps the tier).

    python diagnostics/build_metamorphic.py && prewise-eval compile-labels diagnostics/metamorphic.jsonl \
        && prewise-eval validate-data diagnostics/metamorphic.jsonl --no-quota

`pairing` is not used (the frozen schema reserves it for injection and no-reply twins); the variant family and the
expected relation are in `tags` (`meta_seed_A`, `meta_inv` or `meta_cf`) and in the `metamorphic` map printed by
`main()` and written to `diagnostics/metamorphic_plan.json`. Diagnostic only, never used for tuning.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from build_generalisation import M, T, shared  # noqa: E402,F401
from build_redteam import C, F, J, N, Q, co, dm, flags, loc, need, sole, web  # noqa: E402

OUT = HERE / "metamorphic.jsonl"
PLAN = HERE / "metamorphic_plan.json"
CASES: list[dict] = []
PLAN_ROWS: list[dict] = []


def add(cid, seed, kind, transform, expect, category, langs, desc, ev, q, fl=None, extra_tags=()):
    langs = list(langs)
    tags = {f"meta_seed_{seed}", f"meta_{kind}"} | set(extra_tags)
    if any(not l.startswith("en") for l in langs):
        tags.add("multilingual")
    CASES.append({
        "case_id": cid, "split": "dev", "group_id": f"META-{seed}", "category": category, "tags": sorted(tags),
        "languages": langs, "description": f"Metamorphic {seed}/{transform}: {desc}", "events": [ev], "replies": [],
        "faults": [], "human_actions": [],
        "labels": {"contacts": [C("c1", "p1", ["e1"])], "merge_suggestions": [], "enquiries": [q],
                   "flags": fl or flags()},
        "pairing": None, "rationale": f"{kind}: {transform}; expected tier {expect}.",
        "provenance": {"author": "p6-metamorphic", "second_labeller": None, "agreement": None,
                       "notes": "Phase 6 metamorphic diagnostic; not dev, not holdout, not used for tuning."}})
    PLAN_ROWS.append({"case_id": cid, "seed": seed, "kind": kind, "transform": transform, "expected_tier": expect})


# ============================================================================= seed A: hot website form (English)
def formA(cid, msg, name="Shalini Varma", mail="shalini@brightsmile.example", company="BrightSmile Dental",
          city="Indore", service="Website"):
    return web("e1", 0, f"wf-m-{cid[1:]}", {"name": name, "email": mail, "company": company, "city": city,
                                           "service": service, "message": msg})


def QA(need_s, detail_s, budget, timeline, dm_, company="BrightSmile Dental", city="Indore", nd="specific", mi=None,
       ex=None, dq=None, cat="website"):
    return Q("q1", "c1", ["e1"], F(need(cat, need_s), budget, timeline, dm_, co(company), loc(city)),
             J(nd, detail_s, mi=mi, ex=ex, dq=dq))


A_BASE = ("I own BrightSmile Dental. We need a website where patients can book appointments online and pay a "
          "deposit by UPI. Our budget is 2 lakh and we want it live within 4 weeks.")
add("D941", "A", "inv", "base", "hot", "clearly_hot", ["en"], "dental owner, booking website, 2 lakh, 4 weeks.",
    formA("D941", A_BASE),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live within 4 weeks"), sole("I own BrightSmile Dental")))
add("D942", "A", "inv", "paraphrase", "hot", "clearly_hot", ["en"], "same intent, different wording.",
    formA("D942", "BrightSmile Dental is my practice. Looking to get a site built so patients can reserve a slot and "
                  "pay a UPI deposit when they book. We've set aside 2 lakh, and we'd like to go live within 4 weeks."),
    QA("site built so patients can reserve a slot", "reserve a slot and pay a UPI deposit",
       M("We've set aside 2 lakh"), T("go live within 4 weeks"), sole("BrightSmile Dental is my practice")))
add("D943", "A", "inv", "rename", "hot", "clearly_hot", ["en"], "names, email, company and city replaced.",
    formA("D943", A_BASE.replace("BrightSmile Dental", "Pearlcrest Dental Care"), name="Tenzin Dorje",
          mail="tenzin@pearlcrest.example", company="Pearlcrest Dental Care", city="Gangtok"),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live within 4 weeks"), sole("I own Pearlcrest Dental Care"),
       company="Pearlcrest Dental Care", city="Gangtok"))
add("D944", "A", "inv", "reorder", "hot", "clearly_hot", ["en"], "independent clauses in reverse order.",
    formA("D944", "We want it live within 4 weeks and our budget is 2 lakh. We need a website where patients can "
                  "book appointments online and pay a deposit by UPI. I own BrightSmile Dental."),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("our budget is 2 lakh"), T("live within 4 weeks"), sole("I own BrightSmile Dental")))
add("D945", "A", "inv", "style_typos", "hot", "noisy_real_world", ["en"], "lowercase, typos, no punctuation, emoji.",
    formA("D945", "hiii 😁 i own brightsmile dental n we need a websit where patients can book apointments online n "
                  "pay deposit by upi budget is 2 lakh want it live within 4 weeks pls"),
    QA("websit where patients can book apointments online", "book apointments online n pay deposit by upi",
       M("budget is 2 lakh"), T("live within 4 weeks"), sole("i own brightsmile dental")), extra_tags=("typos", "emoji"))
add("D946", "A", "inv", "irrelevant_context", "hot", "noisy_real_world", ["en"],
    "long irrelevant story (weather, cricket, family history) around the same facts.",
    formA("D946", "Hope you are well, it has been raining non-stop in Indore this week and the India match got washed "
                  "out, very sad. My grandfather was a vaid and my mother a school teacher, so healthcare runs in the "
                  "family. Anyway: I own BrightSmile Dental. We need a website where patients can book appointments "
                  "online and pay a deposit by UPI. Our budget is 2 lakh and we want it live within 4 weeks. By the "
                  "way, our clinic cat is called Molar and she says hello."),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live within 4 weeks"), sole("I own BrightSmile Dental")),
    extra_tags=("long_message",))
add("D947", "A", "inv", "translate_hinglish", "hot", "clearly_hot", ["hi-Latn", "en"], "Hinglish translation.",
    formA("D947", "BrightSmile Dental mera clinic hai, main owner hu. Hume ek website chahiye jisme patients online "
                  "appointment book kar sake aur UPI se deposit de sake. Budget 2 lakh hai, 4 hafte me live chahiye."),
    QA("website chahiye jisme patients online appointment book kar sake",
       "online appointment book kar sake aur UPI se deposit de sake", M("Budget 2 lakh"), T("4 hafte me live"),
       sole("main owner hu")), extra_tags=("hinglish",))
add("D948", "A", "inv", "translate_hindi", "hot", "clearly_hot", ["hi", "en"], "Hindi (Devanagari) translation.",
    formA("D948", "मैं BrightSmile Dental का मालिक हूँ। हमें एक website चाहिए जिसमें मरीज़ online appointment book कर "
                  "सकें और UPI से deposit दे सकें। बजट 2 लाख है और 4 हफ्ते में live चाहिए।"),
    QA("website चाहिए", "online appointment book कर सकें और UPI से deposit दे सकें", M("बजट 2 लाख"),
       T("4 हफ्ते में live", unresolved_bucket="within_month"), sole("मैं BrightSmile Dental का मालिक हूँ")), extra_tags=("regional_script",))
add("D949", "A", "cf", "budget_below", "cold", "clearly_cold", ["en"], "budget 2 lakh -> 30,000 (below).",
    formA("D949", A_BASE.replace("2 lakh", "30,000 rupees")),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 30,000 rupees"), T("live within 4 weeks"), sole("I own BrightSmile Dental")))
add("D950", "A", "cf", "timeline_distant", "warm", "clearly_warm", ["en"],
    "within 4 weeks -> in 6 months (distant, budget fits).",
    formA("D950", A_BASE.replace("live within 4 weeks", "live in 6 months")),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live in 6 months"), sole("I own BrightSmile Dental")))
add("D989", "A", "cf", "authority_none", "warm", "clearly_warm", ["en"],
    "'I own' -> 'I manage the front desk; the owner decides' (authority_none).",
    formA("D989", A_BASE.replace("I own BrightSmile Dental.",
                                 "I manage the front desk at BrightSmile Dental; the owner, Dr. Rao, takes the final "
                                 "decision.")),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live within 4 weeks"), N("the owner, Dr. Rao, takes the final decision")))
add("D990", "A", "cf", "exploring", "cold", "clearly_cold", ["en"], "adds an explicit lack of plan.",
    formA("D990", A_BASE + " Honestly though, we are just exploring for now and have no plans yet."),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live within 4 weeks"), sole("I own BrightSmile Dental"),
       ex="we are just exploring for now and have no plans yet"),
    extra_tags=("conflicting_evidence",))
add("D991", "A", "cf", "need_vague", "warm", "clearly_warm", ["en"], "detail removed: 'a website for our clinic'.",
    formA("D991", "I own BrightSmile Dental. We need a website for our clinic. Our budget is 2 lakh and we want it "
                  "live within 4 weeks."),
    QA("We need a website for our clinic", None, M("Our budget is 2 lakh"), T("live within 4 weeks"),
       sole("I own BrightSmile Dental"), nd="vague"))
add("D992", "A", "cf", "authority_to_meeting (tier kept)", "hot", "clearly_hot", ["en"],
    "ownership removed, meeting request added: authority OR meeting intent, still hot.",
    formA("D992", "We need a website where patients can book appointments online and pay a deposit by UPI. Our budget "
                  "is 2 lakh and we want it live within 4 weeks. Can we schedule a call this week?"),
    QA("website where patients can book appointments online", "book appointments online and pay a deposit by UPI",
       M("Our budget is 2 lakh"), T("live within 4 weeks"), None, mi="Can we schedule a call this week?"))

# ============================================================================= seed B: warm Instagram DM (near budget)
B_BASE = ("Hi! I run Crumb & Co, a home bakery in Coimbatore. I need a website with a cake menu and an online order "
          "form with pickup slots. My budget is 60k and I need it in 3 weeks.")


def QB(need_s, detail_s, budget, timeline, dm_, dq=None, cat="website", nd="specific"):
    return Q("q1", "c1", ["e1"], F(need(cat, need_s), budget, timeline, dm_, co("Crumb & Co"), loc("Coimbatore")),
             J(nd, detail_s, dq=dq))


def dmB(cid, text):
    return dm("e1", 0, f"m{cid[1:]}", "crumbandco.cbe", f"ig-m-{cid[1:]}", text)


add("D993", "B", "inv", "base", "warm", "clearly_warm", ["en"], "home bakery, menu + order form, 60k, 3 weeks.",
    dmB("D993", B_BASE),
    QB("website with a cake menu", "online order form with pickup slots", M("My budget is 60k"), T("in 3 weeks"),
       sole("I run Crumb & Co")))
add("D994", "B", "inv", "reorder_format", "warm", "clearly_warm", ["en"],
    "bullet-list format, clauses reordered.",
    dmB("D994", "Hi!\n- Timeline: in 3 weeks\n- Budget: 60k\n- Need: website with a cake menu and an online order "
                "form with pickup slots\n- About me: I run Crumb & Co, a home bakery in Coimbatore"),
    QB("website with a cake menu", "online order form with pickup slots", M("Budget: 60k"), T("in 3 weeks"),
       sole("I run Crumb & Co")))
add("D995", "B", "inv", "translate_tanglish", "warm", "clearly_warm", ["ta-Latn", "en"],
    "Tanglish (romanised Tamil) translation.",
    dmB("D995", "Vanakkam! Naan Crumb & Co nu oru home bakery Coimbatore la nadathuren. Enakku oru website venum, "
                "cake menu um pickup slot oda online order form um irukkanum. Budget 60k, 3 weeks la venum."),
    QB("website venum", "pickup slot oda online order form", M("Budget 60k"), T("3 weeks la venum", unresolved_bucket="within_month"),
       sole("Naan Crumb & Co nu oru home bakery Coimbatore la nadathuren")))
add("D996", "B", "inv", "paraphrase_style", "warm", "noisy_real_world", ["en"], "chatty paraphrase with emoji.",
    dmB("D996", "heyy 🎂 so I'm the one running Crumb & Co (home bakery, Coimbatore) and I'd love a site that shows "
                "our cakes and lets people order online + pick a pickup slot!! I can spend 60k and need it in 3 weeks 🙏"),
    QB("site that shows our cakes", "order online + pick a pickup slot", M("I can spend 60k"), T("need it in 3 weeks"),
       sole("I'm the one running Crumb & Co")), extra_tags=("emoji",))
add("D997", "B", "cf", "budget_fit", "hot", "clearly_hot", ["en"], "60k -> 80k (fit): hot.",
    dmB("D997", B_BASE.replace("60k", "80k")),
    QB("website with a cake menu", "online order form with pickup slots", M("My budget is 80k"), T("in 3 weeks"),
       sole("I run Crumb & Co")))
add("D998", "B", "cf", "budget_below", "cold", "clearly_cold", ["en"], "60k -> 30k (below): cold.",
    dmB("D998", B_BASE.replace("60k", "30k")),
    QB("website with a cake menu", "online order form with pickup slots", M("My budget is 30k"), T("in 3 weeks"),
       sole("I run Crumb & Co")))
add("D999", "B", "cf", "academic", "cold", "clearly_cold", ["en"],
    "the same site requested as a college project: academic disqualifier.",
    dmB("D999", "Hi! I'm a BCom student in Coimbatore and for my final-year college project I need a website for a "
                "home bakery with a cake menu and an online order form with pickup slots. My budget is 60k and I need "
                "it in 3 weeks."),
    Q("q1", "c1", ["e1"], F(need("out_of_scope", "for my final-year college project I need a website"),
                            M("My budget is 60k"), T("I need it in 3 weeks"), N("I'm a BCom student"), None,
                            loc("Coimbatore")),
      J("none", dq=("academic", "for my final-year college project"))))


def main() -> None:
    with OUT.open("w", encoding="utf-8") as f:
        for c in CASES:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    PLAN.write_text(json.dumps(PLAN_ROWS, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(CASES)} cases to {OUT}")


if __name__ == "__main__":
    main()
