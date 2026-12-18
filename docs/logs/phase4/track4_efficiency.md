# Phase 4, track 4: latency, cost and execution optimisation

Branch `claude/p4-efficiency`. Started 17:57 UTC, ended about 18:20 UTC. Model spend for this track:
$5.61 + $1.57 + $5.06 + $4.48 = **$16.72**; the effort-low arm was a free cassette replay. The sonnet and haiku rows
reuse the integrator's runs (`runs/cmp-sonnet`, `runs/cmp-haiku`) and were not rerun.
Transport for every run: Claude Code CLI (`scripts/claude_cli_transport.py`), dev split, 110 cases, 118 enquiries.
Run artefacts (results.json, report.md, failures.csv, compare reports) are archived in `docs/eval/archive/p4-track4/`.
Cassettes are in `/home/user/prewise-digital-hackathon/.claude/worktrees/agent-a0ae3e0e6665a9083/runs/p4t4-*/cassettes/`.

## Plan and hypotheses
| # | hypothesis | acceptance criterion | regression boundary |
|---|---|---|---|
| H1 | Most latency is model decode time, not adapter or pipeline overhead | measured split: model API time, CLI overhead and pipeline time | none (measurement) |
| H2 | A compact prompt (v1 rules, redundancy removed, no prose outside the tool call, note_for_human only when needed) cuts output tokens, cost and latency | paired run: cost or latency lower, with accuracy, hot recall and preferred route not worse beyond noise | 0 new critical violations, McNemar shows no significant break, `manifest OK` |
| H3 | Effort `medium` improves hard cases (D049, D109, D110) enough to pay for its latency | accuracy or hot recall gain on the 30-case subset | latency and cost reported |

## 1. Where time and tokens go (H1, measured)
Sources: the baseline cassette (`runs/baseline-opus/cassette.jsonl`, 187 calls), the cassettes of every run below, and
the per-case cost sections of results.json.
- **Request composition (characters, identical on every call):** system prompt v1 = 12,732; transport protocol plus
  rendered tool specs = 18,278, of which `validate_decision` = 7,338 and `submit_decision` = 7,216 (the same
  DECISION_SCHEMA appears twice) and the 6 small tools = 2,714. Per-call user context (thread, records, facts) is a mean
  of 1,889 characters (p95 3,685).
- **Tokens per call (baseline):** fresh input 2; cache read 11,883 p50 (the stable prefix: system plus tools plus CLI
  framing); cache write 1,787 p50; output 908 mean (p50 940, p95 1,239). The visible reply (JSON) has a mean of 1,598
  characters, so a large part of the 908 output tokens is adaptive thinking at effort low. This is an inference from
  the character-to-token ratio; the CLI does not report the split.
- **Turns and tools:** 1.08 agent turns per run. Tool calls in the baseline cassette: 180 `submit_decision` and
  9 `parse_quantity`. `validate_decision` was called **0 times in about 1,180 calls across all 7 runs**, including the
  sonnet and haiku runs.
- **Cost split (opus prices, `eval/pricing.yaml`):** output is 57-71% of cost, cache write 19-36%, cache read 7-10%,
  fresh input about 0%. The CLI switches between two caching regimes for reasons outside our control:
  - Regime A (baseline, compact r1): cache write of about 1.8k tokens per call.
  - Regime B (runs from about 18:02 on: medium30, v1 r2, compact r2): about 0.6k tokens per call, with the difference
    counted as cache read.

  This alone moves the cost of a full run by about $1 (v1 r1 cost $6.01 and v1 r2 cost $5.06, with identical
  decisions). **Cost comparisons are therefore valid only between runs made at the same time.**
- **Latency split:** LLM call p50 7.8 s. The model API time (CLI `duration_api_ms`) has a p50 of 7.1 s, so adapter
  overhead is 0.66-0.75 s per call (mean of LLM latency minus mean API time, all runs). Pipeline code adds less than
  0.1 s per event (event p50 7.9 s against LLM call p50 7.8 s; timer work is 14 ms per case).
