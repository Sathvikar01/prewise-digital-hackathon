# Phase 6 and closure agent responses (verbatim)

Every text block the main agent wrote since 2026-12-18T05:43 UTC, in order. Tool calls and their outputs are not included (their effects are in git history and the run archives). Text written before a context compaction is included as recorded in the transcript.

## R1 · 2026-12-18T05:44:36.634Z

Environment works (package installed, CLI transport responds). Next: check how the archived red-team run was invoked, then write the new diagnostic cases.

## R2 · 2026-12-18T05:45:46.416Z

Writing the new diagnostic case builder now (generalisation set, ~32 cases), with money and dates resolved by the frozen parsers so labels can't drift from the contracts.

## R3 · 2026-12-18T05:48:45.392Z

Fixing a few labelling errors the frozen validator caught (scenario shape, a role-mailbox subtlety, a twin-pair edit), then re-validating.

## R4 · 2026-12-18T05:48:47.551Z

Now re-running the patch with the corrected identifiers.

## R5 · 2026-12-18T05:49:03.386Z

All 33 cases pass the frozen validator. Checking the compiled tiers against what I intended, then launching the live run.

## R6 · 2026-12-18T05:51:28.769Z

Identity-swap labels compile identical to dev for all 12 cases. Starting that run, and launching an independent label reviewer in parallel. The reviewer sees no model results.

## R7 · 2026-12-18T05:51:45.936Z

While those run, auditing the production prompt for dev-specific content (n-gram overlap with dev texts, plus dev names and companies appearing in the prompt).

## R8 · 2026-12-18T05:53:44.768Z

Writing executable offline tests for the diagnostic datasets while the identity-swap run finishes.

## R9 · 2026-12-18T05:54:04.515Z

Tests pass (9/9). Archiving the finished runs while the swap run completes.

## R10 · 2026-12-18T05:57:11.297Z

Now the development-summary update and the redacted execution archive.

## R11 · 2026-12-18T05:57:27.034Z

Now the development summary section and archive README row.

## R12 · 2026-12-18T05:59:55.659Z

Pipeline tests pass. Staging so guards and the leakage scan cover the new files, then generating the redacted session archive.

## R13 · 2026-12-18T06:01:00.210Z

Pushed. Opening the PR, then running an independent review of the diff and the report's claims against the archived results.

## R14 · 2026-12-18T06:02:01.705Z

Local frozen-evaluator tests pass. CI's `pipeline` job passed; the `test` job and the independent PR review are still running. I'll continue when the review comes back.

## R15 · 2026-12-18T06:07:32.501Z

