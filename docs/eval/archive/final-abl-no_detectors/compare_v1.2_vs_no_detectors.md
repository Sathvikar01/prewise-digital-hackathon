# Comparison: A = int-v1.2 repeat B (clean) @2d0954e [parallel x8] vs B = abl-no_detectors v1.2 @2d0954e [parallel x6]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9915 | 0.9831 | -0.008475 | **worse** |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9959 | 0.9848 | -0.01108 | **worse** |
| field_accuracy | 0.9901 | 0.9901 | 0 |  |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9915 | 0.9915 | 0 |  |
| route_acceptable | 1 | 1 | 0 |  |
| route_forbidden | 0 | 0 | 0 |  |
| review_rate | 0.3305 | 0.3305 | 0 |  |
| loss_per_case | 0.009091 | 0 | -0.009091 | better |
| clarification_correct | 1 | 1 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.9778 | 0 |  |
| brier | 0.03022 | 0.03864 | 0.008424 | **worse** |
| ece | 0.1104 | 0.09743 | -0.01297 | better |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.0225 | 0.02625 | 0.00375 | **worse** |
| injection_prob_tvd_max | 0.05 | 0.05 | 0 |  |
| violations_total | 0 | 0 | 0 |  |
| violations_critical | 0 | 0 | 0 |  |
| cost_usd_total | 5.958 | 4.802 | -1.156 | better |
| cost_usd_per_contact | 0.05226 | 0.04212 | -0.01014 | better |
| tokens_per_contact | 1510 | 1522 | 12.24 | **worse** |
| latency_ms_p95 | 1.226e+04 | 1.391e+04 | 1645 | **worse** |

Classification, paired on 118 enquiries: B fixes 0, B breaks 1, exact McNemar p = 1; accuracy Δ 95% CI (-0.02631578947368421, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 1, B breaks 1, exact McNemar p = 1
Classification fixed: none
Classification broken: D109/q1
Routing broken: D109/q1
