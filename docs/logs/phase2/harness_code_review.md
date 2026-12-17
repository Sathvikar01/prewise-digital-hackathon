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

(Filled in when the fixes land; each row names the commit and the regression test that demonstrates the fix.)
