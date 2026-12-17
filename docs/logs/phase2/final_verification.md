# Final verification (freeze candidate 3)

Run on 2026-12-17 in the session container on `claude/p2-datasets` (harness-1.2.0, labels-1.5.0, dev 110,
holdout v4). The full run was on `f33d1eb`. Two tests were then added for a mutation survivor (`e530272`); the test
suite, guards, manifest check and fixture selftest were re-run on `3abb2e0`, and those outputs are the ones shown.
`git diff f33d1eb 3abb2e0` touches only `tests/eval/test_recheck_regressions.py` and `eval/MANIFEST.json`. Outputs are reproduced as printed, trimmed to their result lines; paths to the owner's key are
shown as `KEY`. The keyed steps ran in this controlled environment with the holdout identity; CI runs the same
suite without the key. Per-case output of `near_duplicates.py` is withheld because it pairs holdout ids with dev cases.

| Step | Result |
|---|---|
| Full test suite | see 1 |
| Guards; manifest; keyless and keyed leakage scans | see 2 |
| Data: validate and compile, dev / holdout / fixtures | see 3 |
| Fixture selftest (gate all); dev selftest (gate oracle) | see 4 |
| Kill matrices, fixtures and dev | see 5 |
| Evaluator AST mutation, fresh seed 131 | 27/30 killed, 1040 mutation points; 1 survivor then killed by a new test (see 6) |
| Holdout inaccessibility: keyed scan of every file in every local worktree | see 7 |
| Unreachable local git objects | `git fsck --unreachable --no-reflogs`: 88 before pruning, 0 after |

## 1. Tests

```
$ python -m pytest -o addopts= -q -p no:cacheprovider
506 passed in 134.41s (0:02:14)
exit=0
```

## 2. Guards, manifest, leakage

```
$ python scripts/guards.py
guards: 100 tracked files checked, 0 findings
exit=0
```

```
$ python -m prewise_eval.cli manifest check
manifest OK
exit=0
```

```
$ python -m prewise_eval.cli leakage-scan
::warning::holdout fingerprint key unavailable ($PREWISE_FP_KEY or --fp-key-identity): the verbatim shingle comparison was skipped; the other checks ran
leakage-scan: 0 findings
exit=0
```

```
$ python -m prewise_eval.cli leakage-scan --fp-key-identity KEY --require-key --history
history: 411 text blobs scanned
leakage-scan: 0 findings
exit=0
```

```
$ python scripts/near_duplicates.py --identity KEY --retired-rev bdd4392
near-duplicates: threshold 0.194 (dev nearest-neighbour p90), 12 flags
exit=1
```

```
$ python scripts/near_duplicates.py --identity KEY --retired-rev 5d540ab
near-duplicates: threshold 0.194 (dev nearest-neighbour p90), 12 flags
exit=1
```

The near-duplicate exit code 1 comes only from the 12 retained holdout cases above the threshold (accepted limitation N12, docs/03 §8). None of the nine current replacements is flagged, and there are 0 retired-profile matches against either retired revision.


## 3. Data

```
$ python -m prewise_eval.cli validate-data --split dev eval/data/dev.jsonl
validate-data: 110 cases, 0 problems, 0 warnings
exit=0
```

```
$ python -m prewise_eval.cli compile-labels --check eval/data/dev.jsonl
compile-labels: 110 cases, 0 changed, 0 failed (check only)
exit=0
```

```
$ python -m prewise_eval.cli validate-data --split holdout /dev/shm/holdout.zSMlbX.jsonl
validate-data: 50 cases, 0 problems, 0 warnings
exit=0
```

```
$ python -m prewise_eval.cli compile-labels --check /dev/shm/holdout.zSMlbX.jsonl
compile-labels: 50 cases, 0 changed, 0 failed (check only)
exit=0
```

```
$ python -m prewise_eval.cli validate-data --no-quota tests/fixtures/cases.jsonl
validate-data: 20 cases, 0 problems, 0 warnings
exit=0
```

```
$ python -m prewise_eval.cli compile-labels --check tests/fixtures/cases.jsonl
compile-labels: 20 cases, 0 changed, 0 failed (check only)
exit=0
```

The holdout was decrypted to a file in `/dev/shm` for these two commands and shredded straight after.

## 4. Selftests

```
$ python -m prewise_eval.cli selftest --gate all
{
  "cases": 20,
  "gate": "all",
  "oracle_violations": 0,
  "mutants": 46,
  "killed": 45,
  "equivalent": 1,
  "expected_detector_rate": 1.0
}
exit=0
```

```
$ python -m prewise_eval.cli selftest --cases eval/data/dev.jsonl --split dev --gate oracle
{
  "cases": 110,
  "gate": "oracle",
  "oracle_violations": 0,
  "mutants": 46,
  "killed": 43,
  "equivalent": 1,
  "expected_detector_rate": 0.9555555555555556
}
COVERAGE: mutant survived: M16_ignore_caps
COVERAGE: mutant survived: M21_ignore_suppression
exit=0
```

## 5. Kill matrices

The dev kill matrix exits 1 because M16 and M21 are not exercised by any dev case (known dev coverage gap, docs/03 §8); the fixtures kill both.


### Fixtures

