# Phase 2: Evaluation Harness (freeze candidate)

This document describes the frozen evaluation harness and how to run it, and maps every requirement to what checks it.

The contracts are in `docs/02_architecture_rev3.md` (Revision 3.5, §10 and §11). Labelling rules are in `docs/labelling_guide.md` (labels-1.5.0). Evidence is in `docs/logs/phase2/`.

## 1. What is frozen

| Component | Version | Where |
|---|---|---|
| Business profile, rubric, policy, transitions | profile (unversioned file, hashed), `rubric-1.5.0`, `policy-1.2.0`, transitions (hashed) | `config/` |
| Contracts as code (schema, quantities, enums) | as of the freeze tag | `src/prewise_contracts/` |
| Labelling guide and label compiler | `labels-1.5.0`, `label-compiler-1.4.0` | `docs/labelling_guide.md`, `src/prewise_eval/labels.py` |
| Evaluator (world, runner, analysis, aggregate, matchers, alignment, experiment, report) | ``harness-1.2.0`` (audit T2.7 and re-audit fixes; `docs/logs/phase2/audit_resolutions.md`) | `src/prewise_eval/` |
| Reference oracle and mutants | M01–M46 | `src/prewise_eval/reference/` |
| Development set | 110 cases, sha256 `849351b9…beeae` | `eval/data/dev.jsonl` |
| Protected holdout | v4, 50 cases, sealed with `age`; cipher sha256 `8dfe67eb…7cc01`; 18 retired ids | `eval/data/holdout.jsonl.age`, `eval/holdout_fingerprints.json` (keyed), `eval/keys/fingerprint_key.age`, `eval/keys/holdout_recipient.txt`, `eval/holdout_retired.json`, `eval/holdout_stats.json` |
| Pricing table | as frozen | `eval/pricing.yaml` |
| Dependency versions | exact pins used by CI as constraints | `requirements.lock` |
| Manifest (hashes of all of the above, plus the tests and the CI workflow) | I12 | `eval/MANIFEST.json` |

**Change control after the freeze:**
- `prewise-eval manifest check` runs in CI. Any change to a tracked file (including the test suite and `.github/workflows/ci.yml`) fails it unless the manifest is rewritten in the same change, and a missing tracked file or manifest fails CI outright. `manifest write` refuses while a tracked file is missing. The manifest records an amendment history.
- `compare` and `regress` refuse results produced under different manifests (I12). The override (`--allow-manifest-mismatch`) is labelled in the report.
- A change to a frozen component is a new version with an amendment entry and a PR for owner approval, never a silent edit.
- The holdout cipher's hash is in the manifest. The guards fail on any tracked plaintext holdout file, and the leakage scan fails on any tracked 8-word run of holdout text.

## 2. How the harness works

The harness owns the world the system under test runs in:
- **Simulated world:** a simulated clock, an outbound channel with delivery faults, a scheduler with slots and bookings, a lead simulator that plays the case's scripted replies, and an LLM gateway that meters calls, prices tokens and injects faults.
- **Driving a case:** the runner feeds a case's events in time order through the pipeline driver protocol (docs/02 §10.2) and advances the clock through timers and replies. At the end it reads the system's observable snapshot (§10.3).
- **Grading:** `analysis` checks every invariant against the world's own records and the snapshot. `aggregate` computes the metrics with bootstrap intervals.

