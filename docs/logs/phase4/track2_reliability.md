# Phase 4 track 2: output verification, CRM and workflow reliability

Branch `claude/p4-reliability` (from `c27d918`). Started 17:57 UTC, finished about 18:30 UTC. Model spend $5.29
($0.28 live focus run + $5.01 live full dev run). `src/prewise/prompts.py` is not touched.

## 1. Plan and hypotheses

| # | Hypothesis (from the brief, baseline traces, docs/04 §5) | Acceptance criterion | Regression boundary |
|---|---|---|---|
| H1 | The brief asks for a stored CRM record (status, history, de-duplication). The CRM is in memory only. | Opt-in SQLite store with the required fields, idempotent and transactional upserts, a query script, and tests. | Off by default. The dev replay is identical to the pre-change replay. |
| H2 | Driver calls are not serialised. The same webhook delivered concurrently could be processed twice. | A concurrent double delivery gives 1 inbound record, 1 enquiry and 1 outbound message. The test fails without the fix. | Dev replay identical. |
| H3 | When a CRM write is exhausted, the event is still marked seen. Its replay is dropped as a duplicate and the event is lost. | The replay after an error-queue entry is processed exactly once. The test fails on the old code. | Dev replay identical. No dev case exhausts crm_write (the harness allows `times <= 2`). |
| H4 | Verifier rejections in the baseline may include false rejections. | Count every rejection code. Fix only rejections that do not follow from an explicit constraint. | The replay of cases with no rejection is unchanged. Live run on the affected cases. |
| H5 | Review residual R9: suggestions based on Tier-B typed identifiers outlive the agent's not-own mark. | Such a suggestion is dropped. A suggestion based on the lead's own identifier is kept. | Dev replay identical, with the same merge suggestions. |
| H6 | When processing an event raises with no effects, the event is queued, but its replay is dropped (same defect class as H3). | The replay is processed once, and both LLM calls are audited. | Dev replay identical. |

## 2. Changes (all accepted)

