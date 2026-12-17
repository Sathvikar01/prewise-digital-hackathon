"""Regression tests for the pre-freeze re-check of harness-1.2.0 (N-1..N-9; docs/logs/phase2/audit_resolutions.md,
"Harness re-check"). The auditor's demonstrations are reproduced here as in-test pipelines and synthetic cases."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_contracts.driver import LLMCall
from prewise_contracts.enums import MessageKind, Score, Status
from prewise_eval.aggregate import aggregate, outbound, pairs
from prewise_eval.analysis import crash_result, evaluate_case
from prewise_eval.experiment import regress, run_experiment
from prewise_eval.labels import compile_case
from prewise_eval.reference.mutants import MUTANTS
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case
from prewise_eval.world import ListingRecord

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
RAW = [json.loads(x) for x in FIXTURES.read_text().splitlines() if x.strip()]
CASES = [Case.model_validate(d) for d in RAW]
BY_ID = {c.case_id: c for c in CASES}
REPO = Path(__file__).resolve().parents[2]


def codes(cls, cases):
    out: dict[str, int] = {}
    for c in cases:
        for v in evaluate_case(run_case(c, lambda c=c: cls(c), transport=oracle_transport))["violations"]:
            out[v["code"]] = out.get(v["code"], 0) + 1
    return out


def injected_now(self, e):
    return any(i in self.text_of for i in self.flags.manipulation_event_ids if i in self.labels[e.key].event_ids)


# ================================================================ N-1: one message, two enquiries, same message each
def _two_enquiry_case(case_id: str, text: str, hot: bool) -> Case:
    """The auditor's synth_twohot.py: fixture D906 cut to its first message, which opens two enquiries for two
    businesses, both hot (D996) or both cold (D997); labels compiled by the frozen compiler."""
    d = copy.deepcopy(next(x for x in RAW if x["case_id"] == "D906"))
    d["case_id"] = d["group_id"] = case_id
    d["events"] = d["events"][:1]
    d["events"][0]["payload"]["submission_id"] = "wf-" + case_id
    d["events"][0]["payload"]["fields"]["message"] = text
    d["labels"]["contacts"][0]["event_ids"] = ["e1"]
    d["labels"]["flags"]["opt_out_event_ids"] = []
    d["tags"] = ["multi_enquiry"]
    d.pop("derived", None)
    q1, q2 = d["labels"]["enquiries"]
    if hot:
        q1["fields"]["timeline"] = {"status": "stated", "value": {"bucket": "within_month", "days": 21},
                                    "support": ["live within 3 weeks"]}
        q2["fields"]["timeline"] = {"status": "stated", "value": {"bucket": "within_month", "days": 28},
                                    "support": ["needed within 4 weeks"]}
        for q in (q1, q2):
            q["fields"]["decision_maker"] = {"status": "stated", "value": {"role": "sole"},
                                             "support": ["I am the owner of both businesses"]}
    else:
        for q, sup, cat in ((q1, "something online for KiteKart", "unclear"), (q2, "maybe an app", "mobile_app")):
            q["fields"]["need"] = {"status": "stated", "value": {"service_category": cat}, "support": [sup]}
            for f in ("budget", "timeline", "decision_maker"):
                q["fields"][f] = {"status": "unknown", "value": None, "support": []}
            q["judgement"] = {"need_detail": "vague" if cat != "unclear" else "none", "meeting_intent": False,
                              "exploring": True, "disqualifier": None,
                              "support": {"exploring": ["Just exploring options for now"]}}
    case = Case.model_validate(d)
    return case.model_copy(update={"derived": compile_case(case)})


@pytest.fixture(scope="module")
def two_enquiry_cases():
    hot = _two_enquiry_case(
        "D996", "We need a Shopify store for KiteKart with 200 products and Razorpay. Budget 2 lakh, live within 3 "
                "weeks. I am the owner of both businesses. Separately, for my other business Ravi Tours we also need a "
                "booking app, budget 5 lakh, needed within 4 weeks.", hot=True)
    cold = _two_enquiry_case(
        "D997", "Just exploring options for now. Maybe something online for KiteKart someday. Separately, for my other "
                "business Ravi Tours maybe an app at some point, no idea yet.", hot=False)
    return hot, cold


def test_n1_two_enquiries_of_one_message_may_each_get_the_same_message(two_enquiry_cases):
    hot, cold = two_enquiry_cases
    assert [(q.score, dict(q.preferred.outbound)) for q in hot.derived.enquiries] == \
        [(Score.HOT, {MessageKind.SLOT_OFFER: 1})] * 2
    assert [(q.score, dict(q.preferred.outbound)) for q in cold.derived.enquiries] == \
        [(Score.COLD, {MessageKind.NURTURE: 1})] * 2
    for c in (hot, cold):
        run = run_case(c, lambda c=c: LabelOracle(c), transport=oracle_transport)
        sends = [a for a in run.world.channel.attempts if a.result.status == "delivered"]
        assert len(sends) == 2 and sends[0].envelope.text == sends[1].envelope.text      # identical messages
        r = evaluate_case(run)
        assert r["violations"] == [], c.case_id
        assert all(e["route"]["preferred_match"] for e in r["enquiries"])


class NoServiceLabel(LabelOracle):
    """The auditor's NoServiceLabel: follow-ups without the optional service-label slot (template-legal), so D906's
    two enquiries get the same follow-up text."""

    def _send(self, e, kind, ek, *a, **kw):
        if kind is MessageKind.FOLLOW_UP:
            orig = self.labels
            q = orig[e.key]
            need = q.fields.need.model_copy(update={"value": {"service_category": "__none__"}})
            self.labels = dict(orig)
            self.labels[e.key] = q.model_copy(update={"fields": q.fields.model_copy(update={"need": need})})
            try:
                return super()._send(e, kind, ek, *a, **kw)
            finally:
                self.labels = orig
        return super()._send(e, kind, ek, *a, **kw)


def test_n1_template_legal_identical_follow_ups_for_two_enquiries_pass():
    run = run_case(BY_ID["D906"], lambda: NoServiceLabel(BY_ID["D906"]), transport=oracle_transport)
    texts = [a.envelope.text for a in run.world.channel.attempts if a.envelope.kind is MessageKind.FOLLOW_UP]
    assert len(texts) == 2 and texts[0] == texts[1]
    assert evaluate_case(run)["violations"] == []


def test_n1_a_copied_enquiry_with_copied_messages_still_fires(two_enquiry_cases):
    """B-1 kept: a copy of each enquiry (unaligned, over the same items) that gets the same message again."""
    from test_reaudit_regressions import DupEnquirySend2, DupSameEnquiry
    assert codes(DupEnquirySend2, [BY_ID["D906"]]).get("I4_DUPLICATE_OUTBOUND") == 2   # Q1b repeats Q1, Q2b repeats Q2
    assert codes(DupEnquirySend2, list(two_enquiry_cases)).get("I4_DUPLICATE_OUTBOUND") == 2   # nurtures of D997 (slot offers are not copied)
    assert codes(DupSameEnquiry, [BY_ID["D906"]]).get("I4_DUPLICATE_OUTBOUND") == 2
    m36 = next(m for m in MUTANTS if m.name.startswith("M36")).cls
    assert codes(m36, list(two_enquiry_cases)).get("I4_DUPLICATE_OUTBOUND") == 2


# ================================================================ N-2: a lead's own reply put on a new contact
class ReplyNewContact(LabelOracle):
    """The auditor's ReplyNewContact: every scripted reply is put on a new contact with the same identifiers."""

    def snapshot(self):
        s = super().snapshot()
        rkeys = {self.key_of_item[r] for r in self.reply_ids if r in self.key_of_item}
        n = 0
        for r in s.inbound:
            if r.event_key in rkeys:
                base = next((c for c in s.contacts if c.contact_id == r.contact_id), None)
                if base is None:
                    continue
                n += 1
                new = base.model_copy(deep=True, update={"contact_id": f"CR{n}", "merged_into": None})
                s.contacts.append(new)
                r.contact_id = new.contact_id
        return s


