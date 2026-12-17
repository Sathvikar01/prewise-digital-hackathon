"""Harness-owned pricing: cost is recomputed from token counts (the pipeline's cost figure is not trusted).

A model missing from eval/pricing.yaml is priced at the most expensive listed rates (never at $0, so the spend
guard still sees it) and reported as unpriced, so the run says its cost figure is an upper bound."""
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


def _cost(call: LLMCall, p: dict) -> float:
    return (call.input_tokens * p["input"] + call.output_tokens * p["output"]
            + call.cache_read_tokens * p["cache_read"] + call.cache_write_tokens * p["cache_write"]) / 1e6


def price_call(call: LLMCall) -> tuple[float, bool]:
    """(cost in USD, priced). An unknown model with any tokens is priced at the dearest listed model's rates per
    token class and returns priced=False; a call without tokens costs 0 whatever its model."""
    models = price_table()["models"]
    p = models.get(call.model)
    if p is not None:
        return _cost(call, p), True
    if not (call.input_tokens or call.output_tokens or call.cache_read_tokens or call.cache_write_tokens):
        return 0.0, True
    worst = {k: max(float(m[k]) for m in models.values()) for k in ("input", "output", "cache_read", "cache_write")}
    return _cost(call, worst), False
