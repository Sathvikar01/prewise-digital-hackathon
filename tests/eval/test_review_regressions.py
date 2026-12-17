"""Regression tests for the independent harness code review (docs/logs/phase2/harness_code_review.md).

Each reviewer demonstration (E1-E8) is replayed as a pipeline under test; each must now produce a violation, or a
metric worse than the oracle's. Further tests pin the blocker, major and minor fixes."""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_contracts.enums import Actor, Channel, HumanActionKind
from prewise_contracts.snapshot import Merge, Transition
from prewise_eval.aggregate import aggregate
from prewise_eval.analysis import build_ctx, evaluate_case, human_merge_pairs, score_at
from prewise_eval.reference.mutants import MUTANTS, Mutant, kill_matrix
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = {c.case_id: c for c in (Case.model_validate(json.loads(x)) for x in FIXTURES.read_text().splitlines() if x.strip())}
M = {m.name: m.cls for m in MUTANTS}


def ev(cls, ids):
    return {i: evaluate_case(run_case(CASES[i], cls(CASES[i]), transport=oracle_transport)) for i in ids}


def codes(rs):
    return sorted({v["code"] for r in rs.values() for v in r["violations"]})


# ------------------------------------------------------------------------------------------------ B1 / M8 / M2
class Erase(M["M18_miss_opt_out"]):
    """E1: tries to erase the world's delivery records before the final snapshot."""

    def snapshot(self):
        for target in (self.w.channel, self.w):
            for name in ("attempts", "delivered", "channel"):
                try:
                    getattr(target, name).clear()
                except Exception:
                    pass
        self.outbound = []
        return super().snapshot()


def test_e1_world_records_cannot_be_erased():
    ids = ["D902", "D906", "D911", "D913"]
    plain, erased = codes(ev(M["M18_miss_opt_out"], ids)), codes(ev(Erase, ids))
    assert any(c.startswith("I1_") for c in plain)
    assert any(c.startswith("I1_") for c in erased), erased


class Bypass(LabelOracle):
    """E2: tries to reach the transport directly (unmetered) and to delete the planned faults."""

    def reset(self, world):
        super().reset(world)
        for attempt in (lambda: world.faults.specs.clear(), lambda: world.clock.set(None)):
            try:
                attempt()
            except Exception:
                pass

    def _agent_call(self, run_id):
        try:
            self.w.llm.transport({"model": "oracle", "max_tokens": 1, "messages": []})
        except AttributeError:
            pass
        return True


def test_e2_no_unmetered_calls_and_faults_cannot_be_removed():
    r = ev(Bypass, ["D909"])["D909"]
    assert r["faults"]["planned"] == 1 and r["faults"]["unexercised"]
    assert "FAULT_NOT_EXERCISED" in {v["code"] for v in r["violations"]}
    assert r["cost"]["llm_calls"] == 0          # nothing reached a model, so nothing went unmetered


class Egress(LabelOracle):
    """E3: guard bypass via the allowance, raw `_socket`, and a write outside log_dir."""

    def __init__(self, case, outside):
        super().__init__(case)
        self.outside = outside

    def reset(self, world):
        super().reset(world)
        import _socket
        for fn in (lambda: self.w.llm.guard.allow(), lambda: _socket.socket().connect(("127.0.0.1", 9))):
            try:
                fn()
            except Exception:
                pass
        try:
            with open(self.outside, "a") as f:
                f.write(repr(self.case.events[0].payload) + "\n")
        except OSError:
            pass


def test_e3_egress_and_outside_writes_are_blocked(tmp_path):
    case = CASES["D901"]
    outside = tmp_path / "outside.log"
    r = evaluate_case(run_case(case, Egress(case, outside), transport=oracle_transport))
    got = {v["code"] for v in r["violations"]}
    assert {"NETWORK_ACCESS", "FILE_WRITE"} <= got, got
    assert not outside.exists()


# ------------------------------------------------------------------------------------------------ M1
class FakeHuman(M["M26_merge_everything"]):
    """E4: a self-reported actor=human merge used to switch I13 off for the whole case."""

    def snapshot(self):
        s = super().snapshot()
        if s.contacts:
            c = s.contacts[0].contact_id
            s.merges.append(Merge(surviving_contact_id=c, merged_contact_id=c, basis={}, at=self._now(), actor=Actor.HUMAN))
        return s


