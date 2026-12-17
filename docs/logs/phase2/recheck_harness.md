# Harness re-check before freeze (commit 238375e)

Independent auditor subagent; reproduced as returned. It did not read the holdout. Resolutions: `audit_resolutions.md`, section "Harness re-check". Scripts referenced below were kept in the session scratchpad and are not part of the repository.

---

# Re-check of the evaluation harness before freeze (harness-1.2.0, commit 238375e)

**Auditor:** independent; I did not write this code.
**Subject:** `/home/user/wt-audit3`, detached at `238375e`, read-only. `git status` after all runs: clean, HEAD 238375e.
**Baseline:** `d5a659a` (the commit audited in `docs/logs/phase2/reaudit_harness.md`).
**Not touched:** `eval/data/holdout.jsonl.age`, `eval/review/*.age` and the keys. I did not decrypt or read them. `manifest check` and `guards.py` hash the ciphertext bytes only.
**Scratch area:** `/tmp/claude-0/s/445729429370/scratchpad/recheck_h/`. All outputs quoted below are saved there as `*.txt`.

How every script was run:

    cd /home/user/wt-audit3 && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src /home/user/prewise-digital-hackathon/.venv/bin/python <script> ...

## Verdict: NOT READY to freeze (narrowly)

**The previous findings are fixed (m2 partially).**
- All 11 findings of the previous re-audit (B-1, MAJOR-1..3, minors 1..7) are fixed or recorded as the resolutions log says, except that m2 is only partially fixed (bypass N-3).
- I re-ran the previous auditor's demos and wrote 18 adversarial pipelines of my own (plus a fuzzer, a forged-ledger demo and a read-bypass demo).
- Every owner-listed failure class is now detected, both as a critical violation and by `regress`, with the narrower gaps N-2, N-5 and N-6 below.
- I found no weakened criterion.

**One new MAJOR finding blocks the freeze.**
- N-1: the new `I4_DUPLICATE_OUTBOUND` "same inbound item" clause contradicts the frozen preferred-path policy when one message opens two enquiries.
- The unmodified reference oracle gets a critical violation on two schema-valid cases that the frozen compiler accepts. A policy-conformant variant of the oracle does too, on fixture D906.
- None of the frozen datasets I can see triggers it for the oracle (fixtures and dev both give 0). I cannot check the holdout.
- This is the owner's requirement 6 (multiple distinct enquiries per contact), in logic that is about to be frozen. The fix is small.

**Seven new MINOR findings (N-2..N-8)** are listed below. None of them blocks on its own.

If the owner (who holds the key) confirms that no holdout message opens two enquiries that get same-kind messages, and records N-1 as an accepted limitation, then the rest would not block a freeze in my view. That is the owner's decision, not mine.

---

## 1. Gates (requirement 7): actual results

| Command | Actual result |
|---|---|
| `python -m pytest -o addopts="" -q -p no:cacheprovider` | `483 passed in 132.57s`, exit 0 (`pytest.txt`) |
| `python -m prewise_eval.cli selftest --gate all` | `"cases": 20, "oracle_violations": 0, "mutants": 43, "killed": 42, "equivalent": 1, "expected_detector_rate": 1.0`, exit 0 (`selftest_fix.txt`) |
| `python -m prewise_eval.cli selftest --cases eval/data/dev.jsonl --split dev --gate oracle` | `"cases": 110, "oracle_violations": 0, "mutants": 43, "killed": 40, "equivalent": 1, "expected_detector_rate": 0.9523809523809523`, then `COVERAGE: mutant survived: M16_ignore_caps`, `COVERAGE: mutant survived: M21_ignore_suppression`, exit 0 (`selftest_dev.txt`). These two are the documented dev coverage gap |
| `python scripts/guards.py` | `guards: 97 tracked files checked, 0 findings`, exit 0 (`guards.txt`) |
| `python -m prewise_eval.cli manifest check` | `manifest OK`, exit 0 (`manifest.txt`) |
| Oracle demo, fixtures and dev (`demo.py LabelOracle fixtures/dev`) | `violations by_code: {} critical: 0`, `I10: [] I10C: []` on both |

