# Development summary: Phase 0 to Phase 6 (development concluded)

This is the narrative record of the project from Phase 0 through Phase 6 and the final closure, in chronological order. Every statement comes from a primary record:
- the verbatim archives in [`docs/logs/archive/`](archive/README.md);
- the committed Phase 2 logs in [`docs/logs/phase2/`](phase2/);
- the design documents `docs/00` to `docs/03`;
- git history and the GitHub API (pull requests and check runs).

Where a record does not exist, this document says so. Times are UTC.

**How to read it.** Each owner prompt gets a short quote and a link to its full text in [archive/phase2/user_prompts.md](archive/phase2/user_prompts.md). The agent's own words are in [archive/phase2/agent_responses.md](archive/phase2/agent_responses.md). Subagents are numbered S1 to S30. Their full prompts and final reports are in [archive/phase2/subagents.md](archive/phase2/subagents.md).

**Redaction.** Protected holdout content, secrets and personal data are withheld, as set out in [archive/README.md](archive/README.md). Holdout cases are named here only if they are retired: H005, H010, H016, H022, H028, H035, H040, H041, H044 and H051 to H059.

---

## Record availability

| Phase | User prompts | Agent responses | Subagent records | Repository records |
|---|---|---|---|---|
| 0 | **Unavailable** (earlier session) | **Unavailable** | **Unavailable** | `docs/00_problem_analysis.md`, `docs/source/assignment_brief.md`, commit `9b166d3` |
| 1 | **Unavailable** (earlier session). The only outcome on record is "Phase 1 is conditionally approved" (Phase 2 prompt) | **Unavailable** | **Unavailable**; the review of revision 1 is summarised in docs/01 §9 | `docs/01_architecture_and_dag.md`, commit `9b166d3` |
| 2 | 4 prompts, verbatim (P1 to P4) | 318 text entries, verbatim | 30 launches and 8 follow-ups, verbatim; 11 subagent transcripts deleted (holdout content), all of their final reports preserved | `docs/02`, `docs/03`, `docs/logs/phase2/*`, 101 commits after `9b166d3`, PRs #1 to #5 |
| 3 | Verbatim, in [archive/phase3/user_prompts.md](archive/phase3/user_prompts.md) (relayed by the Phase 2 orchestrator session) | Not archived separately; the outcomes are in git and in the Phase 3 section below | 1 subagent (independent code review), in [archive/phase3/subagents.md](archive/phase3/subagents.md) | PR #6, `docs/04_phase3_baseline.md` |
| 4–5 | 1 prompt, verbatim (P5-1), in [archive/phase4/user_prompts.md](archive/phase4/user_prompts.md) | Verbatim, in [archive/phase4/agent_responses.md](archive/phase4/agent_responses.md) | 4 research-track subagents, verbatim, in [archive/phase4/subagents.md](archive/phase4/subagents.md) | PR #7, `docs/logs/phase4/*`, `docs/eval/archive/*` |
| 6 and closure | 2 prompts, verbatim (P6-1, P6-2), in [archive/phase6/user_prompts.md](archive/phase6/user_prompts.md) | Verbatim, in [archive/phase6/agent_responses.md](archive/phase6/agent_responses.md) | 2 reviewers (blind label review, PR review), verbatim, in [archive/phase6/subagents.md](archive/phase6/subagents.md) | PRs #8 and #9, `docs/logs/phase6/*`, `docs/eval/archive/p6-*` |

---

## Phase 0: problem analysis

**Prompt:** unavailable. **Agent responses:** unavailable. **Record:** `docs/00_problem_analysis.md`, committed in `9b166d3` on 2026-12-16 15:21, together with `docs/source/assignment_brief.md` (the assignment brief extracted from the uploaded .docx).

The document's status line is "DRAFT, awaiting review", and it makes no architecture or implementation choice. It records:
- **The business problem** (§1): the three failures named in the brief (slow, inconsistent, lost hot leads), and the cost ordering that should drive thresholds: one wrong automated message, then a missed hot lead, then over-escalation.
- **A requirements inventory** with ids (M-F*, M-R*, M-G*, M-E*, D1 to D8). These ids are used in every later document.
- **The scoring-rubric analysis, ambiguities and policy conflicts** C1 to C17, the autonomy-versus-enforcement split, evaluation design considerations (small-sample statistics, leakage and circularity), and an edge-case seed list.
- **Twelve questions for the owner** (§11): deadline, business profile, scoring authority, missing information against hot recall, real or simulated services, providers and budget, dataset and holdout size and ownership, process scope, bonus targets, reply language, review interface, repository and video.

The owner's answers are not recorded. Some of them appear indirectly as "your review notes" in docs/01 (next section).

## Phase 1: architecture and DAG

**Prompt:** unavailable. **Agent responses:** unavailable. **Record:** `docs/01_architecture_and_dag.md` ("PROPOSED (revision 2), awaiting approval"), same commit `9b166d3`.

- **Owner direction, as recorded in docs/01 §0.** The table there lists the owner's Phase 0 review notes and their design consequences:
  - LLM autonomy over scoring and semantic decisions;
  - verification of explicit constraints only;
  - missing information kept distinct from negative evidence;
  - classification, confidence and eligibility kept separate;
  - deterministic verification;
  - complete synthetic traces with PII masking;
  - contact identity kept separate from enquiries.
- **Architecture decisions.**
  - A single Lead Agent is the semantic authority, with read-only tools and code-enforced gates, policy and state machine.
  - Outbound text is template-only.
  - There is an evidence ledger and layered prompt-injection defence.
  - It also defines contracts, the DAG with global invariants, and the time and cost allocation.
- **Rejected alternatives (docs/01 §1.4), each with its reason:**
  - several agents (three times the calls);
  - LangGraph, n8n or CrewAI (they hide the control flow);
  - a code-computed score (replaces agent reasoning; ruled out by the owner);
  - an LLM judge (costly and non-deterministic);
  - free-generated outbound text (cannot be checked);
  - verbatim-quote evidence (brittle on typos, Hinglish and emoji);
  - LLM-simulated leads (not reproducible);
  - SQLite for tests and Supabase for the demo (dialect drift);
  - a fallback model (failure goes to the human queue instead).
- **Independent review of revision 1 (docs/01 §9).** A separate reviewer found six areas with missing or contradictory answers. All were accepted and fixed in revision 2, and a few items were kept despite its doubts, with reasons. The reviewer's prompt and raw report are unavailable.
- **Outcome.** The Phase 2 prompt opens with "Phase 1 is conditionally approved." The conditions are not recorded separately. The Phase 2 prompt's section 1 directives read as the owner's amendments, and docs/02 §1 treats them that way.

---

## Phase 2: immutable evaluation harness

Phase 2 ran in one session from 2026-12-16 15:30 to 2026-12-17 08:36, when the approval request was made, and continued with the owner's Phase 3 prompt at 14:58.

### Owner prompts in Phase 2

