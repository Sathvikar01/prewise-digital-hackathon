"""Prompt-version selection (Phase 4 track 4): v1 stays the default; `prompt-v2-compact` is opt-in and keeps v1's rules."""
from __future__ import annotations

import re

from prewise.prompts import system_prompt, system_prompt_for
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


def test_versions_map_to_their_templates():
    # integration: V1 is now the v1.1 text (track 1); v1.0 lives in prompts_v1_0; unknown versions raise (below)
    from prewise.prompts_v1_0 import V1_0
    cfg = load_config()
    assert system_prompt_for(cfg, "prompt-v1.1") == system_prompt(cfg)
    assert system_prompt_for(cfg, "prompt-v1.0") == system_prompt(cfg, V1_0)


def test_compact_variant_is_selected_and_shorter():
    cfg = load_config()
    v2 = system_prompt_for(cfg, "prompt-v2-compact")
    assert v2 != system_prompt(cfg) and len(v2) < len(system_prompt(cfg))
    assert "{" not in v2.replace("{\"", "")                       # every placeholder filled


def test_compact_variant_keeps_v1_rules():
    # the compact variant was derived from v1.0 (track 4); v1.1's rules were not ported to it
    from prewise.prompts_v1_0 import V1_0
    for token in MUST_KEEP:
        t = _norm(token)
        assert t in _norm(V1_0), f"test token not in v1.0: {token}"
        assert t in _norm(V2_COMPACT), f"compact prompt lost: {token}"


# Integration: the version registry. v1.0 is the Phase 3 baseline text, byte for byte (sha256 of the template at c27d918).
V1_0_SHA256 = "378a16fca2357e2711f2ee25488c4cac4d228e9f4ac566c024746ae254c84375"


def test_registry_versions_and_unknown_version() -> None:
    import hashlib

    import pytest

    from prewise import prompts
    from prewise.prompts_v1_0 import V1_0
    assert hashlib.sha256(V1_0.encode()).hexdigest() == V1_0_SHA256
    cfg = load_config()
    texts = {v: prompts.system_prompt_for(cfg, v) for v in prompts.PROMPT_VERSIONS}
    assert len(set(texts.values())) == len(texts)
    with pytest.raises(ValueError):
        prompts.system_prompt_for(cfg, "prompt-v9")


def test_v1_2_is_v1_1_plus_the_bare_amount_rule_only() -> None:
    from prewise import prompts
    cfg = load_config()
    a = prompts.system_prompt_for(cfg, "prompt-v1.1").splitlines()
    b = prompts.system_prompt_for(cfg, "prompt-v1.2").splitlines()
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(a) == len(b) and len(diff) == 1 and "bare or approximate amount" in diff[0][1]


def test_v1_3_is_v1_1_plus_the_scoped_bare_amount_rule_only() -> None:
    from prewise import prompts
    cfg = load_config()
    a = prompts.system_prompt_for(cfg, "prompt-v1.1").splitlines()
    b = prompts.system_prompt_for(cfg, "prompt-v1.3").splitlines()
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(a) == len(b) and len(diff) == 1 and "no ceiling or floor" in diff[0][1]
