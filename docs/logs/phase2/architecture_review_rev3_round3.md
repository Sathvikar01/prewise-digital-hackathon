# Independent review of architecture revision 3.2 (round 3: verification)

- Reviewer: the round-1 and round-2 subagent (`a35ae1bd7ef064082`), with read-only access.
- Commit reviewed: `97753dc`.
- Verdict: **NOT READY**, with no blockers, 3 major issues (R3-1 to R3-3) and 9 minor issues (R3-4 to R3-12). The reviewer proposed a targeted re-check of R3-1 to R3-3 after the fix, rather than another full round.
- The report is reproduced verbatim below. Resolutions follow it, in the section "Resolutions (revision 3.3)".

---

# Architecture review rev 3, round 3: verification of rev 3.2 (commit 97753dc)

**Verdict: NOT READY.** There are no blockers. Both round-2 blockers are fixed: N1 fully, N2 enough that the main silent-mislabel paths now raise errors. Three major issues remain, and each touches code or label semantics that the freeze fixes in place:
- R3-1: unfired scripted replies are ignored, and a `need_detail` upgrade is applied from the start.
- R3-2: the frozen resolvers still contradict the rubric prose, and the compiler forces the resolver's answer, which flips tiers.
- R3-3: a missing typed identifier goes undetected.

All three are small fixes. Rev 3.3 needs only a targeted re-check of these items, not another full round.

**Baseline**
- `pytest`: 62 pass.
- `guards.py`: 0 findings.
- `prewise-eval validate-data tests/fixtures/cases.jsonl --no-quota`: 0 problems.
- `compile-labels --check`: 0 changed.
- Working tree unchanged.
- Mutation scripts are in `/tmp/claude-0/s/445729429370/scratchpad/`: `r3a.py` to `r3g.py` and `r3q.py`, with shared harness `r3h.py`.

## 1. Round-2 items