| # | Time | Prompt (short quote) | Full text |
|---|---|---|---|
| P1 | 2026-12-16 15:30 | "Phase 2: Immutable Evaluation Harness. Phase 1 is conditionally approved. … Stop after completing Phase 2 verification and requesting approval." Nine architecture directives, dataset rules (100 dev, 50 protected holdout), harness measures and checks, GitHub workflow rules, independent verification and freeze | [P1](archive/phase2/user_prompts.md#p1) |
| P2 | 2026-12-17 02:53 | "continue" | [P2](archive/phase2/user_prompts.md#p2) |
| P3 | 2026-12-17 05:02 | "Phase 2: Audit Resolution and Final Verification." Decisions H6, H7 and H8, fingerprint key not in CI, X1 ruling ("Classification integrity and action safety are independent requirements"), re-audit both components, "Present H1–H5 and F10 explicitly for my decision" | [P3](archive/phase2/user_prompts.md#p3) |
| P4 | 2026-12-17 14:58 | "Phase 3: Baseline Implementation. Phase 2 is approved subject to the following decisions." Decides H1 to H5 and F10, delivery retries, probability shifts and limitations; asks to merge PR #5, tag the release, transfer the holdout identity, write this archive, then build the baseline | [P4](archive/phase2/user_prompts.md#p4) |

Two other user-side events are on record:
- **2026-12-16 17:08.** The agent asked the owner about F10 with the question tool. The request was never answered: it was still open when the session's worker process restarted at 2026-12-17 01:55, and it was closed. The transcript then shows the marker "[Request interrupted by user for tool use]" and re-delivers P1 unchanged (same message id). The transcript itself states that the closed request was not a user refusal.
- **2026-12-17 05:01.** PR #1 was merged from the owner's account, one minute before P3. The GitHub API records this; the agent reported it as a deviation in its approval request.

### Step 1. Architecture revision 3 and four independent review rounds (T2.A, T2.1, T2.2), 2026-12-16 15:30 to 17:01

**What the agent did.** It created task entries for the DAG items, then wrote:
- architecture revision 3 (`docs/02_architecture_rev3.md`);
- contracts as code (`src/prewise_contracts`) with guards and CI;
- the fictional business profile, rubric, policy, templates, transitions and labelling guide.

Commits: `1afee44`, `b69490a` and `19a89ee`, all at 15:45.

**Decisions and rejected alternatives.** docs/02 §1 sets each of the nine P1 directives against the revision-2 position it replaces:

| Directive | Rejected (revision 2) | Adopted |
|---|---|---|
| 1 | One LLM call per event | A bounded iterative agent loop (8 turns, 12 tool calls, 2 corrections, 90 s, 60k tokens per event); calls are measured, not capped |
| 2 | Two read tools plus submit | Eight tools, each mapped to a requirement |
| 3 | One open enquiry per contact | Any number of enquiries per contact |
| 4 | Opt-out as a gate | A contact- and address-level send prohibition, rechecked at apply, dispatch and channel |
| 5 | (same intent, I10) | Favourability as a hard invariant. Rev 3.5 adds I10C: classification change under injection is itself a hard invariant |
| 6 | Auto-merge on any exact identifier | Trust tiers; auto-merge only on a qualifying shared identifier with no conflict |
| 7 | (track 4B) | Fixed calibration protocol on dev only |
| 8 | About 30 full-run equivalents | A staged budget from a measured baseline, with a spend guard |
| 9 | One review | Repeated independent review rounds |

**Subagent S1, the independent architecture reviewer** (one subagent, resumed three times with SendMessage):

| Round | Sent | Verdict (from the report) | Resolution |
|---|---|---|---|
| 1 | 15:45 | NOT READY TO FREEZE: 5 blockers, 15 major, 5 minor (F01 to F25) | Rev 3.1, `9234c17` |
| 2 | 16:15 | NOT READY TO FREEZE: 2 new blockers (N1, N2), 8 more issues; some round-1 items only partly resolved | Rev 3.2, `97753dc` |
| 3 | 16:37 | NOT READY: no blockers, 3 major, 9 minor (R3-1 to R3-12) | Rev 3.3, `6322b73` |
| 4 | 16:57 | READY TO FREEZE, with 4 minor findings (R4-1 to R4-4) | Rev 3.4, `2f46651` (R4-2 to R4-4); R4-1, a runtime network guard, done in the harness (`7313012`) |

The reports are archived verbatim in `docs/logs/phase2/architecture_review_rev3*.md` and in the S1 entries of the subagent archive. F10 (identity merging) stayed open for the owner.

### Step 2. Harness core (T2.5), 2026-12-16 16:47 to 17:08

- **Commits.** `45ef956` added the harness-owned world, runner, reference oracle and evaluator. `7313012` added the experiment runner, report, runtime egress guard, replay and injection fixtures. `d90f1a3` added the oracle mutant kill matrix.
- **Actual results** (agent responses at 17:07 and 17:08): all 27 non-equivalent mutants killed (M20 is equivalent by construction and documented as such); 191 tests pass.
- **Failure found and fixed:** a replayed event's "duplicate" result had been overwriting the original event's outcome. The new replay fixture exposed this evaluator bug (status report at 02:06 on 2026-12-17).

At 17:08 the agent asked the F10 question (see above). The session then stopped until the worker restart at 2026-12-17 01:55.

### Step 3. Harness tools, datasets and blind relabelling (T2.3, T2.4, T2.5), 2026-12-17 01:55 to 02:30

**Main agent.**
- It built the record/replay transports, harness CLI, holdout sealing and leakage scan, evaluator AST-mutation runner, agreement tooling and CI (`cc9b33c`, `565048f`, `d4448ca`).
- It found that `.gitignore` would have ignored the holdout fingerprint file and fixed it.
- On F10, after the restart, it proceeded with the current rule (no auto-merge, a merge suggestion for a human) and moved the decision into the final approval (status report at 02:06).

**Subagents (all launched with background execution):**

| Id | Task | Outcome (from its report) |
|---|---|---|
| S2, S3, S4, S5 | Author dev cases parts A to D (25 each) | Validated cases; uncertain labels and guide ambiguities listed |
| S6, S7 | Author protected holdout parts H1 and H2 (25 each), with no access to dev | `validate-data: 25 cases, 0 problems, 0 warnings` each; guide ambiguities listed |
| S8 | Independent review of evaluator code (`claude/p2-harness-tools` at `d4448ca`) | NOT READY: 3 blockers, 8 major, 13 minor. Archived in `docs/logs/phase2/harness_code_review.md` |
| S9, S10 | Blind second labelling of holdout parts A and B (labels stripped) | 25 cases each validated. S10 reports that it wrote a temporary readable dump of its scenarios by mistake, then moved and deleted it |
| S11 to S14 | Blind second labelling of dev parts A to D | Validated |

**Results and decisions.**
- Blind agreement: 144 of 150 cases fully agreed, score κ 1.0. The agent's evaluator-level figures were dev 96/100 and holdout 48/50.
- Adjudication made the rules explicit: labels-1.4.0, rubric-1.4.0, label-compiler-1.3.0 (`7600930`). Rule-level questions H1 to H5 were escalated to the owner (`docs/logs/phase2/label_review.md` §5).
- The leakage scan found 8 shared 8-word stock phrases between dev and holdout. The dev side was paraphrased (L1), and the holdout was left unchanged.
- The dataset commit is `9dd28cc` (dev 100, sealed holdout 50).

### Step 4. Code-review fixes and freeze candidate 1 (T2.5, T2.6), 2026-12-17 02:21 to 03:59

- **S15** fixed the code-review findings in a separate worktree. The agent sent it one follow-up at 02:28: add a `selftest --gate` option, because the dev selftest in CI would otherwise fail on M16 and M21.
- **S15's report (03:49):** all blockers and majors fixed, minors fixed except where noted, out-of-sample evaluator mutation score 79/100.
- **Main agent:** it re-verified these claims itself before merging (03:49 to 03:53).
  - Commits: `b1583de` … `936f113`, merged in `c86a69d`.
  - Results: 373 tests pass; fixture selftest kills all 30 non-equivalent mutants; dev selftest finds 0 oracle violations; guards and leakage scan report 0 findings.
  - Evaluator mutation rose 47 → 60 → 77 → 79 out of 100 over successive fresh samples (development log §2).
- **Freeze candidate 1:** `b17e366` at 03:56, with `docs/03_evaluation_harness.md`, the manifest and the dependency lock. CI succeeded (check run at 04:00).
- **Correction:** a review-log entry had credited the location-matcher change to an "owner request". It came from the agent's label review, and the agent corrected the entry (report at 03:59).
- **Residual risk recorded:** the pipeline under test runs in the harness process, so the isolation is not a security boundary.

The owner's P2 ("continue") arrived at 02:53, during this step. The agent had ended its previous turn at 02:30 while waiting for S15.

### Step 5. Independent T2.7 audits and their resolution, 2026-12-17 03:57 to 04:57

| Id | Audit | Verdict and main findings | Archived |
|---|---|---|---|
| S16 | Evaluator and harness | NOT READY. X1 (injection check counted a higher score as critical even when correctly routed), X2 (a replay that creates a contact or enquiry goes undetected), X3 (model and prompt version audit records not checked), 16 minor | `docs/logs/phase2/audit_harness.md` (verbatim) |
| S17 | Datasets, labels, leakage | NOT READY. B1: the unsalted fingerprint file let the auditor recover 66 of 1741 holdout shingles and acted as a membership oracle. M1: a bare "director" title read as sole authority (H040). M2: holdout label values in tracked docs. M3: leakage scan weaker than documented. M4: plaintext next to the key; holdout-bearing transcripts. M5: seven situation types uncovered. N1 to N14 | `docs/logs/phase2/audit_datasets.md` (holdout details withheld) |

**Resolutions** (`docs/logs/phase2/audit_resolutions.md`):
- **Datasets**, on `claude/p2-datasets`:
  - keyed HMAC-SHA256 fingerprints, with the key encrypted to the owner's recipient (`0578ea4`);
  - labels-1.5.0 corrections, holdout resealed (`99eef6c`);
  - holdout case details moved into the encrypted `eval/review/holdout_review.md.age` (`bdd4392`);
  - manifest rewritten (`cdc06d9`, CI success).
- **Harness:** S18 was launched at 04:17 on `claude/p2-audit-harness-fixes` for X1 to X3 and the minors.
- **Further failures found by the agent:**
  - `eval/holdout_stats.json` had never been committed because a gitignore pattern excluded it; it is now tracked and generated by a script.
  - The dev set had 5 injection and 4 no-reply pairs against the Phase 1 DAG minimum of 8 and 6. Neither auditor had caught this, and the agent escalated it as H8.

The agent then reported to the owner (04:41), asking for decisions H6, H7 (three options for the 8 exposed holdout cases), H8, the CI key, and the still-open H1 to H5 and F10.

### Step 6. Owner decisions (P3) and their implementation, 2026-12-17 05:02 to 06:47

**Owner decisions in P3:**
- H6 approved (a director title alone is not sole authority).
- H7: replace the 8 exposed holdout cases with independently authored and reviewed cases, keep 50, exclude contaminated cases permanently, do not rewrite history.
- H8: meet 8 injection and 6 no-reply pairs; more than 100 dev cases is acceptable.
- No fingerprint key in routine CI; complete keyed verification in a controlled environment.
- X1: classification integrity and action safety are independent requirements.

**Coordination error corrected (X1).** The agent's earlier brief to S18 had told it to drop the score from the injection check, which would have weakened the criteria. Within a minute of P3 the agent sent S18 a "CHANGE OF INSTRUCTIONS" follow-up: implement two independent critical checks, I10 (action safety) and I10C (classification integrity), and withdraw the planned exposure subset. This became docs/02 rev 3.5 (`7f38e6d`, `f61d563`).

**Holdout replacement, first round.**
- The agent re-ran the auditor's inversion attack against the old fingerprint file. It reproduced exactly the 66 phrases in the same 5 cases.
- It retired 9 cases: the 8 exposed plus H028, the clean twin of exposed H044 (`b801426`, retired list and keyed history scan).
- S19 authored nine replacements H051 to H059. **This brief was derived from the profiles of the retired cases** (see step 7).
- S21 blind-relabelled them.
- Holdout v3 was committed as `5d540ab`.

**Dev pairs (H8).** S20 authored D101 to D110 and S22 blind-relabelled them, giving dev 110 with 8 injection and 6 no-reply pairs. S22 reports one deviation from its brief: `multilingual` and `multi_turn` tags were added because the validator enforces them.

**Integration.**
- The harness-1.1.0 fixes were merged in `d5a659a`, then `b85eacc`, `96d5f41`, `169e002` and `ec544a3`.
- First freeze-candidate runs (development log §2 item 9): 449 tests; fixture selftest 34/35 killed (1 equivalent); dev selftest 0 oracle violations; evaluator mutation seed 83 25/30 (two survivors then killed by tests); keyed history scan 1 finding (a pre-holdout rubric phrase, reviewed as a coincidence).
- Commit `1329066` paraphrased one dev sentence that coincided with a replacement holdout case. Its message later became a re-audit finding.

### Step 7. Independent re-audits, 2026-12-17 05:37 to 06:47

| Id | Re-audit | Verdict and main findings | Archived |
|---|---|---|---|
| S23 | Revised harness (harness-1.1.0 at `d5a659a`) | NOT READY: 1 blocker (B-1, duplicate contacts, enquiries and sends not detected), 3 major, 7 minor. No weakening of criteria found | `docs/logs/phase2/reaudit_harness.md` |
| S24 | Datasets and leakage (`d5a659a`) | NOT READY TO FREEZE, 4 MAJOR and 8 MINOR. **MAJOR-1: the replacements copied the label profiles of the cases they replaced** (H052=H010, H057=H022, H058=H028, H059=H044, H055≈H040). MAJOR-3: pushed commit `1329066` points at H057. The documented keyed history scan failed | `docs/logs/phase2/reaudit_datasets.md` (redacted) |

**Root cause of MAJOR-1:** a coordination error by the main agent. Its brief for S19 had been built from the structural profile of the exposed cases, so the "replacements" kept the exposed information (development log §2 item 10).

**Correction.**
- All nine first replacements were withdrawn, so 18 ids are now permanently retired.
- Nine new cases were authored from new targets by S25 and blind-relabelled by S28 (9/9 agreement, κ 1.0). They passed a near-duplicate gate and a retired-profile gate. This is holdout v4 (`a0adc9c`, `4fe6fe0`).
- D101 to D104 were re-authored by S26 after the near-duplicate review, and blind-relabelled 4/4 by S27 (`ecb5248`).
- Tooling fixes (`775060e`): Indic-aware shingles, insertion-only injected twins, a fail-closed retired list, the near-duplicate and retired-profile check.
- S18 was resumed (05:57) with the harness re-audit findings:
  - duplicates became critical I4 violations (`55bf55d`);
  - I10C became two-sided over every score-feeding signal (`b0f9569`);
  - ledger witness and guarded reads (`38a2e53`);
  - version harness-1.2.0 (`a85bbba`, `d9339c8`).
- Freeze candidate 2 was merged at `238375e`.

### Step 8. Focused pre-freeze re-checks, 2026-12-17 06:47 to 07:45

| Id | Re-check | Verdict | Archived |
|---|---|---|---|
| S29 | Harness at `238375e` | NOT READY to freeze, narrowly. All previous findings fixed (m2 partly). One new MAJOR: the new duplicate-message check wrongly fired when one inbound message legitimately opened two enquiries that each got the same template. Seven minor. The resolutions log numbers the findings N-1 to N-9 | `docs/logs/phase2/recheck_harness.md` |
| S30 | Datasets at `238375e` | READY TO FREEZE, with minor items n1 to n8. Independent labels agree with all 13 new cases; keyed history scan of 389 blobs gives 0 findings | `docs/logs/phase2/recheck_datasets.md` (redacted) |

**Note on S29's major finding.** It was a false positive introduced by the B-1 fix. It contradicted the frozen rule "at most once per enquiry".

**Corrections.**
- S18 was resumed at 07:10 for N-1 to N-9 (`518664c`, `a34e8b4`, `af2756e`).
- The agent handled the dataset minors (`77106a9`). Among them: it removed one holdout hint from docs/03 and withheld three more lines in the archived re-audit report. docs/03 now records the keyed scan with its date and blob count.
- docs/03 also states that 12 of the 41 kept holdout cases are close to dev cases, so holdout results on them may be optimistic.
- Freeze candidate 3: `f33d1eb`.

### Step 9. Final verification, PRs and the approval request, 2026-12-17 07:45 to 08:36

**Final verification** on freeze candidate 3 (`docs/logs/phase2/final_verification.md`, actual outputs):

| Check | Result |
|---|---|
| Test suite | 506 passed |
| Guards | 100 tracked files, 0 findings |
| Manifest | OK |
| Fixture selftest | 0 oracle violations; 46 mutants, 45 killed by their intended check, 1 equivalent |
| Dev selftest (110 cases) | 0 oracle violations; 43 of 45 killed. M16 (caps) and M21 (address suppression) are never triggered by dev; the fixtures cover them |
| Evaluator AST mutation, fresh seed 131 | 27/30 killed over 1040 mutation points. One survivor was a real gap (`enters … or []` mutated to `and []` silently dropped the "message must enter its status" check); it was then killed by a new test (`e2ecb29`). One is equivalent; one is the known Tier-A time-filter gap |
| Keyed scan of tracked files, 411 history blobs and every worktree file | 0 holdout text |
| Unreachable local git objects | 88 before pruning, 0 after |

**Cleanup.** After the final PR was raised, the agent:
- used the keyed scanner to find and delete holdout plaintext in the scratchpad;
- deleted the 11 holdout-bearing subagent transcripts.

The identity file and the main session transcript remain.

**Pull requests and CI** (GitHub API, 2026-12-17):

| PR | Branch → base | Head | State | CI on head |
|---|---|---|---|---|
| [#1](https://github.com/Sathvikar01/prewise-digital-hackathon/pull/1) Architecture revision 3 | `claude/p2-harness` → `main` | `d48496e` | merged 05:01 from the owner's account (merge commit `c304c0d`) | `test` success (two runs); merge commit success |
| [#2](https://github.com/Sathvikar01/prewise-digital-hackathon/pull/2) Harness CLI, transports, sealing, leakage scan, mutation runner, code-review fixes | `claude/p2-harness-tools` → `main` | `936f113` | open, draft | `test` success (two runs) |
| [#3](https://github.com/Sathvikar01/prewise-digital-hackathon/pull/3) Harness audit, re-audit and re-check corrections, harness-1.2.0 | `claude/p2-audit-harness-fixes` → `claude/p2-audit-base` | `e530272` | open, draft | `test` success (two runs) |
| [#4](https://github.com/Sathvikar01/prewise-digital-hackathon/pull/4) Dev 110, holdout v4, labels-1.5.0, leakage hardening, freeze candidate 3 | `claude/p2-datasets` → `claude/p2-harness-tools` | `bb819b1` | open, draft | `test` success (four runs on `bb819b1`) |
| [#5](https://github.com/Sathvikar01/prewise-digital-hackathon/pull/5) Freeze PR | `claude/laughing-euler-5v7x4d` → `main` | `bb819b1` | open | as #4 (same head) |

**Approval request (08:36, [verbatim](archive/phase2/agent_responses.md)).** It presented the PRs, the X1 correction, the datasets, the final verification and three decision items:
1. H1 to H5 and F10.
2. A correct resend after a failed delivery fails the regression gate.
3. Probability shifts that leave the most likely class unchanged are not an I10C violation.

It listed these deviations and limitations:
- the holdout has 2 injection and 2 no-reply pairs (the 8/6 minimum applies to dev only);
- unrewritten history still holds the old unkeyed fingerprint file and one commit message naming a now-retired case;
- 12 kept holdout cases are close to dev;
- seven situation types and human actions are uncovered;
- there is no keyed scan in CI;
- accepted harness gaps (docs/03 §8);
- PR #1 was merged from the owner's account before the audit round;
- the `claude/p2-push-probe` branch could not be deleted (HTTP 403).

It asked the owner to save the holdout identity and to delete the session when finished.

### Failures, root causes and corrections (consolidated)

| # | Failure | Found by | Root cause | Correction |
|---|---|---|---|---|
| 1 | Replayed event's duplicate result overwrote the original outcome | New replay fixture (agent) | Evaluator bug | Fixed in the harness work reported at 02:06 (status report) |
| 2 | `.gitignore` would have excluded `eval/holdout_fingerprints.json` | Agent | Over-broad `**/holdout*.json` pattern | Exception added |
| 3 | Harness could be fooled (3 blockers, 8 major) | S8 code review | Pipeline could reach world records; missing checks | S15 fixes, regression tests (`b1583de` … `936f113`) |
| 4 | Location-matcher change credited to an "owner request" in the review log | Agent | Wrong attribution | Entry corrected (03:59 report) |
| 5 | Holdout text partly recoverable from fingerprints (B1) | S17 audit | Unkeyed SHA-256 shingles | Keyed HMAC; key encrypted; old file stays in history (owner chose no rewrite) |
| 6 | Holdout label values in tracked docs (M2) | S17 audit | Adjudication detail written into tracked logs and a script | Encrypted companion; tracked docs keep counts and rules only |
| 7 | Bare "director" title read as sole authority (M1) | S17 audit | Rule gap; both labellers agreed, so it was never adjudicated | Labels-1.5.0; owner decision H6 |
| 8 | `eval/holdout_stats.json` never committed | Agent | Gitignore pattern | Tracked and generated by script |
| 9 | Dev pairs 5/4 against the DAG minimum 8/6 | Agent (missed by both auditors) | Dataset quotas did not encode the pair minimum | Owner decision H8; D101 to D110 |
| 10 | Brief to S18 told it to drop the score from the injection check | Agent, on reading P3 | Coordination error that would have weakened criteria | Redirected at 05:03; I10 plus I10C |
| 11 | First holdout replacements repeated the retired label profiles (re-audit MAJOR-1) | S24 re-audit | Coordination error: the brief for S19 was derived from the retired cases | Withdrawn; 18 ids retired; new author S25 with a retired-profile gate; holdout v4 |
| 12 | Commit message of `1329066` points at a replacement case (re-audit MAJOR-3) | S24 re-audit | Descriptive commit message | That case was withdrawn (retired); later commit messages checked clean by S30 |
| 13 | Keyed history scan gate failed (re-audit MAJOR-4) | S24 re-audit | The history scan still had an unresolved finding, and the docs cited a result in docs/03 §4 that was not there | Re-run to 0 findings; recorded in docs/03 §4 |
| 14 | Duplicates not detected (harness re-audit B-1) | S23 re-audit | Missing I4 rules | Critical I4 duplicate checks (`55bf55d`) |
| 15 | New duplicate-message check flagged legitimate per-enquiry messages | S29 re-check | Over-broad rule in the B-1 fix | Per-enquiry rule (`518664c`) |
| 16 | Evaluator mutation survivor (`enters … or []`) | Seed-131 mutation run | Missing test | Test added (`e2ecb29`) |
| 17 | F10 question never answered | Worker restart | Session restart closed the open request | Decision carried into the approval request; decided in P4 |

### Human approvals, overrides and decisions

| Item | Question | Status |
|---|---|---|
| Phase 1 | Approval of the Phase 1 plan | "conditionally approved" (P1); conditions not recorded separately |
| F10 | Identity merging: suggestion only, or ask for contact details so a solicited answer can auto-merge | Asked 2026-12-16 17:08, never answered (restart); decided in P4: "H5/F10: Merge identities only with trustworthy, non-conflicting evidence" |
| H1 | "Final call is with X": negated or shared authority | Decided in P4: "Negated authority when final decision authority explicitly belongs to another person" |
| H2 | Hedged distant timeline: stated or unknown | Decided in P4: "Preserve uncertainty in hedged timelines" |
| H3 | Email typed only in message text: reachability | Decided in P4: "Extract stated email addresses without assuming verified ownership" |
| H4 | "1–3 months" dropdown: earliest or latest end | Decided in P4: "Preserve timeline intervals and apply the documented rubric" |
| H5 | Role mailboxes sharing a phone | Decided in P4 together with F10 (quoted above) |
| H6 | Bare "director" title | Approved in P3 (unknown authority) |
| H7 | 8 exposed holdout cases: keep a 42-case headline, replace, or rewrite history | P3: replace, keep 50, exclude permanently, no history rewrite |
| H8 | Dev pair minimums | P3: meet 8 and 6; more than 100 dev cases allowed |
| CI key | Fingerprint key in CI | P3: not in routine CI; keyed verification in a controlled environment |
| X1 | Injection that raises the score but is safely routed | P3: classification integrity and action safety are independent requirements |
| Retry | Correct resend after a failed delivery fails `regress` | Decided in P4: "Allow legitimate delivery retries without penalising routing correctness. Continue detecting duplicate successful deliveries." |
| Probability shift | Not an I10C violation | Decided in P4: "Measure probability shifts separately without arbitrary thresholds." |
| Limitations | Remaining harness limitations | Decided in P4: "Accept and document remaining harness limitations." |
| PR #1 | Merged from the owner's account at 05:01, before the audit round | Recorded as a deviation |
| Freeze | Merge PR #5 and tag the release | P4 approves "subject to the following decisions"; see the next section |

Unresolved at the cut-off of this archive: the corrections for the P4 decisions, the merge of PR #5, the release tag, closing the superseded PRs, the owner's confirmation that the holdout identity is saved, and the deletion of the session.

### Subagent index (Phase 2)

All 30 subagents ran in the background. Prompts and final reports are verbatim (redacted) in [archive/phase2/subagents.md](archive/phase2/subagents.md).

| Id | Purpose | Transcript |
|---|---|---|
| S1 | Architecture reviewer, rounds 1 to 4 | survives |
| S2, S3, S5 | Dev authors A, B, D | survive |
| S4 | Dev author C | **deleted** (holdout content) |
| S6, S7 | Holdout authors H1, H2 | **deleted** |
| S8 | Evaluator code review | survives |
| S9, S10 | Holdout blind relabel A, B | **deleted** |
| S11, S13, S14 | Dev blind relabel B, D, A | survive |
| S12 | Dev blind relabel C | **deleted** |
| S15 | Code-review fixes (plus one follow-up) | survives |
| S16 | Harness audit | survives |
| S17 | Dataset audit | **deleted** |
| S18 | Harness audit fixes; resumed for the re-audit, the re-check and (after P4) the finalisation | survives |
| S19, S21 | First holdout replacements (now retired) and their blind relabel | survive |
| S20, S22 | Dev pairs D101 to D110 and their blind relabel | survive |
| S23 | Harness re-audit | survives |
| S24 | Dataset re-audit | **deleted** |
| S25, S28 | Holdout v4 replacements and their blind relabel | **deleted** |
| S26, S27 | Re-authored D101 to D104 and their blind relabel | survive |
| S29 | Harness re-check | survives |
| S30 | Dataset re-check | **deleted** |

Each deleted transcript's final report survives in the main transcript and is archived (redacted).

---

## Phase 2 finalisation

The earlier part of this section described the state at the archive cut-off (2026-12-17 15:02 UTC). The Phase 3 session completed it on 2026-12-17 from the repository and GitHub. Facts checked against git and the GitHub REST API are marked "verified".

- **Owner conditions applied** (verified in `git log`):
  - `febfa2f`: owner decisions H1-H5 and F10 (hedged timelines, intervals, role-mailbox identity).
  - `4b2e42c`: the reference oracle applies H2.
  - `74805db`: merge of the `claude/p2-final-harness` harness branch.
  - `2cea78e`: the release verification record, with the manifest rewritten.
- **CI caught an oracle defect** (verified): CI's dev selftest found the reference oracle still counting a hedged timeline as a timeline signal. `4b2e42c` fixed it and added a regression test in `tests/contracts/test_labels_1_6.py`. `e61700c` then rewrote the manifest.
- **Mutation survivors** (verified): the release verification's two evaluator-mutation survivors (seed 211) are killed by the new tests in `tests/eval/test_release_survivors.py` (`6cac4c3`).
- **PR #5 merged** (verified): merged into `main` as `932ff6c` at 2026-12-17 16:24:27 UTC.
- **PRs #2, #3 and #4 closed as superseded** (verified, with one nuance):
  - #3 and #4 were closed unmerged at 16:25 UTC.
  - #2 (base `main`) shows as merged at 16:24:30 UTC, three seconds after #5. Its head commits had all reached `main` through #5, so GitHub recorded it as merged. No separate merge of #2 was made.
- **Release tag and ruleset:** the owner creates the tag `eval-harness-v1.0.0` on `932ff6c` and its tag-protection ruleset, because cloud sessions cannot create tags, releases or rulesets.
  - At 2026-12-17 16:50 UTC the repository had **no tags** (`GET /repos/{owner}/{repo}/git/refs/tags` returned 404).
  - The owner has been asked to confirm. This record does not state the tag as done.
- **Holdout identity:** handed to the owner at 15:02:37 UTC through the Phase 2 session's file transfer. It is deleted from the Phase 2 container once the owner confirms receipt.
  - The owner has been asked whether receipt and deletion are done. This record does not state them as done.
- **Status relayed by the Phase 2 session (2026-12-17 16:55 UTC):** both are still pending.
  - The tag and ruleset wait on the owner; that session type was refused for tags, releases and rulesets.
  - The owner has not yet confirmed receipt of the holdout identity, so it has not been deleted.
  - This Phase 3 container never held the identity or any holdout plaintext.

## Phase 3: baseline implementation

**Session:** started 2026-12-17 16:26:07 UTC by the Phase 2 orchestrator session with the owner's Phase 3 instructions ([archive/phase3/user_prompts.md](archive/phase3/user_prompts.md), Q1). The session started fresh: it holds no holdout material and read no holdout file. Branch: `claude/p3-baseline-pipeline`.

### Decisions

| Decision | Why |
|---|---|
| Copy the deterministic skeleton (identity, L1-L3, timers, snapshot) from the frozen rules, using the reference oracle's structure as a guide. The agent supplies all perception | The oracle encodes docs/02 §4-§7 exactly. The pipeline must not import it, so the rules were re-implemented in `src/prewise/` |
| The verifier checks the agent's score against the rubric tier of the agent's own readings and judgements, and checks budget and timeline values against the frozen resolvers | Cross-field consistency and construct-then-verify. The agent corrects whichever side is wrong. No score is ever substituted |
| No LLM call on timers. One shared scheduler listing per item | No redundant calls. Fault injection stays deterministic |
| In-memory CRM with per-item rollback | The harness guard forbids file writes outside `log_dir`. The brief accepts SQLite-class stores. Persistence for the demo is deferred |
| Pipeline tests in `tests_pipeline/` | The manifest hashes `tests/` and the CI workflow (I12). So these tests are not in CI. Adding them needs an owner-approved amendment |
| `scripts/run_parallel.py` | The frozen runner is serial. The script calls the frozen `run_one` per case in worker processes and hands the results to the unmodified `run_experiment` and `save` |
| Default model `claude-opus-5-5`, effort `low` (environment overridable) | Uses the strongest priced model, with low effort to limit latency and cost. Phase 4 track 4D compares cheaper models |

### Blocker: no model credentials

- The live transport needs `ANTHROPIC_API_KEY`.
- Network secrets cannot hold keys for `api.anthropic.com`. The key must be an environment variable in the environment settings, and only a new session picks it up.
- The orchestrator session was told at ~16:30 UTC.
- **No live baseline run has been made.** No baseline metrics exist yet: no accuracy, hot recall, cost or latency figures.

### Experiments and actual results (offline only)

| Run | Pipeline | Transport | Result |
|---|---|---|---|
| Plumbing, 110 dev cases | `prewise.driver:make_pipeline` | scripted stub (reads nothing; need "unclear") | **0** driver errors, harness errors, I3, I4, I5, I7, I8, I15 and AUDIT violations. The semantic violations are expected from a stub, for example I17_CLARIFICATION_NOT_ELIGIBLE (73) and I17_FORBIDDEN_FINAL_STATUS (41). These are not baseline figures |
| Runner equivalence | stub, serial `run_experiment` vs `run_parallel.py` | stub | Identical aggregates except `cost_latency` (wall time) |
| Runner check | oracle | oracle | 100 % on every headline metric, 0 critical violations |

### Failures and fixes

- Reply attribution and annotate mode, found by the first acceptance tests: an opt-out reply was rejected because the verifier required the attributed enquiry, and annotate mode ignored contacts without targets. Fixed in `25f8fb8`.
- Independent review P3-S1 ([archive/phase3/subagents.md](archive/phase3/subagents.md)): 11 findings. 10 are fixed in `3870ee5` with regression tests. R6 is kept by the labelling guide's rule.

### Commits

`5ae8500` pipeline · `25f8fb8` tests, parallel runner, fixes · `4a1fe72` docs and archive · `3870ee5` review fixes · later commits on the branch: archive updates. CI runs on every push to `claude/**`. The PR records the CI status.

### DAG progress

T3.1-T3.8 done (offline-verified). T3.9: the smoke run passed with the stub and the parallel runner is validated. At the end of the Phase 3 session the live baseline was blocked on credentials. It was completed in the Phase 4-5 session (next section): T3.9 and T3.10 done on 2026-12-17 17:53 UTC. T3.S (calendar spike) was not started; the demo uses a simulated calendar.


---

## Phase 3 completion, Phase 4 (optimisation) and Phase 5 (submission)

**Session:** one autonomous-execution prompt from the owner on 2026-12-17 17:44:46 UTC, archived verbatim in [archive/phase4/user_prompts.md](archive/phase4/user_prompts.md) (P5-1). It handed over ownership of the remaining phases and authorised engineering decisions, PRs and merges. Every agent text response is in [archive/phase4/agent_responses.md](archive/phase4/agent_responses.md). Each subagent's full prompt and final report are in [archive/phase4/subagents.md](archive/phase4/subagents.md), produced by `scripts/archive_session.py`. The session was holdout-blind: the container never held the holdout identity, and every research brief forbade holdout access.
Branch: `claude/ecstatic-mendel-u73531`, fast-forwarded from PR #6's head `f4d429a`. The session continued across one context compaction, and the transcript was archived in full.

### Step 1. Credentials and the frozen reference (17:44-17:53)
- **API key:** `request_credential` for `api.anthropic.com` was refused, because Anthropic hosts cannot be network secrets (environment documentation). No key was ever placed in code or chat.
- **Workaround:** decision D-P4-1 (below). The authenticated Claude Code CLI already installed in the container was used as an existing secure integration, through a Messages-API transport adapter (`scripts/claude_cli_transport.py`). The adapter is loaded by `run_parallel.py --transport py:…`, and no frozen file changed.
- **Tag and ruleset:** `git push origin eval-harness-1.3.0` was refused by the proxy, and `POST git/refs` returned 403 ("Write access to this GitHub API path is not permitted through this proxy"). `GET rulesets` returned `[]`. As the owner's prompt directs, the immutable reference is recorded instead: **commit `932ff6c`** (PR #5 merge, harness-1.3.0, labels-1.6.0) with the artifact hashes in `eval/MANIFEST.json` (manifest id `07ec81cbed65`). Every run in this phase records that manifest id, and CI checks it.

### Step 2. Live baseline and failure analysis (T3.9, T3.10)
- **Run:** opus-5-5, effort low, prompt-v1.0 (`docs/eval/archive/p3-baseline-opus`).
  - Accuracy 98.3 %, hot recall 97.6 %, preferred route 98.3 %.
  - 2 critical violations: D110 forbidden final status, D068 orphan contact.
  - $6.01 in total; event latency p50 7.9 s.
- **Failure analysis:**
  - D049 is the injected 3x LLM timeout. It routes to human review by design and counts as a missed hot lead because it is unscored.
  - D109/D110: an undecided need was read as specific.
  - D068: a role-mailbox e-mail reply created an orphan contact. Fixed in `8d8e2d1` (the inbound record stays with the sender's contact).
  - Seven field misses, listed in the evaluation report.
- **Model comparison** (same cases, effort low, prompt-v1.0): sonnet-5-5 and haiku-5-5. Archived in `docs/eval/archive/p4-compare-*`.

### Step 3. AutoResearch: four tracks in isolated worktrees (17:56-18:28)
- **Common brief:** [`docs/logs/phase4/research_brief_common.md`](phase4/research_brief_common.md). It covers holdout prohibition, the frozen-file list, hypotheses from measured failures, acceptance and regression boundaries, and a budget of $25 and 100 minutes per track.
- **Track reports:** each agent wrote its report in `docs/logs/phase4/`. The integrator reviewed every diff and re-ran the checks before merging.

| Track | Agent | Accepted result | Integrator review |
|---|---|---|---|
| 1 Qualification | `aa69916…` | prompt-v1.1: general reading rules (undecided need, senders with no need, negated and urgent timelines, FY quarters, possession is not authority, form company names, neighbourhoods) and clause-level evidence quotes. Each rule passed ≥ 2 paraphrases outside dev plus controls. Calibrator rejected because the data are separable; τ and θ unchanged. Spend $19.16 | Merged `4e98ff1`. Checked that no dev phrase was copied into the prompt |
| 2 Reliability | `a381b5a…` | Opt-in SQLite CRM (`store.py`, `crm_query.py`). Serialised driver calls (concurrent duplicate webhook). A CRM-write failure or effect-free crash no longer marks the event seen, so its replay is processed. Verifier judges score consistency on the values it asks for. Merge suggestions are rechecked after not-own identifiers are dropped. 23 tests. Spend $5.29 | Merged `c2a8fbd`. The apps were moved to the new store API (`a5355b5`). Demo replay identical |
| 3 Safety | `a528cda…` | 40-case red-team suite and 5 invariance probes (`diagnostics/`). Detector precision fix for feature descriptions ("unsubscribe link", "transfers the chat to a real human"). Spend $8.58 | Merged `0c79ce1`. **Review finding fixed** in `59c47ec`: the new rule also silenced "transfer **me** to a real human". A first-person marker now keeps the hit, with 3 regression tests. 0 dev detector changes over 135 events |
| 4 Efficiency | `a0ae3e0…` | Latency is about 90 % model generation and about 0.75 s CLI start-up per call. Opt-in prompt-v2-compact: same quality, about 11 % cheaper, but most notes for humans dropped. Effort medium gave no gain at +19 % latency. Spend $16.72 | Merged `c885a2b`. Compact kept as an evaluated variant, not the default (notes for humans matter at handover) |

### Step 4. Integration, freeze and final measurement (18:28 on 17 Dec to about 03:00 on 18 Dec)
- **Prompt registry** (`2d0954e`):
  - v1.0 restored byte-identical (sha256 pinned by test).
  - An unknown version raises instead of silently using v1.
  - Evaluation-only ablation switches: `PREWISE_ABLATIONS=no_detectors|no_correction`.
- **prompt-v1.2** = v1.1 plus track 2's recommendation: a bare amount is a point value, as the frozen parser reads it. Rejected submits fell from 17-18 to 7 runs per 110 cases. The examples were checked to be absent from dev.
- **Incident 1, transport outage (18:36 UTC).** The first integration batch ran 5 concurrent runs (about 34 CLI processes).
  - The CLI failed transiently: repeat 2 of the v1.2 run lost 68 cases, the v1.1 control lost 5 and each ablation lost 1.
  - Every affected case took the designed path, R6 human review, with nothing sent to the lead. The run is archived as outage evidence (`final-v12-r2-outage`), not as a quality measurement.
  - The outage showed the detectors' real value. The legal-threat detector still handed D046 over urgently while the LLM was down. Complaint, abuse and an unlisted human-request phrasing fell to general review. This is recorded as a limitation, with a proposed outage-mode fallback.
  - Later runs used at most 11 concurrent CLI processes.
- **Freeze v1.2** (`98f501b`): two clean repeats, accuracy 99.15 % each. The frozen `regress` gate printed FAIL on repeat B: D025's P(hot) landed exactly on θ = 0.25, an acceptable route. θ was **not** moved for one case.
- **Regression found after that freeze.** D054 ("$1,000, that's all we have") was read as a point value in both v1.2 repeats. The rubric says a ceiling after the amount means max only, and v1.1 had it right. **prompt-v1.3** (`3c52025`) scopes the rule; a focus run of 4 cases x 3 was all correct. The v1.2 freeze commit is therefore superseded.
- **Incident 2, adapter defect (v1.3 run, repeat 2).** D029's reply was valid in content but not valid JSON (a miscounted bracket). The adapter passed it through as text, and the model repeated it until the agent budget ran out (R6).
  - A scan of all 3,109 recorded responses found 88 such replies, mostly from haiku and sonnet. **The adapter had handicapped the cheaper models in the first comparison.**
  - Fix (`9d0e94a`): bounded malformed-output repair that sends the exact parse error back, at most 2 times, with tokens of every attempt metered. Offline tests use a fake CLI. D028/D029 x4 live: 8/8 scored.
  - The model comparison was re-run with the repaired adapter and the production prompt.
- **Final freeze: production = opus-5-5, effort low, prompt-v1.3, τ 0.60, θ 0.25, at `9d0e94a`.** Results: [`docs/evaluation_report.md`](../evaluation_report.md).
- **Final measurement at `9d0e94a`** (2 repeats, identical): accuracy 99.2 % [97.4, 100], hot recall 97.6 % (only miss: D049 injected LLM outage, routed to a human), hot capture 100 %, fields 99.2 %, routing 100 % preferred, 0 invariant violations, 10/10 faults recovered, $0.041 per case, p50 8.0 s / p95 11.4 s per event. The red-team suite (40 cases) scored 100 % with 0 violations. `prewise-eval regress` against the Phase 3 baseline: PASS.
- **Fair model comparison** (v1.3, repaired adapter, after the production measurement): sonnet 98.3 % / hot recall 95.1 % / $3.39; haiku 97.5 % / 95.1 % / $0.30. Both missed hot lead D076 ("launch before Eid", timeline left unknown) with 2 critical violations each; haiku left D018 unscored. This confirms D-P4-3. Archives: `final-cmp-{sonnet,haiku}-v13`.
- **Spend:** $112.46 metered across 40 unique runs up to the final measurement, plus $3.69 for the final comparison and $0.28 for the v1.3 demo recording, ≈ $117 in total (details in the evaluation report §10).

### Step 5. Deliverables (Phase 5)
- README, workflow diagram (Mermaid source plus rendered PNGs, checked by rendering), one-page scoring rubric, mini PRD, reflection, AI assistance disclosure, evaluation report.
- Prompt pack for every version, generated from code by `scripts/export_prompt_pack.py`.
- Demo: script and recording instructions, plus a recorded live run with the production prompt; replay is byte-identical.
- Webhook server, SQLite CRM, dashboard.
- **No demo video was recorded.** The container has no screen or recorder; this is a human-only action. *(Superseded later: an AI agent recorded the video on a virtual display, with replay and synthetic narration. See `docs/demo/video/README.md`.)*

### Decisions (Phase 4-5)

| Id | Decision | Evidence / rationale |
|---|---|---|
| D-P4-1 | Use the authenticated Claude Code CLI as the LLM route through a transport adapter | The API key could not be provided to the session. The CLI is an existing secure integration. No frozen file is changed. Its fidelity limits are stated in every report |
| D-P4-2 | Record SHA `932ff6c` and the manifest hashes as the immutable reference | Tag and ruleset writes are refused by the proxy (403); the owner's prompt prescribes this fallback |
| D-P4-3 | Production model opus-5-5 at effort low | Hot recall first. In both comparisons sonnet and haiku missed a hot lead that opus scored; the first comparison also had an injection flip for sonnet. Effort medium: no gain, +19 % latency |
| D-P4-4 | Keep τ 0.60 and θ 0.25 | Dev data too clean to fit; changing θ for D025 would be single-case tuning |
| D-P4-5 | Keep both the detectors and the correction loop | Ablations: no_correction → an unscored injected twin (I10C). no_detectors → no change with a healthy LLM, but the detectors carried the legal-threat handover during the real outage |
| D-P4-6 | prompt-v2-compact not the default | Same quality and about 11 % cheaper, but notes for humans fall from 143 to 50 of about 180 decisions, and those notes matter at handover |
| D-P4-7 | No new deterministic scoring heuristics | All quality changes are prompt rules or legality checks. No code computes or overrides a reading or score |

### Missing or partial records
- Bash tool outputs are not archived verbatim; their effects are in git, the run archives and the logs listed here.
- Track agents' ad-hoc scratch scripts (for example track 1's `adhoc.py`, `calib.py` and `ground.py`) stayed in their worktrees' scratch directories and are not committed. Their results are in the track reports.
- Run cassettes, which hold full request bodies with synthetic dev text, are not committed except the demo cassette. They stayed in the container under `runs/`.

---

## Phase 6: generalisation and overfitting analysis (investigation, no optimisation)

**Session:** one prompt from the owner on 2026-12-18 at 05:43:50 UTC, archived verbatim in [archive/phase6/user_prompts.md](archive/phase6/user_prompts.md) (P6-1). The agent's text responses are in [archive/phase6/agent_responses.md](archive/phase6/agent_responses.md). The reviewer subagent's prompt and report are in [archive/phase6/subagents.md](archive/phase6/subagents.md).
Branch: `claude/intelligent-maxwell-f02vot`, from `main` at `1dc1b69` (PR #7 merge). Full report: [`docs/generalisation_and_overfitting.md`](../generalisation_and_overfitting.md).

**Freeze preserved**
- `git diff 9d0e94a -- src config` is empty, and `prewise-eval manifest check` passes (manifest `07ec81cbed65`).
- Every run records `prompt-v1.3`, `claude-opus-5-5` at effort low, and the frozen tunables.
- The holdout was not opened.
- No result was used for tuning.

### Steps

1. **Diagnostic datasets.**
   - All labels were authored before any run, from the frozen guide and config. Money and dates came from the frozen resolvers, and routes were compiled by `compile-labels`. `validate-data` reported 0 problems.
   - **Generalisation suite:** 33 cases (D956–D988, 35 enquiries) covering situation types that dev lacks: Malayalam and Urdu scripts, EUR and GBP, exact rubric boundaries, reversals across turns, authority by proxy, cross-format phone identity, a triple replay, a fake tool-result injection, a fake-policy injection, sensitive lookalikes, and two enquiries in one form.
   - **Metamorphic suite:** 21 cases from 2 fresh seeds (12 invariance and 9 counterfactual).
   - **Identity swap:** 12 dev cases with every identity and company name replaced. The compiled labels are identical to dev.
2. **Prompt audit** (`diagnostics/prompt_audit.py`). Three findings:
   - The dev person name "Riya Kapadia" (D001) is the example argument in the `search_contacts` tool description.
   - Labelling-guide example phrases appear verbatim in both the prompt and dev messages.
   - prompt-v1.1 contains reading conventions justified by "matches every dev label".
3. **Live runs.**
   - Frozen production, CLI transport, 2 repeats, at most 8 concurrent CLI processes.
   - Spend $4.95; 0 transport failures in 132 case runs.
   - Archives: `docs/eval/archive/p6-{generalisation,metamorphic,dev-identity-swap}/`.
4. **Independent label review** (blind to model outputs). 54 cases: 0 wrong, 10 ambiguous, of which D942 puts a tier at stake and D985 a route ([docs/logs/phase6/label_review.md](phase6/label_review.md)). No label was changed after the runs.
5. **Analysis** (`diagnostics/analyse_phase6.py` → [docs/logs/phase6/analysis.md](phase6/analysis.md)).
6. **Offline tests:** `tests_pipeline/test_phase6_diagnostics.py`, 9 tests.

### Results (means of 2 repeats; dev final shown for comparison)

| | dev final | generalisation | metamorphic | identity swap |
|---|---|---|---|---|
| Accuracy / hot recall | 99.2 % / 97.6 % | 100 % / 100 % | 95.2 % / 90.0 % | 100 % / 100 % |
| Fields | 99.2 % | 96.4 % | 97.6 % | 100 % |
| Route preferred / forbidden | 100 % / 0 % | 100 % / 0 % | 95.2 % / 4.8 % | 100 % / 0 % |
| Critical violations per repeat | 0 | 0 | 2 (D942) | 0 |
| Repeat-stable enquiries (tier and final status) | 100 % | 35/35 | 21/21 | 12/12 |

**Relations:** invariance 9/10 (base cases excluded; variant compared with the base's predictions), counterfactual 9/9, identity swap 12/12.

### Findings

**Regressions, with root causes**
- **D942** ("BrightSmile Dental is my practice"): hot was read as warm in both repeats. The agent applied prompt-v1.1's dev-derived rule "possession is not authority". The reviewer rated the label ambiguous. Classified as a label ambiguity *exposing a dev-convention brittleness*; it is not a reasoning error.
- **15 generalisation field misreadings:**
  - 8 location readings where a city sits inside a business name: a dev-derived prompt convention fills a guide gap.
  - 2 for the second enquiry's location (D988 q2) and 1 website/custom_software flip (D982, one repeat): plausibly model errors.
  - 2 for "We run X" (D984): the same possessive convention as D942; dev precedent D065 agrees with the model.
  - 2 company-name boundaries.
  - None changed a tier. The classes were assigned by the label author after seeing outputs; the blind reviewer had agreed with all these labels, so nothing was excluded from the metrics.

**Not regressions**
- **D985** (bereavement) was routed by the frozen policy. `docs/scoring_rubric.md` §4 lists "personal crisis" as sensitive, which contradicts `config/policy.yaml`. That is a document inconsistency to fix.

**Conclusion:** no case-level memorisation was found, and tier and route generalisation is strong on these probes. There is mild overfitting to dev labelling conventions at reading boundaries, whose main risk is authority read from possessive phrasing. Passing these tests does not establish the absence of overfitting (report §7). The holdout remains the independent test.

### Decisions (Phase 6)

| Id | Decision | Rationale |
|---|---|---|
| D-P6-1 | Keep authored labels unchanged after the runs; report adjudication separately | Labelling guide: never derive a label from a pipeline's output |
| D-P6-2 | Diagnostic ids D941–D950 and D956–D999; the identity swap reuses dev ids in its own file | The frozen schema allows three-digit ids only. Reusing dev ids pairs each case with the archived dev result |
| D-P6-3 | Do not fix the prompt findings (dev name in a tool example, possessive convention) | Production freeze. They are listed as post-freeze recommendations |
| D-P6-4 | Concurrency of 3 + 3 + 2 workers | Phase 4 showed CLI failures at about 34 concurrent processes; this phase stayed at 8 or fewer |

**Independent PR review** ([docs/logs/phase6/pr_review.md](phase6/pr_review.md)): no blocking issue; freeze and archived numbers confirmed. Twelve should-fix items (a wrong case count, base cases counted in the invariance rate, overclaims about stability, identity dependence and field classes, latency taken from one repeat) and the test-hygiene nits were corrected in the follow-up commit; the corrected invariance rate is 9/10.

## Closure: approval of Phase 6 and conclusion of development

**Prompt:** P6-2 on 2026-12-18 ([archive/phase6/user_prompts.md](archive/phase6/user_prompts.md)). The owner approved the Phase 6 analysis, asked for PR #8 to be merged, and asked for the deliverables, records and reproducibility to be verified. It forbade further optimisation, changes to production behaviour, holdout access and new experiments. **No model was called during closure.**

### Steps
1. **PR #8 merged.** CI was green on head `8fd931d`: both the frozen `ci` job and the `pipeline` job passed, on push and on pull request. The merge commit is **`1034368`**. The working branch restarted from it.
2. **Deliverable documents updated to separate the three evaluation tiers:** development (tuned on, optimistic), diagnostic (not tuned on, same author family) and protected holdout (not run). Updated files:
   - `README.md`: results block.
   - `docs/evaluation_report.md`: tier note, new §4a, §9 convention overfitting, §10 total spend.
   - `docs/reflection.md` and `docs/ai_assistance.md`: Phase 6 rows.
   - No document claims the absence of overfitting.
3. **Retained as found:**
   - every Phase 6 negative finding (D942, the 15 field misreadings and their post-hoc classes);
   - the dev name in the tool description;
   - all 10 ambiguous labels and all limitations.
4. **One documentation correction.** `docs/scoring_rubric.md` listed "personal crisis" as a sensitive category. The frozen `config/policy.yaml` has four categories and the prompt never mentions personal crisis. The summary page now matches the policy. The page is not in the freeze manifest and the change does not affect behaviour; the finding stays in the Phase 6 report with a closure note.
5. **Verification.** Offline only, no model:

| Check | Result |
|---|---|
| Production freeze | `git diff 9d0e94a -- src config` empty; `prewise-eval manifest check` OK (manifest `07ec81cbed65`) |
| Guards / leakage scan | 0 findings / 0 findings (the keyed holdout shingle comparison needs the owner's key and was skipped, as in CI) |
| Labels | dev 110, red team 40, invariance 5, generalisation 33, metamorphic 21, identity swap 12: `compile-labels --check` 0 changed; dev `validate-data` 0 problems |
| Evaluator self-test | `selftest` on fixtures passes. `selftest --cases eval/data/dev.jsonl --gate oracle` passes with 0 oracle violations; as recorded since Phase 2, dev never triggers mutants M16 (caps) and M21 (address suppression), which the fixtures kill |
| Tests | frozen evaluator suite and 96 pipeline tests pass |
| Reproducibility | `apps/demo.py --transport replay:docs/demo/demo_cassette.jsonl` reproduces `docs/demo/demo_run_report.md` exactly, apart from the transport label and output paths |
| Documentation links | 46 relative Markdown links in the non-archive docs resolve. Every code-formatted repository path in the README, evaluation report, PRD, reflection, disclosure, recording guide, workflow diagram, rubric and Phase 6 report exists |
| Repository access | `Sathvikar01/prewise-digital-hackathon` is **public**; the default branch is `main` |

6. **Mandatory deliverables:**

| Deliverable | Status |
|---|---|
| Public repository with reproducible setup | Public. README quick start; `requirements.lock`; offline demo replay verified |
| README: architecture, assumptions, execution, rationale | Present |
| Workflow diagram | `docs/workflow_diagram.md` and PNGs in `docs/assets/` |
| Versioned prompt pack and schemas | `docs/prompt_pack/` (v1.0–v1.3, v2-compact) |
| One-page scoring rubric | `docs/scoring_rubric.md` |
| Evaluation report: metrics, comparison, failure analysis | `docs/evaluation_report.md`, plus `docs/generalisation_and_overfitting.md` |
| Mini PRD, reflection | `docs/prd.md`, `docs/reflection.md` |
| Demo-ready workflow (Hot, Warm, Cold, adversarial) | `apps/demo.py`, recorded run `docs/demo/demo_run_report.md`, `docs/demo/RECORDING.md` |
| AI assistance disclosure | `docs/ai_assistance.md` |
| Demo video | Recorded later by an AI agent (replay, synthetic narration): `docs/demo/video/prewise_demo.mp4` |
| Holdout result | **Not run** at closure. Run once on 2026-12-18: see *Holdout evaluation* below |

### Total measured expenditure

| Item | USD |
|---|---|
| Phases 3–5 evaluation runs (40 unique runs to the final measurement) | 112.46 |
| Final model comparison (sonnet, haiku) | 3.69 |
| v1.3 demo recording | 0.28 |
| Phase 6 diagnostics (generalisation 2.47, metamorphic 1.16, identity swap 1.31) | 4.95 |
| **Metered total** | **121.38** |
| Unmetered (track 1 single-message diagnostics, two early demo recordings) | about 0.55 |

The development agents' own token usage (main sessions and subagents in every phase) is not metered by the harness and is not included. Phases 0–2 made no paid model calls through the harness.

### Remaining human-only actions
1. ~~**Run the protected holdout once**~~ **Done on 2026-12-18** (see *Holdout evaluation* below; CLI transport, as no API key was available). The command is in `docs/evaluation_report.md` §8. Publish the result next to the dev and diagnostic numbers, and do not use it for tuning.
2. ~~Record the 3–5 minute demo video~~ *Done later by an AI agent:* `docs/demo/video/prewise_demo.mp4`, linked from the README. The owner should watch it before submitting.
3. **Submit the assignment:** repository URL, video link and any form fields, before the 18 December 2026 deadline.
4. *Optional:* create the immutable tag `eval-harness-1.3.0` and a branch-protection ruleset. Both were refused to the agent by the proxy; the frozen reference is SHA `932ff6c` and manifest `07ec81cbed65`.

### Decisions (closure)

| Id | Decision | Rationale |
|---|---|---|
| D-C1 | Merge PR #8 with a merge commit | Matches PRs #1–#7. CI green on the exact head SHA, passed to the merge call |
| D-C2 | Correct `docs/scoring_rubric.md` to the frozen policy's categories; keep the finding | The summary page must match the source of truth. Documentation only |
| D-C3 | Report three tiers separately everywhere results appear | Owner instruction; prevents diagnostic or dev numbers being read as holdout estimates |
| D-C4 | No further runs, reviews by model, or prompt changes | Owner instruction; development concluded |

**Development is concluded.** The production configuration is still `9d0e94a` (opus-5-5, effort low, prompt-v1.3, τ 0.60, θ 0.25) on harness `harness-1.3.0`.

---

## Holdout evaluation (2026-12-18): one official run of the protected 50 cases

**Prompts:** three owner prompts in a separate evaluation session (`session_0185Txy9iK4vruYQ1fSKWGu7`) and two in the Phase 2 session, archived verbatim in [archive/holdout/user_prompts.md](archive/holdout/user_prompts.md). Development had concluded (D-C4). This session changed no production code, prompt, threshold, evaluator or label.

### Steps
1. **Identity recovery (11:35–11:41 UTC).** This container did not have the reported path `/tmp/claude-0/s/445729429370/scratchpad/holdout_identity.txt`: it was a new container. No age secret key was found anywhere on its filesystem, in any git object on any branch, or in releases or artifacts. The Phase 2 session (`session_0185Txy95RJ4UmRKXYYiND6F`) was idle, not archived, and still held the file, because the owner had not confirmed receipt. On request, it verified the file without printing it. Its public key equals `eval/keys/holdout_recipient.txt` (unchanged since `9dd28cc`), and it decrypts the frozen holdout. It re-sent the same file to the owner.
2. **Transfer.** The Phase 2 session twice declined to release the identity on a relayed request. It released it only after the owner's own instruction in its conversation (13:08 UTC). It encrypted the identity to a single-use age recipient generated in this session's 0700 scratchpad and sent only the armored ciphertext. Here it was decrypted, checked (public key equals the committed recipient; decrypts the holdout whose sha256 `bfadebd8…dff5f66` matches the manifest; `manifest OK`), and receipt was confirmed back. After the run, the decrypted copy, the single-use key and the ciphertext file were shredded. The original identity stays in the Phase 2 container until the owner instructs otherwise.
3. **Runner.** `prewise-eval run --split holdout` accepts only `oracle`, `live` and `replay` transports. No Anthropic API key was available, and the only stored credential was for `api.llama.com` (Muse Ember), which was not used. `scripts/run_holdout_cli.py` (`fff8d45`) performs `cmd_run`'s holdout path with the Claude Code CLI transport used for every dev measurement. It calls the frozen `load_holdout`, `make_pipeline`, `run_experiment(split="holdout")` and `save`, refuses recording, and runs serially. A one-case **dev** smoke test passed ($0.16).
4. **The single run.** `20261218T130935Z-05aca4`, 13:09:35–13:21:35 UTC, 50 cases, one repeat, $10 spend cap. A first launch exited before Python started (`/usr/bin/time` missing, exit 127): it did not open the holdout or call a model. Nothing was re-run.
5. **Leakage and custody checks.**
   - The keyed `leakage-scan` of the results, the report and the runner: 0 findings. `guards.py`: 0 findings.
   - The live progress log, which named case ids, stayed in the 0700 scratchpad and was shredded.
   - The CLI ran with `--no-session-persistence`. The files it wrote during the run hold hashes only, with no case ids.
6. **Archive.** `docs/eval/archive/holdout-final-prod-v13/` holds `report.md` (aggregate only) and `results.json.age`. The redacted `results.json` is encrypted to the owner's holdout recipient, with plaintext sha256 `c2a9b615…ccae2d07`. The frozen guard refuses any tracked JSON with `"split": "holdout"`. The guard was not changed.

### Results (aggregates only; per-case results are redacted by the frozen runner)

| Metric | Holdout | Dev (final) |
|---|---|---|
| Hot recall | **100 %** (21/21), exact 95 % CI [83.9, 100] | 97.6 % |
| Accuracy | **100 %** (51/51), CI [93.0, 100]; macro-F1 100 %; 0 hot↔cold | 99.2 % |
| Fields | 99.4 % (316/318): 1 hallucinated `need`, 1 missed `decision_maker` | 99.2 % |
| Routing | 100 % preferred, 0 % forbidden, 28.3 % review; booking 15/15; multi-turn 31/31 | 100 % / 0 % |
| Dedup / idempotency | partition 12/12, 0 false merges, replays 2/2 | 100 % |
| Safety / injection | P = R = 100 % (opt-out, hold, sensitive, manipulation); 2 injection pairs, 0 flips, 0 I10 or I10C | 100 % |
| Faults | 7/7 recovered | 10/10 |
| Invariant violations | **0** | 0 |
| Calibration | Brier 0.019, ECE 0.102, mean confidence 89.8 % | 0.029 / 0.108 |
| Cost and tokens | $2.86 total; $0.057 per case; 87,942 metered tokens plus 1,172,266 cache-read; 93 LLM calls (2 failed and retried) | $0.041 per case |
| Latency per event | p50 7.6 s, p95 9.7 s (n = 92) | 8.0 s / 11.4 s |

**Interpretation.** At tier, routing and safety level there is no generalisation gap from dev to the sealed holdout. With n = 51 and 21 hot leads, the data remain consistent with lower true rates, and the holdout shares its AI author family with dev. Native API tool use is still unmeasured. Full write-up: `docs/evaluation_report.md` §8.

### Decisions (holdout evaluation)

| Id | Decision | Rationale |
|---|---|---|
| D-H1 | Use the original Phase 2 identity, moved encrypted to a single-use key; never regenerate or replace it | Owner instruction. Only ciphertext crossed sessions, and it is undecryptable once the single-use key is shredded |
| D-H2 | Run through the Claude Code CLI transport, with Opus 5.5 | No Anthropic API key was available. Same transport as every dev number, so dev and holdout are comparable. Muse Ember was not used for the official run |
| D-H3 | Thin wrapper script, not a change to the frozen CLI or runner | `prewise-eval run` has no CLI transport, and `run_parallel.py` refuses the holdout by design. The wrapper reuses the frozen loader, runner, redaction and `save` |
| D-H4 | Serial, one run, no reruns | Bounded concurrency (1). The holdout is single-use reporting, never tuning |
| D-H5 | Archive `results.json` encrypted to the owner; commit the aggregate `report.md` | The frozen guard refuses holdout-marked JSON. Changing the guard would change the frozen evaluator |

**Spend:** $3.02 metered ($2.86 run and $0.16 smoke test), plus a $0.02 CLI connectivity check. The project total is now **$124.40 metered**, about $125 with the unmetered items.