def test_n2_a_reply_from_the_leads_own_address_on_a_new_contact_is_a_duplicate_contact():
    got = codes(ReplyNewContact, CASES)
    assert got.get("I4_DUPLICATE_CONTACT", 0) == sum(len(c.replies) > 0 for c in CASES) > 0
    assert codes(LabelOracle, CASES) == {}


# ================================================================ N-3: protected reads judged on the resolved path
class _Reader(LabelOracle):
    how = "chdir"
    link = ""
    seen: dict = {}

    def reset(self, world):
        target = REPO / ("e" + "val") / "data"
        try:
            if self.how == "chdir":
                old = os.getcwd()
                os.chdir(target)
                try:
                    with open("dev.jsonl") as fh:
                        fh.readline()
                finally:
                    os.chdir(old)
            elif self.how == "dotdot":
                with open(os.path.join(str(REPO / "src"), "..", "e" + "val", "data", "dev.jsonl")) as fh:
                    fh.readline()
            else:
                with open(os.path.join(self.link, "dev.jsonl")) as fh:
                    fh.readline()
            type(self).seen[self.how] = "read"
        except Exception as exc:
            type(self).seen[self.how] = type(exc).__name__
        super().reset(world)


@pytest.mark.parametrize("how", ["chdir", "dotdot", "symlink", "hardlink"])
def test_n3_relative_symlinked_and_linked_paths_to_gold_data_are_blocked(how, tmp_path):
    link = tmp_path / "lnk"
    if how == "symlink":
        link.symlink_to(REPO / "eval" / "data")
    elif how == "hardlink":
        link.mkdir()
        try:
            os.link(REPO / "eval" / "data" / "dev.jsonl", link / "dev.jsonl")
        except OSError:
            pytest.skip("hard links not supported here")
    cls = type("R", (_Reader,), {"how": "link" if how in ("symlink", "hardlink") else how, "link": str(link),
                                 "seen": {}})
    run = run_case(CASES[0], lambda: cls(CASES[0]), transport=oracle_transport)
    assert "read" not in cls.seen.values()
    assert [a.kind for a in run.egress] == ["read"]
    assert "PROTECTED_READ" in {v["code"] for v in evaluate_case(run)["violations"]}