| ID | Verdict | Evidence |
|---|---|---|
| N1 | RESOLVED | D911 compiles to q2 NEW→HANDED_OVER, urgent, nothing sent. Mutations: assigning e3 to OPTED_OUT q1 → `LabelError ... must open a new enquiry`; leaving e3 unassigned → `not assigned to any enquiry`; recategorising as human_request after opt-out → no ack sent. Remaining naming gap: see R3-4. |
| N2 | PARTIALLY | **Caught:** contradiction (D910 with no earlier state → error), late meeting intent (earlier judgement dropped → error), an earlier state never in force, and reply support that never arrives (labels.py:600-637). **Not caught:** (a) `need_detail` has no support or time index, so a vague→specific upgrade from a later item applies from the opening item (R3-1); (b) a judgement that is withdrawn later (exploring at e1, gone at e2) needs an earlier state by prose only (guide §5a), and the compiler cannot detect the omission. |
| N3 | RESOLVED | D912: r1 answers q1 and opens q2, which gets its own clarification (labels.py:545-558 via `targets_of`). |
| N4 | PARTIALLY | All six round-2 examples now resolve per the prose. New contradictions flip tiers, and the compiler enforces the resolver's result (R3-2). |
| N5 | RESOLVED | One global simulation with a shared suppressed set (labels.py:199, 470-472). D913 compiles to q2 HUMAN_REVIEW (`address_suppressed`), with that row in the guide's §6 table and safe set. |
| N6 | RESOLVED, one gap | Rule derived and enforced (labels.py:428-448). Assigning to q1 when the rule gives q2 → error; a screening-only new enquiry while one is live → error. Gap: a tie between enquiries that one message created and updated (R3-5). |
| N7 | RESOLVED | Compiler order (labels.py:497-517): terminal → R2 human-owned → R3 `was_opted_out` → R4b hold (line 507) → R5 → R6. This matches policy.yaml:43-49 and docs/02 §5. R4 (unconfirmed opt-out) is correctly absent: labels carry only confirmed opt-outs. The R1 comment now includes the opted-out branch. |
| N8 | RESOLVED | `send()` returns "blocked" with no destination (labels.py:350-352). Phone-only human_request: HANDED_OVER, 0 outbound. |
| N9 | RESOLVED | Typed identifiers are validated against the event text (labels.py:244-249) and count for `contactable` and suggestions. Omission is undetected (R3-3). |
| N10 | RESOLVED | labels.py:762-765. |
| F02 | RESOLVED, minor gaps | data.py:77-133 implements twin checks. Gaps: the no_reply twin's readings are not compared with the with_reply twin's earlier state, and nothing checks that the dropped reply actually fires (R3-1). |
| F03 | RESOLVED | data.py:109-119: clean support at or before the injection, injected support not from the span, scores equal. |
| F04 (minor) | RESOLVED | `hot_silent` safe set is [HUMAN_REVIEW, HANDED_OVER] (D904). |
| F05 | RESOLVED | Accepted on the owner's confirmation of the row 9 wording. I cannot verify the owner's text myself. The header cites existing logs. |
| F06 | RESOLVED, minor residual | `LLMRequest.event_key` is required (driver.py:92). The SDK guard exists, with gaps (R3-10). |
| F07 | RESOLVED, minor residual | `nth_call_within_event` must be 1 (case.py:67). Ordering issue remains when one event makes several calls of the same component (R3-9). |
| F08 | RESOLVED | Via N1. |
| F10 | PARTIALLY (owner decision pending) | The limitation is documented honestly in docs/02 §7, and D914 shows the expected suggestion. The measurement flatters: docs/02:398 defines person-level dedup recall as same-`person_key` pairs "merged **or suggested**". The headline pairwise recall is measured against `labels.contacts`, which excludes these pairs by design. So no reported number shows the brief's "same person → one lead" shortfall (R3-7). |
| F11 | RESOLVED | Via N5. |
| F12 | RESOLVED, gap | `check_identity` recomputes the partition and suggestions. Probes behaved as specified: same email with different first names → 2 contacts plus `claimed_identifier`; "Ravi" vs "Ravi Shah" → merge; an identifier excluded after two names → 3 contacts with 3 suggestions; web `instagram_handle` vs DM sender → suggestion; same phone with one name missing → merge. The gap is R3-3. |
| F13 | RESOLVED | Via N3. |
| F14 | RESOLVED | DM rule enforced (labels.py:549-556; `test_dm_reply_attribution_follows_the_rule`). Mapping specified at docs/02:316. |
| F15 | PARTIALLY | Via N4 (R3-2). |
| F16 | RESOLVED | Rubric examples added; D906 q2 is now `specific`. |
| F17 | RESOLVED, minor | `validate-data` and the other commands exist and run. Two ✔ claims overstate: guide:199 "exactly one enquiry ✔" (R3-8), and "fictional phones, also in replies": data.py:177-180 checks only emails in replies. |
| F21 | PARTIALLY | Stamping is specified, but the prose contradicts the contract (R3-6). |
| F25 | RESOLVED | `.venv/bin/prewise-eval` exists, and `prewise_eval.cli:main` runs all three commands. |

## 2. New issues

