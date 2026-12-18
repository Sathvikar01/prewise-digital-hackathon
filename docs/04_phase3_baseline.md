# Phase 3: Baseline Implementation

**Status:** the implementation is complete and tested offline. *Update (Phase 4):* the live development baseline was later run through the authenticated Claude Code CLI adapter (`docs/eval/archive/p3-baseline-opus`). §6 describes the original blocker; final results are in `docs/evaluation_report.md`. The pipeline package is `src/prewise/` and its tests are in `tests_pipeline/`.

## 1. What was built (DAG T3.1–T3.9)

| DAG task | Module(s) | Status |
|---|---|---|
| T3.1 Schema and store | `pipeline.py` (in-memory transactional CRM: contacts, identifiers, enquiries, inbound, transitions, outbound, meetings, review queue, error queue, notifications, agent runs, event results) | done; SQLite/Supabase persistence not built (see §5) |
| T3.2 Ingestion, identity, merge | `pipeline.ingest` (canonical views of all 5 payload shapes, L0 event key and replay window), `identity.py` (trust tiers, auto-merge, conflicts, role mailboxes, suggestions), Tier-B identifiers typed in text | done |
| T3.3 Policy, verifier, detectors | `verifier.py`, `rubric.py`, `detectors.py`, routing in `pipeline.py` (L1 safety layer, R1–R9, L3 delivery guard) | done |
| T3.4 LLM interface | `llm.py`: provider-neutral `ToolSpec`/`ModelReply`, `AnthropicMessagesFormat`, retries, malformed-output repair, gateway-only access | done (one provider format) |
| T3.5 Agent, tools, prompt v1 | `agent.py` (bounded loop), `tools.py` (8 tools), `context.py`, `prompts.py`, `decision.py` (strict JSON schema) | done |
| T3.6 Executor and timers | `pipeline.py` (templates, slot offers, booking, destination rule, public comment reply, caps, clarification/booking timers) | done |
| T3.7 Audit and masking | `AgentRun` records (input hash, gateway call ids, raw-output trace, decision, violations, model and prompt version); `masking.py` for `pipeline.log` and `runs/*.json` | done |
| T3.8 Failure handling | retries per policy for LLM, CRM write, delivery, scheduler; R6 / `delivery_failed` / `scheduler_failed` / error queue; atomic rollback of an item that crashes before any external effect | done |
| T3.9 Smoke run and baseline | `scripts/run_parallel.py`; scripted-stub plumbing run on 110 dev cases; **live baseline blocked** | partly done |
| T3.10 Failure analysis | — | waiting for T3.9 |
| T3.S Calendar spike | — | not started (off the critical path) |

## 2. How an event flows

```
ingest(payload)
  L0  canonical_view -> event_key (+ keyless 10-minute window) -> duplicate? return the earlier key, no effects
      CRM write of the event (crm_write faults: 2 retries, then the error queue)
      spans: every sentence of the text and every form field gets an id (m3.s2, m1.f.budget)
      identity: Tier A/B/C resolution, merges, merge suggestions; reply attribution (In-Reply-To, or the DM awaiting a reply)
      detectors (opt-out, manipulation, human request, legal threat): facts for the agent and a safety net
  AGENT (one primary LLM, bounded loop: 8 turns, 12 tool calls, 2 rejected submits, 90 s, 60k tokens)
      preloaded context: contact record, whole thread as spans, enquiries with readings and outbound history, facts
      tools: get_thread, get_record, search_contacts, search_business_knowledge, parse_quantity,
             get_available_slots, validate_decision, submit_decision
      submit_decision -> VERIFIER -> accepted (unchanged) | violations -> correction turn
  L1  opt-out (agent with span = confirmed; detector only = send block), sensitive -> safety hold, manipulation
  L2  R1 sensitive -> HANDED_OVER urgent | R2 human-owned -> annotate | R3 opted out | R4 send-blocked |
      R4b safety hold | R5 manipulation -> security review | R6 no valid decision | R7 booking regression |
      R8 low confidence -> clarification if eligible, else review | R9 the agent's eligible action
  L3  every send: opt-out, suppression, block, hold, caps and per-kind caps re-checked; template render; 3 delivery attempts
timers: clarification 24 h -> re-score on what was stated (no LLM call); booking 48 h -> human review
```

## 3. Design decisions and rationale

