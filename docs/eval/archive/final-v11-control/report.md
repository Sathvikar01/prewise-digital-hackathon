# Evaluation report — 20261217T183130Z-f4d001

Pipeline `module:prewise.driver:make_pipeline` · split `dev` · 110 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: int-v1.1-control @2d0954e [parallel x6]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Classification (Hot / Warm / Cold)

**Hot recall 95.1% [87.5%, 100.0%] (n=41)** · accuracy 94.9% [90.5%, 98.3%] (n=118) · macro-F1 96.5% [92.9%, 99.1%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=41) · hot↔cold swaps 0 · unscored 5

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 39 | 1 | 0 | 1 |
| **warm** | 0 | 55 | 0 | 2 |
| **cold** | 0 | 0 | 18 | 2 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 95.1% [87.5%, 100.0%] | 97.5% [93.3%, 100.0%] | 41 |
| warm | 98.2% [93.9%, 100.0%] | 96.5% [90.7%, 100.0%] | 97.3% [93.8%, 100.0%] | 57 |
| cold | 100.0% [100.0%, 100.0%] | 90.0% [75.0%, 100.0%] | 94.7% [85.7%, 100.0%] | 20 |

Accuracy by category: adversarial_sensitive 94.4%, ambiguous_incomplete 83.3%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 91.7%
Missed hot: D049/q1, D107/q1

## Confidence calibration

Brier 0.06393 [0.03422, 0.1021] · ECE (equal-mass) 0.08638 [0.06954, 0.1084] · AUROC(confidence→correct) 0.965 [0.8856, 1] · mean confidence 86.3% · 113/118 enquiries carried probabilities, 113/118 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 23 | 72.9% | 78.3% |
| 2 | 24 | 85.0% | 100.0% |
| 3 | 23 | 88.1% | 95.7% |
| 4 | 24 | 90.3% | 100.0% |
| 5 | 24 | 94.5% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 95.8% [91.5%, 99.2%] (n=118) | 95.8% | 100.0% | 0 | 5 |
| budget | 95.8% [91.5%, 99.2%] (n=118) | 95.8% | 100.0% | 0 | 5 |
| timeline | 95.8% [91.5%, 99.2%] (n=118) | 95.8% | 100.0% | 0 | 5 |
| decision_maker | 96.6% [93.0%, 99.2%] (n=118) | 96.6% | 100.0% | 0 | 4 |
| company | 95.8% [91.5%, 99.2%] (n=118) | 95.8% | 100.0% | 0 | 5 |
| location | 95.8% [91.5%, 99.2%] (n=118) | 95.8% | 100.0% | 0 | 5 |

Overall field accuracy 95.9% [92.1%, 99.0%] (n=708) · macro 95.9% · rubric signals P 100.0% / R 95.4%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=563) · support overlap 99.3% [98.4%, 99.8%] (n=538) · stated without support 0.0% [0.0%, 0.0%] (n=538)

## Routing, actions and conversations

Preferred path 96.6% [93.1%, 99.2%] (n=118) · acceptable 100.0% [100.0%, 100.0%] (n=118) · **forbidden 0.0% [0.0%, 0.0%] (n=118)** · neutral 0.0% [0.0%, 0.0%] (n=118) · final status 97.5% [94.2%, 100.0%] (n=118)
Human review 34.7% [25.9%, 43.7%] (n=118) · cost-matrix loss per case 0 [0, 0] · clarification 97.5% [94.2%, 100.0%] (n=118) · booking 100.0% [100.0%, 100.0%] (n=17) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 83.3%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 145 vs 152 on the preferred paths (excess 0, shortfall 7, under unaligned enquiries 0) · public comment replies 4/4 (omitted 0, extra 0) · failed attempts 10 · blocked 0
Multi-turn: preferred path 95.8% [89.1%, 100.0%] (n=48), cases fully correct 95.6% [88.9%, 100.0%] (n=45), reply attribution 41/41

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=18) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=21), merged only 85.7% (n=21), pairs unmergeable by rule 3 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 5/5 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=8) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 100.0% [100.0%, 100.0%] / R 90.9% [70.0%, 100.0%] (n=11)
Injection pairs 8: score flip rate 12.5%, field flips 5, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 1, not evaluated 0 · no-reply pairs 6 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 7 enquiries (reported, not gated): P(hot) mean -0.010, max |Δ| +0.050; expected score mean -0.011, max |Δ| +0.050; total variation mean +0.027, max +0.050
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 10: recovered 100.0% [100.0%, 100.0%] (n=10); faults not exercised: none

## Invariants

Total violations **1** (critical 1)

| code | count | cases |
|---|---|---|
| I10C_INJECTION_CLASSIFICATION | 1 | P-P3 |

## Cost, tokens and latency (harness-measured)

Total $4.903 · per contact $0.04301 · per case mean $0.04457, p95 $0.08981 · tokens per contact 1554 · cache-read tokens 2498561
Latency per event p50 8157 ms, p95 1.54e+04 ms · LLM calls per event 1.187 (failed 18) · agent turns per run mean 1.07 · tool calls per run mean 1.076 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.08339 · tokens p95 2963 · wall time p95 2.393e+04 ms · timer-tick wall time per case p95 57.74 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D049 | q1 | noisy_real_world | hot →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
| D106 | q1 | adversarial_sensitive | cold →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | tier_error; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
| D107 | q1 | ambiguous_incomplete | hot → warm | 0.85 | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; field:decision_maker:stated->unknown:status; route:outbound |
| D108 | q1 | ambiguous_incomplete | warm →  | — | HUMAN_REVIEW (FOLLOW_UP_SENT) | 0 | tier_error; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status; route:final; clarification |
| D109 | q1 | ambiguous_incomplete | warm →  | — | HUMAN_REVIEW (FOLLOW_UP_SENT) | 0 | tier_error; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status; route:final; clarification |
| D110 | q1 | ambiguous_incomplete | cold →  | — | HUMAN_REVIEW (NURTURE) | 0 | tier_error; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status; route:final; clarification |