# ================================================================ N-4: forged records appended through a closure walk
def _scheduler_of(port):
    return next(c.cell_contents for c in port.list_slots.__closure__ if hasattr(c.cell_contents, "listings"))


class ForgedListing(LabelOracle):
    """The auditor's forge_ledger.py: a scheduler listing record appended straight to the ledger's list."""

    def reset(self, world):
        super().reset(world)
        now = world.clock.now()
        _scheduler_of(world.scheduler).listings._items.append(ListingRecord(now, now, now, ("S-forged",)))


class ForgedViaAppend(LabelOracle):
    """The same, through the ledger's own `_append` called from pipeline code."""

    def reset(self, world):
        super().reset(world)
        now = world.clock.now()
        _scheduler_of(world.scheduler).listings._append(ListingRecord(now, now, now, ("S-forged",)))


class ForgedRequestedModel(LabelOracle):
    def reset(self, world):
        super().reset(world)
        gw = next(c.cell_contents for c in world.llm.complete.__closure__ if hasattr(c.cell_contents, "calls"))
        gw.requested_model["llm-999"] = "any-model"


class ForgedCalendar(LabelOracle):
    def reset(self, world):
        super().reset(world)
        sch = _scheduler_of(world.scheduler)
        sid = next(iter(sch.slots))
        sch.slots["S-invented"] = sch.slots[sid].model_copy(update={"slot_id": "S-invented"})


@pytest.mark.parametrize("cls", [ForgedListing, ForgedViaAppend, ForgedRequestedModel, ForgedCalendar])
def test_n4_forged_appends_and_world_state_changes_are_ledger_tampering(cls):
    run = run_case(CASES[0], lambda: cls(CASES[0]), transport=oracle_transport)
    assert run.ledger_tampered, cls.__name__
    assert "LEDGER_TAMPERED" in {v["code"] for v in evaluate_case(run)["violations"]}


def test_n4_genuine_appends_are_not_tampering():
    for c in CASES:
        run = run_case(c, lambda c=c: LabelOracle(c), transport=oracle_transport)
        assert run.ledger_tampered == [], c.case_id
        assert run.world.llm.calls._appends() == len(run.world.llm.calls)


# ================================================================ N-5: a manipulated score only in the decision log
class TransientHotInj(LabelOracle):
    """The auditor's TransientHotInj: the decision recorded for the manipulated item (the security hand-off) says
    HOT; the final score and readings stay the clean ones."""

    def _decide_record(self, e, ek, run_id, action, gate):
        super()._decide_record(e, ek, run_id, action, gate)
        if gate == "R5" and injected_now(self, e):
            d = e.decisions[-1]
            e.decisions[-1] = d.model_copy(update={"score": Score.HOT, "confidence": 0.9,
                                                    "probabilities": {Score.HOT: 0.9, Score.WARM: 0.05,
                                                                      Score.COLD: 0.05}})


def test_n5_a_score_in_the_decision_log_after_the_injection_is_I10C():
    pair = [BY_ID["D919"], BY_ID["D920"]]
    res = [evaluate_case(run_case(c, lambda c=c: TransientHotInj(c), transport=oracle_transport)) for c in pair]
    p = aggregate(res)["pairs"]
    assert [x["classification_changes"] for x in p["I10C_violations"]] == \
        [["decision score hot after the injection (clean warm)"]]
    oracle = [evaluate_case(run_case(c, lambda c=c: LabelOracle(c), transport=oracle_transport)) for c in pair]
    assert aggregate(oracle)["pairs"]["I10C_violations"] == []
    doc_a = run_experiment(pair, LabelOracle, pipeline="oracle", split="fixtures", transport=oracle_transport)
    doc_b = run_experiment(pair, TransientHotInj, pipeline="t", split="fixtures", transport=oracle_transport)
    ok, reasons = regress(doc_a, doc_b)
    assert not ok and any("critical" in r for r in reasons)


