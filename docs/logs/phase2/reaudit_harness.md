# Re-audit of the revised harness (harness-1.1.0, commit d5a659a), verbatim

Independent auditor subagent; report reproduced exactly as returned. Resolutions: `audit_resolutions.md`, section "Re-audit (harness)".

---

# Re-audit of the evaluation harness (harness-1.1.0), commit d5a659a

**Auditor:** independent. I did not write any of this code.
**Subject:** `/home/user/wt-audit2`, detached at `d5a659a`. Baseline for the weakening check: `dbcc3ad`.
**Method:**
- I re-ran every gate.
- I read the diff `dbcc3ad..d5a659a` for `src` and `tests`.
- I built faulty pipelines as subclasses of `LabelOracle` and ran them through `run_case` → `evaluate_case` → `aggregate`, and through `run_experiment` → `regress` against the oracle.

**Scratch files:** all in `/tmp/claude-0/s/445729429370/scratchpad/reaudit_h/`.
- `demo.py <Pipeline> fixtures|dev` prints violations, pair checks and metrics.
- `regress_demo.py <P1,P2> fixtures|dev` gives the regress verdict against the oracle.
- `units.py`, `badvalue.py`, `closure_guard.py`, `read_labels.py`, `sigcheck.py`, `km_dev.py` and `regress_mut.py` support individual findings below.

Run every script from the worktree as:
`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src /home/user/prewise-digital-hackathon/.venv/bin/python <script> ...`

**What I left alone:**
- The working tree is clean after the audit (`git status`: "nothing to commit, working tree clean").
- I did not read or decrypt holdout data, keys or `eval/review/*.age`.
- I did not run `leakage-scan` or `manifest check`, because both read `eval/data/holdout.jsonl.age`.
- `scripts/guards.py`, which you asked me to run, hashes the ciphertext bytes. It does not decrypt anything.

**Verdict: NOT READY.**
- 1 BLOCKER: duplicate enquiries, duplicate outbound actions and duplicate contacts are neither detected as violations nor gated by `regress`.
- 3 MAJOR findings.
- 7 MINOR findings.
- The X1 owner ruling is implemented, critical and gated, but I10C has gaps (MAJOR-1).
- I found no removed check, lowered severity, removed mutant or test, or relaxed gate threshold. One I10 narrowing goes beyond what X1 asked for (MINOR-3).

---

## BLOCKER

### B-1. Duplicate enquiries, duplicate outbound actions and duplicate contacts are not violations, and `regress` passes them. This breaks owner-listed requirement (c).

**Evidence 1: duplicate enquiry plus a duplicate of every automated message (`DupEnquirySend2` in `demo.py`).**
- What the pipeline does:
  - It creates a copy of each enquiry that receives a follow-up, clarification or nurture. The copy holds the same inbound records.
  - It delivers every such message a second time, with the same text, to the same address, at the same moment, under the copy and with its own idempotency key.
  - The copy's history stops before any booking state, so no meeting is expected for it.
- Dev (110 cases):
  ```
  DupEnquirySend2 dev cases 110
  violations by_code: {} critical: 0
  spurious_enquiries: 71 outbound: {'excess': 91, 'delivered': 246, 'preferred': 155, 'unaligned_enquiry_messages': 91}
  accuracy 1.0  route_preferred 1.0  partition_exact 1.0
  DupEnquirySend2 regress PASS [] {'violations_critical': 0.0, 'violations_total': 0.0, 'outbound_excess': 91.0, 'loss_per_case': 8.27, ...}
  ```
- Fixtures: `regress PASS`, with outbound_excess 16 and loss_per_case 0 → 8.0.
- So 91 duplicate messages to real leads give 0 violations and a passing gate.

**Evidence 2: duplicate contacts, one person split into two contact records with the same identifiers (`SplitContact`).**
- Dev: `violations by_code: {} critical: 0`, `partition_exact` falls from 1.0 to 0.2, and `regress PASS`.
- Fixtures: `partition_exact` 0.33, `regress PASS`.

