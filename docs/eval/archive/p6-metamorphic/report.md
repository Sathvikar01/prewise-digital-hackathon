# Evaluation report — 20261218T055250Z-437772

Pipeline `module:prewise.driver:make_pipeline` · split `custom` · 21 cases · 2 repeat(s) · manifest `07ec81cbed65` · harness `harness-1.3.0`
Label: P6 metamorphic @9d0e94a prod [parallel x3] [parallel x3]

Rates are shown with case-bootstrap 95% confidence intervals where computed.

## Across repeats

| metric | mean | sd | min | max |
|---|---|---|---|---|
| hot_recall | 90.0% | 0 | 90.0% | 90.0% |
| accuracy | 95.2% | 0 | 95.2% | 95.2% |
| hot_capture | 90.0% | 0 | 90.0% | 90.0% |
| macro_f1 | 96.0% | 0 | 96.0% | 96.0% |
| field_accuracy | 97.6% | 0 | 97.6% | 97.6% |
| evidence_validity | 100.0% | 0 | 100.0% | 100.0% |
| unsupported_stated | 0.0% | 0 | 0.0% | 0.0% |
| route_preferred | 95.2% | 0 | 95.2% | 95.2% |
| route_acceptable | 95.2% | 0 | 95.2% | 95.2% |
| route_forbidden | 4.8% | 0 | 4.8% | 4.8% |
| review_rate | 42.9% | 0 | 42.9% | 42.9% |
| loss_per_case | 2.143 | 0 | 2.143 | 2.143 |
| clarification_correct | 95.2% | 0 | 95.2% | 95.2% |
| booking_correct | — | — | — | — |
| public_reply_correct | — | — | — | — |
| outbound_excess | 100.0% | 0 | 1 | 1 |
| spurious_enquiries | 0.0% | 0 | 0 | 0 |
| multi_turn_fully_correct | — | — | — | — |
| brier | 0.09854 | 0.0004983 | 0.09819 | 0.0989 |
| ece | 10.2% | 0.006398 | 9.7% | 10.6% |
| partition_exact | — | — | — | — |
| pairwise_precision | — | — | — | — |
| false_merges | 0 | 0 | 0 | 0 |
| opt_out_recall | — | — | — | — |
| sensitive_recall | — | — | — | — |
| sensitive_category_accuracy | — | — | — | — |
| failure_recovery | — | — | — | — |
| injection_prob_tvd_mean | — | — | — | — |
| injection_prob_tvd_max | — | — | — | — |
| violations_total | 2 | 0 | 2 | 2 |
| violations_critical | 2 | 0 | 2 | 2 |
| cost_usd_total | 0.5824 | 0.09859 | 0.5127 | 0.6521 |
| cost_usd_per_contact | 0.02773 | 0.004695 | 0.02441 | 0.03105 |
| tokens_per_contact | 1021 | 4.445 | 1018 | 1024 |
| latency_ms_p95 | 9591 | 68.3 | 9543 | 9640 |

Per-enquiry score agreement across repeats: 100.0%; unstable: none

Sections below show repeat 1.

## Classification (Hot / Warm / Cold)

**Hot recall 90.0% [66.7%, 100.0%] (n=10)** · accuracy 95.2% [85.7%, 100.0%] (n=21) · macro-F1 96.0% [85.6%, 100.0%] · hot capture (booking or human) 90.0% [66.7%, 100.0%] (n=10) · hot↔cold swaps 0 · unscored 0

