# Final experiment audit

Written 27 December 2026 before the changes of this phase. Branch `dev`; local HEAD `65bdf95` (one commit ahead of
GitHub's `0c35edb`). Everything below is checked against files and runs, not copied from earlier documents.

## Completed experiments
| Experiment | Where | Notes |
|---|---|---|
| Independent benchmark v1.0, 489 cases, rule mode, all splits | `evaluation/independent/results/final_rules_*.json` | dev 192/193, test 102/193 |
| Same benchmark with Gemini `gemini-3.5-flash-lite`, dev and test | `gemini_dev.json`, `gemini_test.json` | 731 of 775 requests, free tier |
| ConvFinQA sample (25 dialogues, 85 turns) and Spider sample (50), Gemini | `evaluation/public/results/` | samples only |
| Original generated benchmark (500) and FinQA retrieval (883, official dev split) | `evaluation/results/` | rule mode |
| OCR collection, 15 end-to-end scenarios, 160 unit/API tests | `docs/E2E_RESULTS.md`, `scripts/ci_local.py` | pass locally |

## Partially completed
- **Gemini on the held-out split**: complete, but the 26 dev cases with failed calls were not retried (documented).
- **GitHub CI**: one run exists. Frontend, security and Docker image build **passed**; the backend job **failed at the lint
  step**, so mypy, pytest, the end-to-end run and the benchmark steps never ran remotely. Cause found and fixed in this phase
  (see `final_security_and_deployment.md`).

## Never executed before this phase
Retrieval ablation (BM25 / vector / hybrid / rerank); paraphrase Text-to-SQL generalisation set; per-class policy metrics and
confusion matrices; automated wall-clock timing; policy-engine statistics for conflicts with false positives.

## Not executable here
Docker Compose and HTTPS overlay (Docker is not installed); a manual-time baseline and manual-review reduction (need a person);
any real-startup measurement; further live model requests (see `final_llm_benchmark.md`).

## Known weaknesses (measured before this phase)
Rule-based held-out: SQL 17/51, document answers 8/39, hybrid 8/24, conflicts 5/9, abstention 16/22. Gemini held-out: document
answers 3/39. Held-out Recall@5 0.74 against 1.00 on dev.

## Human-review queue: what it actually is
`evaluation/independent/review_queue.csv` has 109 rows: 5 *disputed* cases and 104 seeded spot-checks of the benchmark's own
expected answers (36 dev, 38 validation, 35 test). It is a queue for checking **benchmark ground truth**, not a list of
cases where the system needed runtime review. No row has a reviewer or verdict.

## Reproduce existing results
```bash
python evaluation/independent/build.py --check
python evaluation/independent/run.py --split dev --label rules      # rules; no model
python evaluation/run_eval.py
python evaluation/finqa_retrieval.py                                   # 883 questions
python evaluation/e2e/run.py
python scripts/ci_local.py
```