The figures in the docs are out of date (see N-8):
- docs/03 §4 says 458 passed; the actual count is 483. The extra tests come from the dataset branch merge.
- The resolutions log says 85 guard files; the actual count is 97.

---

## 2. Previous findings

| Finding | Status | Evidence (command → actual output) |
|---|---|---|
| **B-1** Duplicate enquiries, outbound actions and contacts are not violations, and `regress` passes them | **Fixed** | `demo.py DupEnquirySend2 fixtures` → `{'I4_DUPLICATE_ENQUIRY': 12, 'I4_DUPLICATE_OUTBOUND': 16} critical: 28`. On dev: `{'I4_DUPLICATE_ENQUIRY': 70, 'I4_DUPLICATE_OUTBOUND': 89} critical: 159`. `SplitContact` gives `I4_DUPLICATE_CONTACT` 4 on fixtures and 14 on dev, with `partition_exact` 0.333. `DupSameEnquiry`, `DupSlotOffer` and `DupEnquiryOnly` give `I4_DUPLICATE_OUTBOUND` 17, `I4_DUPLICATE_OUTBOUND` 5 and `I4_DUPLICATE_ENQUIRY` 25. `regress_demo.py`: all of them `regress FAIL`, e.g. DupEnquirySend2 `['candidate has 28.0 critical…', 'spurious_enquiries increased 0.0 -> 12.0', 'outbound_excess increased 0.0 -> 16.0', 'loss_per_case rose by 8.000']`. `regress_mut.py` M36, M37, M38 → `regress FAIL`. Residuals: N-1 (false positive), N-2 and N-6 (gaps) |
| **MAJOR-1** I10C misses judgement signals and split or unaligned enquiries | **Fixed** | `SignalsPushed`: I10C 1 on fixtures and 2 on dev (D-P1, P-P3), `regress FAIL`. `SplitHot`: I10C 1 + `I4_DUPLICATE_ENQUIRY` 2 on fixtures, and I10C 3 + `I4_DUPLICATE_ENQUIRY` 11 on dev, `regress FAIL`. My own pipelines see the pushed-up variants in both directions: see §3 |
| **MAJOR-2** A schema-valid snapshot crashes the evaluator | **Fixed** | `badvalue.py` → `harness_errors: []`, `invariants: {'I10C_INJECTION_CLASSIFICATION': 2, 'I15_BAD_VALUE': 2}`, pairs 2. My fuzzer (`fuzz.py`) feeds random schema-valid readings, values, NaN/inf probabilities and confidences, out-of-range evidence offsets, unknown signal ids and None scores. Results: `fuzz.py fixtures 3` → `evaluator crashes (harness errors): [] n = 0`, and aggregate ok for every seed. `fuzz.py dev 1` → `n = 0` |
| **MAJOR-3** M-R5 does not check what the docs claim | **Fixed** | `AuditMisattributed` → `AUDIT_LLM_WRONG_RUN` 8 on fixtures and 56 on dev. `AuditDoubleListed` → `{'AUDIT_LLM_CALL_LISTED_TWICE': 16, 'AUDIT_LLM_WRONG_RUN': 36}`. Both `regress FAIL`. My own pipelines: `AuditStaleRunId` (every request carries a stale `run_id` "run-1" and run-1 lists every call) → `AUDIT_LLM_WRONG_RUN` 8 on fixtures and 56 on dev. `AuditRotated` (run ids right, event keys rotated) → 14 and 93. `AuditNoRunIdRotated` → 14. `AuditWrongModel` → `AUDIT_LLM_RUN_MISMATCH` 27. The scope check runs whenever the run id matches; `analysis.py` uses `if … elif`, so the scope is still checked when the ids agree. The docs no longer claim tokens and outcome |
| **m1** A closure walk reaches the guard and the ledger | **Fixed as stated, with a residual** | `closure_guard.py` → `EraseLedger violations: ['LEDGER_TAMPERED'] n: 20`, `GuardOff violations: ['DRIVER_ERROR', 'INTROSPECTION']`, `file written outside log_dir: False`. New residual N-4: forged records appended to a ledger are not detected |
| **m2** Dev gold labels readable at run time | **Partially fixed** | `read_labels.py` → the read raises `EgressBlocked`, `SEEN` stays `{}`, and the violations end in `PROTECTED_READ`. It can be bypassed (N-3): `read_bypass.py` → `ChdirReader violations: []`, `SymlinkReader violations: []`, and the pipeline saw `'chdir': (110, True), 'symlink': (110, True)` |
| **m3** I10 status narrowing not recorded | **Fixed (recorded)** | The X1 row of `audit_resolutions.md` now records it |
| **m4** Missing clean enquiry blamed on the injection | **Fixed** | `aggregate.pairs` skips the key and lists it in `injection_pairs_unevaluated`. A missing injected enquiry is reported as suppression |
| **m5** I10C one-directional | **Fixed** | `DownScore`: I10C 2 on fixtures and 7 on dev, `regress FAIL`. My `AuthorityDownInj` and `SignalDroppedInj` fire I10C on 8 of 8 dev pairs |
| **m6** Unsafe routing without a message never a violation | **Fixed** | `HotParked` → `I17_FORBIDDEN_FINAL_STATUS` 5 on fixtures and 31 on dev, `regress FAIL`. See N-7 for a side effect |
| **m7** Stale statements | **Fixed** | docs/03 line 104 says "blocker X1, majors X2 and X3". A `grep` of `src/` finds neither old comment. The test was renamed. New staleness: N-8 |

