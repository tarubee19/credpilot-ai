# Regression results

Run 2026-12-28 on the development laptop (Windows, Python 3.13, Node 22), commit `7a8e110` (the working tree differed only by the untracked
`gemini_test_partial.json`, which is not part of any check). Command: `python scripts/ci_local.py`, the local equivalent of `.github/workflows/ci.yml`
without containers. Output: `.tools/tmp/ci_final2.log` (not committed). A previous full run on the same code, earlier the same day, gave the same results.

| Step | Result |
|---|---|
| Ruff (`backend tests evaluation migrations`) | pass; also pass on a clean `git archive` copy with no private folder, Ruff 0.17.8 |
| Mypy | pass, 44 source files |
| Backend build (wheel) | pass |
| Benchmark integrity (benchmark files reproduce from their generator and hashes) | pass |
| Frontend lint (oxlint, warnings denied) | pass |
| Frontend type check and production build | pass |
| `npm audit` | 0 vulnerabilities |
| Tests: units | 99 passed |
| Tests: workflow | 25 passed |
| Tests: API | 40 passed |
| Tests: accounts | 16 passed |
| Tests: documents and OCR | 13 passed |
| **Total automated tests** | **193 passed, 0 failed, 0 skipped** |
| End-to-end scenarios (`evaluation/e2e/run.py`, real server over HTTP) | 15/15 passed (`docs/E2E_RESULTS.md`, commit `7a8e110`) |
| Secret scan | no secrets found |
| Dependency audit (pip-audit) | not run locally; it runs in the GitHub `security` job, which passed on the first remote run |

The units group includes `tests/test_sql_paraphrase.py` (32 tests: SQL parser repairs from development data, rejection of writes and forecasts, and
the check that the public module holds no held-out wording). `tests/test_live_llm.py` (needs a key and requests) is deliberately not part of this run.

Other benchmark re-runs the same day: SQL v1.0 rules 51/51, 27/27, 21/51; paraphrase rules development 114/114 and held-out 58/114; OCR set (11
documents); retrieval ablation files and policy metrics were re-read, not recomputed (the ablation is unchanged code and data).

No test was edited to make it pass in this phase; the one new test was added with the privacy change. The workflow, API and account tests use
embedded PostgreSQL; none was skipped.

## Docker and GitHub Actions
- Docker is not installed on this machine, so `docker compose up` was **not run locally**. The two Compose files and the workflow parse as valid YAML
  (services `db, backend, frontend`; production adds `proxy`; jobs `backend, live-llm, frontend, security, images`).
- The only remote run (`50523583534`, commit `0c35edb`) passed frontend, security and the Docker image job (`docker compose up --build --wait`
  and `/health/ready` on a Linux runner) and failed the backend job at the Ruff step. The lint fix is local only, so **remote CI is still red** and has not
  been re-run on the new commits.
