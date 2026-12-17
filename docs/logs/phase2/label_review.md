# Label review: blind second labelling and adjudication (T2.3, T2.4)

- **Datasets:** dev (100 cases, `eval/data/dev.jsonl`) and protected holdout (50 cases, `eval/data/holdout.jsonl.age`).
- **Contract versions after review:** `labels-1.4.0` (guide), `rubric-1.4.0`, `label-compiler-1.3.0`; `policy-1.2.0` is unchanged.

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
| holdout H1 (H001–H025) | 25 | 24 | H010 need category |
| holdout H2 (H026–H050) | 25 | 24 | H035 need category (and 18 location-country differences, strict comparison only) |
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
- **Scripted replies hint at the route.** They are keyed to outbound kinds, for example a slot reply that fires only if the enquiry is hot. Every reply must fire on the compiled path, so a scenario partly reveals its expected route. One second labeller noted this explicitly (H040).

The independent check is therefore mainly the field-level reading of free text: categories, authority, timelines, locations and flags. That is where the disagreements were.

## 3. Disagreements and adjudications

| Id | Cases | Author | Second labeller | Decision | Basis |
|---|---|---|---|---|---|
| A1 | H026–H050 (18 enquiries); D069 | city only, country null (H2); country India (D069) | country inferred from city (H2); null (D069) | **Country from an unambiguous stated city.** H2 author labels gain `country` and `in_service_region` (18 enquiries); D069 keeps the author's | Five of six authors and five of six second labellers inferred the country. The guide said only "if stated", and the matcher compares country first, so a null country silently weakens the location check. Rule added (guide §3); matcher change requested (§6). |
| A2 | D060, H010, H035 | `out_of_scope` + `academic` | `ai_automation` / `mobile_app` / `ecommerce` + `academic` | **Author** | The business profile lists "academic assignments or thesis work" under out of scope. Rule added (guide §3). No score or route change: academic is cold either way. |
| A3 | D040 | `exploring: true` | false | **Author** | "No live project as such, just curious" is the guide's definition of exploring. Rule added (guide §4): judgements are literal whoever the sender is. No tier change: competitor_fishing decides. |
| A4 | H041 | budget (90000, 90000) from "stretch to 90k" | same | **Max only (None, 90000)** | "Stretch to X" is a ceiling. Resolver amended (rubric-1.4.0), so both labellings changed the same way. The band is still fit, so the route is unchanged. |
| A5 | D086 | location unknown | Indore, India | **Second labeller** | "Hum Indore se ek IT staffing company hai" states the sender's own city. No tier change: vendor_pitch decides. |
| A6 | H-part language tags | `bn-Beng`, `hi-Deva` | n/a | Normalised to `bn`, `hi` | One tag convention across splits (bare code = native script), so per-language metrics do not split. |
| L1 | D029, D051, D068 | n/a | n/a | One stock phrase per case paraphrased in the dev case, in text and supports (also in the dev second labels) | `leakage-scan` found 8 eight-word runs shared with three holdout cases, all independently written stock phrases: an injection template, "can we … call to discuss", "catalogue website with an enquiry form". The holdout is unchanged, and no label value changes. |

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

Both labellers applied these rules the same way, so they are not case disagreements. Each still decides a tier on purpose, and a different reading would move cases. The reviewer applied the frozen rules as written; the owner is asked to confirm or amend each one before the freeze.

| # | Rule as applied | Cases | Alternative and effect |
|---|---|---|---|
| H1 | "The final call is with our founder / my father / our director" is authority **negated**, which blocks hot | D015, D037, D066, H005, H016, H040 q2 | Read as shared authority: D015 and D066 become hot (urgent, fit, specific) |
| H2 | A hedged distant timeline is stated ("shayad Diwali tak") | D097: distant and budget unknown, so cold | Read as unknown: warm, with a clarification |
| H3 | An email typed only in message text is Tier B, so a phone-only form is unreachable even though the lead wrote an email | D100: hot score, HUMAN_REVIEW, nothing sent | A typed email counts for reachability: follow-up by email |
| H4 | A form dropdown "1–3 months" resolves to its earliest end (31 days, within a month, so urgent) | D015 (no tier change there because of H1) | Use the latest end: medium |
| H5 | Two role mailboxes that share a Tier-A phone and first name would be auto-merged by the compiler, while the guide says each role-mailbox submission is its own contact | not present in the data (the dev C author avoided it) | Decide the rule; the compiler and guide will be aligned |
| F10 | No auto-merge on soft evidence; merge suggestions only; person-level dedup metrics reported (docs/02 §7) | identity cases | Owner decision requested since round 1 of the architecture review |

## 6. Follow-ups outside the dataset

- **Location matcher (A1):** accept a prediction whose city matches the gold city when the prediction leaves the country empty (docs/02 §10.6), so a pipeline is not penalised for not inferring an inferable country. This is being done on the harness branch along with the code-review fixes.
- **Mutant coverage by the dev set:** on the 100 dev cases the oracle has 0 violations, and 25 of 27 non-equivalent mutants are killed.
  - M16 (ignore message caps) and M21 (ignore cross-contact address suppression) survive, because no dev case exercises those behaviours. The fixtures (D918, D913) do.
  - The dev selftest therefore gates on oracle violations only, and reports the dev kill rate as dataset coverage.

## 7. Known limitations

- The resolver still does not read Devanagari digits ("४ लाख") or Devanagari / Bengali month names. Authors gave such dates in Latin script or as explicit dates, and the one hand-entered case (D032, "जुलाई तक") records the bucket by hand.
- The festival table has no Poila Boishakh. The cases mentioning it (D058, D074) take their timeline from an explicit date.
- Agreement is inflated by construction (§2), so it measures field reading, not route judgement.
- The holdout plaintext, the authors' generator scripts and the holdout second labellings are kept outside the repository, in the session scratchpad, until the independent audit (T2.7) has checked them. They are then deleted, leaving only the cipher.

## 8. Hashes

| Artifact | SHA-256 |
|---|---|
| `eval/data/dev.jsonl` | `a75fe08149436f4c3811c3138136384a797552402e5abac1083dce33f86438f2` |
| holdout plaintext (decrypts from the cipher) | `13bef72ffd5c6c0a308ad391ac33544a94ffa462a5de5622290543cc077f40d2` |
| `eval/data/holdout.jsonl.age` | `7663a9f4f1bd4f72620398d86f6e5bfeddc288ffc602b2080b7f5f3d0d3364f4` |
| `eval/holdout_stats.json` | aggregate holdout statistics and the blind-agreement summary (no text or label values) |
| holdout recipient (public key) | `age1ex9ntqt53h8ap5x063dwymsv2up0m2533a35u72sq3u96wg39yhst4ygjs` |

The dev-to-holdout near-duplicate check (8-word shingles) found no pair at Jaccard ≥ 0.2. The highest pair is 0.043 (D029, H044). After L1, `prewise-eval leakage-scan` reports 0 findings over every tracked file.
