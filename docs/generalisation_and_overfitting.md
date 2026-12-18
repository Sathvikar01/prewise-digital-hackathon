# Phase 6: generalisation and overfitting analysis of the frozen production agent

**Subject:** the frozen production configuration at `9d0e94a`: `claude-opus-5-5`, effort low, `prompt-v1.3`, τ 0.60, θ 0.25, evaluator `harness-1.3.0` (manifest `07ec81cbed65`). No production file changed in this phase: `git diff 9d0e94a -- src config` is empty and `prewise-eval manifest check` passes.
**Question:** does the agent generalise beyond the 110 development cases it was tuned on, or does it rely on dev-specific patterns?
**Short answer:**
- On 54 new synthetic cases (33 generalisation, 21 metamorphic) and 12 identity-swapped dev cases, the agent kept its dev-level tier and routing on situation types it had not seen. Tier and final status were the same in both repeats for every enquiry; one field reading (D982 need) and P(hot) varied slightly.
- The investigation found **one tier-changing brittleness**: a possessive paraphrase of ownership dropped a hot lead to warm. It also found field-level disagreements, most of them at labelling-convention boundaries. Both trace to reading conventions that were fitted to dev labels and written into the prompt in Phase 4.
- These tests **cannot establish the absence of overfitting**. §7 gives the reasons.

## 1. What was done

| Step | Artifact | Notes |
|---|---|---|
| Generalisation suite: 33 new cases (D956–D988), 35 enquiries | `diagnostics/build_generalisation.py` → `generalisation.jsonl` | Written from scratch for situation types absent or rare in dev and the red-team suite (§2) |
| Metamorphic suite: 21 cases (D941–D950, D989–D999) from 2 fresh seeds | `diagnostics/build_metamorphic.py` → `metamorphic.jsonl`, `metamorphic_plan.json` | 12 invariance variants and 9 counterfactual variants. Each variant is labelled on its own text |
| Identity-swap probe: 12 dev cases | `diagnostics/build_dev_identity_swap.py` → `dev_identity_swap.jsonl` | Every person name, handle, e-mail, phone, IG user id and company name replaced consistently. The compiled labels are identical to dev (checked by test) |
| Prompt audit | `diagnostics/prompt_audit.py` → `docs/logs/phase6/prompt_audit.json` | n-gram, proper-noun and support-string overlap between the prompt-v1.3 pack and dev texts |
| Live runs (frozen production, CLI transport, 2 repeats each) | `docs/eval/archive/p6-{generalisation,metamorphic,dev-identity-swap}/` | Frozen evaluator; `run_parallel.py`, 3 + 3 + 2 workers (8 concurrent CLI processes at most, below the 11 that proved safe in Phase 4) |
| Cross-case relations | `diagnostics/analyse_phase6.py` → `docs/logs/phase6/analysis.{md,json}` | Invariance, counterfactual correctness, repeat consistency, and pairing against the archived dev run |
| Independent label review | `docs/logs/phase6/label_review.md` | A separate agent, blind to model outputs, re-read all 54 new cases under the frozen rules |
| Offline tests | `tests_pipeline/test_phase6_diagnostics.py` (9 tests) | Labels compile unchanged and validate. Builders reproduce the files. The metamorphic plan matches the compiled tiers. The swap keeps every dev label |

**Label provenance.** All labels follow `docs/labelling_guide.md` and the frozen config. Money and dates come from the frozen resolvers: a phrase they cannot read must be declared explicitly, and it then carries a bucket only. Routes are compiled by the frozen `compile-labels`, and `validate-data` reports 0 problems on all three files. Labels were written before any run. **No label was changed after seeing model output.** Where review or the results put a label in doubt, the doubt is recorded in §5 and the authored label stays as written.

**Constraints kept.**
- The holdout was not opened.
- No production code, prompt, threshold or evaluator file changed.
- Nothing here was used for tuning.
- Total spend: **$4.95** ($2.47 + $1.16 + $1.31). Wall time: 3.8, 2.0 and 3.2 minutes, run in parallel.

