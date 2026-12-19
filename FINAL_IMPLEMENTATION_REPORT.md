# Final implementation report (2026-12-19)

> 19 December 2026: a live Gemini run is in progress, so statements below that no model benchmark has run are
> out of date. See [reports/INTERIM_PROJECT_STATUS.md](reports/INTERIM_PROJECT_STATUS.md).

## Honest assessment

The application is **feature-complete for a local demonstration** and tested in rule-based mode. It is **not
production-ready**: accuracy with a real model has not been measured, the containers and CI have never run,
nothing is deployed, no person has reviewed the benchmark, and there has been no security audit.

## Status by area

### Implemented and tested
FastAPI backend and PostgreSQL/pgvector schema with migrations (upgrade of a populated database tested);
synthetic and SEC data; ingestion, versioning, approval and effective dates; hybrid retrieval with citations
and abstention; Text-to-SQL behind a validator and per-organisation read-only roles; Decimal calculations;
policy and temporal engine; conflict detection; LangGraph workflow with checkpoints and human review; claim
verification; user management, sessions, lockout and per-document permissions; OCR for scanned, rotated and
mixed PDFs; table-figure extraction; Gemini provider (live calls checked in the previous session, failure
paths tested against mocks and a local fake endpoint); React interface; secret scan; mypy and Ruff clean.

### Implemented but not executed
Docker images, both compose files, nginx configuration as a container, TLS overlay, backup and restore
scripts, the GitHub Actions workflow, `import-sec` in this session, Anthropic and OpenAI providers,
model-backed benchmarks (independent, ConvFinQA, Spider).

### Partially implemented
| Area | What is missing |
|---|---|
| Understanding without a model | Unseen wording fails often (see results) |
| Evaluation | Model results, human review, faithfulness of model text, separate routing score |
| OCR | Only clean synthetic pages measured; runs inside the request |
| Error reporting and monitoring | Structured logs with request ids only; no metrics or alerting |

### Blocked
| Item | Blocker |
|---|---|
| Model benchmarks | Confirmation that the Google project cannot be charged |
| Container build and tests | Docker is not installed (system install needs your approval) |
| CI run | Nothing has been pushed |
| Deployment | No host, domain or approval |

### Not implemented
MFA, self-service password reset, virus scanning, background job queue, frontend unit tests, load testing,
encryption of stored files, Spider 2.0.

## Test results

`python scripts/ci_local.py`: **154 passed, 0 failed**; the opt-in live test was not run.

| Part | Tests |
|---|---|
| Units, adapters, pacing, upgrade and operator commands | 64 |
| Workflow and original benchmark check | 24 |
| Model provider and API | 37 |
| Accounts, permissions, isolation | 16 |
| Documents and OCR | 13 |

Also passing: Ruff, mypy (44 files; it was 59 errors at the start of this run, no ignore comments added),
backend wheel build, frontend lint, type check and build, benchmark ground truth reproduction, secret scan.

End-to-end scenarios: **15/15** ([details](docs/E2E_RESULTS.md)). Browser test: passed, with the production
Content-Security-Policy applied. `pip-audit` and `npm audit`: no known vulnerabilities.

The scenario run found two real defects that the unit tests had missed, both fixed with tests:

1. Gemini timeouts were never recognised, because the Google SDK raises `httpx2` errors.
2. The word "executive's" produced a token "s" that matched "lender's", so an unanswerable question was
   answered with an unrelated loan clause.

A benchmark run also found that two processes saving the same upload could crash; fixed.

## Measured results

Without a model ([full tables](EVALUATION.md)):

| Independent benchmark | Dev | Test |
|---|---|---|
| SQL execution accuracy | 51/51 | 17/51 |
| Document answer cites the right passage | 38/39 | 8/39 |
| Policy compliance | 24/24 | 8/24 |
| Correct abstention | 22/22 | 16/22 |
| Retrieval Recall@5 | 1.00 | 0.74 |

The test split is not blind (same author) and development gains largely do not transfer. FinQA retrieval
Recall@5 0.820 (n=883). OCR: 0.99–1.00 character accuracy and 26/26 table figures on synthetic documents.

## Live model

Provider Gemini, model `gemini-3.5-flash-lite`, confirmed available today by metadata calls. **No generation
request was sent in this run**, so there are no new token counts, latencies or errors. From the previous
session's few live calls, tokens per question (input / output): assessment about 1,000 / 280, data query
1,030 / 260 (before its summary was removed), policy question 305 / 137, refusal 0. An invalid key failed
visibly.

## Known limitations

- A document question about something absent can still be answered with a loosely related passage.
- A destructive request such as "Drop the loans table" runs nothing, but may get an unrelated answer instead
  of a refusal.
- With default settings, a model outage can hold a request for minutes (45 s × 3 attempts per call), close to
  the proxy's 300 s limit.
- Everything in [SECURITY.md](SECURITY.md) "Known gaps" and README "Main limitations".

## Commands for you

```powershell
# Run locally (PowerShell)
cd E:\credpilot-ai
.\.venv\Scripts\activate
credpilot migrate          # applies the new 0002 migration to your existing data
credpilot serve
# second terminal
cd E:\credpilot-ai\frontend
$env:PATH = "E:\credpilot-ai\.tools\node-v22.24.0-win-x64;$env:PATH"
npm run dev
```

```powershell
# Model benchmarks, only after checking billing is off for the key's project
$env:CREDPILOT_FREE_TIER_CONFIRMED="1"; $env:CREDPILOT_LLM_PROVIDER="gemini"; $env:CREDPILOT_LLM_MAX_ATTEMPTS="1"
python evaluation\independent\run.py --split dev --label gemini
python evaluation\independent\run.py --split test --label gemini
python evaluation\public\convfinqa.py --limit 25 --pause 4.5
python evaluation\public\spider.py --limit 50 --pause 4.5
```

Containers and hosting: [DEPLOYMENT.md](DEPLOYMENT.md). Human review: fill in
`evaluation/independent/review_queue.csv`. Before pushing: read the diff, check the screenshots, choose a
licence, then `git push -u origin dev`, which starts CI for the first time.

## Project overview

- **Purpose:** credit decision support that answers with evidence or abstains. It never approves or moves money.
- **Architecture, workflow, ER diagram, retrieval, SQL, providers, ingestion, review:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Security:** [SECURITY.md](SECURITY.md) · **Datasets and licences:** [DATASETS.md](DATASETS.md) ·
  **Method and results:** [EVALUATION.md](EVALUATION.md) · **Setup:** [README.md](README.md)
- **Screens:** [docs/screenshots](docs/screenshots)

Demo walkthrough: sign in as analyst; ask the assessment question in the README; open Evidence, SQL, Ratios
and Conflicts; ask a question with no answer; tick "Pause adverse results for review"; sign in as admin,
upload a scanned PDF, check the OCR confidence, approve it and ask about it.

## CV description

> Built CredPilot AI, a credit decision-support application (FastAPI, PostgreSQL/pgvector, LangGraph, React)
> that answers financial and policy questions with cited evidence or abstains. Calculations, policy rules and
> permissions are deterministic; a language model is optional and confined to interpretation, with SQL limited
> by a validator and per-tenant read-only database roles. Added OCR ingestion, human-in-the-loop review,
> role-based access, and an evaluation suite that reports held-out results alongside development results.

Do not add accuracy figures to this without saying they are rule-based and synthetic.
