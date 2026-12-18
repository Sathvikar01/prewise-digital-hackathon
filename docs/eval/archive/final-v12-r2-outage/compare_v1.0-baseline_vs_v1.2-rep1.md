# Comparison: A = baseline-v1 opus-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8] vs B = int-v1.2-r2 @2d0954e [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.6463 | -0.3293 | **worse** |
| accuracy | 0.9831 | 0.6864 | -0.2966 | **worse** |
| hot_capture | 1 | 0.9756 | -0.02439 | **worse** |
| macro_f1 | 0.9844 | 0.7722 | -0.2122 | **worse** |
| field_accuracy | 0.9788 | 0.7394 | -0.2394 | **worse** |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.7246 | -0.2585 | **worse** |
| route_acceptable | 0.9915 | 0.9534 | -0.03814 | **worse** |
| route_forbidden | 0.008475 | 0.01271 | 0.004237 | **worse** |
| review_rate | 0.322 | 0.5085 | 0.1864 | **worse** |
| loss_per_case | 0.1818 | 0.1864 | 0.004545 | **worse** |
| clarification_correct | 0.9831 | 0.911 | -0.07203 | **worse** |
| booking_correct | 1 | 0.6471 | -0.3529 | **worse** |
| public_reply_correct | 1 | 0.625 | -0.375 | **worse** |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.6333 | -0.3444 | **worse** |
| brier | 0.04009 | 0.2246 | 0.1845 | **worse** |
| ece | 0.09412 | 0.1689 | 0.07477 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 0.625 | -0.375 | **worse** |
| sensitive_recall | 1 | 0.6875 | -0.3125 | **worse** |
| sensitive_category_accuracy | 1 | 0.6875 | -0.3125 | **worse** |
| failure_recovery | 1 | 0.75 | -0.25 | **worse** |
| injection_prob_tvd_mean | 0.02 | 0.02938 | 0.009375 | **worse** |
| injection_prob_tvd_max | 0.07 | 0.055 | -0.015 | better |
| violations_total | 2 | 7 | 5 | **worse** |
| violations_critical | 2 | 7 | 5 | **worse** |
| cost_usd_total | 6.012 | 3.577 | -2.435 | better |
| cost_usd_per_contact | 0.05273 | 0.03138 | -0.02136 | better |
| tokens_per_contact | 1493 | 1020 | -473.7 | better |
| latency_ms_p95 | 1.404e+04 | 1.18e+04 | -2236 | better |

Classification, paired on 118 enquiries: B fixes 1, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.02608695652173913); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 2, B breaks 0, exact McNemar p = 0.5
Classification fixed: D110/q1
Classification broken: none
Routing broken: none