The independent review found no blocking issues, and the freeze is confirmed. It did find 12 real overclaims or miscounts. Fixing them now: the invariance check (excludes base cases, compares against the base's prediction), the case counts, and several overstated claims.

## R16 · 2026-12-18T06:07:54.859Z

Now applying the corrections to the report, summary and README.

## R17 · 2026-12-18T06:08:42.688Z

Now the test-hygiene nits: write builder output to a temp copy rather than tracked files, and check identifiers are really gone.

## R18 · 2026-12-18T06:09:04.327Z

All 96 pipeline tests pass and the builder tests no longer touch tracked files. Refreshing the session archive to include the PR reviewer, then committing.

## R19 · 2026-12-18T06:09:17.322Z

Updating the PR description with the corrected numbers, then checking CI.

## R20 · 2026-12-18T06:24:39.088Z

The frozen agent does generalise beyond the 110 dev cases on tier and routing, with one tier-changing brittleness and somewhat weaker field extraction on new text. This is PR #8 (https://github.com/Sathvikar01/prewise-digital-hackathon/pull/8); CI passes on both jobs and the work took about 40 minutes.

The production freeze held: nothing in `src/` or `config/` differs from `9d0e94a` and the manifest check passes. The holdout was not opened, nothing was tuned, and no label was changed after the runs.

**What was tested.** I wrote 54 new synthetic cases and ran them on the frozen production setup, 2 repeats each, for $4.95 in total:
- **Generalisation set (33 cases):** situations not in dev, such as Malayalam and Urdu messages, euro budgets, exact rubric boundaries, mid-conversation reversals, decisions made by someone else, new injection styles, and lookalike sensitive messages.
- **Metamorphic set (21 cases):** two fresh leads rewritten under controlled changes. 10 changes should keep the decision; 9 move a scoring signal and should change it, or deliberately keep it.
- **Identity swap (12 dev cases):** every name, handle, email, phone and company replaced.

| | Dev final | Generalisation | Metamorphic | Identity swap |
|---|---|---|---|---|
| Accuracy / hot-lead recall | 99.2 % / 97.6 % | 100 % / 100 % | 95.2 % / 90 % | 100 % / 100 % |
| Field extraction | 99.2 % | **96.4 %** | 97.6 % | 100 % |
| Preferred route / forbidden route | 100 % / 0 % | 100 % / 0 % | 95.2 % / 4.8 % | 100 % / 0 % |

- **Decision-preserving changes:** 9 of 10 held. Reordering, renaming, typos, irrelevant context and three translations left the decision unchanged.
- **Signal changes:** 9 of 9 moved the decision as the rubric requires.
- **Identity swap:** 12 of 12 matched the archived dev results.
- **Consistency:** all 68 leads got the same tier and final status in both repeats. One field reading (D982's service type) flipped between repeats.
- **Latency and cost:** at or below the dev baseline, and there were no CLI failures.

**Negative findings:**
- **D942, the one regression.** Rewording "I own BrightSmile Dental" as "BrightSmile Dental is my practice" turned a hot lead into warm in both repeats, with 2 critical violations each time. The agent followed a Phase 4 prompt rule that was fitted to dev labels: "possession is not authority". The independent label reviewer rated this label ambiguous, so it isn't a plain reasoning error. But it shows the agent is brittle where those dev-derived reading rules meet how real leads write.
- **Field misreadings (15 over 2 repeats, none changed a tier).** Most are at convention boundaries: a city inside a business name, "We run X", company-name edges. Up to 3 look like genuine model errors. I classified these after seeing the outputs, and the blind reviewer had agreed with all those labels, so nothing was excluded from the metrics.
- **A dev person's name in production text.** D001's name ("Riya Kapadia") is the example in the `search_contacts` tool description.
- **Rubric doc vs policy file.** `docs/scoring_rubric.md` lists "personal crisis" as sensitive, but `config/policy.yaml` doesn't. The agent followed the policy file.

**Conclusion:** I found no sign that the agent memorised dev cases. There is mild overfitting to the dev labelling conventions. The main business risk is ownership stated only as a possessive ("my practice", "my clinic"). The agent did ask the decision-maker question in D942, which may recover an owner who replies, but that wasn't tested. These tests can't prove the absence of overfitting: the cases and labels share an author with the agent's model family, the samples are small, and the 50-case holdout remains the only independent test.

**Reviews:**
- **Blind label review:** it re-checked all 54 cases without seeing results and found 0 wrong labels and 10 ambiguous ones.
- **PR review:** it confirmed the freeze and every archived number, with no blocking issues, but found 12 should-fix items. The most important were the case count (54, not 66) and base cases counted in the invariance rate (9/10, not 11/12). All are corrected in a follow-up commit.

I fixed none of the findings because of the freeze; the report lists them as post-freeze recommendations. The development summary and the redacted session archive are updated, and the PR adds 9 offline tests.

Everything is in the repository; the full report is `docs/generalisation_and_overfitting.md`.

## R21 · 2026-12-18T10:38:57.299Z

CI is green on the PR head (`8fd931d`) and the tree is clean. Merging PR #8.

## R22 · 2026-12-18T10:39:02.803Z

Merged as `1034368`. Restarting the working branch from the new `main` for the closure documentation.

## R23 · 2026-12-18T10:39:32.895Z

Links are all valid. Now checking reproducibility offline: the deterministic demo replay, the frozen-harness self-test and the test suites. No model calls.

## R24 · 2026-12-18T10:39:39.086Z

The demo replay is identical apart from the transport label and output paths. Running the full frozen-harness checks in the background while I write the closure documentation.

## R25 · 2026-12-18T10:40:00.041Z

Now the evaluation report: a tier note in §1, a Phase 6 diagnostic subsection, validity, and cost.

## R26 · 2026-12-18T10:40:29.973Z

Checks so far are clean; the self-test and suites are still running. Now the development summary: title, record-availability rows and the closure section.

## R27 · 2026-12-18T10:41:15.624Z

Adding the closure prompt to the verbatim archive while the self-test finishes.

## R28 · 2026-12-18T10:49:46.249Z

Everything exited cleanly, but the dev self-test lists two mutants that dev does not exercise. Checking the exact output so the summary states it accurately.

## R29 · 2026-12-18T10:49:49.683Z

That is the known Phase 2 coverage note: dev never triggers M16 or M21, and the fixtures cover them. Correcting the self-test row to say exactly that, then committing and opening the closure PR.

