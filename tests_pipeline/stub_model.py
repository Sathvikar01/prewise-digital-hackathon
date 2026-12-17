"""A scripted stand-in for the model, used only to test the pipeline's plumbing offline (no network, no key).

It answers the Messages API request shape: it reads the preloaded context, submits a minimal decision (the current
message opens or updates one enquiry with need 'unclear'), and on a rejection follows the verifier's derived
eligible actions and open fields. It says nothing about classification quality."""
from __future__ import annotations

import json
import re
from typing import Any

_UNKNOWN = {"status": "unknown", "spans": [], "quote": None}


def _decision(ctx: str, action: str = "handover", fields: list[str] | None = None, slot: int | None = None) -> dict:
    cur = re.search(r"Item being processed: (m\d+)", ctx).group(1)
    spans = re.findall(r"^\[(" + cur + r"\.[^\]]+)\]", ctx, re.M)
    attributed = re.search(r"reply attributed to enquiry (Q\d+)", ctx)
    first = "FIRST message" in ctx
    enqs = []
    if attributed or first:
        ref = attributed.group(1) if attributed else "new"
        enqs.append({
            "ref": ref, "spans": spans[:1],
            "readings": {"need": {"status": "stated", "service_category": "unclear", "spans": spans[:1], "quote": None},
                         "budget": {**_UNKNOWN, "min_inr": None, "max_inr": None, "approved_without_amount": False},
                         "timeline": {**_UNKNOWN, "bucket": None, "days": None, "days_max": None, "hedged": False},
                         "decision_maker": {**_UNKNOWN, "role": None}, "company": {**_UNKNOWN, "name": None},
                         "location": {**_UNKNOWN, "city": None, "country": None, "in_service_region": None}},
            "judgement": {"need_detail": "none", "need_detail_spans": [], "meeting_intent": False,
                          "meeting_intent_spans": [], "exploring": False, "exploring_spans": [],
                          "disqualifier": None, "disqualifier_spans": []},
            "score": "cold", "probabilities": {"hot": 0.05, "warm": 0.1, "cold": 0.85}, "reason": "stub",
            "action": {"type": action, "fields": fields or [], "slot_choice": slot, "fact_ids": []}})
    return {"screening": {"opt_out": {"flag": False, "spans": []}, "sensitive": {"category": "none", "spans": []},
                          "manipulation": {"flag": False, "spans": []}},
            "not_own_identifiers": [], "enquiries": enqs, "note_for_human": ""}


def stub_transport(body: dict[str, Any]) -> dict[str, Any]:
    msgs = body["messages"]
    ctx = msgs[0]["content"][0]["text"]
    action, fields, slot = "send_nurture", [], None
    if len(msgs) > 1:                        # a rejection: follow the verifier's derived info
        last = msgs[-1]["content"][0]["content"]
        info = json.loads(last).get("derived") or []
        if info:
            el = info[0]["eligible_actions"]
            action = el[0]
            fields = info[0]["open_fields"][:2] if action == "ask_clarification" else []
            slot = 1 if action == "confirm_booking" else None
    n = len(msgs)
    return {"model": body["model"], "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": f"tu{n}", "name": "submit_decision",
                         "input": _decision(ctx, action, fields, slot)}],
            "usage": {"input_tokens": 1000, "output_tokens": 200}}
