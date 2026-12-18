"""Phase 4 track 1 (qualification): prompt-v1.1 reading rules and the legality checks they rely on."""
from __future__ import annotations

from conftest import decision, enquiry, ig_dm
from prewise.prompts import system_prompt
from prewise.settings import Settings
from prewise.spans import Span, narrow
from prewise_contracts.config import load_config
from prewise_contracts.enums import Source, Status

UNDECIDED = ("I own a print shop in Nagpur and orders get lost in WhatsApp. An app or maybe a website, we can't decide. "
             "Budget 3 lakh, by end of April.")


def test_prompt_version_default_is_v1_3():
    # integration freeze: production is prompt-v1.3 (= v1.1 + the scoped bare-amount budget rule)
    assert Settings().prompt_version == "prompt-v1.3"


def test_prompt_states_the_v1_1_reading_rules():
    sp = system_prompt(load_config())
    for rule in ("if the lead has not chosen the deliverable, the need is unclear",
                 "need unknown, not\n  out_of_scope",
                 "Possession or membership alone",
                 "a form's company field gives the full name",
                 "A\n  neighbourhood, area or landmark that does not name its city",
                 "Quarters are Indian\n  financial-year quarters",
                 "a stated date or period wins",
                 "Set `quote` to the exact clause"):
        assert rule in sp, rule


def test_unclear_need_scores_cold_and_asks_for_the_need(make):
    """An undecided deliverable is need `unclear` / need_detail none: no in-scope need -> cold, and the need is the
    open critical field to clarify. The verifier must accept that decision as consistent with the rubric."""
    d = decision([enquiry("new", ["m1.s1", "m1.s2"], score="cold", action="ask_clarification", need="unclear",
                          need_detail="none", budget=(300000, 300000, "m1.s3"), fields=["need"])])
    p, w = make([d])
    p.ingest(Source.INSTAGRAM_DM, ig_dm("e1", UNDECIDED))
    s = p.snapshot()
    run = s.agent_runs[0]
    assert run.outcome == "accepted" and run.rejected_submits == 0
    e = s.enquiries[0]
    assert e.score.value == "cold" and e.status is Status.AWAITING_REPLY
    assert [o.kind.value for o in s.outbound] == ["clarification"] and s.outbound[0].fields_asked == ["need"]


def test_unclear_need_scored_warm_is_rejected_by_the_verifier(make):
    bad = decision([enquiry("new", ["m1.s1", "m1.s2"], score="warm", action="send_follow_up", need="unclear",
                            need_detail="none", budget=(300000, 300000, "m1.s3"))])
    good = decision([enquiry("new", ["m1.s1", "m1.s2"], score="cold", action="ask_clarification", need="unclear",
                             need_detail="none", budget=(300000, 300000, "m1.s3"), fields=["need"])])
    p, w = make([bad, good])
    p.ingest(Source.INSTAGRAM_DM, ig_dm("e1", UNDECIDED))
    run = p.snapshot().agent_runs[0]
    assert run.rejected_submits == 1 and run.outcome == "accepted"
    assert any(v.startswith("SCORE_INCONSISTENT_WITH_RUBRIC") for v in run.violations)


def test_clause_quote_narrows_evidence_to_the_clause():
    text = "We sell candles. Budget is roughly 3 lakh, launch in six weeks."
    sp = Span("m1.s2", "ek", "text", 17, len(text), text[17:])
    ref = narrow(sp, "Budget is roughly 3 lakh").ref()
    assert text[ref["start"]:ref["end"]] == "Budget is roughly 3 lakh"
    assert narrow(sp, "not in span").ref()["start"] == 17          # an invalid quote keeps the whole span

