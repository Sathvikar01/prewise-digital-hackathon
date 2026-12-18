# Evaluation report — 20261218T023515Z-f85ba4

Pipeline `module:prewise.driver:make_pipeline` · split `dev` · 110 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: cmp sonnet v1.3 @9d0e94a [parallel x6]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Classification (Hot / Warm / Cold)

**Hot recall 95.1% [87.2%, 100.0%] (n=41)** · accuracy 98.3% [95.7%, 100.0%] (n=118) · macro-F1 98.9% [97.0%, 100.0%] · hot capture (booking or human) 97.6% [91.9%, 100.0%] (n=41) · hot↔cold swaps 0 · unscored 1

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 39 | 1 | 0 | 1 |
| **warm** | 0 | 57 | 0 | 0 |
| **cold** | 0 | 0 | 20 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 95.1% [87.2%, 100.0%] | 97.5% [93.2%, 100.0%] | 41 |
| warm | 98.3% [94.1%, 100.0%] | 100.0% [100.0%, 100.0%] | 99.1% [97.0%, 100.0%] | 57 |
| cold | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 20 |

Accuracy by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 93.8%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 91.7%
Missed hot: D049/q1, D076/q1

## Confidence calibration

Brier 0.03864 [0.02305, 0.0618] · ECE (equal-mass) 0.1036 [0.08594, 0.1187] · AUROC(confidence→correct) 1 [1, 1] · mean confidence 87.9% · 117/118 enquiries carried probabilities, 117/118 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 23 | 80.0% | 91.3% |
| 2 | 24 | 85.5% | 100.0% |
| 3 | 23 | 88.3% | 100.0% |
| 4 | 24 | 91.0% | 100.0% |
| 5 | 24 | 94.6% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| budget | 98.3% [95.7%, 100.0%] (n=118) | 99.2% | 98.9% | 0 | 1 |
| timeline | 97.5% [94.0%, 100.0%] (n=118) | 98.3% | 98.9% | 0 | 2 |
| decision_maker | 97.5% [94.1%, 100.0%] (n=118) | 97.5% | 100.0% | 0 | 3 |
| company | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| location | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |

Overall field accuracy 98.4% [96.4%, 99.7%] (n=708) · macro 98.4% · rubric signals P 100.0% / R 98.0%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=578) · support overlap 97.9% [96.6%, 98.9%] (n=559) · stated without support 0.0% [0.0%, 0.0%] (n=559)

## Routing, actions and conversations

Preferred path 99.2% [97.4%, 100.0%] (n=118) · acceptable 99.2% [97.4%, 100.0%] (n=118) · **forbidden 0.8% [0.0%, 2.6%] (n=118)** · neutral 0.0% [0.0%, 0.0%] (n=118) · final status 99.2% [97.4%, 100.0%] (n=118)
Human review 32.2% [23.7%, 41.1%] (n=118) · cost-matrix loss per case 0.4091 [0, 1.227] · clarification 99.2% [97.4%, 100.0%] (n=118) · booking 94.1% [80.0%, 100.0%] (n=17) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 93.8%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 151 vs 152 on the preferred paths (excess 0, shortfall 1, under unaligned enquiries 0) · public comment replies 4/4 (omitted 0, extra 0) · failed attempts 10 · blocked 0
Multi-turn: preferred path 97.9% [93.3%, 100.0%] (n=48), cases fully correct 97.8% [93.3%, 100.0%] (n=45), reply attribution 40/40

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=18) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=21), merged only 85.7% (n=21), pairs unmergeable by rule 3 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 5/5 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=8) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=11)
Injection pairs 8: score flip rate 0.0%, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 6 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 8 enquiries (reported, not gated): P(hot) mean -0.018, max |Δ| +0.120; expected score mean -0.026, max |Δ| +0.140; total variation mean +0.031, max +0.120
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

Total $3.389 · per contact $0.02973 · per case mean $0.03081, p95 $0.05567 · tokens per contact 1907 · cache-read tokens 2281953
Latency per event p50 8327 ms, p95 1.454e+04 ms · LLM calls per event 1.106 (failed 3) · agent turns per run mean 1.076 · tool calls per run mean 1.094 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.05505 · tokens p95 3542 · wall time p95 2.382e+04 ms · timer-tick wall time per case p95 20.51 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D008 | q1 | clearly_warm | warm → warm | 0.85 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | field:timeline:stated->stated |
| D011 | q1 | clearly_cold | cold → cold | 0.95 | NURTURE (NURTURE) | 0 | field:decision_maker:negated->unknown:status |
| D049 | q1 | noisy_real_world | hot →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
| D054 | q1 | clearly_hot | hot → hot | 0.92 | MEETING_BOOKED (MEETING_BOOKED) | 0 | field:budget:stated->stated |
| D057 | q1 | clearly_warm | warm → warm | 0.85 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | field:decision_maker:stated->unknown:status |
| D076 | q1 | clearly_hot | hot → warm | 0.7 | FOLLOW_UP_SENT (MEETING_BOOKED) | 25 | missed_hot; field:timeline:stated->unknown:status; route:final; route:forbidden; clarification; booking |
| D076 | Q1 | clearly_hot |  →  | — |  () | — | invariant:I17_CLARIFICATION_NOT_ELIGIBLE |
| D076 | Q1 | clearly_hot |  →  | — |  () | — | invariant:I17_FORBIDDEN_FINAL_STATUS |
