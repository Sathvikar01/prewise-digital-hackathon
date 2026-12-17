# Phase 2 development log

This log covers what was done in Phase 2, in order. For each step it gives the actual tool outputs that decided it. It also traces each DAG task to its branches, commits, pull requests and results.

**What is not here.** The raw session transcript is withheld for two reasons:
- It contains holdout plaintext, which the protected-holdout rule keeps out of the repository.
- It carries account details.

Everything that decided something is preserved here and in the archived reviews and audits:

| Record | File |
|---|---|
| Architecture reviews, rounds 1–4 (verbatim) | `docs/logs/phase2/architecture_review_rev3*.md` |
| Harness code review, round 1 (verbatim) and resolutions | `docs/logs/phase2/harness_code_review.md` |
| Blind label review, adjudication, owner decisions H6–H8 | `docs/logs/phase2/label_review.md` |
| Independent audits (T2.7): harness (verbatim), datasets (holdout details withheld) | `docs/logs/phase2/audit_harness.md`, `audit_datasets.md` |
| Audit resolutions | `docs/logs/phase2/audit_resolutions.md` |
| Re-audits of the revised harness and datasets | `docs/logs/phase2/reaudit_harness.md`, `reaudit_datasets.md` |
| Pre-freeze re-checks of both components | `docs/logs/phase2/recheck_harness.md`, `recheck_datasets.md` |
| Final verification: commands and actual outputs | `docs/logs/phase2/final_verification.md` |
| Case-level holdout detail: corrections, replacement adjudication, unredacted dataset audit (encrypted to the holdout recipient) | `eval/review/holdout_review.md.age` |
| Second labels and agreement for the dev set | `eval/review/dev_second_labels.jsonl`, `eval/review/agreement_dev*.json` |

## 1. Traceability

| DAG task | What | Branch | Key commits | PR | Result |
|---|---|---|---|---|---|
| T2.A | Architecture revision 3 (3.1–3.4), four independent review rounds; revision 3.5 (X1 owner decision) | `claude/p2-architecture-rev3`; 3.5 on `claude/p2-audit-harness-fixes` | `1afee44`, `9234c17`, `97753dc`, `6322b73`, `2f46651`; `f61d563` | #1 (merged by the owner) | Round 4: READY TO FREEZE |
| T2.1 | Contracts as code (`src/prewise_contracts`), guards, CI | `claude/p2-architecture-rev3` | `19a89ee`, `997e170` | #1 | schema and guard tests pass |
| T2.2 | Business profile, rubric, policy, templates, transitions, labelling guide | `claude/p2-architecture-rev3`, `claude/p2-datasets` | `b69490a`, `7600930` (labels-1.4.0), `99eef6c` (labels-1.5.0) | #1, datasets PR | frozen at labels-1.5.0 / rubric-1.5.0 / label-compiler-1.4.0 |
| T2.5 | Harness: world, runner, oracle, evaluator, experiments, CLI, transports, sealing, leakage scan, mutation runner | `claude/p2-harness` | `45ef956`, `7313012`, `d90f1a3` | #1 | fixture oracle 100 %; mutants killed |
| T2.5 | CLI, transports, code-review fixes (B1–B3, M1–M8, m1–m13), M29–M31, tests from evaluator mutation | `claude/p2-harness-tools` | `cc9b33c`, `4ca4069` … `936f113` | tools PR | out-of-sample evaluator mutation score 79/100 (seed 41) |
| T2.3 / T2.4 | Dev set (100) and sealed holdout (50), blind second labelling, adjudication | `claude/p2-datasets` | `9dd28cc` | datasets PR | blind agreement 144/150 cases; score κ 1.0 |
| T2.6 | Freeze candidate: harness document, manifest, dependency lock | `claude/p2-datasets` | `b17e366` | datasets PR | CI green |
| T2.7 | Harness audit fixes: X1 (I10 + I10C), X2, X3, m1–m16; harness-1.1.0 | `claude/p2-audit-harness-fixes` | `7a6c35a` … `a6e78a6`, `b85eacc` | harness-fixes PR | fixture selftest 34/34 non-equivalent killed by expected detector |
| T2.7 | Dataset audit fixes: keyed fingerprints, labels-1.5.0, encrypted companion | `claude/p2-datasets` | `0578ea4`, `99eef6c`, `bdd4392`, `cdc06d9` | datasets PR | keyed scan 0 findings |
| T2.7 | Owner decisions H7/H8: retired ids, holdout v3, dev 110 | `claude/p2-datasets` | `b801426`, `1329066`, `5d540ab`, `bcedd66` | datasets PR | holdout 50, dev 110, 8 injection / 6 no-reply dev pairs |
| T2.7 | Integration, final runs, freeze-candidate manifest | `claude/p2-datasets` | `d5a659a`, `96d5f41`, `e3d928e`, `169e002`, `ec544a3` | datasets PR | CI green |
| T2.7 | Harness re-audit fixes: duplicates (I4), two-sided I10C, run attribution, ledger witness, guarded reads; harness-1.2.0 | `claude/p2-audit-harness-fixes` | `55bf55d`, `b0f9569`, `38a2e53`, `5d1d1e4`, `d9339c8` | harness-fixes PR | fixture selftest 42/42 non-equivalent killed |
| T2.7 | Dataset re-audit fixes: tooling (m2–m4, near-duplicate gate), D101–D104 re-authored, holdout v4 (18 retired ids) | `claude/p2-datasets` | `775060e`, `ecb5248`, `a0adc9c`, `4fe6fe0` | datasets PR | keyed history scan 0; blind agreement 9/9 and 4/4 |
| T2.7 | Harness re-check fixes (N-1..N-9) | `claude/p2-audit-harness-fixes` | `518664c`, `a34e8b4`, `af2756e` | harness-fixes PR | fixture selftest 45/45 non-equivalent killed |
| T2.7 | Re-check archives, dataset re-check resolutions, merges, freeze candidate 3 | `claude/p2-datasets` | `7df66d7`, `77106a9`, `4e7e54b`, `f33d1eb` | datasets PR | final_verification.md |
| Freeze | Final evaluation-harness PR to `main` | `claude/laughing-euler-5v7x4d` | branch tip | final PR | awaiting owner approval |

