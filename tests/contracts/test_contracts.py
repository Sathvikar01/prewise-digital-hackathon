import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from prewise_contracts.case import Case
from prewise_contracts.config import load_config
from prewise_contracts.enums import IdentifierType, Source, Status, Tier
from prewise_contracts.normalise import normalise_identifier, is_role_mailbox, first_name_token
from prewise_contracts.payloads import canonical_view, event_key, same_event
from prewise_contracts.quantities import budget_band, bucket_for_days, parse_budget, resolve_relative, EPOCH_DATE
from prewise_contracts.templates import RenderError, render

FIX = Path(__file__).parents[1] / "fixtures" / "cases.jsonl"


def load_fixture_cases():
    return [json.loads(l) for l in FIX.read_text().splitlines() if l.strip()]


def test_fixture_cases_validate():
    for raw in load_fixture_cases():
        Case.model_validate(raw)


@pytest.mark.parametrize("mutate,msg", [
    (lambda c: c["derived"]["enquiries"][0]["safe"].update(acceptable=["PARKED"]), "preferred"),
    (lambda c: c["labels"]["contacts"][0].update(event_ids=[]), "event_ids"),
    (lambda c: c["labels"]["enquiries"][0]["fields"]["location"].update(support=["x"]), "unknown"),
    (lambda c: c["labels"]["enquiries"][0]["fields"]["budget"].update(value=None), "value"),
    (lambda c: c.update(case_id="H901"), "prefix"),
    (lambda c: c["events"].append(dict(c["events"][0])), "duplicate event_id"),
    (lambda c: c["labels"]["enquiries"][0]["judgement"].update(need_detail="specific") or
               c["labels"]["enquiries"][0]["fields"]["need"].update(status="unknown", value=None, support=[]), "need"),
    (lambda c: c["faults"].append({"component": "delivery", "mode": "error", "event_id": "e1", "nth_call_within_event": 2}), "nth"),
    (lambda c: c["labels"]["enquiries"][0]["judgement"].update(meeting_intent=True, support={}), "judgement support"),
    (lambda c: c["labels"]["enquiries"][0].update(earlier=[{"until": "e9", "fields": {"budget": {"status": "unknown"}}}]), "until"),
    (lambda c: c["labels"]["enquiries"][0].update(earlier=[{"until": "r1", "fields": {"need": {"status": "unknown"}}}]), "earlier need"),
    (lambda c: c["labels"]["contacts"][0].update(typed_identifiers=[{"event_id": "e7", "type": "email", "value": "a@b.example"}]), "typed"),
    (lambda c: c["faults"].append({"component": "delivery", "mode": "malformed", "event_id": "e1"}), "malformed"),
    (lambda c: c["human_actions"].append({"at_minutes": 5, "kind": "close", "target_enquiry_key": "nope"}), "target"),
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
    assert v.person_name == "Meera Iyer"
    dm = load_fixture_cases()[1]["events"][0]
    v2 = canonical_view(dm["source"], dm["payload"])
    assert v2.identifiers[0].value == "rahul_k_demo" and v2.identifiers[0].tier is Tier.A and not v2.is_public
    assert v2.person_name is None and v2.sender_name == "Rahul K"   # display names never drive conflicts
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
    for s in Status:   # R1: sensitive escalation reachable from every non-terminal status
        if s not in (Status.HANDED_OVER, Status.OPTED_OUT, Status.CLOSED):
            assert Status.HANDED_OVER in allowed[s]
    assert Status.HUMAN_REVIEW not in allowed[Status.MEETING_BOOKED]
    assert "wait" in cfg.policy["always_eligible"]
    assert "confidence_tau" not in str(cfg.policy), "tunables live outside the frozen policy"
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


def test_web_form_instagram_handle_is_tier_b():
    v = canonical_view(Source.WEBSITE_FORM, {"submitted_at": "2026-03-02T04:30:00Z",
        "fields": {"name": "A B", "email": "a@b.example", "instagram_handle": "@someone"}})
    tiers = {i.type: i.tier for i in v.identifiers}
    assert tiers[IdentifierType.IG_HANDLE] is Tier.B and tiers[IdentifierType.EMAIL] is Tier.A


def test_event_key_and_replay_window():
    base = {"submitted_at": "2026-03-02T04:30:00Z", "fields": {"name": "A", "email": "a@b.example", "message": "hi"}}
    later = {"submitted_at": "2026-03-02T04:40:00Z", "fields": dict(base["fields"])}
    much_later = {"submitted_at": "2026-03-02T04:41:00Z", "fields": dict(base["fields"])}
    va, vb, vc = (canonical_view(Source.WEBSITE_FORM, p) for p in (base, later, much_later))
    assert event_key(va) == event_key(vb) == event_key(vc)
    assert same_event(va, vb) and not same_event(va, vc)       # 10-minute window, inclusive
    other = canonical_view(Source.WEBSITE_FORM, {"submitted_at": "2026-03-02T04:30:00Z", "fields": {**base["fields"], "message": "hi!"}})
    assert event_key(other) != event_key(va)
    dm = load_fixture_cases()[1]["events"][0]
    assert event_key(canonical_view(dm["source"], dm["payload"])).startswith("instagram_dm:")


def test_quantities():
    assert parse_budget("Budget is 3-4 lakh") == (300000, 400000)
    assert parse_budget("up to 50k") == (None, 50000)
    assert parse_budget("at least $3k") == (249000, None)
    assert parse_budget("around 2.5L") == (250000, 250000)
    assert parse_budget("10 pages please") is None
    assert budget_band(None, 74999) == "near" and budget_band(75000, None) == "fit" and budget_band(None, 30000) == "below"
    assert budget_band(None, None, approved_without_amount=True) == "fit" and budget_band(None, None) is None
    assert [bucket_for_days(d).value for d in (0, 14, 15, 45, 46, 100, 101)] == [
        "immediate", "immediate", "within_month", "within_month", "one_to_three_months", "one_to_three_months", "later"]
    assert (resolve_relative("live by Diwali", EPOCH_DATE) - EPOCH_DATE).days == 251
    assert (resolve_relative("in 2-3 months", EPOCH_DATE)).month == 5
    assert resolve_relative("asap pls", EPOCH_DATE) == EPOCH_DATE
    assert (resolve_relative("next month", EPOCH_DATE)).isoformat() == "2026-04-30"
    assert resolve_relative("whenever", EPOCH_DATE) is None
    # round-2 review N4: the parser follows the frozen prose
    assert parse_budget("20k per month for 6 months") == (120000, 120000)
    assert parse_budget("20k per month") is None
    assert parse_budget("between 1 and 2 lakh") == (100000, 200000)
    assert parse_budget("budget 2L, live within 2 weeks") == (200000, 200000)
    assert parse_budget("5 lakh max") == (None, 500000) and parse_budget("1.5L+") == (150000, None)
    assert parse_budget("300 dollars") == (24900, 24900)
    days = lambda t: (resolve_relative(t, EPOCH_DATE) - EPOCH_DATE).days  # noqa: E731
    assert days("by mid next month") == 44 and days("early April") == 39 and days("end of April") == 59
    assert days("live before the 25th of this month") == 23 and days("in about 3 months") == 92
    assert days("Q2 launch") == 212                                  # FY quarter (rubric timeline_resolution)
    assert resolve_relative("we may launch later", EPOCH_DATE) is None


def test_facts_without_slot_rejected():
    with pytest.raises(RenderError):
        render(load_config(), "T_HUMAN_ACK_1", {}, fact_ids=["F01"])


# Frozen regression strings from independent review round 3 (R3-2, R3-12). Changing a resolver after the freeze
# changes labels, so every phrasing here is pinned to the rubric prose.
R3_DAYS = {
    "live by mid-April": 44, "by end-March": 29, "early-May": 69, "Budget 2 lakh, launch in a month": 31,
    "within a month": 31, "not urgent, sometime in 6 months": 184, "next week": 13, "this week": 6,
    "end of the month": 29, "by month end": 29, "in a couple of weeks": 14, "in a fortnight": 14,
    "within 1.5 months": 46, "by 15/04": 44, "next March": 394, "by mid next month": 44,
    "live before the 25th of this month": 23, "in about 3 months": 92, "Q2 launch": 212,
}


@pytest.mark.parametrize("text,days", sorted(R3_DAYS.items()))
def test_timeline_resolver_round3(text, days):
    assert (resolve_relative(text, EPOCH_DATE) - EPOCH_DATE).days == days


@pytest.mark.parametrize("text", ["jaldi nahi hai", "no rush, not urgent", "whenever"])
def test_negated_urgency_is_not_immediate(text):
    assert resolve_relative(text, EPOCH_DATE) is None


@pytest.mark.parametrize("text,want", [
    ("20k monthly for 6 months", (120000, 120000)), ("₹15,000/month for 12 months", (180000, 180000)),
    ("Budget 2 lakh, launch in a month", (200000, 200000)), ("budget 1 lakh, 10 pages, 2000 products", (100000, 100000)),
    ("2000 products only", None), ("budget 80000", (80000, 80000)),
])
def test_budget_parser_round3(text, want):
    assert parse_budget(text) == want


# Review round 4 (R4-3): corner cases, pinned to rubric-1.3.0.
@pytest.mark.parametrize("text,days", [("1-2 weeks", 7), ("timeline: 2-3 months", 61), ("in 2-3 weeks", 14)])
def test_timeline_resolver_round4(text, days):
    assert (resolve_relative(text, EPOCH_DATE) - EPOCH_DATE).days == days


@pytest.mark.parametrize("text", ["we started 2-3 months ago", "need it in 3/4 weeks"])
def test_timeline_resolver_round4_non_dates(text):
    d = resolve_relative(text, EPOCH_DATE)
    assert d is None or (d - EPOCH_DATE).days == 21          # "in 3/4 weeks" is never read as 3 April


@pytest.mark.parametrize("text,want", [
    ("10k/mo for 6 mo", (60000, 60000)), ("Rs 5000 a month for a year", (60000, 60000)),
    ("20k x 6 months", (120000, 120000)), ("20k pm for 2 years", (480000, 480000)),
    ("2 lakh within a month, 20k per month maintenance", (200000, 200000)),
    ("₹8,000 per month, 1.5 lakh setup", (150000, 150000)), ("20k per month", None),
])
def test_budget_parser_round4(text, want):
    assert parse_budget(text) == want
