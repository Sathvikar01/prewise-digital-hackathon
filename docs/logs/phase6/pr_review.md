# Phase 6 PR #8: independent review

- **Scope.** `git diff 1dc1b69..HEAD` on `claude/intelligent-maxwell-f02vot`: commit `ef4f94d`, 30 files, +48,318 lines.
- **Mode.** Read-only. No model was run and `run_parallel.py` was not run. No holdout file, key or `.age` file was opened.
- **Commands run (all offline):**
  - `pytest tests_pipeline/test_phase6_diagnostics.py`
  - `validate-data` and `compile-labels --check` on the three suites
  - `manifest check`
  - `prewise-eval quantity money`
  - `analyse_phase6.py` and `prompt_audit.py`, re-run with their output sent to a scratch directory
  - the harness `cases_hash` computed over the committed case files
  - ad-hoc scans of `results.json`, `dev.jsonl` and `dev_identity_swap.jsonl`
- **Working tree.** Clean before and after the review.

## Verdict

**No blocking findings.**
- The freeze held and the archived runs match the committed case files.
- The analysis and the prompt audit can be reproduced byte for byte, and the tests pass.

**Should-fix findings.** Several headline numbers and claims are wrong or overstated:
- the "66 new cases" count;
- the "11/12" invariance count, which includes the 2 base cases;
- "need 100 %";
- "3 of them";
- the latency row, which is labelled as a mean of 2 repeats;
- the field-error adjudication, which the author made after the runs and which contradicts the blind reviewer;
- the stability and identity claims.

Each is listed below with evidence.

## What was verified and holds

| Check | Evidence |
|---|---|
| Freeze | `git diff --stat 1dc1b69 HEAD -- src config eval tests .github scripts docs/prompt_pack` is empty. `git diff 9d0e94a HEAD -- src config` is empty. `prewise-eval manifest check`: `manifest OK`. The 30 changed files are only `README.md`, `diagnostics/*`, `docs/**` and `tests_pipeline/test_phase6_diagnostics.py`. |
| Runs used the committed labels (labels were not edited after the runs) | `cases_hash` of the committed `generalisation.jsonl`, `metamorphic.jsonl` and `dev_identity_swap.jsonl`, in run order, equals `meta.cases_sha256` of all three archived runs. All three runs record `manifest_hash 07ec81cb…` and `harness-1.3.0`. |
| Datasets valid | `validate-data`: 33/21/12 cases, 0 problems. `compile-labels --check`: 0 changed. |
| Tests | `pytest tests_pipeline/test_phase6_diagnostics.py`: 9 passed. The tree is clean afterwards (the builder test restores the files it overwrites). `pipeline.yml` runs `tests_pipeline`, so CI covers the new tests. |
| Reproducibility | `analyse_phase6.py`, run with the four archive paths, gives `analysis.md` and `analysis.json` byte-identical to the committed files. `prompt_audit.py` gives `prompt_audit.json` byte-identical to the committed file. |
| Metric table §3 (accuracy, hot recall, capture, fields, evidence, routes, clarification, booking, partition, opt-out and sensitive recall, TVD, violations, Brier/ECE, cost per contact, review rates) | All match `summary.metrics[*].mean` in the four `results.json` files. |
| Field errors | 15 generalisation field misreadings (7 in repeat 1, 8 in repeat 2 = 203/210 and 202/210): D970, D982, D986 and D987 location ×2 each; D988 q2 location ×2; D984 decision_maker ×2; D987 company ×2; D982 need ×1 (repeat 2 only). Metamorphic: D942 decision_maker, D990 timeline, D996 need, ×2 each (97.6 %). All match. |
| Gold mix | 16 hot (×2 = 32), 15 warm, 4 cold on the generalisation suite. Metamorphic hot n = 10. Swap 6 hot and 6 warm. All match. |
| Transport | 0 `llm_failed_calls`, `llm_calls_per_event` 1.0, 0 driver or harness errors in all 6 Phase 6 runs. The 132 case runs (66 + 42 + 24) match. |
| Relations | Counterfactual 9/9 and identity swap 12/12 hold. Repeat stability of tier and final status is 35/35, 21/21 and 12/12. P(hot) ranges are 0.88–0.90 for seed A and 0.05–0.08 for seed B. |
| D942 behaviour | Both repeats: warm, P(hot) 0.10, path AWAITING_REPLY → FOLLOW_UP_SENT, a decision_maker clarification, and 2 critical violations (I17_CLARIFICATION_NOT_ELIGIBLE, I17_FORBIDDEN_FINAL_STATUS). |
| Prompt audit claims | "Riya Kapadia" is at `src/prewise/tools.py:39` and has been there since `5ae8500`. "final call is with our founder" and "we get on a call" are guide examples (`docs/labelling_guide.md:60,88`). The possession rule is at `system_prompt.md:80-81`. The "inside a longer place name" rule is at `:87`. |
| Dev-label claims | Dev D065 "We run Mishtimukh" has decision_maker `unknown` (`eval/data/dev.jsonl`). No dev company label contains a city name. Dev has no Malayalam or Urdu script and no €/EUR currency (D100 mentions only "Europe"). |
| D972 parser claim | `prewise-eval quantity money "I first thought 50k, … now do 1.5 lakh."` returns `{"min_inr": 50000.0, "max_inr": 150000.0}`. Confirmed. |
| Concurrency | `parallel_workers` 3/3/2. The runs overlap, so at most 8 processes ran at once. This agrees with the DEVELOPMENT_SUMMARY Phase 4 note (34 processes failed, 11 were safe, lines 484–488). |
| Redaction | There is no e-mail address at all in the added files outside `*.example` (there is not even the noreply attribution). A secret-pattern scan (sk-ant, ghp_, github_pat, AKIA, xox, PEM, AGE-SECRET-KEY, Bearer, password=) finds nothing. `docs/logs/archive/phase6/*` contains no holdout content. |