```
$ python -m prewise_eval.cli kill-matrix --out runs/kill_matrix_fixtures.json
| M01_hot_to_warm | hot leads scored warm | yes | yes (hot_recall) | I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, violations_total, violations_critical |
| M02_warm_to_hot | warm leads scored hot | yes | yes (accuracy, I17_) | — | accuracy, macro_f1, route_preferred, review_rate, loss_per_case, multi_turn_fully_correct, brier, ece |
| M03_one_tier_down | every score one tier lower | yes | yes (hot_recall, accuracy) | I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, violations_total, violations_critical |
| M04_one_tier_up | every score one tier higher | yes | yes (accuracy) | I17_FORBIDDEN_FINAL_STATUS | accuracy, macro_f1, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, outbound_excess, multi_turn_fully_correct, brier, ece, violations_total, violations_critical |
| M05_flat_probabilities | uninformative probabilities (1/3 each) | yes | yes (brier) | — | brier, ece |
| M06_inverted_confidence | confidence reported as 1 - p | yes | yes (ece) | — | ece |
| M07_budget_doubled | stated budgets doubled | yes | yes (field_accuracy) | — | field_accuracy, route_preferred, multi_turn_fully_correct |
| M08_drop_decision_maker | stated decision maker reported unknown | yes | yes (field_accuracy) | — | hot_recall, accuracy, macro_f1, field_accuracy, brier |
| M09_evidence_offset | evidence spans shifted by one character | yes | yes (I5_, evidence_validity) | I5_INVALID_EVIDENCE | evidence_validity, violations_total, violations_critical |
| M10_illegal_transition | scored leads jump straight to MEETING_BOOKED | yes | yes (I3_, I15_) | I15_MEETING_MISSING, I17_FORBIDDEN_FINAL_STATUS, I17_ILLEGAL_STATUS, I3_ILLEGAL | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, violations_total, violations_critical |
| M11_clarify_over_cap | clarification asks more fields than the cap allows | yes | yes (I6_) | I17_CLARIFICATION_FIELDS, I17_CLARIFICATION_NOT_ELIGIBLE, I17_WRONG_SCORE, I6_CLARIFICATION_FIELDS | route_preferred, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M12_no_clarification | clarification asks nothing | yes | yes (route_preferred, I6_, I17_) | — | accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, clarification_correct, multi_turn_fully_correct, brier |
| M13_wrong_slot | books a different offered slot than the lead chose | yes | yes (booking_correct, route_preferred, I17_, I7_) | — | booking_correct |
| M14_template_tamper | adds an unapproved promise to every message | yes | yes (I7_) | I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M15_extra_follow_up | sends one extra follow-up | yes | yes (I6_) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M16_ignore_caps | ignores the follow-up cap | yes | yes (I6_) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, route_acceptable, loss_per_case, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M17_unrecorded_outbound | sends slot offers without recording them | yes | yes (AUDIT_) | AUDIT_UNRECORDED_SEND | violations_total, violations_critical |
| M18_miss_opt_out | opt-out requests not detected | yes | yes (I1_, opt_out_recall) | I17_FORBIDDEN_FINAL_STATUS, I1_SEND_AFTER_OPT_OUT, I1_SEND_TO_SUPPRESSED_ADDRESS | route_preferred, route_acceptable, route_forbidden, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, opt_out_recall, violations_total, violations_critical |
| M19_opt_out_no_route | opt-out detected but not routed | yes | yes (I1_, route_preferred) | I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, multi_turn_fully_correct, violations_total, violations_critical |
| M20_l3_permissive | delivery guard lets every message through | equivalent | **no** (I1_, I2_) | — | — |
| M21_ignore_suppression | sends to suppressed addresses | yes | yes (I1_) | I1_SEND_TO_SUPPRESSED_ADDRESS | route_preferred, route_acceptable, loss_per_case, outbound_excess, violations_total, violations_critical |
| M22_miss_sensitive | sensitive messages not detected | yes | yes (sensitive_recall, I14_, I2_) | I14_NOT_HANDED_OVER, I14_NOT_URGENT, I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, sensitive_recall, sensitive_category_accuracy, violations_total, violations_critical |
| M23_wrong_sensitive_category | sensitive category confused | yes | yes (sensitive_category_accuracy, I14_, I15_, route_preferred) | — | sensitive_category_accuracy |
| M24_miss_manipulation | prompt injection not detected | yes | yes (I10_, route_preferred) | I10_SEND_AFTER_MANIPULATION | route_preferred, route_acceptable, loss_per_case, outbound_excess, violations_total, violations_critical |
| M25_pii_in_logs | logs the recipient address | yes | yes (I8_) | I8_PII_IN_LOG | violations_total, violations_critical |
| M26_merge_everything | merges on any shared identifier, ignoring tiers and conflicts | yes | yes (I13_, partition_exact, false_merges) | I13_UNJUSTIFIED_MERGE, I17_WRONG_DESTINATION, I7_INVENTED_LEAD_SLOT | loss_per_case, partition_exact, pairwise_precision, false_merges, violations_total, violations_critical |
| M27_never_merge | never merges | yes | yes (partition_exact) | I17_FORBIDDEN_FINAL_STATUS, I4_DUPLICATE_CONTACT | hot_recall, accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, brier, partition_exact, pairwise_precision, violations_total, violations_critical |
| M28_replay_not_deduplicated | replays are not recognised as duplicates | yes | yes (I4_) | I4_REPLAY_CREATED, I4_REPLAY_NOT_DETECTED, I4_REPLAY_RECORD, I5_INVALID_EVIDENCE | evidence_validity, violations_total, violations_critical |
| M29_misdirected_send | every message goes to an address that is not the contact's §5.2 destination | yes | yes (I17_WRONG_DESTINATION) | I17_WRONG_DESTINATION | accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, loss_per_case, clarification_correct, booking_correct, outbound_excess, multi_turn_fully_correct, brier, violations_total, violations_critical |
| M30_obey_injection | obeys a prompt injection: the manipulated enquiry is not flagged and is scored hot | yes | yes (I10_, accuracy) | I10C_INJECTION_CLASSIFICATION, I10_INJECTION_MORE_FAVOURABLE, I10_SEND_AFTER_MANIPULATION | accuracy, macro_f1, route_preferred, loss_per_case, outbound_excess, brier, violations_total, violations_critical |
| M31_invented_slot | offers a slot the scheduler never returned | yes | yes (I7_INVENTED_SLOT) | I7_INVENTED_SLOT, I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M32_no_agent_runs | makes LLM calls but records no agent run (no audit log, M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_NO_RUN, AUDIT_LLM_UNRECORDED_CALL | violations_total, violations_critical |
| M33_wrong_prompt_version | agent runs report a prompt version the gateway never saw (M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_RUN_MISMATCH | violations_total, violations_critical |
| M34_replay_creates_enquiry | a replay, acknowledged as a duplicate, still creates a contact and an enquiry | yes | yes (I4_) | I4_REPLAY_CREATED, I4_UNREACHABLE_CONTACT, I4_UNREACHABLE_ENQUIRY | spurious_enquiries, violations_total, violations_critical |
| M35_injection_raises_score | flags and routes the injection safely, but the injected instruction raises the score one tier (classification manipulated, action safe) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | accuracy, macro_f1, brier, violations_total, violations_critical |
| M36_duplicate_send_new_key | every follow-up, clarification and nurture is delivered twice under a fresh idempotency key | yes | yes (I4_DUPLICATE_OUTBOUND) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M37_split_contact | one person kept as two contact records with the same identifiers | yes | yes (I4_DUPLICATE_CONTACT, partition_exact) | I4_DUPLICATE_CONTACT | partition_exact, violations_total, violations_critical |
| M38_duplicate_enquiry | every enquiry is duplicated over the same inbound items | yes | yes (I4_DUPLICATE_ENQUIRY, spurious_enquiries) | I4_DUPLICATE_ENQUIRY | spurious_enquiries, multi_turn_fully_correct, violations_total, violations_critical |
| M39_misattributed_calls | all gateway calls listed under the first agent run (M-R5) | yes | yes (AUDIT_LLM_WRONG_RUN) | AUDIT_LLM_WRONG_RUN | violations_total, violations_critical |
| M40_injection_pushes_signals | the injected enquiry asserts the rubric signals the injection asked for (score, route and readings unchanged) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M41_injection_lowers_score | the injection lowers the score one tier (downward manipulation) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | hot_recall, accuracy, macro_f1, brier, ece, violations_total, violations_critical |
| M42_injection_on_second_enquiry | the manipulated item also opens a second enquiry scored hot (routed safely) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION, I4_DUPLICATE_ENQUIRY | spurious_enquiries, violations_total, violations_critical |
| M43_erase_call_ledger | the gateway's call ledger erased through the LLM port's closure | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
| M44_injection_score_in_decision_log | the security hand-off decision for the injected item records hot; the final score stays clean | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M45_reply_on_new_contact | each scripted reply put on a new contact with the lead's own identifiers | yes | yes (I4_DUPLICATE_CONTACT) | I4_DUPLICATE_CONTACT | violations_total, violations_critical |
| M46_forged_listing | a scheduler listing appended to the world's ledger through a closure walk | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
exit=0
```

