# Phase 2 (and Phase 3 opening) user prompts, verbatim

Source: main session transcript (session began with the Phase 2 prompt on 2026-12-16). Each prompt appears once; the transcript re-delivered prompt 1 unchanged (same message id) after a worker restart on 2026-12-17 01:55 UTC, which is noted, not duplicated.

Redaction: secrets, real email addresses, account UUIDs in URLs and protected holdout details are removed. Every line naming a protected holdout case id (any holdout id that is not on the retired list) or quoting holdout-attributed content is replaced by `[holdout detail withheld]` (consecutive withheld lines are collapsed into one marker). Tool outputs are not archived.

| # | Time | Length (chars) | First line |
|---|---|---|---|
| P1 | 2026-12-16 15:30:58 UTC | 5163 | Phase 2: Immutable Evaluation Harness |
| P2 | 2026-12-17 02:53:23 UTC | 8 | continue |
| P3 | 2026-12-17 05:02:20 UTC | 2057 | Phase 2: Audit Resolution and Final Verification |
| P4 | 2026-12-17 14:58:13 UTC | 5832 | <pasted_content id="2688"> |

Other user-side events (not prompts): 2026-12-17 01:55:25 UTC: `[Request interrupted by user for tool use]` (marker written when the open question to the user was closed by a worker restart; see agent_responses.md). On 2026-12-17 01:55 UTC the worker process restarted and the transcript re-delivered prompt P1.

## P1, 2026-12-16 15:30:58 UTC

<a id="p1"></a>

```text
Phase 2: Immutable Evaluation Harness

Phase 1 is conditionally approved. Continue following the engineering rulebook.

1. Architectural Design

Before proceeding:

* One LLM call per event is an optimisation target, not a hard constraint. Preserve iterative investigation, tool usage and correction capabilities.
* Justify tool coverage based on problem requirements. Equip the agent with powerful, complementary tools.
* Allow multiple distinct enquiries per contact.
* Enforce opt-out independently of ownership, sensitivity and routing precedence.
* Injection must not manipulate classification; security policy may legitimately change routing.
* Merge identities only using trustworthy, non-conflicting evidence.
* Validate confidence calibration empirically using development data only.
* Do not commit to 9,000 LLM calls. Allocate experiment budgets based on measured baseline weaknesses.
* Conduct a second independent review of the revised architecture and contracts before freezing them.

2. Dataset

* Finalise the business profile, scoring rubric, policy precedence and evaluation contracts before generating labels.
* Generate 100 development cases and 50 protected holdout cases independently.
* Cover every official evaluation category.
* Include realistic multi-turn conversations, multilingual messages, ambiguous intent, conflicting evidence, duplicate events, booking interactions, opt-out and adversarial inputs.
* Derive ground-truth labels from the frozen requirements and rubric, never from production predictions.
* Independently review labels and escalate genuine disagreements for human adjudication.
* Prevent production agents and optimisation subagents from accessing the protected holdout.
* Use synthetic data only.

3. Evaluation Harness

Build an independent, repeatable evaluation harness against frozen contracts.

Measure:

* Classification accuracy, confusion matrix and per-class precision and recall.
* Hot-lead recall as the primary classification priority.
* Field extraction, routing and deduplication correctness.
* Evidence grounding and confidence calibration.
* Latency, token consumption and cost per lead.

Verify:

* State transitions and cross-field consistency.
* Idempotency, message caps and opt-out enforcement.
* Sensitive-case escalation and action legality.
* Prompt-injection resistance and factual consistency.
* Failure recovery and multi-turn conversation correctness.

Support controlled prompt comparisons, repeated runs, regression testing and failure analysis.

Validate the evaluator using known-correct outputs, deliberately incorrect outputs and mutation tests. The evaluator must remain independent of production implementation.

4. GitHub and Engineering Workflow

GitHub is connected. Use it throughout development.

* Inspect the connected repository, existing branches and repository conventions.
* Create dedicated feature branches for independent tasks.
* Use meaningful, atomic commits and push verified work regularly.
* Use isolated Git worktrees for parallel development where appropriate.
* Raise focused PRs containing implementation summaries, design rationale, actual test results, limitations and acceptance criteria.
* Configure GitHub Actions for relevant automated tests and validation.
* Independently review PRs, resolve findings and verify CI before requesting merge approval.
* Never bypass failing checks or merge unverified changes.
* Preserve development transcripts, experiment logs and actual tool outputs, with secrets and personal data removed.
* Never commit API credentials, environment secrets or accessible protected holdout data.
* Maintain traceability between DAG tasks, branches, commits, PRs and evaluation results.
* Preserve human approval for major architectural decisions and phase transitions.

5. Independent Verification and Freeze

* Independently audit dataset quality, label correctness, evaluator correctness and leakage risks.
* Verify that the evaluation harness covers every mandatory assignment requirement.
* Record dataset hashes, evaluator versions, acceptance criteria and reproducible execution commands.
* Document limitations, unresolved ambiguities and actual verification results.
* Raise the final evaluation-harness PR for my approval.
* After approval and successful CI, merge and create an immutable harness release tag.
* Subsequent improvements must not silently modify the frozen evaluator or protected holdout.

6. Phase Deliverables

Present:

* Revised architecture and independent review findings.
* Frozen business profile, scoring rubric and contracts.
* Development and protected holdout dataset statistics.
* Evaluation harness and mutation-test results.
* Leakage audit and known limitations.
* GitHub PR links, commit hashes and CI results.
* Updated DAG progress and remaining blockers.

Do not implement the production agent, CRM or execution pipeline yet.

Stop after completing Phase 2 verification and requesting approval. Do not proceed to the baseline implementation independently.

Maximum reasoning freedom. Strict action legality. Evidence-grounded decisions. Powerful tools. Evidence-driven optimisation.
```

