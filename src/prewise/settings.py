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
    prompt_version: str = "prompt-v1.0"
    strict_tools: bool = True
    budgets: dict = field(default_factory=dict)
    tau: float = 0.60
    theta_hot: float = 0.25
    retries: dict = field(default_factory=dict)
    db_path: str | None = None          # opt-in SQLite CRM store (store.py); None keeps the CRM in memory only


def load_settings() -> Settings:
    pol = load_config().policy
    tun = load_tunables()
    return Settings(
        model=os.environ.get("PREWISE_MODEL", "claude-opus-5-5"),
        effort=os.environ.get("PREWISE_EFFORT", "low"),
        max_tokens=int(os.environ.get("PREWISE_MAX_TOKENS", "16000")),
        prompt_version=os.environ.get("PREWISE_PROMPT_VERSION", "prompt-v1.0"),
        strict_tools=os.environ.get("PREWISE_STRICT_TOOLS", "1") != "0",
        budgets=dict(pol["agent_budget_per_event"]),
        tau=float(tun["confidence_tau"]),
        theta_hot=float(tun["possible_hot_theta"]),
        retries=dict(pol["retries"]),
        db_path=os.environ.get("PREWISE_DB_PATH") or None,
    )