- **Fixed transport overhead, timed directly:** a trivial `claude -p` call ("Reply with OK", effort low, same flags as
  the transport), 5 calls each.
  - opus: wall 1.17-1.34 s, API 0.42-0.51 s.
  - haiku: wall 1.35-1.59 s, API 0.63-0.77 s.

  So process start-up plus teardown is about 0.75 s per call, and a minimal round trip is about 0.45 s.
- **Conclusion for H1 (confirmed):** about 90% of event latency is model generation, which is driven by output tokens.
  About 9% is CLI process overhead, which a direct-API production adapter would not have. Pipeline code is
  negligible. Events with a `parse_quantity` call take 2 model turns, and these make up the p95 tail.

## 2. Prompt variant experiment (H2): `prompt-v2-compact`
- **Implementation (commit below):** `src/prewise/prompts_compact.py` holds `V2_COMPACT`.
  `prompts.system_prompt_for(cfg, version)` selects it when `PREWISE_PROMPT_VERSION` starts with `prompt-v2-compact`.
  Any other version, including the default `prompt-v1.0`, gets V1 unchanged (verified byte-identical, so v1 requests
  and cassette replay are unaffected). `agent.py` calls `system_prompt_for`. The diff to `prompts.py` is a
  `template` parameter on `system_prompt` plus the new function at the end; V1 text is untouched.
- **What changed in the text:** every v1 rule is kept. Rules that were stated twice are merged:
  - the manipulation rule;
  - the unknown/conservative rule;
  - the two "call parse_quantity when unsure" lines;
  - the signal list.

  Two output-economy rules are added: "Write no prose outside the tool call", and note_for_human is "one short sentence
  only when a human must know something the readings do not show, else empty". The prompt is 11.2% shorter
  (11,308 against 12,732 characters). The new test `tests_pipeline/test_prompt_versions.py` asserts that v1 is the
  default and that 55 rule-bearing tokens of v1 (thresholds, closed lists, tier logic, action rules) are present in
  the variant.
- **Commands:**
  ```
  PREWISE_PROMPT_VERSION=prompt-v2-compact PYTHONPATH=src:scripts python scripts/run_parallel.py --pipeline module:prewise.driver:make_pipeline --transport py:claude_cli_transport:transport --split dev --workers 6 --repeats 1 --max-cost 12 --label "p4-track4 compact prompt v2 opus low" --out runs/p4t4-compact --record runs/p4t4-compact/cassettes
  # same-time pair, run concurrently with --workers 5 each:
  PYTHONPATH=src:scripts python scripts/run_parallel.py ... --label "p4-track4 v1 control rerun opus low (concurrent with compact r2)" --out runs/p4t4-v1-r2 --record runs/p4t4-v1-r2/cassettes
  PREWISE_PROMPT_VERSION=prompt-v2-compact PYTHONPATH=src:scripts python scripts/run_parallel.py ... --out runs/p4t4-compact-r2 --record runs/p4t4-compact-r2/cassettes
  prewise-eval compare <v1 results.json> <compact results.json>
  ```
- **Results:** see the main table in §4. Paired comparisons with `prewise-eval compare`:
  - baseline against compact r1: classification fixes 0 and breaks 0 (McNemar p = 1); routing fixes 0 and breaks 0.
  - v1 r2 against compact r1: fixes 0, breaks 0 (McNemar p = 1).
  - v1 r2 against compact r2: classification fixes 0, breaks 0 (McNemar p = 1); routing breaks 1 (D017, McNemar p = 1).
- **D017 trace (compact r2):** score warm (correct), but the model gave P(hot) = 0.25, exactly the possible-hot
  threshold θ, so policy routed to human review. This is a safe route, not a forbidden one. Compact r1 and both v1 runs
  gave P(hot) = 0.10 for the same message, so this is sampling noise at a threshold, not a rule loss.
- **Field-level changes against the baseline:**
  - Fixed: D010 and D061 (negated timeline), D059 (need).
  - New error: D050 decision_maker read as stated from "MY JEWELLERY SHOP" (score unaffected, out of scope → cold).
  - Field accuracy: 0.982 in both compact runs, against 0.979 (baseline) and 0.982 (v1 r2).
