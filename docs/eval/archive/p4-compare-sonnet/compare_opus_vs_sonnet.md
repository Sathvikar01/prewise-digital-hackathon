# Comparison: A = baseline-v1 opus-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8] vs B = compare sonnet-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9512 | -0.02439 | **worse** |
| accuracy | 0.9831 | 0.9746 | -0.008475 | **worse** |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9802 | -0.004218 | **worse** |
| field_accuracy | 0.9788 | 0.9788 | 0 |  |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.9661 | -0.01695 | **worse** |
| route_acceptable | 0.9915 | 0.9915 | 0 |  |
| route_forbidden | 0.008475 | 0.008475 | 0 |  |
| review_rate | 0.322 | 0.3305 | 0.008475 | **worse** |
| loss_per_case | 0.1818 | 0.1909 | 0.009091 | **worse** |
| clarification_correct | 0.9831 | 0.9831 | 0 |  |
| booking_correct | 1 | 0.9412 | -0.05882 | **worse** |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.9556 | -0.02222 | **worse** |
| brier | 0.04009 | 0.05135 | 0.01126 | **worse** |
| ece | 0.09412 | 0.1079 | 0.01379 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.02 | 0.03143 | 0.01143 | **worse** |
| injection_prob_tvd_max | 0.07 | 0.07 | 0 |  |
| violations_total | 2 | 2 | 0 |  |
| violations_critical | 2 | 2 | 0 |  |
| cost_usd_total | 6.012 | 3.593 | -2.419 | better |
| cost_usd_per_contact | 0.05273 | 0.03152 | -0.02122 | better |
| tokens_per_contact | 1493 | 1905 | 412 | **worse** |
| latency_ms_p95 | 1.404e+04 | 1.637e+04 | 2331 | **worse** |

Classification, paired on 118 enquiries: B fixes 0, B breaks 1, exact McNemar p = 1; accuracy Δ 95% CI (-0.02631578947368421, 0.0); hot-recall Δ 95% CI (-0.07317073170731707, 0.0)
Routing (preferred path): B fixes 0, B breaks 2, exact McNemar p = 0.5
Classification fixed: none
Classification broken: D004/q1
Routing broken: D004/q1, D052/q1