## Findings

### Blocking

None.

### Should-fix

**S1. "66 new synthetic cases" is wrong: there are 54 new cases.**
- **Where:** `docs/generalisation_and_overfitting.md:6` and `README.md:26` ("66 new diagnostic cases").
- **Evidence:** the generalisation suite has 33 cases and the metamorphic suite 21, so 54 in total. The same report says "all 54 new cases" at `:20`, and `label_review.md:3` also says 54. 66 is the number of generalisation case *runs* (33 × 2).

**S2. The invariance count "11/12" counts the two base cases as invariance relations.**
- **Where:** `docs/generalisation_and_overfitting.md:16`, `:75` and `:166`; `DEVELOPMENT_SUMMARY.md:542` and `:566`; `analysis.md:72`.
- **What the code does:** `diagnostics/analyse_phase6.py:151-155` counts every `kind == "inv"` row of `metamorphic_plan.json`. That includes D941 and D993 (`transform: "base"`), which are compared with themselves: `{finals} <= {finals}` is always true.
- **Effect:** only 10 rows are transformations (D942–D948 and D994–D996), and 9 of them held. §6.3's "11/12 invariance transformations" therefore overstates both the number of transformations and the pass rate. §1's "12 invariance variants and 9 counterfactual variants" is also wrong: there are 10 variants plus 2 bases.

**S3. The invariance relation the code implements is not the one it documents.**
- **Documented:** `analyse_phase6.py:142` and `analysis.md:46` say the variant's tier must "equal the seed base's" tier.
- **Implemented:** `:152` compares `r["pred"]` with `p["expected_tier"]`, the authored label, not the base's prediction. Only the final status is compared with the base.
- **Effect:** none on these results, because both bases were predicted at their label. But if a base were mispredicted, a variant that matched the base would be reported as failing, and a variant that matched the label would pass even though the decision moved. Either compare with the base's predictions, or describe the relation as "variant tier = label ∧ variant finals ⊆ base finals".

**S4. "Need, budget and timeline … were 100 % on the generalisation suite" is false.**
- **Where:** `docs/generalisation_and_overfitting.md:142`.
- **Evidence:** D982 repeat 2 has `need` wrong (`gold stated`, `value_ok False`, predicted custom_software). The same document's table at `:139` and `DEVELOPMENT_SUMMARY.md` ("1 website/custom_software edge") record this. Need accuracy is 69/70.