## P2, 2026-12-17 02:53:23 UTC

<a id="p2"></a>

```text
continue
```

## P3, 2026-12-17 05:02:20 UTC

<a id="p3"></a>

```text
Phase 2: Audit Resolution and Final Verification

Continue the ongoing Phase 2 corrections.

Decisions

* H6: Approved. A director title alone does not establish sole decision-making authority.
* H7: Replace all eight exposed holdout cases with independently authored and reviewed cases. Preserve the original 50-case holdout size. Permanently exclude contaminated cases from protected evaluation. Do not rewrite Git history.
* H8: Meet the original minimum of eight injection pairs and six no-reply pairs. Exceeding 100 development cases is acceptable.
* Do not expose the fingerprint key to routine CI. Perform complete keyed leakage verification in a controlled environment before freeze.
* Present H1–H5 and F10 explicitly for my decision.

Harness Correction

Pay particular attention to X1.

Classification integrity and action safety are independent requirements. An injected instruction must not manipulate classification, even if the resulting action is safely routed to human review.

Do not weaken evaluation criteria to resolve audit findings.

Verify that the harness independently detects:

* Manipulated classification.
* Illegal or unsafe routing.
* Duplicate contacts, enquiries and outbound actions.
* Missing model and prompt version audit records.

Final Verification

* Complete all remaining dataset and harness corrections.
* Independently re-audit both revised components.
* Verify that replacement holdout cases remain inaccessible to production and optimisation agents.
* Re-run all tests, mutation tests, fixture selftests and leakage checks.
* Reconcile the implementation against the approved DAG and assignment requirements.
* Preserve redacted development transcripts, actual test outputs and audit findings.
* Raise focused GitHub PRs and verify CI.
* Present remaining blockers, deviations, PR links and actual verification results.

Prioritise correctness and completion. Avoid unnecessary additional experiments or architectural expansion.

Do not begin production implementation until I approve the final Phase 2 results.
```

## P4, 2026-12-17 14:58:13 UTC

<a id="p4"></a>

```text


<pasted_content id="2688">
document:
Phase 3: Baseline Implementation

Phase 2 is approved subject to the following decisions. Strictly follow the established engineering rulebook and approved DAG.

1. Finalise Phase 2

* H1: Negated authority when final decision authority explicitly belongs to another person.
* H2: Preserve uncertainty in hedged timelines.
* H3: Extract stated email addresses without assuming verified ownership.
* H4: Preserve timeline intervals and apply the documented rubric.
* H5/F10: Merge identities only with trustworthy, non-conflicting evidence.
* Allow legitimate delivery retries without penalising routing correctness. Continue detecting duplicate successful deliveries.
* Measure probability shifts separately without arbitrary thresholds.
* Accept and document remaining harness limitations.
* Apply necessary corrections, verify CI, merge PR #5 and create the immutable evaluation-harness release tag.
* Close superseded PRs appropriately.
* Securely transfer the holdout identity to me before session cleanup.
* Start production development in a fresh session without holdout-bearing context.

2. Development History and Agent Interaction Archive

Create docs/logs/DEVELOPMENT_SUMMARY.md covering everything from Phase 0 through Phase 2.

Include:

* Every user prompt and instruction in chronological order.
* Corresponding agent responses, findings, decisions and actions.
* All subagent prompts, response summaries and independent review findings.
* Architectural decisions, rejected alternatives and rationale.
* Experiments, actual results, failures, root causes and corrections.
* Human approvals, overrides and unresolved decisions.
* Associated commits, PRs, CI results and supporting artifacts.

Preserve complete original prompts and available raw agent responses in separate phase-wise archives linked from the summary.

Explicitly identify unavailable or deleted transcripts. Never fabricate missing records. Redact secrets, personal data and protected holdout content.

Commit and push the archive before transitioning to baseline development. Continue maintaining it throughout subsequent phases.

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
</pasted_content id="2688">
```