- `src/prewise/store.py` (new): SQLite persistence using stdlib `sqlite3`.
  - Tables: `sessions` (model, prompt version, config versions, tunables), `contacts`, `contact_identifiers`, `merges`, `merge_suggestions`, `inbound_messages` (unique `(session, event_key)`), `enquiries` (status, owner, score, confidence, probabilities, reason, signals, sensitive/urgency/manipulation, timestamps, versions), `enquiry_fields` (the 6 extracted fields with status, value and evidence), `decisions` (score, confidence, proposed vs applied action, gate), `transitions`, `outbound_messages`, `meetings`, `notifications`, `review_queue`, `error_queue`, `agent_runs` (model, prompt version, input hash, gateway call ids, decision, violations, gate) and `event_results`.
  - Views: `leads` (an enquiry joined to its contact's email, phone and handle) and `lead_activity` (inbound, decisions, outbound, status changes, review, notifications and meetings in time order).
  - Each `sync` runs in one transaction (`BEGIN IMMEDIATE`, with rollback on any error). Rows are upserted by natural id, or by position in append-only logs. Rows that the in-memory state no longer holds are pruned in the same transaction.
  - Ids are scoped by `session_id` (one `reset`).
- `pipeline.py`:
  - `LeadPipeline(..., db_path=None)`, set by `PREWISE_DB_PATH` through `settings.py` and `driver.py`. The state is persisted after `ingest`, `advance_to` (when it changed anything) and `human_action`. A persistence failure is retried `policy.retries.crm_write` times, then becomes an error-queue item `crm_persist_failed` with the event key. The next successful sync writes the whole state.
  - A re-entrant lock serialises `reset`, `ingest`, `advance_to`, `human_action` and `snapshot`.
  - H3: `seen` is appended only after the CRM write succeeds.
  - H6: after an effect-free processing error, the event is removed from `seen`.
  - H5: `_recheck_suggestions` recomputes the suggestions made for the item, using the same rule, after not-own identifiers are dropped.
- `verifier.py` (H4): the score-consistency check and the derived guidance (signals, open fields, eligible actions) now use the budget and timeline values that the verifier asks for in the same response.
- `scripts/crm_query.py`: `sessions`, `leads [--status] [--session] [--all]`, `show <enquiry>` (contact, extracted fields, history) and `queues` (review, and error with resolved flag).
- `tests_pipeline/test_reliability.py`: 24 tests, covering the store and items (a)–(f) of the task. The tests for H2, H3, H4 (cascade), H5 and H6 were each run against the code without the fix and failed there.

## 3. Experiments

| # | Command (all `PYTHONPATH=src:scripts`) | Run dir | Result |
|---|---|---|---|
| E0 | `run_parallel.py ... --transport replay:<baseline cassette> --label "p4-t2 replay pre-change" --out runs/t2-replay-pre` | `runs/t2-replay-pre/20261217T175859Z-451999` | Pre-change reference: accuracy 0.9829, hot recall 0.975, route preferred 0.9829, 1 critical (D110). D107 is a harness error, a cassette miss that already exists at `c27d918` (the D068 fix changed its request). |
| E1 | same, after the store, lock and H3 | `runs/t2-replay-post1/20261217T180211Z-89888d` | `compare` E0→E1: every metric is identical except latency. B fixes 0 and breaks 0. |
| E2 | same, after H4 | `runs/t2-replay-post2/20261217T180424Z-4ffcdb` | D005, D020, D055 and D075 now miss the cassette, as expected: their post-rejection tool_result text changed. The other 105 cases are identical. |
| E3 | `--transport py:claude_cli_transport:transport --only D005,D020,D055,D075,D107 --record ...` | `runs/t2-live-focus1/20261217T180452Z-360953` | 5/5 correct, 0 violations, accuracy 1.0, hot recall 1.0, $0.28. Live rejections: D005 BUDGET only. D055 BUDGET+TIMELINE+ACTION_NOT_ELIGIBLE+CLARIFICATION_FIELDS, corrected in one turn to the preferred FOLLOW_UP_SENT. D075 had no rejection. |
| E4 | replay after H5 | `runs/t2-replay-post3/20261217T180604Z-755b7c` | Identical to E2. Merge suggestions: 3 predicted, 3 TP. |
| E5 | full live dev, `--workers 6 --max-cost 12` | `runs/t2-live-full/20261217T181039Z-8b8528` | Against the baseline: accuracy 0.9831 → 0.9831, hot recall 0.9756 → 0.9756, macro-F1 0.9844 → 0.9844, field accuracy 0.9788 → 0.9802, route preferred 0.9831 → 0.9831, critical violations 2 → 1 (D110 only; D068 was fixed in `c27d918`), Brier 0.04009 → 0.04059, ECE 0.0941 → 0.0935, cost $6.01 → $5.01, p95 14.0 s → 15.6 s. McNemar: 0 fixed and 0 broken. |
| E6 | replay after H6 | `runs/t2-replay-final/20261217T181925Z-876970` | Identical to E4 (B fixes 0, breaks 0). |

Offline checks (H1–H6): `python -m pytest tests_pipeline -q` passes (48). `PYTHONPATH=src:scripts python -m pytest -q` passes. `python scripts/guards.py` reports 0 findings. `prewise-eval manifest check` prints `manifest OK`.

Note on test runs: in this worktree, bare `python -m pytest -q` fails 4 tests in `tests/eval/test_recheck_regressions.py::test_n3_*`. Without `PYTHONPATH`, `prewise_eval` resolves to the main checkout, so its guard protects the main checkout's `eval/data`, not the worktree's. With `PYTHONPATH=src` the suite is green, and it is also green in a fresh worktree at both `c27d918` and this branch. No frozen file is changed.

## 4. Verifier and transport findings (item 3)

- **Baseline cassette** (187 successful calls): 8 rejected submits, followed by a corrected submit. Violation codes:
  - BUDGET_RESOLVER_MISMATCH: 8
  - VALUE_MISSING: 3
  - SCORE_INCONSISTENT_WITH_RUBRIC: 2
  - TIMELINE_RESOLVER_MISMATCH: 1

  Tool calls: 180 submit_decision and 9 parse_quantity. Every response held a tool call.
- **Live E5** (194 calls): 14 rejected submits, all BUDGET_RESOLVER_MISMATCH.
- **Transport failures**: baseline results show 190 gateway calls, of which 3 failed, all injected (D049, 3x timeout, routed R6 by design). There were 0 transport parse failures and 0 non-injected errors. E5 shows the same: 197 calls, 3 failed, all D049.
- **Root cause of the budget rejections**: all 14 in E5, and 7 of 8 in the baseline, follow one pattern. A bare amount ("Budget 1.5 lakh", "Budget ₹90,000") is submitted as `{min: null, max: X}`. The frozen `parse_budget` (rubric `budget_resolution`) reads a bare amount as X–X. The other baseline rejection gave no amount at all (VALUE_MISSING).
  - The rejection follows an explicit frozen rule, so it is **not** a false rejection. The verifier is unchanged here.
  - The prompt lists "Only X → X-X" and "Up to X → max only" but never states the bare-amount case.
  - **Recommendation for track 1 / the integrator** (`prompts.py`, not edited here): add the general rule "a bare amount 'X' → min_inr = max_inr = X". This would remove about 7% of model calls (14/194 in E5) and an extra turn of about 7 s on those events.
- **One false rejection message, fixed (H4).** When a budget had no or wrong values (D005, D075 in the baseline), the same response also said SCORE_INCONSISTENT_WITH_RUBRIC. That verdict was computed from the incomplete budget. In both cases the model kept its (correct) score. The message was misleading: it invited the model to change a correct score. After the fix, the score is judged on the values that the verifier itself asks for, and a real score error is still reported (test `test_real_score_error_is_still_reported_with_a_quantity_error`).
- The TIMELINE mismatch (D055, "Q1 madhye") is also an explicit frozen-resolver rule, so it was kept.

## 5. Not done / remaining risks

- **R6 residual** (a manipulation message is assigned like a sensitive one, and an older enquiry keeps its timer): not changed. It is a labelling-guide rule (§8). Changing it would move routes away from the compiled labels, so it is not a small, label-neutral fix.
- **Store**
  - The store mirrors the pipeline, which is the system of record while the process runs. On restart it is not loaded back into memory: there is no rehydration of spans, timers or the L0 `seen` set. A production restart therefore needs a loader, or durable L0 keys, built from `inbound_messages`.
  - A sync writes the full state of the session (O(n) per call). This is fine for demo volumes. Large deployments would need dirty tracking.
  - If persistence stays exhausted after an event was processed and sent, the event is queued as `crm_persist_failed`, but it is not reprocessed. The next sync carries the state.
- **Lock**: the lock serialises calls within one process only. Several workers need the DB's unique `(session, event_key)` key, or an external idempotency store.
- **Changed request bodies**: the verifier change alters the text of post-rejection tool_results. Cassettes recorded before it miss on cases with a quantity rejection, so the integrator needs a fresh recording for zero-cost replays.
- **Merge order**: no prompt version bump is needed, and there are no config changes. `pipeline.py` and `verifier.py` are edited, and other tracks may touch them as well. All edits are local: `ingest`/`advance_to`/`human_action`/`snapshot` are now thin locked wrappers around `_ingest`/`_advance_to`/`_human_action`/`_snapshot`.