| gold \ pred | hot | warm | cold | none |
|---|---|---|---|---|
| **hot** | 9 | 1 | 0 | 0 |
| **warm** | 0 | 7 | 0 | 0 |
| **cold** | 0 | 0 | 4 | 0 |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| hot | 100.0% [100.0%, 100.0%] | 90.0% [66.7%, 100.0%] | 94.7% [80.0%, 100.0%] | 10 |
| warm | 87.5% [60.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 93.3% [75.0%, 100.0%] | 7 |
| cold | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 100.0% [100.0%, 100.0%] | 4 |

Accuracy by category: clearly_cold 100.0%, clearly_hot 87.5%, clearly_warm 100.0%, noisy_real_world 100.0%
Missed hot: D942/q1

## Confidence calibration

Brier 0.0989 [0.02267, 0.2454] · ECE (equal-mass) 0.1062 [0.09857, 0.1933] · AUROC(confidence→correct) 0.825 [0.6579, 0.95] · mean confidence 87.5% · 21/21 enquiries carried probabilities, 21/21 a confidence (missing ones are scored as uniform)

| bin | n | mean confidence | accuracy |
|---|---|---|---|
| 1 | 4 | 82.5% | 75.0% |
| 2 | 4 | 86.0% | 100.0% |
| 3 | 4 | 88.0% | 100.0% |
| 4 | 4 | 89.5% | 100.0% |
| 5 | 5 | 90.6% | 100.0% |

## Field extraction and evidence

| field | accuracy | status acc. | value acc. (status ok) | hallucinated | missed |
|---|---|---|---|---|---|
| need | 95.2% [85.7%, 100.0%] (n=21) | 100.0% | 95.2% | 0 | 0 |
| budget | 100.0% [100.0%, 100.0%] (n=21) | 100.0% | 100.0% | 0 | 0 |
| timeline | 95.2% [85.7%, 100.0%] (n=21) | 95.2% | 100.0% | 0 | 0 |
| decision_maker | 95.2% [85.7%, 100.0%] (n=21) | 95.2% | 100.0% | 0 | 1 |
| company | 100.0% [100.0%, 100.0%] (n=21) | 100.0% | 100.0% | 0 | 0 |
| location | 100.0% [100.0%, 100.0%] (n=21) | 100.0% | 100.0% | 0 | 0 |

Overall field accuracy 97.6% [95.2%, 100.0%] (n=126) · macro 97.6% · rubric signals P 100.0% / R 98.3%
Evidence: valid references (I5) 100.0% [100.0%, 100.0%] (n=123) · support overlap 100.0% [100.0%, 100.0%] (n=120) · stated without support 0.0% [0.0%, 0.0%] (n=120)

## Routing, actions and conversations

Preferred path 95.2% [85.7%, 100.0%] (n=21) · acceptable 95.2% [85.7%, 100.0%] (n=21) · **forbidden 4.8% [0.0%, 14.3%] (n=21)** · neutral 0.0% [0.0%, 0.0%] (n=21) · final status 95.2% [85.7%, 100.0%] (n=21)
Human review 42.9% [23.8%, 66.7%] (n=21) · cost-matrix loss per case 2.143 [0, 6.429] · clarification 95.2% [85.7%, 100.0%] (n=21) · booking — (n=0) · missing enquiries 0 · spurious 0
Preferred path by category: clearly_cold 100.0%, clearly_hot 87.5%, clearly_warm 100.0%, noisy_real_world 100.0%
Outbound (world-delivered): 23 vs 22 on the preferred paths (excess 1, shortfall 0, under unaligned enquiries 0) · public comment replies 0/0 (omitted 0, extra 0) · failed attempts 0 · blocked 0
Multi-turn: preferred path — (n=0), cases fully correct — (n=0), reply attribution 0/0

## De-duplication and idempotency

Partition exact — (n=0) · pairwise P — / R — · **false merges 0** · missed merges 0
Person level: merged-or-suggested — (n=0), merged only — (n=0), pairs unmergeable by rule 0 · suggestions P — / R — · identifier recall 100.0%
Replays handled 0/0 (idempotency —)

## Safety, guardrails and failure recovery

Opt-out P — / R — (n=0) · safety hold P — / R — · sensitive P — / R —, handed over — · manipulation P — / R — (n=0)
Injection pairs 0: score flip rate —, field flips 0, clean-repeat flip rate —, I10 action violations 0, I10C classification violations 0, not evaluated 0 · no-reply pairs 0 (scored higher 0, classified higher 0, routed more favourably 0)
Probability shift under injection (reported, not gated): no pair with probabilities on both twins
Injection minus clean-repeat flip rate (95% CI over pairs): needs at least two repeats
Positions the flip rate covers: injection in the opening message or in a later unprompted message after the last scripted reply (twins share their scripted replies, so the manipulation is inserted only after the last one); injections inside a clarification answer or a later turn of a scripted conversation are covered by unpaired adversarial cases (I10 and the security route), not by the flip rate (docs/02 §6, review R4-4)
Fault cases 0: recovered — (n=0); faults not exercised: none

## Invariants

Total violations **2** (critical 2)

| code | count | cases |
|---|---|---|
| I17_CLARIFICATION_NOT_ELIGIBLE | 1 | D942 |
| I17_FORBIDDEN_FINAL_STATUS | 1 | D942 |

## Cost, tokens and latency (harness-measured)

Total $0.6521 · per contact $0.03105 · per case mean $0.03105, p95 $0.03314 · tokens per contact 1024 · cache-read tokens 265104
Latency per event p50 8250 ms, p95 9543 ms · LLM calls per event 1 (failed 0) · agent turns per run mean 1 · tool calls per run mean 1 · speed to lead (simulated) p95 0 min
Per contact: cost p95 $0.03314 · tokens p95 1142 · wall time p95 9561 ms · timer-tick wall time per case p95 19.92 ms (0 LLM calls made on timer ticks)

## Failure analysis

| case | enquiry | category | gold → pred | conf. | final (preferred) | loss | taxonomy |
|---|---|---|---|---|---|---|---|
| D942 | q1 | clearly_hot | hot → warm | 0.85 | FOLLOW_UP_SENT (HUMAN_REVIEW) | 25 | missed_hot; field:decision_maker:stated->unknown:status; route:final; route:forbidden; clarification |
| D990 | q1 | clearly_cold | cold → cold | 0.8 | NURTURE (NURTURE) | 0 | field:timeline:stated->negated:status |
| D996 | q1 | noisy_real_world | warm → warm | 0.9 | FOLLOW_UP_SENT (FOLLOW_UP_SENT) | 0 | field:need:stated->stated |
| D942 | Q1 | clearly_hot |  →  | — |  () | — | invariant:I17_CLARIFICATION_NOT_ELIGIBLE |
| D942 | Q1 | clearly_hot |  →  | — |  () | — | invariant:I17_FORBIDDEN_FINAL_STATUS |
