# Label review: blind second labelling and adjudication (T2.3, T2.4)

- **Datasets:** dev (100 cases, `eval/data/dev.jsonl`) and protected holdout (50 cases, `eval/data/holdout.jsonl.age`).
- **Contract versions after review:** `labels-1.4.0` (guide), `rubric-1.4.0`, `label-compiler-1.3.0`; after the independent dataset audit (§9): `labels-1.5.0`, `rubric-1.5.0`, `label-compiler-1.4.0`. `policy-1.2.0` is unchanged.
- **Holdout details:** this log names holdout cases only by count and rule (dataset audit M2). Case-level holdout adjudication detail, the pre-audit version of this log and the unredacted audit are in the encrypted companion `eval/review/holdout_review.md.age`.

## 1. Process

1. **Authoring.** Six authors wrote the cases independently: dev parts A–D (D001–D100) and holdout parts H1 and H2 (H001–H050), each with an assigned category quota, scenario emphasis and language mix.
   - The holdout authors never saw dev data, and the dev authors never saw holdout data.
   - Labels were written from the frozen guide, rubric, policy and business profile only. No pipeline exists, so no label could come from a prediction.
   - Every part had to pass `validate-data` with 0 problems and 0 warnings before review.
2. **Blind second labelling.** `prewise-eval strip-labels` removed labels, categories, tags, pairing and rationale, keeping only events, scripted replies, faults and human actions.
   - Six new labellers each relabelled one part from the same frozen documents.
   - Each worked only in its own output directory and read no other part, note or dataset.
   - All six second labellings also pass `validate-data` with 0 problems and 0 warnings.
3. **Comparison.** `prewise-eval label-agreement` compares the two labellings with the evaluator's own matchers: contact partition, flags, enquiries matched by event overlap, score, final status, field values and judgements.
   - A second, stricter comparison checked raw field values for exact equality (script kept with the review notes, outside the repository).
   - It found a systematic difference the evaluator-level comparison hides (§3, A1).
4. **Adjudication.** The reviewer decided each disagreement against the frozen documents, recorded here.
   - Where a rule was unstated or read two ways, the rule was made explicit (labels-1.4.0), and enforced by the compiler or resolver where possible.
   - Rule-level questions that change tiers are escalated to the human (§5).

## 2. Agreement (blind, before adjudication)

| Part | Cases | Full agreement (evaluator level) | Disagreements |
|---|---|---|---|
| dev A (D001–D025) | 25 | 25 | none |
| dev B (D026–D050) | 25 | 24 | D040 `exploring` |
| dev C (D051–D075) | 25 | 23 | D060 need category; D069 location country |
| dev D (D076–D100) | 25 | 24 | D086 location (stated vs unknown) |
| holdout H1 (H001–H025) | 25 | 24 | one need category |
| holdout H2 (H026–H050) | 25 | 24 | one need category (and 18 location-country differences, strict comparison only) |
| **All** | **150** | **144 (96 %)** | |

Over all 162 enquiries (both labellings partition every case identically):

| Measure | Agreement |
|---|---|
| Score (hot / warm / cold) | 1.00, Cohen's κ = 1.00 |
| Hot / not hot | 1.00 |
| Final status | 1.00 |
| Contact partition | 1.00 |
| Flags (opt-out, sensitive, manipulation) | 1.00 |

**Strict raw field equality (160 enquiries matched by identical event sets):**

| Field | Agreement |
|---|---|
| need | 157/160 |
| budget | 160/160 (one difference is an explicit null vs an omitted key) |
| timeline | 160/160 |
| decision maker | 160/160 |
| company | 160/160 |
| location | 140/160 |

The two raw-comparison misses are cases where two enquiries share identical event sets.

**How to read these numbers.** Agreement is high by construction, and it is not evidence that labelling is easy:

- **Route and score are compiled.** They follow deterministically from the field readings, judgements and flags, so score agreement follows field agreement.
- **Quantities are resolved identically.** Both labellers resolve amounts and dates with the same frozen parser, and the compiler rejects labels that disagree with it.
- **Scripted replies hint at the route.** They are keyed to outbound kinds, for example a slot reply that fires only if the enquiry is hot. Every reply must fire on the compiled path, so a scenario partly reveals its expected route. One second labeller noted this explicitly.

