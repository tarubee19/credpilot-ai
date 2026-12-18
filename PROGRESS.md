# Progress

Last updated 2026-12-19. Branch `dev`, local commits only; nothing pushed.

## Done
Phases 0–13 and 15 (see [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)).

## Tests
75 passed, 0 failed (43 unit, 23 workflow, 9 API). Browser smoke test passed. Ruff clean.
Benchmark results: [EVALUATION.md](EVALUATION.md).

## Blockers
No LLM API key; no Docker.

## Remaining
Real-model run; Docker/CI verification; OCR test; deployment.

## Resume (Git Bash, from the repository root)

```bash
source .venv/Scripts/activate
export PATH="$PWD/.tools/node-v22.24.0-win-x64:$PATH" TMP="$PWD/.tools/tmp" TEMP="$PWD/.tools/tmp"
pytest
credpilot serve                 # terminal 1
cd frontend && npm run dev      # terminal 2
```

## Exact next task
With a key configured, run
`CREDPILOT_LLM_PROVIDER=anthropic python evaluation/run_eval.py --out evaluation/results/llm.json`
(this spends API credit) and fix what fails on dev cases only.