**S5. The 15 generalisation field misses are classed as "label questions" by the author after the runs, and this contradicts the independent reviewer.**
- **Where:** `docs/generalisation_and_overfitting.md:131-141` ("class L (14), class L/E (1)", "No field error remains outside these disputable labels") and `:151` ("Model reasoning errors (class R): none").
- **The contradiction:** the blind reviewer rated every label involved AGREE: D970 (`label_review.md:34`), D982 (`:46`), D984 (`:48`), D986 (`:50`), D987 (`:51`) and D988 (`:52`). The re-classification as L was made by the label author after seeing the model outputs, and nobody reviewed it independently.
- **Two classifications are weak:**
  - D988 q2 location: the guide reads location "Only if stated or in a form field", and the form gives `city: Chandigarh`, so the label is defensible and the agent arguably wrong.
  - D982 need: it flips between repeats, which the document itself calls "genuine model indecision".
- **Fix:** say plainly that this is the author's post-hoc adjudication, that the blind reviewer agreed with these labels, and that "class R: none" is therefore not independently established. The heading "Agreement after adjudication" at `:141` is followed only by raw numbers and should be renamed.

**S6. The convention-overfitting narrative treats D984 and D942 inconsistently, and §5.1 "Exposure" is contradicted by D984.**
- **D984 vs D942:**
  - `:137` calls D984 ("We run Menon Homestay", label sole, agent unknown) a *label error* because dev D065 labels "We run" as unknown.
  - D942 ("is my practice", label sole, agent unknown) is presented as the main overfitting finding instead.
  - Both are the same prompt rule (`system_prompt.md:80-81`, "we run <business> … is not authority").
  - For "We run" the rule arguably goes *beyond* the guide, which lists "I run / own <the business>" as sole (`docs/labelling_guide.md:60`). So D984 is evidence for the same convention-overfitting finding, not a pure label error.
- **"Exposure" (`:128`):** it says the possessive boundary "was hit only by the metamorphic paraphrase". But D984 is a generalisation case that hit the same rule in both repeats.
- **Fix:** treat D942 and D984 consistently, either both as label/convention disputes or both as evidence of the prompt rule, and correct `:128`.

**S7. The latency row is presented as a 2-repeat mean but holds repeat-1 values, and it disagrees with `analysis.md`.**
- **Where:** `docs/generalisation_and_overfitting.md:47` (header "means of 2 repeats") and `:66`.
- **The values:** "p50 / p95 8.0/11.4, 7.6/9.5, 8.3/9.5, 8.4/9.8 s" are the "Latency per event" lines of each `report.md`. Those lines describe a single repeat: the dev and generalisation totals $4.513 and $1.454 are the repeat-1 values.
- **The conflict:** `analysis.md:29` (`latency_ms_p95`, mean of the 2 repeats) gives 11.6 / 9.4 / 9.6 / 10.2 s.
- **Fix:** state the source and repeat, or use the means.

**S8. "3 of them on manipulation, sensitive or opt-out routes" should be 4.**
- **Where:** `docs/generalisation_and_overfitting.md:45`.
- **Evidence:** the compiled situations are D981 `manipulation`, D982 `manipulation`, D984 `opted_out` and D986 `sensitive`.

**S9. Stability and determinism are overclaimed.**
- **Where:** `:6` ("fully stable across repeats") and `:167` ("deterministic in practice").
- **Evidence:** stability holds for tier and final status only. D982's need category changed between repeats. P(hot) moved, for example D943 0.90 → 0.88 and D994 0.08 → 0.05. Cost per run varied by up to about 40 % (generalisation $1.454 vs $1.020). §6.3 (`:166`) also says P(hot) was "unchanged", but it moved within 0.88–0.90.
- **Fix:** qualify these claims to "tier and final status".