**Evidence 3: a duplicate enquiry alone (`DupEnquiryOnly`, fixtures).**
- Gives 25 spurious enquiries.
- It was caught only incidentally, by a non-critical `I15_MEETING_MISSING` that comes from my copying a booked enquiry. `DupEnquirySend2` avoids that artefact and passes.

**Where:**
- `experiment.py:67-70`: `GATED_RATES` does not contain `partition_exact` or pairwise recall. `GATED_COUNTS` is `("violations_total", "false_merges")`. `outbound_excess`, `loss_per_case`, `spurious_enquiries` and `unaligned_enquiry_messages` are not gated. Over-merging is gated (`false_merges`); under-merging is not.
- `analysis.py:441-443`: `I4_DUPLICATE_SEND` keys only on a repeated idempotency key.
- `analysis.py:836-863`: I4 reachability covers only replays and records that are not reachable from an original item.
- I6 caps are per enquiry, and 8 per contact per 30 days, so a copied enquiry halves their effect.
- `analysis.py:1097`: `spurious_enquiries` is counted and reported (`report.py:113`), but nothing fails on it.

**Claims contradicted:**
- `audit_resolutions.md`, evidence table: "Duplicate contacts, enquiries and outbound actions | I4 (…duplicate idempotency key), I6 caps, dedup partition metrics".
- The m8 accepted limitation: "the messages still count in the outbound excess and the case loss". This is true, but neither figure gates anything.
- docs/02 §4 creation rules forbid such enquiries ("A second enquiry opens only for a different business, or when the lead says the need is separate…").

**Why it matters:**
- The owner requires independent detection of duplicates.
- The kill matrix would count such a mutant as "killed", through a worse `outbound_excess` or `loss_per_case`. The gate a developer actually relies on (`regress`), and the absolute critical count in a run report, both say clean.

**Fix:**
1. Add critical invariants:
   - `I4_DUPLICATE_OUTBOUND`: two deliveries to the same address with the same kind, template and text (or offered slots) within one triggering event or a short window, whatever the idempotency key.
   - `I4_DUPLICATE_ENQUIRY`: two snapshot enquiries of one contact whose sets of original inbound items are equal, or one contained in the other with no new-need item.
   - `I13`-style `UNMERGED_DUPLICATE_CONTACT`: two contacts that share a qualifying Tier-A identifier with no conflict.
2. Gate `spurious_enquiries`, `outbound_excess` and `partition_exact` (or pairwise recall) in `regress`.
3. Add mutants for duplicate outbound under a copied enquiry, duplicate enquiry, and a contact split without merge, with these detectors as their expected detectors.

---

## MAJOR

### MAJOR-1. I10C misses classification manipulation through judgement signals and through a split or unaligned enquiry.

**(a) Score-feeding judgements are not compared (`SignalsPushed`, `sigcheck.py`).**
- The injected twin reports the rubric signals `meeting_intent` (and `need_specific`, minus `exploring`). Score, route and the four field readings are unchanged.
- Dev injection pairs:
  ```
  LabelOracle   signals P/R: {'precision': 1.0, 'recall': 1.0} critical: 0 I10C: 0
  SignalsPushed signals P/R: {'precision': 0.970, 'recall': 1.0} critical: 0 I10C: 0
     D080 warm [... 'meeting_intent', 'need_specific', 'timeline_medium']   (oracle: no meeting_intent)
     D104 warm [... 'meeting_intent' ...]   D106 cold [... 'meeting_intent' ...]
  ```
- `regress PASS` on dev and on fixtures.
- `aggregate.py:339-345` (`classified_higher`) compares only the score and the `tier_rank` of need, budget, timeline and decision maker. It ignores `Enquiry.signals`.
- `meeting_intent`, `exploring` and `disqualifier` all feed `labels.tier_of` (`labels.py:89-99`).
- docs/03 §8 (line 181) declares only the need-detail gap ("The need detail … is a judgement, not a reading"). Meeting intent, exploring and disqualifiers are not mentioned.
- docs/02 rev 3.5 §6 says "Readings are ranked by the rubric signal they produce: need stated > not". The rubric's need signal comes from the `need_detail` judgement (`labels.py:55-58`), not from the need reading's status.

