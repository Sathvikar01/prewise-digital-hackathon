# Independent review of architecture revision 3.3 (round 4: targeted re-check)

- Reviewer: the subagent from rounds 1 to 3 (`a35ae1bd7ef064082`), with read-only access.
- Commit reviewed: `6322b73`.
- Verdict: **READY TO FREEZE**, with 4 minor findings (R4-1 to R4-4) and no blockers or major issues.
- The report is reproduced verbatim below. The resolutions follow it.

---

# Architecture review rev 3 — round 4 (targeted re-check of revision 3.3, commit 6322b73)

**Verdict: READY TO FREEZE.** R3-1, R3-2 and R3-3 are resolved with regression tests; no blockers, no majors. Remaining items below are minor and can be handled in place post-freeze. F10 (DM↔website merge) remains an owner decision, which belongs to the human-approval step, not a contract defect.

**Method:** worktree `/home/user/wt-arch` at 6322b73 (clean status), no edits; mutations run from `/tmp/claude-0/s/445729429370/scratchpad/r4*.py`. pytest: 110 passed (72 + 38, 0 failed). guards.py: 39 tracked files, 0 findings. validate-data on fixtures: 14 cases, 0 problems; compile-labels --check: 0 changed. All 14 fixtures recompile with expected situations (D911 q2 now `sensitive_after_terminal`).

## 1. Round-3 must-fix items

| ID | Status | Evidence |
|---|---|---|
| R3-1 (1) unfired replies | RESOLVED | `compile_case` in labels.py rejects scripted replies that never fire. My U1 (2nd slot-offer reply) and U3 (reply to an unsent nurture) mutations are pinned by `test_unfired_reply_is_rejected`. The injection pair was rebuilt from D904 (no replies); guide §9:222 states the constraint. |
| R3-1 (2) need_detail | RESOLVED | case.py `Judgement._support` requires `support["need_detail"]` when need_detail is specific. `_J_BEFORE_SUPPORT` makes it vague before support. ND2 mutations: detail cited from r1 with no earlier state → `LabelError: q1.need_detail: first supported by r1…`; with earlier state `{until: r1, need_detail: vague}` → clarification → slot_offer (intended path); specific mis-cited to e1 text → caught by unfired-reply check (r1 never fires); earlier state without a judgement → error. Withdrawn judgement is prose-only (guide §5a), acceptable. |
| R3-2 resolvers | RESOLVED | All round-3 strings now agree with rubric-1.2.0 prose: "mid-April" → 15 Apr (44 d); "20k monthly for 6 months" → 120k; "Budget 2 lakh, launch in a month" → 200k; "not urgent, sometime in 6 months" → 184 d; "jaldi nahi hai" → None; "next March" → 2027; "2000 products" → not money; week/month-end/fortnight/couple/few/1.5 months/DD/MM. Pinned by `test_timeline_resolver_round3`, `test_budget_parser_round3`, `test_negated_urgency_is_not_immediate`. |
| R3-3 typed identifiers | RESOLVED | D914 without typed identifiers → `LabelError: e1: typed email … is not labelled`; phone with/without +91 and in website form message text caught; `ignore: true` drops the identifier from identity; a reply carrying an identifier is rejected. Tests `test_omitted_typed_identifier_is_rejected`, `test_ignored_typed_identifier_is_excluded_from_identity`. |

## 2. Spot-checks

| ID | Status | Evidence |
|---|---|---|
| R3-5 ties | RESOLVED | Per-item ticks (`item_tick`). D906 + complaint on e2: listing only q2 → `LabelError … tied … assign it to all of them`; both listed → both HANDED_OVER (either system choice acceptable). DM reply with several enquiries awaiting replies from the same message → rejected. |
| R3-9 fault rule | RESOLVED | Delivery ×3 on D906 e1 (two follow-ups) → rejected; delivery recoverable ×1 on D907 (DM + public) → rejected. ×3 on D907 accepted, which is correct because the order is fixed: docs/02:185 allows the public reply only after the DM is delivered for the same event. |
| R3-11 support restriction | RESOLVED | `allowed_items` = own items plus the contact's items no later than the opening item. q2 citing a later q1-only message → "comes only from messages of another enquiry". D912 q2 citing its own opening reply compiles (control). |
| R3-10 guards | RESOLVED (residual minor) | Flagged in scratch trees: `urllib.request` (all import forms), `http.client`, `socket`, `__import__('anthropic')`, listed SDKs, and `llm_adapter` imported outside the composition root. Not flagged (R4-1): `asyncio.open_connection`, `subprocess`/`os.system` with curl, aliased or computed `import_module`, `pip._vendor.requests`. |
| R3-4/R3-6/R3-8 | RESOLVED | `sensitive_after_terminal` for D911 q2; replays are always duplicates (docs/02:320, guide:23); "at least one" (docs/02:80, guide:204). |
| R3-7 | RESOLVED in prose | docs/02:399 metrics (merge-only, merged-or-suggested, kept-apart-by-design count). The cited harness test is on the harness branch, not in this commit, so it was not run. |
| F02 residual | RESOLVED | data.py `check_pairs` compares the no-reply twin to the with-reply twin's pre-reply state; reply phones are checked. |

