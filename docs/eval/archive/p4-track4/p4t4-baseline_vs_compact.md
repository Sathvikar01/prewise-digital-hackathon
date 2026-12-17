# Comparison: A = baseline-v1 opus-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8] vs B = p4-track4 compact prompt v2 opus low [parallel x6]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9831 | 0.9831 | 0 |  |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9844 | 0 |  |
| field_accuracy | 0.9788 | 0.9816 | 0.002825 | better |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.9831 | 0 |  |
| route_acceptable | 0.9915 | 0.9915 | 0 |  |
| route_forbidden | 0.008475 | 0.008475 | 0 |  |
| review_rate | 0.322 | 0.322 | 0 |  |
| loss_per_case | 0.1818 | 0.1818 | 0 |  |
| clarification_correct | 0.9831 | 0.9831 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.9778 | 0 |  |
| brier | 0.04009 | 0.04034 | 0.0002525 | **worse** |
| ece | 0.09412 | 0.09616 | 0.002034 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.02 | 0.01875 | -0.00125 | better |
| injection_prob_tvd_max | 0.07 | 0.07 | 0 |  |
| violations_total | 2 | 1 | -1 | better |
| violations_critical | 2 | 1 | -1 | better |
| cost_usd_total | 6.012 | 5.614 | -0.3978 | better |
| cost_usd_per_contact | 0.05273 | 0.04924 | -0.003489 | better |
| tokens_per_contact | 1493 | 1402 | -91.61 | better |
| latency_ms_p95 | 1.404e+04 | 1.314e+04 | -897.4 | better |

Classification, paired on 118 enquiries: B fixes 0, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 0, B breaks 0, exact McNemar p = 1
Classification fixed: none
Classification broken: none
Routing broken: none
