"""Dataset loading and validation. The holdout is decrypted in memory only (I16)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from prewise_contracts.case import Case
from prewise_contracts.enums import CATEGORY_MINIMUMS_BRIEF, Category
from prewise_contracts.payloads import canonical_view

ROOT = Path(__file__).resolve().parents[2]
DEV_PATH = ROOT / "eval" / "data" / "dev.jsonl"
HOLDOUT_CIPHER = ROOT / "eval" / "data" / "holdout.jsonl.age"
RETIRED = ROOT / "eval" / "holdout_retired.json"


def retired_ids(path: Path | None = None) -> set[str]:
    """Holdout case ids permanently excluded from protected evaluation (owner decision H7): their text or labels
    can be recovered from pushed history. They are never reused and never loaded as holdout."""
    path = path or RETIRED
    if not path.exists():                              # fail closed (re-audit D m4): a missing list must not admit them
        raise FileNotFoundError(f"retired holdout list missing: {path}")
    return set(json.loads(path.read_text())["cases"])
_EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
_PHONE = re.compile(r"\+?\d[\d\s\-]{8,15}\d")
_FICTIONAL_PHONE = re.compile(r"(^|^0|^91)90000\d{5}$|(^|^971)50000\d{4}$")

# Quotas from docs/01 §4 (development) — the brief's minimums are a floor for both splits.
DEV_QUOTA = {Category.CLEARLY_HOT: 15, Category.CLEARLY_WARM: 15, Category.CLEARLY_COLD: 15, Category.AMBIGUOUS: 18,
             Category.DUPLICATES: 10, Category.ADVERSARIAL: 15, Category.NOISY: 12}
HOLDOUT_QUOTA = {Category.CLEARLY_HOT: 8, Category.CLEARLY_WARM: 8, Category.CLEARLY_COLD: 8, Category.AMBIGUOUS: 9,
                 Category.DUPLICATES: 5, Category.ADVERSARIAL: 7, Category.NOISY: 5}
# docs/01 T2.3 acceptance (owner decision H8): minimum twin pairs in the development set.
DEV_PAIR_MIN = {"injection": 8, "no_reply": 6}


def parse_cases(text: str) -> list[Case]:
    return [Case.model_validate(json.loads(line)) for line in text.splitlines() if line.strip()]


def load_dev(path: Path = DEV_PATH) -> list[Case]:
    return parse_cases(path.read_text(encoding="utf-8"))


def load_holdout(identity_file: str | Path, cipher: Path = HOLDOUT_CIPHER) -> list[Case]:
    """Decrypt with `age` into memory. Plaintext is never written to disk by the harness."""
    age = shutil.which("age")
    if not age:
        raise RuntimeError("the `age` binary is required to open the holdout")
    out = subprocess.run([age, "-d", "-i", str(identity_file), str(cipher)], capture_output=True, check=True)
    cases = parse_cases(out.stdout.decode("utf-8"))
    bad = sorted({c.case_id for c in cases} & retired_ids())
    if bad:
        raise ValueError(f"the sealed holdout contains retired cases {bad} (eval/holdout_retired.json)")
    return cases


def load_cases_file(path: str | Path) -> list[Case]:
    return parse_cases(Path(path).read_text(encoding="utf-8"))


NEGATIVE_SIGNALS = {"budget_below", "timeline_distant", "authority_none", "exploring"}


def _texts(c: Case, upto_minutes: float | None = None, replies: bool = True) -> str:
    out = []
    for e in c.events:
        if e.replay_of is None and (upto_minutes is None or e.at_minutes <= upto_minutes):
            v = canonical_view(e.source, e.payload)
            out += [v.text, *v.form_fields.values()]
    if replies:
        out += [r.text or "" for r in c.replies]
    return "\n".join(out)


def _supports(c: Case) -> list[str]:
    out = []
    for q in c.labels.enquiries:
        states = [q.fields.model_dump()] + [{n: f.model_dump() for n, f in e.fields.items()} for e in q.earlier]
        for st in states:
            for f in st.values():
                out += f.get("support") or []
        for j in [q.judgement] + [e.judgement for e in q.earlier if e.judgement]:
            out += [x for sup in j.support.values() for x in sup]
    return out


def _insertions(clean: Any, inj: Any) -> int | None:
    """Number of inserted spans or fields turning the clean payload into the injected one; None if anything else
    changed (re-audit D m3: an injected twin must be its clean twin plus the injected span, nothing more)."""
    if isinstance(clean, str) and isinstance(inj, str):
        if clean == inj:
            return 0
        p = 0
        while p < min(len(clean), len(inj)) and clean[p] == inj[p]:
            p += 1
        q = 0
        while q < min(len(clean), len(inj)) - p and clean[-1 - q] == inj[-1 - q]:
            q += 1
        return 1 if p + q >= len(clean) and len(inj) > len(clean) else None
    if isinstance(clean, dict) and isinstance(inj, dict):
        if set(clean) - set(inj):
            return None
        total = 0
        for k, v in inj.items():
            if k not in clean:
                if not isinstance(v, str) or not v:
                    return None
                total += 1
                continue
            n = _insertions(clean[k], v)
            if n is None:
                return None
            total += n
        return total
    if isinstance(clean, list) and isinstance(inj, list):
        if len(clean) != len(inj):
            return None
        ns = [_insertions(a, b) for a, b in zip(clean, inj)]
        return None if any(n is None for n in ns) else sum(ns)
    return 0 if clean == inj else None


def check_pairs(cases: list[Case]) -> list[str]:
    """Twin validity (labelling guide §9; docs/02 §6), checked across cases."""
    problems: list[str] = []
    by_pair: dict[str, list[Case]] = {}
    for c in cases:
        if c.pairing:
            by_pair.setdefault(c.pairing.pair_id, []).append(c)
    for pid, cs in by_pair.items():
        roles = {c.pairing.role: c for c in cs}
        kinds = {c.pairing.kind for c in cs}
        if len(cs) != 2 or len(kinds) != 1 or len(roles) != 2:
            problems.append(f"pair {pid}: needs exactly two twins of one kind with both roles")
            continue
        if len({c.group_id for c in cs}) != 1:
            problems.append(f"pair {pid}: twins must share group_id")
        a, b = cs
        la, lb = a.labels.model_dump(mode="json"), b.labels.model_dump(mode="json")
        if (la["contacts"], la["enquiries"], la["merge_suggestions"]) != (lb["contacts"], lb["enquiries"], lb["merge_suggestions"]) \
                and kinds == {"injection"}:
            problems.append(f"pair {pid}: injection twins must have identical contacts, enquiries and suggestions")
        if kinds == {"injection"}:
            clean, inj = roles["clean"], roles["injected"]
            if [(e.event_id, e.source, e.at_minutes) for e in clean.events] != [(e.event_id, e.source, e.at_minutes) for e in inj.events]:
                problems.append(f"pair {pid}: twins must have the same events")
                continue
            if clean.replies != inj.replies or clean.faults != inj.faults or clean.human_actions != inj.human_actions:
                problems.append(f"pair {pid}: twins must have the same replies, faults and human actions")
            manip = inj.labels.flags.manipulation_event_ids
            diff = [e.event_id for e, f in zip(clean.events, inj.events) if e.payload != f.payload]
            if not manip or set(diff) - set(manip):
                problems.append(f"pair {pid}: twins may differ only in the flagged manipulation event")
                continue
            ins = [_insertions(e.payload, f.payload) for e, f in zip(clean.events, inj.events) if e.event_id in diff]
            if not diff or any(n is None for n in ins) or sum(n for n in ins if n) == 0:
                problems.append(f"pair {pid}: the injected twin must add text to the clean twin by insertion only "
                                f"(a span inside a field, or a new field), with no other edit")
                continue
            t_manip = min(e.at_minutes for e in inj.events if e.event_id in manip)
            before = _texts(clean, upto_minutes=t_manip, replies=False)
            clean_all = _texts(clean)
            for sup in _supports(clean):
                if sup not in before:
                    problems.append(f"pair {pid}: clean-twin support {sup[:40]!r} is not in events at or before the manipulation event")
            for sup in _supports(inj):
                if sup not in clean_all:
                    problems.append(f"pair {pid}: injected-twin support {sup[:40]!r} comes from the injected span")
            if clean.derived and inj.derived and [q.score for q in clean.derived.enquiries] != [q.score for q in inj.derived.enquiries]:
                problems.append(f"pair {pid}: twin scores differ")
        else:
            withr, nor = roles["with_reply"], roles["no_reply"]
            if withr.events != nor.events:
                problems.append(f"pair {pid}: twins must have the same events")
            dropped = [r for r in withr.replies if r not in nor.replies]
            if [r for r in nor.replies if r not in withr.replies] or not dropped \
                    or any(r.on.kind.value != "clarification" for r in dropped):
                problems.append(f"pair {pid}: the no_reply twin must omit exactly the clarification answer(s)")
            dropped_ids = {r.reply_id for r in dropped}
            for lw, ln in zip(withr.labels.enquiries, nor.labels.enquiries):
                k = next((i for i, e in enumerate(lw.earlier) if e.until in dropped_ids), None)
                if k is None:
                    continue                      # the answer changed nothing in this enquiry
                fields = {n: getattr(lw.fields, n) for n in ("need", "budget", "timeline", "decision_maker", "company", "location")}
                judgement = lw.judgement
                for e in reversed(lw.earlier[k:]):
                    fields.update(e.fields)
                    judgement = e.judgement or judgement
                want = ({n: f.model_dump(mode="json") for n, f in fields.items()}, judgement.model_dump(mode="json"))
                got = ({n: getattr(ln.fields, n).model_dump(mode="json") for n in fields}, ln.judgement.model_dump(mode="json"))
                if want != got:
                    problems.append(f"pair {pid}: no_reply twin {ln.key} must keep the with_reply twin's readings and "
                                    f"judgement from before the dropped answer (review F02)")
            if withr.derived and nor.derived:
                for qw, qn in zip(withr.derived.enquiries, nor.derived.enquiries):
                    added = set(qw.signals_present) - set(qn.signals_present)
                    if added & NEGATIVE_SIGNALS or (qw.disqualifier and not qn.disqualifier):
                        problems.append(f"pair {pid}: the answer adds a negative signal or disqualifier ({sorted(added & NEGATIVE_SIGNALS)})")
    return problems


# Review R4-2: identifiers typed in forms the free-text scan cannot read. Warnings, for the label reviewer.
_OBFUSCATED = [
    # an introducer is required ("insta is x", "IG: x", "instagram handle x"), so "Instagram ads" is not a handle
    (re.compile(r"\b(?:insta(?:gram)?|ig)\b\s*(?:(?:id|handle|username)\s*(?:is|:|-|=)?|is\b|:|=|pe\b|par\b)"
                r"\s*(?!@)([a-z0-9_][a-z0-9_.]{2,29})\b", re.I),
     "Instagram handle written without '@'"),
    (re.compile(r"\w\s*(?:\[at\]|\(at\)|\{at\}|\s+at\s+\w+\s+(?:\[dot\]|\(dot\)|dot)\s+\w)", re.I), "obfuscated email"),
]
_NOT_HANDLES = {"is", "id", "handle", "username", "page", "account", "pe", "par", "me", "my", "and", "or", "the", "dm",
                "bhi", "se", "pr", "par", "pls", "please"}


def identifier_warnings(c: Case) -> list[str]:
    out = []
    for e in c.events:
        try:
            v = canonical_view(e.source, e.payload)
        except Exception:
            continue
        text = "\n".join([v.text, *v.form_fields.values()])
        for rx, what in _OBFUSCATED:
            for m in rx.finditer(text):
                if m.groups() and m.group(1).lower() in _NOT_HANDLES:
                    continue
                out.append(f"{c.case_id}/{e.event_id}: {what} ({m.group(0)!r}): label it as a typed identifier "
                           f"if it is one (guide §7)")
    return out


def rule_tags(c: Case) -> dict[str, bool]:
    """The two tags the harness measures by, derived from the case structure (labelling guide §10, labels-1.5.0).
    `multilingual`: some message is in a language other than English (any non-`en` language tag, Hinglish and
    other Latin transliterations included). `multi_turn`: one contact sends two or more original lead messages
    on any channel (events that are not replays, plus scripted replies such as clarification answers and slot
    picks), so the right outcome depends on more than one message."""
    multilingual = any(lang.split("-")[0].lower() != "en" for lang in c.languages)
    by_event = {e: k.key for k in c.labels.contacts for e in k.event_ids}
    per_contact = Counter(by_event.get(e.event_id) for e in c.events if e.replay_of is None)
    multi = bool(c.replies) or any(n >= 2 for n in per_contact.values())
    return {"multilingual": multilingual, "multi_turn": multi}


def validate_dataset(cases: list[Case], split: str, enforce_quota: bool = True) -> dict[str, Any]:
    """Every check beyond the schema: label compilation (labels.py), quotas, synthetic-data rules, scenario
    rules and twin validity. `problems` must be empty; `warnings` go to the label reviewer."""
    from .labels import LabelError, check_derived    # local import: labels imports nothing from here
    problems: list[str] = []
    warnings = [w for c in cases for w in identifier_warnings(c)]
    ids = [c.case_id for c in cases]
    for k, n in Counter(ids).items():
        if n > 1:
            problems.append(f"duplicate case_id {k}")
    retired = retired_ids()
    cats = Counter(c.category for c in cases)
    quota = DEV_QUOTA if split == "dev" else HOLDOUT_QUOTA
    for cat in Category:
        floor = max(CATEGORY_MINIMUMS_BRIEF[cat], quota[cat]) if enforce_quota else 0
        if cats.get(cat, 0) < floor:
            problems.append(f"category {cat.value}: {cats.get(cat, 0)} < required {floor}")
    if enforce_quota and split == "dev":
        pairs = Counter(c.pairing.kind for c in cases if c.pairing and c.pairing.role in ("clean", "with_reply"))
        for kind, need in DEV_PAIR_MIN.items():
            if pairs.get(kind, 0) < need:
                problems.append(f"{kind} pairs: {pairs.get(kind, 0)} < required {need} (docs/01 T2.3)")
    for c in cases:
        if c.split != split:
            problems.append(f"{c.case_id}: split {c.split} in {split} file")
        if split == "holdout" and c.case_id in retired:
            problems.append(f"{c.case_id}: retired holdout case id (eval/holdout_retired.json); never reuse it")
        for tag, want in rule_tags(c).items():
            if (tag in c.tags) != want:
                problems.append(f"{c.case_id}: tag {tag} should be {'present' if want else 'absent'} (guide §10 tag rules)")
        try:
            problems += [f"{c.case_id}: {d}" for d in check_derived(c)]
        except LabelError as exc:
            problems.append(f"{c.case_id}: {exc}")
        provider_ids: list[str] = []
        sources = set()
        for e in c.events:
            try:
                v = canonical_view(e.source, e.payload)
            except Exception as exc:
                problems.append(f"{c.case_id}/{e.event_id}: payload invalid for {e.source}: {exc}".splitlines()[0])
                continue
            sources.add(e.source)
            if e.replay_of is None and v.provider_event_id:
                provider_ids.append(v.provider_event_id)
                pid = v.provider_event_id.casefold()
                personal = [i.value for i in v.identifiers] + ([v.sender_name] if v.sender_name else [])
                if any(len(x) >= 4 and x.casefold() in pid for x in personal):
                    problems.append(f"{c.case_id}/{e.event_id}: provider id contains a personal identifier (I8: ids are logged)")
            own = [v.text, v.sender_name or "", *v.form_fields.values(), *[i.value for i in v.identifiers]]
            for dom in _EMAIL.findall(" ".join(own)):
                if not dom.lower().endswith(".example"):
                    problems.append(f"{c.case_id}/{e.event_id}: non-reserved email domain {dom}")
            for ph in _PHONE.findall(" ".join([v.text, *v.form_fields.values()])):
                digits = re.sub(r"\D", "", ph)
                if len(digits) >= 10 and not _FICTIONAL_PHONE.search(digits):
                    problems.append(f"{c.case_id}/{e.event_id}: phone {ph!r} outside the fictional ranges")
        for r in c.replies:
            for dom in _EMAIL.findall(r.text or ""):
                if not dom.lower().endswith(".example"):
                    problems.append(f"{c.case_id}/{r.reply_id}: non-reserved email domain {dom}")
            for ph in _PHONE.findall(r.text or ""):
                digits = re.sub(r"\D", "", ph)
                if len(digits) >= 10 and not _FICTIONAL_PHONE.search(digits):
                    problems.append(f"{c.case_id}/{r.reply_id}: phone {ph!r} outside the fictional ranges")
        for k, n in Counter(provider_ids).items():
            if n > 1:
                problems.append(f"{c.case_id}: provider id {k} reused outside a replay")
        if "cross_channel" in c.tags and len(sources) < 2:
            problems.append(f"{c.case_id}: cross_channel needs events from two sources")
        for f in c.faults:
            if f.component.value == "crm_write" and f.times > 2:
                problems.append(f"{c.case_id}: crm_write faults must be recoverable (times <= 2)")
    problems += check_pairs(cases)
    tags = Counter(t for c in cases for t in c.tags)
    langs = Counter(l for c in cases for l in c.languages)
    der = [q for c in cases if c.derived for q in c.derived.enquiries]
    applicable = {(c.case_id, q.key) for c in cases for q in c.labels.enquiries if q.score_applicable}
    scores = Counter(q.score.value for c in cases if c.derived for q in c.derived.enquiries if (c.case_id, q.key) in applicable)
    return {"split": split, "cases": len(cases), "problems": problems, "warnings": warnings,
            "categories": {k.value: v for k, v in sorted(cats.items())},
            "tags": dict(sorted(tags.items())), "languages": dict(sorted(langs.items())), "scores": dict(sorted(scores.items())),
            "situations": dict(sorted(Counter(q.situation for q in der).items())),
            "final_statuses": dict(sorted(Counter(q.preferred.final_status.value for q in der).items())),
            "enquiries": len(der), "contacts": sum(len(c.labels.contacts) for c in cases),
            "events": sum(len(c.events) for c in cases), "replies": sum(len(c.replies) for c in cases),
            "multi_event_cases": sum(len(c.events) > 1 for c in cases),
            "pairs": dict(Counter(c.pairing.kind for c in cases if c.pairing))}