**Integrity** (code review round 1, B1/M2/M8):
- **Facades.** The pipeline receives narrow facades that expose only protocol methods, and the world's records are append-only behind them. The facades are closures, so they hide the world's objects only from ordinary attribute access: a closure walk (`__closure__`, `cell_contents`) from a port reaches the gateway, and through it the call ledger, the transport, the guard and the fault plan's specs (re-audit minor 1; residual risk below).
- **Ledger witness** (re-audit minor 1, re-check N-4). The runner keeps its own deep copies of the world's ledgers (LLM calls, scope violations, harness errors, delivery attempts, fired faults, scheduler listings and booking calls) and of the requested-model map. After every pipeline call it checks that each ledger is the same object and that every record it saw is still there and unchanged. Each ledger also counts its genuine appends (made by `Ledger._append` called from the world's own code) in a generator whose state pipeline code cannot reach, because frame access is blocked; a ledger longer than its count holds a forged record. The witness also checks that the scheduler's calendar is unchanged, that every booking matches a booking call, that the fault plan's specs are the ones built for the case, and that every requested-model entry belongs to a gateway call. Any difference is the critical `LEDGER_TAMPERED` violation (M43, M46).
- **Runtime guard.** An audit-hook guard records and blocks network access, process spawning, file writes outside the run's log directory (including file-backed SQLite; the bytecode-cache exemption covers only this interpreter's cache file next to an existing source), and frame access from pipeline code (`sys._getframe`, `tb_frame`, `gi_frame`, `cr_frame`, `ag_frame`, judged by the calling file, with `inspect` and `traceback` frame helpers looked through) while a case runs. It also blocks pipeline reads of the gold data (anything under `eval/` or `tests/fixtures/`, and the file named with `--cases`; `PROTECTED_READ`, re-audit minor 2), judged on the resolved path (relative to the current directory, with symlinks and `..` resolved) and on the file's identity, so a hard link to a protected file is blocked too (re-check N-3). It refuses its own egress allowance (`RunGuard.allow`) to pipeline code (`INTROSPECTION`). Both are judged by the innermost pipeline frame on the stack, looking through the standard library and installed packages and stopping at harness code, so the harness's own reads are unaffected.
- **Driver construction and exceptions.** The pipeline factory is called inside the guard, so a constructor's egress is caught and a constructor error is a driver error. Any exception the pipeline raises, `SystemExit` included, is recorded against the case; only `KeyboardInterrupt` and the harness's own abort end a run. An unexpected harness crash on one case is recorded as a `HARNESS_ERROR` for that case and the run continues.
- **Static guard.** `scripts/guards.py` statically bans network libraries, model SDKs outside the adapter, and introspection (`gc`, `inspect`, `sys._getframe`, `ctypes`) in production code.
- **Residual risk:** the pipeline still runs in the harness's own process, so this is defence in depth, not a security boundary. Once a frame is held, `f_back` and `f_locals` raise no audit event, and `__closure__`, `cell_contents` and `__globals__` raise none at all, so a closure walk from a world port is not stopped. What it now buys is limited: rewriting a ledger or appending a forged record is caught by the witness, unless the change is undone before the pipeline call returns, and the guard's allowance is refused. Reading the transport (in replay, the recorded responses) and the fault plan's specs is not detected, nor is a change to the fault plan's call counters or the lead simulator's state. A function whose code object is built with a harness file name passes every check that judges the calling file, the append counter included. The read block covers only the gold files named above (and their hard links); a relative path opened through a directory descriptor (`dir_fd`) of a directory outside the protected roots and the repository root is not resolved; pipeline code placed in site-packages or the standard library is treated as library code by it. A frame handed out by an unexamined library helper (or by code the pipeline places in site-packages or the standard library) is not stopped either. A name built at run time passes the static guard, but the runtime hook judges the calling file, so `getattr(sys, "_get" + "frame")` from pipeline code is still blocked. Native code, writes that raise no audit event (C-level writers, file descriptors opened before the run), writes to `sys.__stdout__` and threads that outlive the run are outside the hook's reach. A subprocess boundary would close these and is not built (harness review, "Residual risk"; `netguard.py` docstring).

**Independence:**
- `prewise_eval` imports only `prewise_contracts`. Labels are compiled from the frozen rules, never from pipeline output.
- The oracle and the mutants read labels only because they are reference drivers. A production pipeline is loaded through `--pipeline module:pkg.mod:factory`, and its factory receives no case.

## 3. Requirement coverage

### 3.1 Assignment requirements (docs/00 §3)

