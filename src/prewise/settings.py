"""Runtime settings. Values come from the environment so runs can switch model or effort without code changes.
No secrets live here: provider credentials belong to the transport (the harness gateway or a production adapter)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from prewise_contracts.config import load_config, load_tunables


@dataclass(frozen=True)
class Settings:
    model: str = "claude-opus-5-5"
    effort: str = "low"
    max_tokens: int = 16000
    prompt_version: str = "prompt-v1.3"
    strict_tools: bool = True
    budgets: dict = field(default_factory=dict)
    tau: float = 0.60
    theta_hot: float = 0.25
    retries: dict = field(default_factory=dict)
    ablations: frozenset = frozenset()  # evaluation-only switches (PREWISE_ABLATIONS); empty in production
    db_path: str | None = None          # opt-in SQLite CRM store (store.py); None keeps the CRM in memory only


ABLATIONS = {
    "no_detectors": "phrase detectors return no hits: safety screening rests on the agent alone",
    "no_correction": "no correction turn after a verifier rejection: the first rejected submit ends the run (R6)",
}


def _ablations(spec: str) -> frozenset:
    """Evaluation-only switches for ablation runs. Unknown names are an error, so a typo cannot pass as a baseline."""
    names = frozenset(x.strip() for x in spec.split(",") if x.strip())
    if names - ABLATIONS.keys():
        raise ValueError(f"unknown ablation(s) {sorted(names - ABLATIONS.keys())}; known: {sorted(ABLATIONS)}")
    return names


def load_settings() -> Settings:
    pol = load_config().policy
    tun = load_tunables()
    s = Settings(
        model=os.environ.get("PREWISE_MODEL", "claude-opus-5-5"),
        effort=os.environ.get("PREWISE_EFFORT", "low"),
        max_tokens=int(os.environ.get("PREWISE_MAX_TOKENS", "16000")),
        prompt_version=os.environ.get("PREWISE_PROMPT_VERSION", "prompt-v1.3"),
        strict_tools=os.environ.get("PREWISE_STRICT_TOOLS", "1") != "0",
        budgets=dict(pol["agent_budget_per_event"]),   # no_correction sets rejected_submits to 0 below
        tau=float(tun["confidence_tau"]),
        theta_hot=float(tun["possible_hot_theta"]),
        retries=dict(pol["retries"]),
        db_path=os.environ.get("PREWISE_DB_PATH") or None,
        ablations=_ablations(os.environ.get("PREWISE_ABLATIONS", "")),
    )
    if "no_correction" in s.ablations:
        s.budgets["rejected_submits"] = 0
    return s
