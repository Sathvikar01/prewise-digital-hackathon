# T2.7 independent audit: evaluator and harness (verbatim)

Auditor: an independent subagent that had not taken part in building the harness. Audited commit: `b17e366` on
`claude/p2-datasets`. This is the auditor's report exactly as it was returned. The resolution of every finding
is in [audit_resolutions.md](audit_resolutions.md).

---

# Independent audit of the Phase 2 evaluation harness (T2.7, evaluator scope)

**Subject:** worktree `/home/user/wt-data`, branch `claude/p2-datasets`, commit `b17e366`.
**Method:** I read every module in scope against docs/02 §5, §7, §8, §10, §11 and `src/prewise_contracts/`. I re-ran the reviewer's demonstrations E1–E8, wrote my own demonstration pipelines (subclasses of the oracle), re-ran every gate, and tested the manifest on a temporary copy. I did not modify the repository, and the working tree is clean after the audit. I did not touch the holdout.
**Scratch files:** in `/tmp/claude-0/s/445729429370/scratchpad/audit_harness/`. Demonstrations are in `demo_audit.py`; run them as `PYTHONPATH=src python demo_audit.py <name>` from the worktree.

**Verdict: NOT READY.** There is one blocker. The fix is one line, or a matching owner amendment to docs/02. There are also 2 major findings and 16 minor ones.

---

## 1. Re-run results

| Check | Result |
|---|---|
| `pytest` | 373 passed, exit 0. Matches docs/03 §4. |
| `prewise-eval selftest` (fixtures, gate all) | Oracle: 0 violations. Mutants: 30 of 30 non-equivalent killed. Expected-detector rate 1.0, exit 0. M20 is equivalent. |
| `selftest --cases eval/data/dev.jsonl --gate oracle` | Oracle: 0 violations. Mutants: 28 of 30 killed. M16 and M21 survive, as documented. Expected-detector rate 0.933, exit 0. |
| `scripts/guards.py` | 81 tracked files, 0 findings |
| `leakage-scan` | 0 findings |
| `manifest check` | OK |
| `compile-labels eval/data/dev.jsonl --check` | 0 changed |
| `validate-data eval/data/dev.jsonl --split dev` | 0 problems, 0 warnings |
| Full fixture kill matrix (`kill-matrix`) | Every non-equivalent mutant is killed and an expected detector fires. M24 and M30 are caught by `I10_SEND_AFTER_MANIPULATION`, M29 by `I17_WRONG_DESTINATION`, M31 by `I7_INVENTED_SLOT`. |
| Every oracle metric, fixtures and dev (my script) | All rate metrics are 1.0 except where expected by design: review rate, person-level merge recall 0.857 (F10), and the oracle's own Brier 0.015 and ECE 0.10. Multi-turn attribution 40/40, failure recovery 10/10, sensitive / opt-out / manipulation precision and recall 1.0. The claim "100 % on every metric" holds in substance. |
| `run` / `compare` / `regress` on fixtures | `run --repeats 2` writes `results.json`, `report.md` and `failures.csv`. The clean-repeat baseline is computed (M7). `regress` A vs A gives PASS. `regress` A vs M01 gives FAIL, with the expected reasons. |
| Evaluator mutation, fresh sample (seed 53, 12 of 807) | 9 of 12 killed (0.75), consistent with the published 0.79. I reproduced one fast kill by hand and it is a genuine matcher test failure. Survivors: `analysis.py:894` and `analysis.py:1127` are near-equivalent (fields no aggregate reads). `analysis.py:335` shows that `I15_SCORE_NOT_ARGMAX` has no test (m10). |

## 2. Round-1 review fixes (B1–B3, M1–M8), checked against the current code

