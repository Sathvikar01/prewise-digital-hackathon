"""The agent's tools (docs/02 §3). All are read-only and scoped to the contact being processed, except the identity
summary of `search_contacts`. None sends, books, merges, changes status or writes the CRM: the only path to a state
change is an accepted `submit_decision`, then policy, then the apply step."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from prewise_contracts.driver import InjectedFault
from prewise_contracts.normalise import normalise_identifier, normalise_name
from prewise_contracts.quantities import bucket_for_interval, is_hedged, parse_budget, resolve_interval, resolve_relative

from .decision import DECISION_SCHEMA
from .llm import ToolSpec


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": props,
            "required": required if required is not None else list(props)}


def tool_specs(strict: bool) -> list[ToolSpec]:
    s = {"type": "string"}
    ns = {"type": ["string", "null"]}
    return [
        ToolSpec("get_thread", "Numbered spans of this contact's messages, or of one enquiry's messages, oldest first, "
                 "paged (60 spans per page). The preloaded context already shows the whole thread; use this only "
                 "if it says the thread was cut. Example: {\"scope\": \"enquiry\", \"id\": \"Q1\", \"page\": 1}",
                 _obj({"scope": {"type": "string", "enum": ["contact", "enquiry"]}, "id": ns,
                       "page": {"type": "integer"}}), strict),
        ToolSpec("get_record", "The CRM record of this contact (identifiers with tier, opt-out/block/hold flags, every "
                 "enquiry with status, score, need, remaining caps) or of one enquiry (readings with evidence, decision "
                 "history, outbound history, pending timers). Example: {\"kind\": \"enquiry\", \"id\": \"Q1\"}",
                 _obj({"kind": {"type": "string", "enum": ["contact", "enquiry"]}, "id": ns}), strict),
        ToolSpec("search_contacts", "Other contacts that may be the same person: candidates with the match basis "
                 "and tier of each matched identifier, and detected conflicts. Informational only: merges follow "
                 "fixed identity rules. Example: {\"name\": \"Riya Kapadia\", \"company\": null, \"email\": null, "
                 "\"phone\": null, \"ig_handle\": null}",
                 _obj({"name": ns, "company": ns, "email": ns, "phone": ns, "ig_handle": ns}), strict),
        ToolSpec("search_business_knowledge", "Search the business profile: services and what each covers, typical "
                 "budgets, out-of-scope services, service region, minimum engagement, and approved fact-sheet entries "
                 "with ids (the only facts a message may carry). Example: {\"query\": \"shopify store\"}",
                 _obj({"query": s}), strict),
        ToolSpec("parse_quantity", "The frozen money or date resolver, the same code the rubric uses. money: min/max "
                 "INR. date: days from the stating message's date, the bucket, and whether the phrase is hedged. Pass "
                 "the exact phrase and the span it comes from (for the date of the message). Example: "
                 "{\"kind\": \"date\", \"text\": \"in 2-3 months\", \"span_id\": \"m1.s3\"}",
                 _obj({"kind": {"type": "string", "enum": ["money", "date"]}, "text": s, "span_id": ns}), strict),
        ToolSpec("get_available_slots", "Bookable consultation slots (ids and labels, business timezone) from the "
                 "scheduler for the next 14 days. The executor offers the first 3 slots not offered before; call this "
                 "only to answer a lead who asks about specific times. Example: {}", _obj({}), strict),
        ToolSpec("validate_decision", "Dry-run the verifier on a draft decision without spending a correction: "
                 "returns violations, the derived rubric signals and tier for each enquiry, open clarification "
                 "fields, the eligible actions, and the exact text each proposed message would have. Use when unsure.",
                 DECISION_SCHEMA, strict),
        ToolSpec("submit_decision", "Submit the final decision for the current item. Returns 'accepted' or "
                 "violations to correct (at most 2 rejections). Always end with this tool.", DECISION_SCHEMA, strict),
    ]


class ToolBackend:
    def __init__(self, pipeline: Any, cid: str):
        self.p, self.cid = pipeline, cid

    def call(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        fn = getattr(self, f"t_{name}", None)
        if fn is None:
            return json.dumps({"error": f"unknown tool {name}"}), False
        try:
            return json.dumps(fn(**args), ensure_ascii=False, default=str), True
        except Exception as exc:                          # a tool error is a result, never a crash
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"}), False

    # ------------------------------------------------------------------ tools
    def t_get_thread(self, scope: str = "contact", id: str | None = None, page: int = 1) -> dict[str, Any]:
        p = self.p
        tags = p._contact_tags(self.cid)
        if scope == "enquiry" and id:
            keys = {r.event_key for r in p.inbound if id in r.enquiry_ids}
            tags = [t for t in tags if p.item_key[t] in keys]
        spans = [(sid, sp.text) for sid, sp in p.spans.items() if sid.split(".", 1)[0] in tags]
        page = max(1, int(page or 1))
        chunk = spans[(page - 1) * 60: page * 60]
        return {"page": page, "pages": max(1, (len(spans) + 59) // 60), "spans": [{"id": a, "text": b} for a, b in chunk]}

    def t_get_record(self, kind: str = "contact", id: str | None = None) -> dict[str, Any]:
        p = self.p
        caps = p.pol["caps"]
        if kind == "enquiry":
            e = p.enqs.get(id or "")
            if e is None or p._root(e.contact_id) != p._root(self.cid):
                return {"error": f"{id} is not an enquiry of this contact"}
            return {"id": e.id, "status": e.status.value, "score": e.score.value if e.score else None,
                    "readings": e.readings, "judgement": e.judgement, "clarified": e.clarified,
                    "decisions": [d.model_dump(mode="json") for d in e.decisions[-5:]],
                    "outbound": [{"kind": o.kind.value, "status": o.delivery_status, "fields_asked": o.fields_asked,
                                  "offered_slot_ids": o.offered_slot_ids} for o in p.outbound if o.enquiry_id == e.id],
                    "pending_timers": [n for _, _, n, eid, tok in p.timers if eid == e.id and tok == e.timer_token],
                    "remaining_slot_offers": caps["slot_offer_per_enquiry"] - e.sent.get("slot_offer", 0)}
        c = p.contacts[p._root(self.cid)]
        return {"contact_id": c.rec.contact_id, "identifiers": [i.model_dump(mode="json") for i in c.rec.identifiers],
                "opted_out": c.rec.opted_out, "send_blocked": c.rec.send_blocked, "safety_hold": c.rec.safety_hold,
                "enquiries": [{"id": e.id, "status": e.status.value, "score": e.score.value if e.score else None,
                               "need": (e.readings["need"]["value"] or {}).get("service_category")}
                              for e in p._contact_enqs(self.cid)]}

    def t_search_contacts(self, name: str | None = None, company: str | None = None, email: str | None = None,
                          phone: str | None = None, ig_handle: str | None = None) -> dict[str, Any]:
        p = self.p
        out = []
        want = {("email", normalise_identifier("email", email) if email else None),
                ("phone", normalise_identifier("phone", phone) if phone else None),
                ("ig_handle", normalise_identifier("ig_handle", ig_handle) if ig_handle else None)}
        want = {(t, v) for t, v in want if v}
        for cid, c in p.contacts.items():
            if c.rec.merged_into or cid == p._root(self.cid):
                continue
            basis = [f"{i.type.value} (tier {i.tier.value})" for i in c.rec.identifiers if (i.type.value, i.value) in want]
            if name and c.person_name and normalise_name(name) == normalise_name(c.person_name):
                basis.append("same person name")
            if company and c.company and normalise_name(company) == normalise_name(c.company):
                basis.append("same company")
            if basis:
                out.append({"contact_id": cid, "basis": basis,
                            "enquiries": [e.status.value for e in p._contact_enqs(cid)]})
        return {"candidates": out, "note": "merges follow the fixed identity rules; nothing to do here"}

    def t_search_business_knowledge(self, query: str) -> dict[str, Any]:
        bp = self.p.cfg.business_profile
        words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}

        def score(text: str) -> int:
            t = text.lower()
            return sum(1 for w in words if w in t)
        services = [{"id": s["id"], "label": s["label"], "covers": s["covers"], "typical_inr": s["typical_inr"]}
                    for s in bp["services"] if score(json.dumps(s)) or not words]
        facts = [f for f in bp["fact_sheet"] if score(f["text"])] or bp["fact_sheet"]
        return {"services": services or [{"id": s["id"], "label": s["label"], "covers": s["covers"]} for s in bp["services"]],
                "out_of_scope": bp["out_of_scope"], "service_region": bp["service_region"]["countries"],
                "minimum_engagement_inr": bp["minimum_engagement_inr"], "facts": facts}

    def t_parse_quantity(self, kind: str, text: str, span_id: str | None = None) -> dict[str, Any]:
        if kind == "money":
            r = parse_budget(text, cfg=self.p.cfg)
            return {"min_inr": r[0], "max_inr": r[1]} if r else {"result": "unparseable"}
        if span_id and span_id in self.p.spans:
            on = self.p._span_date(span_id)
        else:
            on = self.p.item_view[self.p.item_tags[-1]].occurred_at.astimezone(self.p.tz).date()
        iv = resolve_interval(text, on)
        hedged = is_hedged(text)
        if iv:
            a, b = (iv[0] - on).days, (iv[1] - on).days
            return {"stated_on": on.isoformat(), "days": a, "days_max": b,
                    "bucket": bucket_for_interval(a, b).value, "hedged": hedged}
        d = resolve_relative(text, on)
        if d is None:
            return {"result": "unparseable", "stated_on": on.isoformat(), "hedged": hedged}
        n = (d - on).days
        return {"stated_on": on.isoformat(), "date": d.isoformat(), "days": n,
                "bucket": bucket_for_interval(n, None).value, "hedged": hedged}

    def t_get_available_slots(self) -> dict[str, Any]:
        try:
            slots = self.p.list_slots()
        except InjectedFault:
            return {"error": "scheduler unavailable; the executor will retry"}
        return {"slots": [{"slot_id": s.slot_id, "label": s.label} for s in slots[:12]]}
