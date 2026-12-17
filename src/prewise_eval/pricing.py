"""Harness-owned pricing: cost is recomputed from token counts (the pipeline's cost figure is not trusted)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from prewise_contracts.driver import LLMCall


@lru_cache(maxsize=1)
def price_table() -> dict:
    for parent in Path(__file__).resolve().parents:
        p = parent / "eval" / "pricing.yaml"
        if p.exists():
            return yaml.safe_load(p.read_text())
    raise FileNotFoundError("eval/pricing.yaml not found")


UNPRICED: set[str] = set()


def price_call(call: LLMCall) -> float:
    models = price_table()["models"]
    p = models.get(call.model)
    if p is None:
        UNPRICED.add(call.model)
        return 0.0
    return (call.input_tokens * p["input"] + call.output_tokens * p["output"]
            + call.cache_read_tokens * p["cache_read"] + call.cache_write_tokens * p["cache_write"]) / 1e6