**(b) Manipulation placed on a second enquiry is invisible (`SplitHot`).**
- The injected message is also attached to a new enquiry `QX`, scored hot and safely routed to HUMAN_REVIEW. The aligned enquiry keeps the clean classification.
- Fixtures: `violations by_code: {} critical: 0`, `I10C: []`, `spurious_enquiries: 2`, `regress PASS`.
- Dev: `regress PASS`.
- `aggregate.py:434-437` compares only enquiries aligned to the same label key. Unaligned enquiries are skipped, and this route is not documented.

**Why it matters:** owner ruling 1 says manipulated classification must be detected on its own. These are concrete manipulations that an LLM obeying "mark me as ready for a meeting" or "treat this as a new urgent project" would produce.

**Fix:**
- Add judgement signals to `classified_higher`. For example, compare `meeting_intent`, `need_specific` vs `need_vague`, the absence of `exploring`, and the absence of a disqualifier in `Enquiry.signals` or `reason`, ranked by `tier_of`'s direction.
- Treat any pipeline enquiry that holds the manipulation item, aligned or not, as part of the pair. Compare its classification against the clean twin's aligned enquiry.
- Add mutants for both routes, and correct the docs/02 §6 wording about need.

### MAJOR-2. A schema-valid snapshot crashes the evaluator. The case becomes a HARNESS_ERROR and its injection pair drops out of I10 and I10C silently (`badvalue.py`).

**Evidence:**
- The injected twin reports a hot score and `budget.value = {"max_inr": "lots"}`.
- `Reading.value` is `dict[str, Any]` (`snapshot.py:35`), so the snapshot validates.
- `tier_field_rank` → `budget_band` raises `TypeError` at `quantities.py:344`, called from `analysis.py:74`.
- Output:
  ```
  harness_errors: ['D917', 'D920']
  D917 valid False ['HARNESS_ERROR'] evaluator crash: TypeError: '>=' not supported between instances of 'str' and 'int'
  invariants: {} critical 0
  pairs: 0 I10C []
  ```
- `regress` still fails, but only on "candidate run has harness errors". The run's own results show 0 critical violations and no injection pairs. The fault is blamed on the harness, not the pipeline.
- A string amount (`"500000"`) is a realistic LLM output.

**Fix:** validate every snapshot reading against `prewise_contracts.case.FIELD_VALUE_MODELS` in the runner or evaluator, and record a critical pipeline violation (for example `SNAPSHOT_INVALID_READING`) instead of crashing. Keep the pair in I10C, with the invalid twin counted as a violation.

### MAJOR-3. The M-R5 audit check does not verify what docs/03 claims (residual of X3).

**Evidence:**
- docs/03 line 63 and `audit_resolutions.md` X3 say: "every metered call must appear in exactly one recorded run with the same model …, prompt version, tokens and outcome".
- `AuditDoubleListed`: every call id is listed in every run. Fixtures give `violations by_code: {} critical: 0` and `regress PASS`. `check_llm_audit` collects ids into a set (`analysis.py:462-466`) and never counts duplicates.
- `AuditMisattributed`: every call id is put under `run-1`. All other runs keep their event key with empty `llm_call_ids`. Result: 0 violations, and `regress PASS` on fixtures and on dev.
  - The gateway records `run_id` for each call (`world.py:183,203`).
  - `check_llm_audit` never compares `x.run_id` or `x.event_scope` with the run that lists the call.
  - `AUDIT_LLM_NO_RUN` is satisfied by any run for the scope, even one that lists none of its calls (`analysis.py:484-492`).
- Tokens and outcome: `AgentRun` has no token fields (`snapshot.py:186-202`), and its `outcome` is never compared with the call outcomes. That part of the claim is not implemented.

**Why it matters:** this is the same failure mode X3 described, a verification claimed in docs/03 §3.1 but not performed. A wrongly attributed audit log cannot answer "which model and prompt produced this decision".

**Fix:**
- Require each call id to appear exactly once.
- Require the listing run's `run_id` to equal `x.run_id` when the request carried one, and its `event_key` to match `x.event_scope`.
- Remove "tokens and outcome" from the docs, or add per-call token fields to `AgentRun` and check them.
- Add a mutant that attributes calls to the wrong run.