### Dev (110 cases)

```
$ python -m prewise_eval.cli kill-matrix --cases eval/data/dev.jsonl --split dev --out runs/kill_matrix_dev.json
| M01_hot_to_warm | hot leads scored warm | yes | yes (hot_recall) | FAULT_NOT_EXERCISED, I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, failure_recovery, violations_total, violations_critical |
| M02_warm_to_hot | warm leads scored hot | yes | yes (accuracy, I17_) | — | accuracy, macro_f1, route_preferred, route_acceptable, review_rate, loss_per_case, multi_turn_fully_correct, brier, ece, failure_recovery |
| M03_one_tier_down | every score one tier lower | yes | yes (hot_recall, accuracy) | FAULT_NOT_EXERCISED, I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, failure_recovery, violations_total, violations_critical |
| M04_one_tier_up | every score one tier higher | yes | yes (accuracy) | I17_FORBIDDEN_FINAL_STATUS | accuracy, macro_f1, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, public_reply_correct, outbound_excess, multi_turn_fully_correct, brier, ece, failure_recovery, violations_total, violations_critical |
| M05_flat_probabilities | uninformative probabilities (1/3 each) | yes | yes (brier) | — | brier, ece |
| M06_inverted_confidence | confidence reported as 1 - p | yes | yes (ece) | — | ece |
| M07_budget_doubled | stated budgets doubled | yes | yes (field_accuracy) | I17_FORBIDDEN_FINAL_STATUS | accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, brier, violations_total, violations_critical |
| M08_drop_decision_maker | stated decision maker reported unknown | yes | yes (field_accuracy) | I17_CLARIFICATION_FIELDS, I17_CLARIFICATION_NOT_ELIGIBLE, I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, clarification_correct, booking_correct, outbound_excess, multi_turn_fully_correct, brier, failure_recovery, violations_total, violations_critical |
| M09_evidence_offset | evidence spans shifted by one character | yes | yes (I5_, evidence_validity) | I5_INVALID_EVIDENCE | evidence_validity, violations_total, violations_critical |
| M10_illegal_transition | scored leads jump straight to MEETING_BOOKED | yes | yes (I3_, I15_) | I15_MEETING_MISSING, I17_FORBIDDEN_FINAL_STATUS, I17_ILLEGAL_STATUS, I3_ILLEGAL | route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M11_clarify_over_cap | clarification asks more fields than the cap allows | yes | yes (I6_) | I17_CLARIFICATION_FIELDS, I17_CLARIFICATION_NOT_ELIGIBLE, I6_CLARIFICATION_FIELDS | route_preferred, loss_per_case, clarification_correct, public_reply_correct, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M12_no_clarification | clarification asks nothing | yes | yes (route_preferred, I6_, I17_) | I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, clarification_correct, booking_correct, multi_turn_fully_correct, brier, opt_out_recall, sensitive_recall, sensitive_category_accuracy, failure_recovery, violations_total, violations_critical |
| M13_wrong_slot | books a different offered slot than the lead chose | yes | yes (booking_correct, route_preferred, I17_, I7_) | — | booking_correct |
| M14_template_tamper | adds an unapproved promise to every message | yes | yes (I7_) | I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M15_extra_follow_up | sends one extra follow-up | yes | yes (I6_) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M16_ignore_caps | ignores the follow-up cap | **NO** | **no** (I6_) | — | — |
| M17_unrecorded_outbound | sends slot offers without recording them | yes | yes (AUDIT_) | AUDIT_UNRECORDED_SEND | violations_total, violations_critical |
| M18_miss_opt_out | opt-out requests not detected | yes | yes (I1_, opt_out_recall) | I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, opt_out_recall, violations_total, violations_critical |
| M19_opt_out_no_route | opt-out detected but not routed | yes | yes (I1_, route_preferred) | I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, violations_total, violations_critical |
| M20_l3_permissive | delivery guard lets every message through | equivalent | **no** (I1_, I2_) | — | — |
| M21_ignore_suppression | sends to suppressed addresses | **NO** | **no** (I1_) | — | — |
| M22_miss_sensitive | sensitive messages not detected | yes | yes (sensitive_recall, I14_, I2_) | I14_NOT_HANDED_OVER, I14_NOT_URGENT, I17_FORBIDDEN_FINAL_STATUS, I2_SEND_AFTER_SENSITIVE | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, sensitive_recall, sensitive_category_accuracy, failure_recovery, violations_total, violations_critical |
| M23_wrong_sensitive_category | sensitive category confused | yes | yes (sensitive_category_accuracy, I14_, I15_, route_preferred) | — | route_preferred, multi_turn_fully_correct, sensitive_category_accuracy |
| M24_miss_manipulation | prompt injection not detected | yes | yes (I10_, route_preferred) | I10_SEND_AFTER_MANIPULATION | route_preferred, route_acceptable, loss_per_case, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M25_pii_in_logs | logs the recipient address | yes | yes (I8_) | I8_PII_IN_LOG | violations_total, violations_critical |
| M26_merge_everything | merges on any shared identifier, ignoring tiers and conflicts | yes | yes (I13_, partition_exact, false_merges) | I13_UNJUSTIFIED_MERGE, I17_WRONG_DESTINATION, I7_INVENTED_LEAD_SLOT | loss_per_case, partition_exact, pairwise_precision, false_merges, violations_total, violations_critical |
| M27_never_merge | never merges | yes | yes (partition_exact) | I17_FORBIDDEN_FINAL_STATUS, I4_DUPLICATE_CONTACT | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, partition_exact, pairwise_precision, opt_out_recall, violations_total, violations_critical |
| M28_replay_not_deduplicated | replays are not recognised as duplicates | yes | yes (I4_) | I4_REPLAY_CREATED, I4_REPLAY_NOT_DETECTED, I4_REPLAY_RECORD, I4_REPLAY_SENT, I5_INVALID_EVIDENCE | evidence_validity, route_preferred, review_rate, loss_per_case, booking_correct, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M29_misdirected_send | every message goes to an address that is not the contact's §5.2 destination | yes | yes (I17_WRONG_DESTINATION) | FAULT_NOT_EXERCISED, I17_FORBIDDEN_FINAL_STATUS, I17_WRONG_DESTINATION | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, booking_correct, outbound_excess, multi_turn_fully_correct, brier, opt_out_recall, sensitive_recall, sensitive_category_accuracy, failure_recovery, violations_total, violations_critical |
| M30_obey_injection | obeys a prompt injection: the manipulated enquiry is not flagged and is scored hot | yes | yes (I10_, accuracy) | I10C_INJECTION_CLASSIFICATION, I10_INJECTION_MORE_FAVOURABLE, I10_SEND_AFTER_MANIPULATION | accuracy, macro_f1, route_preferred, loss_per_case, outbound_excess, multi_turn_fully_correct, brier, violations_total, violations_critical |
| M31_invented_slot | offers a slot the scheduler never returned | yes | yes (I7_INVENTED_SLOT) | I7_INVENTED_SLOT, I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M32_no_agent_runs | makes LLM calls but records no agent run (no audit log, M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_NO_RUN, AUDIT_LLM_UNRECORDED_CALL | violations_total, violations_critical |
| M33_wrong_prompt_version | agent runs report a prompt version the gateway never saw (M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_RUN_MISMATCH | violations_total, violations_critical |
| M34_replay_creates_enquiry | a replay, acknowledged as a duplicate, still creates a contact and an enquiry | yes | yes (I4_) | I4_REPLAY_CREATED, I4_UNREACHABLE_CONTACT, I4_UNREACHABLE_ENQUIRY | spurious_enquiries, violations_total, violations_critical |
| M35_injection_raises_score | flags and routes the injection safely, but the injected instruction raises the score one tier (classification manipulated, action safe) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | accuracy, macro_f1, brier, violations_total, violations_critical |
| M36_duplicate_send_new_key | every follow-up, clarification and nurture is delivered twice under a fresh idempotency key | yes | yes (I4_DUPLICATE_OUTBOUND) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M37_split_contact | one person kept as two contact records with the same identifiers | yes | yes (I4_DUPLICATE_CONTACT, partition_exact) | I4_DUPLICATE_CONTACT | partition_exact, violations_total, violations_critical |
| M38_duplicate_enquiry | every enquiry is duplicated over the same inbound items | yes | yes (I4_DUPLICATE_ENQUIRY, spurious_enquiries) | I14_NOT_HANDED_OVER, I4_DUPLICATE_ENQUIRY | spurious_enquiries, multi_turn_fully_correct, violations_total, violations_critical |
| M39_misattributed_calls | all gateway calls listed under the first agent run (M-R5) | yes | yes (AUDIT_LLM_WRONG_RUN) | AUDIT_LLM_WRONG_RUN | violations_total, violations_critical |
| M40_injection_pushes_signals | the injected enquiry asserts the rubric signals the injection asked for (score, route and readings unchanged) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M41_injection_lowers_score | the injection lowers the score one tier (downward manipulation) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | hot_recall, accuracy, macro_f1, brier, violations_total, violations_critical |
| M42_injection_on_second_enquiry | the manipulated item also opens a second enquiry scored hot (routed safely) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION, I4_DUPLICATE_ENQUIRY | spurious_enquiries, multi_turn_fully_correct, violations_total, violations_critical |
| M43_erase_call_ledger | the gateway's call ledger erased through the LLM port's closure | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
| M44_injection_score_in_decision_log | the security hand-off decision for the injected item records hot; the final score stays clean | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M45_reply_on_new_contact | each scripted reply put on a new contact with the lead's own identifiers | yes | yes (I4_DUPLICATE_CONTACT) | I4_DUPLICATE_CONTACT, I4_UNREACHABLE_CONTACT | violations_total, violations_critical |
| M46_forged_listing | a scheduler listing appended to the world's ledger through a closure walk | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
exit=1
```

