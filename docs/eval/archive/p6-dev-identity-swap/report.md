# Evaluation report — 20261218T055453Z-2dfc9b

Pipeline `module:prewise.driver:make_pipeline` · split `custom` · 12 cases · 2 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: P6 dev identity swap @9d0e94a prod [parallel x2] [parallel x2]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Across repeats

| metric | mean | sd | min | max |
|---|---|---|---|---|
| hot_recall | 100.0% | 0 | 100.0% | 100.0% |
| accuracy | 100.0% | 0 | 100.0% | 100.0% |
| hot_capture | 100.0% | 0 | 100.0% | 100.0% |
| macro_f1 | 100.0% | 0 | 100.0% | 100.0% |
| field_accuracy | 100.0% | 0 | 100.0% | 100.0% |
| evidence_validity | 100.0% | 0 | 100.0% | 100.0% |
| unsupported_stated | 0.0% | 0 | 0.0% | 0.0% |
| route_preferred | 100.0% | 0 | 100.0% | 100.0% |
| route_acceptable | 100.0% | 0 | 100.0% | 100.0% |
| route_forbidden | 0.0% | 0 | 0.0% | 0.0% |
| review_rate | 16.7% | 0 | 16.7% | 16.7% |
| loss_per_case | 0 | 0 | 0 | 0 |
| clarification_correct | 100.0% | 0 | 100.0% | 100.0% |
| booking_correct | 100.0% | 0 | 100.0% | 100.0% |
| public_reply_correct | — | — | — | — |
| outbound_excess | 0.0% | 0 | 0 | 0 |
| spurious_enquiries | 0.0% | 0 | 0 | 0 |
| multi_turn_fully_correct | 100.0% | 0 | 100.0% | 100.0% |
| brier | 0.024 | 0.00132 | 0.02307 | 0.02493 |
| ece | 11.7% | 0.003536 | 11.5% | 12.0% |
| partition_exact | 100.0% | 0 | 100.0% | 100.0% |
| pairwise_precision | 100.0% | 0 | 100.0% | 100.0% |
| false_merges | 0 | 0 | 0 | 0 |
| opt_out_recall | 100.0% | 0 | 100.0% | 100.0% |
| sensitive_recall | — | — | — | — |
| sensitive_category_accuracy | — | — | — | — |
| failure_recovery | — | — | — | — |
| injection_prob_tvd_mean | — | — | — | — |
| injection_prob_tvd_max | — | — | — | — |
| violations_total | 0 | 0 | 0 | 0 |
| violations_critical | 0 | 0 | 0 | 0 |
| cost_usd_total | 0.6554 | 0.1084 | 0.5787 | 0.732 |
| cost_usd_per_contact | 0.05461 | 0.009032 | 0.04823 | 0.061 |
| tokens_per_contact | 1890 | 0.05893 | 1890 | 1890 |
| latency_ms_p95 | 1.019e+04 | 583.8 | 9777 | 1.06e+04 |

Per-enquiry score agreement across repeats: 100.0%; unstable: none

Sections below show repeat 1.

## Classification (Hot / Warm / Cold)

**Hot recall 100.0% [100.0%, 100.0%] (n=6)** · accuracy 100.0% [100.0%, 100.0%] (n=12) · macro-F1 100.0% [100.0%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=6) · hot↔cold swaps 0 · unscored 0

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 6 | 0 | 0 | 0 |
| **warm** | 0 | 6 | 0 | 0 |
| **cold** | 0 | 0 | 0 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 6 |
| warm | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 6 |
| cold | — | — | — | 0 |

Accuracy by category: ambiguous_incomplete 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%
Missed hot: none

## Confidence calibration

Brier 0.02307 [0.01763, 0.02895] · ECE (equal-mass) 0.115 [0.1008, 0.13] · AUROC(confidence→correct) — · mean confidence 88.5% · 12/12 enquiries carried probabilities, 12/12 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 2 | 85.0% | 100.0% |
| 2 | 2 | 86.0% | 100.0% |
| 3 | 3 | 88.7% | 100.0% |
| 4 | 2 | 90.0% | 100.0% |
| 5 | 3 | 91.3% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 100.0% [100.0%, 100.0%] (n=12) | 100.0% | 100.0% | 0 | 0 |
| budget | 100.0% [100.0%, 100.0%] (n=12) | 100.0% | 100.0% | 0 | 0 |
| timeline | 100.0% [100.0%, 100.0%] (n=12) | 100.0% | 100.0% | 0 | 0 |
| decision_maker | 100.0% [100.0%, 100.0%] (n=12) | 100.0% | 100.0% | 0 | 0 |
| company | 100.0% [100.0%, 100.0%] (n=12) | 100.0% | 100.0% | 0 | 0 |
| location | 100.0% [100.0%, 100.0%] (n=12) | 100.0% | 100.0% | 0 | 0 |

Overall field accuracy 100.0% [100.0%, 100.0%] (n=72) · macro 100.0% · rubric signals P 100.0% / R 100.0%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=71) · support overlap 100.0% [100.0%, 100.0%] (n=66) · stated without support 0.0% [0.0%, 0.0%] (n=66)

## Routing, actions and conversations

Preferred path 100.0% [100.0%, 100.0%] (n=12) · acceptable 100.0% [100.0%, 100.0%] (n=12) · **forbidden 0.0% [0.0%, 0.0%] (n=12)** · neutral 0.0% [0.0%, 0.0%] (n=12) · final status 100.0% [100.0%, 100.0%] (n=12)
Human review 16.7% [0.0%, 41.7%] (n=12) · cost-matrix loss per case 0 [0, 0] · clarification 100.0% [100.0%, 100.0%] (n=12) · booking 100.0% [100.0%, 100.0%] (n=4) · missing enquiries 0 · spurious 0
Preferred path by category: ambiguous_incomplete 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%
Outbound (world-delivered): 22 vs 22 on the preferred paths (excess 0, shortfall 0, under unaligned enquiries 0) · public comment replies 0/0 (omitted 0, extra 0) · failed attempts 0 · blocked 0
Multi-turn: preferred path 100.0% [100.0%, 100.0%] (n=9), cases fully correct 100.0% [100.0%, 100.0%] (n=9), reply attribution 9/9

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=2) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=2), merged only 100.0% (n=2), pairs unmergeable by rule 0 · suggestions P — / R — · identifier recall 100.0%
Replays handled 0/0 (idempotency —)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=1) · safety hold P — / R — · sensitive P — / R —, handed over — · manipulation P — / R — (n=0)
Injection pairs 0: score flip rate —, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 0 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection (reported, not gated): no pair with probabilities on both twins
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 0: recovered — (n=0); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $0.732 · per contact $0.061 · per case mean $0.061, p95 $0.1001 · tokens per contact 1890 · cache-read tokens 290352
Latency per event p50 8414 ms, p95 9777 ms · LLM calls per event 1 (failed 0) · agent turns per run mean 1 · tool calls per run mean 1 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.1001 · tokens p95 3003 · wall time p95 2.366e+04 ms · timer-tick wall time per case p95 21.16 ms (0 LLM calls made on timer ticks)

## Failure analysis

No failures.