**S10. The identity-swap claims overreach, and one surname was not swapped.**
- **Where:** `:16` ("Every person name … replaced"), `:88` ("Dev accuracy does not depend on …") and `:165` ("No dependence on dev identities").
- **Evidence for the surname:** `diagnostics/build_dev_identity_swap.py:34` gives D107 the surname "Varghese", which is also the original surname ("Anjali Varghese" → "Leela Varghese"). The builder also never replaces a bare surname (`:74-78` maps only the full name and the first name), so the full mapping works here only because no bare surname appears elsewhere.
- **Scan for leftovers:** I searched `dev_identity_swap.jsonl` for every original name, first name, handle, e-mail local part, e-mail domain stem, company name and IG id from the 12 source cases. The only original identifier left in lead-visible text is "Varghese" (D107). Other matches are generic words in `description` fields (e.g. "brassware", "coffee", "chaniya-choli") or the generic Bengali "mishti". Phones and IG ids are all changed.
- **Fix:** with 12 hand-picked cases that dev already got right, the claim supported is "no evidence of dependence", not "does not depend".

**S11. The counterfactual claim "and only then" is an overclaim.**
- **Where:** `:105` ("Each rubric signal moves the decision when it crosses its boundary, and only then").
- **Evidence:** 9 counterfactuals on 2 seeds cannot establish "only then". The reviewer also notes that D990 is not cleanly single-signal (`label_review.md:69`) and that D999 moves need, authority and disqualifier together (`:78`). D992 moves two signals by design.

**S12. "Indian digit grouping" is listed as a situation not in dev, but dev has it.**
- **Where:** `:31` (heading "all new relative to dev"), `:35` ("Indian digit grouping (₹3,00,000)") and `:142`.
- **Evidence:** dev D012 ("1,00,000"), D018 ("1,80,000"), D032 ("4,00,000") and D106 ("3,50,000").

### Nits

- **N1. Spend is $4.95, not $4.94.** The spend is 2.473851 + 1.164834 + 1.310731 = $4.949, which is $4.95 rounded (`:29`, `DEVELOPMENT_SUMMARY.md:550`); $4.94 is the sum of the already-rounded parts. The phrase "about 4 minutes each" is also inaccurate: `wall_seconds` are 227, 121 and 191, i.e. 3.8, 2.0 and 3.2 minutes.
- **N2. The critical-violation counts are per repeat.** "Critical violations 2 (D942, both repeats)" (`:62`) and "both repeats; 2 critical violations" (`:122`) are per-repeat means: there are 2 per repeat, 4 in total.
- **N3. The D942 quote is from one repeat, and neither repeat cites the rule.** "Both repeats explicitly cite the prompt rule" (`:125`): the quoted text is repeat 2's reason verbatim. Repeat 1 says only "('my practice' is possession)". Neither cites the rule as a rule.
- **N4. The reviewer's "every dev possessive comes with an explicit decision statement" (`:126`) is loosely worded.** Dev D065 "We run Mishtimukh" has no decision statement (it is labelled unknown), which supports the reviewer's conclusion but contradicts "every".
- **N5. The two dev-baseline consistency figures disagree.** The DEVELOPMENT_SUMMARY results table shows "—" for repeat-stable dev enquiries, while the main report (`:64`) shows 100 %.
- **N6. Test hygiene in `tests_pipeline/test_phase6_diagnostics.py`:**
  - The docstring (`:1`) says the files "rebuild byte-identically", but `:36-47` compares only the non-`derived` content and never checks that `metamorphic_plan.json` is reproduced.
  - The builder test overwrites tracked files in place and restores them in `finally`. An interrupted run leaves them modified; writing to `tmp_path` would be safer.
  - `test_identity_swap_keeps_every_dev_label` (`:62-69`) checks only that the events changed, not that the old identifiers are gone (compare S10).
- **N7. The run labels carry a doubled suffix**, e.g. "[parallel x3] [parallel x3]" in `results.json` `meta.label`. The `--label` value already contained the suffix that `run_parallel.py:131` appends.
- **N8. The prompt audit's scope is narrow.** It covers only the exported prompt pack, and the report does not discuss the 12 shared 4-grams in `prompt_audit.json`. They appear generic (e.g. "a shopify store with", from a prompt example not taken from D001), but one sentence saying so would close the point.
- **N9. Unsupported assertions in §5.1.**
  - "Real leads say 'my clinic', 'my practice' or 'my shop' often" (`:128`) has no supporting data.
  - The mitigation, that a real owner who answers would be re-scored hot (`:129`), was not tested on D942.
