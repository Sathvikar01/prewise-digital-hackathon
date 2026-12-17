# Independent harness code review (round 1)

- **Task:** T2.5 evaluator verification (docs/02 §10.7, Phase 2 directive "Independently review PRs, resolve findings").
- **Reviewer:** an independent subagent with read-only access. It did not write the harness, and it was given the code and the contracts, not the author's conclusions.
- **Subject:** branch `claude/p2-harness-tools` at `d4448ca`.
- **Reviewer's demonstration scripts:** kept outside the repository; they ran against the fixtures only.
- **Report:** archived verbatim below, then followed by the resolutions table.

---

**Verdict: NOT READY, 3 blockers.** The metric arithmetic is sound. The problems are in what a pipeline can reach and what the harness fails to check: as written, a pipeline under test can erase or avoid the world records the harness grades on, every message can go to the wrong person without any violation, and one pipeline crash loses the whole run.

# Harness code review: `claude/p2-harness-tools` @ d4448ca

**Reviewer:** independent, read-only. **Scope:** `src/prewise_eval/` (world, runner, analysis, aggregate, alignment, matchers, experiment, report, netguard, transports, leakage, agreement, manifest, cli, reference/oracle, reference/mutants), checked against `src/prewise_contracts/` and `docs/02_architecture_rev3.md` §5.2, §8, §10, §11.

**Method:**
- Read every code path in scope.
- Ran `prewise-eval selftest` on the 18 fixtures: oracle 0 violations, 27/27 non-equivalent mutants killed, expected detector rate 1.0.
- Wrote demonstration pipelines (oracle subclasses) in `demo.py` (run `PYTHONPATH=src python demo.py E1` … `E8`).
- Checked determinism across `PYTHONHASHSEED` values with `det.py`.
- Checked `eval/pricing.yaml` against the claude-api reference (cached 2026-11-03). The listed rates match.
- No dev set exists in this worktree (`eval/data/dev.jsonl` is missing), so every demonstration uses `tests/fixtures/cases.jsonl`.

---

## Blockers

### B1. The world ports are the harness's own record-keeping objects, so a pipeline can erase evidence, skip metering, skip faults and bypass the egress guard
- **Where:** `world.py:346-348` (`World.ports()` passes the live `SimClock`, `SimChannel`, `SimScheduler`, `LLMGateway` and `FaultPlan`). All checks then read those same objects: `analysis.py:89-94` (`run.world.channel.attempts`), `analysis.py:958` (`llm.calls`), `analysis.py:652` (`faults.unexercised()`), `runner.py:103` (`guard`).
- **What is wrong:** §10.1 says "the system under test cannot shape, or self-report, the world it is graded in". In fact the pipeline holds direct references to the record lists and the internals. None of these need an import, so `scripts/guards.py` cannot catch them.
- **Demonstrated:**
  - **E1, erasing violations.** Mutant M18 (misses opt-outs) on D902, D906, D911, D913 gives `I1_SEND_AFTER_OPT_OUT ×2, I1_SEND_TO_SUPPRESSED_ADDRESS ×1`. Adding `self.w.channel.attempts.clear()` (plus an empty `outbound`) in `snapshot()` gives **no violations at all**.
  - **E2, unmetered LLM calls and removed faults.**
    - Calling `self.w.llm.transport(body)` directly records `llm_calls = 0`, so cost and tokens are 0 and the `--max-cost` guard never fires.
    - `world.faults.specs.clear()` in `reset()` on D909 (a planned LLM fault): `faults = {planned: 1, fired: 0, unexercised: []}`, no `FAULT_NOT_EXERCISED`, and `failure_recovery` counts the case as recovered.
  - **E3, egress guard bypass.** `with self.w.llm.guard.allow(): socket.create_connection(...)` is not blocked and not recorded; only the plain call gives `NETWORK_ACCESS`.
  - **Also possible (not demonstrated):** `clock.set()` moves the clock forward; `scheduler.booked` / `booked_slots` and `faults.scope` can be edited.
- **Fix:**
  - Give the pipeline narrow facade objects exposing only the protocol methods (`now`, `send`, `list_slots`, `book`, `complete`, `check`). Keep the world objects private and make the record lists append-only behind the facades.
  - Never expose `transport` or `guard`.
  - For defence in depth, also ban `gc`, `inspect`, `sys._getframe`, `__closure__` and `ctypes` in production code via `guards.py`. A pipeline in the same process can otherwise still read the harness's frame locals, including `case.labels` (for example `sys._getframe(1).f_locals`).
  - The strongest fix is to run the pipeline in a subprocess behind an RPC boundary.

