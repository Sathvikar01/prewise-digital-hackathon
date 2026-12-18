"""Run the protected holdout through the frozen harness with the Claude Code CLI transport.

`prewise-eval run --split holdout` accepts only the `oracle`, `live` and `replay` transports, and `live` needs an
Anthropic API key. No API key could be provided to the cloud sessions (docs/logs/DEVELOPMENT_SUMMARY.md, Phase 4
Step 1), and every development measurement used `scripts/claude_cli_transport.py` instead. This wrapper does exactly
what `prewise_eval.cli.cmd_run` does for `--split holdout`, with that transport in place of `live`:

- it loads the cases with the frozen `load_holdout` (age decryption into memory; retired ids refused);
- it builds the pipeline with the frozen `make_pipeline` factory, which never sees a case;
- it calls the frozen `run_experiment(split="holdout")` and `save`, which redact per-case results before anything is
  written and keep no partial files for the holdout;
- it refuses recording (a cassette would hold holdout plaintext, I16), and runs serially (one case at a time);
- the CLI transport runs `claude -p --no-session-persistence` in an empty temp directory, so no transcript is kept.

Nothing in src/, config/ or eval/ is changed or monkey-patched.

    PYTHONPATH=src:scripts python scripts/run_holdout_cli.py --identity KEY --holdout-run-approved \
        --max-cost 10 --label "..." --out runs/H
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--identity", required=True, help="age identity file for the holdout")
    ap.add_argument("--holdout-run-approved", action="store_true")
    ap.add_argument("--pipeline", default="module:prewise.driver:make_pipeline")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--max-cost", type=float, default=10.0)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    if not a.holdout_run_approved:
        raise SystemExit("the holdout opens only with --identity and --holdout-run-approved (single use, after the freeze)")

    from prewise_eval.cli import _driver_factory
    from prewise_eval.data import load_holdout
    from prewise_eval.experiment import run_experiment, save
    from claude_cli_transport import transport

    cases = load_holdout(a.identity)
    doc = run_experiment(cases, _driver_factory(a.pipeline), pipeline=a.pipeline, split="holdout",
                         transport=transport, repeats=a.repeats, label=a.label, max_cost_usd=a.max_cost,
                         progress=(lambda m: print(m, file=sys.stderr)) if a.verbose else None,
                         partial_dir=Path(a.out))
    doc["meta"]["transport"] = "claude-code-cli (scripts/claude_cli_transport.py)"
    d = save(doc, Path(a.out))
    s = doc["summary"]["metrics"]
    print(json.dumps({"run_dir": str(d), "aborted": doc["meta"]["aborted"], "spent_usd": doc["meta"]["spent_usd"],
                      **{k: s[k]["mean"] for k in ("hot_recall", "accuracy", "route_preferred", "violations_critical")}},
                     indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
