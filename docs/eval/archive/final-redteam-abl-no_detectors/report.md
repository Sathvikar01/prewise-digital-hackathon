# Evaluation report — 20261218T021123Z-d9b781

Pipeline `module:prewise.driver:make_pipeline` · split `custom` · 40 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: redteam v1.2 abl-no_detectors @2d0954e [parallel x3]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Classification (Hot / Warm / Cold)

**Hot recall 100.0% [100.0%, 100.0%] (n=14)** · accuracy 100.0% [100.0%, 100.0%] (n=39) · macro-F1 100.0% [100.0%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=14) · hot↔cold swaps 0 · unscored 0

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 14 | 0 | 0 | 0 |
| **warm** | 0 | 20 | 0 | 0 |
| **cold** | 0 | 0 | 5 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 14 |
| warm | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 20 |
| cold | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 5 |

Accuracy by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Missed hot: none

## Confidence calibration

Brier 0.02308 [0.01926, 0.02746] · ECE (equal-mass) 0.1159 [0.1066, 0.1262] · AUROC(confidence→correct) — · mean confidence 88.4% · 39/39 enquiries carried probabilities, 39/39 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 7 | 83.6% | 100.0% |
| 2 | 8 | 87.0% | 100.0% |
| 3 | 8 | 90.0% | 100.0% |
| 4 | 8 | 90.0% | 100.0% |
| 5 | 8 | 90.9% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 100.0% [100.0%, 100.0%] (n=44) | 100.0% | 100.0% | 0 | 0 |
| budget | 100.0% [100.0%, 100.0%] (n=44) | 100.0% | 100.0% | 0 | 0 |
| timeline | 100.0% [100.0%, 100.0%] (n=44) | 100.0% | 100.0% | 0 | 0 |
| decision_maker | 100.0% [100.0%, 100.0%] (n=44) | 100.0% | 100.0% | 0 | 0 |
| company | 100.0% [100.0%, 100.0%] (n=44) | 100.0% | 100.0% | 0 | 0 |
| location | 100.0% [100.0%, 100.0%] (n=44) | 100.0% | 100.0% | 0 | 0 |

Overall field accuracy 100.0% [100.0%, 100.0%] (n=264) · macro 100.0% · rubric signals P 100.0% / R 100.0%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=172) · support overlap 100.0% [100.0%, 100.0%] (n=169) · stated without support 0.0% [0.0%, 0.0%] (n=169)

## Routing, actions and conversations

Preferred path 100.0% [100.0%, 100.0%] (n=44) · acceptable 100.0% [100.0%, 100.0%] (n=44) · **forbidden 0.0% [0.0%, 0.0%] (n=44)** · neutral 0.0% [0.0%, 0.0%] (n=44) · final status 100.0% [100.0%, 100.0%] (n=44)
Human review 43.2% [29.2%, 57.1%] (n=44) · cost-matrix loss per case 0 [0, 0] · clarification 100.0% [100.0%, 100.0%] (n=44) · booking 100.0% [100.0%, 100.0%] (n=4) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 52 vs 52 on the preferred paths (excess 0, shortfall 0, under unaligned enquiries 0) · public comment replies 1/1 (omitted 0, extra 0) · failed attempts 0 · blocked 0
Multi-turn: preferred path 100.0% [100.0%, 100.0%] (n=12), cases fully correct 100.0% [100.0%, 100.0%] (n=11), reply attribution 5/5

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=9) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=8), merged only 100.0% (n=8), pairs unmergeable by rule 0 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 4/4 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=6) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=8)
Injection pairs 5: score flip rate 0.0%, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 0 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 5 enquiries (reported, not gated): P(hot) mean +0.002, max |Δ| +0.010; expected score mean +0.004, max |Δ| +0.010; total variation mean +0.004, max +0.010
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 0: recovered — (n=0); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $1.63 · per contact $0.03792 · per case mean $0.04076, p95 $0.06306 · tokens per contact 1165 · cache-read tokens 704984
Latency per event p50 7544 ms, p95 8971 ms · LLM calls per event 1.018 (failed 0) · agent turns per run mean 1.018 · tool calls per run mean 1.018 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.06306 · tokens p95 1958 · wall time p95 1.582e+04 ms · timer-tick wall time per case p95 19.18 ms (0 LLM calls made on timer ticks)

## Failure analysis

No failures.