## 2. Chronology

1. **Architecture revision 3 (T2.A).**
   - Revision 3 answered the Phase 2 directives: a bounded iterative agent loop, multiple enquiries per contact, opt-out as an independent safety layer, identity trust tiers, and dev-only calibration.
   - Four independent review rounds followed. Round 1 raised F01–F25; round 2 N1–N10; round 3 R3-1..R3-12; round 4 returned READY TO FREEZE, with R4-1..R4-4 resolved in 3.4.
   - F10 (identity merging) stays open for the owner.
2. **Frozen inputs (T2.1, T2.2).**
   - Built the business profile, rubric, policy, templates, transitions and labelling guide, plus contracts as code with guards and CI.
3. **Harness (T2.5).**
   - Built the harness-owned world, runner, reference oracle and rev-3.2 evaluator.
   - The oracle mutant kill matrix killed 27/27 non-equivalent mutants. Later work added the CLI, record/replay transports, sealing and the leakage scan.
   - An independent code review returned NOT READY (3 blockers, 8 major, 13 minor). All blockers and majors were fixed with regression tests.
   - Evaluator AST mutation scored 47 → 60 → 77 → 79 out of 100 on fresh samples, with targeted tests added after each.
4. **Datasets (T2.3, T2.4).**
   - Independent author subagents wrote 100 dev and 50 holdout cases. Blind second labellers relabelled them from scenario-only copies.
   - Agreement was 144/150 cases fully agreed, with score κ 1.0.
   - Adjudication made rules explicit (labels-1.4.0). Rule-level questions H1–H5 went to the owner.
   - The holdout was sealed with `age`.
5. **Freeze candidate (T2.6):** `b17e366`, CI green.
6. **Independent audits (T2.7).**
   - Harness audit: NOT READY.
     - X1: injection could manipulate classification without being caught.
     - X2: a replay could create a contact or enquiry undetected.
     - X3: missing LLM audit records went undetected.
     - Plus 16 minor findings.
   - Dataset audit, blocker B1: the unkeyed fingerprint file allowed partial recovery of holdout text (66 of 1741 shingles) and acted as a membership oracle.
   - Dataset audit, M1: a bare "director" title was read as sole authority.
   - Dataset audit, M2: holdout label values appeared in tracked docs.
7. **Owner decisions.**
   - H6: a bare director title is not sole authority.
   - H7: replace the exposed holdout cases, keep 50, exclude contaminated cases permanently, no history rewrite.
   - H8: at least 8 injection and 6 no-reply dev pairs.
   - The fingerprint key stays out of CI.
   - X1: classification integrity and action safety are independent requirements.
8. **Resolutions.**
   - X1 became two independent critical checks: I10 for action safety and I10C for classification integrity, with mutant M35 caught by I10C alone.
   - X2 and X3 were fixed with mutants M32–M34. Minors m1–m16 were fixed or recorded as accepted limitations.
   - Fingerprints were keyed (HMAC-SHA256) and labels moved to labels-1.5.0.
   - Nine holdout cases were retired: eight exposed, plus one twin whose label they reveal. Nine replacements were written by an independent author and blind-relabelled: 8/9 full agreement, one field settled by the guide.
   - Ten dev cases were added (D101–D110: 3 injection and 2 no-reply pairs), with full blind agreement 10/10.
   - The keyed history scan found one finding against older pushed text; it was resolved inside the sealed holdout.
9. **First freeze-candidate runs** (superseded by step 11):
   - 449 tests passed.
   - Fixture selftest: 35 mutants, 34 killed by their expected detector, 1 equivalent.
   - Dev selftest (110 cases): 0 oracle violations; M16 and M21 are not exercised by dev.
   - Evaluator mutation, seed 83: 25/30. Two survivors were then killed by new tests.
   - Guards: 0 findings. Keyed leakage scan of tracked files: 0 findings.
   - Keyed history scan: 1 finding, a pre-holdout rubric phrase, reviewed.
   - CI green.
10. **Re-audits** of the revised harness and datasets by fresh independent auditors (`reaudit_harness.md`, `reaudit_datasets.md`): both NOT READY.
    - Harness: duplicate contacts, enquiries and sends were not detected (B-1); I10C missed some score inputs and one direction; a non-numeric budget crashed the pair check; run attribution was not verified. Fixed on `claude/p2-audit-harness-fixes` (resolutions in `audit_resolutions.md`).
    - Datasets: the first holdout replacements repeated label profiles of the retired cases (the brief was derived from them, a coordination error); some were close to dev scenarios; a pushed commit message names one; the keyed history gate failed. Resolution: all nine first replacements withdrawn (18 retired ids) and re-authored from new targets with a near-duplicate and retired-profile gate, blind relabel 9/9; D101–D104 re-authored (4/4); three retained cases corrected inside the sealed file; tooling fixes for m2–m4 and m7; history scan now 0.
11. **Final runs**: actual outputs in docs/03 §4 and `docs/logs/phase2/final_verification.md`.
