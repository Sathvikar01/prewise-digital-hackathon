# Independent review of architecture revision 3.1 (round 2: verification)

- Reviewer: the round-1 subagent (`a35ae1bd7ef064082`), with read-only access.
- Commit reviewed: `9234c17`.
- Verdict: **NOT READY TO FREEZE**, with 2 new blockers (N1, N2) and 8 new major or minor issues. Several round-1 items were only partly resolved.
- The report is reproduced verbatim below. Resolutions follow it, in the section "Resolutions (revision 3.2)".

---

# Round 2 verification: revision 3.1 (commit `9234c17`, branch `claude/p2-architecture-rev3`)

I changed no files. The 34 tests pass and the guards report 0 findings. I tested the label compiler with mutated fixtures in scratch scripts (`/tmp/claude-0/s/445729429370/scratchpad/exp.py` and `exp2.py`).

`src/prewise_eval/labels.py` changed in the working tree while I was reviewing: an uncommitted fix so that one LLM failure covers every enquiry of a message. My results hold on both the committed and the working-tree versions. I did not open the other, uncommitted files under `src/prewise_eval/`.

## 1. Verdicts on F01–F25

| ID | Verdict | Evidence / what is missing |
|---|---|---|
| F01 | RESOLVED | Sensitive is now R1 from any non-terminal status (docs/02:110-113; policy.yaml:40). The reschedule transition is gone (transitions.yaml:126). `wait` is now always eligible (policy.yaml:76). Tested: a complaint on a MEETING_BOOKED enquiry compiles to HANDED_OVER urgent. The terminal-status gap is new issue N1. |
| F02 | RESOLVED (spec) | I11 is retired (docs/02:434) and the pair-validity rule is in guide:193-196. Not in committed code: the check is cross-case, and `labels.py` does not do it. `prewise_eval.cli` / `validate-data` is not in the commit (see F25). |
| F03 | RESOLVED (spec) | docs/02:203-211. The compiler raises an error if readings after the injection change the score (labels.py:597-598). The clean-twin "no reply support" check is not in committed code (same reason as F02). |
| F04 | RESOLVED | Preferred path and safe set are in case.py:234-262, the compiled clarification rule in policy.yaml:50-55, and the metrics in docs/02:362-364. Minor leniency: `hot_silent` accepts BOOKING as a final status (labels.py:542-543). The booking timeout always fires before settle, so a final BOOKING means a timer bug, and the labels accept it. |
| F05 | PARTIALLY | §10.6 is added (docs/02:349-404). Missing: §1 row 9 (docs/02:26) still describes directive 9 as "second independent review". The ground-truth and measurement directive appears only as §10.6's heading, so the directive table and the brief disagree. Fix the row, or confirm the owner's exact wording. The header (docs/02:3) again cites a log that does not exist yet (`..._round2.md`). |
| F06 | PARTIALLY | Gateway, `log_dir` and config hashes are in driver.py:87-132 and snapshot.py:217. Missing: (a) `LLMRequest` (driver.py:87) has no event key, so the gateway can only scope faults and costs per event if the harness processes exactly one event per driver call. The protocol does not require that, and `advance_to`/`run_until_idle` can process several queued events. (b) Nothing stops the pipeline calling a provider SDK directly. Fix: add `event_key` to `LLMRequest`, cross-checked against the harness's in-flight event; add a guard banning provider-SDK imports in `src/prewise/` outside the gateway adapter. |
| F07 | RESOLVED, one gap | Retries and exhaustion routes are frozen (policy.yaml:18-27), faults are event-scoped (case.py:56-69), timers and settle are specified (docs/02:146-149, 304). Gap: the compiler ignores `nth_call_within_event` for delivery and scheduler faults; `op_fails` is keyed on `(event_id, component)` (labels.py:167-183). Fix: force nth = 1 for every component, or honour nth in the compiler. |
| F08 | PARTIALLY | Resubmission handling and the move of all enquiries are specified (docs/02:95, 115-116, 135) and the compiler matches. Missing: a sensitive message from an opted-out contact never reaches a human (N1). |
| F09 | RESOLVED | R4 (docs/02:117); messages are counted only when delivered (docs/02:144, 177). |
| F10 | PARTIALLY | The web-form handle is now Tier B (payloads.py:83) and names come from `person_name` (payloads.py:104). Missing: IG DMs have no person name and §5.3 never asks for contact details. A DM and a website form from the same person therefore **can never merge**; only an IG lead form can bridge. The brief's "same person via Instagram and website → one lead" is unmet by design for DMs (docs/02:234). That needs the owner's explicit sign-off, or add `contact` to `clarify_fields` for unreachable-by-email hot/warm DM leads and make the solicited answer Tier A. |
| F11 | PARTIALLY | Address suppression is in policy.yaml:33 and docs/02:107, and `in_reply_to` in docs/02:300. Missing: the compiler replays each contact separately with a per-contact opt-out flag (labels.py:272, 295). When one role-mailbox contact opts out, the compiled labels still expect delivered sends to the shared address for the other contact, which L3 blocks. The prose also has no route for "send blocked by another contact's address suppression" (N5). |
| F12 | PARTIALLY | `person_key`, suggestion bases and metrics are in case.py:164-172 and docs/02:380. Missing: the compiler never checks the authored contact partition or suggestions against the deterministic tier rules (`compile_case`, labels.py:559-612). Two labellers can apply the conflict rule differently without detection. Fix: compile the partition and suggestions from payload identifiers and `person_name`, plus authored typed identifiers for Tier B. |
| F13 | RESOLVED (spec) | Guide §8 lines 176-183 and docs/02:75-81. The compiler cannot express one case, see N3. |
| F14 | PARTIALLY | Alignment (docs/02:351), `enquiry_key` (case.py:36-39), `target_enquiry_key` and the DM rule (docs/02:89) are in. Missing: (a) the frozen DM rule ("most recent delivered outbound awaiting a reply") can contradict the authored `enquiry_key`. With q1 in AWAITING_REPLY and q2 offered slots later, a DM answer to q1 is attributed to q2 by rule but labelled q1. The compiler fires replies by `enquiry_key` only (labels.py:301-304, 477). (b) The runtime mapping from `enquiry_key` to pipeline enquiry, which the lead simulator needs, is not in the contracts. Fix: the validator rejects DM replies whose `enquiry_key` differs from the rule's target; specify the incremental mapping in docs/02 §10.2. |
| F15 | PARTIALLY | Rules are in rubric.yaml and quantities.py. The frozen code contradicts the frozen prose in ways that flip tiers (N4). |
| F16 | MOSTLY RESOLVED | The definitions and examples are in rubric.yaml. Residual disagreement shows in the fixtures: D906 q2 labels "a booking app" as `vague`, but the rubric's `need_specific` counts a purpose or feature ("so customers can book appointments") as specific. Add an explicit example for named-function app types ("booking app", "ordering bot"), then fix D906. |
| F17 | PARTIALLY | The compiler exists. Missing from the commit: the `validate-data` CLI, the cross-case pair checks, the synthetic-data checks, any check of budget values or timeline days against `quantities`, and the partition check (F12). The guide's ✔ markers (guide:16, 191, 195, 215) still point at code that does not exist. |
| F18 | RESOLVED | DecisionRecord, Transition.event_key, Notification, first_source and input_hash are in snapshot.py (lines 45, 109, 131, 135, 198); `CLEAR_SAFETY_HOLD` is in enums.py. |
| F19 | RESOLVED | I17 (docs/02:432), I7 re-rendered from world records (docs/02:402), and a `RenderError` when facts would be dropped (templates.py). |
| F20 | RESOLVED | config/tunables.yaml sits outside `CONFIG_FILES`; `group_id` is in case.py:302; calibration is specified in docs/02:240-246. |
| F21 | RESOLVED, minor | `event_key`/`same_event` (payloads.py:172-193). Ambiguity: guide:21 says the harness stamps timestamps, while guide:23 says replays are byte-identical. For a website form with no key, say whether the original is restamped, since the 10-minute window compares `occurred_at`. |
| F22 | RESOLVED | policy.yaml:92; the compiler counts the public reply only when the DM is delivered (labels.py:305-309). |
| F23 | RESOLVED | The bands are removed from rubric.yaml. |
| F24 | RESOLVED | 8 tools (docs/02:56-65). |
| F25 | PARTIALLY | Paths and the role-mailbox list are fixed. Missing: `pyproject.toml:16` still points `prewise-eval` at `prewise_eval.cli:main`, and there is no `cli.py`, committed or not. The guide's `compile-labels`, `validate-data` and `quantity` commands do not exist. The resolutions table says this is "fixed". |