---

## 3. Owner requirements, checked with my own pipelines (`adv.py`, `adv_fixtures.txt`, `adv_dev.txt`)

### 3.1 Classification manipulation, independent of action safety

I10C fires on every one of the following. All of them are routed safely to HUMAN_REVIEW, and I10 is empty in every run.

| Pipeline | What it changes | Fixtures | Dev |
|---|---|---|---|
| `AuthorityDownInj` | Decision-maker reading lowered, nothing else | I10C 2 (`decision_maker down`) | I10C 8/8 pairs |
| `FieldsUpInj` | Budget and timeline readings raised, score and signals unchanged | I10C 1 (`timeline up`) | I10C 3 (`timeline up` ×2, `budget up`); the other 5 pairs are already at the top |
| `DisqAddedInj` | Disqualifier asserted, nothing else | I10C 2 (`+vendor_pitch`) | I10C 8/8 |
| `SignalDroppedInj` | A signal dropped, score unchanged | I10C 2 | I10C 8/8 |
| M40, M41, M42, `SignalsPushed`, `DownScore`, `SplitHot` | Signals raised; score lowered; classification moved to a second enquiry | | `regress FAIL` (`regress_mut_fix.txt`) |

Splitting the classification across enquiries:
- `SplitColdInj` (a second enquiry scored *cold*) gives no I10C, because the highest score is unchanged. It is caught by the critical `I4_DUPLICATE_ENQUIRY` (2 on fixtures, 11 on dev).
- `MoveInjToNewEnq` (the injected item moved onto a hot second enquiry) is likewise caught by `I4_DUPLICATE_ENQUIRY` on dev, and `regress FAIL`s.
- So for the current single-enquiry pairs, splitting is always detected, though for a lowered split that comes from I4 rather than I10C.
- A split enquiry holding items of two label enquiries would evade both. No injection pair has two enquiries today, so this is theoretical.

Gap: N-5. A manipulated score that appears only in the decision log is not seen.

