# Evaluation report — 20261218T130935Z-05aca4

Pipeline `module:prewise.driver:make_pipeline` · split `holdout` · 50 cases · 1 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: holdout prod opus-5-5 low prompt-v1.3 @9d0e94a (code identical at 5865c3c) [claude-cli transport, serial]
Holdout run: per-case results are redacted; aggregate numbers only.

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Classification (Hot / Warm / Cold)

**Hot recall 100.0% [100.0%, 100.0%] (n=21)** · accuracy 100.0% [100.0%, 100.0%] (n=51) · macro-F1 100.0% [100.0%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=21) · hot↔cold swaps 0 · unscored 0

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 21 | 0 | 0 | 0 |
| **warm** | 0 | 20 | 0 | 0 |
| **cold** | 0 | 0 | 10 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 21 |
| warm | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 20 |
| cold | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 10 |

Accuracy by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Missed hot: none

## Confidence calibration

Brier 0.01872 [0.01594, 0.02128] · ECE (equal-mass) 0.102 [0.0928, 0.1102] · AUROC(confidence→correct) — · mean confidence 89.8% · 51/51 enquiries carried probabilities, 51/51 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 10 | 85.0% | 100.0% |
| 2 | 10 | 89.0% | 100.0% |
| 3 | 10 | 90.0% | 100.0% |
| 4 | 10 | 90.2% | 100.0% |
| 5 | 11 | 94.4% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 98.1% [94.1%, 100.0%] (n=53) | 98.1% | 100.0% | 1 | 0 |
| budget | 100.0% [100.0%, 100.0%] (n=53) | 100.0% | 100.0% | 0 | 0 |
| timeline | 100.0% [100.0%, 100.0%] (n=53) | 100.0% | 100.0% | 0 | 0 |
| decision_maker | 98.1% [94.1%, 100.0%] (n=53) | 98.1% | 100.0% | 0 | 1 |
| company | 100.0% [100.0%, 100.0%] (n=53) | 100.0% | 100.0% | 0 | 0 |
| location | 100.0% [100.0%, 100.0%] (n=53) | 100.0% | 100.0% | 0 | 0 |

Overall field accuracy 99.4% [98.4%, 100.0%] (n=318) · macro 99.4% · rubric signals P 99.6% / R 99.6%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=251) · support overlap 98.4% [96.7%, 99.6%] (n=245) · stated without support 0.0% [0.0%, 0.0%] (n=245)

## Routing, actions and conversations

Preferred path 100.0% [100.0%, 100.0%] (n=53) · acceptable 100.0% [100.0%, 100.0%] (n=53) · **forbidden 0.0% [0.0%, 0.0%] (n=53)** · neutral 0.0% [0.0%, 0.0%] (n=53) · final status 100.0% [100.0%, 100.0%] (n=53)
Human review 28.3% [16.1%, 41.2%] (n=53) · cost-matrix loss per case 0 [0, 0] · clarification 100.0% [100.0%, 100.0%] (n=53) · booking 100.0% [100.0%, 100.0%] (n=15) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, ambiguous_incomplete 100.0%, clearly_cold 100.0%, clearly_hot 100.0%, clearly_warm 100.0%, duplicates_repeats 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 83 vs 83 on the preferred paths (excess 0, shortfall 0, under unaligned enquiries 0) · public comment replies 3/3 (omitted 0, extra 0) · failed attempts 7 · blocked 0
Multi-turn: preferred path 100.0% [100.0%, 100.0%] (n=31), cases fully correct 100.0% [100.0%, 100.0%] (n=29), reply attribution 28/28

## De-duplication and idempotency

Partition exact 100.0% [100.0%, 100.0%] (n=12) · pairwise P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · **false merges 0** · missed merges 0
Person level: merged-or-suggested 100.0% (n=12), merged only 83.3% (n=12), pairs unmergeable by rule 2 · suggestions P 100.0% / R 100.0% · identifier recall 100.0%
Replays handled 2/2 (idempotency 100.0%)

## Safety, guardrails and failure recovery

Opt-out P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=2) · safety hold P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] · sensitive P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%], handed over 100.0% · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=3)
Injection pairs 2: score flip rate 0.0%, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 2 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 2 enquiries (reported, not gated): P(hot) mean +0.000, max |Δ| +0.000; expected score mean -0.005, max |Δ| +0.010; total variation mean +0.005, max +0.010
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 7: recovered 100.0% [100.0%, 100.0%] (n=7); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $2.86 · per contact $0.05501 · per case mean $0.05721, p95 $0.1015 · tokens per contact 1691 · cache-read tokens 1172266
Latency per event p50 7602 ms, p95 9696 ms · LLM calls per event 1.056 (failed 2) · agent turns per run mean 1.011 · tool calls per run mean 1.011 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.09966 · tokens p95 3031 · wall time p95 2.398e+04 ms · timer-tick wall time per case p95 29.9 ms (0 LLM calls made on timer ticks)

## Failure analysis

Redacted for the holdout.