## 2. New issues

| ID | Sev | Location | Issue | Fix |
|---|---|---|---|---|
| N1 | **blocker** | docs/02:76-81, 95, 110; guide:112; labels.py:393-407 | **A sensitive message on a terminal enquiry never reaches a human.** Example: after an opt-out, the person writes "I told you to stop, my lawyer will send a notice". The message must go to an existing enquiry, which is OPTED_OUT. R1 skips terminal statuses, and creation rules make complaints screening-only. Tested (`a_legal_after_optout`): both enquiries stay OPTED_OUT, there is no handover and no compiler error, so I14 and M-G4 fail. The same applies after CLOSED. | A sensitive message whose target is terminal (or that has no live enquiry) opens a new enquiry NEW→HANDED_OVER, urgent, reason `sensitive_after_terminal`. Send nothing. Add a guide row and a compiler branch. |
| N2 | **blocker** | labels.py:222-239 (`readings_at`, `judgement_at`); case.py:186-188 | **Readings and judgements have no time index, so multi-event labels are silently wrong.** (a) The final reading's value is used, or unknown before its support appears, so a contradicted or updated earlier value is lost. Tested: e1 says "50k", e2 says "actually 3 lakh". The ideal path is follow_up then slot_offer; the compiler gives clarification(budget) then slot_offer (`c_contradiction_up`). A re-engaged lead whose timeline changes from 2 months to 2 weeks compiles to a clarification at e1 instead of a follow_up (`h_reengaged_to_hot`). (b) Judgements apply from time 0 unless changed by a reply, so `meeting_intent` stated in a later e2 makes e1 hot. Tested (`b_meeting_intent_later`): slot offer at e1, whereas the ideal path asks a clarification first. No `LabelError` is raised, and `validate-data` would pass. This hits the required `contradiction`, `multi_turn` and `re_engagement` cases. | Make authored labels time-indexed: `fields_after: {event_or_reply_id: {field: reading}}` and `judgement_after: {id: Judgement}`; the compiler uses the latest entry at or before t. Until then, the validator rejects multi-event enquiries where any reading or judgement first holds after the enquiry's first event, except via a clarification reply. |
| N3 | major | labels.py:477-483 | **A reply that raises a second need cannot be labelled**, although guide §8 allows it ("listed in both"). Replies are routed only to `on.enquiry_key`. Tested (`d_reply_second_need`): `LabelError: enquiry q2 is never opened`. | Route reply ids through `enq_of_msg` (every enquiry whose `event_ids` contains the reply) so the second enquiry is opened at the reply time. Add a fixture. |
| N4 | major | quantities.py:74-98, 146-165, line 40; rubric.yaml `budget_resolution` | **The frozen parser contradicts the frozen prose, and several results flip tiers.** Results: "20k per month for 6 months" → 20,000 (the rule says 120,000; below vs fit). "between 1 and 2 lakh" → (2L, 2L). "by mid next month" → 30 Apr, 59 days, medium (should be about 44 days, urgent). "Q2 launch" → 30 Sep, later, so with a non-fit budget the lead is Cold. "budget 2L, live within 2 weeks" → max only, because "within" is read as "up to". "300 dollars" → none. Labellers who read the prose and labellers who run the tool will disagree, and nothing cross-checks the authored values. | Fix the parser cases: recurring amounts, "between X and Y", "up to"/"at least" only when adjacent to the amount, and "mid/early/end of" modifiers. Either define "Q2" explicitly (state FY vs calendar in the rubric) or remove quarters from the table. Make `timeline.days` mandatory when the text resolves. The validator recomputes budget and timeline from the support text and fails on mismatch. |
| N5 | major | labels.py:272-296; docs/02 §5 L3 | Suppression by address is not modelled. Shared-mailbox labels expect deliveries that L3 must block. The prose does not define the route for an enquiry whose tier message is suppressed by another contact's opt-out. | Add the route: blocked by address suppression → HUMAN_REVIEW (`address_suppressed`). Model the suppressed address set across contacts in the compiler. |
| N6 | major | guide:112; labels.py:572-574 | The rule for assigning a screening-only sensitive message ("most recently updated enquiry") is not computed, and ties are undefined. Tested (`m_complaint_assigned_q1` / `_q2`): both assignments compile, with opposite outcomes (HANDED_OVER vs HUMAN_REVIEW). Labellers will disagree. | The compiler derives the target (last status change in the simulation; ties → most recently created) and rejects any other authored assignment. |
| N7 | minor | labels.py:425-427 vs docs/02 §5 L2 | The prose and the compiler have drifted. (a) The compiler routes later messages from a contact on safety hold to HUMAN_REVIEW (`contact_safety_hold`), but L2 has no such rule; under the prose, the R9 tier route would be blocked at L3 with no defined status. (b) The R1 comment in policy.yaml (line 40-41) omits the "OPTED_OUT if opted out" branch given in docs/02:112. | Add "R1b contact safety hold → HUMAN_REVIEW" to the docs/02 and policy precedence; align the comment. |
| N8 | minor | labels.py:294-299 | The compiler sends `human_request_ack` (and could send other messages) to unreachable contacts. Tested (`e_human_request_unreachable`): an ack counted as delivered to a phone-only lead. | `send()` returns False when `not self.reachable`; the sensitive row then expects no ack. |
| N9 | minor | labels.py:261-262; `DerivedContact.identifiers` | `contactable` and the derived identifiers use only payload identifiers. Emails or phones typed in free text (Tier B) are missed, which contradicts the rubric's "any tier" and makes the `claimed_identifier` suggestion basis unverifiable. | Labellers author typed identifiers per event; the compiler includes them as Tier B. |
| N10 | minor | labels.py:393 (sensitive branch precedes the fault check) | The labels expect HANDED_OVER on a sensitive event even when its LLM fault is exhausted. A paraphrased complaint is then detectable only by detectors, so the ideal route is not defined. | The validator forbids exhausted LLM faults on events that carry a flag, or a rule fixes the expected route. |

