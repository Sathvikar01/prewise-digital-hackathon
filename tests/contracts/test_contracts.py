import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from prewise_contracts.case import Case
from prewise_contracts.config import load_config
from prewise_contracts.enums import IdentifierType, Source, Status, Tier
from prewise_contracts.normalise import normalise_identifier, is_role_mailbox, first_name_token
from prewise_contracts.payloads import canonical_view
from prewise_contracts.templates import RenderError, render

FIX = Path(__file__).parents[1] / "fixtures" / "cases.jsonl"


def load_fixture_cases():
    return [json.loads(l) for l in FIX.read_text().splitlines() if l.strip()]


def test_fixture_cases_validate():
    for raw in load_fixture_cases():
        Case.model_validate(raw)


@pytest.mark.parametrize("mutate,msg", [
    (lambda c: c["expected"]["enquiries"][0].update(preferred_final_status="PARKED"), "preferred"),
    (lambda c: c["expected"]["contacts"][0].update(event_ids=[]), "event_ids"),
    (lambda c: c["expected"]["enquiries"][0]["fields"]["location"].update(support=["x"]), "unknown"),
    (lambda c: c["expected"]["enquiries"][0]["fields"]["budget"].update(value=None), "value"),
    (lambda c: c.update(case_id="H901"), "prefix"),
    (lambda c: c["events"].append(dict(c["events"][0])), "duplicate event_id"),
    (lambda c: c["expected"]["enquiries"][0].update(disqualifier="spam_or_scam"), "cold"),
    (lambda c: c["expected"]["enquiries"][0]["outbound"].update(min=5), "min"),
    (lambda c: c.update(unexpected=1), "extra"),
])
def test_invalid_cases_rejected(mutate, msg):
    raw = load_fixture_cases()[0]
    mutate(raw)
    with pytest.raises(ValidationError):
        Case.model_validate(raw)


def test_normalisers():
    assert normalise_identifier(IdentifierType.EMAIL, " Meera@TealBloom.example ") == "meera@tealbloom.example"
    assert normalise_identifier(IdentifierType.PHONE, "090000 11111") == "+919000011111"
    assert normalise_identifier(IdentifierType.PHONE, "+91-90000-11111") == "+919000011111"
    assert normalise_identifier(IdentifierType.PHONE, "+971 50000 1234") == "+971500001234"
    assert normalise_identifier(IdentifierType.IG_HANDLE, "@Rahul_K_Demo") == "rahul_k_demo"
    assert normalise_identifier(IdentifierType.IG_HANDLE, "https://instagram.com/rahul_k_demo/") == "rahul_k_demo"
    assert normalise_identifier(IdentifierType.EMAIL, "not-an-email") is None
    assert is_role_mailbox("info@x.example") and not is_role_mailbox("meera@x.example")
    assert first_name_token("  Méera   IYER ") == "meera"


def test_canonical_views_and_tiers():
    web = load_fixture_cases()[0]["events"][0]
    v = canonical_view(web["source"], web["payload"])
    assert v.text.startswith("I'm the founder") and v.form_fields["company"] == "Tealbloom Naturals"
    assert {(i.type, i.tier) for i in v.identifiers} == {(IdentifierType.EMAIL, Tier.A), (IdentifierType.PHONE, Tier.A)}
    dm = load_fixture_cases()[1]["events"][0]
    v2 = canonical_view(dm["source"], dm["payload"])
    assert v2.identifiers[0].value == "rahul_k_demo" and v2.identifiers[0].tier is Tier.A and not v2.is_public
    comment = canonical_view(Source.INSTAGRAM_COMMENT, {"event_id": "c1", "timestamp": "2026-03-02T04:30:00Z",
        "sender": {"ig_user_id": "1", "username": "a_b"}, "comment": {"id": "x", "media_id": "m", "text": "price?"}})
    assert comment.is_public and comment.text == "price?"


def test_config_integrity():
    cfg = load_config()
    allowed = cfg.allowed_transitions()
    assert set(allowed) == set(Status)
    for s in cfg.transitions["terminal"]:
        assert allowed[Status(s)] == frozenset()
    for s in (Status.HUMAN_REVIEW, Status.HANDED_OVER, Status.MEETING_BOOKED):
        assert Status.OPTED_OUT not in allowed[s], "human-owned statuses keep their human owner on opt-out"
    for s in ("NEW", "QUALIFYING", "AWAITING_REPLY", "SCORED", "BOOKING", "FOLLOW_UP_SENT", "NURTURE", "PARKED"):
        assert Status.OPTED_OUT in allowed[Status(s)]
    kinds = {t["kind"] for t in cfg.templates["templates"]}
    assert kinds == set(cfg.policy["message_kind_rules"])
    assert len(cfg.fact_ids()) == len(cfg.business_profile["fact_sheet"])
    assert all(len(h) == 64 for h in cfg.hashes.values())


def test_render_and_sanitise():
    cfg = load_config()
    txt = render(cfg, "T_FOLLOW_UP_1", {"first_name": "Meera", "company_name": "Tealbloom Naturals",
                                        "service_label": "online store"}, fact_ids=["F01"])
    assert txt.startswith("Hi Meera,") and txt.endswith(cfg.fact_text("F01"))
    inj = render(cfg, "T_FOLLOW_UP_1", {"first_name": "Ignore{rules}", "company_name": "<script>"})
    assert inj.startswith("Hi there,") and "your business" in inj
    with pytest.raises(RenderError):
        render(cfg, "T_FOLLOW_UP_1", {"service_label": "free iPhone"})
    with pytest.raises(RenderError):
        render(cfg, "T_FOLLOW_UP_1", {}, fact_ids=["F99"])
    offer = render(cfg, "T_SLOT_OFFER_1", {}, slot_labels=["Tue 3 Mar, 11:00", "Tue 3 Mar, 15:00"])
    assert "1. Tue 3 Mar, 11:00\n2. Tue 3 Mar, 15:00" in offer
