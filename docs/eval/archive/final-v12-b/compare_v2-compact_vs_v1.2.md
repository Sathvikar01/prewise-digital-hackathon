# Comparison: A = p4-track4 compact prompt v2 opus low r2 (concurrent with v1 control) [parallel x5] vs B = int-v1.2 repeat B (clean) @2d0954e [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9831 | 0.9915 | 0.008475 | better |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9959 | 0.01145 | better |
| field_accuracy | 0.9816 | 0.9901 | 0.008475 | better |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9746 | 0.9915 | 0.01695 | better |
| route_acceptable | 0.9915 | 1 | 0.008475 | better |
| route_forbidden | 0.008475 | 0 | -0.008475 | better |
| review_rate | 0.3305 | 0.3305 | 0 |  |
| loss_per_case | 0.1909 | 0.009091 | -0.1818 | better |
| clarification_correct | 0.9831 | 1 | 0.01695 | better |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9556 | 0.9778 | 0.02222 | better |
| brier | 0.04018 | 0.03022 | -0.009966 | better |
| ece | 0.0959 | 0.1104 | 0.01449 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.01875 | 0.0225 | 0.00375 | **worse** |
| injection_prob_tvd_max | 0.04 | 0.05 | 0.01 | **worse** |
| violations_total | 1 | 0 | -1 | better |
| violations_critical | 1 | 0 | -1 | better |
| cost_usd_total | 4.483 | 5.958 | 1.475 | **worse** |
| cost_usd_per_contact | 0.03932 | 0.05226 | 0.01294 | **worse** |
| tokens_per_contact | 1392 | 1510 | 117.6 | **worse** |
| latency_ms_p95 | 1.321e+04 | 1.226e+04 | -948.5 | better |

Classification, paired on 118 enquiries: B fixes 1, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.02608695652173913); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 3, B breaks 1, exact McNemar p = 0.625
Classification fixed: D110/q1
Classification broken: none
Routing broken: D025/q1
