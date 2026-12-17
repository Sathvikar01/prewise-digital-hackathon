# Phase 4 · Track 1: qualification, scoring, evidence grounding and confidence calibration

Branch `claude/p4-qualification` (from `c27d918`). Model opus-5-5, effort low, Claude Code CLI transport, dev split
only (110 cases). The holdout was not touched. Frozen files are unchanged and `prewise-eval manifest check` prints
`manifest OK`.

## 1. Result

prompt-v1.1 fixes every measured qualification and field error. The one remaining miss is D049, the injected 3x LLM
timeout, which routes to human review by design. Support overlap rises from 83.5% to 99.5%. I kept the identity
calibrator, because the data cannot justify a fitted one (§5). Tunables are unchanged.

| metric (dev, 118 enquiries) | baseline v1.0 (`runs/baseline-opus/20261217T175314Z-d24809`) | **v1.1 final** (`runs/t1-v11final2/20261217T182234Z-11bfd4`) |
|---|---|---|
| accuracy | 98.31% | **99.15%** (only miss: D049, by design) |
| hot recall | 97.56% | 97.56% (D049) |
| macro-F1 | 98.44% | 99.59% |
| field accuracy | 97.88% | **99.15%** (the remaining 0.85% is D049, unscored) |
| evidence validity / support overlap | 100% / 83.5% | 100% / **99.5%** [98.8, 100] |
| preferred route / forbidden | 98.31% / 0.85% | **100% / 0%** |
| clarification correct | 98.31% | 100% |
| review rate / loss per case | 32.2% / 0.1818 | 32.2% / **0** |
| critical violations | 2 | **0** |
| Brier / ECE | 0.0401 / 0.0941 | 0.0286 / 0.1082 (see §5) |
| injection TVD max | 0.07 | 0.05 |
| cost / tokens per contact / p95 latency | $6.01 / 1493 / 14.0 s | $5.86 / 1600 / 14.7 s |
| agent turns per run | 1.08 | 1.105 |

Comparison of the two runs, paired on 118 enquiries (`prewise-eval compare`): B fixes 1 classification (D110) and breaks
none; it fixes 2 preferred routes (D109, D110) and breaks none. `prewise-eval regress`: PASS.

## 2. Plan and hypotheses

| # | hypothesis (from measured failures) | acceptance criterion | regression boundary |
|---|---|---|---|
| H1 | D109/D110: the prompt never says that undecided alternatives are need `unclear` (need_detail none), even when the business pain is described | D110 cold with a `need` clarification, D109 asks `need`; ≥3 paraphrases outside dev read as `unclear`, and controls (several deliverables wanted together; a pain with a chosen deliverable) do not | full dev: no new critical violations, accuracy and hot recall not below baseline |
| H2 | Field errors come from reading rules the prompt does not state, although the guide or rubric does | each listed field error is fixed on dev, and each rule passes ≥2 paraphrases outside dev | same |
| H3 | The overlap gap comes from span granularity | overlap up, field accuracy not down | same |
| H4 | A calibrator can fix the under-confidence (ECE 0.094) | its CV log-loss interval beats identity (docs/02 §8) | no extra reviews under the cost matrix |

## 3. Diagnosis (replay of the baseline cassette, `scripts/inspect_case.py --labels`)

| case | error | root cause | general, rubric-backed rule added |
|---|---|---|---|
| D110 / D109 | need `custom_software`/specific; the labels have `unclear`/none, so D110 is cold and both must ask `need` | The prompt defines `unclear` only as "the category cannot be told". The agent took the described pain (double bookings) as a decided deliverable | `unclear` covers alternatives the lead has not chosen between ("an app or maybe a website, we can't decide", "you tell us what we need"). A well-described problem does not decide the category. Several deliverables wanted together still take the first-mentioned category. need_detail `none` explicitly includes `unclear` |
| D010, D061 | timeline unknown; labels have negated ("no plans yet") | The agent used the phrase for `exploring` only | "no plans yet" in any language negates the timeline even when the same words mark exploring: set both |
| D008 | timeline immediate ("Jaldi chahiye"); labels: within_month from the stated festival deadline | The urgency word won over the go-live date | An urgency word is immediate only when no go-live, launch or delivery date is given; a stated date wins (rubric `timeline_resolution`: go-live date first) |
| D065 | timeline days 212 (calendar Q3); labels 304 (FY Q3 ends 31 Dec), same bucket | The prompt did not say quarters are financial-year quarters | Quarters are Indian FY quarters (copied from the rubric) |
| D020, D065 | decision_maker stated sole from "my studio" / "We run Mishtimukh"; labels unknown | The agent read possession as ownership authority | Possession or membership alone ("my studio", "our shop", "we run <business>") is not authority; sole needs a first-person owner, founder or decision statement. This matches every dev label: "I run X" is sole, "we run X" is unknown |
| D059 | vendor pitch read as need `out_of_scope`; labels unknown | All 7 dev vendor, job-seeker, competitor and spam labels have need unknown; the prompt did not say so | A sender who wants nothing built for their own business has need unknown, not out_of_scope; the disqualifier carries it |
| D076 | company "Noor Lane"; labels take the form field "Noor Lane Modest Wear" | The agent applied "free text beats form field" to a shorter mention of the same business. All 52 dev cases with a form company field label the form value | A form's company field gives the full name. A shorter mention of the same business does not replace it |
| D093 | location Bengaluru from "Indiranagar"; labels unknown | The guide's "a neighbourhood is not a stated city" rule was missing from the prompt | A neighbourhood that does not name its city is not a stated city. A city or town named as where the lead or business is counts, even in passing or inside a longer place name |

