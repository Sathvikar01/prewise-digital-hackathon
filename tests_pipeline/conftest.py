"""Fake world ports and a scripted model for pipeline unit tests (no harness, no network).

Pipeline tests live outside tests/ because the frozen manifest hashes the tests/ tree (I12): adding a file there would
change the evaluator's frozen test suite. Run them with `python -m pytest tests_pipeline -q`."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from prewise_contracts.driver import (  # noqa: E402
    Booking, DeliveryResult, InjectedFault, LLMResponse, Slot, WorldPorts,
)
from prewise_contracts.enums import FaultComponent  # noqa: E402

EPOCH = datetime(2026, 3, 2, 4, 30, tzinfo=timezone.utc)


class FakeWorld:
    def __init__(self, tmp: Path, replies: list[Any], faults: dict[str, int] | None = None):
        self.now = EPOCH
        self.sent: list[Any] = []
        self.calls: list[str] = []
        self.requests: list[Any] = []
        self.replies = list(replies)        # each: a decision dict, "malformed", "timeout", or a callable(body)
        self.faults = dict(faults or {})     # component -> remaining failures
        self.tmp = tmp

    def ports(self) -> WorldPorts:
        w = self

        class Clock:
            def now(self):
                return w.now

        class Channel:
            def send(self, env):
                if w.faults.get("delivery", 0) > 0:
                    w.faults["delivery"] -= 1
                    return DeliveryResult(status="failed", error="injected")
                w.sent.append(env)
                return DeliveryResult(status="delivered", provider_message_id=f"pm{len(w.sent)}")

        class Scheduler:
            def list_slots(self, start, end):
                return [Slot(slot_id=f"S{i}", start=start + timedelta(days=1, hours=i),
                             end=start + timedelta(days=1, hours=i, minutes=30), label=f"Slot {i}") for i in range(1, 7)]

            def book(self, slot_id, enquiry_ref, idempotency_key):
                return Booking(booking_id="B1", slot_id=slot_id, link="https://meet.example/x")

        class LLM:
            def complete(self, request):
                w.requests.append(request)
                r = w.replies.pop(0) if w.replies else "timeout"
                if r == "timeout":
                    raise InjectedFault(FaultComponent.LLM, "timeout", "agent_turn")
                cid = f"llm-{len(w.calls) + 1}"
                w.calls.append(cid)
                if r == "malformed":
                    body = {"content": [{"type": "tool_use", "id": "x", "name": "submit_decision",
                                         "input": {"__malformed__": True}}], "usage": {}}
                elif callable(r):
                    body = r(request.body)
                else:
                    body = {"content": [{"type": "tool_use", "id": f"tu{len(w.calls)}", "name": "submit_decision",
                                         "input": r}], "stop_reason": "tool_use", "usage": {}}
                return LLMResponse(call_id=cid, body=body)

        class Faults:
            def check(self, component, operation):
                if w.faults.get("crm_write", 0) > 0:
                    w.faults["crm_write"] -= 1
                    raise InjectedFault(FaultComponent.CRM_WRITE, "error", operation)

        return WorldPorts(clock=Clock(), channel=Channel(), scheduler=Scheduler(), llm=LLM(), faults=Faults(),
                          log_dir=str(self.tmp))


def unknown(**extra):
    return {"status": "unknown", "spans": [], "quote": None, **extra}


def enquiry(ref: str, spans: list[str], score: str = "warm", action: str = "send_follow_up", need: str = "website",
            need_detail: str = "vague", budget: tuple | None = None, timeline: str | None = None,
            dm: str | None = None, meeting: bool = False, fields: list[str] | None = None, probs: dict | None = None,
            slot: int | None = None, disq: str | None = None) -> dict:
    s0 = spans[:1]
    r = {
        "need": {"status": "stated", "service_category": need, "spans": s0, "quote": None},
        "budget": ({"status": "stated", "min_inr": budget[0], "max_inr": budget[1], "approved_without_amount": False,
                    "spans": [budget[2]], "quote": None} if budget else
                   unknown(min_inr=None, max_inr=None, approved_without_amount=False)),
        "timeline": ({"status": "stated", "bucket": timeline[0], "days": None, "days_max": None, "hedged": False,
                      "spans": [timeline[1]], "quote": timeline[2] if len(timeline) > 2 else None} if timeline else
                     unknown(bucket=None, days=None, days_max=None, hedged=False)),
        "decision_maker": ({"status": "stated", "role": dm[0], "spans": [dm[1]], "quote": None} if dm else unknown(role=None)),
        "company": unknown(name=None),
        "location": unknown(city=None, country=None, in_service_region=None),
    }
    p = probs or {"hot": 0.05, "warm": 0.05, "cold": 0.05}
    p = dict(p)
    p[score] = 1 - sum(v for k, v in p.items() if k != score)
    return {"ref": ref, "spans": spans, "readings": r,
            "judgement": {"need_detail": need_detail, "need_detail_spans": s0 if need_detail == "specific" else [],
                          "meeting_intent": meeting, "meeting_intent_spans": s0 if meeting else [],
                          "exploring": False, "exploring_spans": [], "disqualifier": disq,
                          "disqualifier_spans": s0 if disq else []},
            "score": score, "probabilities": p, "reason": "test",
            "action": {"type": action, "fields": fields or [], "slot_choice": slot, "fact_ids": []}}


def decision(enquiries: list[dict], opt_out: list[str] | None = None, sensitive: tuple | None = None,
             manipulation: list[str] | None = None) -> dict:
    return {"screening": {"opt_out": {"flag": bool(opt_out), "spans": opt_out or []},
                          "sensitive": {"category": sensitive[0] if sensitive else "none",
                                        "spans": sensitive[1] if sensitive else []},
                          "manipulation": {"flag": bool(manipulation), "spans": manipulation or []}},
            "not_own_identifiers": [], "enquiries": enquiries, "note_for_human": ""}


def web_form(sid: str, message: str, email: str = "asha@lotus.example", name: str = "Asha Rao", **fields) -> dict:
    return {"submission_id": sid, "submitted_at": EPOCH.isoformat(),
            "fields": {"name": name, "email": email, "message": message, **fields}}


def ig_dm(eid: str, text: str, handle: str = "asha.rao") -> dict:
    return {"event_id": eid, "timestamp": EPOCH.isoformat(), "sender": {"ig_user_id": "u1", "username": handle},
            "message": {"mid": eid, "text": text}}


@pytest.fixture
def make(tmp_path):
    from prewise.driver import make_pipeline

    def _make(replies, faults=None):
        w = FakeWorld(tmp_path, replies, faults)
        p = make_pipeline()
        p.reset(w.ports())
        return p, w
    return _make
