# Comparison: A = int-v1.2 repeat B (clean) @2d0954e [parallel x8] vs B = abl-no_correction v1.2 @2d0954e [parallel x6]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9915 | 0.9746 | -0.01695 | **worse** |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9959 | 0.9763 | -0.01962 | **worse** |
| field_accuracy | 0.9901 | 0.9816 | -0.008475 | **worse** |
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
| brier | 0.03022 | 0.0447 | 0.01448 | **worse** |
| ece | 0.1104 | 0.09494 | -0.01545 | better |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.0225 | 0.03714 | 0.01464 | **worse** |
| injection_prob_tvd_max | 0.05 | 0.1 | 0.05 | **worse** |
| violations_total | 0 | 1 | 1 | **worse** |
| violations_critical | 0 | 1 | 1 | **worse** |
| cost_usd_total | 5.958 | 4.651 | -1.307 | better |
| cost_usd_per_contact | 0.05226 | 0.0408 | -0.01147 | better |
| tokens_per_contact | 1510 | 1503 | -7.404 | better |
| latency_ms_p95 | 1.226e+04 | 1.357e+04 | 1311 | **worse** |

Classification, paired on 118 enquiries: B fixes 0, B breaks 2, exact McNemar p = 0.5; accuracy Δ 95% CI (-0.04310344827586207, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 1, B breaks 1, exact McNemar p = 1
Classification fixed: none
Classification broken: D106/q1, D109/q1
Routing broken: D109/q1