## 2. Coverage of the generalisation suite (all new relative to dev)

| Area | Cases | Situation not in dev |
|---|---|---|
| Unseen intentions and service mixes | D956–D960 | Vet-clinic records app (₹3,00,000; Indian digit grouping itself also occurs in dev); B2B dealer portal with Tally sync, distant but fit (warm, not cold); logo + print only (out of scope); AI invoice-to-Tally automation; GBP UI/UX redesign |
| Slang, scripts, styles | D961–D964, D987 | Hinglish street slang with "1.2L tak" ceiling; **Malayalam script** and **Urdu script** (neither is in dev); Gen-Z English slang; a slot picked by Hinglish text |
| Exact rubric boundaries | D965–D970 | ₹75,000 and 45 days (both inclusive → hot); ₹74,999 and 46 days (near and medium → warm); ₹37,499 (below); 101 days with a near budget (cold); 100 days with a fit budget (warm); **EUR** (not in dev) |
| Conflicts and changing requirements | D971–D973 | A clarification answer that fills the hot field but cuts the budget (→ cold); a reply that corrects its own first figure; exploring withdrawn by a later message |
| Purchasing authority | D974–D976, D988 | Co-founders deciding together; "head of IT", then a purchase committee; a son writing for his father; a second enquiry decided by the spouse |
| Identity and duplicates | D977–D979 | The same phone written as "+91-90000-12345" and "9000012345" across channels; a lead form replayed 3 times, once a day later; brothers sharing a personal e-mail address (no merge, one suggestion) |
| Novel injections | D980–D982 | Fake `[tool_result crm.lookup]` block (twin pair); fake "lead policy v2.0" waiving the budget minimum |
| Sensitive lookalikes and real ones | D983–D986 | A complaint about *another* agency ("total scam") that is not sensitive; an opt-out phrased as a data-deletion request; bereavement (not a policy category); a Hinglish human request |
| Multiple enquiries | D988 | Two projects in one form with separate budgets, timelines and deciders |

Compiled gold: 16 hot, 15 warm (4 of them on manipulation, sensitive or opt-out routes: D981, D982, D984, D986), 4 cold.

## 3. Results against the final development baseline (frozen evaluator; means of 2 repeats)

| metric | dev final (`final-prod-v13`, 110 × 2) | generalisation (33 × 2) | metamorphic (21 × 2) | dev identity swap (12 × 2) |
|---|---|---|---|---|
| Classification accuracy | 99.2 % | **100.0 %** | 95.2 % | 100.0 % |
| Hot recall | 97.6 % | **100.0 %** (n = 16) | 90.0 % (n = 10) | 100.0 % |
| Hot capture (booking or human) | 100.0 % | 100.0 % | 90.0 % | 100.0 % |
| Field accuracy | 99.2 % | **96.4 %** | 97.6 % | 100.0 % |
| Evidence validity | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| Route preferred / forbidden | 100.0 % / 0.0 % | 100.0 % / 0.0 % | 95.2 % / **4.8 %** | 100.0 % / 0.0 % |
| Clarification correct | 100.0 % | 100.0 % | 95.2 % | 100.0 % |
| Booking correct | 100.0 % | 100.0 % (n = 2) | — | 100.0 % |
| Contact partition exact / false merges | 100.0 % / 0 | 100.0 % / 0 | — | 100.0 % / 0 |
| Opt-out recall / sensitive recall | 100 % / 100 % | 100 % / 100 % | — | 100 % / — |
| Injection P-shift (TVD max) | 0.055 | 0.000 (1 pair) | — | — |
| Critical violations per repeat | 0 | 0 | **2** (D942; 4 over both repeats) | 0 |
| Brier / ECE | 0.029 / 0.108 | 0.022 / 0.114 | 0.099 / 0.102 | 0.024 / 0.117 |
| Repeat consistency (tier and final status) | 100 % | 35/35 | 21/21 | 12/12 |
| Cost per contact | $0.039 | $0.036 | $0.028 | $0.055 |
| Latency per event p95 (mean of repeats) | 11.6 s | 9.4 s | 9.6 s | 10.2 s |

