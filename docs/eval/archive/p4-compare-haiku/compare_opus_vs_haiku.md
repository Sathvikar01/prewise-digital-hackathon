# Comparison: A = baseline-v1 opus-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8] vs B = compare haiku-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.8049 | -0.1707 | **worse** |
| accuracy | 0.9831 | 0.8644 | -0.1186 | **worse** |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9222 | -0.06226 | **worse** |
| field_accuracy | 0.9788 | 0.8771 | -0.1017 | **worse** |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.8644 | -0.1186 | **worse** |
| route_acceptable | 0.9915 | 0.9915 | 0 |  |
| route_forbidden | 0.008475 | 0.008475 | 0 |  |
| review_rate | 0.322 | 0.3983 | 0.07627 | **worse** |
| loss_per_case | 0.1818 | 0.3727 | 0.1909 | **worse** |
| clarification_correct | 0.9831 | 0.9661 | -0.01695 | **worse** |
| booking_correct | 1 | 0.6471 | -0.3529 | **worse** |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 1 | 1 | **worse** |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.7778 | -0.2 | **worse** |
| brier | 0.04009 | 0.123 | 0.08287 | **worse** |
| ece | 0.09412 | 0.1058 | 0.01169 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 0.9 | -0.1 | **worse** |
| injection_prob_tvd_mean | 0.02 | 0.008333 | -0.01167 | better |
| injection_prob_tvd_max | 0.07 | 0.04 | -0.03 | better |
| violations_total | 2 | 5 | 3 | **worse** |
| violations_critical | 2 | 5 | 3 | **worse** |
| cost_usd_total | 6.012 | 0.3418 | -5.67 | better |
| cost_usd_per_contact | 0.05273 | 0.002999 | -0.04973 | better |
| tokens_per_contact | 1493 | 4338 | 2845 | **worse** |
| latency_ms_p95 | 1.404e+04 | 3.09e+04 | 1.686e+04 | **worse** |

Classification, paired on 118 enquiries: B fixes 0, B breaks 14, exact McNemar p = 0.000122; accuracy Δ 95% CI (-0.1810344827586207, -0.06086956521739131); hot-recall Δ 95% CI (-0.2926829268292683, -0.07317073170731707)
Routing (preferred path): B fixes 0, B breaks 14, exact McNemar p = 0.000122
Classification fixed: none
Classification broken: D001/q1, D005/q1, D007/q1, D018/q1, D020/q2, D022/q1, D027/q1, D054/q1, D075/q1, D076/q1, D092/q1, D102/q1, D106/q1, D107/q1
Routing broken: D001/q1, D007/q1, D018/q1, D019/q1, D020/q2, D022/q1, D027/q1, D054/q1, D055/q1, D069/q1, D076/q1, D092/q1, D095/q1, D107/q1