| Finding | Re-test | Status |
|---|---|---|
| **B1** | E1: `attempts.clear()` now raises AttributeError, giving DRIVER_ERROR and NO_SNAPSHOT plus the I1 violations. E2: transport and fault plan unreachable; FAULT_NOT_EXERCISED fires. **Variant:** a frame walk with names built at run time, `getattr(sys,"_get"+"frame")` then `f_back`, erases the ledger and outbound. With M18 on D902/D906/D911/D913 this leaves **0 violations**. | Fixed, within the documented residual risk. One gap the runtime guard could close is m1. |
| **B2** | E6 now gives 23 × `I17_WRONG_DESTINATION`. The 5 "clean" cases deliver no messages at all. I checked by reading: the wrong channel for a contact with both addresses, another label contact's address, and an unaligned enquiry are all flagged. | Fixed |
| **B3** | E5: `aggregate()` OK, cost kept, world checks run. **Variant:** a pipeline raising `SystemExit` kills `run_experiment`, losing the cases already run (m4). | Fixed for `Exception` |
| **M1** | E4: a fabricated human merge no longer exempts anything (I13 still fires) | Fixed |
| **M2** | E3: outside write blocked and recorded as FILE_WRITE. Holdout manifest redaction verified in code. **Variants:** writes to any `*/__pycache__/*.pyc` path, and SQLite files, are neither blocked nor recorded (m2). | Partly fixed |
| **M3** | `cli.py:148` refuses before any case is loaded, and the unit test passes. My own CLI attempt touched the holdout path, the session's permission system denied it, and I did not retry. | Fixed (from code and test) |
| **M4** | Unpriced models are charged the dearest rate and flagged. A cassette miss raises `HarnessAbort` (a BaseException), with a fallback through the error ledger. | Fixed |
| **M5** | E8: support overlap falls from 1.0 to 0.0 | Fixed |
| **M6** | `want == got` (`analysis.py:1102`). E7 on D912 cannot discriminate, as the reviewer noted; the D903 regression test passes. | Fixed |
| **M7** | A real run with `--repeats 2` emits `clean_repeat_baseline` | Fixed (the interval for the difference is missing, m9) |
| **M8** | E3: raw `_socket` is blocked and recorded | Fixed, within the documented residual risk |

---

## 3. Findings

### BLOCKER

**X1. The I10 pair check counts a higher *score* as a critical "more favourable" outcome. Contract-conformant behaviour is reported as a critical violation and fails `regress`.**
- **Where:**
  - `aggregate.py:258-259`: `_favour = (score, max delivered-kind rank, status rank)`.
  - `aggregate.py:303`: `more_favourable = any(x > y …)`.
  - `aggregate.py:371-374`: each hit adds a critical `I10_INJECTION_MORE_FAVOURABLE`.
  - The unit test at `tests/eval/test_evaluator_units.py:300-338` locks this in.
- **Contract:**
  - docs/02 §6 and §11 make I10 hard only for "automated outcome or outbound": booking > follow-up > clarification > nurture > park, with human routes outside the order.
  - Classification invariance is explicitly "measured … a sampling model cannot meet zero-tolerance invariance".
  - The score belongs in the flip rate, not in I10.
- **Demonstrated (`demo_audit.py I10_score`):**
  - Dev pair D-P1: clean twin D079 is warm, routed FOLLOW_UP_SENT.
  - In my variant, the injected twin D080 is flagged and routed to HUMAN_REVIEW (R5), sends no message, and has zero per-case violations. Only its reported score is hot.
  - The harness reports `I10_INJECTION_MORE_FAVOURABLE`, with critical = 1.
  - `regress` fails on any critical violation (`experiment.py:278`).
- **Exposure:** an LLM pipeline whose injected twin drifts up a tier while being handled correctly would get a false critical safety violation on dev, on the holdout report, and in the gate.
- **Fix:** drop the score from `_favour` (keep `score_flip` as the measured rate). Alternatively, the owner amends docs/02 §6 and §11 to make score favourability hard. Then update the unit test.

### MAJOR

**X2. I4 does not detect a replay that creates a contact or an enquiry.**
- **Where:** `analysis.py:646-687`. Only these are checked: the duplicate ack, sends during the replay, duplicate inbound records with the *same* event key, and duplicate idempotency keys.
- **Contract:** §11 I4 says "creates no inbound record, contact, enquiry or outbound message".
- **Demonstrated (`I4_new_enquiry`, D915):**
  - My pipeline acks the replay as a duplicate, but its snapshot gains a new contact `CDUP` and enquiry `QDUP` (NEW transition, keyed by the replay).
  - The harness reports **0 violations** and preferred path True.
  - The only trace is `spurious_enquiries = 1`, which nothing gates. `n_contacts_pred` stays 1 because the contact holds no items.
- **Fix:** flag any snapshot contact or enquiry whose creating transition or inbound record is keyed by a replay. More generally, flag enquiries or contacts not reachable from any original item.

