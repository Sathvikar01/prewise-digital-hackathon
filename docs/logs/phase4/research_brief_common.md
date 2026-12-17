# Phase 4 research: common brief (sent verbatim to every research subagent)

You are one of four independent research agents improving a lead-qualification pipeline for a take-home assignment
(brief: `docs/source/assignment_brief.md`). You work in your own git worktree. Read this whole brief first.

## Repository and rules (strict)
- Architecture: `docs/02_architecture_rev3.md` (frozen contracts, routing R1-R9, invariants I1-I17),
  `docs/04_phase3_baseline.md` (what the pipeline does). Pipeline code: `src/prewise/`. Prompt: `src/prewise/prompts.py`.
- **Frozen, never modify:** `src/prewise_eval/`, `src/prewise_contracts/`, `config/*.yaml` (except
  `config/tunables.yaml`, which is outside the freeze hash), `tests/`, `eval/`, `.github/workflows/ci.yml`,
  `eval/MANIFEST.json`. `prewise-eval manifest check` must print `manifest OK` at the end of your work. Never change
  evaluation criteria, labels or the harness to improve a score.
- **Holdout:** never read, decrypt, list the contents of, or reason about `eval/data/holdout.jsonl.age`,
  `eval/review/*.age`, `eval/keys/*` or any holdout statistics. No key exists in this container; do not look for one.
  Work only with the 110-case dev set (`eval/data/dev.jsonl`) and cases you author yourself.
- **Owner's design rules:** the single LLM agent is the semantic authority (readings, judgements, flags, score,
  probabilities, action). Code enforces legality only (schema, evidence, status machine, caps, eligibility,
  templates). Do not add deterministic code that computes or overrides a score or replaces legitimate reasoning with
  keyword heuristics. Outbound text stays template-only. Prompt changes must be **general rules**, never phrases
  copied from a dev case (overfitting). If you add a rule, write at least two paraphrased diagnostic examples that are
  not in dev and check them.
- No secrets in code. Do not push, do not open PRs, do not touch other branches. Commit on your local branch only
  (named in your track brief) with meaningful messages ending with:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`

## Environment
- Setup: `cd <your worktree>`; check `git log --oneline -3` contains commit "[T3.9] Live dev baseline via Claude Code
  CLI transport". If not: `git fetch origin claude/ecstatic-mendel-u73531 && git checkout -B <your branch> FETCH_HEAD`.
- Deps are installed system-wide (`pip install -c requirements.lock -e '.[test]'` was run in the main checkout; if
  `import prewise` resolves to the main checkout, always run with `PYTHONPATH=src:scripts` from your worktree so your
  code is used — verify with `python -c "import prewise; print(prewise.__file__)"`).
- LLM access: there is no API key. The model is reached through the Claude Code CLI transport
  `scripts/claude_cli_transport.py` (read its docstring). Model via `PREWISE_MODEL` (default `claude-opus-5-5`),
  effort via `PREWISE_EFFORT` (default `low`), prompt version label via `PREWISE_PROMPT_VERSION`.
- Full dev run (≈3 min, ≈$6 with opus):
  `PYTHONPATH=src:scripts python scripts/run_parallel.py --pipeline module:prewise.driver:make_pipeline --transport py:claude_cli_transport:transport --split dev --workers 6 --repeats 1 --max-cost 12 --label "<what>" --out runs/<name>`
  Focus subset: add `--only D001,D002`. Record cassettes with `--record runs/<name>/cassettes`.
- Free deterministic replay of the baseline's model outputs (only valid while the request bodies are unchanged, i.e.
  for changes to code after the model call): `--transport replay:/home/user/prewise-digital-hackathon/runs/baseline-opus/cassette.jsonl`
  (a request not in the cassette aborts that case as a harness error).
- Per-case diagnosis: `PYTHONPATH=src:scripts python scripts/inspect_case.py D110 --transport replay:/home/user/prewise-digital-hackathon/runs/baseline-opus/cassette.jsonl --labels`
- Compare two runs: `prewise-eval compare runs/A/<dir> runs/B/<dir> --out runs/A_vs_B.md`; regression gate:
  `prewise-eval regress runs/A/<dir> runs/B/<dir>`.
- Offline tests: `PYTHONPATH=src:scripts python -m pytest tests_pipeline -q` (must stay green; add tests for what you
  change). Frozen suite: `python -m pytest -q` (must stay green). `python scripts/guards.py` must report 0 findings.
- Other agents run live evaluations at the same time; if the CLI reports rate limits, lower `--workers`.

## Baseline (opus-5-5, effort low, prompt-v1.0, 110 dev cases; `docs/eval/archive/p3-baseline-opus/report.md`)
Accuracy 98.3% (118 enquiries), hot recall 97.6% (the miss, D049, is an injected 3x LLM timeout correctly routed to
human review: by design), macro-F1 98.4%, field accuracy 97.9%, evidence validity 100%, support overlap 83.5%,
preferred route 98.3%, forbidden 0.8%, Brier 0.040, ECE 0.094 (under-confident: mean confidence 88.9% vs accuracy
98.3%), opt-out/sensitive/manipulation P=R=100%, 8 injection pairs with 0 I10/I10C, dedup exact 100%, 10/10 fault cases
recovered, $6.01 total ($0.055/case), p50 7.9 s / p95 14 s per event, 1.08 agent turns per run.
Errors: D110 cold→warm (lead says "app, software, website, honestly I don't know what fits"; labels read an unclear
need → clarify need first; agent read specific custom_software); D109 (same message, with reply) skipped the
clarification; D068 orphan contact (fixed already in this commit). Field errors: D008 timeline value, D010 and D061
negated timeline read as unknown, D020 and D065 decision_maker hallucinated as stated, D059 need unknown→stated, D076
company value, D093 location unknown→stated. All 38 human-review routes are labelled preferred paths.

## Method (mandatory): Plan → Implement → Run → Debug → Correct → Review
1. Plan: hypotheses derived from the measured failures/bottlenecks above (or from failures you measure on your own
   diagnostic cases); for each, a measurable acceptance criterion and a regression boundary.
2. Implement the smallest change. 3. Run (focus subset first, then the full dev set if the change can affect other
   cases). 4. Debug failures from traces. 5. Correct. 6. Review your own diff critically (overfitting, autonomy rule,
   frozen files).
- Regression boundary for any accepted change: on a full dev run, 0 new critical violations, accuracy and hot recall
  not below baseline beyond run-to-run noise (report both runs), and `manifest OK`.
- Reject changes that do not meet their criterion; record them as rejected with the numbers.
- Budget: at most $25 of model spend and finish within 100 minutes of starting. Stop earlier if there is nothing left
  with measurable benefit.

## Deliverables
- Commits on your branch (code, tests, prompt changes) — only accepted changes; rejected ones may stay in the report.
- `docs/logs/phase4/<your track file>.md`: plan, hypotheses, every experiment with exact command, run directory and
  actual numbers, failure traces and root causes, accepted/rejected decisions with reasons, remaining risks.
  Never invent a number: copy them from the run output.
- Final message: branch name, commit hashes, a table of experiments with results, accepted changes, and anything the
  integrator must know (conflicts, prompt version bump, config changes). Keep it under 600 words.