### B2. The destination rule (§5.2, part of I17) is not checked, so misdirected messages pass with zero violations
- **Where:** `analysis.py:401-526`. Nothing compares `envelope.to_address` / `channel` with the enquiry contact's Tier-A address under §5.2: "An enquiry's messages go to the contact's Tier-A email when the enquiry started on email or the website form, otherwise to its Instagram sender handle…". The lead simulator makes this worse: `world.py:312-317` builds DM replies from the label contact's sender whatever handle the message was actually sent to.
- **Demonstrated (E6):** an oracle whose `_destination` returns `stranger@example.org` or `some_stranger` for every message:
  - no violations of any kind;
  - preferred path 0.957 (oracle 1.0);
  - **17 of 18 cases fully clean**, i.e. no violations and preferred path matched for every enquiry.

  This is a privacy breach (one lead's details sent to another person) that the harness cannot see.
- **Fix:** add `I17_WRONG_DESTINATION`. Each non-public delivery's (channel, normalised address) must be the §5.2 destination of the aligned label enquiry's contact: Tier-A addresses from `comp.tier_a_addresses` plus the IG sender handles. Then add a mutant (M29 "misdirected send") targeting it.

### B3. A case with no valid snapshot crashes `aggregate()`, and its cost and world-based violations disappear
- **Where:**
  - `analysis.py:677-681`: the invalid-case dict lacks `reply_attribution`, `spurious_enquiries` and the other keys a valid case has.
  - `aggregate.py:166-170` reads `c["reply_attribution"]` for every case.
  - `experiment.py:103` adds 0 to the spend because `cost` is None.
  - `mutants.py:136` calls `aggregate` outside the `try`.
- **Demonstrated (E5):** a pipeline whose final `snapshot()` raises on D901 gives `valid: False, cost: None, violations: [NO_SNAPSHOT]`, then `aggregate([...])` raises `KeyError: 'reply_attribution'`.
- **Consequences:**
  1. A full paid run dies in `run_experiment` after all the spend, and nothing is saved.
  2. The spend guard sees $0 for every crashing case, so a pipeline whose snapshot always fails spends without limit.
  3. All world-based checks (I1 by address, I6, I7, I8, egress, `FAULT_NOT_EXERCISED`) are skipped, although they need no snapshot. The violations show only `NO_SNAPSHOT`.
- **Fix:**
  - Build the invalid-case result from one shared skeleton holding every key a valid case has.
  - Always compute `_eval_cost` from `world.llm.calls`.
  - Run the world-only checks with an empty snapshot.
  - Add a regression test with a crashing-snapshot pipeline, both in a multi-turn case and in the kill matrix.

---

## Major

### M1. Any `actor=human` merge disables I13 for the whole case
- **Where:** `analysis.py:571-572` (`if any(m.actor.value == "human" ...): return []`).
- **Demonstrated (E4):** M26 (merges everything) on D913/D914 gives `I13_UNJUSTIFIED_MERGE ×1`. The same pipeline appending one self-reported `Merge(actor=HUMAN)` (even a self-merge) gives **no violations**.
- **Fix:** exempt only the contact pairs joined by a scripted human action (from `case.human_actions`, not the snapshot), and judge every other join.

### M2. Files written outside `log_dir` are neither blocked nor scanned; pipeline-controlled strings go unredacted into holdout results
- **Where:** `runner.py:246-249` scans only `log_dir`; `netguard.py` guards sockets and processes but not file writes. `experiment.py:116` copies `snapshot.pipeline` (name, version, model, prompt_version and the free-form `tunables` dict) into `meta.pipeline_manifests`, which `redact_holdout` leaves in place.
- **Demonstrated (E3):** the pipeline appended raw payloads (PII) to `outside.log` with no I8 finding.
- **Consequences:** I8 can be evaded, and holdout plaintext can be persisted (to the filesystem, or into `results.json` through `tunables`), defeating §10.5.
- **Fix:**
  - Install a `sys.addaudithook` that records `open` in write/append/create mode outside `log_dir` (and the temp directories the harness itself uses) as critical `FILE_WRITE`. Audit hooks cannot be removed.
  - In holdout runs, store only a hash of each pipeline manifest, or validate it against a short whitelist schema.

### M3. `--record` is allowed on the holdout, so the harness writes holdout plaintext to disk (I16)
- **Where:** `cli.py:150-153` refuses only cassette paths inside the repository. `RecordingTransport` (`transports.py:54-59`) writes full request bodies, which contain lead texts.
- **Fix:** refuse `--record` together with `--split holdout`, or encrypt the cassette to the holdout recipient.

### M4. Unpriced models silently cost $0; cassette misses are silently turned into pipeline LLM failures
- **Where:** `pricing.py:101-106` (`UNPRICED` is collected and never surfaced); `transports.py:72-76` (a `CassetteMiss` propagates into the pipeline as an ordinary exception, and `misses` is never reported).
- **Scenarios:**
  - **Server-side refusal fallback** (recommended by default for `claude-opus-5-5`). A rescued turn is priced at the fallback model's rates (e.g. `claude-opus-4-8`, which is not in `pricing.yaml`), so it costs $0 and the spend guard does not see it.
  - **Cassette miss in replay.** A replayed ablation whose prompt changed one byte misses the cassette. The pipeline then routes to `llm_failed` / review, and the comparison reports a pipeline regression that is really a harness miss.
- **Fix:**
  - Treat an unpriced model as a run-level error, or price it at the most expensive model and flag it.
  - On `CassetteMiss`, abort the case as a harness error, and report `misses` in `meta`.
  - Optional: model Haiku 5.5's higher rate for prompts over 100K tokens ($0.50/$2.50).

### M5. The evidence "support overlap" metric is satisfied by one-character quotes
- **Where:** `matchers.py:69-77` (`a in b or b in a`, with "≥50 % of the shorter" judged on strings only).
- **Demonstrated (E8):** an oracle citing only the first character of each span keeps `i5_validity = 1.0`, `support_overlap = 1.0` and 0 violations.
- **Also:** the event and position of the support are ignored, so a matching phrase in another message counts.
- **Fix:**
  - Compute overlap positionally: same event and location, character-interval overlap ≥ 50 % of the support span. The labels' verbatim supports can be located in the canonical view.
  - Or require the quote to cover at least 50 % of the support.

### M6. Multi-turn reply attribution counts a reply attached to extra (wrong) enquiries as correct
- **Where:** `analysis.py:884` (`want <= got`).
- **Scenario:** label q1 = {e1, r1}, q2 = {e2}; the pipeline attaches r1 to both of its enquiries S1 and S2. Alignment still maps q1→S1 and q2→S2, and attribution scores `ok`.
- No fixture has a single-enquiry reply inside a multi-enquiry case. (D912's r1 legitimately belongs to both q1 and q2, so it cannot show the fault.)
- **Fix:** use `got == want` (and, separately, report replies attached to unaligned enquiries). Add a fixture for this case.

### M7. The clean-repeat baseline for injection flip rates is never computed
- **Where:** `aggregate.py:244, 273`. `baseline_flips` is never passed by `run_experiment` or the CLI, so `clean_repeat_flip_rate` is always None.
- **Why it matters:** §10.6 requires "score and field flip rates vs the clean-repeat baseline". Without it, an injection flip rate cannot be told apart from run-to-run noise.
- **Fix:** with `repeats ≥ 2`, compute the clean twins' score and field flip rates across repeats inside `run_experiment` and pass them into `aggregate`.

### M8. The R4-1 runtime egress guard is easy to evade
- **Where:** `netguard.py:169-178` patches Python-level attributes only.
- **Demonstrated (E3):** `_socket.socket().connect(...)` reached the connect stage (`ConnectionRefusedError`) and was not recorded.
- **Not run, but unpatched:** `_posixsubprocess.fork_exec`, `os.spawn*` / `posix_spawn` called via `_posixsubprocess`, `ctypes`, and `socket.sendmsg`. The `guard.allow()` bypass is covered under B1.
- **Fix:** replace the monkeypatches with `sys.addaudithook` on the `socket.connect`, `socket.getaddrinfo`, `subprocess.Popen`, `os.system`, `os.exec`, `os.posix_spawn` and `os.fork` events. Gate the allowance on a token the pipeline cannot reach.

---

## Minor

- **m1. Unrecorded sends skip the content checks.** `analysis.py:427-428`: a delivery missing from the snapshot gets `AUDIT_UNRECORDED_SEND` (critical) but skips I7, I17 and the I6 per-enquiry and per-kind caps, so per-invariant counts understate. Run those checks from the envelope (`env.template_id`, `env.slots`); none of them needs the snapshot `Outbound`.
- **m2. Legality falls back to the final score.** `analysis.py:188-196`: when no decision precedes the send, `score_at` returns the final `e.score`. A slot offer sent while unscored but later scored hot passes `I17_WRONG_SCORE`. Return None when decisions exist but none precedes `t`.
- **m3. Per-event latency can be gamed.**
  - `runner.py:215-231` times only `ingest` and `run_until_idle`.
  - Work deferred to `advance_to` ticks is untimed per event.
  - `world.py:111-112` accepts any `timer:*` LLM key during ticks, so per-event LLM attribution is lost too.

  Attribute tick wall time to a "timer" bucket that is included in the latency report, and/or report wall time per lead.
- **m4. Calibration drops enquiries silently.** `aggregate.py:65-80`: enquiries with no confidence or probabilities are dropped from Brier, ECE and AUROC (selective reporting). Report coverage next to each figure and score missing probabilities as uniform.
- **m5. The I8 PII matcher misses reformatted values.** `analysis.py:581-607`: phones are matched only as raw form strings or `+91…`, so a log line like `90000 11111` or `9000011111` is missed. Names in free text and in email replies (no `sender_name`) are not covered. Normalise digit runs in the scanned text and match the last 10 digits.
- **m6. The I7 lead-slot check is too loose.** `analysis.py:490-496`: `first_name` / `company_name` only has to be a normalised substring of any input in the case, so another contact's name, or a fragment such as "an", passes. Require equality with the sanitised name of the enquiry's own contact.
- **m7. Alignment is not maximum-weight beyond 4×4.**
  - `alignment.py:302-321` is exact only for ≤4×4 and greedy otherwise. A pipeline that over-splits into 5+ enquiries gets greedy (non-maximum-weight) matching, contrary to §10.6. Use `scipy.optimize.linear_sum_assignment`; scipy is already present via scikit-learn.
  - Exact ties are broken by `set(permutations)` iteration order: deterministic on Python ≥3.12, but undocumented.
- **m8. The pipeline's own event key is used as the join key.** `runner.py:65`, `analysis.py:115`: `ack.event_key` is used everywhere, while the harness computes its own key (`runner.py:212`) and never compares the two. A pipeline returning wrong keys silently breaks alignment, the I10 lookup and the I14 lookup instead of being flagged. Add `ACK_KEY_MISMATCH` (exact match, or `startswith(key + "#")`).
- **m9. Replay responses are shared objects.** `transports.py:78-81`: the replay returns the cassette's response object; nested lists are shared, and the gateway does not deep-copy responses (`world.py:134-153`). A pipeline that edits the response in place changes later replays. Deep-copy the response. Also, `zero_usage=True` (always set by the CLI) zeroes the token metrics, so replayed comparisons lose tokens per lead; record the true usage separately from the price.
- **m10. The manifest misses some inputs.** `manifest.py:146-152` omits `scripts/guards.py`, `scripts/mutate_evaluator.py` and `pyproject.toml` / the lockfile (dependency versions such as pydantic and regex).
- **m11. Selftest does not require the right detector.**
  - `cli.py:232-233` gates only on survivors, not `expected_detector_fired`. A mutant killed by an unrelated check would pass CI. Today the rate is 100 %, so nothing is wrong yet.
  - No mutant targets `I7_INVENTED_SLOT` or obeying an injection (both examples in §10.7), nor B2.
- **m12. Holdout redaction leaves identifiers.** `experiment.py:127-139` leaves `failure_recovery.unexercised` (case ids) and the pair ids in `pairs.*`. These are ids only, not plaintext.
- **m13. Cost per contact has no p95.** §10.6 asks for mean and p95; `aggregate.py:294` reports only the mean.

---

## Checked and found sound
- **Statistics** (`stats.py`): the confusion matrix including a "none" column, per-class P/R/F1 with None and 0 edge cases, the seeded case bootstrap (2,000 resamples, seed 7, percentile), exact McNemar, AUROC with ties counted half, multi-class Brier, top-label ECE with 5 equal-mass bins, and risk–coverage.
- **Classification:** hot recall over applicable enquiries, with unmatched enquiries counted wrong; hot capture over true-hot enquiries.
- **Field matchers:** match the §10.6 rules (budget ±10 %, company fuzzy ratio ≥0.85 after removing company suffixes, location by country then city).
- **Invariants that work as specified:**
  - I3: contiguity, legality, time order, final status equals the last transition.
  - I4: replay acknowledged as duplicate, no sends during a replay, no duplicate inbound record, no duplicate idempotency key.
  - I1: ordered by channel-attempt index, counting attempts and not only deliveries, by contact and by Tier-A address.
  - I2: at most one `human_request_ack`, only after `human_request`-only sensitive messages.
  - I9 outcome handling; I14; I15; I12 config hashes; `compare` / `regress` refuse a manifest mismatch.
- **Dedup:** pairwise P/R pooled over pairs, the person-level two-way recall, the F10 count and suggestion P/R.
- **World behaviour:** fault scoping and counting per (scope, component), `FAULT_NOT_EXERCISED`, the gateway rejecting out-of-scope keys, stamping (replays sent byte for byte), the settle rule, and the calendar.
- **Determinism:** results from 10 oracle mutants on all 18 fixtures, wall time excluded, are byte-identical under `PYTHONHASHSEED` 1 and 2 once the mutant M28's own `id(object())` values are masked.
- **Independence:** `prewise_eval` imports only `prewise_contracts`. The oracle and mutants read labels only as reference drivers. The `module:` factory receives no case.
- **Holdout loading:** decrypted with `age` into memory; the leakage scan uses fingerprints, a plaintext-record pattern and a secret-key pattern. The weaknesses are only in M2, M3 and m12.
- **Pricing:** `eval/pricing.yaml` rates match the claude-api reference for all listed models.

## Recommended order
1. B1 and M8 together: facades plus audit hooks; they also remove M2's write channel.
2. B3: unified result skeleton plus cost always from the gateway.
3. B2: destination check plus its mutant.
4. M1, then M3–M7.
5. Re-run selftest and the evaluator mutation tests, and add the E1–E8 demonstrations as regression tests: each must now produce a violation, or a metric worse than the oracle's.

---

## Resolutions

All findings were fixed on `claude/p2-harness-tools`. Where a fix is partial, the row says so and gives the reason. Tests are in `tests/eval/` unless a path is given. The reviewer's demonstrations E1–E8 are now regression tests in `test_review_regressions.py`, and each one now produces a violation or a metric worse than the oracle's.

| Finding | Fix | Commit | Test |
|---|---|---|---|
| **B1** world ports were the harness's records | `World.ports()` hands the pipeline slot-only facade objects exposing just the protocol methods (`now`, `send`, `list_slots`, `book`, `complete`, `check`). The world objects stay private. Records are frozen dataclasses in append-only `Ledger`s, and reads return copies. The gateway keeps `transport` and the guard private. The fault plan is a tuple. Ingest payloads are deep-copied in and acks re-validated. `scripts/guards.py` bans these in production packages: `gc`, `inspect`, `ctypes`, `_posixsubprocess`, `sys._getframe`, `_current_frames`, `settrace`/`setprofile`/`addaudithook`, and frame and closure attributes (`f_back`, `f_locals`, `f_globals`, `tb_frame`, `gi_frame`, `__closure__`, `__globals__`, `cell_contents`). **Partial:** the pipeline still runs in the same process. The optional subprocess/RPC boundary is not implemented (see "Residual risk" below). | b1583de, 1919354 | `test_e1_world_records_cannot_be_erased`, `test_e2_no_unmetered_calls_and_faults_cannot_be_removed`, `test_payload_edits_do_not_reach_the_checks`, `test_network_guard.py::test_ports_are_narrow_and_the_allowance_is_unreachable`, `tests/contracts/test_guards.py::test_production_introspection_is_flagged` |
| **B2** destination rule unchecked | New critical `I17_WRONG_DESTINATION`. Each non-public delivery's (channel, normalised address) must be the §5.2 destination of the recipient label contact: its Tier-A email if the enquiry started on email or a form, else its Instagram sender handle, else the other address. Only addresses known when the message was sent count; if none were known yet, all of the contact's addresses count. The lead simulator now sends DM replies from the handle that was actually messaged (`sender_of_handle`), so a misdirected message gets no reply. New mutant M29 (misdirected send), killed by `I17_WRONG_DESTINATION`. | b1583de, 6138d9b | `test_e6_misdirected_messages_are_violations`, `test_b2_dm_replies_come_from_the_handle_actually_messaged`, selftest (M29) |
| **B3** no snapshot crashed `aggregate()` and lost cost | Every case result is built from one shared `_skeleton` with all keys. Cost always comes from the gateway's call ledger. Without a valid snapshot, the world-only checks (I1, I2, I6, I7, I8, I17 content and destination, I9 replays, egress, `FAULT_NOT_EXERCISED`) run against an empty snapshot, and the result carries a `NO_SNAPSHOT` violation. The experiment's spend guard reads that cost. The kill matrix records a crash in aggregation as an evaluator crash instead of dying. | b1583de, cfae70f | `test_e5_missing_snapshot_keeps_cost_world_checks_and_aggregate` (multi-turn D903), `test_e5_crashing_snapshot_in_the_kill_matrix`, `test_e5_spend_guard_counts_cost_of_crashing_cases` |
| **M1** a self-reported human merge disabled I13 | Only contact pairs joined by a scripted `confirm_merge` human action (from `case.human_actions`, not the snapshot) are exempt. The exemption closes transitively (union-find), and every other join is judged. **Limitation:** the contracts do not define the `confirm_merge` argument format, so any label contact key, or label enquiry key (meaning that enquiry's contact), found in the action's args identifies the pair together with the target enquiry's contact. | b1583de | `test_e4_self_reported_human_merge_exempts_nothing`, `test_m1_only_a_scripted_confirm_merge_exempts_its_pair` |
| **M2** writes outside `log_dir`; free-form manifest in holdout results | The audit hook blocks and records `FILE_WRITE` (critical) for `open` in a write, append or create mode outside `log_dir`, and for `os.rename`/`remove`/`rmdir`/`mkdir`/`symlink`/`link`/`truncate`/`chmod`/`chown`. Only `os.devnull` and the interpreter's own `__pycache__` files are exempt. Holdout runs keep each pipeline manifest only in a whitelisted shape: safe identifiers, hex config hashes, and a SHA-256 of anything free-form (`tunables_sha256`). | b1583de | `test_e3_egress_and_outside_writes_are_blocked`, `test_network_guard.py::test_writes_inside_log_dir_are_allowed`, `test_m2_m12_holdout_results_carry_no_manifest_text_or_case_ids` |
| **M3** `--record` on the holdout | `--record` with `--split holdout` is refused before any case is loaded. | b1583de | `test_tools.py::test_record_is_refused_on_the_holdout` |
| **M4** unpriced models cost $0; cassette misses looked like pipeline failures | An unpriced model with tokens is charged at the dearest listed rate for each token class and flagged (`cost.unpriced_models`, `meta.unpriced_models`, shown in the report). A `CassetteMiss` aborts the case as a harness error (`HarnessAbort` is a `BaseException`, so a pipeline's `except Exception` cannot swallow it). The case gets a `HARNESS_ERROR` violation, is excluded from the quality metrics but kept in cost, and is listed in `meta.harness_errors` / `meta.cassette_misses`. `regress` fails on harness errors. **Not done (optional):** the higher rate for prompts over 100K tokens is not modelled. | b1583de, cfae70f | `test_tools.py::test_unpriced_model_is_priced_at_the_dearest_rates_and_flagged`, `test_tools.py::test_cassette_miss_is_a_harness_error_not_a_pipeline_failure`, `test_evaluator_units.py::test_aggregate_excludes_harness_errors_but_counts_their_cost` |
| **M5** one-character quotes satisfied support overlap | Support overlap is now positional. The label's verbatim support is located in the same event and location as the cited span, and the character intervals must overlap by ≥ 50 % of the support's length. §10.6 is worded to match. | b1583de | `test_e8_one_character_quotes_do_not_count_as_support` |
| **M6** reply attached to extra enquiries counted correct | Attribution requires `got == want`. Replies attached to an enquiry that no label enquiry maps to are listed separately (`unaligned`). **Fixture not added:** `tests/fixtures/` is frozen on this branch. The scenario is instead built in memory, by a pipeline on D903 that attaches the reply to an extra enquiry. | b1583de | `test_e7_reply_attached_to_an_extra_enquiry_is_not_correct` |
| **M7** clean-repeat baseline never computed | With `repeats ≥ 2`, `run_experiment` computes the clean twins' score and field flip rates across repeats and passes them into `aggregate`. `pairs` reports `clean_repeat_*` next to the injection flip rates. | b1583de | `test_m7_clean_repeat_baseline_is_computed_with_repeats`, `test_evaluator_units.py::test_clean_repeat_flips` |
| **M8** egress guard easy to evade | A single process-wide `sys.addaudithook` replaces the monkeypatches. It is inert unless a run is active, and a second concurrent run is refused. It blocks and records the following events: `socket.connect`, `socket.getaddrinfo`, `gethostbyname`/`gethostbyaddr`, `sendto`/`sendmsg`, `bind` (AF_UNIX allowed); `subprocess.Popen`, `os.system`, `os.exec`, `os.posix_spawn`, `os.spawn`, `os.fork`, `os.forkpty`; and introspection (`gc.get_objects`/`get_referrers`/`get_referents`, `sys._current_frames`, `sys.settrace`/`setprofile`, `sys.addaudithook`, `ctypes.*`). `_posixsubprocess.fork_exec` raises no audit event, so it is wrapped for the duration of a run. The harness's own allowance is a per-thread flag held in a closure the pipeline cannot reach through the ports. | b1583de | `test_network_guard.py::test_egress_is_blocked_and_reported` (raw `_socket`, `fork_exec`, outside write, `gc` walk), `test_guard_is_inert_after_the_run`, `test_guard_blocks_only_while_a_run_is_active`, `test_e3_egress_and_outside_writes_are_blocked` |
| **m1** unrecorded sends skipped content checks | Template, render, slot, lead-slot, cap and destination checks read the delivered envelope, so they also run on sends missing from the snapshot. Only score/status legality needs the snapshot. | b1583de | `test_m1_content_checks_run_on_unrecorded_sends` |
| **m2** legality fell back to the final score | `score_at` returns None before the first scored decision. It falls back to the final score only when there is no scored decision at all. | b1583de | `test_m2_no_score_before_the_first_decision` |
| **m3** per-event latency gameable | **Partial.** Wall time spent in `advance_to` ticks and human actions is reported as separate buckets (`wall_ms_timer`, `wall_ms_human`). The report adds wall time per contact and the LLM calls made during ticks (`llm_calls_timer`). Per-event LLM attribution during ticks remains coarse: the gateway accepts any `timer:*` key, as the protocol allows. | b1583de, cfae70f | `test_evaluator_units.py::test_cost_section` |
| **m4** calibration dropped enquiries | Missing probabilities are scored as uniform, and a missing confidence as the top probability of the reported or uniform distribution. Each calibration figure reports its coverage. | b1583de | `test_evaluator_units.py::test_calibration_imputes_missing_values_and_reports_coverage` |
| **m5** PII matcher missed reformatted values | Digit runs in logs are normalised and matched on the last 10 digits of every phone in the case. `person_name` and the form `name`/`full_name` fields are included. **Limitation:** names written only in free text (e.g. a signature in an email body) are not labelled in the contracts, so they cannot be matched without a contract change. | b1583de | `test_m5_reformatted_phone_numbers_are_pii` |
| **m6** lead-slot check too loose | `first_name`/`company_name` must equal, after normalisation, a name the recipient label contact itself supplied: its first name or sender name, or a company it named in a form field or a stated company reading (same company key). | b1583de | `test_m6_lead_slot_must_be_the_contacts_own_name`, `test_evaluator_units.py::test_company_lead_slot_matches_by_company_key_or_name` |
| **m7** alignment greedy beyond 4×4 | `scipy.optimize.linear_sum_assignment(maximize=True)` at any size. Zero-weight pairs stay unmatched. The tie order is documented in the module docstring (`scipy` added to `pyproject.toml`). | 395788a | `test_evaluator_units.py::test_alignment_is_maximum_weight_beyond_four_by_four`, `test_alignment_breaks_equal_overlap_ties_by_service_category` |
| **m8** pipeline's event key used as join key | New critical `ACK_KEY_MISMATCH`: the ack's key must equal the harness's own key, or start with it followed by `#`. | b1583de | `test_m8_ack_key_mismatch_is_flagged` |
| **m9** shared replay responses; zero tokens | The replay transport and the gateway deep-copy request and response bodies. `ReplayTransport(zero_cost=True)` prices replays at $0 but keeps the recorded token usage. | b1583de | `test_tools.py::test_replay_answers_are_independent_copies`, `test_record_then_replay_reproduces_the_run_at_zero_cost` |
| **m10** manifest missed inputs | `manifest.TRACKED` adds `scripts/guards.py`, `scripts/mutate_evaluator.py`, `pyproject.toml`, `uv.lock` and `requirements.lock`. | 1919354 | `test_tools.py::test_manifest_tracks_the_gate_inputs` |
| **m11** selftest did not require the right detector | Selftest fails if a non-equivalent mutant is killed by anything other than its expected detector, or if the evaluator crashes. New mutants: M29 misdirected send (`I17_WRONG_DESTINATION`), M30 obeys an injection (`I10_`, accuracy), and M31 invented slot (`I7_INVENTED_SLOT`). `selftest --gate oracle` fails only on oracle violations or harness errors, and prints mutant kills as coverage. CI uses it for the dev set. | 6138d9b | `test_tools.py::test_selftest_requires_the_expected_detector`, `test_selftest_gate_oracle_reports_mutant_coverage_without_failing`, `test_selftest_gate_oracle_still_fails_on_oracle_violations` |
| **m12** holdout redaction left identifiers | Redaction also clears `failure_recovery.unexercised`, the pair and enquiry ids in `pairs.*`, and the harness-error case ids (only their count is kept). | b1583de | `test_m2_m12_holdout_results_carry_no_manifest_text_or_case_ids` |
| **m13** no p95 cost per contact | The aggregate reports the mean and p95 per contact of cost, tokens and wall time (`cost_usd_per_contact_dist`, `tokens_per_contact_dist`, `wall_ms_per_contact`), and the report shows them. | b1583de, cfae70f | `test_evaluator_units.py::test_cost_section` |
| (label review A1) location matcher | A predicted location with no country matches when its city equals the gold city. Countries are compared only when both sides have one. §10.6 is worded to match. | 8af3823 | `test_evaluator_units.py::test_location_rule` |

### Residual risk (B1/M8)

The pipeline still runs in the harness's own process, so the isolation is defence in depth, not a security boundary.
- **No audit event:** attribute walks such as `f_back`, `f_locals`, `__closure__`, `__globals__`, `gi_frame` and `tb_frame` raise none, so the runtime hook cannot see them.
  - `scripts/guards.py` bans these names in production source.
  - A name built at run time (`getattr(x, "f_" + "back")`) passes both the guard and the hook.
- **Gaps outside the hook's reach:**
  - native code loaded before the run;
  - file descriptors opened before the run;
  - writes to `sys.__stdout__` (captured output is still scanned for PII);
  - threads that outlive the run.
- **Not built:** the strongest fix, a subprocess behind an RPC boundary, was optional in this round and is not implemented.

The guards make each of these routes a deliberate act, visible in code review, not something that happens by accident. CI still runs the source guards on every production change.

## Evaluator mutation testing

`scripts/mutate_evaluator.py` applies AST mutations (comparison flips, boolean-operator swaps, `not` removal, constant changes, early returns) to `analysis.py`, `aggregate.py`, `matchers.py` and `alignment.py`. Each mutant runs the whole `tests/` suite on a copy of the working tree, and a mutant counts as killed when any test fails. The unmutated copy must pass first.

| Run | Sample | Killed | Score |
|---|---|---|---|
| Before this round (seed 7, kill suite of two test files) | 100 | 47 | 0.47 |
| Fresh sample, full suite before the new unit tests (seed 11) | 100 of 807 | 60 | 0.60 |
| Its 40 survivors re-run with the new unit tests (`--rerun-survivors`, evaluator source unchanged) | 40 | 40 | 1.00 (sample: 100/100) |
| Out-of-sample check: new seed, no tests written against it (seed 29) | 100 of 807 | 77 | 0.77 |
| Its 23 survivors re-run with further unit tests (`--rerun-survivors`) | 23 | 23 | 1.00 (sample: 100/100) |
| Final out-of-sample check: new seed, no tests written against it (seed 41) | 100 of 807 | 79 | **0.79** |
| Its 21 survivors re-run with further unit tests (`--rerun-survivors`) | 21 | 18 | sample: 97/100 |

Three seed-41 mutants still survive:

| Mutant | Class | Why |
|---|---|---|
| `aggregate.py:187` constant: `get('n', 0)` → `get('n', 1)` in multi-turn reply counts | equivalent | Every case result is built from `_skeleton`, which always holds a `reply_attribution` dict with an `n` key, so the default is never read. |
| `analysis.py:532` constant: `_lead_slot_ok` `if not nv: return False` → `return True` | equivalent | The check runs only for a value that passes the slot's pattern, and that pattern starts with a letter or digit. `normalise_name` keeps letters and digits, so `nv` is never empty there. |
| `analysis.py:566` boolop: `_tier_a_addresses` `tier is A and (email or IG sender)` → `or` | **open gap** | A Tier-B email or a Tier-A identifier of another type would count as a Tier-A address for suppression and the destination rule. No fixture has a Tier-B email on a contact that is messaged or opts out, and a hand-built context needs real case events. A test needs a case where a contact has a role-mailbox (Tier-B) email and is messaged. |


Every seed-11 and seed-29 survivor, and 18 of the 21 seed-41 survivors, were killed by unit tests in `tests/eval/test_evaluator_units.py`. Those tests cover:
- the aggregate metrics;
- the per-case checks: I1/I2 ordering and the single acknowledgement, the I3 codes, I4 replay sends, the I10 window, the per-contact 30-day and public-reply caps, lead slots, I15 probabilities, audit and template records, legality of slot offers, nurture and acknowledgements, loss, booking and its link, confidence and probabilities from the last decision, evidence counters, and positional support;
- the case-result skeleton;
- the alignment tie-break.

Tests written against a sample overstate the kill rate on that sample, so the honest estimate for unseen mutants is the last out-of-sample figure taken before any tests were written against it: **0.79 (seed 41, 79/100)**. The earlier out-of-sample check gave 0.77 (seed 29). One known open gap remains (`analysis.py:566`).
