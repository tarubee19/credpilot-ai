# Progress

Last updated 2026-12-20. `dev` was pushed to GitHub on 19 December up to commit `0c35edb`; later commits are local.

## Done
Phases 0–13 and 15 of [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md); continuation phases 1–6; phase 7
preparation (never executed); user management, OCR, type checking, end-to-end scenarios.
Details and test counts: [FINAL_IMPLEMENTATION_REPORT.md](FINAL_IMPLEMENTATION_REPORT.md).

## Blockers
- Containers: Docker not installed. CI: result of the first run not checked. Deployment: no host or approval.

## Resume (Git Bash, from the repository root)

```bash
source .venv/Scripts/activate
export PATH="$PWD/.tools/node-v22.24.0-win-x64:$PATH" TMP="$PWD/.tools/tmp" TEMP="$PWD/.tools/tmp"
python scripts/ci_local.py
```

## Live Gemini benchmark: finished 20 December
731 of 775 requests, no unfinished case. Held-out test: 122/193 against 102/193 for rules; document answers
were worse (3/39 against 8/39). ConvFinQA sample 0.741 turn accuracy, Spider sample 0.78. Details:
[EVALUATION.md](EVALUATION.md#live-gemini-benchmark).

## Exact next task
Check the CI run on GitHub. Then, if wanted, work on routing and document answers using development and
validation data only, with a new held-out set to judge them.

## 27 December 2026: final experiment phase
Done locally and uncommitted until committed below: paraphrase SQL benchmark and parser repairs, retrieval ablation, policy metrics,
timing harness, lint fix, `reports/final_*.md`. The repository's first CI run: frontend, security and image jobs passed, backend failed at
lint (fixed locally, **not pushed**). Not done: manual-time baseline and manual-review reduction (need a person), Docker on this machine,
live requests beyond the 775 cap. See [reports/final_cv_metrics.md](reports/final_cv_metrics.md).

## 28 December 2026: second verification pass
Re-verified results, re-ran rule-mode benchmarks, OCR and timing, completed the missing reports and the manual-baseline protocol, full local CI green.
Still **not pushed** (6 local commits plus this phase). Open: manual timing and review baselines (people), human review of the answer-verification
queue, Docker on this machine, real-scan OCR, a new held-out SQL set. See [reports/final_cv_metrics.md](reports/final_cv_metrics.md).