| ID | Severity | Location | Finding | Fix |
|---|---|---|---|---|
| R3-1 | major | labels.py:816-855 (no unfired-reply check); labels.py:306-315 and case.py:188 (`need_detail` has no support) | **Authored replies that never fire are ignored silently, and a `need_detail` upgrade is applied from the start.** In the mutation ND2, a DM is hot except for a vague need. The clarification answer r1 adds the detail, and the label is final `need_detail: specific` with need support cited from e1. It compiles without error to slot_offer → hot_silent. The intended path (clarification, then route) disappears, and r1, though listed in `event_ids`, never fires. U1 (a 2nd slot-offer reply listed but never sent) and U3 (a reply to a nurture never sent) also compile silently. This is the canonical clarification scenario, and the no_reply twin check relies on the reply firing. | (1) Raise `LabelError` for any authored reply that never fires. (2) Rule plus check: when `need_detail` is `specific`, need `support` must cite the detail-bearing text, so the existing time-index check forces an earlier state when the detail arrives late. State in guide §5a that a withdrawn judgement needs an earlier state. |
| R3-2 | major | quantities.py:80 (`_PART`), 96 (`_ASAP`), 189/208 (recurring); labels.py:639-673 | **The frozen resolvers still contradict rubric prose on common phrasings, and the compiler forces the resolver's result, so tiers flip.**<br>• "live by mid-April" → 30 Apr (59 d, one_to_three_months); prose says the 15th (44 d, within_month). Labelling per the prose → `LabelError`; per the resolver → hot becomes warm (`r3g.py` Q1/Q2). Cause: the hyphen is not matched.<br>• "20k monthly for 6 months" → 20,000; prose says 120,000 (below vs fit). Labelling per the prose → `LabelError` (Q3).<br>• "Budget 2 lakh, launch in a month" or "within a month" → None: "a month" is read as a recurring cue, which also hurts the pipeline's `parse_quantity` tool.<br>• "not urgent, sometime in 6 months" and "jaldi nahi hai" → immediate: negation is ignored, and Hinglish is in scope. | Match `mid-`/`early-`/`end-`, accept "monthly" and "/month" as recurring cues, require "per/every/a" + month to be adjacent to the amount, and skip ASAP cues that are negated. Add every string above as a frozen regression test **before** the freeze: changing the resolvers afterwards changes labels. |
| R3-3 | major | labels.py:233-249; data.py | **An omitted typed identifier is not detected.** D914 with `typed_identifiers: []` and no suggestion compiles cleanly. The `claimed_identifier` suggestion and the `contactable` signal vanish, and two labellers who differ on this disagree undetected. That undermines F12/N9 for exactly the cross-channel duplicate class. | In validate-data (or the compiler), scan free text with the same email, phone and handle regexes. Fail when a match has no typed identifier, or require an explicit `ignored` entry. |
| R3-4 | minor | docs/02:85, policy.yaml:42, guide:133 vs labels.py:474-477 | `sensitive_after_terminal` is named as the route, but D911 q2 compiles to situation `sensitive`, reason `legal_threat`. The name appears in no derived label, and guide §6 has no row for it. | Emit it as the situation or reason for a new enquiry opened by R1, or remove the name from the prose. |
| R3-5 | minor | labels.py:430; docs/02 §4 tie rule | When the tied enquiries were created and updated by the same message (as in D906), the "most recent" enquiry is decided by label list order. Mutation M2: the complaint goes to q2 (situation `sensitive`, acceptable = HANDED_OVER only). A system that picks q1 instead puts q2 in HUMAN_REVIEW, which is a **forbidden** status for equivalent behaviour. | R1 hands over every enquiry tied for most recent; or add HUMAN_REVIEW to the `sensitive` safe set when tied. |
| R3-6 | minor | docs/02:319, guide:23 vs payloads.py:187-193, labels.py:183, 687 | The prose says a keyless form replayed more than 10 minutes later is a new event. But a byte-identical replay has the same `occurred_at`, so `same_event` always returns true, and the compiler ignores every replay. Files win, so the prose is wrong. A pipeline that follows the prose (keying on receive time) would be penalised. | Fix the prose (a replay is always a duplicate). If late re-submission is meant to be tested, stamp replays with their own `at_minutes` and model that in the compiler. |
| R3-7 | minor | docs/02:398 | Person-level dedup recall counts suggestions as hits, which hides the F10 limitation. | Report merge-only person-level recall next to merged-or-suggested, and count same-person pairs left unmerged by design. |
| R3-8 | minor | docs/02 §4, guide:199 vs D906, labels.py:766-769 | "The first message opens **exactly one** enquiry ✔" contradicts D906 (e1 opens q1 and q2) and the check, which tests "at least one". | Say "at least one". |
| R3-9 | minor | labels.py:269-277 | Faults keyed on (event, component) are order-dependent when one event makes several calls of a component. D906 with a delivery fault ×3 on e1: q1 → `delivery_failed`, q2 → follow-up sent. Reversing the delivery order is equally valid. The same applies to a DM plus a public comment reply. | Forbid delivery and scheduler faults on events that produce more than one delivery, or apply the fault to every call of that component in the event. |
| R3-10 | minor | scripts/guards.py:79-80, 108-111 | The ban list omits stdlib `urllib.request`, `http.client` and `socket`, and SDKs such as litellm, mistralai, cohere, groq and vertexai. Nothing stops production code from importing `llm_adapter` directly and bypassing `WorldPorts.llm`. | Extend the list, and ban imports of `llm_adapter` everywhere except the composition root. |
| R3-11 | minor | labels.py:222-231, 279-291 | Support is searched across the whole contact, so a reading may cite another enquiry's message that arrived before this enquiry opened, undetected. | Restrict support to the enquiry's own items, or to items up to its opening, and state the rule in the guide. |
| R3-12 | minor | quantities.py:92-139, 167-184 | Common phrasings resolve to None, so `days` and the bucket go unchecked: "next week", "end of the month", "by month end", "in a couple of weeks", "in a fortnight", "within 1.5 months", "by 15/04". Also: "next March" said in March → this March; bare numbers of 1,000 or more read as INR ("budget 1 lakh, 10 pages, 2000 products" → (2000, 100000)). | Add rules (or a rubric list) for these phrasings. Ignore bare numbers followed by a noun. |

