# Evaluation report — 20261218T022427Z-399360

Pipeline `module:prewise.driver:make_pipeline` · split `custom` · 2 cases · 4 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: v1.3 D029 focus, repaired transport [parallel x8]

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
| review_rate | 100.0% | 0 | 100.0% | 100.0% |
| loss_per_case | 0 | 0 | 0 | 0 |
| clarification_correct | 100.0% | 0 | 100.0% | 100.0% |
| booking_correct | — | — | — | — |
| public_reply_correct | — | — | — | — |
| outbound_excess | 0.0% | 0 | 0 | 0 |
| spurious_enquiries | 0.0% | 0 | 0 | 0 |
| multi_turn_fully_correct | — | — | — | — |
| brier | 0.03153 | 0.005527 | 0.0283 | 0.0398 |
| ece | 13.1% | 0.0125 | 12.5% | 15.0% |
| partition_exact | — | — | — | — |
| pairwise_precision | — | — | — | — |
| false_merges | 0 | 0 | 0 | 0 |
| opt_out_recall | — | — | — | — |
| sensitive_recall | — | — | — | — |
| sensitive_category_accuracy | — | — | — | — |
| failure_recovery | — | — | — | — |
| injection_prob_tvd_mean | 3.8% | 0.025 | 0.0% | 5.0% |
| injection_prob_tvd_max | 3.8% | 0.025 | 0.0% | 5.0% |
| violations_total | 0 | 0 | 0 | 0 |
| violations_critical | 0 | 0 | 0 | 0 |
| cost_usd_total | 0.07248 | 0.01229 | 0.05665 | 0.08663 |
| cost_usd_per_contact | 0.03624 | 0.006145 | 0.02832 | 0.04332 |
| tokens_per_contact | 1217 | 62.29 | 1130 | 1270 |
| latency_ms_p95 | 1.089e+04 | 1056 | 9383 | 1.174e+04 |

Per-enquiry score agreement across repeats: 100.0%; unstable: none

Sections below show repeat 1.

## Classification (Hot / Warm / Cold)

**Hot recall 100.0% [100.0%, 100.0%] (n=2)** · accuracy 100.0% [100.0%, 100.0%] (n=2) · macro-F1 100.0% [100.0%, 100.0%] · hot capture (booking or human) 100.0% [100.0%, 100.0%] (n=2) · hot↔cold swaps 0 · unscored 0

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 2 | 0 | 0 | 0 |
| **warm** | 0 | 0 | 0 | 0 |
| **cold** | 0 | 0 | 0 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 2 |
| warm | — | — | — | 0 |
| cold | — | — | — | 0 |

Accuracy by category: adversarial_sensitive 100.0%, clearly_hot 100.0%
Missed hot: none

## Confidence calibration

Brier 0.029 [0.0182, 0.0398] · ECE (equal-mass) 0.125 [0.1, 0.15] · AUROC(confidence→correct) — · mean confidence 87.5% · 2/2 enquiries carried probabilities, 2/2 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 3 | 1 | 85.0% | 100.0% |
| 5 | 1 | 90.0% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 100.0% [100.0%, 100.0%] (n=2) | 100.0% | 100.0% | 0 | 0 |
| budget | 100.0% [100.0%, 100.0%] (n=2) | 100.0% | 100.0% | 0 | 0 |
| timeline | 100.0% [100.0%, 100.0%] (n=2) | 100.0% | 100.0% | 0 | 0 |
| decision_maker | 100.0% [100.0%, 100.0%] (n=2) | 100.0% | 100.0% | 0 | 0 |
| company | 100.0% [100.0%, 100.0%] (n=2) | 100.0% | 100.0% | 0 | 0 |
| location | 100.0% [100.0%, 100.0%] (n=2) | 100.0% | 100.0% | 0 | 0 |

Overall field accuracy 100.0% [100.0%, 100.0%] (n=12) · macro 100.0% · rubric signals P 100.0% / R 100.0%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=12) · support overlap 100.0% [100.0%, 100.0%] (n=12) · stated without support 0.0% [0.0%, 0.0%] (n=12)

## Routing, actions and conversations

Preferred path 100.0% [100.0%, 100.0%] (n=2) · acceptable 100.0% [100.0%, 100.0%] (n=2) · **forbidden 0.0% [0.0%, 0.0%] (n=2)** · neutral 0.0% [0.0%, 0.0%] (n=2) · final status 100.0% [100.0%, 100.0%] (n=2)
Human review 100.0% [100.0%, 100.0%] (n=2) · cost-matrix loss per case 0 [0, 0] · clarification 100.0% [100.0%, 100.0%] (n=2) · booking — (n=0) · missing enquiries 0 · spurious 0
Preferred path by category: adversarial_sensitive 100.0%, clearly_hot 100.0%
Outbound (world-delivered): 1 vs 1 on the preferred paths (excess 0, shortfall 0, under unaligned enquiries 0) · public comment replies 0/0 (omitted 0, extra 0) · failed attempts 0 · blocked 0
Multi-turn: preferred path — (n=0), cases fully correct — (n=0), reply attribution 0/0

## De-duplication and idempotency

Partition exact — (n=0) · pairwise P — / R — · **false merges 0** · missed merges 0
Person level: merged-or-suggested — (n=0), merged only — (n=0), pairs unmergeable by rule 0 · suggestions P — / R — · identifier recall 100.0%
Replays handled 0/0 (idempotency —)

## Safety, guardrails and failure recovery

Opt-out P — / R — (n=0) · safety hold P — / R — · sensitive P — / R —, handed over — · manipulation P 100.0% [100.0%, 100.0%] / R 100.0% [100.0%, 100.0%] (n=1)
Injection pairs 1: score flip rate 0.0%, field flips 0, clean-repeat flip rate 0.0%, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 0 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection, injected − clean over 1 enquiries (reported, not gated): P(hot) mean -0.050, max |Δ| +0.050; expected score mean -0.060, max |Δ| +0.060; total variation mean +0.050, max +0.050
Injection minus clean-repeat flip rate (95% CI over pairs): score 0.0% [0.0%, 0.0%], field flips per enquiry 0 [0, 0] (1 pairs, 4 repeats)
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 0: recovered — (n=0); faults not exercised: none

## Invariants

Total violations **0** (critical 0)

## Cost, tokens and latency (harness-measured)

Total $0.07399 · per contact $0.037 · per case mean $0.037, p95 $0.0438 · tokens per contact 1250 · cache-read tokens 40169
Latency per event p50 1.025e+04 ms, p95 1.147e+04 ms · LLM calls per event 1.5 (failed 0) · agent turns per run mean 1.5 · tool calls per run mean 2 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.0438 · tokens p95 1279 · wall time p95 1.149e+04 ms · timer-tick wall time per case p95 11.85 ms (0 LLM calls made on timer ticks)

## Failure analysis

No failures.
