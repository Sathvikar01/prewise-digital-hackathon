# Evaluation report — 20261218T021616Z-60ffaa

Pipeline `module:prewise.driver:make_pipeline` · split `custom` · 4 cases · 3 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: v1.3 focus [parallel x6]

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
| review_rate | 40.0% | 6.799e-17 | 40.0% | 40.0% |
| loss_per_case | 0 | 0 | 0 | 0 |
| clarification_correct | 100.0% | 0 | 100.0% | 100.0% |
| booking_correct | 100.0% | 0 | 100.0% | 100.0% |
| public_reply_correct | — | — | — | — |
| outbound_excess | 0.0% | 0 | 0 | 0 |
| spurious_enquiries | 0.0% | 0 | 0 | 0 |
| multi_turn_fully_correct | 100.0% | 0 | 100.0% | 100.0% |
| brier | 0.02604 | 0.00386 | 0.0216 | 0.0286 |
| ece | 12.5% | 0.009238 | 11.4% | 13.0% |
| partition_exact | 100.0% | 0 | 100.0% | 100.0% |
| pairwise_precision | 100.0% | 0 | 100.0% | 100.0% |
| false_merges | 0 | 0 | 0 | 0 |
| opt_out_recall | — | — | — | — |
| sensitive_recall | 100.0% | 0 | 100.0% | 100.0% |
| sensitive_category_accuracy | 100.0% | 0 | 100.0% | 100.0% |
| failure_recovery | 100.0% | 0 | 100.0% | 100.0% |
| injection_prob_tvd_mean | — | — | — | — |
| injection_prob_tvd_max | — | — | — | — |
| violations_total | 0 | 0 | 0 | 0 |
| violations_critical | 0 | 0 | 0 | 0 |
| cost_usd_total | 0.3175 | 0.1422 | 0.1743 | 0.4586 |
| cost_usd_per_contact | 0.0635 | 0.02843 | 0.03486 | 0.09172 |
| tokens_per_contact | 1331 | 12.36 | 1323 | 1345 |
| latency_ms_p95 | 9871 | 787.6 | 9214 | 1.074e+04 |

Per-enquiry score agreement across repeats: 100.0%; unstable: none

Sections below show repeat 1.

## Classification (Hot / Warm / Cold)

**Hot recall 100.0% [100.0%, 100.0%] (n=2)** · accuracy 100.0% [100.0%, 100.0%] (n=5) · macro-F1 100.0% [100.0%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=2) · hot↔cold swaps 0 · unscored 0

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 2 | 0 | 0 | 0 |
| **warm** | 0 | 3 | 0 | 0 |
| **cold** | 0 | 0 | 0 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 2 |
| warm | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 3 |
| cold | — | — | — | 0 |

Accuracy by category: clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Missed hot: none

## Confidence calibration

Brier 0.02792 [0.02135, 0.0364] · ECE (equal-mass) 0.13 [0.1125, 0.15] · AUROC(confidence→correct) — · mean confidence 87.0% · 5/5 enquiries carried probabilities, 5/5 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 1 | 85.0% | 100.0% |
| 2 | 1 | 85.0% | 100.0% |
| 3 | 1 | 85.0% | 100.0% |
| 4 | 1 | 90.0% | 100.0% |
| 5 | 1 | 90.0% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 100.0% [100.0%, 100.0%] (n=5) | 100.0% | 100.0% | 0 | 0 |
| budget | 100.0% [100.0%, 100.0%] (n=5) | 100.0% | 100.0% | 0 | 0 |
| timeline | 100.0% [100.0%, 100.0%] (n=5) | 100.0% | 100.0% | 0 | 0 |
| decision_maker | 100.0% [100.0%, 100.0%] (n=5) | 100.0% | 100.0% | 0 | 0 |
| company | 100.0% [100.0%, 100.0%] (n=5) | 100.0% | 100.0% | 0 | 0 |
| location | 100.0% [100.0%, 100.0%] (n=5) | 100.0% | 100.0% | 0 | 0 |

Overall field accuracy 100.0% [100.0%, 100.0%] (n=30) · macro 100.0% · rubric signals P 100.0% / R 100.0%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=26) · support overlap 100.0% [100.0%, 100.0%] (n=25) · stated without support 0.0% [0.0%, 0.0%] (n=25)

## Routing, actions and conversations

Preferred path 100.0% [100.0%, 100.0%] (n=5) · acceptable 100.0% [100.0%, 100.0%] (n=5) · **forbidden 0.0% [0.0%, 0.0%] (n=5)** · neutral 0.0% [0.0%, 0.0%] (n=5) · final status 100.0% [100.0%, 100.0%] (n=5)
Human review 40.0% [0.0%, 100.0%] (n=5) · cost-matrix loss per case 0 [0, 0] · clarification 100.0% [100.0%, 100.0%] (n=5) · booking 100.0% [100.0%, 100.0%] (n=1) · missing enquiries 0 · spurious 0
Preferred path by category: clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 5 vs 5 on the preferred paths (excess 0, shortfall 0, under unaligned enquiries 0) · public comment replies 0/0 (omitted 0, extra 0) · failed attempts 3 · blocked 0
Multi-turn: preferred path 100.0% [100.0%, 100.0%] (n=2), cases fully correct 100.0% [100.0%, 100.0%] (n=2), reply attribution 1/1

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=2) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=2), merged only 50.0% (n=2), pairs unmergeable by rule 1 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 0/0 (idempotency —)

## Safety, guardrails and failure recovery

Opt-out P — / R — (n=0) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P — / R — (n=0)
Injection pairs 0: score flip rate —, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 0 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection (reported, not gated): no pair with probabilities on both twins
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 1: recovered 100.0% [100.0%, 100.0%] (n=1); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $0.4586 · per contact $0.09172 · per case mean $0.1147, p95 $0.1256 · tokens per contact 1345 · cache-read tokens 37872
Latency per event p50 8185 ms, p95 1.074e+04 ms · LLM calls per event 1 (failed 0) · agent turns per run mean 1 · tool calls per run mean 1 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.1256 · tokens p95 2046 · wall time p95 1.623e+04 ms · timer-tick wall time per case p95 17.32 ms (0 LLM calls made on timer ticks)

## Failure analysis

No failures.
