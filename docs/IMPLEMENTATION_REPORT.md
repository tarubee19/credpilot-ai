# CredPilot AI: implementation and testing report

Snapshot: 2026-12-19, commit `8ae2ca3`. An earlier narrative report is in
[FINAL_IMPLEMENTATION_REPORT.md](../FINAL_IMPLEMENTATION_REPORT.md).

Checks re-run on 19 December after the documentation work (`scripts/ci_local.py`): 160 passed, the live test
skipped, Ruff and mypy clean, 15/15 end-to-end scenarios, frontend lint, build and audit, benchmark files
reproduced, secret scan clean.

## Inventory

### 1. Implemented and tested

| Feature | Main modules | Tests |
|---|---|---|
| Authentication, roles, lockout, session revocation, user administration | `security.py`, `accounts.py`, `api/main.py` | `test_accounts.py`, `test_api.py` |
| Tenant isolation and restricted documents | `api/main.py`, `documents/access.py`, `db.py` | `test_accounts.py`, `test_api.py`, `test_workflow.py` |
| SQL validation and read-only execution | `sql/` | `test_units.py`, `test_workflow.py` |
| Financial calculations | `finance/calc.py` | `test_units.py` |
| Policy versions, dates, engine, conflicts | `policy/` | `test_units.py`, `test_workflow.py` |
| Ingestion, OCR, table figures | `documents/` | `test_documents_ocr.py`; `evaluation/ocr/run.py` |
| Hybrid retrieval and abstention | `rag/` | `test_workflow.py`, benchmarks |
| LangGraph workflow, checkpoints, human review | `agents/` | `test_workflow.py`, e2e scenarios 11 and 15 |
| Claim verification | `agents/report.py` | `test_workflow.py` |
| Model provider error handling | `llm/provider.py` | `test_llm.py` (mocks) |
| Gemini against the real service | `llm/provider.py` | canary and the live dev stage; `test_live_llm.py` is opt-in |
| Benchmark pacing, caps, adapters | `evaluation/` | `test_pacing.py`, `test_public_adapters.py` |
| Migrations on a populated database, operator commands | `migrations/`, `cli.py` | `test_ops.py` |
| Web interface | `frontend/src/` | type check, lint, build, one browser smoke script |

### 2. Implemented but not fully tested

| Feature | Gap |
|---|---|
| Web interface | no component or unit tests; browser smoke last run before the final commits |
| `data/sec.py` import | used in an earlier session (Apple, Walmart, Caterpillar); not exercised since |
| Anthropic and OpenAI providers | never run against the real services |
| `fastembed` embeddings and reranker | measured in benchmarks, not in the unit suite |
| Model summary | number check tested; meaning not evaluated |

### 3. Configured but not executed

Docker images, both compose files, nginx in a container, Caddy TLS overlay, `scripts/backup.sh` and
`restore.sh`, the GitHub Actions workflow (nothing has been pushed).

### 4. Planned or incomplete

MFA, self-service password reset, virus scanning, background job queue, metrics and alerting, encryption of
stored files, load testing, frontend tests, Spider 2.0, human review of the benchmark, a licence file.

## Features and workflows

Ask a question and get claims with citations; financial assessment with ratios, policy findings and conflicts;
policy as of a date and policy changes; upload, review and approval of documents; human review of adverse
results; company, history, audit and user management views.

## Test architecture

`pytest` against real PostgreSQL with throwaway databases (embedded locally, a service container in CI).
`tests/conftest.py` forces the model provider to `mock`, so the suite spends no quota. Set
`CREDPILOT_TEST_DB` to run groups in parallel.

**Latest run (2026-12-19, commit `8ae2ca3` content, four parallel groups): 160 passed, 1 skipped, 0 failed.**
The skip is the opt-in live model test.

| File | Tests | Kind |
|---|---|---|
| `test_units.py` | 49 | unit: calculations, SQL validator, rules, engine, routing |
| `test_llm.py` | 31 | provider behaviour with mocks |
| `test_workflow.py` | 23 | integration: workflow, tenancy, injection, review |
| `test_accounts.py` | 16 | security and permissions |
| `test_documents_ocr.py` | 13 | ingestion and OCR |
| `test_api.py` | 9 | API integration |
| `test_public_adapters.py` | 9 | benchmark adapters |
| `test_pacing.py` | 7 | request caps and stops |
| `test_ops.py` | 2 | upgrade and CLI |
| `test_benchmark.py` | 1 | original benchmark check |
| `test_live_llm.py` | 1 | live, skipped by default |

## Other checks

| Check | Result | When |
|---|---|---|
| Ruff | clean | after the latest code change |
| mypy (44 files) | clean | after the latest code change |
| End-to-end scenarios, rule mode | 15/15 ([table](E2E_RESULTS.md)) | commit `f455d09`, before the latest commits |
| Browser smoke under the production CSP | passed | earlier on 2026-12-19, before the latest commits |
| Frontend lint, type check, build | passed | earlier on 2026-12-19 |
| `npm audit`, `pip-audit` | no known vulnerabilities | earlier on 2026-12-19 |
| Secret scan (`scripts/check_secrets.py`) | clean | see the interim status report |

All of this is **local verification on one Windows machine**. There is no remote CI result.

### Security tests

Hostile SQL rejection, reader-role escape attempts, cross-organisation access, restricted documents, prompt
injection exclusion, review replay, session revocation, key non-exposure. These are functional tests, not an
audit or penetration test.

## Not yet executed

Container build and tests, remote CI, deployment, backup and restore, load or concurrency tests, the full
`scripts/ci_local.py` since commit `c471635`, the live ConvFinQA and Spider runs.

## Known limitations

See [Architecture §20](ARCHITECTURE.md#20-current-limitations) and [SECURITY.md](../SECURITY.md).
