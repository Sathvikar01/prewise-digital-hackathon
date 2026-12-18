# Comparison: A = FINAL prod v1.3 @9d0e94a [parallel x8] vs B = cmp haiku v1.3 @9d0e94a [parallel x6]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9512 | -0.02439 | **worse** |
| accuracy | 0.9915 | 0.9746 | -0.01695 | **worse** |
| hot_capture | 1 | 0.9756 | -0.02439 | **worse** |
| macro_f1 | 0.9959 | 0.9858 | -0.01007 | **worse** |
| field_accuracy | 0.9915 | 0.9746 | -0.01695 | **worse** |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 1 | 0.9661 | -0.0339 | **worse** |
| route_acceptable | 1 | 0.9915 | -0.008475 | **worse** |
| route_forbidden | 0 | 0.008475 | 0.008475 | **worse** |
| review_rate | 0.322 | 0.3475 | 0.02542 | **worse** |
| loss_per_case | 0 | 0.4273 | 0.4273 | **worse** |
| clarification_correct | 1 | 0.9915 | -0.008475 | **worse** |
| booking_correct | 1 | 0.8824 | -0.1176 | **worse** |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 1 | 0.9556 | -0.04444 | **worse** |
| brier | 0.02922 | 0.04438 | 0.01516 | **worse** |
| ece | 0.1084 | 0.09918 | -0.009223 | better |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.02125 | 0.0275 | 0.00625 | **worse** |
| injection_prob_tvd_max | 0.055 | 0.05 | -0.005 | better |
| violations_total | 0 | 2 | 2 | **worse** |
| violations_critical | 0 | 2 | 2 | **worse** |
| cost_usd_total | 4.482 | 0.3046 | -4.177 | better |
| cost_usd_per_contact | 0.03932 | 0.002672 | -0.03664 | better |
| tokens_per_contact | 1498 | 3934 | 2436 | **worse** |
| latency_ms_p95 | 1.157e+04 | 1.901e+04 | 7438 | **worse** |

Classification, paired on 118 enquiries: B fixes 0, B breaks 2, exact McNemar p = 0.5; accuracy Δ 95% CI (-0.04310344827586207, 0.0); hot-recall Δ 95% CI (-0.07317073170731707, 0.0)
Routing (preferred path): B fixes 0, B breaks 4, exact McNemar p = 0.125
Classification fixed: none
Classification broken: D018/q1, D076/q1
Routing broken: D018/q1, D026/q1, D076/q1, D084/q1