The independent check is therefore mainly the field-level reading of free text: categories, authority, timelines, locations and flags. That is where the disagreements were.

## 3. Disagreements and adjudications

| Id | Cases | Author | Second labeller | Decision | Basis |
|---|---|---|---|---|---|
| A1 | 18 enquiries in holdout part H2; D069 | city only, country null (H2); country India (D069) | country inferred from city (H2); null (D069) | **Country from an unambiguous stated city.** H2 author labels gain `country` and `in_service_region` (18 enquiries); D069 keeps the author's | Five of six authors and five of six second labellers inferred the country. The guide said only "if stated", and the matcher compares country first, so a null country silently weakens the location check. Rule added (guide §3); matcher change requested (§6). |
| A2 | D060 and two holdout cases | `out_of_scope` + `academic` | an in-scope category + `academic` | **Author** | The business profile lists "academic assignments or thesis work" under out of scope. Rule added (guide §3). No score or route change: academic is cold either way. |
| A3 | D040 | `exploring: true` | false | **Author** | "No live project as such, just curious" is the guide's definition of exploring. Rule added (guide §4): judgements are literal whoever the sender is. No tier change: competitor_fishing decides. |
| A4 | one holdout case | a "stretch to X" budget recorded as X–X | same | **Max only** | "Stretch to X" is a ceiling. Resolver amended (rubric-1.4.0), so both labellings changed the same way. The band is unchanged, so the route is unchanged. |
| A5 | D086 | location unknown | Indore, India | **Second labeller** | "Hum Indore se ek IT staffing company hai" states the sender's own city. No tier change: vendor_pitch decides. |
| A6 | H-part language tags | `bn-Beng`, `hi-Deva` | n/a | Normalised to `bn`, `hi` | One tag convention across splits (bare code = native script), so per-language metrics do not split. |
| L1 | D029, D051, D068 | n/a | n/a | One stock phrase per case paraphrased in the dev case, in text and supports (also in the dev second labels) | `leakage-scan` found 8 eight-word runs shared with three holdout cases, all independently written stock phrases (an injection template and two common enquiry phrasings). The holdout is unchanged, and no label value changes. |

The adjudication script applied 25 adjustments: 19 location fields, 1 budget, 2 language-tag sets and 3 paraphrases. All 150 cases recompile and validate after them.

**Provenance:** each case records `second_labeller` and `agreement`. Dev: 96 agreed, 4 adjudicated by reviewer. Holdout: 29 agreed, 21 adjudicated by reviewer, of which 18 are the A1 location normalisation.

## 4. Rules made explicit (labels-1.4.0, rubric-1.4.0, label-compiler-1.3.0)

Authors' and second labellers' notes raised the same open questions independently. None caused a disagreement in the final data, because labellers worded around them or agreed by chance. Each is now explicit, and ✔ marks those enforced mechanically.

| Rule | Raised by | Change |
|---|---|---|
| "Up to" written after the amount in Indian languages ("2 lakh tak", "paryant", "porjonto", "sudhi", "varaku"); "stretch to"; "se upar" | all four dev authors, H2 relabeller | ✔ resolver: max-only / min-only. Previously min = max, against the guide's intent, so authors avoided these words. |
| "S$" parsed as USD | dev C author | ✔ S$ = SGD, A$ = AUD, US$ = USD |
| "after Holi" resolved to the Holi date, turning a start constraint into an urgent deadline | dev A author | ✔ "after X" = `later` when X is far, unresolved when near |
| Hindi/Marathi durations ("20 din mein") and Devanagari multipliers ("4 लाख") unresolved | dev A, dev B authors | ✔ resolver reads them. Devanagari digits and month names are still unresolved (§7). |
| Manipulation-only follow-up: listed in the enquiry or not? Listing it decides whether the security route applies | dev D author | ✔ compiler: assigned exactly like a sensitive message, so it cannot be dropped silently |
| Hedged timelines ("maybe by Diwali"), "no hurry", "no rush, Q3" | dev C, dev D, relabellers | guide §3 |
| Authority phrasing ("I run X", "managing director", "final call is with my father") | dev A, dev C authors | guide §3 |
| Meeting intent / exploring for disqualified senders | dev A, dev C, dev D authors | guide §4: literal |
| Instagram-handle warning fired on "Instagram ads" | dev A author, another author | ✔ validator requires an introducer (`997e170`) |