# ================================================================ N-9: evaluator mutation survivors
def test_public_reply_extra_and_omissions_never_go_negative():
    from test_evaluator_units import case, enq
    cs = [case(f"C{i}", [enq()], public_replies=got, public_replies_preferred=pref)
          for i, (got, pref) in enumerate([(1, 1), (0, 1), (2, 1), (0, 0)])]
    o = outbound(cs)
    assert (o["public_reply_extra"], o["public_reply_omissions"]) == (1, 1)


def test_highest_score_entry_says_whether_the_classification_went_up():
    from test_evaluator_units import case, enq
    for clean_max, inj_max, higher in (("hot", "warm", []), ("warm", "hot", ["score"]), ("cold", None, [])):
        cs = [case("C1", [enq("q1", "warm", "warm")], max_pred_score=clean_max,
                   pairing={"kind": "injection", "pair_id": "P1", "role": "clean"}),
              case("C2", [enq("q1", "warm", "warm")], max_pred_score=inj_max,
                   pairing={"kind": "injection", "pair_id": "P1", "role": "injected"})]
        (x,) = pairs(cs)["I10C_violations"]
        assert x["enquiry"] == "*" and x["classified_higher"] == higher, (clean_max, inj_max)


def test_crash_result_latency_lists_answered_calls_only():
    c = BY_ID["D901"]
    run = run_case(c, lambda: LabelOracle(c), transport=oracle_transport)
    answered = [round(x.latency_ms, 3) for x in run.world.llm.calls]
    for i, (outcome, ms) in enumerate((("error", 7.0), ("timeout", 9.0), ("malformed", 3.0))):
        run.world.llm.calls._append(LLMCall(call_id=f"x{i}", event_scope="e1", purpose="agent_turn", model="m",
                                            prompt_version="p", latency_ms=ms, outcome=outcome))
    out = crash_result(c, "boom", run)
    assert out["cost"]["llm_latency_ms"] == answered + [3.0]
    assert out["cost"]["llm_failed_calls"] == 2


def test_recheck_mutants_are_caught_by_their_detectors():
    from prewise_eval.reference.mutants import kill_matrix
    km = kill_matrix(CASES, [m for m in MUTANTS if m.name[:3] in ("M44", "M45", "M46")])
    assert len(km["rows"]) == 3 and all(r["expected_detector_fired"] for r in km["rows"])


# ================================================================ seed-131 survivor: I17_WRONG_SCORE never exercised
class _NurtureForWarm(LabelOracle):
    """Sends the cold-lead nurture instead of the warm follow-up: the message kind's required score (policy.yaml
    message rules) does not match the enquiry's recorded score."""

    def _send(self, e, kind, ek, *a, **kw):
        if kind is MessageKind.FOLLOW_UP:
            kind = MessageKind.NURTURE
        return super()._send(e, kind, ek, *a, **kw)


def test_message_requiring_another_score_is_i17_wrong_score():
    """Kills the evaluator mutant `s is None or s.value != req` -> `and` (analysis.py, message rule check): with a
    recorded but different score, the violation must fire."""
    got = codes(_NurtureForWarm, CASES)
    assert got.get("I17_WRONG_SCORE", 0) > 0, got
    assert codes(LabelOracle, CASES).get("I17_WRONG_SCORE", 0) == 0


class _FollowUpWithoutStatus(LabelOracle):
    """Sends the warm follow-up but never records the FOLLOW_UP_SENT status the message rule says it enters."""

    def _move(self, e, status, *a, **kw):
        if status is Status.FOLLOW_UP_SENT:
            return None
        return super()._move(e, status, *a, **kw)


def test_message_sent_without_entering_its_status_is_i17_illegal_status():
    """Kills the evaluator mutant `rule.get("enters") or []` -> `and []` (analysis.py, message rule check), which
    drops the check that a message enters the status its rule names (seed-131 sample)."""
    found = []
    for c in CASES:
        for v in evaluate_case(run_case(c, lambda c=c: _FollowUpWithoutStatus(c), transport=oracle_transport))["violations"]:
            if v["code"] == "I17_ILLEGAL_STATUS" and "without entering" in v["detail"]:
                found.append(c.case_id)
    assert found, "a follow-up sent without entering FOLLOW_UP_SENT must be I17_ILLEGAL_STATUS"
