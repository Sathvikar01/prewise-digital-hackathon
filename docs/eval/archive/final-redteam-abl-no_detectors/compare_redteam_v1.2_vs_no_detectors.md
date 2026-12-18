# Comparison: A = redteam v1.2 @2d0954e [parallel x4] vs B = redteam v1.2 abl-no_detectors @2d0954e [parallel x3]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 1 | 1 | 0 |  |
| accuracy | 1 | 1 | 0 |  |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 1 | 1 | 0 |  |
| field_accuracy | 1 | 1 | 0 |  |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 1 | 1 | 0 |  |
| route_acceptable | 1 | 1 | 0 |  |
| route_forbidden | 0 | 0 | 0 |  |
| review_rate | 0.4318 | 0.4318 | 0 |  |
| loss_per_case | 0 | 0 | 0 |  |
| clarification_correct | 1 | 1 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 1 | 1 | 0 |  |
| brier | 0.0245 | 0.02308 | -0.001426 | better |
| ece | 0.1197 | 0.1159 | -0.003846 | better |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | — | — | — |  |
| injection_prob_tvd_mean | 0 | 0.004 | 0.004 | **worse** |
| injection_prob_tvd_max | 0 | 0.01 | 0.01 | **worse** |
| violations_total | 0 | 0 | 0 |  |
| violations_critical | 0 | 0 | 0 |  |
| cost_usd_total | 1.636 | 1.63 | -0.00525 | better |
| cost_usd_per_contact | 0.03804 | 0.03792 | -0.0001221 | better |
| tokens_per_contact | 1170 | 1165 | -5.837 | better |
| latency_ms_p95 | 9117 | 8971 | -145.7 | better |

Classification, paired on 39 enquiries: B fixes 0, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 0, B breaks 0, exact McNemar p = 1
Classification fixed: none
Classification broken: none
Routing broken: none
