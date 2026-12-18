# Development and agent-interaction archive

This archive holds the primary records behind [`docs/logs/DEVELOPMENT_SUMMARY.md`](../DEVELOPMENT_SUMMARY.md). They are organised by phase.

| Phase | Files | Content |
|---|---|---|
| 0 and 1 | [phase0-1/README.md](phase0-1/README.md) | What survives from the earlier sessions (one commit and three documents). The transcripts are unavailable. |
| 2 | [phase2/user_prompts.md](phase2/user_prompts.md) | Every user prompt of the Phase 2 session, verbatim, with timestamps (P1 to P4; P4 opens Phase 3 and decides the Phase 2 open items). |
| 2 | [phase2/agent_responses.md](phase2/agent_responses.md) | Every text response the main agent wrote, in order, plus its one question to the user (F10). Short progress notes are included. |
| 2 | [phase2/subagents.md](phase2/subagents.md) | Every subagent launch (30) and every follow-up instruction sent to a running or finished subagent (8). Each entry has the full prompt and the final response. |
| 2 (other records) | [`docs/logs/phase2/`](../phase2/) | The development log with traceability and chronology, the architecture reviews, the code review, the audits, re-audits and re-checks, the resolutions, the label review and the final verification. These were written and committed during Phase 2. |
| 3 | [phase3/user_prompts.md](phase3/user_prompts.md), [phase3/subagents.md](phase3/subagents.md) | Phase 3 (baseline): the relayed owner instructions verbatim and the one subagent (code review). |
| 4–5 | [phase4/user_prompts.md](phase4/user_prompts.md), [phase4/agent_responses.md](phase4/agent_responses.md), [phase4/subagents.md](phase4/subagents.md) | Phases 4–5 (optimisation and submission): the owner prompt, the agent's text responses, and the four research-track subagents, all verbatim and redacted. |
| 6 | [phase6/user_prompts.md](phase6/user_prompts.md), [phase6/agent_responses.md](phase6/agent_responses.md), [phase6/subagents.md](phase6/subagents.md) | Phase 6 (generalisation and overfitting) and the closure: both owner prompts (P6-1, P6-2) verbatim, the main agent's text responses up to the archive time, and both subagents' prompts and reports (blind label reviewer, PR reviewer). Produced by `scripts/archive_session.py --out docs/logs/archive/phase6` with the e-mail redaction; tool outputs are not archived (their effects are in git and `docs/eval/archive/p6-*`). |
| Holdout | [holdout/user_prompts.md](holdout/user_prompts.md) | The holdout evaluation (2026-12-18): the owner's three prompts in the evaluation session and two in the Phase 2 session, verbatim. Written by hand; no secrets, holdout cases or labels. The run's redacted output is in `docs/eval/archive/holdout-final-prod-v13/`. |

## Sources and method

- **Main session transcript.** The Phase 2 session began with the Phase 2 prompt on 2026-12-16 15:30 UTC. The archive covers its records up to 2026-12-17 15:02:33 UTC, when the subagent that built this archive was launched. The transcript is a local JSONL file in the session container and is not committed.
- **Subagent transcripts.** 19 Phase 2 subagent transcripts survive in the same container and are not committed. Their final responses are archived here.
- **Extraction.** A script extracted the records from these files and applied the redaction rules below. The script is not committed.
  - **User prompts:** user messages that are plain text. Excluded are tool results, harness and system injections, task notifications, subagent hand-backs, skill text and compaction summaries.
  - **Agent responses:** the assistant's text blocks.
  - **Subagent prompts:** the `Agent` and `SendMessage` tool inputs.
  - **Final responses:** the subagent hand-back reports that the harness delivered into the main transcript. Each is matched to its launch or follow-up through the completion notification that follows it.
- **Tool calls and tool outputs are not archived.** The committed logs in `docs/logs/phase2/` (notably `final_verification.md`) preserve the actual command outputs that decided something.

## Redaction rules

