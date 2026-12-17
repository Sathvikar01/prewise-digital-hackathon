"""Prompt-version selection (Phase 4 track 4): v1 stays the default; `prompt-v2-compact` is opt-in and keeps v1's rules."""
from __future__ import annotations

import re

from prewise.prompts import V1, system_prompt, system_prompt_for
from prewise.prompts_compact import V2_COMPACT
from prewise_contracts.config import load_config

# Rule-bearing tokens of v1 that the compact variant must keep: thresholds, closed lists, enums and tier logic.
MUST_KEEP = [
    "legal_threat > abuse > complaint > human_request", "mujhe message mat", "remove my number", "went with someone else",
    "not a bot", "your manager", "Can we get on a call?", '"new2"', "Out-of-scope add-ons", "never reopened",
    "free text", "5 lakh", "50k, no more", "varaku", "approved_without_amount", "free only", "depends on the quote",
    "0-14", "15-45", "46-100", "101+", "days_max", '"mid" = 15th', "turant", "ho sakta", "if possible", "no rush",
    "After X", "I sign off", "the board approves", "my father", "marketing executive", "in_service_region",
    "5-page site", "closed list", "collecting quotes for a real project", "competitor_fishing", "37,500-74,999",
    "< 37,500", "timeline_distant AND", "NOT budget_fit", "(authority OR meeting_intent)", ">= 0.8",
    "most\n  favourable", "never ask again", "1-based", "other times", "Unreachable contact", "MEETING_BOOKED",
    "fact_ids (0-2)", "at most 2 rejections", "under 300 characters", "parse_quantity", "unknown only keeps a lead out of hot",
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def test_v1_is_default_and_unchanged():
    cfg = load_config()
    assert system_prompt_for(cfg, "prompt-v1.0") == system_prompt(cfg)
    assert system_prompt_for(cfg, "anything-else") == system_prompt(cfg)


def test_compact_variant_is_selected_and_shorter():
    cfg = load_config()
    v2 = system_prompt_for(cfg, "prompt-v2-compact")
    assert v2 != system_prompt(cfg) and len(v2) < len(system_prompt(cfg))
    assert "{" not in v2.replace("{\"", "")                       # every placeholder filled


def test_compact_variant_keeps_v1_rules():
    for token in MUST_KEEP:
        t = _norm(token)
        assert t in _norm(V1), f"test token not in v1: {token}"
        assert t in _norm(V2_COMPACT), f"compact prompt lost: {token}"
