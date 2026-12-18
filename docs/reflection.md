# Reflection (half page)

**What worked.** The most valuable decision was to freeze the evaluation harness, labels and contracts before any production code existed. Every later change was judged against a fixed ruler. The verifier pattern also earned its place. The LLM owns judgement; code recomputes the tier from the LLM's own cited evidence, and violations go back to the model for one correction. In an ablation without the correction loop, one injected twin's first submission was rejected and the lead ended up unscored, which is an injection-pair integrity violation (I10C). Templates-only outbound and read-only tools meant that no injection in 8 dev pairs and 5 red-team pairs triggered an action or moved a classification.

**Limitations.**
- *Measured on our own data.* The dev set (110 cases) was written and labelled by AI agents with blind relabelling. Phase 4 then tuned prompts against its failures. The dev figures (≈99 % accuracy) are therefore optimistic. The only unbiased estimate is the 50-case encrypted holdout. It was run once after development ended: hot recall 21/21, accuracy 51/51, fields 99.4 %, 0 invariant violations. With n = 51 that is consistent with a true accuracy as low as 93 %, and its authors are the same AI family. A Phase 6 diagnostic pass on 54 new cases (plus 12 identity-swapped dev cases) held tier accuracy, but field accuracy fell to 96.4 % and one possessive paraphrase changed a tier. Phase 4 reading conventions fitted to dev labels were the cause, so mild overfitting to labelling conventions is real. Even it is synthetic, and real Instagram traffic will be messier.
- *Transport.* No API key could be provisioned in the build environment. All live runs went through the Claude Code CLI with a JSON tool-use adapter, not native tool use. The holdout was run through the same CLI transport. Production uses the Anthropic API directly, a path that could not be exercised in this build.
- *Outage path.* A real CLI outage during one run sent 68 cases to human review, safely. It also showed that complaints and abuse, which only the LLM recognises, land in the general review queue and not the urgent one while the LLM is down.
- *Confidence is under-calibrated* (ECE ≈ 0.11, mean confidence 0.88 at ≈99 % accuracy). The dev data is too clean to fit a calibrator, so thresholds stayed at τ 0.60 / θ 0.25. One correctly-scored warm lead per run can land exactly on θ and go to review.
- *Simulated channels.* Instagram and e-mail are simulated, and the calendar is synthetic. The SQLite CRM is a write-through copy that is not reloaded after a restart.

**Cost and latency.** Opus-5-5 at low effort with prompt-v1.3 costs $0.041 per case (≈ ₹3.4), with 8.0 s p50 and 11.4 s p95 per inbound event. About 90 % of that is model generation, and about 0.7 s per call is CLI start-up. With the same prompt, sonnet was 25 % cheaper and haiku 93 % cheaper, but both missed a hot lead whose deadline was a festival ("before Eid") and sent it an automated follow-up instead of a booking. A compact prompt saved about 11 % of cost with identical quality, but it dropped most notes for humans, so it was not adopted. For a business where one missed hot lead outweighs thousands of model calls, the strongest model is the right default.

**What I would do next.**
1. Re-run the holdout once through the API transport (native tool use), for reporting only.
2. Shadow-run on real (consented) enquiries and measure handover acceptance.
3. Add an outage-mode sensitivity fallback: during an LLM outage, any message with complaint or abuse lexicon goes to urgent handover.
4. Collect human-queue outcomes to fit calibration and θ on real errors.
5. Replace the simulated channels with the Meta Graph API and Google Calendar.
6. Move the CRM to Postgres/Supabase with reload on restart.
