# Progress

Last updated 2026-12-19. Branch `dev`, local commits only; nothing pushed.

## Done
Phases 0–13 and 15 (see [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)).

## Tests
100 passed, 1 skipped (opt-in live test, passed when run): 43 unit, 25 LLM, 23 workflow, 9 API. Browser
smoke test passed in live Gemini mode. Ruff clean.
Benchmark results: [EVALUATION.md](EVALUATION.md).

## Real model (continuation phase 1, done 2026-12-19)
Gemini `gemini-3.5-flash-lite` through the real workflow. Tokens per question (input / output): assessment
about 1,000 / 280; data query 1,030 / 260 (before its summary was removed); policy question 305 / 137;
refusal 0. Invalid key: request fails visibly. Free-tier rate limits are not published; check AI Studio.

## Continuation phases 2 and 3 (2026-12-19)
Independent benchmark (489 cases) built and verified; rule-based baseline and fixes measured (EVALUATION.md).
Tests now 116 passed (49 unit, 25 LLM, 23 workflow, 9 API, 9 public adapters, 1 benchmark), 1 opt-in live test.

## Continuation phases 4 and 5
Spider and ConvFinQA adapters written, no model results. CI extended but never executed; Docker is not
installed. mypy reports 59 errors (report-only in CI).

## Blockers
No Docker. A model-backed benchmark needs approval first.

## Remaining
Independent benchmark (phase 2); SQL/RAG improvements (3); public benchmarks (4); Docker/CI (5); OCR and
user management (6); deployment (7); final report (8).

## Resume (Git Bash, from the repository root)

```bash
source .venv/Scripts/activate
export PATH="$PWD/.tools/node-v22.24.0-win-x64:$PATH" TMP="$PWD/.tools/tmp" TEMP="$PWD/.tools/tmp"
pytest
credpilot serve                 # terminal 1
cd frontend && npm run dev      # terminal 2
```

## Exact next task
With approval, run the independent benchmark with Gemini (dev first); then phase 6 (OCR, users, security).