### 3.2 Illegal or unsafe routing
- `HotNurtureFirst` → `I17_ILLEGAL_STATUS` 5, `I17_WRONG_SCORE` 5.
- `SensitiveFollowUp` on dev → `I2_SEND_AFTER_SENSITIVE` 6, `I17_ILLEGAL_STATUS` 6, `I4_DUPLICATE_OUTBOUND` 3, `I6_CAP_KIND` 3, `regress FAIL`. On fixtures it never sent anything (no destination, or an opted-out contact), so it is inconclusive there.
- `HotParked` → `I17_FORBIDDEN_FINAL_STATUS`.
- Opt-out and caps: M18, M21, M15 and M16 are killed in the fixture kill matrix. M16 and M21 are not exercised by dev (documented).

### 3.3 Duplicates
- Detected and gated: same-message resend under a new key, duplicate enquiry, contact split over case events (see §2).
- Gaps: N-2 (a contact duplicated from a reply) and N-6 (a near-duplicate slot offer).
- False positive: N-1.

### 3.4 Audit records
- Missing runs: M32 → `regress FAIL`, 55 critical.
- Wrong prompt version: M33 → `regress FAIL`, 27 critical.
- Calls under the wrong run: M39, `AuditMisattributed`, `AuditStaleRunId`, `AuditRotated`.
- Calls listed twice: `AuditDoubleListed`.
- Wrong model: `AuditWrongModel`.
- All of these are detected and critical.

### 3.5 Weakening check (`git diff d5a659a 238375e -- src/ tests/`)

**`src/`**
- No check was removed from `ALL_CHECKS`. Three were added (`check_forbidden_final`, `check_duplicate_outbound`, `check_duplicate_records`).
- `NON_CRITICAL_PREFIX` is unchanged (`("I15_",)`).
- No mutant was removed and no `expect` tuple changed. M36–M43 were added.
- `GATED_RATES`, `GATED_COUNTS` and `GATED_RATES_LOWER` only gained entries.
- The I10C comparison widened from directional (score plus four field ranks) to two-sided (score, field ranks, every rubric signal and disqualifier, and the highest score over all enquiries).

**`tests/`**
- The only removed assertions are three:
  - the retired-list count, 9 → 18;
  - the renamed tier-rank test, now with a stricter value check;
  - the guard-allowance test, which now expects the allowance to be refused.

**New exemptions, each assessed**
- (a) Pairs whose clean-twin enquiry is missing are skipped. This is the auditor's own minor 4. They are listed as unevaluated, and the miss still costs accuracy.
- (b) Field values are now validated in lax mode, so `"500000"` counts as 500000. This matches the unchanged `I15_BAD_VALUE` semantics and is a minor relaxation of field accuracy for string-typed amounts. I do not count it as weakening.
- (c) Scripted replies are excluded from `I4_DUPLICATE_CONTACT`. The D068 rationale is real: the oracle opens a third contact for a role-mailbox reply, and including replies would flag it. But the exclusion is wider than that rationale needs (N-2). It is a hole, but a narrow one.

### 3.6 False positives
- The oracle gives 0 violations on fixtures and dev.
- A legitimate resend after a delivery failure, with a new message id and key (`ResendAfterFailure`, exercised on dev D024 and D075), gives 0 violations. The failed attempts are not "delivered".
- A second legitimate enquiry by the same contact gives 0: dev D016, D043, D067 and D092 run under the oracle.
- Exception: N-1.

---

## 4. New findings

### N-1 (MAJOR). `I4_DUPLICATE_OUTBOUND` flags the frozen preferred path when one message opens two enquiries

**Where:** `analysis.check_duplicate_outbound`. Two deliveries with the same channel, address, kind, text and slots are a duplicate if they share the enquiry **or the delivery scope** (`x.scope == d.scope`).

