# Final implementation report (updated 2026-12-20)

## Honest assessment

The application is **feature-complete for a local demonstration** and tested in rule-based mode. It is **not
production-ready**: with a real model it passed 122 of 193 held-out cases, the CI backend job has not yet
passed, nothing is deployed, no person has reviewed the benchmark, and there has been no security audit.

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
TLS overlay, backup and restore scripts, `import-sec` in this session, Anthropic and OpenAI providers. The base compose
stack was built and started healthy in GitHub CI (not locally); the CI backend job failed at lint (fixed locally, not
pushed) so mypy, the tests and the benchmark have not run on Linux.

### Partially implemented
| Area | What is missing |
|---|---|
| Understanding without a model | Unseen wording fails often (see results) |
| Evaluation | Human review, faithfulness of model text, separate routing score |
| OCR | Only clean synthetic pages measured; runs inside the request |
| Error reporting and monitoring | Structured logs with request ids only; no metrics or alerting |

### Blocked
| Item | Blocker |
|---|---|
| Container run on this machine | Docker is not installed (system install needs your approval) |
| CI backend job | Failed at lint on the first run; fix is local, a push is needed to re-run |
| Deployment | No host, domain or approval |

### Not implemented
MFA, self-service password reset, virus scanning, background job queue, frontend unit tests, load testing,
encryption of stored files, Spider 2.0.

## Test results

`python scripts/ci_local.py`: **160 passed, 0 failed**; the opt-in live test was not run.

| Part | Tests |
|---|---|
| Units, adapters, pacing, upgrade and operator commands | 67 |
| Workflow and original benchmark check | 24 |
| Model provider and API | 40 |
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

Gemini `gemini-3.5-flash-lite`, free tier, 19 and 20 December. Full tables, failures and fixes:
[EVALUATION.md](EVALUATION.md#live-gemini-benchmark).

| Measure | Result |
|---|---|
| Independent benchmark, development | 130/193 (rules 192/193, tuned on this split) |
| Independent benchmark, held-out test | **122/193** (rules 102/193) |
| ConvFinQA dev sample (25 dialogues, 85 turns) | turn accuracy 0.741 |
| Spider dev sample (50 questions) | result-set match 0.78 |
| Requests | 731 sent of 775: 690 succeeded, 41 failed |
| Tokens | 306,636 input, 46,367 output |
| Quota interruptions | one `429` at 496 requests; resumed after the daily reset |
| Unfinished cases | none |

On the held-out split Gemini was better at Text-to-SQL (31/51 against 17/51), conflicts, abstention and hybrid
cases, and worse at document answers (3/39 against 8/39, with identical retrieval) and numerical cases. 26
development cases had a failed model call and were not retried.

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

Containers and hosting: [DEPLOYMENT.md](DEPLOYMENT.md). Human review: fill in
`evaluation/independent/review_queue.csv`. No licence has been chosen.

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