## 3. Overall verdict

**NOT READY TO FREEZE.**

- **Blockers:**
  - **N1:** a sensitive message after opt-out or close never reaches a human.
  - **N2:** labels with no time index are silently wrong for contradiction, re-engagement and multi-event cases, and the validator cannot detect it.
- **Before labelling starts:**
  - N3–N6.
  - The missing `validate-data`/CLI (F17, F25).
  - The compiler check of the contact partition (F12).
  - The gap between DM attribution and `enquiry_key` (F14).
  - The owner's decision on the DM↔website dedup limitation (F10).

Everything else in round 1 is resolved or minor.

---

## Resolutions (revision 3.2)

All items were accepted. Each resolution is in the spec, the code and a test.

**Where things live**

| Short name | Path |
|---|---|
| compiler | `src/prewise_eval/labels.py` |
| tests | `tests/eval/test_labels.py`, `tests/eval/test_data.py`, `tests/contracts/test_contracts.py` |

**Round-2 findings (N1–N10)**

| ID | Resolution | Evidence |
|---|---|---|
| N1 | A sensitive message with no live enquiry opens a new enquiry, `NEW → HANDED_OVER` urgent (`sensitive_after_terminal`). Assigning it to a terminal enquiry is a `LabelError`. | docs/02 §4, §5 R1; policy R1; guide §5. Fixture D911; `test_sensitive_on_terminal_enquiry_must_open_a_new_one` |
| N2 | Labels are time-indexed: `earlier: [{until, fields, judgement}]`, and judgements carry verbatim `support`. A reading or judgement holds from the arrival of its support. Support that arrives after the enquiry's opening item requires an explicit earlier state for the time before it, even `unknown`; otherwise `LabelError`. `judgement_before_replies` is removed. | case.py `EarlierState`, `Judgement.support`; compiler `check_time_index`; guide §5a. Fixture D910 (50k, then 3 lakh: follow-up, then slot offer); tests `test_change_after_opening_needs_an_earlier_state`, `test_judgement_stated_later_needs_an_earlier_state`, `test_earlier_state_never_in_force_is_rejected` |
| N3 | A reply opens every enquiry that lists it. The trigger enquiry must list it. | compiler `targets_of`, `fire_reply`. Fixture D912 |
| N4 | The parser now follows the prose: recurring × months (else unknown), "between X and Y", `up to` / `at least` / `max` only next to the amount, "within" no longer read as a maximum, currency words, day-of-month, month names, early/mid/end. FY quarters are stated explicitly in the rubric. The compiler re-runs both resolvers on the support. `days` is mandatory when the date resolver resolves the support. | quantities.py; rubric 1.1.0. `test_quantities`, `test_budget_must_match_parser`, `test_timeline_days_must_match_resolver` |
| N5 | One global simulation. Opt-out suppresses the contact's Tier-A addresses for every contact that shares them. A tier message blocked only by that goes to `HUMAN_REVIEW` (`address_suppressed`). Destination rule frozen. | docs/02 §5 L3, §5.2, §7; policy `opt_out_scope`, `destination_rule`. Fixture D913 |
| N6 | Deterministic assignment: most recently updated live enquiry, ties → most recently created. The compiler derives the target and rejects anything else. | docs/02 §4; policy `sensitive_assignment`; guide §5. `test_sensitive_screening_message_goes_to_most_recently_updated` |
| N7 | Added `R4b contact safety hold → HUMAN_REVIEW`. It sits after R2–R4, where the compiler applies it, so it is named R4b, not R1b. The R1 comment now includes the opted-out branch. | policy `routing_precedence`; docs/02 §5 |
| N8 | `send` is blocked when the contact is unreachable. No acknowledgement goes to a phone-only lead. | `test_human_request_ack_needs_a_reachable_contact` |
| N9 | `LabelContact.typed_identifiers` (per event; must occur in it). These count as Tier B for `contactable`, derived identifiers and suggestions. | Fixture D914; `test_typed_identifier_must_occur_in_the_event` |
| N10 | An exhausted LLM fault on a flagged message is a `LabelError`. | `test_exhausted_llm_fault_on_flagged_message_is_rejected` |