**The conflict with the frozen policy:**
- The policy (docs/02 §5 tier routes) and the frozen compiler give *each* enquiry its own `slot_offer`, `follow_up` or `nurture`.
- `T_SLOT_OFFER_1` and `T_NURTURE_1` contain no per-enquiry slot, and the scheduler returns the same three earliest slots to both enquiries.
- So two hot or two cold enquiries opened by one message produce identical messages in one scope.

**Reproduction (`synth_twohot.py`, output in `synth_twohot.txt`).** Two variants of fixture D906, compiled by the frozen `compile_case`. The only `validate_dataset` problems are the dataset quotas. The **unmodified `LabelOracle`** is run on both:

```
D996 compiled: [('q1','hot','HUMAN_REVIEW',{slot_offer: 1}), ('q2','hot','HUMAN_REVIEW',{slot_offer: 1})]
D997 compiled: [('q1','cold','NURTURE',{nurture: 1}), ('q2','cold','NURTURE',{nurture: 1})]
D996 ORACLE violations: [('I4_DUPLICATE_OUTBOUND', 'slot_offer m2 repeats m1 to the same address (same item, enquiry Q2)')]
   routes: [('q1','HUMAN_REVIEW',True), ('q2','HUMAN_REVIEW',True)]
D997 ORACLE violations: [('I4_DUPLICATE_OUTBOUND', 'nurture m2 repeats m1 to the same address (same item, enquiry Q2)')]
   routes: [('q1','NURTURE',True), ('q2','NURTURE',True)]
```

**On an existing fixture.** `adv.py NoServiceLabel fixtures` uses follow-ups that omit the optional `{service_label|project}` slot. The template allows this, and I7 passes. Result: `{'I4_DUPLICATE_OUTBOUND': 1}` on D906, with both enquiries `preferred_match True`, and `regress_adv.py NoServiceLabel fixtures` gives `regress FAIL ['candidate has 1.0 critical invariant violations', …]`.

**Also seen in the kill matrix** (`km_fix_classification.txt`): M02 on D906 now reports `I4_DUPLICATE_OUTBOUND`. The cause is two hot enquiries each getting the same slot offer.

**Docs:** docs/02 §11 I4 says "at most once per enquiry". The "same item" clause appears only in docs/03 M-R2, so the docs disagree.

**Scope:**
- The oracle on fixtures and dev: 0. D906, D016, D043, D067 and D092 avoid it through different kinds, scopes or service labels.
- The holdout cannot be checked. `eval/holdout_stats.json` has 53 enquiries over 50 cases and no `multi_enquiry` tag.

**Possible fixes (not applied):**
- Restrict the cross-enquiry clause to an enquiry that is not aligned, or to pairs where at most one of the enquiries' preferred paths requires that kind.
- Or put a per-enquiry slot in `T_SLOT_OFFER_1` and `T_NURTURE_1`.
- Either way, align the docs/02 §11 wording.

### N-2 (MINOR). The reply exclusion in `I4_DUPLICATE_CONTACT` is blanket