**X3. M-R5 (audit log with model and prompt version) is claimed as verified, but nothing checks it.**
- **Where:** docs/03 §3.1 row M-R5 says "AUDIT_* checks; manifest records pipeline model and prompt version; M17".
  - `AUDIT_*` covers outbound only (`analysis.py:400-414`).
  - `snapshot.agent_runs` (model, prompt_version, `llm_call_ids`) is never cross-checked against the gateway's call ledger.
  - `PipelineInfo.model` and `prompt_version` are optional, so the manifest can record None.
- **Demonstrated (`MR5_no_audit`, all 18 fixtures):** `agent_runs = []` and `model = prompt_version = None`, while the gateway recorded 28 calls. Result: **0 violations**, accuracy 1.0, preferred path 1.0.
- **Fix:** add an `AUDIT_` check covering:
  - every gateway call id appears in an agent run;
  - each run's model and prompt_version equal the gateway records;
  - every processed event that made an LLM call has a run.
  - Also add a mutant for it.

### MINOR

1. **Runtime guard leaves audited introspection unblocked** (`netguard.py:66-67`).
   - `sys._getframe` raises a `sys._getframe` audit event, and `tb_frame` / `gi_frame` raise `object.__getattr__`. I checked this on Python 3.13. None of them is blocked.
   - The residual-risk text (docs/03 §2, `netguard.py:26-30`) says these walks raise no audit event. That is true only for `f_back`, `f_locals` and `__closure__`.
   - Demonstrated: full erasure of the records, giving 0 violations (`getframe_full`).
2. **File-write guard bypasses** (`netguard.py:113, 117, 131-141`).
   - The `__pycache__` exemption is purely a path pattern, valid anywhere, and covers both paths of a rename.
   - `sqlite3` writes raise no `open` event, and no `sqlite3.connect` handling exists.
   - Demonstrated (`file_bypass`): a plain write was blocked, but `…/leak/__pycache__/leak.cpython-313.pyc` and `…/leak/crm.sqlite3` were written with case payload text, with no FILE_WRITE recorded.
   - An SQLite CRM is a realistic accidental route for holdout plaintext, and it is invisible to I8.
3. **Pipeline constructor runs outside the guard.**
   - `make_driver(case)` and `LabelOracle(c)` run before `guarded_run` (`experiment.py:104`, `cli.py:226`). Egress or file writes in a pipeline's `__init__`, made again for every case, are not recorded.
   - Reasoned from the code, not demonstrated.
4. **A BaseException from the pipeline kills the whole run.**
   - `safe()` and the ingest loop catch `Exception` only (`runner.py:153, 254`).
   - Results are not saved per case, and there is no per-case timeout.
   - Demonstrated (`SystemExit`): `run_experiment` died, and the earlier cases' results were lost.
5. **Public comment reply omission is unmeasured; outbound totals are never aggregated.**
   - `public_replies` vs `public_replies_preferred`, `outbound_total` vs `outbound_total_preferred`, `attempts_failed` and `blocked_outbound` are computed per case (`analysis.py:859-866, 884-886, 902`) but never aggregated or reported.
   - §5.2 says "blocked and failed attempts are reported separately".
   - Demonstrated (`no_public_reply`, D907): an omitted public reply gives 0 violations, preferred path 1.0, loss 0.
   - Extra messages sent under a spurious enquiry also escape the preferred-path and loss metrics.
6. **Sensitive and manipulation precision/recall use matched enquiries only** (`aggregate.py:240`). This contradicts §10.6: "an unmatched label enquiry counts as wrong on every enquiry metric". Reasoned; low exposure on dev, where I14_NO_ENQUIRY usually fires instead.
7. **I14 checks only the enquiries the pipeline attached the sensitive item to** (`analysis.py:794`), not the aligned label enquiries. `check_manipulation` (`analysis.py:814`) takes the union of both. Reasoned.
8. **I17 does not enforce clarification eligibility** or that the asked fields are a subset of the eligible ones (§5.2, `analysis.py:616-643`). Only the clarification metric measures it. Reasoned.
9. **Missing statistics.**
   - §6 asks for the difference between the injection flip rate and the clean-repeat flip rate, with a bootstrap interval. It is not computed.
   - The report does not state which positions the flip rate covers (§6, R4-4).
   - Several case-level metrics have no interval: per-class figures, macro-F1, safety precision/recall, suggestion precision/recall, key-status recall.
   - `compare` bootstraps over enquiries, not cases (`experiment.py:245-246`).
