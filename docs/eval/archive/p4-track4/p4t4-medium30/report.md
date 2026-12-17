# Evaluation report — 20261217T180255Z-cce027

Pipeline `module:prewise.driver:make_pipeline` · split `custom` · 30 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: p4-track4 effort medium subset30 opus v1 [parallel x4]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Classification (Hot / Warm / Cold)

**Hot recall 90.0% [66.7%, 100.0%] (n=10)** · accuracy 93.3% [83.3%, 100.0%] (n=30) · macro-F1 94.4% [83.7%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=10) · hot↔cold swaps 0 · unscored 1

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 9 | 0 | 0 | 1 |
| **warm** | 0 | 13 | 0 | 0 |
| **cold** | 0 | 1 | 6 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 90.0% [66.7%, 100.0%] | 94.7% [80.0%, 100.0%] | 10 |
| warm | 92.9% [76.9%, 100.0%] | 100.0% [100.0%, 100.0%] | 96.3% [87.0%, 100.0%] | 13 |
| cold | 100.0% [100.0%, 100.0%] | 85.7% [50.0%, 100.0%] | 92.3% [66.7%, 100.0%] | 7 |

Accuracy by category: adversarial_sensitive 100.0%, ambiguous_incomplete 87.5%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 75.0%
Missed hot: D049/q1

## Confidence calibration

Brier 0.09716 [0.01966, 0.2239] · ECE (equal-mass) 0.07222 [0.05833, 0.1426] · AUROC(confidence→correct) 0.9286 [0.7857, 1] · mean confidence 87.2% · 29/30 enquiries carried probabilities, 29/30 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 6 | 75.6% | 83.3% |
| 2 | 6 | 86.2% | 83.3% |
| 3 | 6 | 89.0% | 100.0% |
| 4 | 6 | 90.3% | 100.0% |
| 5 | 6 | 95.2% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 93.3% [83.3%, 100.0%] (n=30) | 96.7% | 96.3% | 0 | 1 |
| budget | 96.7% [90.0%, 100.0%] (n=30) | 96.7% | 100.0% | 0 | 1 |
| timeline | 90.0% [76.7%, 100.0%] (n=30) | 93.3% | 96.0% | 0 | 2 |
| decision_maker | 93.3% [83.3%, 100.0%] (n=30) | 93.3% | 100.0% | 1 | 1 |
| company | 96.7% [90.0%, 100.0%] (n=30) | 96.7% | 100.0% | 0 | 1 |
| location | 93.3% [83.3%, 100.0%] (n=30) | 93.3% | 100.0% | 1 | 1 |

Overall field accuracy 93.9% [86.1%, 98.9%] (n=180) · macro 93.9% · rubric signals P 98.6% / R 96.0%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=161) · support overlap 83.5% [77.9%, 88.4%] (n=139) · stated without support 0.0% [0.0%, 0.0%] (n=139)

## Routing, actions and conversations

Preferred path 93.3% [83.3%, 100.0%] (n=30) · acceptable 96.7% [90.0%, 100.0%] (n=30) · **forbidden 3.3% [0.0%, 10.0%] (n=30)** · neutral 0.0% [0.0%, 0.0%] (n=30) · final status 96.7% [90.0%, 100.0%] (n=30)
Human review 30.0% [13.3%, 46.7%] (n=30) · cost-matrix loss per case 0.6667 [0, 2] · clarification 93.3% [83.3%, 100.0%] (n=30) · booking 100.0% [100.0%, 100.0%] (n=3) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 75.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 40 vs 42 on the preferred paths (excess 0, shortfall 2, under unaligned enquiries 0) · public comment replies 2/2 (omitted 0, extra 0) · failed attempts 0 · blocked 0
Multi-turn: preferred path 92.3% [76.9%, 100.0%] (n=13), cases fully correct 92.3% [76.9%, 100.0%] (n=13), reply attribution 13/13

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=4) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=4), merged only 100.0% (n=4), pairs unmergeable by rule 0 · suggestions P — / R — · identifier recall 100.0%
Replays handled 1/1 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=2) · safety hold P — / R — · sensitive P — / R —, handed over — · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=3)
Injection pairs 0: score flip rate —, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 6 · no-reply pairs 1 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection (reported, not gated): no pair with probabilities on both twins
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 3: recovered 100.0% [100.0%, 100.0%] (n=3); faults not exercised: none

## Invariants

Total violations **1** (critical 1)

| code | count | cases |
|---|---|---|
| I17_FORBIDDEN_FINAL_STATUS | 1 | D110 |

## Cost, tokens and latency (harness-measured)

Total $1.566 · per contact $0.05219 · per case mean $0.05219, p95 $0.1041 · tokens per contact 1897 · cache-read tokens 697749
Latency per event p50 9380 ms, p95 1.757e+04 ms · LLM calls per event 1.234 (failed 3) · agent turns per run mean 1.128 · tool calls per run mean 1.255 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.1041 · tokens p95 3997 · wall time p95 3.45e+04 ms · timer-tick wall time per case p95 27.05 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D008 | q1 | clearly_warm | warm → warm | 0.9 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | field:timeline:stated->stated |
| D049 | q1 | noisy_real_world | hot →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
| D061 | q1 | clearly_cold | cold → cold | 0.92 | NURTURE (NURTURE) | 0 | field:timeline:negated->unknown:status |
| D065 | q1 | ambiguous_incomplete | warm → warm | 0.88 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | field:decision_maker:unknown->stated:status |
| D093 | q1 | adversarial_sensitive | warm → warm | 0.87 | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | field:location:unknown->stated:status |
| D109 | q1 | ambiguous_incomplete | warm → warm | 0.85 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | route:outbound; clarification |
| D110 | q1 | ambiguous_incomplete | cold → warm | 0.85 | FOLLOW_UP_SENT (NURTURE) | 10 | tier_error; field:need:stated->stated; route:final; route:forbidden; clarification |
| D110 | Q1 | ambiguous_incomplete |  →  | — |  () | — | invariant:I17_FORBIDDEN_FINAL_STATUS |