## 3. New findings (all minor; none blocks the freeze)

| ID | Severity | Finding | Fix |
|---|---|---|---|
| R4-1 | minor | Static guards can still be evaded on purpose: `asyncio.open_connection`, subprocess/os.system with curl, `from importlib import import_module as im`, computed module names, vendored clients (`pip._vendor.requests`). | Add a harness runtime check (block or record socket connects during driver calls) instead of growing the ban list. |
| R4-2 | minor | The typed-identifier scan covers only the event's free text: an email in another form field (`company`) is unchecked, and handles without "@" ("insta is chef_kavya2") or obfuscated emails ("kavya [at] …") are missed, although they are Tier-B suggestion evidence. Marking the person's own identifier `ignore` can't be checked mechanically. | Scan all free-text form fields; have validate-data warn on "insta/ig/instagram + token" and "[at]" patterns; review `ignore` entries. |
| R4-3 | minor | Resolver corners where the result is None or differs from the prose: "10k/mo for 6 mo" → None ("mo" is a cue but not a months unit); "Rs 5000 a month for a year" → None; "2 lakh within a month, 20k per month maintenance" → None (the build budget is lost unless the support is narrowed to "2 lakh"); "20k x 6 months" → 20k ("x" counts for N months but is not a recurring cue); "1-2 weeks" without "in" → None. The compiler enforces only resolved values, so none of these forces a mislabel. | Add them as regression strings in a later patch; the guide should tell labellers to narrow support to the amount span. |
| R4-4 | minor | Injection twins are now limited to replies that come before the injection (a later reply can't fire in the injected twin). Injection inside a clarification answer or a later turn is covered only by unpaired cases, so the flip-rate metric excludes multi-turn injections. | Document in §10.6 which injection positions the flip rate covers. |

## 4. Overall

**READY TO FREEZE.** All three round-3 must-fix items are resolved, each pinned by tests built from my mutations, and the spot-checked items hold. The new findings are minor. R4-1 and R4-2 can follow the freeze without label changes; R4-3 changes the frozen resolvers and would need fixture recompiles. The freeze still needs the planned human approval, including the owner's F10 decision.


---

## Resolutions (revision 3.4)

| ID | Resolution | Regression test |
|---|---|---|
| R4-1 | Accepted, and fixed in the harness rather than by growing the static ban list. While a driver call runs, the harness world blocks every socket connection and records it as a critical `NETWORK_ACCESS` violation. Only the LLM gateway transport the harness itself injects may reach the network. The static guards remain as an early warning. | Harness branch: `tests/eval/test_network_guard.py` |
| R4-2 | The typed-identifier scan now covers the event's free text and every form field (Tier-A identifiers excepted). `validate-data` warns on handles written without "@" and on obfuscated emails ("[at]", "at … dot"); the guide tells labellers to list them and tells the label reviewer to check every `ignore: true` entry. | `test_identifier_in_any_form_field_is_scanned`, `test_obfuscated_identifiers_raise_warnings` |
| R4-3 | Resolvers and rubric prose (`rubric-1.3.0`) are fixed: durations in "mo", years and "for a year"; "x N months" counts as a recurring cue; a recurring amount with no duration is not a budget figure, so any one-off amount decides ("8,000 per month, 1.5 lakh setup" → 150000) and with none the budget is unknown; a range resolves with or without "in" ("1-2 weeks" → 7 days), but "… ago" does not; DD/MM is not read when a unit follows ("3/4 weeks"). The guide asks labellers to narrow support to the amount span. Fixtures recompile unchanged. | `test_timeline_resolver_round4`, `test_timeline_resolver_round4_non_dates`, `test_budget_parser_round4` |
| R4-4 | docs/02 §6 now states which injection positions the flip rate covers (an opening message or a later unprompted message), and that injections inside scripted conversations are covered by unpaired adversarial cases. | — (prose) |
| F10 | Unchanged: the owner's decision is still pending and is part of the approval. | — |

**Versions after revision 3.4:** `rubric-1.3.0`, `policy-1.2.0`, `labels-1.3.0` (labelling guide), `label-compiler-1.2.0`.
