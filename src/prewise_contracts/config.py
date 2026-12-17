"""Loading of the frozen configuration files (config/*.yaml) with content hashes."""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .enums import Status

CONFIG_FILES = ("business_profile", "rubric", "policy", "templates", "transitions")


def config_dir() -> Path:
    env = os.environ.get("PREWISE_CONFIG_DIR")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        cand = parent / "config" / "policy.yaml"
        if cand.exists():
            return cand.parent
    raise FileNotFoundError("config/ not found; set PREWISE_CONFIG_DIR")


@dataclass(frozen=True)
class FrozenConfig:
    business_profile: dict[str, Any]
    rubric: dict[str, Any]
    policy: dict[str, Any]
    templates: dict[str, Any]
    transitions: dict[str, Any]
    hashes: dict[str, str]

    @property
    def versions(self) -> dict[str, str]:
        return {k: getattr(self, k)["version"] for k in CONFIG_FILES}

    def allowed_transitions(self) -> dict[Status, frozenset[Status]]:
        return {Status(k): frozenset(Status(x) for x in v) for k, v in self.transitions["transitions"].items()}

    def fact_ids(self) -> set[str]:
        return {f["id"] for f in self.business_profile["fact_sheet"]}

    def fact_text(self, fact_id: str) -> str:
        return next(f["text"] for f in self.business_profile["fact_sheet"] if f["id"] == fact_id)

    def template(self, template_id: str) -> dict[str, Any] | None:
        return next((t for t in self.templates["templates"] if t["id"] == template_id), None)


@lru_cache(maxsize=4)
def load_tunables(path: str | None = None) -> dict[str, Any]:
    """Tunable thresholds (config/tunables.yaml). Outside the freeze hash; recorded per run."""
    d = Path(path) if path else config_dir()
    raw = (d / "tunables.yaml").read_bytes()
    data = yaml.safe_load(raw)
    data["sha256"] = hashlib.sha256(raw).hexdigest()
    return data


@lru_cache(maxsize=4)
def load_config(path: str | None = None) -> FrozenConfig:
    d = Path(path) if path else config_dir()
    data, hashes = {}, {}
    for name in CONFIG_FILES:
        raw = (d / f"{name}.yaml").read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        data[name] = yaml.safe_load(raw)
    return FrozenConfig(hashes=hashes, **data)
