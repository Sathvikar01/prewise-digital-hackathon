# Phase 3 prompts, verbatim

This session was started by another Claude session, the Phase 2 orchestrator, with `create_session`. Its opening message carries the owner's Phase 3 instructions (sections 3 to 7 of the owner's prompt) verbatim. The orchestrator wrote the framing around them. The message was delivered as a system-tagged task message. It is reproduced here unchanged. It contains no secrets or personal data.

| # | Received (UTC) | From | First line |
|---|---|---|---|
| Q1 | 2026-12-17 16:26:07 | Phase 2 orchestrator session, relaying the owner | You are starting Phase 3 (Baseline Implementation) ... |

## Q1

```text
You are starting Phase 3 (Baseline Implementation) of the lead-qualification agent in sathvikar01/prewise-digital-hackathon. Phase 2 (the immutable evaluation harness) is approved and merged to `main` as commit 932ff6ccd630504549854d27e3b731ecdcbc4c4e. The owner is creating the protected release tag `eval-harness-v1.0.0` on that commit, because sessions cannot create tags. This session is deliberately fresh: it has no holdout-bearing context, and it must stay that way.

## Read first (in this order)
1. `docs/source/assignment_brief.md`: the assignment and its mandatory metrics.
2. `docs/01_architecture_and_dag.md`: the engineering rulebook and the dependency-aware DAG.
3. `docs/02_architecture_rev3.md`: the approved architecture and frozen contracts (§10 and §11).
4. `docs/03_evaluation_harness.md`: how the frozen evaluator works, what each metric means, and the accepted harness limitations.
5. `docs/labelling_guide.md` and `config/` (profile, rubric, policy, transitions): the business rules. Learn the rules from these, never from dev case labels.
6. `docs/logs/DEVELOPMENT_SUMMARY.md`: the project history. Maintain it throughout this phase (see "Archive" below).
7. `src/prewise_contracts/`: the frozen interfaces the pipeline must implement (driver/pipeline protocol, LLM call records, world, CRM, channel). `src/prewise_eval/`: the frozen evaluator. Read it; never modify it.

## Hard rules
- **Holdout:** never decrypt, read, evaluate on or reason about the protected holdout (`eval/data/holdout.jsonl.age`, `eval/keys/`, `eval/holdout_*`). You have no key and must not seek one. Evaluate on dev only: `eval/data/dev.jsonl`, 110 cases.
- **Frozen evaluator:** do not modify anything under `src/prewise_eval/`, `src/prewise_contracts/`, `config/`, `eval/` (except new run outputs in a new results folder), `tests/eval/` or `tests/contracts/`. `scripts/guards.py` and `prewise-eval manifest check` must stay green. If a contract truly blocks the mandatory workflow, stop and ask the owner. Never weaken a criterion.
- **No hardcoding** of dataset-specific behaviour. The pipeline must work from the business profile, rubric and policy, and from the evidence in the messages.
- **Secrets:** never commit API keys or other secrets; use environment variables. If an Anthropic API key is needed, ask for it through the credential tool for host api.anthropic.com. Never ask for it in chat.
- **No model identifiers** in commit messages, PR text or code comments, beyond what product configuration needs (e.g. the configured model name in a config file and the pricing table).
- **Branch and PR discipline:**
  - Develop on the branch this session is assigned, or on dedicated `claude/p3-*` feature branches from `main` in isolated worktrees.
  - Never use `claude/laughing-euler-5v7x4d`; it is the merged Phase 2 branch.
  - Make atomic commits and push regularly.
  - Open focused PRs against `main`.
  - Never bypass failing checks or merge unverified changes. Do not rewrite history.
  - Only `gh api` (REST) works for GitHub.
- **Commit trailer:**
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
- **Personal data:** keep the user's personal data out of commits and external requests.

## Owner's Phase 3 instructions (verbatim, sections 3 to 7 of the owner's prompt)

3. End-to-End Baseline Implementation

Implement the complete mandatory workflow according to the frozen contracts, approved architecture and engineering rulebook.

* Build a modular, model-agnostic framework with a unified LLM interface.
* Give a single primary LLM autonomy over reasoning, qualification, scoring, investigation and conversational decisions.
* Implement powerful, complementary tools with typed arguments, clear descriptions, usage examples and structured responses.
* Preserve iterative tool usage, evidence gathering and correction capabilities.
* Maintain a persistent evidence ledger across conversation turns.
* Implement Instagram-style and website-style ingestion, CRM persistence, identity resolution and deduplication.
* Implement clarification, scoring, personalised follow-ups, consultation booking and human handover.
* Enforce deterministic legality, state transitions, opt-out, idempotency, message limits and safety policies.
* Implement bounded retries, repair, recovery, error queues and auditability.
* Enforce native structured outputs wherever supported.
* Independently verify schemas, semantic constraints, cross-field consistency and evidence alignment.
* Accept legal agent decisions unchanged. Reject illegal decisions with precise violation reasons and allow correction.
* Follow construct-then-verify rather than premature fallback.

4. Baseline Evaluation

* Run the complete workflow against all 110 development cases using the frozen evaluator.
* Measure every mandatory assignment metric, including classification accuracy, Hot-lead recall, extraction accuracy, routing, reliability, latency, token consumption and cost.
* Preserve actual execution traces, model outputs, tool calls and failure cases.
* Investigate root causes and identify measurable opportunities for subsequent AutoResearch.
* Report actual results without hiding failures or weakening evaluation criteria.
* Establish the reproducible baseline for subsequent regression comparisons.
* Do not access or evaluate the protected holdout.

5. GitHub Engineering Workflow

* Follow the dependency-aware DAG.
* Use dedicated feature branches and isolated Git worktrees for independent tasks.
* Make meaningful atomic commits and push verified work regularly.
* Raise focused PRs with design rationale, actual test results, acceptance criteria and limitations.
* Independently review implementations, resolve findings and verify CI before requesting merge approval.
* Preserve traceability between DAG tasks, commits, PRs and evaluation results.
* Never bypass failing checks, commit secrets or merge unverified changes.

6. Constraints

* Prioritise mandatory end-to-end functionality over bonus features.
* Avoid unnecessary architectural complexity and redundant LLM calls.
* Do not hardcode dataset-specific behaviour.
* Do not modify the frozen evaluator during baseline development.
* Do not begin AutoResearch or extensive optimisation yet.
* Prioritise execution speed given the December 18 deadline.

7. Phase Deliverables

Present:

* Complete development history and interaction archive.
* Working end-to-end baseline and architecture implementation status.
* Full development evaluation results and cost report.
* Evidence-backed failure analysis and improvement opportunities.
* Independent review findings, test results and known limitations.
* GitHub PR links, commit hashes and CI status.
* Updated DAG progress and remaining blockers.

Stop for my approval before Phase 4: Parallel AutoResearch.

Maximum reasoning freedom. Strict action legality. Evidence-grounded decisions. Powerful tools. Evidence-driven optimisation.

## Archive
Keep `docs/logs/DEVELOPMENT_SUMMARY.md` and `docs/logs/archive/` up to date.

**First, complete the "Phase 2 finalisation" section.** Record:
- The owner's Phase 2 conditions were applied: commits febfa2f and 4b2e42c, the harness branch merge 74805db, and the verification record 2cea78e.
- CI's dev selftest caught the reference oracle still counting a hedged timeline. It was fixed in 4b2e42c, with a regression test.
- The release verification's two evaluator-mutation survivors were killed by new tests.
- PR #5 was merged as 932ff6c.
- PRs #2, #3 and #4 were closed as superseded.
- The release tag `eval-harness-v1.0.0` and its tag-protection ruleset are created by the owner, because cloud sessions cannot create tags, releases or rulesets.
- The holdout identity was handed to the owner. It is deleted from the Phase 2 container once the owner confirms receipt.

Ask the owner whether the tag and the deletion are done before stating them as done.

**Then add a "Phase 3" section** covering:
- this prompt, verbatim, in `docs/logs/archive/phase3/user_prompts.md`;
- your decisions;
- subagent prompts and summaries;
- experiments and actual results;
- failures and fixes;
- commits, PRs and CI.

Never fabricate missing records. Redact secrets and personal data.

Stop for the owner's approval before Phase 4 (Parallel AutoResearch).

## Evaluation entry points
See docs/03.
- `prewise-eval` subcommands: `run`, `report`, `compare`, `regress` and `selftest`. Read `src/prewise_eval/cli.py` for the exact commands.
- The reference pipeline protocol is in `src/prewise_contracts/driver.py`.
- Run `prewise-eval manifest check` and `python scripts/guards.py` before every PR.
```

Receipt time: the first record of this session's transcript (2026-12-17 16:26:07 UTC).