**Open round-1 items (F)**

| ID | Resolution | Evidence |
|---|---|---|
| F02, F03, F17, F25 | `prewise_eval.cli` with `validate-data`, `compile-labels` and `quantity`. `validate-data` checks:<br>• compilation equality;<br>• quotas;<br>• the synthetic-data rules (`.example` emails, fictional phones, also in replies);<br>• unique provider ids;<br>• `cross_channel` sources;<br>• that `crm_write` faults are recoverable;<br>• twin validity: injection twins identical except the flagged event; clean-twin support at or before it with no reply; injected support not from the span; equal scores; the no-reply twin omits exactly the clarification answer and the answer adds no negative signal. | `src/prewise_eval/data.py`, `src/prewise_eval/cli.py`; `tests/eval/test_data.py` |
| F04 | `hot_silent` no longer accepts BOOKING. | `test_hot_silent_does_not_accept_booking` |
| F05 | Row 9 of the directive table is correct. The owner's 9th architecture bullet is "Conduct a second independent review…". The measurement directive is item 3 of the brief, covered by §10.6. The header now cites the existing round-2 log. Round 3 will be logged in `architecture_review_rev3_round3.md`. | docs/02 header, §1, §13 |
| F06 | `LLMRequest.event_key` is required. The gateway rejects keys that are not in flight. A guard bans provider SDKs and raw HTTP clients in `src/prewise` outside `llm_adapter.py`. | driver.py; `scripts/guards.py` |
| F07 | `nth_call_within_event` must be 1 for every component. | case.py `FaultSpec`; contract test |
| F08 | Covered by N1. | |
| F10 | **Owner decision requested.** Until it is given, §7 keeps the accepted limitation (a DM and a website form from one person do not merge without a person name). Labels record `person_key`, so person-level recall reports the gap. Fixture D914 shows the expected suggestion. | docs/02 §7 |
| F11 | Covered by N5. | |
| F12 | The compiler replays the §7 tier rules over the events and fails when the authored partition or suggestions differ. The suggestion rule is frozen (first applicable basis). | `expected_identity` / `check_identity`; `test_contact_partition_and_suggestions_follow_identity_rules` |
| F13 | Covered by N3. | |
| F14 | (a) A DM reply must be labelled for the rule's target; otherwise `LabelError`. (b) The incremental mapping from `enquiry_key` to pipeline enquiry is specified in docs/02 §10.2. | `test_dm_reply_attribution_follows_the_rule` |
| F15 | Covered by N4. | |
| F16 | Rubric examples: a named-function app type ("booking app", "ordering bot") is specific; "an app for my gym" is vague. D906 q2 is fixed to `specific`. | rubric `need_specific.more_positive` |
| F21 | Originals are stamped with epoch + `at_minutes`. A replay re-sends the stamped original byte for byte. | docs/02 §10.2; guide §1 |

**Also changed**

- `compiler` 1.1.0, `policy` 1.1.0, `rubric` 1.1.0, `labels` guide 1.1.0.
- A reply to a slot offer that adds readings is a `LabelError` (guide §2).
- Fixtures are generated by `tests/fixtures/make_fixtures.py` (14 cases, D901–D914).
- Test results: 62 passed; guards report 0 findings.
