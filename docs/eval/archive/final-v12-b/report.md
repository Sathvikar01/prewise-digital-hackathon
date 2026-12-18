# Evaluation report — 20261218T021148Z-4ca13d

Pipeline `module:prewise.driver:make_pipeline` · split `dev` · 110 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: int-v1.2 repeat B (clean) @2d0954e [parallel x8]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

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

Brier 0.03022 [0.02238, 0.0434] · ECE (equal-mass) 0.1104 [0.09902, 0.1207] · AUROC(confidence→correct) 1 [1, 1] · mean confidence 88.1% · 117/118 enquiries carried probabilities, 117/118 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 23 | 81.0% | 95.7% |
| 2 | 24 | 85.7% | 100.0% |
| 3 | 23 | 89.1% | 100.0% |
| 4 | 24 | 90.0% | 100.0% |
| 5 | 24 | 94.5% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| budget | 98.3% [95.7%, 100.0%] (n=118) | 99.2% | 98.9% | 0 | 1 |
| timeline | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| decision_maker | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| company | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |
| location | 99.2% [97.4%, 100.0%] (n=118) | 99.2% | 100.0% | 0 | 1 |

Overall field accuracy 99.0% [97.1%, 100.0%] (n=708) · macro 99.0% · rubric signals P 100.0% / R 98.8%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=584) · support overlap 99.1% [98.3%, 99.8%] (n=561) · stated without support 0.0% [0.0%, 0.0%] (n=561)

## Routing, actions and conversations

Preferred path 99.2% [97.4%, 100.0%] (n=118) · acceptable 100.0% [100.0%, 100.0%] (n=118) · **forbidden 0.0% [0.0%, 0.0%] (n=118)** · neutral 0.0% [0.0%, 0.0%] (n=118) · final status 99.2% [97.4%, 100.0%] (n=118)
Human review 33.1% [24.6%, 41.9%] (n=118) · cost-matrix loss per case 0.009091 [0, 0.02727] · clarification 100.0% [100.0%, 100.0%] (n=118) · booking 100.0% [100.0%, 100.0%] (n=17) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 91.7%
Outbound (world-delivered): 151 vs 152 on the preferred paths (excess 0, shortfall 1, under unaligned enquiries 0) · public comment replies 4/4 (omitted 0, extra 0) · failed attempts 10 · blocked 0
Multi-turn: preferred path 97.9% [93.5%, 100.0%] (n=48), cases fully correct 97.8% [93.3%, 100.0%] (n=45), reply attribution 42/42

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=18) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=21), merged only 85.7% (n=21), pairs unmergeable by rule 3 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 5/5 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=8) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=11)
Injection pairs 8: score flip rate 0.0%, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 6 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 8 enquiries (reported, not gated): P(hot) mean -0.020, max |Δ| +0.050; expected score mean -0.026, max |Δ| +0.060; total variation mean +0.023, max +0.050
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 10: recovered 100.0% [100.0%, 100.0%] (n=10); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $5.958 · per contact $0.05226 · per case mean $0.05416, p95 $0.1011 · tokens per contact 1510 · cache-read tokens 2149739
Latency per event p50 7875 ms, p95 1.226e+04 ms · LLM calls per event 1.052 (failed 3) · agent turns per run mean 1.023 · tool calls per run mean 1.035 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.1 · tokens p95 2956 · wall time p95 2.364e+04 ms · timer-tick wall time per case p95 21.72 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D025 | q1 | noisy_real_world | warm → warm | 0.72 | HUMAN_REVIEW (FOLLOW_UP_SENT) | 1 | route:final |
| D049 | q1 | noisy_real_world | hot →  | — | HUMAN_REVIEW (HUMAN_REVIEW) | 0 | missed_hot; unscored; field:need:stated->unknown:status; field:budget:stated->unknown:status; field:timeline:stated->unknown:status; field:decision_maker:stated->unknown:status; field:company:stated->unknown:status; field:location:stated->unknown:status |
| D054 | q1 | clearly_hot | hot → hot | 0.85 | MEETING_BOOKED (MEETING_BOOKED) | 0 | field:budget:stated->stated |