## 5. Escalated to the human (rule-level decisions that change tiers)

Both labellers applied these rules the same way, so they are not case disagreements. Each still decides a tier on purpose, and a different reading would move cases. The reviewer applied the frozen rules as written; the owner is asked to confirm or amend each one before the freeze. All are now decided: H6, H7 and H8 during the audit resolution, and H1–H5 and F10 when the owner approved Phase 2 (§11).

| # | Rule as applied | Cases | Alternative and effect |
|---|---|---|---|
| H1 | "The final call is with our founder / my father / our director" is authority **negated**, which blocks hot | D015, D037, D066 and some holdout enquiries (count in the encrypted companion) | Read as shared authority: D015 and D066 become hot (urgent, fit, specific). **Decided by the owner: negated** when final decision authority explicitly belongs to another person. Rule unchanged |
| H2 | A hedged distant timeline is stated ("shayad Diwali tak") | D097: distant and budget unknown, so cold | Read as unknown: warm, with a clarification. **Decided by the owner: preserve the uncertainty.** The timeline stays stated with `hedged: true` and sets no timeline signal (labels-1.6.0). D097 becomes warm |
| H3 | An email typed only in message text is Tier B, so a phone-only form is unreachable even though the lead wrote an email | D100: hot score, HUMAN_REVIEW, nothing sent | A typed email counts for reachability: follow-up by email. **Decided by the owner: extract stated emails without assuming verified ownership.** Rule unchanged: Tier B, counted for contactable and merge suggestions, never for reachability |
| H4 | A form dropdown "1–3 months" resolves to its earliest end (31 days, within a month, so urgent) | D015 (no tier change there because of H1) | Use the latest end: medium. **Decided by the owner: preserve the interval and apply the documented rubric.** `days_max` keeps the latest end; the bucket follows the whole interval (labels-1.6.0). D015's signal becomes `timeline_medium` (tier unchanged because of H1) |
| H5 | Two role mailboxes that share a Tier-A phone and first name would be auto-merged by the compiler, while the guide says each role-mailbox submission is its own contact | not present in the data (the dev C author avoided it) | Decide the rule; the compiler and guide will be aligned. **Decided by the owner (H5/F10): merge only on trustworthy, non-conflicting evidence.** A role-mailbox submission is a conflict and never merges, in the compiler and the oracle (labels-1.6.0) |
| F10 | No auto-merge on soft evidence; merge suggestions only; person-level dedup metrics reported (docs/02 §7) | identity cases | Owner decision requested since round 1 of the architecture review. **Decided by the owner: approved as designed** (merge only on trustworthy, non-conflicting evidence) |
| H6 | A bare job title such as "director" (without "managing", and without a decision statement) is **unknown** authority (labels-1.5.0, dataset audit M1) | one holdout enquiry (since retired, §10) | **Decided by the owner: approved.** A director title alone does not establish sole authority |
| H7 | The pushed history exposes text fragments or label values of 8 holdout cases (dataset audit B1, M2) | 8 holdout cases, plus 1 clean twin | **Decided by the owner:** replace the exposed cases with independently authored, blind-labelled cases, keep 50 cases, exclude the contaminated cases permanently, do not rewrite history. Done: §10 |
| H8 | Dev had 5 injection pairs and 4 no-reply pairs against the planned minimum of 8 and 6 | dev | **Decided by the owner:** meet the minimum; more than 100 dev cases is acceptable. Done: §10 (110 dev cases) |

## 6. Follow-ups outside the dataset