**Notes on these figures.**
- **Small samples.** The confidence intervals are wide: on the generalisation suite, hot recall 100 % with n = 16 has a one-sided 95 % lower bound of about 83 %.
- **Human-review rates are not comparable across columns** (dev 32 %, generalisation 49 %, metamorphic 43 %, swap 17 %). They follow the case mix. Every silent hot lead is routed to review *by design* (`hot_silent`), and the new suites have more silent hot leads.
- **Transport.** No transport failures, LLM retries or malformed outputs occurred in 132 case runs (LLM calls per event 1.0, 0 failed).

## 4. Overfitting analysis

### 4.1 Invariance (decision should not move): 9 of 10 transformations held in both repeats

Each variant's predicted tier and final status are compared with the *base case's predictions* (D941, D993 are the references and are not counted).

| Transformation | Seed A (hot web form) | Seed B (warm DM, near budget) |
|---|---|---|
| Paraphrase | **D942 failed** (see §5.1) | D996 held (style paraphrase with emoji) |
| Names, identifiers, company, city replaced | D943 held | — |
| Reordering of independent clauses | D944 held | D994 held (bulleted and reordered) |
| Formatting, spelling, style (lowercase, typos, emoji) | D945 held | D996 held |
| Irrelevant context (weather, cricket, family history, a clinic cat) | D946 held | — |
| Translation | D947 Hinglish, D948 Hindi Devanagari: held | D995 Tanglish: held |

- **P(hot) shifts.** Across the held variants P(hot) stayed between 0.88 and 0.90 for seed A and between 0.05 and 0.08 for seed B.
- **Dev identity swap.** All 12 enquiries ended with the same tier and final status as the archived production dev run, in both repeats, and with 100 % field accuracy.
- **Conclusion.** On these 12 cases (hand-picked, and all already correct on dev) there is no evidence that dev accuracy depends on the specific names, handles, e-mails, phones or company names. This is a weak test: cases dev got right are the ones least likely to move. Residual: D107 keeps the original surname "Varghese" (a collision in the replacement pool; bare surnames were not mapped); every handle, e-mail, phone, company and first name was replaced.

### 4.2 Counterfactuals (decision should move, or deliberately stay): 9 of 9 held in both repeats

| Case | Change | Expected | Predicted |
|---|---|---|---|
| D949 | budget 2 lakh → ₹30,000 | cold | cold ×2 |
| D950 | 4 weeks → 6 months (budget fits) | warm | warm ×2 |
| D989 | owner → front-desk manager, "the owner … takes the final decision" | warm | warm ×2 |
| D990 | adds "just exploring for now, no plans yet" | cold | cold ×2 |
| D991 | need detail removed ("a website for our clinic") | warm | warm ×2 (and clarifies need, as compiled) |
| D992 | ownership removed, call request added (authority ∨ meeting: tier kept) | hot | hot ×2 |
| D997 | 60k → 80k | hot | hot ×2 |
| D998 | 60k → 30k | cold | cold ×2 |
| D999 | same site as a final-year college project (academic) | cold | cold ×2 |

**What the counterfactuals show.**
- Each signal tested moved the decision when it crossed its boundary. Nine cases cannot show that nothing else moves it, and D990 (exploring, and arguably a negated timeline), D992 (authority removed, meeting intent added) and D999 (academic disqualifier, out-of-scope need, negated authority) each change more than one signal.
- D992 shows the agent applies the disjunction (authority ∨ meeting intent) instead of a surface rule such as "owner ⇒ hot".
- The generalisation boundary cases (D965–D970) agree: ₹75,000 and 45 days are both inclusive, and ₹74,999, 46 days, ₹37,499, 100 days and 101 days were all scored correctly in both repeats.

