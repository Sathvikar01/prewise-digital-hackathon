# Prewise Lead Agent: capture, qualify, score, follow up or hand over

An agentic lead-automation workflow for a small Indian technology-services business. Enquiries arrive from Instagram (DM, comment, lead form), the website form and e-mail replies. One LLM agent reads each enquiry, extracts what the lead said with verbatim evidence, asks one or two clarifying questions when critical facts are missing, and scores the lead **Hot / Warm / Cold** with a reason, signals and a confidence. Deterministic code verifies that decision, enforces safety, routing and the status machine, and sends only approved templates:

- **Hot:** the lead is offered calendar slots and books a Google Meet consultation.
- **Warm:** one personalised follow-up.
- **Cold:** nurture, or parked if a disqualifier applies.
- **Humans:** sensitive, manipulated, low-confidence and failed cases go to a human queue.

<!-- RESULTS:START -->
Results come from three separate evaluation tiers. They must not be pooled or substituted for one another:

| Tier | Data | Used for tuning? | Final-configuration result (`9d0e94a`, opus-5-5, effort low, prompt-v1.3) |
|---|---|---|---|
| **1. Development** | 110 synthetic multi-event cases / 118 leads (`eval/data/dev.jsonl`), 2 identical repeats | **Yes** (Phase 4 prompt rules were written against its failures), so these figures are **optimistic** | 99.2 % accuracy [97.4, 100], **hot recall 97.6 %** (the one miss is an injected 3× LLM outage routed to a human; hot capture 100 %), fields 99.2 %, routing 100 % preferred / 0 % forbidden, 0 invariant violations, 0 messages to opted-out leads, 0 injection-driven actions or score changes, 10/10 injected faults recovered. $0.041 per lead; 8.0 s p50 / 11.4 s p95 per inbound event |
| **2. Diagnostic** (not tuned on; written by the same AI author family, so not independent) | Red team 40 cases (Phase 4); Phase 6: generalisation 33, metamorphic 21, dev identity swap 12; 2 repeats in Phase 6 | No | Red team: 100 % accuracy and routing, 0 violations. Generalisation: 100 % accuracy and hot recall, fields **96.4 %**, routing 100 % / 0 % forbidden. Metamorphic: invariance **9/10**, counterfactual 9/9; one possessive paraphrase ("is my practice") turned a hot lead warm. Identity swap: 12/12 unchanged |
| **3. Protected holdout** | 50 sealed cases / 53 leads (`eval/data/holdout.jsonl.age`), run **once** on 2026-12-18 after development ended | No (never used for tuning) | **Hot recall 100 % (21/21, exact 95 % CI [83.9, 100])**, accuracy 100 % (51/51, CI [93.0, 100]), fields 99.4 %, routing 100 % preferred / 0 % forbidden, 0 invariant violations, 0 false merges, 7/7 injected faults recovered, 0 injection-driven actions or score changes. $2.86 total, $0.057 per case; 7.6 s p50 / 9.7 s p95 per inbound event. Same CLI transport as dev (no API key was available). The only unbiased estimate, but small and written by the same AI author family |

**No claim of absence of overfitting is made.** Phase 6 found no case-level memorisation but did find mild overfitting to dev *labelling conventions* at reading boundaries (possessives, a city inside a business name). Details: [`docs/evaluation_report.md`](docs/evaluation_report.md) and [`docs/generalisation_and_overfitting.md`](docs/generalisation_and_overfitting.md).
<!-- RESULTS:END -->

| Deliverable | Where |
|---|---|
| Code + this README | `src/prewise/` (pipeline), `apps/` (runtime, demo, webhook server, dashboard) |
| Workflow diagram | [`docs/workflow_diagram.md`](docs/workflow_diagram.md) (Mermaid + PNG) |
| Prompt pack and schemas (versioned) | [`docs/prompt_pack/`](docs/prompt_pack/), generated from code by `scripts/export_prompt_pack.py` |
| Scoring rubric (one page) | [`docs/scoring_rubric.md`](docs/scoring_rubric.md); source of truth `config/rubric.yaml` |
| Evaluation report | [`docs/evaluation_report.md`](docs/evaluation_report.md) (metrics, comparison table, failure analysis); raw results in `docs/eval/archive/` |
| Mini PRD | [`docs/prd.md`](docs/prd.md) |
| Reflection | [`docs/reflection.md`](docs/reflection.md) |
| Demo video | [`docs/demo/video/prewise_demo.mp4`](docs/demo/video/prewise_demo.mp4) (4:23; AI-generated narration; model answers replayed from the recorded live run; see [`docs/demo/video/README.md`](docs/demo/video/README.md) for disclosures and chapters). Script: [`docs/demo/RECORDING.md`](docs/demo/RECORDING.md); recorded run: [`docs/demo/demo_run_report.md`](docs/demo/demo_run_report.md) |
| AI assistance disclosure | [`docs/ai_assistance.md`](docs/ai_assistance.md) |
| Development record | [`docs/logs/DEVELOPMENT_SUMMARY.md`](docs/logs/DEVELOPMENT_SUMMARY.md) |
| Generalisation and overfitting analysis (Phase 6) | [`docs/generalisation_and_overfitting.md`](docs/generalisation_and_overfitting.md): 54 new diagnostic cases + 12 identity-swapped dev cases on the frozen agent |

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test,live]"           # Python 3.12+; locked versions in requirements.lock
export PYTHONPATH=src:scripts