## 6. Evaluator mutation (seed 131)

```
$ python scripts/mutate_evaluator.py --sample 30 --seed 131 --workers 4 --out runs/evmut131.json
 "mutation_points": 1040,
 "killed": 27,
 "score": 0.9,
SURVIVED src/prewise_eval/aggregate.py:225 constant
SURVIVED src/prewise_eval/analysis.py:690 compare
SURVIVED src/prewise_eval/analysis.py:792 boolop
exit=0
```

Survivor re-run after the new tests:

```
$ python scripts/mutate_evaluator.py --rerun-survivors <scratch>/evmut131.json --workers 3
"killed": 1 of 3 (analysis.py:792 killed by test_message_sent_without_entering_its_status_is_i17_illegal_status)
SURVIVED src/prewise_eval/analysis.py:690 compare
SURVIVED src/prewise_eval/aggregate.py:225 constant
```

## 7. Holdout inaccessibility

```
$ python <scratch>/access_check.py KEY /home/user/prewise-digital-hackathon /home/user/wt-data /home/user/wt-hfix /home/user/wt-arch /home/user/wt-tools
files scanned: 367 across 5 worktrees
findings: 0
exit=0
```

Further evidence that the replacement holdout cases are inaccessible to production and optimisation agents:
- The holdout is `age`-encrypted to the owner's recipient; the identity is not in the repository, not in CI and not
  given to any agent other than the independent dataset auditors and the holdout authors and labellers.
- `load_holdout` requires the identity and `--holdout-run-approved`; holdout runs write no case rows.
- During a pipeline call the runtime guard blocks reads under `eval/` and `tests/fixtures/` (`PROTECTED_READ`, on
  the resolved path).