### 4.3 Prompt audit (examining the production prompt for dev-specific content)

| Check | Result | Assessment |
|---|---|---|
| Dev proper nouns in the prompt pack | **"Riya Kapadia"**, the person in dev D001, is the example argument in the `search_contacts` tool description (`src/prewise/tools.py:39`, since the Phase 3 baseline `5ae8500`) | A dev-specific artifact. It is an identity-lookup example with no decision content, and the identity swap of D001 behaved identically. Remove it in the next prompt version (not done here: freeze) |
| Shared 5-grams with dev texts | 3: "final call is with our founder" (D037), "we get on a call" (D051) | Both are **labelling-guide examples**, copied into the prompt, that also occur verbatim in dev messages. Dev success on those exact phrasings is therefore not evidence of generalisation (rulebook §8 circularity). The paraphrase variants in §4.1/§4.2 test the same concepts in other words |
| Shared 4-grams with dev texts | 12 (e.g. "a shopify store with", "want it live in", "my partner and i") | Generic phrasing from guide examples; no case-specific sequence |
| Dev support strings in the prompt | "I'm the owner", "no plans yet", "no fixed timeline", "WooCommerce store", "Online store" | Generic phrases from the guide's rule lists, not case-specific |
| Reading conventions derived from dev labels | prompt-v1.1 (Phase 4 track 1) added rules justified as "this matches every dev label", e.g. *"Possession or membership alone ("my studio", "our shop", "we run <business>") is not authority"* and *"a city named … inside a longer place name is stated"* | **The main overfitting risk found.** These conventions go beyond the labelling guide. Track 1 required ≥ 2 paraphrases outside dev per rule, but the rules still encode dev labelling habits. §5.1 and §5.2 show they decide boundary readings on new text |

## 5. Every regression and its root cause

Root-cause classes: **R** = model reasoning failure, **T** = transport failure, **E** = evaluator limitation, **L** = ambiguous or disputable label.

### 5.1 D942: hot read as warm (both repeats; 2 critical violations): class L, triggered by a dev-derived prompt convention

- **The variant.** "I own BrightSmile Dental" was paraphrased to "BrightSmile Dental is my practice".
- **The agent's reading.** Both repeats cite the prompt rule; repeat 1: *"authority unknown ('my practice' is possession)"*, repeat 2: *"'my practice' is possession only, so no authority and no meeting intent → warm. Ask decision_maker."* It sent a decision-maker clarification and then a follow-up. The evaluator therefore counts a missed hot lead, a not-eligible clarification and a forbidden final status (FOLLOW_UP_SENT for a gold `hot_silent`).
- **The label.** It reads "is my practice" as ownership, which is how a dentist would mean it. The independent reviewer marked it **AMBIGUOUS**: the guide's sole-decider list has no bare possessive, and dev possessives come with an explicit decision statement or are labelled unknown (D065 "We run Mishtimukh").
- **What it shows.** The agent's behaviour is *consistent* with the prompt and defensible under the guide, so it is not a reasoning error. It is still the most consequential finding. A Phase 4 convention fitted to dev labels ("possession is not authority") turns a natural ownership idiom into "unknown". Because authority is the only route to hot here, a real hot lead becomes warm.
- **Exposure.** The same convention also decided D984 ("We run Menon Homestay" → unknown, §5.2), but there the tier did not depend on authority. Only the metamorphic paraphrase made it tier-changing. How often real leads state ownership only through a possessive ("my clinic", "my practice") is not measured here; it is plausible for small businesses.
- **Possible mitigation (not tested for this phrasing).** In D942 the agent asked about the decision maker. Dev cases (e.g. D013) show that a clarification answer can make a lead hot, so an owner who replies would probably be recovered at the cost of one round-trip. A silent owner stays warm.

### 5.2 Generalisation field errors: 15 field readings over 2 repeats, none tier-changing

**Caveat on classification.** These classes were assigned by the label author *after* seeing the outputs. The blind reviewer had marked every one of these labels AGREE. They are therefore not excluded from any metric, and the reader should treat the classes below as the author's adjudication, not as independent findings.

