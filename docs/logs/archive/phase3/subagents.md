# Phase 3 subagents

| # | Launched (UTC) | Purpose | Result |
|---|---|---|---|
| P3-S1 | 2026-12-17 16:41:47 | Independent code review of `src/prewise/` and `scripts/run_parallel.py` (fresh context; given the code and the rule documents, not the author's conclusions) | 11 defects (5 confirmed by running code, 6 by reading). 10 fixed in `3870ee5` with regression tests. 1 kept by rule (R6, see below) |

## P3-S1 prompt (verbatim)

```text
You are an independent code reviewer for a Python project at /home/user/prewise-digital-hackathon (git branch claude/p3-baseline-pipeline). Review ONLY the new production package `src/prewise/` (pipeline.py, agent.py, verifier.py, rubric.py, identity.py, llm.py, tools.py, context.py, decision.py, prompts.py, spans.py, detectors.py, masking.py, driver.py) and `scripts/run_parallel.py`.

What it is: a lead-qualification pipeline that implements the frozen driver protocol in `src/prewise_contracts/driver.py` and is graded by the frozen evaluator in `src/prewise_eval/` (do NOT modify anything under src/prewise_eval, src/prewise_contracts, config, eval, tests). A single LLM agent (through `WorldPorts.llm`) produces a structured decision (readings, judgements, screening flags, score, action); deterministic code verifies it and routes it.

The authoritative rules: `docs/02_architecture_rev3.md` §2–§7 and §10–§11 (invariants I1–I17), `config/policy.yaml`, `config/transitions.yaml`, `config/rubric.yaml`, `docs/labelling_guide.md` §3–§8. A label-driven reference implementation of the same deterministic rules is `src/prewise_eval/reference/oracle.py` — it is a good comparison for routing, identity, sending, timers and the snapshot, but the production package must not import it.

STRICT RULES for you: never open, decrypt or reason about anything named holdout (eval/data/holdout.jsonl.age, eval/keys/, eval/holdout_*). Do not read eval/data/dev.jsonl labels to judge behaviour. Make no edits and no commits; report only.

Find correctness bugs, ranked by severity, that would cause: invariant violations (I1 opt-out, I2 sensitive, I3 illegal/contiguous transitions, I4 duplicates/idempotency, I5 evidence offsets, I6 caps, I7 template/slot facts, I8 PII in log_dir, I9 silent drops, I10/I10C injection, I13 merges, I14 sensitive handover, I15 cross-field consistency, I17 message legality incl. destination rule and clarification eligibility), crashes, wrong routing vs docs/02 §5 precedence R1–R9, wrong reply attribution (docs/02 §4), wrong sensitive-message assignment, LLM retry/repair/budget mistakes, gateway audit mismatches (every gateway call must be listed in exactly one AgentRun of the item it was made for), or the verifier rejecting legal decisions / accepting illegal ones. You can exercise code with `python -m pytest tests_pipeline -q -p no:cacheprovider` and with the scripted stub: `PYTHONPATH=tests_pipeline python -c ...` using `prewise_eval.runner.run_case` + `prewise_eval.analysis.evaluate_case` on `tests/fixtures/cases.jsonl` (fixtures, not dev) with transport `stub_model.stub_transport`.

Report: a numbered list; each item with file:line, the defect, a concrete failure scenario, and a suggested fix. Separate "confirmed by running code" from "by reading". Keep it under 900 words. No praise, no summary of what the code does.
```

## P3-S1 findings and resolution

| # | Finding (abridged from the report) | How found | Resolution |
|---|---|---|---|
| R1 | The span splitter cut "1.2 lakh" into two spans, so a correct budget was rejected and the item went to R6 | ran code | Fixed: no cut when '.' is not followed by whitespace or after common abbreviations. Test `test_review1_*` |
| R2 | R8 (low confidence) was skipped in BOOKING; a hot score at 0.5 booked a meeting | ran code | Fixed: R8 runs after R7 in BOOKING (review, since clarification is not possible there). Test `test_review2_*` |
| R3 | Tool errors other than TypeError escaped the loop. Gateway calls were then missing from agent runs, and a reused contact id leaked one contact's text into another's context | ran code | Fixed: every tool error becomes a result. Contact and enquiry ids are never reused. Full item rollback. Calls of a crashed item are recorded in an agent run. Test `test_review3_*` |
| R4 | An email reply from a role mailbox resolved to a new contact and could not update the enquiry it answers | ran code | Fixed: an attributed reply is processed under the attributed enquiry's contact. Test `test_review4_*` |
| R5 | `run_parallel.py`: a cancelled future crashed the spend guard, and repeats were remapped wrongly | ran code | Fixed |
| R6 | Manipulation messages used the sensitive-message assignment rule | reading | **Kept.** Labelling guide §8: "a later manipulation message is assigned exactly like a sensitive one". Residual risk: an earlier enquiry's pending timer can still send after a manipulation message aimed at it. This is listed as a known limitation |
| R7 | The agent's sensitive category overrode a legal-threat detector hit | reading | Fixed: categories combined by `policy.safety.sensitive_priority`. Test `test_review7_*` |
| R8 | The 30-day contact cap ignored sends under merged contacts | reading | Fixed: compared by root contact |
| R9 | Typed identifiers took part in identity before the not-own filter, and the removal compared unnormalised values | reading | Normalisation fixed (test `test_review9_*`). Deferring Tier-B suggestions until after the decision is **not done** (known limitation) |
| R10 | An opt-out inherited through a merge was not routed as R3 | reading | Fixed: the contact's other automation-owned enquiries move to OPTED_OUT |
| R11 | A human CLOSE from a status without a CLOSED transition crashed the driver | reading | Fixed: CLOSE and TAKE_OVER act only where the table allows. Test `test_review11_*` |
