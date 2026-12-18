"""Prewise lead automation pipeline (Phase 3 baseline).

The pipeline implements the frozen driver protocol (`prewise_contracts.driver.PipelineDriver`). It reaches a model
only through `WorldPorts.llm` (the harness gateway in evaluation, a provider transport in production).

Layout:
- `settings`   model, prompt version and loop budgets (environment overridable; no secrets);
- `spans`      numbered evidence spans over the canonical views (the evidence ledger's addressing);
- `detectors`  deterministic phrase detectors (an independent safety net, never a classifier);
- `masking`    PII masking for everything written to logs;
- `rubric`     derived signals, tier rule and clarification eligibility (the frozen rubric as code);
- `identity`   trust tiers, auto-merge and merge suggestions (docs/02 §7);
- `llm`        the unified, provider-neutral LLM interface with retry and repair;
- `tools`      the agent's read-only tools; `verifier` the deterministic decision verifier;
- `agent`      the bounded agent loop; `prompts` the versioned prompt pack;
- `pipeline`   the in-memory transactional CRM, L0-L3, routing, the executor and the snapshot;
- `store`      opt-in SQLite persistence of the CRM state (PREWISE_DB_PATH), written after every driver call;
- `driver`     the composition root (`make_pipeline`).
"""
PIPELINE_NAME = "prewise-lead-agent"
PIPELINE_VERSION = "pipeline-0.3.0"