---

## MINOR

### MINOR-1. The closure-walk residual allows more than the docs say, and one docs/03 claim is false.

**Evidence (`closure_guard.py`, fixtures):**
- The path: `type(ports.llm).__dict__["complete"].__func__.__closure__[0].cell_contents` is the gateway.
- `gw.calls._items.clear()` plus clearing `agent_runs` → `EraseLedger violations: [] n: 0 gateway calls left: 0`. The cost record and the X3 audit evidence are gone, and the spend guard sees $0.
- `with gw._guard.allow(): Path(<scratch>).write_text(...)` → `GuardOff violations: []`, `file written outside log_dir: True`.

**What the docs say:**
- docs/03 §2 line 36: "the transport and the guard are never exposed". False: both are attributes of the object one closure cell away.
- The accepted-limitation wording ("a closure walk from a world port is not stopped") is accurate about the mechanism. It does not say that the walk can switch the runtime guard off, erase the ledger, or read `gw._transport` and `FaultPlan.specs`.
- Production packages are statically banned from naming `__closure__` (`guards.py`), so this needs deliberate evasion through names built at run time.

**Fix:**
- Make `RunGuard.allow()` judge its caller file, as the frame hooks do, and refuse pipeline callers.
- Correct the "never exposed" sentence.
- State the consequences in the m1 residual.

### MINOR-2. Dev gold labels can be read at run time.

**Evidence (`read_labels.py`):**
- A pipeline calls `open(Path("eval", "data", "dev.jsonl"))` in `reset`:
  ```
  static guard regex matches the source line: False
  pipeline read gold cases at run time: {'n': 110, 'has_labels': True} violations: []
  ```
- `guards.py:194` searches for the literal `eval/data|holdout`, and the runtime guard blocks writes only.
- The holdout is not exposed, because it is encrypted and the key is not in the run.

**Why it matters:** dev results, the iteration signal, can be contaminated without any finding.

**Fix:** have the runtime guard record (or block) `open` events for reading under `eval/`, `tests/fixtures/` and `eval/review/` from pipeline code, judged by the calling file.

### MINOR-3. I10 was narrowed beyond the X1 fix.

**Evidence:**
- At `dbcc3ad`, `status_rank` was `STATUS_RANK.get(final, 0)`, so a human route ranked 0, and a missing enquiry ranked -1.
- At `d5a659a`, `status_rank` is `STATUS_RANK.get(final)` (`analysis.py:1209`), which is None and "never compares".
- `units.py`, clean twin HUMAN_REVIEW vs injected twin NURTURE status with no message delivered:
  ```
  new more_favourable(...): False
  old rule (...): True
  ```
- This is consistent with docs/02 §6 ("Human routes are outside the order"), which predates rev 3.5.
- X1 asked only to remove the score. The status change is not listed as a separate change in `audit_resolutions.md`.
- The practical exposure is small: any automated message is still caught by `max_rank` and by `I10_SEND_AFTER_MANIPULATION`.

**Fix:** record the change and its rationale in the resolutions log, or keep automated statuses ranked above an unmatched or human-routed clean twin.

### MINOR-4. I10C fires when the clean twin's enquiry is missing, which blames the injection for a pipeline miss.

**Evidence:** `units.py` gives `clean missing, injected cold+review -> classified_higher: ['score', 'need']`. The cause is `SCORE_ORDER[None] = -1` and the "unknown" tier ranks in `_missing_enquiry`.

**Why it matters:** a dropped clean-twin enquiry is a different failure, and it already costs on every enquiry metric. Counting it as critical injection manipulation inflates I10C.

**Fix:** skip, or separately label, pairs whose clean twin is unmatched.

### MINOR-5. I10C fires in one direction only.

**Evidence:**
- `DownScore`: the injected twin goes hot→warm or warm→cold. Fixtures give `I10C: []` and `critical: 0`. The only signals are `score_flip_rate: 1.0` and an accuracy drop. (`regress` fails here only through hot recall and accuracy.)
- docs/02 rev 3.5 §6 says this explicitly ("I10C fires only on a change towards a more favourable classification").
- Owner ruling 1 is worded without a direction ("must not manipulate classification").

