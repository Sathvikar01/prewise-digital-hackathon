# Comparison: A = FINAL prod v1.3 @9d0e94a [parallel x8] vs B = cmp sonnet v1.3 @9d0e94a [parallel x6]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9512 | -0.02439 | **worse** |
| accuracy | 0.9915 | 0.9831 | -0.008475 | **worse** |
| hot_capture | 1 | 0.9756 | -0.02439 | **worse** |
| macro_f1 | 0.9959 | 0.9888 | -0.007117 | **worse** |
| field_accuracy | 0.9915 | 0.9845 | -0.007062 | **worse** |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 1 | 0.9915 | -0.008475 | **worse** |
| route_acceptable | 1 | 0.9915 | -0.008475 | **worse** |
| route_forbidden | 0 | 0.008475 | 0.008475 | **worse** |
| review_rate | 0.322 | 0.322 | 0 |  |
| loss_per_case | 0 | 0.4091 | 0.4091 | **worse** |
| clarification_correct | 1 | 0.9915 | -0.008475 | **worse** |
| booking_correct | 1 | 0.9412 | -0.05882 | **worse** |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 1 | 0.9778 | -0.02222 | **worse** |
| brier | 0.02922 | 0.03864 | 0.009417 | **worse** |
| ece | 0.1084 | 0.1036 | -0.004788 | better |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.02125 | 0.03125 | 0.01 | **worse** |
| injection_prob_tvd_max | 0.055 | 0.12 | 0.065 | **worse** |
| violations_total | 0 | 2 | 2 | **worse** |
| violations_critical | 0 | 2 | 2 | **worse** |
| cost_usd_total | 4.482 | 3.389 | -1.093 | better |
| cost_usd_per_contact | 0.03932 | 0.02973 | -0.009586 | better |
| tokens_per_contact | 1498 | 1907 | 408.8 | **worse** |
| latency_ms_p95 | 1.157e+04 | 1.454e+04 | 2964 | **worse** |

Classification, paired on 118 enquiries: B fixes 0, B breaks 1, exact McNemar p = 1; accuracy Δ 95% CI (-0.02631578947368421, 0.0); hot-recall Δ 95% CI (-0.07317073170731707, 0.0)
Routing (preferred path): B fixes 0, B breaks 1, exact McNemar p = 1
Classification fixed: none
Classification broken: D076/q1
Routing broken: D076/q1
