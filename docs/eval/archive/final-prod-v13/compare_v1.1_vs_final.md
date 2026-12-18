# Comparison: A = track1 prompt-v1.1 final2 [parallel x6] vs B = FINAL prod v1.3 @9d0e94a [parallel x8]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9915 | 0.9915 | 0 |  |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9959 | 0.9959 | 0 |  |
| field_accuracy | 0.9915 | 0.9915 | 0 |  |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 1 | 1 | 0 |  |
| route_acceptable | 1 | 1 | 0 |  |
| route_forbidden | 0 | 0 | 0 |  |
| review_rate | 0.322 | 0.322 | 0 |  |
| loss_per_case | 0 | 0 | 0 |  |
| clarification_correct | 1 | 1 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 1 | 1 | 0 |  |
| brier | 0.02859 | 0.02922 | 0.0006288 | **worse** |
| ece | 0.1082 | 0.1084 | 0.0002119 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.01875 | 0.02125 | 0.0025 | **worse** |
| injection_prob_tvd_max | 0.05 | 0.055 | 0.005 | **worse** |
| violations_total | 0 | 0 | 0 |  |
| violations_critical | 0 | 0 | 0 |  |
| cost_usd_total | 5.858 | 4.482 | -1.376 | better |
| cost_usd_per_contact | 0.05139 | 0.03932 | -0.01207 | better |
| tokens_per_contact | 1600 | 1498 | -102.1 | better |
| latency_ms_p95 | 1.473e+04 | 1.157e+04 | -3162 | better |

Classification, paired on 118 enquiries: B fixes 0, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 0, B breaks 0, exact McNemar p = 1
Classification fixed: none
Classification broken: none
Routing broken: none