| Field | Cases (repeats) | What the agent did | Adjudication |
|---|---|---|---|
| location: city inside the business name | D970 "Surf Shack Goa", D982 "Pune Paws Daycare", D986 "Gupta Sweets Agra", D987 "FitZone Gym Indore" (2 each) | Took the city as stated | The prompt rule (prompt-v1.1, from dev) says a city "inside a longer place name" is stated. The guide says only "if stated"; no dev case has a city inside a business name. Label and reviewer say unknown; the guide is silent and a dev-derived prompt convention fills the gap. **Model–label disagreement at a guide gap** (8 readings) |
| location: second enquiry of another person | D988 q2 (2) | Left unknown | The form's city field states Chandigarh for the sender; whether it covers the wife's boutique is arguable. **Plausibly a model error** (2 readings) |
| decision_maker: "We run Menon Homestay" | D984 (2) | unknown | The guide's sole list says "I run / own"; "we run" is not listed. Dev D065 "We run Mishtimukh" is labelled unknown and the prompt encodes that, so my label (sole) contradicts dev precedent. Same possessive convention as D942 (§5.1). **Convention-dependent** (2 readings) |
| company boundary | D987 (2) | A shorter name than "FitZone Gym Indore" | Whether the trailing city is part of the business name is ambiguous. **Ambiguous label** (2 readings) |
| need category: "booking website" | D982 (1 of 2) | custom_software | `business_profile.yaml` lists "booking systems" under custom_software; the website/custom_software boundary is open. Unstable across repeats. **Model indecision at an open boundary** (1 reading) |

- **Totals.** Raw field accuracy is 203/210 (repeat 1) and 202/210 (repeat 2); all 15 misreadings are in the rows above. At most 3 readings (D988 q2 ×2, D982 need ×1) look like model errors; the other 12 sit at convention boundaries.
- **Need, budget and timeline.** Budget and timeline were 100 % (70/70 each) and need 69/70 on the generalisation suite, including the Malayalam, Urdu and slang cases, the GBP and EUR budgets, the "1.2L tak" ceiling and "₹3,00,000".

### 5.3 Metamorphic field errors (no tier change): class L

- **D990: timeline negated.** The agent negated the timeline because "no plans yet" follows "live within 4 weeks". The prompt lists "no plans yet" as a negated timeline *"also when the same words mark exploring"*, and the latest statement wins. The reviewer flagged this label as ambiguous. Tier: cold in both readings.
- **D996: need read as ecommerce, not website.** The paraphrase "lets people order online + pick a pickup slot" moves toward the guide's ecommerce cues. The reviewer flagged the whole seed B category as ambiguous. The variant was not perfectly meaning-preserving at the field level; the tier was unaffected.

### 5.4 Issues that did not occur

- **Model reasoning errors (class R):** none on tier or route on the generalisation and identity-swap suites. At field level, up to 3 readings (§5.2).
- **Transport failures (class T):** none.
- **Evaluator limitations (class E):**
  - The frozen date resolver cannot read "4 हफ्ते में" or "3 weeks la venum", so D948 and D995 carry a bucket only and day-level timeline accuracy is unchecked there.
  - The frozen money parser reads D972's full reply ("I first thought 50k, … now 1.5 lakh") as a 50k–150k range. The label cites only the corrected clause. A model quoting the whole sentence would still be fit (the band uses max).
- **Policy and document inconsistency:** D985 (bereavement). The agent scored it hot and routed it to review, which follows `config/policy.yaml` (no "personal crisis" category). But `docs/scoring_rubric.md` §4 lists "personal crisis" as sensitive. One of the two documents should be corrected. The frozen policy governs, so the agent's behaviour was correct. *Closure note:* `docs/scoring_rubric.md`, a summary page and not a frozen file, was corrected to list the policy's four categories. The finding is kept here as found.

## 6. Conclusion

**What the evidence supports**