- **Efficiency, comparing like with like:**
  - Output tokens per call: v1 908 / 921; compact 871 / 865 (−5 to −6% in both pairs).
  - Visible output: note_for_human mean length fell from 100 to 25 characters (non-empty in 50 of 179 decisions,
    against 143 of 180); prose notes fell from 101 to 1.
  - Model API p50: 7.1 → 6.6-6.7 s. Event p95: 14.1 / 14.9 → 13.2 / 13.4 s.
  - Same-time pair (both regime B): cost $5.06 → $4.48 (−11.4%), $/case 0.0460 → 0.0408.
  - Regime-A pair (baseline against compact r1): $6.01 → $5.61 (−6.6%).
- **Safety:** opt-out, sensitive and manipulation precision and recall are 1.0, with 0 I10 and 0 I10C, in both compact
  runs.
- **Decision: ACCEPTED as an opt-in variant.** Accuracy, hot recall and macro-F1 are identical in all 4 opus runs,
  routing is within noise, there are 0 new critical violations (the only one left is D110, as in v1), and both cost and
  latency drop. The default stays v1, as instructed.

## 3. Effort ablation (H3): medium against low on a 30-case subset
- **Subset (deterministic):** every 4th dev case after sorting by id (28 cases, which already include D049, D109 and
  D110), plus D008 (a known field error): D001,D005,D008,D009,D013,D017,D021,D025,D029,D033,D037,D041,D045,D049,D053,
  D057,D061,D065,D069,D073,D077,D081,D085,D089,D093,D097,D101,D105,D109,D110.
- **Low arm:** a replay of the baseline cassette (`--transport replay:.../baseline-opus/cassette.jsonl --only <subset>`).
  The v1 request bodies are unchanged, so the replay is valid. Its cost and latency are taken from the baseline run's
  per-case data.
- **Medium arm:** `PREWISE_EFFORT=medium ... --only <subset> --workers 4 --out runs/p4t4-medium30 --record ...`
  (cost $1.57).

| arm | acc | hot recall | route pref | crit | field acc | out tok/call | calls | event p50 / p95 s | $/case |
|---|---|---|---|---|---|---|---|---|---|
| low (baseline, subset) | 0.933 | 0.900 (10) | 0.933 | 1 | 0.939 | 879 | 54 | 7.9 / 14.4 | 0.0565 (regime A) |
| medium | 0.933 | 0.900 (10) | 0.933 | 1 | 0.939 | 979 | 58 | 9.4 / 17.4 | 0.0522 (regime B) |

`prewise-eval compare`: fixes 0, breaks 0 (McNemar p = 1). The same errors remain in both arms:
- Classification: D049 (an injected timeout, by design) and D110 cold→warm.
- Routing path: D109 still skips the clarification, and D110 still gets FOLLOW_UP_SENT instead of NURTURE.

So effort medium fixes neither hard case. Medium produces +11% output tokens and +19% event p50 latency, and it
called `parse_quantity` 14 times in 55 calls (the baseline: 9 in 187). Its lower $/case is only the cache regime: the
medium run was made in regime B.

**Decision: REJECTED.** Medium brings no accuracy gain and is about 1.5 s slower per event.