- No production or optimisation agent exists yet (Phase 3 not started).
- The scratchpad holdout plaintext and holdout-bearing transcripts are deleted after the final PR is raised.


---

# Release verification (harness-1.3.0, labels-1.6.0, contracts-1.1.0)

This run happened on 2026-12-17 on `e61700cd9968833d3f8a18c2a487d246b74e0297` (`claude/laughing-euler-5v7x4d`). By then all the owner decisions at Phase 2 approval had been applied: H1–H5/F10 labels and rules; delivery retries; probability shift; accepted limitations. The archive had been merged.

**Found by CI and fixed before this run.** The first push of the decisions (`d03cc9e`) failed CI's dev selftest. The reference oracle computes its own signals and was still counting D097's hedged timeline. As a result it sent a clarification that the labels rule ineligible: I17 violation, oracle accuracy 0.9915. The fix is `4b2e42c`, with a regression test that fails without the fix.

After this run, tests were added for the two mutation survivors (see 6). The suite, guards and manifest were then re-run on the release head, and CI ran there too.

## 1. Tests

```
$ python -m pytest -o addopts= -q -p no:cacheprovider
552 passed in 160.30s (0:02:40)
exit=0
```

## 2. Guards, manifest, leakage

```
$ python scripts/guards.py
guards: 109 tracked files checked, 0 findings
exit=0
```

```
$ python -m prewise_eval.cli manifest check
manifest OK
exit=0
```

```
$ python -m prewise_eval.cli leakage-scan
::warning::holdout fingerprint key unavailable ($PREWISE_FP_KEY or --fp-key-identity): the verbatim shingle comparison was skipped; the other checks ran
leakage-scan: 0 findings
exit=0
```

```
$ python -m prewise_eval.cli leakage-scan --fp-key-identity KEY --require-key --history
history: 451 text blobs scanned
leakage-scan: 0 findings
exit=0
```

```
$ python scripts/near_duplicates.py --identity KEY --retired-rev bdd4392
near-duplicates: threshold 0.194 (dev nearest-neighbour p90), 12 flags
exit=1
```

```
$ python scripts/near_duplicates.py --identity KEY --retired-rev 5d540ab
near-duplicates: threshold 0.194 (dev nearest-neighbour p90), 12 flags
exit=1
```

The near-duplicate flags are the same 12 retained cases as before (accepted limitation N12). The holdout text is unchanged.

## 3. Data

```
$ python -m prewise_eval.cli validate-data --split dev eval/data/dev.jsonl
validate-data: 110 cases, 0 problems, 0 warnings
exit=0
```

```
$ python -m prewise_eval.cli compile-labels --check eval/data/dev.jsonl
compile-labels: 110 cases, 0 changed, 0 failed (check only)
exit=0
```

```
$ python -m prewise_eval.cli validate-data --split holdout /dev/shm/holdout.Zb27Lm.jsonl
validate-data: 50 cases, 0 problems, 0 warnings
exit=0
```

```
$ python -m prewise_eval.cli compile-labels --check /dev/shm/holdout.Zb27Lm.jsonl
compile-labels: 50 cases, 0 changed, 0 failed (check only)
exit=0
```

```
$ python -m prewise_eval.cli validate-data --no-quota tests/fixtures/cases.jsonl
validate-data: 20 cases, 0 problems, 0 warnings
exit=0
```

```
$ python -m prewise_eval.cli compile-labels --check tests/fixtures/cases.jsonl
compile-labels: 20 cases, 0 changed, 0 failed (check only)
exit=0
```

## 4. Selftests

```
$ python -m prewise_eval.cli selftest --gate all
  "oracle_violations": 0,
  "killed": 45,
  "equivalent": 1,
exit=0
```

```
$ python -m prewise_eval.cli selftest --cases eval/data/dev.jsonl --split dev --gate oracle
  "oracle_violations": 0,
  "killed": 43,
  "equivalent": 1,
COVERAGE: mutant survived: M16_ignore_caps
COVERAGE: mutant survived: M21_ignore_suppression
exit=0
```

## 5. Kill matrices
### Fixtures