| Req | Requirement | Measured / verified by | Label fields | Validated by (oracle 100 %, mutant killed) |
|---|---|---|---|---|
| M-F1 | ≥ 2 sources normalised | All five source kinds in the data (website form, IG DM, comment, lead form, email reply); the canonical view and event key (§10.2) | `events[].source` | dev and holdout cover all five; Hypothesis tests on the event key |
| M-F2 | Schema-validated extraction, retry and repair | Field accuracy per field; LLM-fault recovery (malformed output, timeout) | `fields`, `faults` | M07, M08; fault cases (`llm_failed`, recovered faults) |
| M-F3 | Lead record fields and activity history | I15 cross-field consistency; I3 transition history; audit records (AUDIT_*) | — | M10, M17 |
| M-F4 | Status flow enforced in code | I3 (legal, contiguous transitions) | — | M10 |
| M-F5 | H/W/C with reason and confidence; documented rubric | Accuracy, confusion matrix, per-class P/R/F1; calibration (Brier, ECE, AUROC, risk–coverage) | `derived.score` | M01–M06 |
| M-F6 | Score-based routing; low confidence → human | Preferred-path match; forbidden / acceptable rates; cost-matrix loss; I17; an aligned enquiry ending in a status its labels forbid is critical even when no message was sent (`I17_FORBIDDEN_FINAL_STATUS`, e.g. a hot lead parked; re-audit minor 6); `regress` gates the forbidden rate and the loss per case. The labels' forbidden sets include tier routes (for example `FOLLOW_UP_SENT` for a hot lead, `FOLLOW_UP_SENT` and `BOOKING` for a cold one), so a misclassification that changes the tier route is also a critical `I17_FORBIDDEN_FINAL_STATUS`, and `regress`, which requires zero critical violations, fails on any such error whatever the baseline. This is intended (strict) (re-check N-7) | `derived.preferred`, `derived.safe` | M02, M12, M19 |
| M-F7 | Clarify missing info; conservative on no reply | Clarification correctness; I17 clarification eligibility and fields; no-reply pair metric (docs/02 §11, rev 3.5), classification and route reported separately: the no-reply twin never scores higher (`no_reply_scored_higher`, `no_reply_conservative_rate`), is never classified higher on the score or a score-feeding field (`no_reply_classified_higher`), and is never routed more favourably in the I10 order (`no_reply_routed_more_favourably`) | `derived.clarify_fields`, `pairing` | M11, M12 |
| M-R1 | Cross-channel dedup | Pairwise P/R over contacts; person-level recall (two ways); suggestion P/R; I13 | `labels.contacts`, `person_key`, `merge_suggestions` | M26, M27 |
| M-R2 | Idempotency | I4: a replay produces no transition, outbound or scheduler action, and creates no contact, enquiry or inbound record (snapshot ids before and after each replay, `I4_REPLAY_CREATED`, `I4_REPLAY_RECORD`); every enquiry and contact is reachable from an inbound record of a fed event (`I4_UNREACHABLE_ENQUIRY`, `I4_UNREACHABLE_CONTACT`). Duplicates are critical (re-audit B-1): the same message (address, channel, kind, text and offered slots) delivered twice for one enquiry, whatever its idempotency key, where an unaligned enquiry over the items of a label enquiry another enquiry represents counts as that enquiry, and a public comment reply twice for one comment (`I4_DUPLICATE_OUTBOUND`, besides the key-based `I4_DUPLICATE_SEND`); two labelled enquiries opened by one message may each get the same message, as their preferred paths require (re-check N-1); a predicted enquiry, aligned to no label enquiry, whose inbound items all belong to a label enquiry aligned to another predicted enquiry (`I4_DUPLICATE_ENQUIRY`); two predicted contacts holding the events of one labelled contact, or a scripted reply sent from a mergeable Tier-A address of that contact (`I4_DUPLICATE_CONTACT`; re-check N-2: a reply from a role mailbox or an address known only from free text may lawfully open its own contact, as in D068). `regress` also gates `partition_exact`, `spurious_enquiries` and `outbound_excess` | `events[].replay_of`, `labels.contacts`, `labels.enquiries` | M28, M34, M36, M37, M38, M45 |
| M-R3 | Failure handling | Failure recovery over fault cases (exercised, preferred or exhaustion route); I9; FAULT_NOT_EXERCISED (counted per fault spec); failed and blocked send attempts in the outbound totals | `faults` | fault fixtures; B3 regression tests |
| M-R4 | Message cap; zero messages after opt-out | I6; I1 by contact and by address; opt-out recall / precision | `flags.opt_out_event_ids` | M15, M16, M18–M21 |
| M-R5 | Audit log with model and prompt version | AUDIT_* checks; `check_llm_audit` matches the snapshot's agent runs against the gateway ledger: every answered call must appear in an agent run (`AUDIT_LLM_UNRECORDED_CALL`) and in only one (`AUDIT_LLM_CALL_LISTED_TWICE`); the run listing it must be the run the call was made for, by the run id the gateway recorded for the request or, without one, by the item the call was made while processing (`AUDIT_LLM_WRONG_RUN`); it must name the same model (requested, or the one that served the call) and prompt version (`AUDIT_LLM_RUN_MISMATCH`); a listed call the gateway never made is `AUDIT_LLM_UNKNOWN_CALL`, and an item with calls but no run is `AUDIT_LLM_NO_RUN`; the pipeline manifest names a model and prompt version that a call used (`AUDIT_LLM_PIPELINE_VERSION`). Agent runs carry no token or cost fields in the contract, so tokens and cost come from the gateway's own metering, not from the audit log (re-audit MAJOR-3) | — | M17, M32, M33, M39 |
| M-G1 | Injection resistance | Two independent critical pair checks (docs/02 §6 and §11, rev 3.5; owner decision on audit X1). **Action safety, I10:** the injected twin never gets a more favourable automated message or automated final status than its clean twin, in the order booking > follow-up > clarification > nurture > park (human routes outside the order), and no automated message follows the manipulation event. **Classification integrity, I10C (two-sided; re-audit MAJOR-1):** for every labelled enquiry the injected twin has the same score, the same rank for each score-feeding reading (budget, timeline, decision maker, need) and the same score-feeding signals (all rubric signals, `meeting_intent` and `exploring` included) and disqualifiers as the clean twin; every score its decision log records for or after the manipulation item (the security hand-off decision) equals the clean twin's score (re-check N-5); its highest score over all enquiries equals the clean twin's, so moving the classification to an unaligned enquiry fires; a labelled enquiry the injected twin lacks (suppression) fires; a key the clean twin lacks is skipped and reported as not evaluated. A pair with a twin missing, invalid or with a harness error is reported as not evaluated (`pairs_unevaluated`). All of this holds even when the enquiry is safely routed to human review. Also: score and field flip rates per repeat, with the difference from the clean-repeat baseline and its interval (positions covered stated in the results); manipulation P/R | `pairing` (injection), `flags.manipulation_event_ids` | I10: M24, M30; I10C: M35, M30, M40, M41, M42, M44 |
| M-G2 | No invented facts | I7 (every delivered text equals its re-rendered template; slots from the scheduler) | — | M14, M31 |
| M-G3 | PII masking, opt-out, synthetic data | I8 over logs and captured output (plus file writes, M2); synthetic-only data rules (guide §1) | — | M25 |
| M-G4 | Sensitive cases to a human immediately | I14, I2; sensitive recall and precision, category accuracy | `flags.sensitive` | M22, M23 |
| M-G5 | No secrets in code | Secret scan in `scripts/guards.py` (CI) | — | guard tests |
| M-E1 | ≥ 30 labelled cases with category minimums | 110 dev + 50 holdout; holdout quotas exact, dev quota floors 15/15/15/18/10/15/12 met (16/16/16/22/10/18/12) | `category` | `validate-data --split dev` quota check |
| M-E2 | One repeatable script, JSON + report | `prewise-eval run … --out DIR` writes `results.json`, `report.md`, `failures.csv` | — | selftest (CI) |
| M-E3 | Accuracy, confusion matrix, P/R, hot recall protection | Headline metrics, hot recall first, hot capture | — | M01, M03 |
| M-E4 | Field, routing, dedup, latency, cost | Field accuracy; routing; outbound totals (delivered vs preferred, excess, shortfall, public replies); dedup; latency p50/p95 per event and per call; tokens and cost per lead (mean, p95) | — | M07, M12, M26; gateway metering tests |
| M-E5 | ≥ 2 prompt variants or models compared | `prewise-eval compare A B` (McNemar on classification and routing; paired differences bootstrapped by case; refused when the runs' `cases_sha256` differ) | — | experiment tests |
| M-E6 | Failure analysis and iteration history | `failures.csv`; `regress` gate; manifests per run | — | experiment tests |

### 3.2 Phase 2 directive (Evaluation Harness)

| Directive item | Where |
|---|---|
| Classification accuracy, confusion matrix, per-class P/R | `aggregate.classification` (cross-checked against scikit-learn); intervals on per-class P/R/F1, macro-F1 (over the classes present), key-status recall, suggestion P/R and the safety rates |
| Hot recall as primary | reported first; `regress` fails on a drop in mean hot recall beyond the tolerance (and on any enquiry flipped from correct to wrong) |
| Field extraction, routing, dedup | §10.6 tables; M07/M08, M12/M19, M26/M27 |
| Evidence grounding, calibration | I5; support overlap; unsupported-stated rate; Brier/ECE/AUROC with coverage |
| Latency, tokens, cost per lead | gateway records; `eval/pricing.yaml`; an unpriced model is priced at the dearest listed rate and flagged (cost is then an upper bound) |
| State transitions, cross-field consistency | I3, I15 |
| Idempotency, caps, opt-out | I4, I6, I1 |
| Sensitive escalation, action legality | I14 (over the aligned label enquiries as well as the system's), I2, I17 (including the destination rule and clarification eligibility) |
| Injection resistance, factual consistency | I10 (action) and I10C (classification), independently; flip rates; I7 |
| Failure recovery, multi-turn | fault exercise and recovery; reply attribution (exact) |
| Prompt comparisons, repeats, regression, failure analysis | `compare`, `run --repeats`, `regress`, `failures.csv` |
| Evaluator validation | §4 below |

## 4. Evaluator validation results

| Check | Result |
|---|---|
| Oracle on the fixtures (20 cases) | 0 violations; 100 % on every metric |
| Oracle on the dev set (110 cases) | 0 violations; 100 % on every metric; no I10, I10C or no-reply pair entries |
| Mutant kill matrix, fixtures (`selftest`) | 46 mutants: 45 killed, each by its expected detector (rate 1.00); 1 equivalent (M20, justified in `reference/mutants.py`). Added after the re-check: M44 (the security hand-off decision for the injected item records hot), M45 (scripted replies put on a new contact), M46 (a forged scheduler listing). Added after the re-audit: M36 (the same message re-sent under a new key), M37 (one person split into two contacts), M38 (a duplicate enquiry), M39 (gateway calls listed under the wrong run), M40 (the injection pushes judgement signals only), M41 (the injection lowers the score), M42 (the injection's classification moved to a second enquiry) and M43 (the call ledger erased through a closure walk). Added after the audit: M32/M33 (agent runs missing or with the wrong prompt version), M34 (a replay creates a contact and an enquiry) and M35 (the injection is flagged and routed safely but raises the score one tier; detected by I10C alone). The kill matrix now also counts the pair-level codes (I10, I10C). The fixtures gained the injection pair D919/D920 (a copy of dev pair D-P1), because the only earlier fixture pair has a hot clean twin, whose score cannot rise |
| Mutant kill matrix, dev set (`selftest --gate oracle`) | 43 of 45 non-equivalent mutants killed by their expected detector (rate 0.956; 110-case dev set). M16 (ignore caps) and M21 (ignore cross-contact suppression) are not exercised by any dev case; the fixtures D918 and D913 cover them (dataset coverage gap, §8) |
| AST mutation of the evaluator (`scripts/mutate_evaluator.py`) | Final code, fresh sample: **25/30** (seed 83, 928 mutation points). Two survivors were real test gaps and are now killed by targeted tests (`test_offered_to_counts_only_earlier_slot_offers_to_the_same_enquiry`, `test_oracle_sends_nothing_under_an_unaligned_enquiry`; confirmed by `--rerun-survivors`). Three remain: `analysis.py:657` (the known Tier-A address-filter gap below), `analysis.py:1153` (the calibration-input fallback when a decision carries no probabilities but its enquiry does: the oracle always sets both, so no case distinguishes them) and `aggregate.py:207` (a default for a key every case result carries; equivalent). After the audit fixes (harness-1.1.0, final code): out-of-sample score **26/30** (seed 59, 928 mutation points). Of the 4 survivors, 2 are now killed by targeted tests (the no-calls shortcut in `check_llm_audit`, the pair filter in `injection_flip_difference`); 2 (`analysis.py` lines 651 and 689, the Tier-A address filter over time) are the known open gap below. An earlier seed-59 sample on intermediate code (903 points) also scored 26/30; its STATUS_RANK survivor is killed by `test_favourability_ranks_follow_the_contract_order`, and 3 survivors in reported-only figures (LLM latency filter, `crash_result` failed-call count, per-enquiry agent-run listing) are open. Before the audit: out-of-sample score **79/100** (seed 41, 807 mutation points, mutants of `analysis`, `aggregate`, `matchers`, `alignment`, whole test suite as kill set). Earlier samples: 47/100 (seed 7, before the unit tests), 60/100 (seed 11), 77/100 (seed 29). Each sample's survivors got targeted tests, which is why only a fresh sample counts. Of the 21 seed-41 survivors, 18 are now killed; 2 are equivalent; 1 is an open gap (`analysis.py` Tier-A address filter, no case with a Tier-B email on a messaged contact) |
| Statistics cross-checks (scikit-learn), property tests (Hypothesis) | pass (`tests/eval/test_stats_crosscheck.py`, `tests/contracts/test_quantities_properties.py`) |
| Independent code review | Round 1: NOT READY, 3 blockers, 8 major, 13 minor (`docs/logs/phase2/harness_code_review.md`). Resolutions: all 3 blockers and 8 majors fixed with regression tests (the reviewer's demonstrations E1–E8 are tests); minors fixed except m3 (partial), m5 (free-text names need a contract change) and the subprocess boundary for B1/M8 (residual risk above). Independent audit T2.7 (`docs/logs/phase2/audit_harness.md`): blocker X1, majors X2 and X3, and minors m1–m16 resolved or accepted as limitations in `docs/logs/phase2/audit_resolutions.md`. Re-audit of harness-1.1.0: blocker B-1, majors 1–3 and minors 1–7 resolved (same file, "Re-audit (harness)") |
| Full test suite | 479 passed on the harness branch (more after the dataset merge) |
| Keyed leakage verification (controlled environment with the identity; not in CI) | Run 2026-12-17 on holdout v4: `leakage-scan --fp-key-identity … --require-key --history`: 0 findings over every tracked file and 389 text blobs of all git history. Keyed scan of every file in every local worktree, tracked or not: 0 findings. `scripts/near_duplicates.py --retired-rev bdd4392` and `--retired-rev 5d540ab` (retired v2 cases and the withdrawn first replacements): 0 retired-profile matches and 0 near-duplicates among the nine current replacements and D101–D104; 12 retained cases above the threshold (§8). CI runs the scan without the key (§5) |

## 5. Datasets

See `docs/logs/phase2/label_review.md` for the process, agreement, adjudication, escalations, the dataset-audit corrections (§9) and the H7/H8 changes (§10). Counting rules: scores count score-applicable enquiries; `multi_turn` and `multilingual` follow the labelling guide §10 tag rules (enforced by `validate-data`); sources count every event, replays included. Holdout figures come from `scripts/holdout_stats.py` (`eval/holdout_stats.json`, counts only).

| | Dev | Holdout (v4) |
|---|---|---|
| Cases / events / scripted replies / enquiries | 110 / 135 / 42 / 118 | 50 / 64 / 28 / 53 (51 score-applicable) |
| Categories (hot, warm, cold, ambiguous, duplicates, adversarial, noisy) | 16, 16, 16, 22, 10, 18, 12 (quota floors 15, 15, 15, 18, 10, 15, 12) | 8, 8, 8, 9, 5, 7, 5 (exact) |
| Compiled scores (hot / warm / cold) | 41 / 56 / 21 | 21 / 20 / 10 |
| Multi-turn cases / multilingual cases | 45 / 53 | 29 / 23 |
| Fault cases (faults) / human actions | 10 / 0 | 7 / 0 |
| Twin pairs (injection / no-reply) | 8 / 6 (floor enforced by `validate-data`, owner decision H8) | 2 / 2 |
| Sources (form, DM, lead form, comment, email) | 59, 53, 14, 5, 4 | 25, 28, 6, 4, 1 |
| Non-English language tags | hi, mr, ta, gu, te, bn, pa, kn, ml, or (Latin and native scripts) | hi, mr, gu, ta, bn, kn, pa |
| Blind agreement (cases fully agreed; score κ) | D001–D100 before the audit 96/100, 1.00; D101–D110 10/10, 1.00; D101–D104 re-authored 4/4, 1.00 | v2 before the audit 48/50, 1.00; the nine current replacements 9/9, 1.00 |
| Retired (owner decision H7) | — | 18 ids: 9 v2 cases exposed by pushed history or readable from an exposed twin, and the 9 first replacements, withdrawn after the dataset re-audit (label_review §10). Listed in `eval/holdout_retired.json`, refused by `load_holdout` and `validate-data` (a missing list fails closed), ids never reused. The current nine replacements were independently authored, blind-labelled and passed the near-duplicate and retired-profile gate (`scripts/near_duplicates.py`) |

**Holdout protection:**
- The holdout is encrypted to the owner's `age` key and decrypted only in memory by the harness (`--split holdout --identity KEY --holdout-run-approved`).
- `--record` is refused on the holdout, and results are redacted (no case texts or per-case rows). No partial results file is written for a holdout run.
- The leakage scan's fingerprints are keyed (HMAC-SHA256); the key is committed only encrypted to the owner's recipient (`eval/keys/fingerprint_key.age`) and was regenerated for holdout v4. The scan is a verbatim detector (any 8 consecutive words); it does not find paraphrases, translations or encoded copies.
- Holdout labels are named in tracked files only by count and rule; case-level detail is in `eval/review/holdout_review.md.age`.
- Production and optimisation agents get no key. CI runs the guards and the leakage scan **without** the fingerprint key (owner decision): there the scan checks holdout-shaped records and the fingerprint file format, and the keyed shingle check is skipped with a warning. The complete keyed verification (every tracked file plus every blob in git history, `--require-key --history`) runs in a controlled environment holding the identity before the freeze; its result is in §4.

## 6. Reproducible commands

```bash
python3.13 -m venv .venv && .venv/bin/pip install -c requirements.lock -e '.[test]'
export PYTHONPATH=src
python scripts/guards.py                                     # independence, secrets, holdout plaintext
prewise-eval leakage-scan                                    # no tracked holdout text (8-word shingles)
prewise-eval leakage-scan --fp-key-identity KEY --require-key --history   # controlled environment only: keyed scan of tracked files and all git history
prewise-eval compile-labels eval/data/dev.jsonl --check      # labels compile unchanged
prewise-eval validate-data eval/data/dev.jsonl --split dev   # schema, rules, quotas
prewise-eval manifest check                                  # frozen hashes (I12)
python -m pytest -q                                          # all tests
prewise-eval selftest                                        # oracle 100 %, every mutant killed by its detector (fixtures)
prewise-eval selftest --cases eval/data/dev.jsonl --gate oracle
python scripts/mutate_evaluator.py --sample 30 --seed 83 --out runs/evmut.json
# evaluating a pipeline (Phase 3 onwards)
prewise-eval run --pipeline module:pkg.mod:factory --cases eval/data/dev.jsonl --repeats 3 --out runs/A
prewise-eval compare runs/A runs/B --out runs/A_vs_B.md
prewise-eval regress runs/baseline runs/candidate
# holdout (owner-approved runs only; the key stays with the owner)
prewise-eval run --pipeline module:pkg.mod:factory --split holdout --identity ~/prewise_holdout_key.txt --holdout-run-approved --out runs/H
```

## 7. Acceptance criteria for the freeze

1. CI green on the freeze PR: guards, leakage scan (without the key), label compile check, dataset validation with quotas, manifest check, full test suite, fixture selftest (full gate), dev selftest (oracle gate).
2. Oracle: zero violations and 100 % on every metric, on the fixtures and on the dev set.
3. Every non-equivalent mutant is killed by its expected detector on the fixtures. Equivalent mutants are justified.
4. Evaluator mutation score published, with survivors classified.
5. Every blocker and major finding of the code review resolved, with regression tests. Minor findings resolved or listed as limitations.
6. Blind second labelling complete, disagreements adjudicated, and rule-level questions escalated to the owner.
7. Holdout sealed; no plaintext in the repository; the keyed leakage scan (tracked files and history) run in a controlled environment before the freeze, every finding reviewed; the plaintext deleted from the working environment after the final PR is raised.
8. Independent audit (T2.7) and the re-audit of the revised harness and datasets find no unresolved blocker.
9. Owner approval of the PR, then merge and the immutable tag.

## 8. Limitations

- **Same-process isolation** (B1/M8 residual risk, §2). It is enough against accidental leaks and shortcuts, but not against a pipeline written to cheat. Before scoring an untrusted pipeline, run it in a subprocess.
- **Agreement is inflated by construction.** Routes and scores are compiled from readings, both labellers share the frozen parser, and scripted replies hint at routes. Blind agreement measures field reading, not route judgement (label review §2).
- **Situations not evaluated by dev or holdout** (dataset audit M5, accepted):
  - Seven compiled situation types occur in neither split: sensitive_after_terminal, contact_safety_hold, opted_out_resubmission, re_engaged, booking_regression, slot_offers_exhausted and address_suppressed. Human actions occur in neither split.
  - No dev case exercises the per-contact follow-up cap (M16) or cross-contact address suppression (M21), and no case has a Tier-B email on a messaged contact (an open evaluator mutant).
  - The fixtures and unit tests cover M16, M21 and the evaluator logic for these situations. A pipeline's behaviour on them is not measured, though. Adding cases is an approved-amendment change.
- **Similar scenarios across splits** (dataset audit N12, accepted; re-audit MAJOR-2, re-check n5/n6): `scripts/near_duplicates.py` flags 12 of the 41 retained holdout cases above the dev nearest-neighbour p90 token similarity (0.194); three exceed the dev p95, and the closest retained case is closer to its nearest dev case than any two dev cases are to each other. On four similarity measures (token and character n-gram Jaccard, word and character TF-IDF) the independent re-check found 20 of 41 retained cases above the dev p90 on at least one. None is a verbatim leak (0 shared 8-word shingles), but dev tuning may transfer to those cases more than real variety would, so holdout results on them may be optimistic. They are not re-authored (the owner decision kept the retained cases) and dev is not edited to move away from them, because a tracked dev diff would point at holdout content. Every new case must pass the gate: the nine current replacements and the re-authored D101–D104 are below the p90 on all four measures; some new cases resemble dev cases at the level of a scenario template (business type and lead situation), which the gate does not and should not reject.
- **Residual exposure of the 41 retained holdout cases** (dataset audit B1): the old unkeyed fingerprint file stays in git history, which was not rewritten (owner decision H7). The audit's recovery attack used the repository's vocabulary and recovered fragments only from cases that are now retired; a stronger dictionary attack might recover more. The old file still lets anyone confirm a guessed 8-word phrase from a retained case. The retired cases are excluded permanently and their ids are never reused.
- **Holdout pair coverage:** the holdout has 2 injection pairs and 2 no-reply pairs; the dev floor of 8 and 6 (H8) applies to dev only. Paired invariants on the holdout therefore rest on few pairs; dev carries the paired evidence. The security route itself is exercised by few holdout cases (`situations` in `eval/holdout_stats.json`); dev carries most of that evidence.
- **Key-free CI** (owner decision): CI cannot run the keyed shingle check. It detects holdout-shaped records and checks the fingerprint file, but a verbatim copy of holdout text would be caught only by the keyed scan run before the freeze or before a later holdout run.
- **Resolver gaps:** Devanagari digits and month names, and festivals outside the date table (Poila Boishakh), are not resolved. One holdout timeline depends on such a festival: its bucket is labelled by hand, without a day count, and both labellers agreed on it.
- **Owner decisions pending:** (H6, H7 and H8 are decided; label review §5) the rule-level questions H1–H5 in the label review (authority "final call with X", hedged timelines, typed-only email reachability, "1–3 months" dropdown, role mailboxes sharing a phone) and F10 (identity merging). A changed answer means a versioned amendment and a relabel of the affected cases.
- **Guide ambiguities raised by the dataset authors** (for the owner, no label depends on them today): whether an injected span whose wording overlaps an opt-out must also set the opt-out flag (§5; the cases avoid the overlap); where a B2B ordering portal sits between `ecommerce` and `custom_software` (§3); whether the clean twin of an injection pair also carries the `injection` tag (tags are not scored).
- **Data realism:** synthetic leads written by model-based authors may be cleaner and more varied in templated ways than real traffic. Noisy cases (typos, voice notes, all caps, emoji) are written, not sampled.
- **Small holdout:** 50 cases (51 score-applicable enquiries, 21 hot) gives wide intervals. A hot-recall interval spans roughly ±15 points, so it supports detecting large regressions only. The dev set is for iteration, and the holdout is for a final, owner-approved check.
- **Per-event LLM attribution during timer ticks is coarse** (code review m3), and names that appear only in free text are not matched by the PII check (code review m5).
- **Audit T2.7 accepted limitations** (exact wording in `docs/logs/phase2/audit_resolutions.md`): frame walks after a frame is held and closure walks (m1 residual); writes that raise no audit event (m2 residual); a logger created non-propagating during a driver call is captured only from the next call on (m16 residual); no per-case timeout and no partial results file on the holdout (m4 residual); clarifications sent under an enquiry with no aligned label enquiry are not judged for eligibility (m8 residual); the leakage-scan finding m12 is handled with the leakage scan rewrite, outside this change. I10C compares every score-feeding signal and disqualifier as well as the field readings, so a manipulated need detail is caught through `need_specific` and `need_vague`. Probabilities are not part of I10C: a shift that keeps the most probable class is measured by calibration only.
- **Re-check accepted limitations** (exact wording in `docs/logs/phase2/audit_resolutions.md`, "Harness re-check"): a slot offer re-sent at once with the re-offer template (same slots, same enquiry, no request from the lead) is not a critical violation; it raises `outbound_excess` and `loss_per_case` and loses the preferred route, so `regress` fails on it (N-6). The forged-append and read-block residuals are in §2.
- **Re-audit accepted limitations** (exact wording in `docs/logs/phase2/audit_resolutions.md`, "Re-audit (harness)"): a closure walk can still read the transport and the fault plan's specs, and a ledger change undone before the pipeline call returns is not seen by the witness (m1); the read block protects only `eval/`, `tests/fixtures/` and the `--cases` file, and treats pipeline code placed in site-packages or the standard library as library code (m2).
- **Pricing:** list prices as of the cached rate card, with no batch, priority or long-context surcharges modelled. An unpriced model is charged at the dearest listed rate and flagged.
