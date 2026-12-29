# CredPilot AI

**Agentic financial intelligence and credit decision support.** Ask a question in plain English; CredPilot
decides whether it needs the database, the documents, the calculator, the policy engine or all of them, and
returns claims that each point to evidence, or says it cannot answer.

It is not a chatbot wrapped around a language model. A fixed **LangGraph** workflow coordinates
**Text-to-SQL**, **retrieval-augmented generation**, **deterministic financial calculations**, **temporal
policy reasoning**, **conflict detection**, **claim verification** and **human review**. A model, when
configured, is used in three narrow places; everything that must be exact is code.

It does not approve loans or move money. All bundled companies and policies are fictional. It is a portfolio
and research project, **not production-ready**.

![An assessment in the CredPilot interface](docs/screenshots/01-assessment.png)

## Contents

[Problem](#the-problem) · [Solution](#the-solution) · [Capabilities](#key-capabilities) ·
[Architecture](#system-architecture) · [Workflow](#end-to-end-workflow) · [Technology](#technology-stack) ·
[Reliability](#reliability-and-engineering) · [Evaluation](#evaluation) · [Quick start](#quick-start) ·
[Repository](#repository-structure) · [Documentation](#documentation) · [Scope](#scope-and-limitations)

## The problem

A credit question such as "Does this borrower comply with our lending policy?" needs figures from a database,
clauses from documents, ratios computed correctly, the policy version in force on a given date, and a check
for sources that disagree.

A language model on its own can invent figures, write wrong SQL, miscalculate, state things nothing supports,
apply an outdated policy, silently pick one of two conflicting sources, leave no trail, and answer when it
should decline.

## The solution

> Models interpret and coordinate. The database supplies facts. Python computes. Policy documents set the
> rules. A verifier checks the claims.

| Done by a model (optional) | Done by deterministic software |
|---|---|
| Classify the question | Access control and refusal rules |
| Write SQL for data questions | SQL validation and execution |
| Summarise already verified statements | Ratios, policy dates, compliance, conflicts |
| | Building, citing and verifying every claim |

Without a model, rules classify questions and generate SQL, so the whole system runs offline with no key.

## Key capabilities

| Capability | What it does | Why |
|---|---|---|
| Natural-language questions | routes each question to the data, documents or both | analysts ask questions, not queries |
| Text-to-SQL | generates a query, validates its syntax tree, runs it read-only | answers from records without trusting generated SQL |
| Document ingestion | PDF, XLSX, CSV and text, with local OCR and table reading | much evidence lives in documents |
| Hybrid retrieval | pgvector and BM25, fused and reranked, with exact-quote citations | find the clause and prove it |
| Financial calculations | 14 metrics in `Decimal`, every input traced | arithmetic must be exact and auditable |
| Policy compliance | thresholds extracted from approved documents | rules come from policy, not code or memory |
| Temporal reasoning | versions, amendments, effective dates, supersession | the latest upload is not necessarily the rule in force |
| Conflict detection | reports disagreeing figures, thresholds and versions | hiding a conflict is worse than showing it |
| Claim verification | re-checks quotes and recalculates numbers before release | unsupported statements are removed |
| Abstention | declines when evidence is missing or the request is out of scope | a wrong answer costs more than none |
| Human review | pauses adverse or uncertain results when asked | a person decides |
| Accounts and permissions | roles, organisation isolation, restricted documents | users see only what they may |

## System architecture

![System architecture](docs/diagrams/rendered/system_architecture.svg)

One FastAPI process serves the API and runs workflows and ingestion, over PostgreSQL with pgvector. The React
app holds no business logic. Details: [Architecture](docs/ARCHITECTURE.md).

## End-to-end workflow

![Agent workflow](docs/diagrams/rendered/agent_workflow.svg)

1. **Understand** the question: intent, company, year and date. Refusal rules run first.
2. **Check permission:** the company must belong to the caller's organisation.
3. **Resolve policy** in force on the date.
4. **Gather** records through SQL, passages through retrieval, or both.
5. **Calculate** ratios and **evaluate** them against thresholds.
6. **Detect conflicts** between sources.
7. **Build claims** with citations, then **verify** each one.
8. **Rate the evidence** and answer or abstain, optionally adding a model summary.
9. **Pause for review** if requested and the result is adverse or uncertain.

Purple nodes can call a model. This is a graph of ordinary functions, not a set of autonomous agents. See
[Agent workflow](docs/AGENT_WORKFLOW.md).

## Technology stack

| Technology | Responsibility |
|---|---|
| Python 3.11+ (developed on 3.13) | backend |
| FastAPI, Pydantic | HTTP API and validation |
| LangGraph with the PostgreSQL checkpointer | workflow, interrupt and resume |
| PostgreSQL, pgvector | records, embeddings, checkpoints, read-only roles |
| SQLAlchemy 2, Alembic, psycopg 3 | models and migrations |
| SQLGlot | validating generated SQL |
| rank-bm25; fastembed (optional) | keyword ranking; local embedding and reranking models |
| PyMuPDF, pandas, openpyxl | PDF and spreadsheet parsing |
| RapidOCR on ONNX Runtime | local OCR |
| `google-genai`; `anthropic`, `openai` | model providers: Gemini exercised live; the other two never run live |
| React 19, TypeScript, Vite, Tailwind CSS | web interface |
| pytest, Ruff, mypy, oxlint | tests and static checks |

LangChain is not used. The model interface is a small module of its own
([`llm/provider.py`](backend/credpilot/llm/provider.py)) with one call that returns schema-checked JSON.

## Reliability and engineering

- **SQL is untrusted input.** It passes a syntax-tree allow-list and then runs as a read-only role that can
  see only organisation-filtered views ([diagram](docs/diagrams/rendered/query_execution.svg)).
- **Calculations are code.** A missing input makes a metric "unavailable" with a reason; it never becomes zero.
- **Versions are explicit.** Uploads are drafts; only approval and effective dates give a document authority.
- **Citations are checked.** A quote must exist in an approved, in-date passage; a number must reproduce
  ([diagram](docs/diagrams/rendered/evidence_verification.svg)). This does not prove a quote answers the
  question.
- **Conflicts are reported**, not resolved silently.
- **Abstention is rule-based.** Evidence quality is a category with reasons, never a probability.
- **No silent fallback.** A rejected key fails the request. A transient model error is labelled *degraded*.
- **Review is advisory.** A reviewer's decision is recorded as a note; it does not block the answer.

More: [Security and reliability](docs/SECURITY_AND_RELIABILITY.md).

## Evaluation

Each set measures something different. **They are not combined into one score.**

| Evaluation | Result | What it means, and does not |
|---|---|---|
| Automated tests | 193 passed, 0 failed (99 unit, 25 workflow, 40 API, 16 accounts, 13 documents) | behaviour matches written expectations; not real-world financial correctness |
| End-to-end scenarios | 15 of 15, rule mode | the running server does what each scenario expects |
| mypy | clean on 44 files (reduced from 59 errors) | static types only |
| Independent benchmark | 489 synthetic cases | machine verified, not human reviewed, not blind |
| FinQA retrieval, 883 questions | Recall@5 0.82 | **retrieval only**: how often the evidence is found, not answer accuracy |
| Spider gold queries | all 1,034 execute in the adapter | checks the harness. **No model wrote them**; this is not Text-to-SQL accuracy |
| OCR, generated pages | 0.99 to 1.00 character accuracy; 26 of 26 table figures | clean synthetic scans; real scans will do worse |

### Results at a glance

![Text-to-SQL accuracy](docs/figures/sql_accuracy.svg)

![Held-out results by category](docs/figures/category_results.svg)

| Retrieval on the independent benchmark | Retrieval on FinQA (real filings) |
|---|---|
| ![Recall at 5, independent benchmark](docs/figures/retrieval_recall.svg) | ![Recall at 5, FinQA](docs/figures/finqa_recall.svg) |

Reading the charts: the SQL figures come from one live Gemini run and the author's own benchmark, so treat
them as indicative. Reranking helps on the small synthetic benchmark and does nothing on real filings.
Charts are generated from recorded results by `scripts/make_charts.py`; no number is estimated.

### How a number gets into this repository

```mermaid
flowchart LR
    A[Synthetic world<br/>fixed seed] --> B[Ground truth computed in Python<br/>truth.py, independent of the app]
    B --> C{{Split}}
    C -->|dev| D[Used to build and repair rules<br/>per-case results kept]
    C -->|validation| E[Checked occasionally]
    C -->|held-out test| F[Run once per system<br/>totals only, no per-case rows]
    D --> G[Result file + commit hash<br/>+ benchmark SHA-256]
    E --> G
    F --> G
    G --> H[Report states what it does<br/>and does not show]
    P[(Private paraphrase answer key<br/>never committed)] -.-> F
```

Anything not measured is marked **NOT MEASURED** in [reports/final_cv_metrics.md](reports/final_cv_metrics.md).

### Independent benchmark, rule mode

| Category | Dev | Test |
|---|---|---|
| Text-to-SQL execution accuracy | 51/51 | 17/51 |
| Document answer cites the right passage | 38/39 | 8/39 |
| Numerical | 26/26 | 26/26 |
| Hybrid policy compliance | 24/24 | 8/24 |
| Temporal policy | 22/22 | 22/22 |
| Conflicts | 9/9 | 5/9 |
| Abstention | 22/22 | 16/22 |

Rules were developed against the development split. **The gap to test is the honest measure:** the rule-based
paths do not generalise well to new wording.

### Live model (Gemini `gemini-3.5-flash-lite`)

Cases passed on the independent benchmark, measured 19 and 20 December 2026:

| Category | Dev: rules | Dev: Gemini | Test: rules | Test: Gemini |
|---|---|---|---|---|
| Text-to-SQL | 51/51 | 28/51 | 17/51 | 31/51 |
| Document answers | 38/39 | 12/39 | 8/39 | 3/39 |
| Numerical | 26/26 | 22/26 | 26/26 | 23/26 |
| Hybrid policy compliance | 24/24 | 24/24 | 8/24 | 12/24 |
| Temporal policy | 22/22 | 13/22 | 22/22 | 22/22 |
| Conflicts | 9/9 | 9/9 | 5/9 | 9/9 |
| Abstention | 22/22 | 22/22 | 16/22 | 22/22 |
| **All cases** | **192/193** | **130/193** | **102/193** | **122/193** |

On the held-out split Gemini passed more cases than the rules overall, but answered document questions **worse**
(3/39 against 8/39) with identical retrieval. 26 development cases had a failed model call and were not retried;
the held-out split has none. Rules had been tuned on the development split.

Small samples of external benchmarks: ConvFinQA turn accuracy 0.741 (25 dialogues), Spider result-set match
0.78 (50 questions). Neither is comparable with published scores.
[Full results and limitations](EVALUATION.md#live-gemini-benchmark).

### In progress: QLoRA fine-tuning experiment

[evaluation/finetune/](evaluation/finetune/) holds scripts to fine-tune Qwen2.5-Coder-1.5B (4-bit QLoRA, local
GPU) on the Text-to-SQL prompt and compare it with the untuned model on the same held-out questions. The training
set uses public dev wording only and excludes every instance in the held-out sets. **No result is reported yet.**

Method and history: [Evaluation methodology](docs/EVALUATION_METHODOLOGY.md), [EVALUATION.md](EVALUATION.md).

## Quick start

No Docker and no database server needed. Python 3.11 or later; Node 22 for the interface.

```bash
git clone https://github.com/tarubee19/credpilot-ai.git
cd credpilot-ai
python -m venv .venv
source .venv/Scripts/activate        # PowerShell: .\.venv\Scripts\Activate.ps1   Linux: source .venv/bin/activate
pip install -e ".[dev,llm,local-models,ocr,embedded-db]"
cp .env.example .env                 # optional; the defaults need no key
credpilot seed                       # migrates, then generates fictional companies and documents
credpilot serve                      # http://127.0.0.1:8000, API docs at /docs
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev                          # http://localhost:5173
```

Sign in as `analyst@demo.local` (or `admin@demo.local`, `viewer@demo.local`). The password is in
`var/demo_password.txt`, or set `CREDPILOT_DEMO_PASSWORD` before seeding. Development has been on Windows; CI
runs on Linux: the first run passed the frontend, security and Docker image jobs; its backend job failed at lint
(fixed locally, not yet pushed), so the backend tests have not run there.

### Configuration

| Variable | Purpose | Default |
|---|---|---|
| `CREDPILOT_LLM_PROVIDER` | `mock`, `gemini`, `anthropic`, `openai` | `mock` |
| `GEMINI_API_KEY` | Gemini key, server side only | empty |
| `CREDPILOT_DATABASE_URL` | PostgreSQL with pgvector | embedded |
| `CREDPILOT_JWT_SECRET` | required in production, 32+ characters | generated in development |

Full list: [.env.example](.env.example) and [Technical design](docs/TECHNICAL_DESIGN.md#configuration). Free
model tiers may use submitted content: send synthetic or public data only.

### Real company data and your own organisation

```bash
export CREDPILOT_SEC_USER_AGENT="your-app your-contact"   # SEC asks for a contact
credpilot import-sec 320193                               # Apple
credpilot create-admin --org "Your Org" --email you@example.com
```

### Tests and checks

```bash
pytest                               # real PostgreSQL, no model calls
python evaluation/e2e/run.py         # end-to-end scenarios
python scripts/ci_local.py           # all local checks
```

Docker Compose built and started healthy once on GitHub's Linux runner (CI job `images`); it has **not** been run on the
development machine, and the HTTPS overlay and backup scripts have never been executed:
[Deployment guide](docs/DEPLOYMENT_GUIDE.md).

## Example questions

| Ask | What it shows |
|---|---|
| Analyse ABC Ltd. Is it financially healthy and does it comply with our lending policies? | revenue up while operating cash flow turns negative; policy findings |
| What was the maximum debt-to-equity ratio allowed on 2023-06-30? | policy by date |
| What changed in the lending policy thresholds? | versions and amendments |
| Does Juniper Textiles comply with our lending policy? | a report that disagrees with the system of record |
| Which companies have a current ratio below 1.2 in 2025? | Text-to-SQL |
| Will ABC Ltd revenue grow next year? | abstention |

These are described for rule mode; with a live model, routing can differ.

| Evidence | Policy findings | Human review |
|---|---|---|
| ![Evidence](docs/screenshots/02-evidence.png) | ![Policy](docs/screenshots/02-policy.png) | ![Review](docs/screenshots/04-review.png) |

## Repository structure

| Path | Contents |
|---|---|
| [`backend/credpilot/`](backend/credpilot) | `agents`, `api`, `data`, `documents`, `finance`, `llm`, `policy`, `rag`, `sql` |
| [`frontend/`](frontend) | React and TypeScript interface |
| [`migrations/`](migrations) | Alembic revisions |
| [`tests/`](tests) | test suite |
| [`evaluation/`](evaluation) | benchmarks, scenarios and result files ([guide](evaluation/README.md)) |
| [`docker/`](docker), `docker-compose*.yml` | container configuration |
| [`scripts/`](scripts) | local CI, secret scan, backup and restore, diagram rendering |
| [`docs/`](docs) | documentation, diagrams and screenshots |
| [`reports/`](reports) | status reports |

## Documentation

Start at the [documentation index](docs/README.md): [Architecture](docs/ARCHITECTURE.md) ·
[Agent workflow](docs/AGENT_WORKFLOW.md) · [Technical design](docs/TECHNICAL_DESIGN.md) ·
[AI methodology](docs/AI_METHODOLOGY.md) · [Data pipeline](docs/DATA_PIPELINE.md) ·
[Database](docs/DATABASE_DESIGN.md) · [Security](docs/SECURITY_AND_RELIABILITY.md) ·
[API](docs/API_REFERENCE.md) · [Evaluation](docs/EVALUATION_METHODOLOGY.md) ·
[Development](docs/DEVELOPMENT_GUIDE.md) · [Deployment](docs/DEPLOYMENT_GUIDE.md) ·
[Limitations](docs/LIMITATIONS.md)

## Scope and limitations

Built to study how to make model-assisted financial analysis checkable, on synthetic and public data. Unfamiliar
wording is its weakest point, document answers are extracted sentences, the CI backend job has not yet passed,
nothing is deployed, and there has been no security audit. Full list: [Limitations](docs/LIMITATIONS.md).

**Licence:** none chosen yet, so no reuse rights are granted. Third-party datasets keep their own licences
([DATASETS.md](DATASETS.md)).