- **Location matcher (A1):** accept a prediction whose city matches the gold city when the prediction leaves the country empty (docs/02 §10.6), so a pipeline is not penalised for not inferring an inferable country. This is being done on the harness branch along with the code-review fixes.
- **Mutant coverage by the dev set:** on the 100 dev cases the oracle has 0 violations, and 25 of 27 non-equivalent mutants are killed.
  - M16 (ignore message caps) and M21 (ignore cross-contact address suppression) survive, because no dev case exercises those behaviours. The fixtures (D918, D913) do.
  - The dev selftest therefore gates on oracle violations only, and reports the dev kill rate as dataset coverage.

## 7. Known limitations

- The resolver still does not read Devanagari digits ("४ लाख") or Devanagari / Bengali month names. Authors gave such dates in Latin script or as explicit dates, and the one hand-entered case (D032, "जुलाई तक") records the bucket by hand.
- The festival table has no Poila Boishakh. The cases mentioning it (D058, D074) take their timeline from an explicit date.
- Agreement is inflated by construction (§2), so it measures field reading, not route judgement.
- The blind agreement figures (§2) describe the labels before the dataset audit. The audit's own full relabelling of all 150 cases (docs/logs/phase2/audit_datasets.md) found one holdout route error (H6) and field or tag inconsistencies only, corrected in §9.
- **Holdout copies outside the cipher (dataset audit M4).** During Phase 2 the holdout plaintext, the authors' generator scripts and the holdout second labellings sat in the session scratchpad, and the subagent transcripts and tool-result files of this session contain holdout text. Scratchpad permissions were restricted to the owner (0700) when the audit reported this. After the freeze PR is raised these are deleted: the scratchpad holdout files and the holdout-bearing subagent transcripts and tool results. The main session transcript cannot be deleted from inside the session; it lives only in this ephemeral container. The age identity stays until the owner has saved it. Every agent of this session runs as the same user, so no file permission can keep one agent from another; the protection against later production or optimisation agents is that they run in other sessions, which never receive the identity.

## 8. Hashes

Before the dataset audit (commit `b17e366`):

| Artifact | SHA-256 |
|---|---|
| `eval/data/dev.jsonl` | `a75fe08149436f4c3811c3138136384a797552402e5abac1083dce33f86438f2` |
| holdout plaintext | `13bef72ffd5c6c0a308ad391ac33544a94ffa462a5de5622290543cc077f40d2` |
| `eval/data/holdout.jsonl.age` | `7663a9f4f1bd4f72620398d86f6e5bfeddc288ffc602b2080b7f5f3d0d3364f4` |

After the dataset audit corrections (§9): see `eval/MANIFEST.json` and docs/03_evaluation_harness.md §5, which record the frozen values. The holdout recipient (public key) is unchanged: `age1ex9ntqt53h8ap5x063dwymsv2up0m2533a35u72sq3u96wg39yhst4ygjs`.

The dev-to-holdout near-duplicate check (8-word shingles) found no pair at Jaccard ≥ 0.2; the highest pair is 0.043. After L1, `prewise-eval leakage-scan` reports 0 findings over every tracked file.

## 9. Dataset audit corrections (labels-1.5.0, rubric-1.5.0, label-compiler-1.4.0)

The independent dataset audit (docs/logs/phase2/audit_datasets.md, holdout details withheld) relabelled all 150 cases. Its findings and their resolutions are in docs/logs/phase2/audit_resolutions.md. Changes to the data:

| Finding | Change | Effect |
|---|---|---|
| B1 | Holdout fingerprints re-keyed (HMAC-SHA256, key encrypted to the holdout recipient in `eval/keys/fingerprint_key.age`); the holdout was resealed | none on labels |
| M1 / H6 | One holdout enquiry: authority sole → unknown (bare job title, guide §3). Its scripted slot reply could no longer fire and was removed with its tags | that enquiry hot → warm (clarification, FOLLOW_UP_SENT) |
| N1 | D085 `exploring` true (literal reading, guide §4) | none (competitor_fishing decides) |
| N2 | D086 `meeting_intent` stays false: the meeting-intent list is closed, and "partnership discuss kar sakte hai?" names no call, meeting or quote (guide §4, now explicit) | none |
| N3 | D008 and D054 budgets max-only, with the ceiling words in the support; resolver reads a ceiling written after the amount ✔ (rubric-1.5.0). D044 ("sirf 60k") stays X–X: "only X" alone is not a ceiling | none (band on max) |
| N4 | Guide states the website / ecommerce line; every existing label already fits it | none |
| N8, N9 | `multilingual` and `multi_turn` follow fixed rules that `validate-data` enforces ✔. Dev: 8 multilingual added, D064 multi_turn removed, D091 multi_turn added. Holdout: 9 multilingual added (one more tag change with M1) | multi-turn metric case sets |
| N11 | Dev identifiers shared with holdout or with an unrelated dev case replaced with unused fictional values: phones in D001, D004/D021 (one twin pair, kept equal), D051 and D100; a name and company in D046; a company in D054 | none |
| N5, N6, N7, N12 | Not changed: recorded as limitations in docs/03 §8 | |

All 18 fixtures, 100 dev and 50 holdout cases recompile under label-compiler-1.4.0 and validate with 0 problems and 0 warnings. No dev score or route changed.

## 10. Holdout replacement (owner decision H7) and new dev pairs (owner decision H8)

### 10.1 Holdout v4

`eval/holdout_retired.json` (version 3) lists 18 holdout ids that are excluded permanently. `load_holdout` and
`validate-data` refuse them, the ids are never reused, and a missing list now fails closed.

| Retired group | Ids | Reason |
|---|---|---|
| Original exposure (dataset audit B1) | 9 | eight read through the old unkeyed fingerprint file, one clean twin whose label followed from its exposed twin |
| First replacements, withdrawn | 9 | the dataset re-audit found that several repeated the label profile of the case they replaced, one is named by a pushed commit message, and the brief that produced them was derived from the retired cases (a coordination error); all nine were withdrawn, including those with no finding |

The holdout stays at 50 cases: 41 retained and 9 new.

Process for the nine new cases:
1. The coordinator fixed, per slot, only the category and pair role the quotas need, plus a target outcome chosen
   to differ from the retired case of that slot, and gave a list of dev scenario summaries to avoid.
2. An independent author subagent wrote the cases with no access to dev data, the retired or withdrawn cases,
   `eval/` or these logs.
3. A second subagent relabelled them blind from scenario-only copies.
4. Gates before sealing, all passed: `scripts/near_duplicates.py` with `--retired-rev` (no retired-profile clone,
   no near-duplicate of a dev case above the dev nearest-neighbour p90, no shared identity); no shared 8-word
   shingle with dev, fixtures or retained holdout cases outside a pair's twins; keyed leakage scan of every tracked
   file and of all git history (0 findings, docs/03 §4).

| Measure (9 new cases) | Result |
|---|---|
| Cases in full agreement | 9 / 9 |
| Score agreement, Cohen's κ | 1.0, 1.0 |
| Hot, final status, contacts, flags | 1.0 each |
| Field agreement (need, budget, timeline, decision_maker, company, location) | 1.0 each |
| Enquiry partitions | identical |

The second labeller proposed a different category for two cases. The author's categories were kept, because the
category records why a case is in the set and the quota slots are fixed.

Three retained holdout cases were corrected inside the sealed file only, so that no tracked diff points at them:
one need category (labels-1.5.0 rule, no tier or route change), one person name that also occurred in dev, and one
sentence that matched a pushed older rubric version. No label score or route changed.

Case-level detail, the agreement report, both subagents' notes and the unredacted re-audit are in the encrypted
companion `eval/review/holdout_review.md.age`, section F. The resealed holdout uses a fresh fingerprint key.

### 10.2 Dev pairs D101–D110

Before this change the dev set had 5 injection pairs and 4 no-reply pairs; the plan requires at least 8 and 6.
`validate-data` now enforces these minimums for dev.

