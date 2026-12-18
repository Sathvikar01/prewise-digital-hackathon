# AI assistance disclosure

**Summary.** This project was built with an AI coding agent, Claude Code (Anthropic), working under the direction of the repository owner. The owner wrote the phase prompts, set the direction, and approved or overrode decisions at each gate. The agent wrote nearly all of the code, documents, datasets and tests, and ran the evaluations. Independent Claude subagents were used as reviewers, auditors, blind relabellers and research workers. The full record is in `docs/logs/DEVELOPMENT_SUMMARY.md`, with verbatim archives in `docs/logs/archive/`. Records that do not exist are marked there as unavailable (Phases 0–1 prompts and responses).

## What the AI did, by phase
| Phase | AI role | Human role |
|---|---|---|
| 0 Problem analysis | Requirements inventory, rubric analysis, 12 questions for the owner | Answered the questions and gave the review notes that shaped the architecture (LLM autonomy over semantics, deterministic verification, missing ≠ negative) |
| 1 Architecture + DAG | Drafted the architecture; an independent reviewer subagent critiqued revision 1 | Conditional approval and amendments |
| 2 Evaluation harness | Wrote the harness, contracts, the 110-case dev set and the 50-case holdout (encrypted), and the invariants. 30 subagents did reviews, audits, blind relabelling and mutation testing | Made the owner decisions on metric definitions, approved the freeze, and holds the holdout identity |
| 3 Baseline pipeline | Implemented the pipeline (agent loop, verifier, routing, identity, safety) against the frozen contracts | Prompted the phase |
| 4–5 Optimisation and submission | Ran the live baseline and the model comparison, plus 4 parallel research subagents in isolated git worktrees (qualification, reliability, safety, efficiency). Integrated and reviewed their work, wrote these deliverables | Gave one autonomous-execution prompt (archived verbatim) |
| 6 Generalisation and closure | Wrote 54 new diagnostic cases and a 12-case identity swap, ran them on the frozen agent, audited the prompt for dev-specific content, and wrote the analysis. One subagent blind-reviewed the labels and one reviewed the PR; their findings were applied or recorded. Updated the deliverables at closure | Gave the Phase 6 prompt and the closure prompt, both archived verbatim; approved the analysis and its merge |
| Holdout evaluation | Recovered and verified the original Phase 2 holdout identity without exposing it, wrote a thin CLI-transport runner over the frozen harness, ran the 50-case holdout once, and documented the result. It changed no production code, prompt, threshold or evaluator | Authorised the identity transfer in the Phase 2 session and instructed the single run |

## The LLM inside the product
The production Lead Agent calls Claude (default `claude-opus-5-5`, effort `low`, prompt `prompt-v1.3`; earlier versions are kept in the registry and in `docs/prompt_pack/` for comparison). Each audit-log entry records the model and prompt version. In this build environment no API key could be provisioned: Anthropic hosts cannot be stored as network secrets. Live runs therefore went through the logged-in Claude Code CLI with a thin adapter (`scripts/claude_cli_transport.py`) that preserves the Messages-API tool-use contract. With `ANTHROPIC_API_KEY` set, `--transport sdk` uses the Anthropic SDK directly.

## Safeguards on AI-written work
- **The evaluation cannot be graded by the system it tests.** The harness, labels and configs were frozen (hashes in `eval/MANIFEST.json`) before any production code ran. CI checks the manifest on every push. No production or research agent may modify `src/prewise_eval`, `src/prewise_contracts`, `config/*.yaml` (except tunables), `tests/` or `eval/`.
- **Holdout isolation.** The holdout set is age-encrypted. The owner holds the identity, and it was never present in the optimisation sessions. Every research subagent was told it must not access holdout data. The holdout was run once, on 2026-12-18 after development had concluded, in a separate evaluation session. The original identity reached that session encrypted to a single-use key, on the owner's explicit instruction, and was shredded after the run. Holdout results were not used for tuning.
- **Independent review.** Labels were relabelled blind by separate subagents, disagreements were resolved on record, and the harness was audited and mutation-tested. Research results were re-measured by the integrating agent before merge.
- **No fabricated results.** Every number in the reports comes from a committed `results.json` under `docs/eval/archive/`. Anything not measured is stated as not done. The holdout's `results.json` is archived encrypted to the owner's recipient, because the frozen guard refuses holdout-marked JSON; its aggregate `report.md` is committed.

## What a human should verify before relying on this
- The holdout was run through the CLI transport. The owner may re-run it once with an API key for native tool use (`docs/evaluation_report.md` §8), for reporting only.
- The owner should watch the demo video (`docs/demo/video/`) before submitting it. An AI agent recorded and edited it in this container: the application runs on model replay from the recorded production-config run, and the narration is synthetic speech (Piper TTS, public-domain LJSpeech voice). Both are disclosed in the video and in `docs/demo/video/README.md`.
- Before any production pilot, review the templates and business profile for brand voice and legal wording.