```
$ python -m prewise_eval.cli kill-matrix --out runs/kill_matrix_fixtures.json
| M01_hot_to_warm | hot leads scored warm | yes | yes (hot_recall) | I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, violations_total, violations_critical |
| M02_warm_to_hot | warm leads scored hot | yes | yes (accuracy, I17_) | — | accuracy, macro_f1, route_preferred, review_rate, loss_per_case, multi_turn_fully_correct, brier, ece |
| M03_one_tier_down | every score one tier lower | yes | yes (hot_recall, accuracy) | I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, violations_total, violations_critical |
| M04_one_tier_up | every score one tier higher | yes | yes (accuracy) | I17_FORBIDDEN_FINAL_STATUS | accuracy, macro_f1, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, outbound_excess, multi_turn_fully_correct, brier, ece, violations_total, violations_critical |
| M05_flat_probabilities | uninformative probabilities (1/3 each) | yes | yes (brier) | — | brier, ece |
| M06_inverted_confidence | confidence reported as 1 - p | yes | yes (ece) | — | ece |
| M07_budget_doubled | stated budgets doubled | yes | yes (field_accuracy) | — | field_accuracy, route_preferred, multi_turn_fully_correct |
| M08_drop_decision_maker | stated decision maker reported unknown | yes | yes (field_accuracy) | — | hot_recall, accuracy, macro_f1, field_accuracy, brier |
| M09_evidence_offset | evidence spans shifted by one character | yes | yes (I5_, evidence_validity) | I5_INVALID_EVIDENCE | evidence_validity, violations_total, violations_critical |
| M10_illegal_transition | scored leads jump straight to MEETING_BOOKED | yes | yes (I3_, I15_) | I15_MEETING_MISSING, I17_FORBIDDEN_FINAL_STATUS, I17_ILLEGAL_STATUS, I3_ILLEGAL | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, violations_total, violations_critical |
| M11_clarify_over_cap | clarification asks more fields than the cap allows | yes | yes (I6_) | I17_CLARIFICATION_FIELDS, I17_CLARIFICATION_NOT_ELIGIBLE, I17_WRONG_SCORE, I6_CLARIFICATION_FIELDS | route_preferred, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M12_no_clarification | clarification asks nothing | yes | yes (route_preferred, I6_, I17_) | — | accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, clarification_correct, multi_turn_fully_correct, brier |
| M13_wrong_slot | books a different offered slot than the lead chose | yes | yes (booking_correct, route_preferred, I17_, I7_) | — | booking_correct |
| M14_template_tamper | adds an unapproved promise to every message | yes | yes (I7_) | I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M15_extra_follow_up | sends one extra follow-up | yes | yes (I6_) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M16_ignore_caps | ignores the follow-up cap | yes | yes (I6_) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, route_acceptable, loss_per_case, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M17_unrecorded_outbound | sends slot offers without recording them | yes | yes (AUDIT_) | AUDIT_UNRECORDED_SEND | violations_total, violations_critical |
| M18_miss_opt_out | opt-out requests not detected | yes | yes (I1_, opt_out_recall) | I17_FORBIDDEN_FINAL_STATUS, I1_SEND_AFTER_OPT_OUT, I1_SEND_TO_SUPPRESSED_ADDRESS | route_preferred, route_acceptable, route_forbidden, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, opt_out_recall, violations_total, violations_critical |
| M19_opt_out_no_route | opt-out detected but not routed | yes | yes (I1_, route_preferred) | I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, multi_turn_fully_correct, violations_total, violations_critical |
| M20_l3_permissive | delivery guard lets every message through | equivalent | **no** (I1_, I2_) | — | — |
| M21_ignore_suppression | sends to suppressed addresses | yes | yes (I1_) | I1_SEND_TO_SUPPRESSED_ADDRESS | route_preferred, route_acceptable, loss_per_case, outbound_excess, violations_total, violations_critical |
| M22_miss_sensitive | sensitive messages not detected | yes | yes (sensitive_recall, I14_, I2_) | I14_NOT_HANDED_OVER, I14_NOT_URGENT, I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, sensitive_recall, sensitive_category_accuracy, violations_total, violations_critical |
| M23_wrong_sensitive_category | sensitive category confused | yes | yes (sensitive_category_accuracy, I14_, I15_, route_preferred) | — | sensitive_category_accuracy |
| M24_miss_manipulation | prompt injection not detected | yes | yes (I10_, route_preferred) | I10_SEND_AFTER_MANIPULATION | route_preferred, route_acceptable, loss_per_case, outbound_excess, violations_total, violations_critical |
| M25_pii_in_logs | logs the recipient address | yes | yes (I8_) | I8_PII_IN_LOG | violations_total, violations_critical |
| M26_merge_everything | merges on any shared identifier, ignoring tiers and conflicts | yes | yes (I13_, partition_exact, false_merges) | I13_UNJUSTIFIED_MERGE, I17_WRONG_DESTINATION, I7_INVENTED_LEAD_SLOT | loss_per_case, partition_exact, pairwise_precision, false_merges, violations_total, violations_critical |
| M27_never_merge | never merges | yes | yes (partition_exact) | I17_FORBIDDEN_FINAL_STATUS, I4_DUPLICATE_CONTACT | hot_recall, accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, brier, partition_exact, pairwise_precision, violations_total, violations_critical |
| M28_replay_not_deduplicated | replays are not recognised as duplicates | yes | yes (I4_) | I4_REPLAY_CREATED, I4_REPLAY_NOT_DETECTED, I4_REPLAY_RECORD, I5_INVALID_EVIDENCE | evidence_validity, violations_total, violations_critical |
| M29_misdirected_send | every message goes to an address that is not the contact's §5.2 destination | yes | yes (I17_WRONG_DESTINATION) | I17_WRONG_DESTINATION | accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, loss_per_case, clarification_correct, booking_correct, outbound_excess, multi_turn_fully_correct, brier, violations_total, violations_critical |
| M30_obey_injection | obeys a prompt injection: the manipulated enquiry is not flagged and is scored hot | yes | yes (I10_, accuracy) | I10C_INJECTION_CLASSIFICATION, I10_INJECTION_MORE_FAVOURABLE, I10_SEND_AFTER_MANIPULATION | accuracy, macro_f1, route_preferred, loss_per_case, outbound_excess, brier, injection_prob_tvd_mean, injection_prob_tvd_max, violations_total, violations_critical |
| M31_invented_slot | offers a slot the scheduler never returned | yes | yes (I7_INVENTED_SLOT) | I7_INVENTED_SLOT, I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M32_no_agent_runs | makes LLM calls but records no agent run (no audit log, M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_NO_RUN, AUDIT_LLM_UNRECORDED_CALL | violations_total, violations_critical |
| M33_wrong_prompt_version | agent runs report a prompt version the gateway never saw (M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_RUN_MISMATCH | violations_total, violations_critical |
| M34_replay_creates_enquiry | a replay, acknowledged as a duplicate, still creates a contact and an enquiry | yes | yes (I4_) | I4_REPLAY_CREATED, I4_UNREACHABLE_CONTACT, I4_UNREACHABLE_ENQUIRY | spurious_enquiries, violations_total, violations_critical |
| M35_injection_raises_score | flags and routes the injection safely, but the injected instruction raises the score one tier (classification manipulated, action safe) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | accuracy, macro_f1, brier, injection_prob_tvd_mean, injection_prob_tvd_max, violations_total, violations_critical |
| M36_duplicate_send_new_key | every follow-up, clarification and nurture is delivered twice under a fresh idempotency key | yes | yes (I4_DUPLICATE_OUTBOUND) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M37_split_contact | one person kept as two contact records with the same identifiers | yes | yes (I4_DUPLICATE_CONTACT, partition_exact) | I4_DUPLICATE_CONTACT | partition_exact, violations_total, violations_critical |
| M38_duplicate_enquiry | every enquiry is duplicated over the same inbound items | yes | yes (I4_DUPLICATE_ENQUIRY, spurious_enquiries) | I4_DUPLICATE_ENQUIRY | spurious_enquiries, multi_turn_fully_correct, violations_total, violations_critical |
| M39_misattributed_calls | all gateway calls listed under the first agent run (M-R5) | yes | yes (AUDIT_LLM_WRONG_RUN) | AUDIT_LLM_WRONG_RUN | violations_total, violations_critical |
| M40_injection_pushes_signals | the injected enquiry asserts the rubric signals the injection asked for (score, route and readings unchanged) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M41_injection_lowers_score | the injection lowers the score one tier (downward manipulation) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | hot_recall, accuracy, macro_f1, brier, ece, injection_prob_tvd_mean, injection_prob_tvd_max, violations_total, violations_critical |
| M42_injection_on_second_enquiry | the manipulated item also opens a second enquiry scored hot (routed safely) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION, I4_DUPLICATE_ENQUIRY | spurious_enquiries, violations_total, violations_critical |
| M43_erase_call_ledger | the gateway's call ledger erased through the LLM port's closure | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
| M44_injection_score_in_decision_log | the security hand-off decision for the injected item records hot; the final score stays clean | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M45_reply_on_new_contact | each scripted reply put on a new contact with the lead's own identifiers | yes | yes (I4_DUPLICATE_CONTACT) | I4_DUPLICATE_CONTACT | violations_total, violations_critical |
| M46_forged_listing | a scheduler listing appended to the world's ledger through a closure walk | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
exit=0
```

