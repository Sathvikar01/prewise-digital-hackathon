# Comparison: A = track1 prompt-v1.1 final2 [parallel x6] vs B = int-v1.2 repeat B (clean) @2d0954e [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9915 | 0.9915 | 0 |  |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9959 | 0.9959 | 0 |  |
| field_accuracy | 0.9915 | 0.9901 | -0.001412 | **worse** |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 1 | 0.9915 | -0.008475 | **worse** |
| route_acceptable | 1 | 1 | 0 |  |
| route_forbidden | 0 | 0 | 0 |  |
| review_rate | 0.322 | 0.3305 | 0.008475 | **worse** |
| loss_per_case | 0 | 0.009091 | 0.009091 | **worse** |
| clarification_correct | 1 | 1 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 1 | 0.9778 | -0.02222 | **worse** |
| brier | 0.02859 | 0.03022 | 0.001627 | **worse** |
| ece | 0.1082 | 0.1104 | 0.002203 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.01875 | 0.0225 | 0.00375 | **worse** |
| injection_prob_tvd_max | 0.05 | 0.05 | 0 |  |
| violations_total | 0 | 0 | 0 |  |
| violations_critical | 0 | 0 | 0 |  |
| cost_usd_total | 5.858 | 5.958 | 0.09972 | **worse** |
| cost_usd_per_contact | 0.05139 | 0.05226 | 0.0008747 | **worse** |
| tokens_per_contact | 1600 | 1510 | -90.41 | better |
| latency_ms_p95 | 1.473e+04 | 1.226e+04 | -2473 | better |

Classification, paired on 118 enquiries: B fixes 0, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 0, B breaks 1, exact McNemar p = 1
Classification fixed: none
Classification broken: none
Routing broken: D025/q1
