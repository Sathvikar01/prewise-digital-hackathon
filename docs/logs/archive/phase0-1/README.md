# Phase 0 and Phase 1 records

## What is unavailable

Phase 0 (problem analysis) and Phase 1 (architecture and DAG) were done in earlier sessions. Their transcripts are **not available** to this archive. That means none of the following exist here:

- the owner's Phase 0 and Phase 1 prompts;
- the owner's review notes;
- the agent's responses;
- any subagent prompts or reports, including the independent review of Phase 1 revision 1 described in `docs/01_architecture_and_dag.md` §9.

Nothing in this archive reconstructs or paraphrases those prompts or responses.

## What exists

| Record | Where | What it shows |
|---|---|---|
| Commit `9b166d3` (2026-12-16 15:21 UTC), "Add Phase 0 problem analysis and Phase 1 architecture plan" | `main` | The first commit in the repository. It adds the four files below. |
| `docs/source/assignment_brief.md` | repository | The assignment brief, extracted from the uploaded .docx (sha256 prefix recorded in docs/00). |
| `docs/00_problem_analysis.md` | repository | Phase 0 problem analysis. Status line: "DRAFT, awaiting review". It ends with 12 questions for the owner (§11). |
| `docs/01_architecture_and_dag.md` | repository | Phase 1 plan. Status line: "PROPOSED (revision 2), awaiting approval". |
| `.gitignore` | repository | Added in the same commit. |

## What the documents say about the owner's input

These are the only indirect records of the owner's Phase 0 and Phase 1 instructions. They are quoted or summarised from the documents, not from transcripts.

- `docs/01_architecture_and_dag.md` names its inputs as "your Phase 0 review notes and engineering direction". Its §0 table, "How your review notes shape the design", lists seven owner instructions with their design consequences:
  1. preserve LLM autonomy over scoring and semantic decisions;
  2. verification enforces explicit constraints, not reasoning;
  3. distinguish missing information from negative evidence;
  4. separate classification, confidence and action eligibility;
  5. prefer deterministic independent verification;
  6. complete synthetic traces, with PII masking;
  7. keep contact identity separate from enquiries.
- `docs/01` §1.4 lists the rejected alternatives and why each was rejected:
  - several agents;
  - LangGraph, n8n or CrewAI;
  - a code-computed score;
  - an LLM judge;
  - free-generated outbound text;
  - verbatim-quote evidence;
  - LLM-simulated leads;
  - SQLite for tests;
  - a fallback model.
- `docs/01` §9 records an independent review of revision 1. Every finding was accepted and fixed in revision 2, and a few points were kept despite the reviewer's doubt, with reasons. The reviewer's prompt and raw report are not available.
- `docs/01` §7.1 and §7.2, and `docs/00` §11, list the decisions that were requested from the owner. The owner's answers are not recorded in the repository. The only record of the outcome is the first line of the Phase 2 prompt ([phase2/user_prompts.md](../phase2/user_prompts.md#p1)): "Phase 1 is conditionally approved."
