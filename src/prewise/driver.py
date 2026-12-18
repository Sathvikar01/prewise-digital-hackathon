"""Composition root. `make_pipeline` is the factory the harness loads:

    prewise-eval run --pipeline module:prewise.driver:make_pipeline --transport live --split dev --out runs/baseline

The factory takes no arguments: the pipeline never sees a case. The model is reached only through WorldPorts.llm."""
from __future__ import annotations

from typing import Any

from .llm import AnthropicMessagesFormat, LLMClient
from .pipeline import LeadPipeline
from .settings import load_settings


def make_pipeline() -> LeadPipeline:
    s = load_settings()

    def llm_factory(gateway: Any) -> LLMClient:
        return LLMClient(gateway, AnthropicMessagesFormat(), s.model, s.prompt_version, s.retries["llm"],
                         s.max_tokens, s.effort)

    return LeadPipeline(s, llm_factory, db_path=s.db_path)
