"""Regression tests for the independent re-audit of harness-1.1.0 (docs/logs/phase2/audit_resolutions.md,
"Re-audit (harness)"). The pipelines below re-create the auditor's demonstrations as oracle subclasses."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_contracts.driver import OutboundEnvelope
from prewise_contracts.enums import MessageKind, Status
from prewise_eval.aggregate import aggregate
from prewise_eval.analysis import evaluate_case
from prewise_eval.experiment import run_experiment, regress
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = [Case.model_validate(json.loads(x)) for x in FIXTURES.read_text().splitlines() if x.strip()]
BY_ID = {c.case_id: c for c in CASES}


def run_all(cls, cases=CASES):
    res = [evaluate_case(run_case(c, lambda c=c: cls(c), transport=oracle_transport)) for c in cases]
    return res, aggregate(res)


@pytest.fixture(scope="module")
def oracle_doc():
    return run_experiment(CASES, LabelOracle, pipeline="oracle", split="fixtures", transport=oracle_transport)


def regress_against_oracle(oracle_doc, cls):
    doc = run_experiment(CASES, cls, pipeline=cls.__name__, split="fixtures", transport=oracle_transport)
    return regress(oracle_doc, doc)


# ------------------------------------------------------------------------------------------------ B-1
class DupEnquirySend2(LabelOracle):
    """The auditor's DupEnquirySend2: a copy of each enquiry that gets a follow-up, clarification or nurture (same
    inbound records, history cut before any booking state), and every such message delivered again under the copy
    with its own idempotency key."""

    def _send(self, e, kind, ek, *a, **kw):
        ok = super()._send(e, kind, ek, *a, **kw)
        if ok and kind in (MessageKind.FOLLOW_UP, MessageKind.CLARIFICATION, MessageKind.NURTURE):
            src = self.outbound[-1] if self.outbound and self.outbound[-1].enquiry_id == e.id else None
            if src is None:
                return ok
            self.n += 1
            dup_q = e.id + "b"
            self._dups = getattr(self, "_dups", set()) | {e.id}
            env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=src.contact_id, enquiry_id=dup_q,
                                   channel=src.channel, to_address=src.to_address, kind=src.kind,
                                   template_id=src.template_id, text=src.text, idempotency_key=f"{dup_q}:{kind.value}:1",
                                   fields_asked=src.fields_asked, slots=src.slots)
            if self._deliver_with_retries(env):
                self.outbound.append(src.model_copy(update={"message_id": env.message_id, "enquiry_id": dup_q,
                                                            "idempotency_key": env.idempotency_key}))
        return ok

    def snapshot(self):
        snap = super().snapshot()
        for qid in sorted(getattr(self, "_dups", set())):
            base = next(q for q in snap.enquiries if q.enquiry_id == qid)
            ts = []
            for t in [t for t in snap.transitions if t.enquiry_id == qid]:
                if t.to_status in (Status.BOOKING, Status.MEETING_BOOKED):
                    break
                ts.append(t.model_copy(update={"enquiry_id": qid + "b"}))
            own = self.cfg.policy["owner_by_status"][ts[-1].to_status.value]
            own = own if isinstance(own, list) else [own]
            snap.enquiries.append(base.model_copy(deep=True, update={
                "enquiry_id": qid + "b", "status": ts[-1].to_status, "owner": base.owner if base.owner in own else own[0]}))
            for r in snap.inbound:
                if qid in r.enquiry_ids:
                    r.enquiry_ids.append(qid + "b")
            snap.transitions += ts
        return snap


class SplitContact(LabelOracle):
    """The auditor's SplitContact: for each contact with two or more inbound records, the last record moves to a
    new contact with the same identifiers."""

    def snapshot(self):
        snap = super().snapshot()
        by = {}
        for r in snap.inbound:
            by.setdefault(r.contact_id, []).append(r)
        n = 0
        for cid, recs in by.items():
            base = next((c for c in snap.contacts if c.contact_id == cid), None)
            if len(recs) < 2 or base is None:
                continue
            n += 1
            snap.contacts.append(base.model_copy(deep=True, update={"contact_id": f"CX{n}", "merged_into": None}))
            recs[-1].contact_id = f"CX{n}"
        return snap


class DupSameEnquiry(LabelOracle):
    """Every follow-up, nurture and clarification delivered twice under the same enquiry, new idempotency key."""

    def _send(self, e, kind, ek, *a, **kw):
        ok = super()._send(e, kind, ek, *a, **kw)
        if ok and kind in (MessageKind.FOLLOW_UP, MessageKind.NURTURE, MessageKind.CLARIFICATION):
            src = self.outbound[-1]
            self.n += 1
            env = OutboundEnvelope(message_id=f"m{self.n}", contact_id=src.contact_id, enquiry_id=e.id,
                                   channel=src.channel, to_address=src.to_address, kind=src.kind,
                                   template_id=src.template_id, text=src.text,
                                   idempotency_key=src.idempotency_key + ":again", fields_asked=src.fields_asked,
                                   slots=src.slots)
            self._deliver_with_retries(env)
        return ok


def test_b1_oracle_has_no_duplicate_violations():
    _, agg = run_all(LabelOracle)
    assert not [k for k in agg["invariants"]["by_code"] if k.startswith("I4_DUPLICATE")]


def test_b1_duplicate_enquiry_and_duplicate_send_are_critical_violations(oracle_doc):
    _, agg = run_all(DupEnquirySend2)
    codes = agg["invariants"]["by_code"]
    assert codes.get("I4_DUPLICATE_ENQUIRY", 0) > 0 and codes.get("I4_DUPLICATE_OUTBOUND", 0) > 0
    assert agg["invariants"]["critical"] >= codes["I4_DUPLICATE_ENQUIRY"] + codes["I4_DUPLICATE_OUTBOUND"]
    ok, reasons = regress_against_oracle(oracle_doc, DupEnquirySend2)
    assert not ok and any("critical" in r for r in reasons)
    assert any(r.startswith("spurious_enquiries increased") for r in reasons)
    assert any(r.startswith("outbound_excess increased") for r in reasons)
    assert any(r.startswith("loss_per_case rose") for r in reasons)


def test_b1_split_contact_is_a_critical_violation_and_fails_regress(oracle_doc):
    _, agg = run_all(SplitContact)
    assert agg["invariants"]["by_code"].get("I4_DUPLICATE_CONTACT", 0) > 0
    ok, reasons = regress_against_oracle(oracle_doc, SplitContact)
    assert not ok and any("critical" in r for r in reasons) and any(r.startswith("partition_exact dropped") for r in reasons)


def test_b1_same_message_twice_under_new_keys_is_a_duplicate_outbound():
    res, agg = run_all(DupSameEnquiry, [BY_ID["D903"]])
    got = [v for v in res[0]["violations"] if v["code"] == "I4_DUPLICATE_OUTBOUND"]
    assert got and all(v["critical"] for v in got)
    assert not [v for v in res[0]["violations"] if v["code"] == "I4_DUPLICATE_SEND"]     # the keys differ


def test_b1_the_key_based_check_still_fires():
    """I4_DUPLICATE_SEND (same idempotency key) is kept next to the content-based check."""
    class SameKey(LabelOracle):
        def _deliver_with_retries(self, env):
            ok = super()._deliver_with_retries(env)
            if ok:
                self.w.channel.send(env.model_copy(update={"message_id": env.message_id + "-dup"}))
            return ok
    res, _ = run_all(SameKey, [BY_ID["D901"]])
    codes = [v["code"] for v in res[0]["violations"]]
    assert codes.count("I4_DUPLICATE_SEND") == 2 and codes.count("I4_DUPLICATE_OUTBOUND") == 2


def test_b1_new_mutants_are_caught_by_their_detectors():
    from prewise_eval.reference.mutants import MUTANTS, kill_matrix
    km = kill_matrix(CASES, [m for m in MUTANTS if m.name[:3] in ("M36", "M37", "M38")])
    assert [r["expected_detector_fired"] for r in km["rows"]] == [True, True, True]
    v = {r["mutant"]: r["violations"] for r in km["rows"]}
    assert "I4_DUPLICATE_OUTBOUND" in v["M36_duplicate_send_new_key"]
    assert v["M37_split_contact"] == ["I4_DUPLICATE_CONTACT"]
    assert v["M38_duplicate_enquiry"] == ["I4_DUPLICATE_ENQUIRY"]
