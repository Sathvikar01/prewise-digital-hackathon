# Phase 6 user prompt (verbatim)

Two user prompts were given in this session: P6-1 opened Phase 6 and P6-2 approved it and closed development. It is reproduced verbatim below; it contains no secrets or personal data. Harness context attached automatically to the message (account details) is not part of the prompt and is not archived.

## P6-1, 2026-12-18T05:43:50Z

````text
Phase 6: Generalisation and Overfitting Analysis

Independently assess whether the frozen production agent (9d0e94a, prompt v1.3) genuinely generalises beyond the 110 development cases.

Strictly follow the engineering rulebook. Treat this as an investigation, not another optimisation phase.

1. Generalisation Testing

Independently generate at least 30 new synthetic diagnostic cases covering:

* Previously unseen lead intentions and service combinations.
* Unfamiliar wording, slang and multilingual messages.
* Budget and timeline boundary conditions.
* Conflicting evidence and changing requirements across turns.
* Ambiguous purchasing authority and incomplete information.
* Cross-channel identity resolution and duplicate events.
* Novel prompt injections and sensitive situations.
* Multiple enquiries and complex booking interactions.

Prioritise situation types absent from the existing development and holdout datasets. Derive expected outcomes independently from frozen business policies and scoring contracts.

2. Overfitting Analysis

Investigate whether the agent relies on dataset-specific patterns rather than semantic reasoning.

Conduct controlled metamorphic tests:

* Paraphrase messages while preserving intent.
* Replace names, identifiers and contact details.
* Reorder semantically independent information.
* Change formatting, spelling and conversational style.
* Introduce irrelevant contextual information.
* Translate equivalent messages between supported languages.
* Modify individual scoring signals and verify appropriate decision changes.
* Examine production prompts for development-case-specific rules, examples and assumptions.

Distinguish transformations that should preserve decisions from those that legitimately change them.

3. Evaluation

* Use the frozen evaluator and production configuration.
* Measure classification accuracy, Hot-lead recall, extraction, routing, safety, consistency, latency and cost.
* Compare results against the final development baseline.
* Report invariance and counterfactual correctness separately.
* Investigate every regression and identify its root cause.
* Distinguish model reasoning failures, transport failures, evaluator limitations and ambiguous labels.
* Independently review the diagnostic labels and findings.

4. Constraints

* Do not access the protected holdout.
* Do not modify production code, prompts, thresholds or the frozen evaluator.
* Do not use diagnostic results for tuning.
* Limit concurrency to avoid previously observed CLI rate limiting.
* Minimise redundant experiments and unnecessary expenditure.
* Complete within 45 minutes.
* Never claim absence of overfitting solely from passing these tests.

5. Deliverables

* docs/generalisation_and_overfitting.md
* Diagnostic datasets, executable tests and actual evaluation results.
* Comparison tables, failure analysis and residual limitations.
* Evidence-backed conclusion on generalisation and potential overfitting.
* Updated development summary and redacted execution archive.
* Focused GitHub PR with independent review and passing CI.

Preserve the production freeze. Report findings honestly, including negative results. Complete autonomously without waiting for approval.
````

## P6-2, 2026-12-18T10:38:47Z

````text
Generalisation Analysis Approval and Final Closure

Approve the generalisation and overfitting analysis in PR #8.

* Verify CI and merge PR #8.
* Preserve the frozen production implementation, prompts, configuration and evaluation harness.
* Retain every negative finding, ambiguous label and documented limitation.
* Do not initiate further optimisation or modify production behaviour.
* Ensure the README, evaluation report and development summary accurately reflect the final generalisation, metamorphic, identity-swap and red-team results.
* Explicitly distinguish development performance, diagnostic generalisation performance and protected holdout performance.
* Do not claim the absence of overfitting.
* Verify all mandatory assignment deliverables, repository accessibility, documentation links and reproducibility.
* Update the complete development history, including all prompts, agent responses, reviews, experiments and decisions.
* Report final commit hashes, CI status, total measured expenditure and remaining human-only submission actions.

Complete autonomously. Do not access the protected holdout or initiate additional experiments.

Preserve evaluation integrity and conclude development.
````