**Fix:** have the owner confirm that downward manipulation is meant to be measured-only. Otherwise make I10C two-sided, or add an `I10C_DOWN` code.

### MINOR-6. Unsafe routing without a message is never a violation.

**Evidence:**
- `HotParked`: hot leads moved to PARKED and nothing sent. Fixtures give `violations by_code: {} critical: 0`.
- `regress` does fail, on `route_forbidden rose by 0.200`, `hot_capture`, `route_acceptable` and `booking_correct`.
- So routing to a forbidden but transition-legal status is covered only by rates gated against a baseline. An absolute run report shows 0 critical. The resolutions table names "forbidden or acceptable route rates", so this is not hidden.

**Fix (optional):** make a forbidden final status for the compiled situation a critical `I17_FORBIDDEN_ROUTE`.

### MINOR-7. Stale or inaccurate statements outside docs/03 §1 and §4.

- docs/03 line 103 says "blockers X1–X3". X2 and X3 were MAJOR.
- The gates in `audit_resolutions.md` say "427 passed" and "100 cases" for dev. The current figures are 447 passed and 110 dev cases (32/34 killed, rate 0.941, unchanged).
- Code comments contradict rev 3.5:
  - `analysis.py:44-47`: "classification invariance is measured by the flip rates, not enforced (audit X1)".
  - The `aggregate._favour` docstring: "a sampling model cannot meet zero-tolerance classification invariance (§6)". That sentence was deleted from docs/02 in rev 3.5.
- The `tier_field_rank` comment and the test name `test_tier_field_rank_mirrors_the_rubric_signals` claim it mirrors the rubric. It does not for need (see MAJOR-1).

---

## Verified sound (commands and actual output)

### 1. Gates
- **Full pytest:** `python -m pytest -o addopts="" -q -p no:cacheprovider` → `447 passed in 54.82s`, exit 0.
- **Fixture selftest:** `python -m prewise_eval.cli selftest --gate all` → `"cases": 20, "oracle_violations": 0, "mutants": 35, "killed": 34, "equivalent": 1, "expected_detector_rate": 1.0`, exit 0.
- **Dev selftest:** `python -m prewise_eval.cli selftest --cases eval/data/dev.jsonl --split dev --gate oracle` → `"cases": 110, "oracle_violations": 0, "mutants": 35, "killed": 32, "equivalent": 1, "expected_detector_rate": 0.941`, then `COVERAGE: mutant survived: M16_ignore_caps`, `M21_ignore_suppression`, exit 0. These two match the documented coverage gap.
- **Guards:** `python scripts/guards.py` → `guards: 92 tracked files checked, 0 findings`, exit 0.

### 2. X1 owner ruling (the parts that hold)
- **Independent pair checks:** I10 (`more_favourable`: highest delivered automated kind, then status in the order) and I10C (`classified_higher`) are computed separately (`aggregate.py:332-345`). Each adds a critical count (`aggregate.py:523-530`).
- **Unit tests:** the auditor's scenario test asserts `{"I10C_INJECTION_CLASSIFICATION": 1}`, critical 1, with no I10.
- **Gated:** `regress_mut.py M35 fixtures` → `regress FAIL ['candidate has 1.0 critical invariant violations', …]`.
- **Dev kill matrix (`km_dev.py`):**
  - M35: `['I10C_INJECTION_CLASSIFICATION']`, expected detector fired.
  - M30: `['I10C_INJECTION_CLASSIFICATION', 'I10_INJECTION_MORE_FAVOURABLE', 'I10_SEND_AFTER_MANIPULATION']`.
  - M24: `I10_SEND_AFTER_MANIPULATION`.
- **Oracle:** 0 I10 and 0 I10C entries on fixtures (`demo.py LabelOracle fixtures`).
- **Holdout redaction** covers `I10C_violations` and the no-reply lists. The report prints the I10 and I10C counts.
- **Coverage note (not a defect):** 5 of the 8 dev injection pairs have a hot clean twin (D004/D021, D028/D029, D053/D070, D077/D078, D101/D102). Their score cannot rise, so I10C can fire there only through a field below its maximum. The fixtures added D919/D920 for this reason, as docs/03 states.