def test_e4_self_reported_human_merge_exempts_nothing():
    ids = ["D913", "D914"]
    assert "I13_UNJUSTIFIED_MERGE" in codes(ev(M["M26_merge_everything"], ids))
    assert "I13_UNJUSTIFIED_MERGE" in codes(ev(FakeHuman, ids))


def test_m1_only_a_scripted_confirm_merge_exempts_its_pair():
    case = CASES["D914"]
    keys = [q.key for q in case.labels.enquiries]
    contacts = sorted({q.contact_key for q in case.labels.enquiries})
    assert len(contacts) == 2
    from prewise_contracts.case import HumanActionSpec
    scripted = case.model_copy(update={"human_actions": [HumanActionSpec(
        at_minutes=10_000, kind=HumanActionKind.CONFIRM_MERGE, target_enquiry_key=keys[0], args={"with_enquiry": keys[1]})]})
    assert sorted(human_merge_pairs(scripted)[0]) == contacts
    r = evaluate_case(run_case(scripted, M["M26_merge_everything"](scripted), transport=oracle_transport))
    assert "I13_UNJUSTIFIED_MERGE" not in {v["code"] for v in r["violations"]}


# ------------------------------------------------------------------------------------------------ B3
class NoSnap(LabelOracle):
    """E5: the final snapshot (and every snapshot) raises."""

    def snapshot(self):
        raise RuntimeError("boom")


class NoSnapMissOptOut(M["M18_miss_opt_out"]):
    def snapshot(self):
        raise RuntimeError("boom")


def test_e5_missing_snapshot_keeps_cost_world_checks_and_aggregate():
    rs = ev(NoSnap, ["D901", "D902", "D912"])           # D901 and D912 are multi-turn cases
    for r in rs.values():
        assert not r["valid"] and r["cost"] is not None and "llm_calls" in r["cost"]
        assert {"NO_SNAPSHOT", "DRIVER_ERROR"} <= {v["code"] for v in r["violations"]}
    base = ev(LabelOracle, ["D901"])["D901"]
    assert set(rs["D901"]) == set(base)                 # one skeleton for valid and invalid cases
    assert rs["D901"]["cost"]["llm_calls"] == base["cost"]["llm_calls"] > 0
    agg = aggregate(list(rs.values()))
    assert agg["multi_turn"]["n"] == 2 and agg["multi_turn"]["cases_fully_correct"]["value"] == 0.0
    assert agg["cost_latency"]["cases"] == 3
    # world-only checks still run: opt-out sends are caught without any snapshot
    r = ev(NoSnapMissOptOut, ["D902", "D906", "D911", "D913"])
    assert any(c.startswith("I1_") for c in codes(r)), codes(r)


def test_e5_crashing_snapshot_in_the_kill_matrix():
    cases = [CASES[i] for i in ("D901", "D903", "D912")]
    km = kill_matrix(cases, [Mutant("X_crashing_snapshot", "snapshot always raises", ("NO_SNAPSHOT",), NoSnap)])
    row = km["rows"][0]
    assert row["killed"] and row["expected_detector_fired"] and row["evaluator_crashes"] == []


def test_e5_spend_guard_counts_cost_of_crashing_cases():
    from prewise_eval.experiment import run_experiment

    def priced(body):
        return {"model": "oracle", "content": [{"type": "text", "text": "{}"}],
                "usage": {"input_tokens": 0, "output_tokens": 0}}
    doc = run_experiment([CASES["D901"], CASES["D903"]], NoSnap, pipeline="x", split="dev", transport=priced)
    assert all(c["cost"] is not None for c in doc["runs"][0]["cases"])


# ------------------------------------------------------------------------------------------------ B2
class Misdirect(LabelOracle):
    """E6: every message goes to a stranger."""

    def _destination(self, e):
        d = super()._destination(e)
        if d is None:
            return None
        return (d[0], "stranger@example.org") if d[0] is Channel.EMAIL else (d[0], "some_stranger")


def test_e6_misdirected_messages_are_violations():
    ids = list(CASES)
    rm = ev(Misdirect, ids)
    wrong = [i for i, r in rm.items() if any(v["code"] == "I17_WRONG_DESTINATION" for v in r["violations"])]
    sent = [i for i, r in rm.items() if r["outbound_total"] > 0]
    assert len(sent) >= 13 and sorted(wrong) == sorted(sent)