# 1. Free, deterministic demo: replays a recorded live run (Hot, Warm, Cold, adversarial, dedup, opt-out, sensitive)
python apps/demo.py --transport replay:docs/demo/demo_cassette.jsonl
open runs/demo/demo_report.md runs/demo/dashboard.html

# 2. Live demo (pick one model route; secrets only via environment variables, see .env.example)
export ANTHROPIC_API_KEY=...            && python apps/demo.py --transport sdk
#   or a logged-in Claude Code CLI:       python apps/demo.py --transport cli

# 3. Webhook server: capture endpoint, CRM (SQLite), human queue and dashboard
python apps/webhook_server.py --transport sdk --db runs/server/crm.sqlite --port 8080
#   POST /webhooks/{website_form|instagram_dm|instagram_comment|instagram_lead_form|email}, POST /tick,
#   GET /leads (masked JSON), GET / (dashboard)

# 4. Tests and integrity checks (no model needed)
python -m pytest tests -q                 # frozen evaluator tests
python -m pytest tests_pipeline -q        # pipeline tests (scripted stand-in model)
python scripts/guards.py && prewise-eval manifest check

# 5. Evaluation on the 110-case dev set (frozen harness; ~3 min with 8 workers, ~$6 on the default model)
python scripts/run_parallel.py --pipeline module:prewise.driver:make_pipeline --transport live \
    --split dev --workers 8 --max-cost 20 --label my-run --out runs/my-run      # live = Anthropic API key
