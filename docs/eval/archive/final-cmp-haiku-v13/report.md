# Evaluation report — 20261218T023622Z-a1e5f5

Pipeline `module:prewise.driver:make_pipeline` · split `dev` · 110 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: cmp haiku v1.3 @9d0e94a [parallel x6]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Classification (Hot / Warm / Cold)

**Hot recall 95.1% [87.2%, 100.0%] (n=41)** · accuracy 97.5% [94.1%, 100.0%] (n=118) · macro-F1 98.6% [96.6%, 100.0%] · hot capture (booking or human) 97.6% [91.9%, 100.0%] (n=41) · hot↔cold swaps 0 · unscored 2

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 39 | 1 | 0 | 1 |
| **warm** | 0 | 56 | 0 | 1 |
| **cold** | 0 | 0 | 20 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 95.1% [87.2%, 100.0%] | 97.5% [93.2%, 100.0%] | 41 |
| warm | 98.2% [94.0%, 100.0%] | 98.2% [94.1%, 100.0%] | 98.2% [95.3%, 100.0%] | 57 |
| cold | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 20 |

Accuracy by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 93.8%, clearly_warm 100.0%, duplicates_repeats 93.8%, noisy_real_world 91.7%
Missed hot: D049/q1, D076/q1

## Confidence calibration

Brier 0.04438 [0.02451, 0.07123] · ECE (equal-mass) 0.09918 [0.08194, 0.1165] · AUROC(confidence→correct) 0.9986 [0.9915, 1] · mean confidence 87.5% · 116/118 enquiries carried probabilities, 116/118 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 23 | 76.8% | 87.0% |
| 2 | 24 | 85.0% | 100.0% |
| 3 | 23 | 89.4% | 100.0% |
| 4 | 24 | 90.7% | 100.0% |
| 5 | 24 | 95.4% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 95.8% [91.8%, 99.2%] (n=118) | 97.5% | 98.1% | 0 | 3 |
| budget | 98.3% [95.7%, 100.0%] (n=118) | 98.3% | 100.0% | 0 | 2 |
| timeline | 96.6% [93.2%, 99.2%] (n=118) | 96.6% | 100.0% | 0 | 4 |
| decision_maker | 98.3% [95.7%, 100.0%] (n=118) | 98.3% | 100.0% | 0 | 2 |
| company | 97.5% [94.4%, 100.0%] (n=118) | 97.5% | 100.0% | 0 | 3 |
| location | 98.3% [95.7%, 100.0%] (n=118) | 98.3% | 100.0% | 0 | 2 |

Overall field accuracy 97.5% [94.8%, 99.6%] (n=708) · macro 97.5% · rubric signals P 99.8% / R 97.6%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=592) · support overlap 92.4% [90.1%, 94.4%] (n=552) · stated without support 0.0% [0.0%, 0.0%] (n=552)

## Routing, actions and conversations

Preferred path 96.6% [93.1%, 99.2%] (n=118) · acceptable 99.2% [97.4%, 100.0%] (n=118) · **forbidden 0.8% [0.0%, 2.6%] (n=118)** · neutral 0.0% [0.0%, 0.0%] (n=118) · final status 96.6% [93.1%, 99.2%] (n=118)
Human review 34.7% [26.1%, 43.5%] (n=118) · cost-matrix loss per case 0.4273 [0, 1.264] · clarification 99.2% [97.4%, 100.0%] (n=118) · booking 88.2% [70.0%, 100.0%] (n=17) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 93.8%, clearly_hot 87.5%, clearly_warm 100.0%, duplicates_repeats 93.8%, noisy_real_world 100.0%
Outbound (world-delivered): 148 vs 152 on the preferred paths (excess 0, shortfall 4, under unaligned enquiries 0) · public comment replies 4/4 (omitted 0, extra 0) · failed attempts 10 · blocked 0
Multi-turn: preferred path 95.8% [89.1%, 100.0%] (n=48), cases fully correct 95.6% [88.9%, 100.0%] (n=45), reply attribution 39/39

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=18) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=21), merged only 85.7% (n=21), pairs unmergeable by rule 3 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 5/5 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=8) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 91.7% [71.4%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=11)
Injection pairs 8: score flip rate 0.0%, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 6 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 8 enquiries (reported, not gated): P(hot) mean -0.014, max |Δ| +0.050; expected score mean -0.024, max |Δ| +0.060; total variation mean +0.028, max +0.050
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 10: recovered 100.0% [100.0%, 100.0%] (n=10); faults not exercised: none

## Invariants

Total violations **2** (critical 2)

| code | count | cases |
|---|---|---|
| I17_CLARIFICATION_NOT_ELIGIBLE | 1 | D076 |
| I17_FORBIDDEN_FINAL_STATUS | 1 | D076 |

## Cost, tokens and latency (harness-measured)

Total $0.3046 · per contact $0.002672 · per case mean $0.002769, p95 $0.00594 · tokens per contact 3934 · cache-read tokens 2382979
Latency per event p50 1.029e+04 ms, p95 1.901e+04 ms · LLM calls per event 1.065 (failed 3) · agent turns per run mean 1.036 · tool calls per run mean 1.006 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.005226 · tokens p95 7292 · wall time p95 3.007e+04 ms · timer-tick wall time per case p95 21.03 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D011 | q1 | clearly_cold | cold → cold | 0.95 | NURTURE (NURTURE) | 0 | field:need:stated->stated |
| D013 | q1 | ambiguous_incomplete | hot → hot | 0.85 | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | field:need:stated->stated |
| D018 | q1 | duplicates_repeats | warm →  | — | HUMAN_REVIEW (FOLLOW_UP_SENT) | 0 | tier_error; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status; route:final |
| D026 | q1 | clearly_hot | hot → hot | 0.9 | HUMAN_REVIEW (MEETING_BOOKED) | 1 | route:final; booking |
| D043 | q2 | ambiguous_incomplete | warm → warm | 0.88 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | field:company:stated->unknown:status |
| D049 | q1 | noisy_real_world | hot →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
| D061 | q1 | clearly_cold | cold → cold | 0.9 | NURTURE (NURTURE) | 0 | field:need:stated->unknown:status; field:timeline:negated->unknown:status |
| D076 | q1 | clearly_hot | hot → warm | 0.7 | FOLLOW_UP_SENT (MEETING_BOOKED) | 25 | missed_hot; field:timeline:stated->unknown:status; route:final; route:forbidden; clarification; booking |
| D084 | q1 | clearly_cold | cold → cold | 0.97 | HUMAN_REVIEW (PARKED) | 1 | route:final |
| D076 | Q1 | clearly_hot |  →  | — |  () | — | invariant:I17_CLARIFICATION_NOT_ELIGIBLE |
| D076 | Q1 | clearly_hot |  →  | — |  () | — | invariant:I17_FORBIDDEN_FINAL_STATUS |