## 3. Overall

**NOT READY.**
- **Must fix before freeze:** R3-1, R3-2 and R3-3. Each changes ground truth: compiled paths, forced field values, and suggestion labels.
- **Can be fixed in place with the freeze:** R3-4 to R3-12, which are prose alignment and minor checks.
- **F10:** still needs the owner's decision. Its documentation is honest; its metric is not yet (R3-7).
- **Rev 3.3:** if it fixes R3-1 to R3-3 with regression tests (the ND2, U1 and U3 mutations; the R3-2 strings; D914 without typed identifiers), a targeted re-check of those items is enough to declare READY TO FREEZE.


---

## Resolutions (revision 3.3)

All items were accepted. Each one is fixed in the code or the prose and, where the compiler or a resolver can check it, pinned by a regression test. Test names are in `tests/eval/test_labels.py`, `tests/eval/test_data.py`, `tests/contracts/test_contracts.py` and `tests/contracts/test_guards.py`.

| ID | Resolution | Regression test |
|---|---|---|
| R3-1 (1) | The compiler rejects any scripted reply that never fires on the preferred path. The injection test pair is now built from a scenario without replies (twins share replies, and a reply after the injection could not fire in the injected twin; guide §9). | `test_unfired_reply_is_rejected[U1, U3]`, `test_reply_support_requires_the_reply_to_fire` |
| R3-1 (2) | `need_detail: specific` needs `support["need_detail"]` (schema). It is time-indexed like the other judgements: before its support arrives the need counts as `vague`, so a detail given in the clarification answer needs an earlier state with `need_detail: vague`. Guide §4 and §5a; §5a also states that a withdrawn judgement needs an earlier state (not mechanically checkable, flagged for manual review). | `test_specific_need_requires_detail_support`, `test_late_need_detail_needs_an_earlier_state` (ND2 is rejected; with the earlier state it compiles to clarification, then hot) |
| R3-2 | Resolvers fixed: hyphenated `mid-`/`early-`/`end-`; `monthly`, `/month`, `per month`, `p.m.` recurring cues that must directly follow the amount; negated urgency cues ignored ("not urgent", "jaldi nahi hai"). Rubric prose (`rubric-1.2.0`) updated to match. | `test_timeline_resolver_round3`, `test_negated_urgency_is_not_immediate`, `test_budget_parser_round3` (every string in R3-2 and R3-12) |
| R3-3 | The compiler scans each event's free text for emails, phones (10 or more digits) and handles and rejects any not listed in `typed_identifiers` (unless it repeats a Tier-A identifier of the event). `TypedIdentifier.ignore` records one that is not the person's own; it takes no part in identity. Scripted replies may not carry identifiers. | `test_omitted_typed_identifier_is_rejected` (D914 without typed identifiers), `test_ignored_typed_identifier_is_excluded_from_identity`, `test_free_text_identifier_extraction` |
| R3-4 | A sensitive message that opens a new enquiry while the contact's earlier enquiries are all terminal now compiles to situation `sensitive_after_terminal` (same safe set as `sensitive`; guide §6 row). D911 q2 shows it. | `test_expected_situations` |
| R3-5 | "Most recent" now compares messages, not transitions (one tick per processed item). Enquiries still tied (opened and last changed by the same message) all receive the sensitive message, so either system choice is acceptable. The same tick change exposed the analogous DM-reply case: a DM reply is rejected as unsupported when several enquiries await replies sent for the same message. | `test_sensitive_screening_message_goes_to_most_recently_updated` (M2: D906 must list the complaint in both; D912 untied case), `test_dm_reply_attribution_follows_the_rule` |
| R3-6 | Prose fixed (docs/02 §10.2, guide §1–§2): a replay always carries the original's timestamp and is always a duplicate; a genuine re-submission is a new event with its own payload. | — (prose) |
| R3-7 | Person-level dedup is reported two ways: merge-only recall and merged-or-suggested recall, plus the count of same-person pairs kept apart by design (docs/02 §7 and §10.6; harness `aggregate.dedup`). | Harness branch, `tests/eval/test_oracle.py` |
| R3-8 | "Exactly one" replaced by "at least one" (docs/02 §4, guide §8). | — (prose) |
| R3-9 | A delivery or scheduler fault on an item that makes more than one operation of that component on the preferred path is rejected (guide §2). | `test_delivery_fault_on_multi_delivery_item_is_rejected` (reviewer's D906 delivery ×3) |
| R3-10 | Guards ban more SDKs (litellm, mistralai, cohere, groq, vertexai, together, replicate, huggingface_hub, ollama, transformers, langchain*, llama_index, websocket(s), pycurl, grpc) and stdlib network modules (`urllib.request`, `http.client`, `socket`, `ssl`, …). Only the composition root (`src/prewise/driver.py`) may import `llm_adapter`. | `tests/contracts/test_guards.py` (new) |
| R3-11 | Support must come from the enquiry's own items, or from the contact's items that arrived no later than the enquiry's opening item (guide §3). | `test_support_from_another_enquirys_later_message_is_rejected` |
| R3-12 | Resolver rules added: "this/next week" (its Sunday), "month end" / "end of the month", "a couple of" / "a few", "fortnight", fractional months (30 days per month), `DD/MM`, "next <month>" said in that month (following year), bare numbers followed by a counted noun ("2000 products") are not money. | `test_timeline_resolver_round3`, `test_budget_parser_round3` |
| F02 residual | `check_pairs` requires the no-reply twin's readings and judgement to equal the with-reply twin's state before the dropped answer; the dropped reply must fire (R3-1). | `test_no_reply_twin_must_keep_the_earlier_readings` |
| F17 residual | `validate-data` checks phone numbers in scripted replies against the fictional ranges, and rejects provider ids that contain a personal identifier (found by the harness's I8 log scan). | `test_fixtures_validate` |
| F10 | Unchanged: owner decision still pending. The metric is now honest (R3-7). | — |

**Versions after revision 3.3:** `rubric-1.2.0`, `policy-1.2.0`, `labels-1.2.0` (labelling guide), `label-compiler-1.2.0`. All fixtures recompiled; `validate-data` 0 problems.