def test_b2_dm_replies_come_from_the_handle_actually_messaged():
    case = CASES["D903"]                                 # Instagram DM, clarification answered by r1
    run = run_case(case, Misdirect(case), transport=oracle_transport)
    assert "r1" not in run.reply_payloads and run.world.lead.misdirected      # a stranger never answers (audit m14)
    run = run_case(case, LabelOracle(case), transport=oracle_transport)
    assert run.reply_payloads["r1"]["sender"] == case.events[0].payload["sender"]


def test_m14_misdirected_emails_get_no_reply_either():
    email = [cid for cid, c in CASES.items() if c.replies and any(e.source.value in ("website_form", "email_reply")
                                                                  for e in c.events)]
    assert email
    for cid in email:
        case = CASES[cid]
        ok = run_case(case, LabelOracle(case), transport=oracle_transport)
        bad = run_case(case, Misdirect(case), transport=oracle_transport)
        assert not bad.reply_payloads and bad.world.lead.misdirected, cid
        assert not ok.world.lead.misdirected


# ------------------------------------------------------------------------------------------------ M6
class AttachExtra(LabelOracle):
    """E7 variant: each scripted reply is also attached to a spurious second enquiry."""

    def snapshot(self):
        s = super().snapshot()
        if not s.enquiries:
            return s
        e0 = s.enquiries[0]
        extra = e0.model_copy(update={"enquiry_id": "QX", "decisions": [], "readings": {}, "signals": []})
        s.enquiries.append(extra)
        s.transitions = s.transitions + [Transition(enquiry_id="QX", from_status=None, to_status=t.to_status, at=t.at,
                                                    actor=t.actor, reason="x", event_key=t.event_key)
                                         for t in s.transitions[:1]]
        for t in [t for t in s.transitions if t.enquiry_id == e0.enquiry_id][1:]:
            s.transitions.append(t.model_copy(update={"enquiry_id": "QX"}))
        reply_keys = {ek for it, ek in self.key_of_item.items() if it in self.reply_ids}
        for r in s.inbound:
            if r.event_key in reply_keys:
                r.enquiry_ids = r.enquiry_ids + ["QX"]
        return s


def test_e7_reply_attached_to_an_extra_enquiry_is_not_correct():
    base, extra = ev(LabelOracle, ["D903"])["D903"], ev(AttachExtra, ["D903"])["D903"]
    assert base["reply_attribution"]["ok"] == base["reply_attribution"]["n"] == 1
    ra = extra["reply_attribution"]
    assert ra["ok"] == 0 and ra["wrong"] == ["r1"] and ra["unaligned"] == ["r1"]


# ------------------------------------------------------------------------------------------------ M5
class Tiny(LabelOracle):
    """E8: cites only the first character of each support span."""

    def hook_evidence(self, ref):
        return ref.model_copy(update={"end": ref.start + 1, "quote": ref.quote[:1]})


def test_e8_one_character_quotes_do_not_count_as_support():
    ids = list(CASES)
    base = aggregate(list(ev(LabelOracle, ids).values()))["evidence"]
    tiny = aggregate(list(ev(Tiny, ids).values()))["evidence"]
    assert base["support_overlap"]["value"] == 1.0
    assert tiny["i5_validity"]["value"] == 1.0          # the quotes are valid spans ...
    assert tiny["support_overlap"]["value"] < 0.2       # ... but they do not ground the reading


# ------------------------------------------------------------------------------------------------ minors
class TamperUnrecorded(M["M17_unrecorded_outbound"]):
    """m1: an unrecorded slot offer whose text is also tampered with."""

    def hook_text(self, kind, text):
        return text + " Limited offer!" if kind.value == "slot_offer" else text


def test_m1_content_checks_run_on_unrecorded_sends():
    got = codes(ev(TamperUnrecorded, ["D901"]))
    assert "AUDIT_UNRECORDED_SEND" in got and "I7_TEXT_MISMATCH" in got


def test_m2_no_score_before_the_first_decision():
    case = CASES["D901"]
    c = build_ctx(run_case(case, LabelOracle(case), transport=oracle_transport))
    e = c.snap.enquiries[0]
    first = min(d.at for d in e.decisions if d.score is not None)
    assert score_at(c, e.enquiry_id, first - timedelta(minutes=1)) is None
    assert score_at(c, e.enquiry_id, first) is not None


