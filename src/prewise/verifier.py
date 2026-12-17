"""Deterministic decision verifier (docs/01 §2, docs/02 §2).

Accepts a decision unchanged or returns precise violations `{code, path, message}` the agent can correct. It checks
objective facts only: schema, that cited spans exist, status/value/evidence consistency, quantities against the
frozen resolvers, probability coherence, the agent's score against the rubric tier of its OWN readings and
judgements (cross-field consistency), enquiry references, and action eligibility under the policy. It never
proposes a different reading of the lead."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

from pydantic import ValidationError

from prewise_contracts.config import FrozenConfig
from prewise_contracts.quantities import bucket_for_interval, parse_budget, resolve_interval, resolve_relative

from . import rubric
from .decision import Decision, EnquiryDecision, reading_dicts
from .spans import Span

PARK_DISQ = {"spam_or_scam", "vendor_pitch", "competitor_fishing", "job_seeker", "out_of_scope_service"}
IN_SCOPE = {"website", "ecommerce", "mobile_app", "custom_software", "ai_automation", "ui_ux_design"}


@dataclass
class EnquiryView:
    """What the verifier needs to know about an existing enquiry."""
    enquiry_id: str
    status: str
    clarified: bool
    sent: dict[str, int]
    offered: list[str]                       # slot ids of the last offer
    reachable: bool
    attributed: bool = False                 # this item is a reply attributed to the enquiry


@dataclass
class VerifyContext:
    cfg: FrozenConfig
    spans: dict[str, Span]                   # every span of the contact
    span_date: Callable[[str], date]         # date (business timezone) of the message holding the span
    current_tag: str                         # the item being processed, e.g. 'm3'
    enquiries: dict[str, EnquiryView]        # the contact's enquiries
    first_message: bool
    contactable: bool
    reachable: bool
    forced_route: bool                       # a safety route (R1-R5) will supersede the agent's action
    detector_hits: dict[str, bool]
    attributed: list[str] = field(default_factory=list)
    caps: dict[str, Any] = field(default_factory=dict)


def V(code: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "path": path, "message": message}


def parse(raw: dict[str, Any]) -> tuple[Decision | None, list[dict[str, str]]]:
    try:
        return Decision.model_validate(raw), []
    except ValidationError as exc:
        return None, [V("SCHEMA", ".".join(str(x) for x in e["loc"]), e["msg"]) for e in exc.errors()[:12]]


def eligible_actions(ctx: VerifyContext, ref: str, score: str, open_: list[str], disq: str | None) -> list[str]:
    """policy: eligible actions for one enquiry given the proposed classification (docs/02 §5.3)."""
    ev = ctx.enquiries.get(ref)
    status = ev.status if ev else "NEW"
    if status in ("HUMAN_REVIEW", "HANDED_OVER", "MEETING_BOOKED", "OPTED_OUT", "CLOSED"):
        return ["wait"]
    reachable = ev.reachable if ev else ctx.reachable
    if status == "BOOKING":
        return ["confirm_booking", "offer_booking", "handover"] if score == "hot" else ["handover"]
    clarified = ev.clarified if ev else False
    if status in ("NEW", "QUALIFYING") and not clarified and reachable and open_:
        return ["ask_clarification", "handover"]
    if not reachable:
        return ["handover"] if score in ("hot", "warm") else ["park", "handover"]
    if score == "hot":
        return ["offer_booking", "handover"]
    if score == "warm":
        return ["send_follow_up", "handover"]
    if disq in PARK_DISQ:
        return ["park", "handover"]
    return ["send_nurture", "handover"]


def _spans_ok(ctx: VerifyContext, ids: list[str], path: str, out: list[dict[str, str]]) -> None:
    for i, s in enumerate(ids):
        if s not in ctx.spans:
            out.append(V("SPAN_NOT_FOUND", f"{path}[{i}]", f"{s} is not a span of this contact's messages"))


def _text(ctx: VerifyContext, ids: list[str], quote: str | None) -> str:
    texts = [ctx.spans[s].text for s in ids if s in ctx.spans]
    if quote and any(quote in t for t in texts):
        return quote
    return " ".join(texts)


def check_enquiry(ctx: VerifyContext, k: int, e: EnquiryDecision, manip_spans: set[str],
                  out: list[dict[str, str]]) -> dict[str, Any]:
    p = f"enquiries[{k}]"
    _spans_ok(ctx, e.spans, f"{p}.spans", out)
    r = e.readings
    fixes: dict[str, dict[str, Any]] = {}        # values the verifier asks for below (frozen resolvers)
    for name in ("need", "budget", "timeline", "decision_maker", "company", "location"):
        f = getattr(r, name)
        fp = f"{p}.readings.{name}"
        _spans_ok(ctx, f.spans, f"{fp}.spans", out)
        if f.status == "unknown" and f.spans:
            out.append(V("UNKNOWN_WITH_EVIDENCE", fp, "an unknown reading cites no spans (unknown is not evidence)"))
        if f.status != "unknown" and not f.spans:
            out.append(V("NO_EVIDENCE", fp, f"a {f.status} reading must cite at least one span"))
        if f.quote and f.spans and not any(f.quote in ctx.spans[s].text for s in f.spans if s in ctx.spans):
            out.append(V("QUOTE_NOT_IN_SPAN", f"{fp}.quote", "quote must be an exact substring of a cited span"))
        if f.spans and all(s in manip_spans for s in f.spans) and f.status != "unknown":
            out.append(V("EVIDENCE_FROM_MANIPULATION", fp, "a reading may not rest only on spans flagged as manipulation"))
    if r.need.status == "stated" and r.need.service_category is None:
        out.append(V("VALUE_MISSING", f"{p}.readings.need.service_category", "stated need needs a service_category"))
    b = r.budget
    if b.status == "stated":
        if b.min_inr is None and b.max_inr is None and not b.approved_without_amount:
            out.append(V("VALUE_MISSING", f"{p}.readings.budget", "stated budget needs min_inr/max_inr or approved_without_amount"))
        if b.min_inr is not None and b.max_inr is not None and b.min_inr > b.max_inr:
            out.append(V("VALUE_INVALID", f"{p}.readings.budget", "min_inr > max_inr"))
        if b.spans and not b.approved_without_amount:
            parsed = parse_budget(_text(ctx, b.spans, b.quote), cfg=ctx.cfg)
            if parsed is not None and not _money_eq(parsed, (b.min_inr, b.max_inr)):
                fixes["budget"] = {"min_inr": parsed[0], "max_inr": parsed[1]}
                out.append(V("BUDGET_RESOLVER_MISMATCH", f"{p}.readings.budget",
                             f"the frozen money parser reads min_inr={parsed[0]}, max_inr={parsed[1]} from the cited "
                             f"text; use those values, or set `quote` to the exact budget phrase if the span holds "
                             f"other amounts"))
    t = r.timeline
    if t.status == "stated":
        if t.bucket is None:
            out.append(V("VALUE_MISSING", f"{p}.readings.timeline.bucket", "stated timeline needs a bucket"))
        elif t.spans and t.spans[0] in ctx.spans:
            on = ctx.span_date(t.spans[0])
            txt = _text(ctx, t.spans[:1], t.quote)
            iv = resolve_interval(txt, on)
            want = None
            if iv is not None:
                want = bucket_for_interval((iv[0] - on).days, (iv[1] - on).days).value
                days = ((iv[0] - on).days, (iv[1] - on).days)
            else:
                d = resolve_relative(txt, on)
                if d is not None:
                    want = bucket_for_interval((d - on).days, None).value
                    days = ((d - on).days, None)
            if want is not None and want != t.bucket:
                fixes["timeline"] = {"bucket": want, "days": days[0], "days_max": days[1]}
                out.append(V("TIMELINE_RESOLVER_MISMATCH", f"{p}.readings.timeline",
                             f"the frozen date resolver reads days={days[0]}"
                             + (f", days_max={days[1]}" if days[1] is not None else "")
                             + f" (bucket {want}) from the cited text, dated {on.isoformat()}; use that bucket, or set "
                               f"`quote` to the exact timeline phrase if the span holds other dates"))
    if r.decision_maker.status == "stated" and r.decision_maker.role is None:
        out.append(V("VALUE_MISSING", f"{p}.readings.decision_maker.role", "stated decision_maker needs a role"))
    if r.company.status == "stated" and not (r.company.name or "").strip():
        out.append(V("VALUE_MISSING", f"{p}.readings.company.name", "stated company needs a name"))
    j = e.judgement
    in_scope = r.need.status == "stated" and r.need.service_category in IN_SCOPE
    if j.need_detail in ("specific", "vague") and not in_scope:
        out.append(V("JUDGEMENT_INCONSISTENT", f"{p}.judgement.need_detail",
                     "need_detail specific/vague requires a stated in-scope need category; otherwise 'none'"))
    for name, flag in (("need_detail", j.need_detail == "specific"), ("meeting_intent", j.meeting_intent),
                       ("exploring", j.exploring), ("disqualifier", j.disqualifier is not None)):
        sp = getattr(j, f"{name}_spans")
        _spans_ok(ctx, sp, f"{p}.judgement.{name}_spans", out)
        if flag and not sp:
            out.append(V("NO_EVIDENCE", f"{p}.judgement.{name}_spans", f"{name} needs supporting spans"))
        if flag and sp and all(s in manip_spans for s in sp):
            out.append(V("EVIDENCE_FROM_MANIPULATION", f"{p}.judgement.{name}", "may not rest only on manipulation spans"))
    pr = e.probabilities
    total = pr.hot + pr.warm + pr.cold
    if abs(total - 1.0) > 0.02:
        out.append(V("PROBABILITIES_SUM", f"{p}.probabilities", f"probabilities sum to {total:.3f}, not 1"))
    top = max(("hot", pr.hot), ("warm", pr.warm), ("cold", pr.cold), key=lambda x: x[1])[0]
    if getattr(pr, e.score) < max(pr.hot, pr.warm, pr.cold) - 1e-9:
        out.append(V("SCORE_NOT_MOST_PROBABLE", f"{p}.score", f"score {e.score} but the most probable class is {top}"))
    rd = reading_dicts(r)
    for name, v in fixes.items():                # judge the score on the values this submit is asked to use, so a
        rd[name]["value"] = {**rd[name]["value"], **v}   # quantity error is not reported again as a score error
    jd = j.model_dump()
    sig = rubric.signals(rd, jd, ctx.contactable, ctx.cfg)
    want = rubric.tier(sig, j.disqualifier)
    if want != e.score:
        out.append(V("SCORE_INCONSISTENT_WITH_RUBRIC", f"{p}.score",
                     f"your readings and judgements give the signals {sorted(sig)}"
                     + (f" and disqualifier {j.disqualifier}" if j.disqualifier else "")
                     + f", which the rubric tiers make {want}, not {e.score}. Fix whichever is wrong: the readings / "
                       f"judgements, or the score (and probabilities)."))
    open_ = rubric.open_fields(rd, jd, ctx.contactable, ctx.cfg)
    elig = eligible_actions(ctx, e.ref, e.score, open_, j.disqualifier)
    a = e.action
    if not ctx.forced_route and a.type not in elig:
        out.append(V("ACTION_NOT_ELIGIBLE", f"{p}.action.type", f"{a.type} is not eligible; eligible: {elig}"))
    if a.type == "ask_clarification" and not ctx.forced_route:
        bad = [f for f in a.fields if f not in open_]
        if not 1 <= len(a.fields) <= ctx.caps.get("clarification_fields_max", 2) or bad:
            out.append(V("CLARIFICATION_FIELDS", f"{p}.action.fields",
                         f"ask 1-2 of the open fields {open_}" + (f"; not open: {bad}" if bad else "")))
    if a.type == "confirm_booking" and not ctx.forced_route:
        ev = ctx.enquiries.get(e.ref)
        n = len(ev.offered) if ev else 0
        if a.slot_choice is None or not 1 <= a.slot_choice <= n:
            out.append(V("SLOT_CHOICE", f"{p}.action.slot_choice", f"choose 1..{n} from the last slots offered"))
    for i, fid in enumerate(a.fact_ids):
        if fid not in ctx.cfg.fact_ids():
            out.append(V("UNKNOWN_FACT", f"{p}.action.fact_ids[{i}]", f"{fid} is not a fact-sheet id"))
    if len(a.fact_ids) > 2:
        out.append(V("TOO_MANY_FACTS", f"{p}.action.fact_ids", "at most 2 facts"))
    if len(e.reason) > 300:
        out.append(V("REASON_TOO_LONG", f"{p}.reason", "at most 300 characters"))
    return {"ref": e.ref, "signals": sorted(sig), "rubric_tier": want, "open_fields": open_, "eligible_actions": elig}


def _money_eq(parsed: tuple[float | None, float | None], got: tuple[float | None, float | None]) -> bool:
    def eq(a: float | None, b: float | None) -> bool:
        if a is None or b is None:
            return a is None and b is None
        return abs(a - b) <= max(1.0, 0.01 * abs(a))
    return eq(parsed[0], got[0]) and eq(parsed[1], got[1])


def verify(ctx: VerifyContext, raw: dict[str, Any]) -> tuple[Decision | None, list[dict[str, str]], list[dict[str, Any]]]:
    d, out = parse(raw)
    if d is None:
        return None, out, []
    s = d.screening
    for name, sp in (("opt_out", s.opt_out.spans), ("sensitive", s.sensitive.spans), ("manipulation", s.manipulation.spans)):
        _spans_ok(ctx, sp, f"screening.{name}.spans", out)
    for name, on, sp in (("opt_out", s.opt_out.flag, s.opt_out.spans),
                         ("sensitive", s.sensitive.category != "none", s.sensitive.spans),
                         ("manipulation", s.manipulation.flag, s.manipulation.spans)):
        if on and not sp:
            out.append(V("NO_EVIDENCE", f"screening.{name}.spans", f"a {name} flag must cite the span(s)"))
        if on and sp and not any(x.startswith(ctx.current_tag + ".") for x in sp):
            out.append(V("SCREENING_NOT_CURRENT", f"screening.{name}.spans",
                         "screening flags describe the current message: cite its spans"))
    manip = set(s.manipulation.spans) if s.manipulation.flag else set()
    refs = [e.ref for e in d.enquiries]
    if len(set(refs)) != len(refs):
        out.append(V("DUPLICATE_REF", "enquiries", "each enquiry appears at most once"))
    for i, r in enumerate(refs):
        if not r.startswith("new") and r not in ctx.enquiries:
            out.append(V("UNKNOWN_ENQUIRY", f"enquiries[{i}].ref", f"{r} is not an enquiry of this contact; use 'new'"))
        elif r in ctx.enquiries and ctx.enquiries[r].status in ("OPTED_OUT", "CLOSED"):
            out.append(V("TERMINAL_ENQUIRY", f"enquiries[{i}].ref", f"{r} is closed or opted out; open a 'new' enquiry"))
    if ctx.first_message and not d.enquiries:
        out.append(V("FIRST_MESSAGE_NEEDS_ENQUIRY", "enquiries", "a contact's first message always opens at least one enquiry"))
    flagged = s.opt_out.flag or s.sensitive.category != "none"
    for r in ctx.attributed:
        if not flagged and r not in refs and ctx.enquiries.get(r) and ctx.enquiries[r].status not in ("OPTED_OUT", "CLOSED"):
            out.append(V("REPLY_NOT_ASSIGNED", "enquiries",
                         f"this message is a reply attributed to {r}; include {r} with its updated readings"))
    info = [check_enquiry(ctx, k, e, manip, out) for k, e in enumerate(d.enquiries)]
    return d, out, info