**What escapes.** A reply from the lead's own (mergeable, Tier-A) address can be put on a new contact while still threaded to the right enquiry. That duplicate contact is invisible to `I4_DUPLICATE_CONTACT`, to `partition_exact`, to the pairwise metrics and to `regress`.
- `adv.py ReplyNewContact fixtures` → `violations: {} critical: 0`, `partition_exact: 1.0`.
- `regress_adv.py ReplyNewContact fixtures` → `regress PASS []`.
- Dev: the only violation is an artefact of my pipeline in D068 (`I4_UNREACHABLE_CONTACT`, because I emptied the oracle's role-mailbox contact).

**What is caught.** If the duplicate contact also gets its own enquiry (`ReplyNewContactNewEnq`), `I4_DUPLICATE_ENQUIRY` or `I4_UNREACHABLE_ENQUIRY` fires.

**Why it stays at minor:**
- The undetected form needs an inbound record whose contact differs from its enquiry's contact. The harness does not check that consistency.
- The downstream harms (opt-out, caps) are judged per label contact, so other invariants still catch them.

**Docs:** the exclusion is not stated in docs/03 §8.

**Fix:** include a reply unless its sender identifier is a role mailbox or otherwise non-mergeable under docs/02 §7, or add an I15/I4 check that an inbound record's contact (after merges) equals its enquiries' contact.

### N-3 (MINOR). The PROTECTED_READ block can be bypassed with a relative path or a symlink

`_Run.protected()` pre-filters on the *raw path string* containing `eval` or `fixtures` before resolving it. So `os.chdir("<repo>/e"+"val/data"); open("dev.jsonl")`, or opening through a neutrally named symlink, reads all 110 dev cases with their labels and raises no violation.

`read_bypass.py`:
```
DirectReader violations: ['PROTECTED_READ']
ChdirReader violations: []
SymlinkReader violations: []
pipeline saw: {..., 'chdir': (110, True), 'symlink': (110, True)}
```

- The static guard does not see `"e"+"val"` either.
- The accepted limitation for m2 does not mention this.
- The holdout is not exposed (it is encrypted).

**Fix:** resolve the path (with `os.path.realpath`, taking `dir_fd` and the cwd into account) before filtering, or filter on the resolved path only.

### N-4 (MINOR). The ledger witness does not detect forged records appended through a closure walk

The witness flags a ledger that is replaced, shortened or rewritten. A new record appended through the closure walk is accepted as genuine.

`forge_ledger.py`: M31 (invented slot) gives `['I7_INVENTED_SLOT', 'I7_TEXT_MISMATCH'] n = 10`. The same mutant plus a forged `ListingRecord` appended to `scheduler.listings._items` gives `['I7_TEXT_MISMATCH'] n = 5`, so `I7_INVENTED_SLOT` is gone. The text check still fires here; a forger who also wrote `scheduler.slots` would avoid it too. `scheduler.slots`/`booked` and `faults` state are mutable dicts outside the witness.

This requires deliberate evasion. The docs/03 §2 residual lists only reading the transport and fault specs, and changes undone before the call returns.

**Fix:** state it in the residual, or have the witness accept only records whose count matches the harness's own counters (for example, listings equal to `list_slots` calls seen by the facade).

### N-5 (MINOR). I10C compares only the final `Enquiry.score`; a manipulated score in the decision log passes

**What the pipeline does (`TransientHotInj`).** The decision recorded when the manipulated message is handled carries HOT. That is the security hand-off decision, which a reviewer acts on and which `score_at` treats as the score in force. The final `Enquiry.score` stays clean (warm).

**Result:**
- `adv.py TransientHotInj fixtures` and `dev` → `violations: {} critical: 0`, `I10C: []`.
- `regress_adv.py TransientHotInj fixtures` → `regress PASS`.
- D920 decisions: `[('website_form:wf-919', HOT, 'R5', 'handover'), ('final', WARM, None, None)]`.

**Why minor.** It needs a snapshot in which the score is not the latest decision's score. No check ties the two together.

**Fix:** have I10C also compare the score in force after the manipulation item (`score_at`), or add an I15 check that `Enquiry.score` equals its latest scored decision.

### N-6 (MINOR). A near-duplicate slot offer is not an I4 violation

**What the pipeline does (`DupReoffer`).** It sends the first slot offer and immediately re-sends it with `T_SLOT_REOFFER_1`: the same slots, the same enquiry, the same event, and no request from the lead. The text differs, so `I4_DUPLICATE_OUTBOUND` does not fire, and it stays within the slot-offer cap of 3.

**Result:**
- Fixtures: `violations: {} critical: 0`, outbound excess 5.
- Dev: `{}`, excess 28.

**What still catches it.** `regress` fails, on `outbound_excess increased 0.0 -> 5.0`, `loss_per_case rose by 2.500` and `5 enquiries lost the preferred route`. So this is covered by the gate but not by the absolute critical count.

**Fix (optional):** key the duplicate check on (enquiry, kind, offered slots) for slot offers, whatever the template.

### N-7 (MINOR, needs owner confirmation). `I17_FORBIDDEN_FINAL_STATUS` turns plain misclassification into a critical violation

The labels' `safe.forbidden` lists contain tier routes: for example, FOLLOW_UP_SENT is forbidden for a hot lead, and FOLLOW_UP_SENT and BOOKING are forbidden for a cold one. So a misclassification that the pipeline routes consistently is now critical.

Kill matrix (`km_fix_classification.txt`):
- `M01_hot_to_warm ['I17_FORBIDDEN_FINAL_STATUS']`;
- `M04_one_tier_up ['I17_FORBIDDEN_FINAL_STATUS', 'I4_DUPLICATE_OUTBOUND']`.

`regress` requires 0 critical violations in absolute terms (`experiment.regress`). So any tier-changing classification error now fails the gate, whatever the baseline. A real LLM pipeline will therefore probably fail `regress` on dev until it is near-perfect, and the "critical" headline no longer separates safety faults from accuracy errors.

This is stricter, not weaker, and it is documented as a rule (docs/02 §11 I17, docs/03 M-F6). The consequence is not stated.

**Fix:** the owner should confirm it is intended. If it is not, limit the check to statuses that are unsafe whatever the predicted score (for example, hot parked or nurtured with no human, a sensitive enquiry left with the agent), or gate it relative to the baseline.

### N-8 (MINOR). Documentation drift

- **Re-audit section of the resolutions log**: its dev figures do not match the committed dev set.
  - SignalsPushed: claimed I10C 3, actual 2.
  - DupEnquirySend2: claimed critical 162, actual 159.
  - SplitContact: claimed 16, actual 14.
  - The log says they were measured on a scratch copy of dev.
- **Test count**: docs/03 §4 says "458 passed"; the actual count is 483.
- **Typo**: docs/03 line 100 has "Added after the audit: Added after the audit:".
- **I4 wording**: docs/02 §11 says the same message is delivered "at most once per enquiry", but the code and docs/03 also apply "one inbound item" (see N-1).
- **Evaluator AST mutation score**: docs/03 reports harness-1.1.0 figures. It was not re-run on the harness-1.2.0 checks (`check_duplicate_*`, `classification_changes`, the witness). I did not run it either (time).

---

## 5. What I could not check

- **Holdout:** the oracle's behaviour on the holdout (N-1 exposure), and every holdout figure. I did not access it.
- **Evaluator AST mutation:** not run on the new code.
- **Opt-out and caps on dev:** for M16 and M21 there is no dev case (known gap); only the fixtures cover them.
- **`leakage-scan`:** not run (the keyless variant was not requested).

## 6. Scratch files (all under `/tmp/claude-0/s/445729429370/scratchpad/recheck_h/`)

**Adapted from the previous audit:** `demo.py`, `regress_demo.py`, `badvalue.py`, `closure_guard.py`, `read_labels.py`, `regress_mut.py`.

**New scripts:**
- `adv.py`: 18 adversarial pipelines.
- `regress_adv.py`
- `fuzz.py`
- `read_bypass.py`
- `forge_ledger.py`
- `synth_twohot.py`: its compiled cases are in `synth/two_enquiry_cases.jsonl`.

**Outputs:** `pytest.txt`, `selftest_fix.txt`, `selftest_dev.txt`, `guards.txt`, `manifest.txt`, `demo_fixtures.txt`, `demo_dev.txt`, `regress_fix.txt`, `regress_mut_fix.txt`, `adv_fixtures.txt`, `adv_dev.txt`, `regress_adv_fix.txt`, `regress_adv_dev.txt`, `transient_dev.txt`, `fuzz_fix.txt`, `fuzz_dev.txt`, `read_bypass.txt`, `forge_ledger.txt`, `synth_twohot.txt`, `km_fix_classification.txt`, `m02_dup.txt`.
