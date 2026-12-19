# CredPilot AI

Evidence-backed financial analysis and credit **decision support**. Ask a question in plain English; CredPilot
works out whether it needs the database, the documents, the calculator, the policy engine or all of them, and
returns claims that each point to evidence, or says it cannot answer.

It does not approve loans or move money. All bundled companies and policies are fictional. It is a
portfolio-stage project, **not production-ready**.

![Assessment](docs/screenshots/01-assessment.png)

## The problem

Credit questions mix figures, document clauses, ratios and policy that changes over time. A language model
alone can invent numbers, apply the wrong policy version or hide a conflict between sources. CredPilot keeps
those jobs out of the model: **models interpret and coordinate, databases supply facts, Python computes,
policy documents set the rules, a verifier checks the claims.**

## Key capabilities

- Text-to-SQL behind a syntax-tree allow-list and a read-only database role per organisation
- Hybrid retrieval (pgvector and BM25) with exact-quote citations and abstention
- Fourteen financial metrics in `Decimal`, with every input traced
- Policy versions, amendments and effective dates; conflicting sources are reported
- LangGraph workflow with PostgreSQL checkpoints and human review of adverse results
- Claim verification before release
- OCR for scanned PDFs, draft-then-approve document workflow, roles and per-document permissions

## How it works

```mermaid
flowchart LR
  Q[question] --> U[understand] --> P[permission] --> T[policy date]
  T --> D[(SQL and statements)]
  T --> R[(document passages)]
  D --> C[calculate and evaluate policy]
  R --> C
  C --> X[detect conflicts] --> S[claims] --> V[verify] --> A[answer or abstain]
```

A model is optional and used in three places at most: classifying the question, writing SQL, and writing a
short summary of already verified claims. Without one, deterministic rules do the first two.

## Technology

Python, FastAPI, PostgreSQL with pgvector, SQLAlchemy and Alembic, LangGraph, SQLGlot, PyMuPDF and RapidOCR,
React with TypeScript, Vite and Tailwind. Model providers: Gemini (used), Anthropic and OpenAI (written,
untested live).

## Quick start (no Docker, no database server)

Needs Python 3.11 or later and Node 20 or later.

```bash
python -m venv .venv
source .venv/Scripts/activate        # PowerShell: .\.venv\Scripts\activate   Linux: source .venv/bin/activate
pip install -e ".[dev,llm,local-models,embedded-db,ocr]"
credpilot seed                       # migrates and generates 16 fictional companies and their documents
credpilot serve                      # http://127.0.0.1:8000, API docs at /docs
```

```bash
cd frontend && npm ci && npm run dev     # http://localhost:5173
```

Sign in as `analyst@demo.local` (or `admin@`, `viewer@`); the password is in `var/demo_password.txt`, or set
`CREDPILOT_DEMO_PASSWORD` before seeding. Docker and HTTPS: [deployment guide](docs/DEPLOYMENT_GUIDE.md)
(never executed).

### Real models

Set `GEMINI_API_KEY` and `CREDPILOT_LLM_PROVIDER=gemini` in `.env` (never committed). A missing or rejected
key fails the request; a quota, timeout or server error is labelled **degraded**. Free-tier content may be
used by Google to improve its products: synthetic or public data only.

### Real company data and accounts

```bash
export CREDPILOT_SEC_USER_AGENT="your-app your-contact"   # SEC asks for a contact; send one you are happy to
credpilot import-sec 320193 104169 18230                  # Apple, Walmart, Caterpillar
credpilot create-admin --org "Your Org" --email you@example.com   # an installation without demo data
```

Uploads are drafts until an administrator approves them.

## Example questions

| Ask | What it shows |
|---|---|
| Analyse ABC Ltd. Is it financially healthy and does it comply with our lending policies? | revenue up while operating cash flow turns negative; policy findings |
| What was the maximum debt-to-equity ratio allowed on 2023-06-30? | policy by date, not by latest upload |
| What changed in the lending policy thresholds? | versions and amendments |
| Does Juniper Textiles comply with our lending policy? | a report that disagrees with the system of record |
| Which companies have a current ratio below 1.2 in 2025? | Text-to-SQL |
| Will ABC Ltd revenue grow next year? | abstention |

These are described for rule mode. With a live model, routing can differ (see below). Tick **Pause adverse
results for review** to see the workflow wait for a person.

## Screenshots

| Evidence | Policy findings | Human review |
|---|---|---|
| ![Evidence](docs/screenshots/02-evidence.png) | ![Policy](docs/screenshots/02-policy.png) | ![Review](docs/screenshots/04-review.png) |

## Evaluation and benchmark status

Method: [evaluation methodology](docs/EVALUATION_METHODOLOGY.md). The independent benchmark has 489 synthetic
cases, **machine verified only, not human reviewed, and not blind** (same author).

Development split (193 cases):

| Measure | Rule-based | Gemini `gemini-3.5-flash-lite` (interim) |
|---|---|---|
| SQL execution accuracy | 51/51 | 28/51 |
| Document answer cites the right passage | 38/39 | 12/39 |
| Numerical | 26/26 | 22/26 |
| Hybrid policy compliance | 24/24 | 24/24 |
| Temporal policy | 22/22 | 13/22 |
| Conflicts | 9/9 | 9/9 |
| Abstention | 22/22 | 22/22 |

Rules were developed against this split, so their near-perfect scores **do not show generalisation**: on the
test split, rules score 17/51 on SQL and 8/39 on document answers. The Gemini test run, ConvFinQA and Spider
are **still in progress**. Gemini's lower dev scores come largely from routing and result-column choices
([analysis](docs/AI_METHODOLOGY.md#observed-behaviour-with-gemini-development-split-interim)); 26 of its 193
cases had a failed model call.

External retrieval (FinQA dev, 883 questions, no model): Recall@5 0.820.

## Test

```bash
pytest                               # real PostgreSQL, no model calls; latest: 160 passed, 1 skipped
python evaluation/e2e/run.py         # 15 scenarios against a running server
python evaluation/run_eval.py        # original benchmark, rule mode by default
python evaluation/ocr/run.py         # OCR and table extraction
python scripts/check_secrets.py
```

Model-backed benchmarks spend quota and refuse to run without an explicit free-tier confirmation.

## Limitations

- Without a model, unfamiliar wording often fails; with Gemini, routing errors cause wrong abstentions.
- Document answers are extracted sentences, not composed prose.
- Policy rules are extracted only from sentences shaped like "X must be at least N".
- OCR was measured on clean synthetic pages only, and runs inside the upload request.
- Containers and CI have never run; nothing is deployed; no security audit.
- No licence has been chosen.

## Roadmap

1. Finish the live benchmark and publish test, ConvFinQA and Spider results.
2. Improve classification and re-measure on a **new** held-out set.
3. Human review of the 109 queued cases.
4. First container build and CI run.
5. Background processing for OCR, metrics, MFA.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Technical design](docs/TECHNICAL_DESIGN.md) ·
[AI methodology](docs/AI_METHODOLOGY.md) · [Evaluation methodology](docs/EVALUATION_METHODOLOGY.md) ·
[Implementation report](docs/IMPLEMENTATION_REPORT.md) · [Deployment guide](docs/DEPLOYMENT_GUIDE.md) ·
[Interim status](reports/INTERIM_PROJECT_STATUS.md) · [Results history](EVALUATION.md) ·
[Datasets](DATASETS.md) · [Security](SECURITY.md) · [Decisions](DECISIONS.md) · [Progress](PROGRESS.md)