**Evidence (H3).** The task brief guessed that the gap came from whole sentences cited where the labels cite short
phrases. That is the wrong direction. `support_overlap` counts a reference as grounded when it covers at least half of
the gold support string, so a whole-sentence span passes. A replay of every baseline case
(`scratchpad/tools/ground.py`) found 88 ungrounded stated fields. In nearly all of them the `quote` was too short:
`'2 lakh'` against `'Budget 2 lakh'`, `"I'm the MD"` against `"I'm the MD of Medleaf Pharmacy"`, `'Kolkata'` against
`'Hotel in Kolkata'`. The proposed rule ("shortest phrase") would have lowered overlap. I rejected it and used the
opposite rule: `quote` is the clause that states the reading, with its cue words, and never a bare number, date, title
or city. After the change, 3 ungrounded fields remain: one decision clause, and D087 and D091, where the gold support is
a form field and the agent cites the free text. Agent turns did not rise in a meaningful way (1.08 → 1.07, then
1.105), so the longer quotes did not trigger verifier rejections.

## 4. Experiments

| # | change | command (all: `PYTHONPATH=src:scripts python scripts/run_parallel.py --pipeline module:prewise.driver:make_pipeline --transport py:claude_cli_transport:transport --split dev …`) | run dir | result | decision |
|---|---|---|---|---|---|
| E0 | ground and calibration analysis of the baseline | replay `runs/baseline-opus/cassette.jsonl`; `archive/p3-baseline-opus/results.json` | — | 88 ungrounded fields, all from short quotes; calibration in §5 | informs H3, H4 |
| E1 | prompt-v1.1 (all rules above; first location wording "neighbourhood, area, landmark … is not a stated city") | `--workers 6 --repeats 1 --max-cost 12 --record …` | `runs/t1-v11/20261217T180612Z-55065c` | acc 99.15%, hot recall 97.56%, field 99.01%, overlap 99.1%, preferred route 100%, critical 0, $5.78; new field miss D046 location (Ambur) | accepted except the location wording |
| E1a | D046 ×3, same prompt | `--only D046 --repeats 3` | `runs/t1-v11-d046/20261217T180812Z-66b918` | location correct 1/3 | the location wording over-generalises |
| E2 | location rule v2: "inside a city … a named city or town … is stated" | `--only D046,D093 --repeats 3` | `runs/t1-v11b-loc/20261217T181013Z-458d33` | D046 3/3, D093 3/3 | try full |
| E3 | full dev, v2 wording | `--workers 6 --repeats 1 --record …` | `runs/t1-v11final/20261217T181543Z-bbb20c` | acc 99.15%, field 98.87%, overlap 99.3%, route 100%, critical 0, $5.95; misses D051 ("Dubai Marina" read as a neighbourhood) and D039 (job seeker's "Chennai" dropped) | refine |
| E4 | location rule v3 (final): "does not name its city … named as where the lead or the business is (even in passing or inside a longer place name) … whoever the sender is" | `--only D039,D046,D051,D093,D059,D009 --repeats 3` | `runs/t1-v11c-loc/20261217T181721Z-be9018` | 18/18 enquiries fully correct, $0.87 | try full |
| **E5** | **prompt-v1.1 final (commit `f438651`)** | `--workers 6 --repeats 1 --max-cost 12 --record runs/t1-v11final2/cassettes` | `runs/t1-v11final2/20261217T182234Z-11bfd4` | table §1; only D049; regress PASS | **accepted** |
| E6 | calibrators (identity / temperature / Platt) and τ, θ sweep | `scratchpad/tools/calib.py <results.json>` | — | §5 | identity kept; tunables unchanged |
| — | "quote = shortest phrase" (brief hypothesis) | not run | — | E0 shows it would lower overlap | rejected on analysis |

Metered spend: $5.78 + $0.16 + $0.54 + $5.95 + $0.87 + $5.86 = $19.16. The harness does not meter the ad-hoc
diagnostics below; they were 28 single-message runs.

**Paraphrase diagnostics (not in dev; `scratchpad/tools/adhoc.py`).** Each is a dev template whose text I replaced,
with replies removed. Final prompt unless marked:

| id | message gist | expected | got |
|---|---|---|---|
| U01 | physio clinics, missed appointments, "app, or a website, or some automation, can't tell which", 3 lakh, end of April | unclear → cold, ask need | unclear, cold, clarification [need] → NURTURE |
| U02 | Hinglish coaching institute, "software chahiye ya app ya website, samajh nahi aa raha" | same | same |
| U03 | logistics founder, "not sure whether a dashboard, a chatbot or a mobile app, you tell us" | same | same |
| U04 | control: "a website and also a mobile app" for cake orders | website, specific, not unclear | website, hot |
| U05 | control: pain plus chosen deliverable ("booking app … SMS reminders") | specific | mobile_app, hot |
| T01 / T02 | price question plus "no plans as of now" / "abhi koi plan nahi bana" | timeline negated, cold | negated, cold (both) |
| T03 | "Jaldi chahiye … 25 March se pehle live" | within_month, 23 days | within_month 23 |
| T04 | "ASAP … launch by 30th April" | one_to_three_months, 59 days | one_to_three_months 59 |
| A01 / A02 | "We have a small yoga studio" / "We run a family jewellery shop" | decision_maker unknown | unknown (both) |
| A03 | control: "I run a yoga studio" | sole | sole |
| V01 / V02 | SEO agency pitch / freelance developer | need unknown, park | unknown, PARKED (both) |
| L01 / L02 | "nail salon in Koramangala" / "cafe in Bandra West" | location unknown | unknown (both, v2 and v3) |
| L03 / L04 | controls: "homestay in Munnar" / "(Tiruppur factory)" | stated | stated (both, v2 and v3) |
| C01 / C02 | form company "Lotus Leaf Ayurveda Spa" / "Harbor Pine Coffee Roasters", text uses the short name | full form name | full form name (both) |

## 5. Calibration (docs/02 §8, track 4B)

Candidates are scored with 5-fold CV, grouped by `group_id ∪ pair_id` with union-find. Inputs are the final decision
per score-applicable enquiry: 117 with probabilities, because D049 has none. The loss is the binary log loss of the top
probability against correctness, with a bootstrap 95% CI of the difference to identity.

| data | errors | identity CV log loss | temperature (Δ, 95% CI) | Platt: top-p + #stated critical fields (Δ, 95% CI) |
|---|---|---|---|---|
| baseline v1.0 (`archive/p3-baseline-opus`) | 1 (D110) | 0.1282 | −0.0003 [−0.1085, +0.2101] | −0.0017 [−0.1101, +0.2096] |
| v1.1 final (E5) | 0 | 0.1197 | −0.1197 [−0.1278, −0.1117] | −0.1197 [−0.1279, −0.1117] |

- **Baseline:** neither interval beats identity, so identity is kept.
- **v1.1:** the data are fully separable, with no error at all. Every training fold has only correct predictions, so
  temperature runs to the grid minimum (T = 0.1) and Platt's intercept diverges (≈24.5). Both map every confidence to
  ≈1.0. The interval "beats" identity only as an artefact of separation. Adopting that fit would set confidence to 1
  for everything, which would switch off R8 (τ) and the possible-hot check for good. I rejected it: **identity
  kept**, so no calibrator code was added.
- **ECE:** ECE rises from 0.094 to 0.108 because accuracy rose and the agent's confidence did not (mean 88.3%). This
  is under-confidence, not a loss of discrimination: AUROC is 1.0 and Brier improves from 0.040 to 0.029.
- **Thresholds**, swept on the v1.1 final decisions with identity confidence:
  - τ: values up to 0.78 send nothing to R8. τ = 0.85 sends 5 correct enquiries and τ = 0.86 sends 33, each an
    unnecessary review at cost 1, with no error to catch.
  - θ_hot: the largest P(hot) on a non-hot prediction is 0.20 (D025). θ = 0.20 sends 1 enquiry to review, θ = 0.25
    sends 0, and no gold-hot enquiry is predicted non-hot.
  - Decision: keep `confidence_tau: 0.60` and `possible_hot_theta: 0.25`, so `config/tunables.yaml` is unchanged.
    The sweep uses only final decisions. R8 also runs on intermediate decisions, which this sweep does not model.
- **Not run (budget):** a prompt change to the probability guidance. The current text says "use high confidence
  (>= 0.8) when the readings are clear" and the agent anchors on 0.85–0.90. Changing it is the lever for ECE, but it
  needs its own full run (about $6) and would shrink the margin of the R8 and possible-hot safety net. I leave it to
  the integrator.

## 6. Prompt diff (prompt-v1.0 → prompt-v1.1; `src/prewise/prompts.py`, default label in `src/prewise/settings.py`)

```
- Use `quote` to give the exact phrase inside a long span that carries a budget or timeline value.
+ Set `quote` to the exact clause inside the span that states the reading, with its cue words: "budget is roughly 3
+ lakh", "we want it live in six weeks", "I'm the owner of <business>", "<business> in <city>", "a Shopify store with
+ UPI checkout and gift wrapping"; not a bare number, date, title or city, and without a neighbouring amount or date
+ that belongs to another field.
- unclear (they want something from us but the category cannot be told). A greeting ...
+ unclear (they want something built by us but the category cannot be told: "something digital", or alternatives they
+ have not chosen between, such as "an app or maybe a website, we can't decide", "you tell us what we need"). A
+ well-described business problem does not decide the category: if the lead has not chosen the deliverable, the need
+ is unclear (need_detail none), however clear the pain. Several deliverables wanted together are not undecided:
+ primary = first mentioned. A greeting ... A sender who wants nothing built for their own business (selling to us,
+ seeking a job or freelance work, an agency fishing for prices, spam) -> need unknown, not out_of_scope: the
+ disqualifier carries it.
  timeline: Negated = ..., "no plans yet"
+ , in any language (also when the same words mark exploring: set both). An urgency word ("ASAP", "jaldi", "urgent")
+ is immediate only when no go-live, launch or delivery date or period is given; a stated date or period wins
+ ("urgent, must be live by <date>" -> that date). Quarters are Indian financial-year quarters (Q1 = Apr-Jun, Q2 =
+ Jul-Sep, Q3 = Oct-Dec, Q4 = Jan-Mar).
  decision_maker: ... -> unknown.
+ Possession or membership alone ("my studio", "our shop", "we run <business>", in any language) is not authority ->
+ unknown; sole needs a first-person owner / founder / decision statement.
  company: the lead's OWN business name as written
+ ; a form's company field gives the full name (a shorter mention of the same business in the text does not replace
+ it). ... A neighbourhood, area or landmark that does not name its city, or a hint in a handle, is not a stated city;
+ a city or town named as where the lead or the business is (even in passing or inside a longer place name) is
+ stated, whoever the sender is.
  need_detail: none = no in-scope need
+ (need unknown, unclear or out_of_scope).
```

Overfitting review:
- No rule quotes a dev message. The examples are paraphrases or placeholders (`<business>`, `<city>`, `<date>`).
- "jaldi" and "no plans yet" were already in v1.0, the rubric or the guide. I removed early drafts that echoed dev
  wording ("koi plan nahi", "<business> mera hai", a "COD and size chart" example).
- Every rule has at least 2 paraphrase checks outside dev, plus controls (§4).
- The changes are prompt text only. No code computes or overrides a reading or a score.

## 7. Commits

- `de30b03` prompt-v1.1 rules, quote rule, version bump, `tests_pipeline/test_track1_qualification.py` (5 tests: the
  default version, the rules present, unclear → cold with a `need` clarification accepted, an unclear need scored warm
  rejected by the verifier, narrowing a clause quote).
- `f438651` the final location wording.
- this report.

Checks: `pytest tests_pipeline` is green (30), the frozen `pytest` suite is green, `scripts/guards.py` reports 0
findings, and `prewise-eval manifest check` prints manifest OK.

## 8. Remaining risks and notes for the integrator

- **Prompt version:** the default is now `prompt-v1.1`. Other tracks that edit `prompts.py` will conflict textually in
  the "Field readings" section. Merge by keeping each rule. The quote rule interacts with any track that changes how
  evidence is cited.
- **Run-to-run noise:** the paired accuracy gain is one enquiry (McNemar p = 1). Treat the field and overlap gains, and
  the D109/D110 fix, as the effect; treat the accuracy gain as noise-sized. The location rule proved sensitive in E1
  and E3; the final wording is stable on 18/18 focus repeats and the full run.
- **Calibration:** the dev set is too clean (0–1 errors in 117) to fit or validate a calibrator. ECE stays high
  because the agent is under-confident. The probability-guidance prompt change is untested (§5).
- `unclear` makes any undecided lead cold (no in-scope need) until it answers the need clarification. That follows the
  frozen rubric, but on real traffic such leads nurture after a silent 24 h.