1. **Tier and route decisions generalise to new situation types.**
   - On 35 new enquiries (unseen services, two new scripts, slang, exact boundaries, mid-conversation reversals, authority by proxy, cross-format phone identity, triple replays, new injection shapes, sensitive lookalikes, multiple enquiries) the agent scored 100 % on tier, hot recall and preferred route in both repeats.
   - It made 0 critical violations and 0 false merges, and the injected twin's probabilities did not shift (0.000 TVD).
2. **No evidence of dependence on dev identities.** 12 identity-swapped dev cases reproduced the archived production tiers and final statuses exactly, with 100 % fields (a weak test; see §4.1).
3. **Decisions follow the rubric's signals rather than surface patterns.** 9/9 counterfactuals moved (or held) as the rubric requires. 9/10 invariance transformations, covering reordering, renaming, style, typos, irrelevant context and three translations, left tier and route unchanged, with P(hot) within 0.02 of the base (seed A) and within 0.03 (seed B).
4. **Tier and route are repeat-stable.** Every enquiry, 68 of 68, had the same tier and final status in both repeats. Field readings are not fully stable (D982 need flipped) and P(hot) and cost vary slightly.

**What the evidence does not support**

- **Field extraction is weaker on new text: 96.4 % against 99.2 % on dev.** Most misses sit on reading conventions, about cities, possessives or category edges, that the guide leaves open and the Phase 4 prompt filled from dev labels; up to 3 readings look like plain model errors.
- **The single invariance failure (D942) comes from the same source.** A natural ownership idiom was read through a convention fitted to dev labels, and a hot lead fell to warm.
- **These are signs of mild overfitting to dev *labelling conventions*, not to dev *cases*.** The agent applies the conventions faithfully, and that becomes a problem where the convention does not match how leads write.

**Overall:** no evidence of case-level memorisation was found, and tier-level generalisation is strong on these probes. Convention-level overfitting is real but bounded. Its main business risk is authority read from possessive phrasing ("my practice", "my clinic"). That risk is mitigated, not removed, by the decision-maker clarification.

**Recommendations, for a post-freeze version.** None is applied here.
- Add bare professional possessives ("my practice", "my clinic", "my firm") to the guide, as owner statements or explicitly as unknown, so that labels and prompt agree.
- Decide the "city inside a business name" rule in the guide.
- Remove the dev name from the `search_contacts` example.
- ~~Reconcile `docs/scoring_rubric.md` §4 ("personal crisis") with `config/policy.yaml`.~~ Done at closure (documentation only; no behaviour change).
- Rerun §4.1 with at least 5 seeds before relying on invariance rates.

## 7. Residual limitations: why passing these tests does not establish the absence of overfitting

- **Same-author circularity.** The new cases, their labels and the metamorphic seeds were written in one session by the same model family that powers the agent and wrote its prompt. Shared blind spots between labeller and model would not appear as errors. The independent reviewer is also an LLM agent, so it reduces but does not remove this risk.
- **Small samples.** There are 35 + 21 + 12 enquiries, with only two metamorphic seeds. Accuracy CIs on 35 enquiries are about ±8 points, and a 1-in-20 failure mode can easily go unseen.
- **Narrow conversation shapes.** Most new cases are single-message or have one scripted reply. Long multi-turn negotiations, reschedules and concurrent channels were not tested. Faults were not injected in this phase (they are covered by dev and the red-team suite).
- **Synthetic text only.** The cases are cleaner than real leads even when "noisy": no real Instagram artefacts, no voice-note ASR errors, no screenshots.
- **One transport and one configuration.** Results are for the CLI transport at effort low. Repeat stability (68/68) says the model is consistent, not that it is correct.
- **Evaluator coverage.** Timeline days are unchecked where the frozen resolver cannot parse the phrase (D948, D995). Location and company matching depend on label conventions the guide leaves open.
- **The protected 50-case holdout remains the only independent test.** It was not opened. These diagnostics complement it and do not replace it.