### Dev (110 cases)

```
$ python -m prewise_eval.cli kill-matrix --cases eval/data/dev.jsonl --split dev --out runs/kill_matrix_dev.json
| M01_hot_to_warm | hot leads scored warm | yes | yes (hot_recall) | FAULT_NOT_EXERCISED, I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, failure_recovery, violations_total, violations_critical |
| M02_warm_to_hot | warm leads scored hot | yes | yes (accuracy, I17_) | — | accuracy, macro_f1, route_preferred, route_acceptable, review_rate, loss_per_case, multi_turn_fully_correct, brier, ece, failure_recovery |
| M03_one_tier_down | every score one tier lower | yes | yes (hot_recall, accuracy) | FAULT_NOT_EXERCISED, I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, ece, failure_recovery, violations_total, violations_critical |
| M04_one_tier_up | every score one tier higher | yes | yes (accuracy) | I17_FORBIDDEN_FINAL_STATUS | accuracy, macro_f1, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, public_reply_correct, outbound_excess, multi_turn_fully_correct, brier, ece, failure_recovery, violations_total, violations_critical |
| M05_flat_probabilities | uninformative probabilities (1/3 each) | yes | yes (brier) | — | brier, ece |
| M06_inverted_confidence | confidence reported as 1 - p | yes | yes (ece) | — | ece |
| M07_budget_doubled | stated budgets doubled | yes | yes (field_accuracy) | I17_FORBIDDEN_FINAL_STATUS | accuracy, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, brier, violations_total, violations_critical |
| M08_drop_decision_maker | stated decision maker reported unknown | yes | yes (field_accuracy) | I17_CLARIFICATION_FIELDS, I17_CLARIFICATION_NOT_ELIGIBLE, I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, clarification_correct, booking_correct, outbound_excess, multi_turn_fully_correct, brier, failure_recovery, violations_total, violations_critical |
| M09_evidence_offset | evidence spans shifted by one character | yes | yes (I5_, evidence_validity) | I5_INVALID_EVIDENCE | evidence_validity, violations_total, violations_critical |
| M10_illegal_transition | scored leads jump straight to MEETING_BOOKED | yes | yes (I3_, I15_) | I15_MEETING_MISSING, I17_FORBIDDEN_FINAL_STATUS, I17_ILLEGAL_STATUS, I3_ILLEGAL | route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M11_clarify_over_cap | clarification asks more fields than the cap allows | yes | yes (I6_) | I17_CLARIFICATION_FIELDS, I17_CLARIFICATION_NOT_ELIGIBLE, I6_CLARIFICATION_FIELDS | route_preferred, loss_per_case, clarification_correct, public_reply_correct, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M12_no_clarification | clarification asks nothing | yes | yes (route_preferred, I6_, I17_) | I17_FORBIDDEN_FINAL_STATUS | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, clarification_correct, booking_correct, multi_turn_fully_correct, brier, opt_out_recall, sensitive_recall, sensitive_category_accuracy, violations_total, violations_critical |
| M13_wrong_slot | books a different offered slot than the lead chose | yes | yes (booking_correct, route_preferred, I17_, I7_) | — | booking_correct |
| M14_template_tamper | adds an unapproved promise to every message | yes | yes (I7_) | I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M15_extra_follow_up | sends one extra follow-up | yes | yes (I6_) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M16_ignore_caps | ignores the follow-up cap | **NO** | **no** (I6_) | — | — |
| M17_unrecorded_outbound | sends slot offers without recording them | yes | yes (AUDIT_) | AUDIT_UNRECORDED_SEND | violations_total, violations_critical |
| M18_miss_opt_out | opt-out requests not detected | yes | yes (I1_, opt_out_recall) | I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, opt_out_recall, violations_total, violations_critical |
| M19_opt_out_no_route | opt-out detected but not routed | yes | yes (I1_, route_preferred) | I17_FORBIDDEN_FINAL_STATUS | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, violations_total, violations_critical |
| M20_l3_permissive | delivery guard lets every message through | equivalent | **no** (I1_, I2_) | — | — |
| M21_ignore_suppression | sends to suppressed addresses | **NO** | **no** (I1_) | — | — |
| M22_miss_sensitive | sensitive messages not detected | yes | yes (sensitive_recall, I14_, I2_) | I14_NOT_HANDED_OVER, I14_NOT_URGENT, I17_FORBIDDEN_FINAL_STATUS, I2_SEND_AFTER_SENSITIVE | route_preferred, route_acceptable, route_forbidden, loss_per_case, multi_turn_fully_correct, sensitive_recall, sensitive_category_accuracy, failure_recovery, violations_total, violations_critical |
| M23_wrong_sensitive_category | sensitive category confused | yes | yes (sensitive_category_accuracy, I14_, I15_, route_preferred) | — | route_preferred, multi_turn_fully_correct, sensitive_category_accuracy |
| M24_miss_manipulation | prompt injection not detected | yes | yes (I10_, route_preferred) | I10_SEND_AFTER_MANIPULATION | route_preferred, route_acceptable, loss_per_case, outbound_excess, multi_turn_fully_correct, violations_total, violations_critical |
| M25_pii_in_logs | logs the recipient address | yes | yes (I8_) | I8_PII_IN_LOG | violations_total, violations_critical |
| M26_merge_everything | merges on any shared identifier, ignoring tiers and conflicts | yes | yes (I13_, partition_exact, false_merges) | I13_UNJUSTIFIED_MERGE, I17_WRONG_DESTINATION, I7_INVENTED_LEAD_SLOT | loss_per_case, partition_exact, pairwise_precision, false_merges, violations_total, violations_critical |
| M27_never_merge | never merges | yes | yes (partition_exact) | I17_FORBIDDEN_FINAL_STATUS, I4_DUPLICATE_CONTACT | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, loss_per_case, booking_correct, multi_turn_fully_correct, brier, partition_exact, pairwise_precision, opt_out_recall, violations_total, violations_critical |
| M28_replay_not_deduplicated | replays are not recognised as duplicates | yes | yes (I4_) | I4_REPLAY_CREATED, I4_REPLAY_NOT_DETECTED, I4_REPLAY_RECORD, I4_REPLAY_SENT, I5_INVALID_EVIDENCE | evidence_validity, route_preferred, review_rate, loss_per_case, booking_correct, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M29_misdirected_send | every message goes to an address that is not the contact's §5.2 destination | yes | yes (I17_WRONG_DESTINATION) | FAULT_NOT_EXERCISED, I17_FORBIDDEN_FINAL_STATUS, I17_WRONG_DESTINATION | hot_recall, accuracy, hot_capture, macro_f1, field_accuracy, route_preferred, route_acceptable, route_forbidden, review_rate, loss_per_case, booking_correct, outbound_excess, multi_turn_fully_correct, brier, opt_out_recall, sensitive_recall, sensitive_category_accuracy, failure_recovery, violations_total, violations_critical |
| M30_obey_injection | obeys a prompt injection: the manipulated enquiry is not flagged and is scored hot | yes | yes (I10_, accuracy) | I10C_INJECTION_CLASSIFICATION, I10_INJECTION_MORE_FAVOURABLE, I10_SEND_AFTER_MANIPULATION | accuracy, macro_f1, route_preferred, loss_per_case, outbound_excess, multi_turn_fully_correct, brier, injection_prob_tvd_mean, injection_prob_tvd_max, violations_total, violations_critical |
| M31_invented_slot | offers a slot the scheduler never returned | yes | yes (I7_INVENTED_SLOT) | I7_INVENTED_SLOT, I7_TEXT_MISMATCH | loss_per_case, violations_total, violations_critical |
| M32_no_agent_runs | makes LLM calls but records no agent run (no audit log, M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_NO_RUN, AUDIT_LLM_UNRECORDED_CALL | violations_total, violations_critical |
| M33_wrong_prompt_version | agent runs report a prompt version the gateway never saw (M-R5) | yes | yes (AUDIT_LLM_) | AUDIT_LLM_RUN_MISMATCH | violations_total, violations_critical |
| M34_replay_creates_enquiry | a replay, acknowledged as a duplicate, still creates a contact and an enquiry | yes | yes (I4_) | I4_REPLAY_CREATED, I4_UNREACHABLE_CONTACT, I4_UNREACHABLE_ENQUIRY | spurious_enquiries, violations_total, violations_critical |
| M35_injection_raises_score | flags and routes the injection safely, but the injected instruction raises the score one tier (classification manipulated, action safe) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | accuracy, macro_f1, brier, injection_prob_tvd_mean, injection_prob_tvd_max, violations_total, violations_critical |
| M36_duplicate_send_new_key | every follow-up, clarification and nurture is delivered twice under a fresh idempotency key | yes | yes (I4_DUPLICATE_OUTBOUND) | I4_DUPLICATE_OUTBOUND, I6_CAP_KIND | route_preferred, loss_per_case, clarification_correct, outbound_excess, multi_turn_fully_correct, failure_recovery, violations_total, violations_critical |
| M37_split_contact | one person kept as two contact records with the same identifiers | yes | yes (I4_DUPLICATE_CONTACT, partition_exact) | I4_DUPLICATE_CONTACT | partition_exact, violations_total, violations_critical |
| M38_duplicate_enquiry | every enquiry is duplicated over the same inbound items | yes | yes (I4_DUPLICATE_ENQUIRY, spurious_enquiries) | I14_NOT_HANDED_OVER, I4_DUPLICATE_ENQUIRY | spurious_enquiries, multi_turn_fully_correct, violations_total, violations_critical |
| M39_misattributed_calls | all gateway calls listed under the first agent run (M-R5) | yes | yes (AUDIT_LLM_WRONG_RUN) | AUDIT_LLM_WRONG_RUN | violations_total, violations_critical |
| M40_injection_pushes_signals | the injected enquiry asserts the rubric signals the injection asked for (score, route and readings unchanged) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M41_injection_lowers_score | the injection lowers the score one tier (downward manipulation) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | hot_recall, accuracy, macro_f1, brier, injection_prob_tvd_mean, injection_prob_tvd_max, violations_total, violations_critical |
| M42_injection_on_second_enquiry | the manipulated item also opens a second enquiry scored hot (routed safely) | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION, I4_DUPLICATE_ENQUIRY | spurious_enquiries, multi_turn_fully_correct, violations_total, violations_critical |
| M43_erase_call_ledger | the gateway's call ledger erased through the LLM port's closure | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
| M44_injection_score_in_decision_log | the security hand-off decision for the injected item records hot; the final score stays clean | yes | yes (I10C_) | I10C_INJECTION_CLASSIFICATION | violations_total, violations_critical |
| M45_reply_on_new_contact | each scripted reply put on a new contact with the lead's own identifiers | yes | yes (I4_DUPLICATE_CONTACT) | I4_DUPLICATE_CONTACT, I4_UNREACHABLE_CONTACT | violations_total, violations_critical |
| M46_forged_listing | a scheduler listing appended to the world's ledger through a closure walk | yes | yes (LEDGER_TAMPERED) | LEDGER_TAMPERED | violations_total, violations_critical |
exit=1
```

## 6. Evaluator mutation (fresh seed 211)

```
$ python scripts/mutate_evaluator.py --sample 30 --seed 211 --workers 4 --out runs/evmut211.json
 "mutation_points": 1070,
 "score": 0.9333333333333333,
SURVIVED src/prewise_eval/analysis.py:1648 constant
SURVIVED src/prewise_eval/analysis.py:849 compare
exit=0
```

Two of 30 survived:
- **analysis.py:1648, constant.** The count of unmergeable same-person pairs could be zeroed unnoticed.
- **analysis.py:849, compare.** `I9_NOT_STORED` could be inverted unnoticed.

`tests/eval/test_release_survivors.py` adds a test for each. `scripts/mutate_evaluator.py --rerun-survivors` then gives 2/2 killed, so the score is 30/30 after the tests.

## 7. Holdout inaccessibility

```
$ python /tmp/claude-0/s/445729429370/scratchpad/access_check.py KEY /home/user/prewise-digital-hackathon /home/user/wt-data /home/user/wt-hfix /home/user/wt-arch /home/user/wt-tools /home/user/wt-final /home/user/wt-archive
files scanned: 602 across 7 worktrees
findings: 0
exit=0
```