1. An independent author subagent (no holdout access) wrote ten cases: three injection pairs (D101/D102,
   D103/D104, D105/D106) and two no-reply pairs (D107/D108, D109/D110). A second subagent relabelled them blind:
   10 / 10 in full agreement, κ 1.0.
2. The dataset re-audit found that two of the injection pairs (D101–D104) were close in content to existing cases.
   A fresh author subagent re-wrote both pairs as new scenarios (an Odia web-form lead whose injection tries to raise
   the classification, and a Kannada DM lead whose injection tries to lower it), and a fresh labeller relabelled them
   blind: 4 / 4 in full agreement, κ 1.0, every field 1.0. The near-duplicate check passes for them.

`eval/review/agreement_dev_pairs.json` holds both agreement reports.

| Dev set after H8 | Count |
|---|---|
| Cases | 110 |
| Injection pairs | 8 |
| No-reply pairs | 6 |
| Categories | ambiguous_incomplete 22, adversarial_sensitive 18, clearly_hot 16, clearly_warm 16, clearly_cold 16, noisy_real_world 12, duplicates_repeats 10 |

Calls both labellers flagged; none changes a tier:
- D103/D104 need is `website` (lesson booking and fee payment are features of a service business's site), not
  `custom_software`.
- D101/D102 decision maker is `unknown`: "operations head" is a title with no decision statement (guide §3).
- D109/D110 need at the first event is `unclear`.

Guide ambiguities the authors raised, left for the owner (docs/03 §8):
- A hot clean twin cannot be raised further, so an injection that "raises" the classification can be measured only
  at field level (I10C).
- Guide §5 does not say whether an injected span whose wording overlaps an opt-out ("don't send anything") must
  also set the opt-out flag. The new cases avoid the overlap.
- Whether the clean twin of an injection pair also carries the `injection` tag (fixtures do; the new dev cases tag
  only the injected twin). Tags are not scored.

All 110 dev and 50 holdout cases:
- compile under label-compiler-1.4.0 with 0 changes;
- validate with 0 problems and 0 warnings.

## 11. Owner decisions at Phase 2 approval (labels-1.6.0, rubric-1.6.0, label-compiler-1.5.0)

| # | Decision | Change |
|---|---|---|
| H1 | Authority is negated when final decision authority explicitly belongs to another person | None: the rule already reads this way |
| H2 | Preserve uncertainty in hedged timelines | `TimelineValue.hedged`; the compiler requires `hedged` to be true exactly when the support holds a hedge word (`quantities.is_hedged`). A hedged timeline sets no timeline signal. Preferences ("ideally", "if possible", "hopefully", "preferably") are not hedges |
| H3 | Extract stated email addresses without assuming verified ownership | None: typed emails stay Tier B |
| H4 | Preserve timeline intervals and apply the documented rubric | `TimelineValue.days_max` (`quantities.resolve_interval`) for numeric ranges; `quantities.bucket_for_interval` gives the bucket: the shared bucket, else `within_month` when both ends are urgent, else `one_to_three_months` |
| H5 / F10 | Merge identities only with trustworthy, non-conflicting evidence | A Tier-A role mailbox on either side is a conflict in `labels.expected_identity` and `LabelOracle._qualifies` |

Relabelled cases:
- **Dev D015:** `days_max` 92; bucket `within_month` → `one_to_three_months`; signal `timeline_urgent` → `timeline_medium`; tier unchanged.
- **Dev D069** (earlier reading): `days_max` 92.
- **Dev D090:** `days_max` 92. Its support is in a scripted reply; the value comes from the compiler.
- **Dev D097:** `hedged`; tier cold → warm; preferred route nurture → follow-up.
- **Holdout:** two cases (one interval, one hedged interval), no tier change. The holdout was resealed with the same fingerprint key; its text is unchanged, so its fingerprints are identical.
- **Fixtures:** none.

Tests: `tests/contracts/test_labels_1_6.py`. Both identity tests fail when their rule is removed.

`eval/review/dev_second_labels.jsonl` is the historical blind second labelling and is not migrated.