1. **Protected holdout content.** Holdout case ids are the letter H followed by three digits. Of these, H005, H010, H016, H022, H028, H035, H040, H041, H044 and H051 to H059 are retired: they are permanently excluded from protected evaluation, so they are no longer protected.
   - Every line, bullet or table row that names any other holdout id is replaced by `[holdout detail withheld]`. So are the lines nested under such a bullet.
   - Runs of consecutive withheld lines are collapsed into one marker.
   - The prompts and final responses of the two subagents that authored and blind-relabelled the nine current replacement cases (S25 and S28) are reduced further. Only file paths and validation summaries are kept, because their remaining lines describe individual protected cases without naming them.
   - The session's compaction summaries are not used. They restate history including holdout details.
2. **Secrets.** Anything matching an age secret key, a GitHub token, an API key, a bearer token or a private key is replaced by `[secret redacted]`. The archive contains none. The path of the holdout identity file appears; its contents do not.
3. **Personal data.** Real email addresses become `[email redacted]`. Synthetic addresses on reserved domains (`.example`, `example.com`) and the commit attribution address are kept. Account or organisation UUIDs inside URLs become `[redacted]`.
4. **No fabrication.** Nothing missing is reconstructed. Where a record does not exist, the archive says so.

## Unavailable and deleted records

| Record | Status |
|---|---|
| Phase 0 and Phase 1 session transcripts: user prompts, agent responses, the subagent review of Phase 1 revision 1 | **Unavailable.** These sessions predate this one; see [phase0-1/README.md](phase0-1/README.md). |
| Subagent transcript `a3071d48cc5c33a2a` (S4, author dev cases part C) | **Deleted** on purpose because it contained protected holdout plaintext. The prompt and final report survive in the main transcript and are archived. |
| Subagent transcript `af55f9a2d53ced1f6` (S6, author holdout cases part H1) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. |
| Subagent transcript `aed83f6782bac5de4` (S7, author holdout cases part H2) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. |
| Subagent transcript `a4a8a106f8fed2d21` (S9, blind relabel holdout part A) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. |
| Subagent transcript `ad8c54cac0dfce186` (S10, blind relabel holdout part B) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. |
| Subagent transcript `a9197ae9da19ed7d4` (S12, blind relabel dev part C) | **Deleted** (holdout plaintext). Prompt and final report archived. |
| Subagent transcript `a661957304b4ce09f` (S17, T2.7 dataset audit) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. The committed redacted copy is `docs/logs/phase2/audit_datasets.md`. |
| Subagent transcript `a2fe1d496ec84acb8` (S24, dataset re-audit) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. The committed copy is `docs/logs/phase2/reaudit_datasets.md`. |
| Subagent transcript `a950119094f130c0a` (S25, author nine new holdout cases) | **Deleted** (holdout plaintext). Prompt and final report archived, strongly redacted (rule 1). |
| Subagent transcript `a274b0f9da6dbfb72` (S28, blind relabel nine new holdout cases) | **Deleted** (holdout plaintext). Prompt and final report archived, strongly redacted (rule 1). |
| Subagent transcript `a5de834b2d97ca97b` (S30, focused dataset re-check) | **Deleted** (holdout plaintext). Prompt and final report archived, redacted. The committed copy is `docs/logs/phase2/recheck_datasets.md`. |
| Intermediate tool outputs and task-output files of all subagents | Not archived (rule: no tool outputs). Those containing holdout text were deleted. |
| Separate final responses for two follow-ups queued into running subagents (S15 at 02:28, S18 at 05:03 UTC) | None exist. Their outcomes are part of the next hand-back of the same subagent. |
| Final response to the S18 finalisation follow-up of 2026-12-17 15:01 UTC | Not yet delivered when the archive was cut. It belongs to the Phase 2 finalisation and will be added when maintained. |
| The holdout plaintext, the authors' generator scripts and the second labellings | Deleted from the scratchpad after the freeze PR was raised. The case-level record is in the encrypted `eval/review/holdout_review.md.age`. |

The main session transcript still contains some holdout text from tool output. It is not committed, and the agent's final Phase 2 report asks the owner to delete the session once finished.
