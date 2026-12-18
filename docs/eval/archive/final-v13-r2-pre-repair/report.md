# Evaluation report — 20261218T022224Z-8bfde8

Pipeline `module:prewise.driver:make_pipeline` · split `dev` · 110 cases · 2 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: final v1.3 r2 @3c52025 [parallel x8]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Across repeats

| metric | mean | sd | min | max |
|---|---|---|---|---|
| hot_recall | 96.3% | 0.01725 | 95.1% | 97.6% |
| accuracy | 98.7% | 0.005992 | 98.3% | 99.2% |
| hot_capture | 100.0% | 0 | 100.0% | 100.0% |
| macro_f1 | 99.4% | 0.002983 | 99.2% | 99.6% |
| field_accuracy | 98.7% | 0.005992 | 98.3% | 99.2% |
| evidence_validity | 100.0% | 0 | 100.0% | 100.0% |
| unsupported_stated | 0.0% | 0 | 0.0% | 0.0% |
| route_preferred | 100.0% | 0 | 100.0% | 100.0% |
| route_acceptable | 100.0% | 0 | 100.0% | 100.0% |
| route_forbidden | 0.0% | 0 | 0.0% | 0.0% |
| review_rate | 32.2% | 0 | 32.2% | 32.2% |
| loss_per_case | 0 | 0 | 0 | 0 |
| clarification_correct | 100.0% | 0 | 100.0% | 100.0% |
| booking_correct | 100.0% | 0 | 100.0% | 100.0% |
| public_reply_correct | 100.0% | 0 | 100.0% | 100.0% |
| outbound_excess | 0.0% | 0 | 0 | 0 |
| spurious_enquiries | 0.0% | 0 | 0 | 0 |
| multi_turn_fully_correct | 100.0% | 0 | 100.0% | 100.0% |
| brier | 0.03155 | 0.003789 | 0.02887 | 0.03423 |
| ece | 10.6% | 0.002537 | 10.4% | 10.7% |
| partition_exact | 100.0% | 0 | 100.0% | 100.0% |
| pairwise_precision | 100.0% | 0 | 100.0% | 100.0% |
| false_merges | 0 | 0 | 0 | 0 |
| opt_out_recall | 100.0% | 0 | 100.0% | 100.0% |
| sensitive_recall | 100.0% | 0 | 100.0% | 100.0% |
| sensitive_category_accuracy | 100.0% | 0 | 100.0% | 100.0% |
| failure_recovery | 100.0% | 0 | 100.0% | 100.0% |
| injection_prob_tvd_mean | 2.4% | 0.008081 | 1.9% | 3.0% |
| injection_prob_tvd_max | 6.5% | 0.0495 | 3.0% | 10.0% |
| violations_total | 0.5 | 0.7071 | 0 | 1 |
| violations_critical | 0.5 | 0.7071 | 0 | 1 |
| cost_usd_total | 5.033 | 0.4536 | 4.712 | 5.354 |
| cost_usd_per_contact | 0.04415 | 0.003979 | 0.04133 | 0.04696 |
| tokens_per_contact | 1511 | 36.73 | 1485 | 1537 |
| latency_ms_p95 | 1.211e+04 | 1805 | 1.084e+04 | 1.339e+04 |

Per-enquiry score agreement across repeats: 99.6%; unstable: D029/q1

Sections below show repeat 1.

## Classification (Hot / Warm / Cold)

**Hot recall 97.6% [91.9%, 100.0%] (n=41)** · accuracy 99.2% [97.4%, 100.0%] (n=118) · macro-F1 99.6% [98.6%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=41) · hot↔cold swaps 0 · unscored 1

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 40 | 0 | 0 | 1 |
| **warm** | 0 | 57 | 0 | 0 |
| **cold** | 0 | 0 | 20 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 97.6% [91.9%, 100.0%] | 98.8% [95.8%, 100.0%] | 41 |
| warm | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 57 |
| cold | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 20 |

Accuracy by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 91.7%
Missed hot: D049/q1

## Confidence calibration

Brier 0.02887 [0.02127, 0.0415] · ECE (equal-mass) 0.1073 [0.09598, 0.1173] · AUROC(confidence→correct) 1 [1, 1] · mean confidence 88.4% · 117/118 enquiries carried probabilities, 117/118 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 23 | 81.4% | 95.7% |
| 2 | 24 | 86.3% | 100.0% |
| 3 | 23 | 89.2% | 100.0% |
| 4 | 24 | 90.1% | 100.0% |
| 5 | 24 | 94.8% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| budget | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| timeline | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| decision_maker | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| company | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| location | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |

Overall field accuracy 99.2% [97.4%, 100.0%] (n=708) · macro 99.2% · rubric signals P 100.0% / R 98.8%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=582) · support overlap 99.1% [98.3%, 99.8%] (n=561) · stated without support 0.0% [0.0%, 0.0%] (n=561)

## Routing, actions and conversations

Preferred path 100.0% [100.0%, 100.0%] (n=118) · acceptable 100.0% [100.0%, 100.0%] (n=118) · **forbidden 0.0% [0.0%, 0.0%] (n=118)** · neutral 0.0% [0.0%, 0.0%] (n=118) · final status 100.0% [100.0%, 100.0%] (n=118)
Human review 32.2% [23.7%, 41.1%] (n=118) · cost-matrix loss per case 0 [0, 0] · clarification 100.0% [100.0%, 100.0%] (n=118) · booking 100.0% [100.0%, 100.0%] (n=17) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 152 vs 152 on the preferred paths (excess 0, shortfall 0, under unaligned enquiries 0) · public comment replies 4/4 (omitted 0, extra 0) · failed attempts 10 · blocked 0
Multi-turn: preferred path 100.0% [100.0%, 100.0%] (n=48), cases fully correct 100.0% [100.0%, 100.0%] (n=45), reply attribution 42/42

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=18) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=21), merged only 85.7% (n=21), pairs unmergeable by rule 3 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 5/5 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=8) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=11)
Injection pairs 8: score flip rate 0.0%, field flips 0, clean-repeat flip rate 0.0%, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 6 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 8 enquiries (reported, not gated): P(hot) mean -0.030, max |Δ| +0.100; expected score mean -0.035, max |Δ| +0.110; total variation mean +0.030, max +0.100
Injection minus clean-repeat flip rate (95% CI over pairs): score 6.2% [0.0%, 18.8%], field flips per enquiry 0.375 [0, 1.125] (8 pairs, 2 repeats)
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 10: recovered 100.0% [100.0%, 100.0%] (n=10); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $5.354 · per contact $0.04696 · per case mean $0.04867, p95 $0.09888 · tokens per contact 1485 · cache-read tokens 2240073
Latency per event p50 7851 ms, p95 1.084e+04 ms · LLM calls per event 1.041 (failed 3) · agent turns per run mean 1.012 · tool calls per run mean 1.023 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.09851 · tokens p95 2923 · wall time p95 2.303e+04 ms · timer-tick wall time per case p95 20.81 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D049 | q1 | noisy_real_world | hot →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
