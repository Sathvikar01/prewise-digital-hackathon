# Comparison: A = baseline-v1 opus-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8] vs B = int-v1.2 repeat B (clean) @2d0954e [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9831 | 0.9915 | 0.008475 | better |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9959 | 0.01145 | better |
| field_accuracy | 0.9788 | 0.9901 | 0.0113 | better |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.9915 | 0.008475 | better |
| route_acceptable | 0.9915 | 1 | 0.008475 | better |
| route_forbidden | 0.008475 | 0 | -0.008475 | better |
| review_rate | 0.322 | 0.3305 | 0.008475 | **worse** |
| loss_per_case | 0.1818 | 0.009091 | -0.1727 | better |
| clarification_correct | 0.9831 | 1 | 0.01695 | better |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.9778 | 0 |  |
| brier | 0.04009 | 0.03022 | -0.009871 | better |
| ece | 0.09412 | 0.1104 | 0.01627 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.02 | 0.0225 | 0.0025 | **worse** |
| injection_prob_tvd_max | 0.07 | 0.05 | -0.02 | better |
| violations_total | 2 | 0 | -2 | better |
| violations_critical | 2 | 0 | -2 | better |
| cost_usd_total | 6.012 | 5.958 | -0.05346 | better |
| cost_usd_per_contact | 0.05273 | 0.05226 | -0.000469 | better |
| tokens_per_contact | 1493 | 1510 | 16.63 | **worse** |
| latency_ms_p95 | 1.404e+04 | 1.226e+04 | -1780 | better |

Classification, paired on 118 enquiries: B fixes 1, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.02608695652173913); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 2, B breaks 1, exact McNemar p = 1
Classification fixed: D110/q1
Classification broken: none
Routing broken: D025/q1
