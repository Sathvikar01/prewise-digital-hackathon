"""Phase 4 track 2: persistent CRM store and workflow reliability (offline, scripted model)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import timedelta

from conftest import FakeWorld, decision, enquiry, ig_dm, web_form
from prewise_contracts.driver import HumanAction
from prewise_contracts.enums import Source, Status

WARM_MSG = "We need a website for our bakery. Budget around 1 lakh."


def ask(ref="new", fields=("timeline",)):
    return decision([enquiry(ref, ["m1.s1"], budget=(100000, 100000, "m1.s2"), action="ask_clarification",
                             fields=list(fields))])


def make_db(tmp_path, replies, faults=None, db=None):
    from prewise.driver import make_pipeline
    w = FakeWorld(tmp_path, replies, faults)
    p = make_pipeline()
    p.db_path = str(db or tmp_path / "crm.sqlite")
    p.reset(w.ports())
    return p, w


def rows(db, sql, args=()):
    c = sqlite3.connect(db)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


# ---------------------------------------------------------------- persistent store
def test_store_is_off_by_default(make, tmp_path):
    p, w = make([ask()])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    assert p.store is None and not list(tmp_path.glob("*.sqlite"))


def test_store_persists_lead_with_fields_score_owner_and_history(tmp_path):
    db = tmp_path / "crm.sqlite"
    p, w = make_db(tmp_path, [ask()], db=db)
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    w.now += timedelta(hours=25)
    p.advance_to(w.now)                                   # clarification timeout -> follow-up
    (sid,) = rows(db, "SELECT session_id FROM sessions")[0]
    lead = rows(db, "SELECT enquiry_id, status, owner, score, confidence, reason, first_source, email, name "
                    "FROM leads")
    assert lead == [("Q1", "FOLLOW_UP_SENT", lead[0][2], "warm", lead[0][4], "test", "website_form",
                     "asha@lotus.example", "Asha Rao")]
    assert lead[0][2] and 0 < lead[0][4] <= 1
    fields = dict(rows(db, "SELECT field, status FROM enquiry_fields WHERE enquiry_id = 'Q1'"))
    assert fields["need"] == "stated" and fields["budget"] == "stated" and fields["timeline"] == "unknown"
    hist = [r[0] for r in rows(db, "SELECT kind FROM lead_activity WHERE enquiry_id = 'Q1'")]
    assert {"inbound", "decision", "outbound", "status"} <= set(hist)
    statuses = [r[0] for r in rows(db, "SELECT to_status FROM transitions ORDER BY idx")]
    assert statuses == [s.value for s in (Status.NEW, Status.QUALIFYING, Status.AWAITING_REPLY, Status.QUALIFYING,
                                          Status.SCORED, Status.FOLLOW_UP_SENT)]
    run = rows(db, "SELECT model, prompt_version, outcome, input_hash, llm_call_ids FROM agent_runs")[0]
    assert run[0] == p.settings.model and run[1] == p.settings.prompt_version and run[2] == "accepted"
    assert len(run[3]) == 64 and json.loads(run[4]) == w.calls
    kinds = [r[0] for r in rows(db, "SELECT kind FROM outbound_messages ORDER BY created_at, message_id")]
    assert kinds == ["clarification", "follow_up"]
    assert sid == p.session_id


def test_store_sync_is_idempotent_and_mirrors_memory(tmp_path):
    db = tmp_path / "crm.sqlite"
    p, w = make_db(tmp_path, [ask()], db=db)
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    tables = ["contacts", "contact_identifiers", "inbound_messages", "enquiries", "enquiry_fields", "decisions",
              "transitions", "outbound_messages", "agent_runs", "event_results", "review_queue", "error_queue"]
    before = {t: rows(db, f"SELECT * FROM {t} ORDER BY 1, 2") for t in tables}
    for _ in range(3):                                    # writing the same state again changes nothing
        p._persist("again")
    assert {t: rows(db, f"SELECT * FROM {t} ORDER BY 1, 2") for t in tables} == before
    s = p.snapshot()
    assert len(before["inbound_messages"]) == len(s.inbound) == 1
    assert len(before["transitions"]) == len(s.transitions)
    assert len(before["outbound_messages"]) == len(s.outbound) == 1


def test_store_dedup_merged_contact_lists_one_lead(tmp_path):
    db = tmp_path / "crm.sqlite"
    lead_form = {"event_id": "lf1", "timestamp": "2026-03-02T05:00:00+00:00",
                 "sender": {"ig_user_id": "u9", "username": "asha.rao"}, "leadgen_id": "l1", "form_id": "f1",
                 "field_data": [{"name": "full_name", "values": ["Asha Rao"]},
                                {"name": "email", "values": ["asha@lotus.example"]},
                                {"name": "message", "values": ["Following up on my website enquiry."]}]}
    p, w = make_db(tmp_path, [ask(), decision([])], db=db)
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    p.ingest(Source.INSTAGRAM_LEAD_FORM, lead_form)
    assert rows(db, "SELECT COUNT(*) FROM contacts WHERE merged_into IS NULL")[0][0] == 1
    assert rows(db, "SELECT COUNT(DISTINCT contact_id) FROM inbound_messages")[0][0] == 1
    from prewise.store import Store
    st = Store(str(db))
    assert [r["enquiry_id"] for r in st.leads()] == ["Q1"]


def test_store_write_failure_retries_then_error_queue_and_recovers(tmp_path, monkeypatch):
    db = tmp_path / "crm.sqlite"
    p, w = make_db(tmp_path, [ask()], db=db)
    real = p.store.sync
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] <= 3:
            raise sqlite3.OperationalError("database is locked")
        return real(*a, **k)
    monkeypatch.setattr(p.store, "sync", flaky)
    ack = p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert calls["n"] == 3                                 # 1 + policy.retries.crm_write attempts
    assert s.error_queue[-1].reason == "crm_persist_failed" and s.error_queue[-1].event_key == ack.event_key
    assert rows(db, "SELECT COUNT(*) FROM enquiries")[0][0] == 0      # nothing half-written
    p.human_action(HumanAction(kind="override_score", enquiry_id="Q1", args={"score": "warm"}))
    assert rows(db, "SELECT COUNT(*) FROM enquiries")[0][0] == 1      # the next write carries the whole state
    assert rows(db, "SELECT reason FROM error_queue")[0][0] == "crm_persist_failed"


def test_store_transaction_rolls_back_on_error(tmp_path, monkeypatch):
    db = tmp_path / "crm.sqlite"
    p, w = make_db(tmp_path, [ask()], db=db)
    from prewise.store import Store
    orig = Store._replace

    def boom(self, c, sid, table, key, rs):
        if table == "outbound_messages":
            raise sqlite3.IntegrityError("simulated")
        return orig(self, c, sid, table, key, rs)
    monkeypatch.setattr(Store, "_replace", boom)
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    assert rows(db, "SELECT COUNT(*) FROM enquiries")[0][0] == 0      # earlier tables of the same sync rolled back
    assert rows(db, "SELECT COUNT(*) FROM inbound_messages")[0][0] == 0


def test_crm_query_script(tmp_path, capsys):
    import crm_query
    db = tmp_path / "crm.sqlite"
    p, w = make_db(tmp_path, [ask()], db=db)
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    assert crm_query.main([str(db), "leads"]) == 0
    out = capsys.readouterr().out
    assert "Q1" in out and "AWAITING_REPLY" in out and "asha@lotus.example" in out
    assert crm_query.main([str(db), "show", "Q1"]) == 0
    out = capsys.readouterr().out
    assert "clarification via email" in out and "NEW -> QUALIFYING" in out and "budget" in out
    assert crm_query.main([str(db), "queues"]) == 0
    assert crm_query.main([str(db), "sessions"]) == 0


# ---------------------------------------------------------------- reliability (brief §4.2)
def test_same_webhook_twice_sequential_with_store(tmp_path):
    db = tmp_path / "crm.sqlite"
    p, w = make_db(tmp_path, [ask()], db=db)
    payload = web_form("w1", WARM_MSG)
    a1, a2 = p.ingest(Source.WEBSITE_FORM, payload), p.ingest(Source.WEBSITE_FORM, payload)
    assert a2.duplicate and a1.event_key == a2.event_key
    assert rows(db, "SELECT COUNT(*) FROM inbound_messages")[0][0] == 1
    assert rows(db, "SELECT COUNT(*) FROM enquiries")[0][0] == 1
    assert rows(db, "SELECT COUNT(*) FROM outbound_messages")[0][0] == 1 and len(w.sent) == 1


def test_same_webhook_twice_concurrently(make):
    p, w = make([ask(), ask()])
    real = p.w.faults

    class SlowFaults:                                   # widen the window between the L0 check and the record
        def check(self, component, operation):
            time.sleep(0.05)
            return real.check(component, operation)
    p.w.faults = SlowFaults()
    payload = web_form("w1", WARM_MSG)
    barrier, acks = threading.Barrier(2), []

    def go():
        barrier.wait()
        acks.append(p.ingest(Source.WEBSITE_FORM, json.loads(json.dumps(payload))))
    ts = [threading.Thread(target=go) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    s = p.snapshot()
    assert sorted(a.duplicate for a in acks) == [False, True] and acks[0].event_key == acks[1].event_key
    assert len(s.inbound) == 1 and len(s.enquiries) == 1 and len(w.sent) == 1 and len(s.agent_runs) == 1


def test_crm_write_exhausted_then_replay_is_processed_exactly_once(make):
    p, w = make([ask()], faults={"crm_write": 3})
    payload = web_form("w1", WARM_MSG)
    a1 = p.ingest(Source.WEBSITE_FORM, payload)
    s = p.snapshot()
    assert s.error_queue[-1].event_key == a1.event_key and s.event_results[-1].outcome.value == "error_queue"
    assert not s.inbound and not s.enquiries and not w.sent and not w.calls
    a2 = p.ingest(Source.WEBSITE_FORM, payload)          # the replay is the first stored copy: processed
    a3 = p.ingest(Source.WEBSITE_FORM, payload)          # a further replay is a duplicate
    s = p.snapshot()
    assert a2.event_key == a1.event_key and not a2.duplicate and a3.duplicate
    assert [r.outcome.value for r in s.event_results] == ["error_queue", "applied", "duplicate"]
    assert len(s.inbound) == 1 and len(s.enquiries) == 1 and len(w.sent) == 1


def test_crm_write_recovered_within_retries_is_not_queued(make):
    p, w = make([ask()], faults={"crm_write": 2})
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert not s.error_queue and s.enquiries[0].status is Status.AWAITING_REPLY


def test_delivery_exhausted_then_no_status_that_claims_a_message(make):
    p, w = make([ask()], faults={"delivery": 3})
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert s.enquiries[0].status is Status.HUMAN_REVIEW and s.review_queue[-1].reason == "delivery_failed"
    assert [o.delivery_status for o in s.outbound] == ["failed"] and not w.sent
    assert Status.AWAITING_REPLY not in {t.to_status for t in s.transitions}


def test_delivery_recovered_within_retries_is_one_message(make):
    p, w = make([ask()], faults={"delivery": 2})
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert s.enquiries[0].status is Status.AWAITING_REPLY and len(s.outbound) == 1 and len(w.sent) == 1


def test_malformed_twice_then_repaired(make):
    p, w = make(["malformed", "malformed", ask()])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert s.agent_runs[0].outcome == "accepted" and len(s.agent_runs[0].llm_call_ids) == 3
    assert s.enquiries[0].status is Status.AWAITING_REPLY


def test_malformed_exhausted_routes_r6(make):
    p, w = make(["malformed", "malformed", "malformed"])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert s.agent_runs[0].outcome == "llm_failed" and s.review_queue[-1].reason == "llm_failed" and not w.sent
    assert sorted(s.agent_runs[0].llm_call_ids) == sorted(w.calls)       # every gateway call is audited


def _raise(exc):
    def f(body):
        raise exc
    return f


def test_transport_exception_is_retried_then_recovers(make):
    p, w = make([_raise(ConnectionError("reset by peer")), ask()])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    assert s.agent_runs[0].outcome == "accepted" and s.enquiries[0].status is Status.AWAITING_REPLY


def test_transport_exception_exhausted_routes_r6(make):
    p, w = make([_raise(ConnectionError("x")), _raise(TimeoutError("y")), _raise(RuntimeError("z"))])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    s = p.snapshot()
    e = s.enquiries[0]
    assert s.agent_runs[0].outcome == "llm_failed" and e.status is Status.HUMAN_REVIEW
    assert s.review_queue[-1].reason == "llm_failed" and e.decisions[-1].gate == "R6" and not w.sent
    assert s.event_results[-1].outcome.value == "review" and not s.error_queue


def test_opt_out_then_new_webhook_sends_nothing(make):
    first = ask()
    stop = decision([], opt_out=["m2.s1"])
    again = decision([enquiry("new", ["m3.s1"], budget=(100000, 100000, "m3.s2"), action="ask_clarification",
                              fields=["timeline"])])
    p, w = make([first, stop, again])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    p.ingest(Source.EMAIL_REPLY, {"message_id": "r1", "received_at": "2026-03-02T06:00:00+00:00",
                                  "from_email": "asha@lotus.example", "in_reply_to": w.sent[0].message_id,
                                  "text": "Please stop emailing me."})
    n = len(w.sent)
    p.ingest(Source.WEBSITE_FORM, web_form("w2", "We also need a mobile app. Budget around 1 lakh."))
    p.ingest(Source.INSTAGRAM_DM, ig_dm("d9", WARM_MSG))           # another channel, unknown handle
    w.now += timedelta(days=3)
    p.advance_to(w.now)
    s = p.snapshot()
    assert s.contacts[0].opted_out and n == 1 and len(w.sent) == 1
    q = [e for e in s.enquiries if e.contact_id == s.contacts[0].contact_id]
    assert all(e.status in (Status.OPTED_OUT, Status.HUMAN_REVIEW) for e in q)


# ---------------------------------------------------------------- verifier: no cascaded score rejection
def _codes(run):
    return {v.split("@")[0] for v in run.violations}


def test_missing_budget_value_is_not_also_reported_as_a_score_error(make):
    # stated budget with no amount: the verifier asks for the parser's 1 lakh; the warm score is consistent with it,
    # so the score must not be flagged (it was, from the signals of the incomplete reading)
    bad = decision([enquiry("new", ["m1.s1"], budget=(None, None, "m1.s2"), action="ask_clarification",
                            fields=["timeline"])])
    p, w = make([bad, ask()])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    run = p.snapshot().agent_runs[0]
    assert run.rejected_submits == 1 and run.outcome == "accepted"
    assert _codes(run) == {"VALUE_MISSING", "BUDGET_RESOLVER_MISMATCH"}


def test_real_score_error_is_still_reported_with_a_quantity_error(make):
    bad = decision([enquiry("new", ["m1.s1"], score="hot", action="offer_booking", budget=(None, None, "m1.s2"))])
    p, w = make([bad, ask()])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    run = p.snapshot().agent_runs[0]
    assert "SCORE_INCONSISTENT_WITH_RUBRIC" in _codes(run) and "BUDGET_RESOLVER_MISMATCH" in _codes(run)


# ---------------------------------------------------------------- review residual R9
def test_review9_not_own_identifier_does_not_leave_a_merge_suggestion(make):
    first = decision([enquiry("new", ["m1.s1"], budget=(100000, 100000, "m1.s2"), action="ask_clarification",
                              fields=["timeline"])])
    other = decision([enquiry("new", ["m2.s1"], need="mobile_app", action="ask_clarification", fields=["budget"])])
    other["not_own_identifiers"] = ["asha@lotus.example"]
    p, w = make([first, other])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    p.ingest(Source.INSTAGRAM_DM, ig_dm("d1", "We need an app. My agency contact is asha@lotus.example, she "
                                              "referred me.", handle="ravi.k"))
    s = p.snapshot()
    assert len([c for c in s.contacts if c.merged_into is None]) == 2
    ravi = next(c for c in s.contacts if any(i.value == "ravi.k" for i in c.identifiers))
    assert not any(i.value == "asha@lotus.example" for i in ravi.identifiers)
    assert s.merge_suggestions == []


def test_review9_suggestion_with_an_own_identifier_is_kept(make):
    first = decision([enquiry("new", ["m1.s1"], budget=(100000, 100000, "m1.s2"), action="ask_clarification",
                              fields=["timeline"])])
    other = decision([enquiry("new", ["m2.s1"], need="mobile_app", action="ask_clarification", fields=["budget"])])
    p, w = make([first, other])
    p.ingest(Source.WEBSITE_FORM, web_form("w1", WARM_MSG))
    p.ingest(Source.INSTAGRAM_DM, ig_dm("d1", "We need an app. Write to me at asha@lotus.example", handle="ravi.k"))
    s = p.snapshot()
    assert [x.basis for x in s.merge_suggestions] == [{"basis": "claimed_identifier"}]


def test_processing_error_without_effects_is_queued_and_a_replay_retries_it(make, monkeypatch):
    p, w = make([ask(), ask()])
    real = p._apply_readings
    state = {"n": 0}

    def crash_once(*a, **k):                            # a bug after the model call, before any send
        state["n"] += 1
        if state["n"] == 1:
            raise KeyError("bug")
        return real(*a, **k)
    monkeypatch.setattr(p, "_apply_readings", crash_once)
    payload = web_form("w1", WARM_MSG)
    a1 = p.ingest(Source.WEBSITE_FORM, payload)
    s = p.snapshot()
    assert s.error_queue[-1].reason == "processing_error:KeyError" and s.error_queue[-1].event_key == a1.event_key
    assert not s.enquiries and not s.inbound and not w.sent
    a2 = p.ingest(Source.WEBSITE_FORM, payload)
    s = p.snapshot()
    assert not a2.duplicate and a2.event_key == a1.event_key
    assert len(s.inbound) == 1 and len(s.enquiries) == 1 and len(w.sent) == 1
    assert [r.outcome.value for r in s.event_results] == ["error_queue", "applied"]
    assert sorted(c for r in s.agent_runs for c in r.llm_call_ids) == sorted(w.calls)   # both calls audited