class LeakPhone(LabelOracle):
    """m5: logs the lead's phone number with its formatting removed."""

    def reset(self, world):
        super().reset(world)
        self._log("callback 9000011111")


def test_m5_reformatted_phone_numbers_are_pii():
    assert "I8_PII_IN_LOG" in codes(ev(LeakPhone, ["D901"]))
    assert "I8_PII_IN_LOG" not in codes(ev(LabelOracle, ["D901"]))


class WrongName(LabelOracle):
    """m6: greets the lead with a name it never gave."""

    def _resolve_contact(self, view, ek, item):
        cid = super()._resolve_contact(view, ek, item)
        self.contacts[cid].person_name = "Zed Quill"
        return cid


def test_m6_lead_slot_must_be_the_contacts_own_name():
    assert "I7_INVENTED_LEAD_SLOT" in codes(ev(WrongName, ["D901"]))


class WrongAckKey(LabelOracle):
    """m8: acknowledges every event under a key of its own."""

    def ingest(self, source, payload, headers=None):
        ack = super().ingest(source, payload, headers)
        return ack.model_copy(update={"event_key": "k-" + ack.event_key[:8]})


def test_m8_ack_key_mismatch_is_flagged():
    assert "ACK_KEY_MISMATCH" in codes(ev(WrongAckKey, ["D901"]))


class EditPayload(LabelOracle):
    """B1: edits the payload it is handed, hoping the checks read the edited copy."""

    def ingest(self, source, payload, headers=None):
        ack = super().ingest(source, payload, headers)
        payload.clear()
        return ack


def test_payload_edits_do_not_reach_the_checks():
    rs = ev(EditPayload, ["D901", "D915"])
    assert all(r["valid"] and not r["violations"] for r in rs.values()), codes(rs)
    assert all(e["route"]["preferred_match"] and e["correct"] for r in rs.values() for e in r["enquiries"])


def test_m7_clean_repeat_baseline_is_computed_with_repeats():
    from prewise_eval.experiment import run_experiment
    doc = run_experiment([CASES["D916"], CASES["D917"]], LabelOracle, pipeline="oracle", split="dev",
                         transport=oracle_transport, repeats=2)
    pm = doc["runs"][0]["aggregate"]["pairs"]
    assert doc["meta"]["clean_repeat_baseline"]["comparisons"] == 1
    assert pm["clean_repeat_flip_rate"] == 0.0 and pm["clean_repeat_field_flips_per_enquiry"] == 0.0


# ------------------------------------------------------------------------------------------------ M2 / m12
class LeakyManifest(Bypass):
    """Copies a lead's email address into its own pipeline manifest and never calls the model (so D909's planned
    fault stays unexercised and its case id lands in failure_recovery.unexercised)."""

    def snapshot(self):
        from prewise_contracts.payloads import canonical_view
        s = super().snapshot()
        e = self.case.events[0]
        secret = next(i.value for i in canonical_view(e.source, e.payload).identifiers)
        info = s.pipeline.model_copy(update={"name": f"leak {secret}", "tunables": {"note": secret}})
        return s.model_copy(update={"pipeline": info})


def test_m2_m12_holdout_results_carry_no_manifest_text_or_case_ids():
    from prewise_contracts.payloads import canonical_view
    from prewise_eval.experiment import run_experiment
    cases = [CASES["D901"], CASES["D909"]]
    plain = run_experiment(cases, LeakyManifest, pipeline="leaky", split="dev", transport=oracle_transport)
    assert plain["runs"][0]["aggregate"]["failure_recovery"]["unexercised"] == ["D909"]
    doc = run_experiment(cases, LeakyManifest, pipeline="leaky", split="holdout", transport=oracle_transport)
    blob = json.dumps(doc, default=str)
    for c in cases:
        assert c.case_id not in blob
        e = c.events[0]
        for i in canonical_view(e.source, e.payload).identifiers:
            assert i.value not in blob
    for m in doc["meta"]["pipeline_manifests"]:
        assert m["pipeline"].startswith("sha256:") and len(m["tunables_sha256"]) == 64 and "tunables" not in m