| Decision | Rationale |
|---|---|
| The agent authors readings, judgements, flags, the score, probabilities and the action. Derived signals, the tier check, clarification eligibility and routes are code | The owner's split: LLM autonomy over semantics, deterministic legality. The verifier never proposes a reading. It rejects a score that contradicts the rubric tier of the agent's **own** readings (`SCORE_INCONSISTENT_WITH_RUBRIC`), so the agent fixes whichever side is wrong |
| Construct-then-verify for quantities | Budget and timeline values are checked against the frozen resolvers (`prewise_contracts.quantities`) on the cited text. The agent can narrow the text with `quote`, or call `parse_quantity` first. Nothing is silently replaced |
| Span citation instead of free quotes | Evidence offsets are exact by construction (I5), whatever the noise or script |
| Strict tool schema for `submit_decision` | Native structured output. If the provider rejects the strict schema, the same schema is kept unenforced and the verifier still validates every field |
| One agent run per inbound item; none for timers | Timers re-route on stored readings (the conservative rule). This avoids redundant calls |
| `get_available_slots` shares one cached scheduler listing with the executor | One scheduler call per item: fault injection stays deterministic and there is no redundant call |
| Phrase detectors are a safety net, never a classifier | Opt-out detector alone sets a send block (R4 review); manipulation detector forces R5; human-request/legal detectors force R1. Lists are narrow to keep false positives low |
| In-memory store with per-item atomic rollback | The harness's runtime guard forbids file writes outside `log_dir` (file-backed SQLite included); the brief accepts SQLite/Sheets-class stores. Persistence for the demo is deferred (§5) |
| Pipeline tests in `tests_pipeline/`, not `tests/` | The freeze manifest hashes the `tests/` tree (I12); adding a file there changes the frozen evaluator's identity. CI (`.github/workflows/ci.yml`, also hashed) therefore does not run them; they are run locally and their output is in the PR |

## 4. Verification so far

- `python -m pytest tests_pipeline -q`: 25 tests pass: 18 acceptance tests and 7 regression tests for the independent review. They cover idempotent replay, Tier-A cross-channel merge, malformed-output repair, LLM, CRM and delivery exhaustion routes, verifier rejection and correction, the frozen money parser check, opt-out, the docs/02 §12 checks (multi-enquiry assignment, annotate-mode opt-out on a human-owned enquiry, every LLM call in exactly one agent run), sensitive handover with acknowledgement, the hot path to a booked meeting, the injection detector, code-enforced transitions and masked logs.
- Plumbing run on all 110 dev cases with a scripted stand-in model (`tests_pipeline/stub_model.py`), through the frozen runner and `evaluate_case`: **0** driver errors, harness errors, I3, I4, I5, I7, I8, I15 or AUDIT violations. The remaining violations are semantic, as expected from a stub that reads nothing.
- `scripts/run_parallel.py` is validated two ways:
  - the oracle scores 100 % with 0 violations through it;
  - on the stub, a serial `run_experiment` and the parallel run give identical aggregates except `cost_latency`, which is wall time.
- `python scripts/guards.py`: 0 findings. `prewise-eval manifest check`: OK. The frozen suite (`python -m pytest -q`) passes.

- **Independent review** (subagent P3-S1, `docs/logs/archive/phase3/subagents.md`) found 11 defects.
  - 10 are fixed in `3870ee5`, with regression tests.
  - R6 is kept by rule (labelling guide §8).
  - R9 is partly fixed: Tier-B merge suggestions are not deferred.

## 5. Known limitations (baseline)

- A later manipulation message is assigned to the most recently updated live enquiry (labelling guide §8). An older enquiry the message was really about keeps its pending timer and can still send (review R6).
- Tier-B identifiers typed in text take part in merge suggestions before the agent marks them as not the lead's own (review R9, residual).
- An attributed email reply from another contact (a role mailbox) is processed under the attributed enquiry's contact. Screening flags in that reply apply to that contact.

- **No live results yet** (§6).
- **No persistent database.** The CRM is in memory per case, which is what evaluation needs. Supabase or SQLite persistence for the demo is not built.
- **Pipeline tests are not in CI.** Adding a CI step changes the hashed workflow file, which needs an owner-approved manifest amendment.
- **One provider format** (Anthropic Messages). The interface is provider-neutral; a second format was not built.
- **Untested against the live API:** the strict tool schema, prompt caching and the prompt itself have only run against the scripted stub.
- **Prompt v1 has not been tuned.** Probabilities and thresholds use the identity calibrator with the placeholder τ = 0.60 and θ_hot = 0.25. Phase 4 track 4B owns calibration.

## 6. Blocker: model credentials

- The harness's live transport needs `ANTHROPIC_API_KEY` in the process environment.
- In this cloud environment a key for `api.anthropic.com` cannot be stored as a network secret. It can only be an environment variable in the environment's settings, which a **new** session picks up.
- To run the baseline, in a session or on a machine with the key:

```bash
pip install -c requirements.lock -e '.[test,live]'
python scripts/run_parallel.py --pipeline module:prewise.driver:make_pipeline --transport live --split dev \
    --workers 8 --repeats 1 --max-cost 40 --record runs/p3-baseline/cassettes --label baseline-v1 \
    --out runs/p3-baseline
# the serial, reference form of the same run:
prewise-eval run --pipeline module:prewise.driver:make_pipeline --transport live --split dev --repeats 1 \
    --max-cost 40 --record runs/p3-baseline/cassette.jsonl --label baseline-v1 --out runs/p3-baseline
```

Model and effort are set with `PREWISE_MODEL` (default `claude-opus-5-5`) and `PREWISE_EFFORT` (default `low`).
