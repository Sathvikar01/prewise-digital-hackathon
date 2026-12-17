# Comparison: A = p4-track4 v1 control rerun opus low (concurrent with compact r2) [parallel x5] vs B = p4-track4 compact prompt v2 opus low r2 (concurrent with v1 control) [parallel x5]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9756 | 0.9756 | 0 |  |
| accuracy | 0.9831 | 0.9831 | 0 |  |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9844 | 0.9844 | 0 |  |
| field_accuracy | 0.9816 | 0.9816 | 0 |  |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9831 | 0.9746 | -0.008475 | **worse** |
| route_acceptable | 0.9915 | 0.9915 | 0 |  |
| route_forbidden | 0.008475 | 0.008475 | 0 |  |
| review_rate | 0.322 | 0.3305 | 0.008475 | **worse** |
| loss_per_case | 0.1818 | 0.1909 | 0.009091 | **worse** |
| clarification_correct | 0.9831 | 0.9831 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9778 | 0.9556 | -0.02222 | **worse** |
| brier | 0.0408 | 0.04018 | -0.0006203 | better |
| ece | 0.0948 | 0.0959 | 0.001102 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | 1 | 1 | 0 |  |
| sensitive_category_accuracy | 1 | 1 | 0 |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | 0.0175 | 0.01875 | 0.00125 | **worse** |
| injection_prob_tvd_max | 0.07 | 0.04 | -0.03 | better |
| violations_total | 1 | 1 | 0 |  |
| violations_critical | 1 | 1 | 0 |  |
| cost_usd_total | 5.059 | 4.483 | -0.5759 | better |
| cost_usd_per_contact | 0.04437 | 0.03932 | -0.005052 | better |
| tokens_per_contact | 1555 | 1392 | -162.5 | better |
| latency_ms_p95 | 1.49e+04 | 1.321e+04 | -1695 | better |

Classification, paired on 118 enquiries: B fixes 0, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 0, B breaks 1, exact McNemar p = 1
Classification fixed: none
Classification broken: none
Routing broken: D017/q1
