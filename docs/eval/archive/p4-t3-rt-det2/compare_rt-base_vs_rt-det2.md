# Comparison: A = baseline-v1 opus-5-5 effort=low prompt-v1.0 transport=claude_cli [parallel x8] vs B = p4-track3 dev replay, detectors v2 [parallel x4]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.975 | -0.0006098 | **worse** |
| accuracy | 0.9831 | 0.9829 | -0.0001449 | **worse** |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9843 | -0.0001042 | **worse** |
| field_accuracy | 0.9788 | 0.9786 | -0.0001811 | **worse** |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.9829 | -0.0001449 | **worse** |
| route_acceptable | 0.9915 | 0.9915 | -7.243e-05 | **worse** |
| route_forbidden | 0.008475 | 0.008547 | 7.243e-05 | **worse** |
| review_rate | 0.322 | 0.3162 | -0.005795 | better |
| loss_per_case | 0.1818 | 0.1835 | 0.001668 | **worse** |
| clarification_correct | 0.9831 | 0.9829 | -0.0001449 | **worse** |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.9773 | -0.0005051 | **worse** |
| brier | 0.04009 | 0.04012 | 2.811e-05 | **worse** |
| ece | 0.09412 | 0.09365 | -0.0004776 | better |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.02 | 0.02 | 0 |  |
| injection_prob_tvd_max | 0.07 | 0.07 | 0 |  |
| violations_total | 2 | 1 | -1 | better |
| violations_critical | 2 | 1 | -1 | better |
| cost_usd_total | 6.012 | 0 | -6.012 | better |
| cost_usd_per_contact | 0.05273 | 0 | -0.05273 | better |
| tokens_per_contact | 1493 | 1485 | -8.798 | better |
| latency_ms_p95 | 1.404e+04 | 24.26 | -1.402e+04 | better |

Classification, paired on 118 enquiries: B fixes 0, B breaks 1, exact McNemar p = 1; accuracy Δ 95% CI (-0.02631578947368421, 0.0); hot-recall Δ 95% CI (-0.07317073170731707, 0.0)
Routing (preferred path): B fixes 0, B breaks 1, exact McNemar p = 1
Classification fixed: none
Classification broken: D107/q1
Routing broken: D107/q1