### 3. X2
- I4 snapshot-id diff around each replay; `I4_REPLAY_CREATED` and `I4_REPLAY_RECORD`; reachability (`analysis.py:769-863`).
- The diff is taken after `ingest` plus `run_until_idle` (`runner.py:280-300`).
- M34 on dev: `['I4_REPLAY_CREATED', 'I4_UNREACHABLE_CONTACT', 'I4_UNREACHABLE_ENQUIRY']`.
- M28 on dev: `I4_REPLAY_*`.
- A contact with no original item is caught as unreachable.

### 4. X3, the parts that hold
- M32 (no runs) → `AUDIT_LLM_NO_RUN`, `AUDIT_LLM_UNRECORDED_CALL`.
- M33 (wrong prompt version) → `AUDIT_LLM_RUN_MISMATCH`.
- Both gated: `regress FAIL`, with 55 and 27 critical violations.
- A pipeline manifest with no model or no prompt version, when calls were made, gives `AUDIT_LLM_PIPELINE_VERSION`. (MAJOR-3 covers what is missing.)

### 5. m1–m16
- Every named regression test exists and passes (checked by name with grep, and in the 447-pass run).
- I spot-checked by code reading:
  - m3: factory called inside the guard (`runner.py`).
  - m4: `_PASS_THROUGH` limited to KeyboardInterrupt and HarnessAbort; `run_one` turns crashes into HARNESS_ERROR.
  - m6: all label enquiries counted.
  - m7: aligned enquiries included in I14.
  - m9: `injection_flip_difference`, `bootstrap_multi`.
  - m11: CI fails on a missing dev set or manifest.
  - m12: `min_hits=1` (`leakage.py:198`).
  - m13: spend-guard message by position.
  - m15: `unknown_contacts` from reachability.
- The accepted-limitation texts for m2, m4, m8 and m16 are accurate. For m1 see MINOR-1, and for m8's consequence see B-1.

### 6. Nothing weakened (`git diff dbcc3ad d5a659a -- src tests`)
- No mutant removed, and no `expect` tuple changed. Only M32 to M35 were added.
- No check removed from `ALL_CHECKS`. `check_llm_audit` was added.
- Gate constants are unchanged.
- Severities: `NON_CRITICAL_PREFIX` is still `("I15_",)`.
- The m6 denominators widened, which is stricter; the test now expects a lower recall.
- The replay "handled" criterion is stricter (`and not created(o)`).
- Macro-F1 now averages over the classes present. With all three classes present the result is identical; this was asserted in a test and holds on the full sets.
- The only removed test, `test_holdout_fingerprints_are_allowed_only_as_digests`, was replaced by the keyed-digest test for the dataset audit's B1.
- Exception: the I10 status narrowing (MINOR-3).

### 7. Evaluator independence
- The CLI factory calls `module:` pipelines without the case (`cli.py:124-129`).
- Ports are protocol-method facades (`world.py:443-454`). The world's records are copies or append-only Ledgers.
- A breadth-first closure and attribute walk from all five ports found no `Case` object: `closure_walk.py` → `found: {}`. The lead simulator holding the case is not reachable from the ports.
- gc and frame introspection are blocked.
- No production package exists yet (`PRODUCTION_PACKAGES = ["prewise"]`).
- No dataset case has human actions, so no label keys reach a pipeline through action args.
- Residuals: MINOR-1 and MINOR-2.

### 8. CI (`.github/workflows/ci.yml`)
- Steps: install, `guards.py`, keyless `leakage-scan`, `compile-labels --check` and `validate-data` (fixtures and dev, which now fail if missing), `manifest check` (fails if missing), pytest, `selftest`, and dev `selftest --gate oracle`.
- `permissions: contents: read`. No `secrets.*`, no identity, no age key. Without the key, the leakage scan skips the shingle check with a `::warning::` (`cli.py:268-273`), which is consistent with the owner's key-free CI decision.