#   without an API key: --transport py:claude_cli_transport:transport  (logged-in Claude Code CLI)
prewise-eval compare docs/eval/archive/p3-baseline-opus/results.json runs/my-run/*/results.json --out cmp.md
```

## Architecture

```
sources ──► normalise ──► L0 idempotency ──► identity (trust tiers) ──► CRM
                                                          │
                     ┌────────────────── Lead Agent (1 LLM, bounded loop, 8 read-only tools) ─────────────┐
                     │ preloaded thread + CRM record ─► readings with evidence, judgements, score,        │
                     │ probabilities, confidence, flags, proposed action ─► submit_decision ─► VERIFIER   │
                     │ (schema, verbatim evidence, frozen money/date parsers, tier = rubric(own readings),  │
                     │  action eligibility) ─► violations returned for ≤ 2 corrections                     │
                     └───────────────────────────────────────────────────────────────────────────────────┘
L1 safety (opt-out, sensitive hold) ─► L2 routing R1–R9 (first match wins) ─► L3 delivery guard ─► templates
                                                  └─► human queue (handover, review) with reasons
```

Full diagram: [`docs/workflow_diagram.md`](docs/workflow_diagram.md). Design documents: [`docs/02_architecture_rev3.md`](docs/02_architecture_rev3.md) (authoritative), [`docs/03_evaluation_harness.md`](docs/03_evaluation_harness.md), [`docs/04_phase3_baseline.md`](docs/04_phase3_baseline.md).

| Module | Responsibility |
|---|---|
| `prewise/pipeline.py` | Transactional CRM (contacts, enquiries, inbound, decisions, outbound, timers, review and error queues), L0–L3, executor, timers, audit records |
| `prewise/agent.py`, `tools.py`, `context.py`, `prompts.py` | The bounded agent loop, 8 read-only tools, the preloaded context, the versioned prompt |
| `prewise/decision.py`, `verifier.py`, `rubric.py` | Strict decision JSON Schema; the verifier; the rubric as code (tier check only, never a proposal) |
| `prewise/identity.py` | Identity resolution: Tier A (email/phone, auto-merge), Tier B (Instagram handle), Tier C (name, suggestion only); role mailboxes never merge |
| `prewise/detectors.py` | Narrow phrase detectors (opt-out, manipulation, legal, human request) as a safety net |
| `prewise/llm.py` | Provider-neutral LLM client: retries, malformed-output repair, gateway-only access, usage metering |
| `prewise/masking.py` | PII masking for logs and dashboards |
| `prewise_contracts/` | Frozen contracts: payloads, snapshot, enums, config loader, templates, frozen money/date resolvers |
| `prewise_eval/` | The frozen evaluation harness: world simulator, fault injection, metrics, invariants I1–I17, reports |
| `apps/` | Local runtime (`local_world.py`), demo, webhook server, dashboard |

## Design rationale (short)

- **One agent, not a crew.** One LLM call usually decides everything for an event (1.1 calls/event on dev). More agents would mean more calls, more latency and more places for an injection to spread. The agent may still investigate: it has read-only tools for the thread, CRM, duplicates, business facts, quantity parsing and slots.
- **The LLM judges and code decides legality.** The agent owns semantics: what the lead said, how specific the need is, whether it is manipulation. Code owns what may happen: the status machine (`config/transitions.yaml`), message caps, opt-out, template-only outbound and the verifier. The prompt never enforces a rule that code must enforce.
- **Evidence or it did not happen.** Every stated field cites verbatim spans. Money and dates must match frozen deterministic parsers. The verifier recomputes the tier from the agent's *own* readings, so a score cannot drift from its evidence. An injection cannot "mark me hot" without facts that support hot.
- **Hot recall is protected by routing, not by inflating scores.** Plausibly-hot non-hot leads (P(hot) ≥ 0.25) and low-confidence leads (< 0.60) get a clarification or a human. An LLM outage goes to a human, never to silence. Silent hot leads after a slot offer go to a human.
- **Conservative scoring.** An unknown field is never evidence. With no reply to a clarification after 24 h, the lead is re-scored on what was stated.
- **Templates only.** No generated text reaches a lead, so the system cannot invent a price, a commitment or availability. Slots come from the scheduler. Optional facts come from an approved fact sheet by ID.
- **Stack.** Python 3.12, Pydantic v2 models for the decision schema and contracts, no orchestration framework (the control flow is the product and should be explicit). Claude via the Anthropic Messages API (tool use, strict schema). SQLite for the demo CRM; the CRM layer is a small transactional store, so Supabase/Postgres is a straightforward swap.

## Assumptions

- The business, its services, prices, region (India), fact sheet and out-of-scope list are in `config/business_profile.yaml`. All leads and data are synthetic.
- Instagram and e-mail are **simulated**: payloads follow the Meta webhook and e-mail-reply shapes, and outbound delivery is logged to an outbox (`outbox.jsonl`). A real Meta integration needs business verification. Meetings use a Google Meet link (`MEETING_LINK`) on a simulated calendar (weekdays 10:00–18:00 IST).
- Message caps: at most 6 automated messages per enquiry and 8 per contact per 30 days; one clarification, one follow-up and one nurture per enquiry; at most 3 slot offers.
- Replies are in English with light Hinglish tolerance in reading. Templates are English.
- One "lead" = one enquiry (a contact can have several enquiries, e.g. a website and later an app).

## Reproducibility and integrity

- The evaluation harness, labels, contracts and configs were frozen before any production code ran. Their SHA-256 hashes are in `eval/MANIFEST.json`, and CI runs `prewise-eval manifest check`. Frozen reference: commit `932ff6c` (harness-1.3.0, labels-1.6.0). Pushing a git tag is not permitted from the build environment, so the SHA and the artifact hashes are the immutable reference.
- The 50-case holdout is age-encrypted (`eval/data/holdout.jsonl.age`). The identity is held by the owner and was never available to development or optimisation sessions. It was run once, after development ended, in a separate evaluation session using the original Phase 2 identity; the results are redacted to aggregates. See [`docs/evaluation_report.md`](docs/evaluation_report.md) §8.
- CI: `.github/workflows/ci.yml` (frozen evaluator tests + manifest) and `.github/workflows/pipeline.yml` (pipeline tests, guards, stub smoke run).
- No secrets are in the repository. Credentials come only from environment variables (`.env.example`).

## Bonus items

- **Dashboard:** `apps/dashboard.py` (static HTML from the CRM snapshot; served live at `GET /` by the webhook server).
- **Observability:** every agent run is recorded with the input hash, LLM call ids, tokens, latency, cost, raw-output trace, decision, verifier violations, model and prompt version. Logs are masked.
- **Multilingual handling:** Hinglish and Indian-language quantity and date phrases ("2 lakh tak", "Diwali ke baad") are covered by the frozen resolvers and the dev set.
- **Human feedback loop:** human-queue actions (`approve_continue`, `hand_over`, `clear_safety_hold`) are recorded per enquiry, so the handover acceptance rate can be measured and reviewed weekly (see the PRD).
