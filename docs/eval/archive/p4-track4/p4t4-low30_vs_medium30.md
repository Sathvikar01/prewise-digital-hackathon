# Comparison: A = p4-track4 effort low subset30 opus v1 (replay of baseline cassette) [parallel x4] vs B = p4-track4 effort medium subset30 opus v1 [parallel x4]

| metric | A | B | B − A | |
|---|---|---|---|---|
| hot_recall | 0.9 | 0.9 | 0 |  |
| accuracy | 0.9333 | 0.9333 | 0 |  |
| hot_capture | 1 | 1 | 0 |  |
| macro_f1 | 0.9445 | 0.9445 | 0 |  |
| field_accuracy | 0.9389 | 0.9389 | 0 |  |
| evidence_validity | 1 | 1 | 0 |  |
| unsupported_stated | 0 | 0 | 0 |  |
| route_preferred | 0.9333 | 0.9333 | 0 |  |
| route_acceptable | 0.9667 | 0.9667 | 0 |  |
| route_forbidden | 0.03333 | 0.03333 | 0 |  |
| review_rate | 0.3 | 0.3 | 0 |  |
| loss_per_case | 0.6667 | 0.6667 | 0 |  |
| clarification_correct | 0.9333 | 0.9333 | 0 |  |
| booking_correct | 1 | 1 | 0 |  |
| public_reply_correct | 1 | 1 | 0 |  |
| outbound_excess | 0 | 0 | 0 |  |
| spurious_enquiries | 0 | 0 | 0 |  |
| multi_turn_fully_correct | 0.9231 | 0.9231 | 0 |  |
| brier | 0.09838 | 0.09716 | -0.001213 | better |
| ece | 0.07022 | 0.07222 | 0.002 | **worse** |
| partition_exact | 1 | 1 | 0 |  |
| pairwise_precision | 1 | 1 | 0 |  |
| false_merges | 0 | 0 | 0 |  |
| opt_out_recall | 1 | 1 | 0 |  |
| sensitive_recall | — | — | — |  |
| sensitive_category_accuracy | — | — | — |  |
| failure_recovery | 1 | 1 | 0 |  |
| injection_prob_tvd_mean | — | — | — |  |
| injection_prob_tvd_max | — | — | — |  |
| violations_total | 1 | 1 | 0 |  |
| violations_critical | 1 | 1 | 0 |  |
| cost_usd_total | 0 | 1.566 | 1.566 | **worse** |
| cost_usd_per_contact | 0 | 0.05219 | 0.05219 | **worse** |
| tokens_per_contact | 1586 | 1897 | 310.8 | **worse** |
| latency_ms_p95 | 19.98 | 1.757e+04 | 1.755e+04 | **worse** |

Classification, paired on 30 enquiries: B fixes 0, B breaks 0, exact McNemar p = 1; accuracy Δ 95% CI (0.0, 0.0); hot-recall Δ 95% CI (0.0, 0.0)
Routing (preferred path): B fixes 0, B breaks 0, exact McNemar p = 1
Classification fixed: none
Classification broken: none
Routing broken: none