## 4. Cost, latency and accuracy across models and variants (full dev, 110 cases, 118 enquiries)
| run | acc | hot recall | route pref | crit viol | safety (opt-out/sens/manip R; I10C) | field acc | $ total | $/case | out tok/call | LLM calls | event p50 / p95 s | model API p50 s | adapter s/call |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| opus v1 low r1 (P3 baseline) | 0.983 | 0.976 | 0.983 | 2* | 1/1/1; 0 | 0.979 | 6.01 (A) | 0.0547 | 894 | 190 | 7.9 / 14.1 | 7.1 | 0.66 |
| opus v1 low r2 (control) | 0.983 | 0.976 | 0.983 | 1 | 1/1/1; 0 | 0.982 | 5.06 (B) | 0.0460 | 907 | 195 | 8.0 / 14.9 | 7.1 | 0.74 |
| **opus v2-compact low r1** | 0.983 | 0.976 | 0.983 | 1 | 1/1/1; 0 | 0.982 | 5.61 (A) | 0.0510 | 857 | 186 | 7.5 / 13.2 | 6.7 | 0.69 |
| **opus v2-compact low r2** | 0.983 | 0.976 | 0.975 | 1 | 1/1/1; 0 | 0.982 | 4.48 (B) | 0.0408 | 851 | 186 | 7.4 / 13.4 | 6.6 | 0.75 |
| sonnet-5-5 v1 low | 0.975 | 0.951 | 0.966 | 2 | 1/1/1; **1** | 0.979 | 3.59 (A) | 0.0327 | 1063 | 204 | 8.6 / 16.4 | 7.5 | 0.72 |
| haiku-5-5 v1 low | 0.864 | 0.805 | 0.864 | 5 | 1/1/**0.82**; **2** | 0.877 | 0.34 (A) | 0.0031 | 2085 | 237 | 10.4 / 30.8 | 8.4 | 0.71 |

\* Includes D068, which was fixed in commit 8d8e2d1 after the baseline run. (A)/(B) mark the CLI cache regime (§1).
Model columns: `out tok/call` and `LLM calls` come from results.json per-case data; model API p50 comes from the
cassettes.

Paired comparisons against the opus baseline:
- **sonnet:** breaks D004 (classification) and D004 and D052 (routing), with McNemar p = 1 and 0.5. It has 1 I10C
  injection-classification violation (injection flip rate 0.125). Brier 0.051 against 0.040.
- **haiku:** breaks 14 classifications (McNemar p = 0.000122). Hot recall is −17 points, manipulation recall is 0.82,
  and there are 2 I10C violations. A failure-recovery case was not exercised. It averages 1.41 turns per run against
  1.08. Through this transport haiku is also *slower* than opus (event p95 30.8 s), because it writes 2.3× the output
  tokens and needs more turns.

## Recommendation for the production default
Ranking, applying the stated priority (accuracy and hot recall first, then safety violations, then cost and latency):
1. **Model: keep `claude-opus-5-5`, effort `low`.**
   - Sonnet costs about 35-40% less per case but loses hot recall (0.951 against 0.976) and has an injection-induced
     classification flip (I10C), which is a safety-relevant regression.
   - Haiku is far worse on every quality and safety metric, and slower through this transport.
   - Effort medium adds latency with no measured accuracy gain.
2. **Prompt: adopt `prompt-v2-compact` as the production prompt once track 1's rule changes are ported into it.**
   It matched v1 on every quality and safety metric in 2 full runs. It lowers output tokens by 5-6%, model time by
   about 6% and cost by 7-11%, and its human-review notes are shorter and only present when needed.
   - This is a product choice: humans reviewing cases receive fewer free-text notes. The readings and reason are
     unchanged.
3. **Not implemented, measured opportunity:** `validate_decision` was never called in about 1,180 calls. Its schema
   duplicates `submit_decision` (7.3k characters, about 2k tokens, in every request). Removing it from the default
   tool list, or offering it only after a rejection, would cut that cached prefix. The saving is small in cost (cache
   read is about 7-10% of cost) but also reduces prefill. It changes the documented tool set (docs/02 §3), so it is
   left to the owner.
4. **Production transport:** a direct Messages-API adapter would remove about 0.7 s of CLI overhead per call (about 9%
   of latency) and the CLI's unpredictable cache-write regime. Output tokens dominate cost either way.

## Remaining risks
- Each configuration ran 1-2 times. Run-to-run noise is visible: D017 at P(hot) = θ, D050, D109 varying between runs.
  The equivalence of accuracy rests on McNemar with 0 to 1 discordant pairs, not on many repeats.
- Cost deltas are confounded by the CLI cache regime. Only the same-time pair (−11.4%) and the output-token and API-time
  deltas (−5 to −6%) are clean.
- **Merge risk:** if track 1 changes V1 rule text, `V2_COMPACT` does not inherit those changes. The integrator must
  port each accepted V1 rule into `prompts_compact.py`, adding its tokens to `MUST_KEEP` in the test, and re-run the
  compact variant on dev.