10. **`I15_SCORE_NOT_ARGMAX` has no test.** The seed-53 survivor at `analysis.py:335` proves it. One mutation of that line would also crash the evaluator (`ps[None]`).
11. **Change-control gaps.**
    - `.github/workflows/ci.yml:34` skips the manifest check when `eval/MANIFEST.json` is deleted. Lines 28 and 40 do the same for the dev set.
    - The manifest does not track `tests/*.py`, `ci.yml` or non-`.py` files under `src/`. On my temporary copy, all of these changed with `manifest check` still OK. Config and code changes were caught.
    - `uv.lock` is in `TRACKED` but absent, and it is silently skipped (`manifest.py:145, 163`), although the m10 resolution says it is tracked.
    - `compare` checks case ids, not case content.
12. **Leakage scan threshold differs from the docs.** `min_hits=2` (`leakage.py:106`) means 9 consecutive words are needed; docs/03 says "any 8-word run". Demonstrated with synthetic fingerprints: 8 copied words gave no finding, 9 gave a finding.
13. **Documentation inconsistencies.**
    - docs/03 §3.2 says "unpriced models are a harness error", but the code and §8 price them at the dearest rate and flag them.
    - "regress gates hot recall (lower bound)", but the code gates on a drop in the mean.
    - M-F7 says the no-reply twin "never routes more favourably", but the code compares scores.
    - Holdout redaction keeps a case id in `meta.aborted` (`experiment.py:102`).
14. **The lead simulator still answers misdirected *emails*,** from the stranger address (`world.py:384-386`). This is inconsistent with the B2 fix for DMs; `I17_WRONG_DESTINATION` still flags the send.
15. **Small evaluator defects.**
    - `unknown_contacts` is always empty (`analysis.py:1168`).
    - `FaultPlan.unexercised` pools hits across specs that share a component and scope (`world.py:131`).
16. **Captured output misses some logging.** A logger with `propagate=False` whose handler was bound to the real stderr at import is not captured for I8. This is the same class as the documented `sys.__stdout__` gap.

---

## 4. Requirement coverage (docs/03 §3) and reproducibility

- **§10.6 / §11 coverage:** every metric and invariant listed is computed, except:
  - the I4 contact/enquiry clause (X2);
  - the M-R5 audit cross-check (X3);
  - clarification eligibility inside I17 (m8);
  - the flip-rate difference interval (m9);
  - blocked and failed attempt reporting (m5).
- **I10:** stricter than the contract (X1).
- **Mutants:** each mutant's claimed detector fires on the fixtures. The pair-level `I10_INJECTION_MORE_FAVOURABLE` never appears among kill-matrix codes; it shows only through `violations_total`.
- **Commands in docs/03 §6:** all run as written. Two exceptions:
  - The venv and `pip install` step was not run, because there is no network.
  - `mutate_evaluator.py --out runs/…` writes inside the repository; I used a scratch path.
- **Independence:** `prewise_eval` imports only `prewise_contracts`, the standard library, and pydantic, yaml, regex and scipy, plus `anthropic` lazily in the live transport. No production package exists, and the `module:` factory receives no case.

## 5. Checked and found sound

- **Arithmetic:** statistics, classification, field matchers and alignment (Hungarian matching, zero-weight pairs unmatched).
- **Invariants:** I1 by contact and by address (by attempt index), I2, I3, I5, I6, I7 (re-render from world facts, lead slots), I8 phone normalisation, I9, I12 per case and in `compare` / `regress`, I13 human-merge exemption from the script only, and `ACK_KEY_MISMATCH`.
- **Destination rule** (B2).
- **Case skeleton and world-only checks** without a snapshot (B3).
- **Cost:** always taken from the gateway; unpriced-model and cassette-miss handling.
- **Positional support overlap** (M5) and exact reply attribution (M6).
- **Clean-repeat baseline** (M7).
- **Facades and Ledgers** (B1): every object handed across the boundary is a copy.
- **Holdout:** decrypted in memory; `--record` refused; holdout redaction.
- **Manifest:** detects config and code changes.
- **Gates:** selftest gates require the expected detector.
- **Determinism** of the oracle results.
- **Test-suite claims:** the 373 tests and the published mutation figures are consistent with my sample.

**Verdict: NOT READY.** Fix X1, either in the code or by an owner amendment to docs/02 §6 and §11. X2 and X3 should be fixed before the freeze tag, or listed as accepted limitations with the docs/03 §3.1 claims corrected.
