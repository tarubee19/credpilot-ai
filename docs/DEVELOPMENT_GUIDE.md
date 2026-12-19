# Development guide

## Where to start reading

| Order | File | Why |
|---|---|---|
| 1 | `backend/credpilot/agents/graph.py` | the whole question lifecycle in one file |
| 2 | `backend/credpilot/agents/understand.py` | intents and plans |
| 3 | `backend/credpilot/agents/report.py` | claims, citations, verification |
| 4 | `backend/credpilot/db.py`, `sql/validator.py` | the SQL security boundary |
| 5 | `backend/credpilot/policy/`, `finance/calc.py` | the deterministic core |

## Layout

```
backend/credpilot/   agents, api, data, documents, finance, llm, policy, rag, sql
frontend/src/        React app
migrations/          Alembic
tests/               pytest, against a real PostgreSQL
evaluation/          benchmarks, end-to-end scenarios, result files
docker/, scripts/    container files and operator scripts
docs/                documentation and diagrams
```

## Setup

Python 3.11 or later and Node 22 (the version CI uses).

```bash
python -m venv .venv
source .venv/Scripts/activate        # Windows Git Bash
# PowerShell:  .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,llm,local-models,ocr,embedded-db]"
cp .env.example .env                 # defaults run without any model or key
credpilot seed
credpilot serve                      # http://127.0.0.1:8000
cd frontend && npm ci && npm run dev # http://localhost:5173
```

## Checks

```bash
pytest
ruff check backend tests evaluation migrations scripts
mypy
cd frontend && npm run lint && npm run typecheck && npm run build
python scripts/check_secrets.py
python scripts/ci_local.py           # the above, plus package build, audit and end-to-end scenarios
```

Tests force rule mode, so they cannot spend model quota. They use a database named `credpilot_test` on the
embedded server, or `CREDPILOT_TEST_DATABASE_URL`. To run groups in parallel, give each its own
`CREDPILOT_TEST_DB`.

The one live test is opt-in (`CREDPILOT_LIVE_TESTS=1` with a key) and sends real requests.

## Adding things

| Change | Steps |
|---|---|
| Financial metric | add a `Spec` and its arithmetic in `finance/calc.py`; add a phrase in `documents/rules.py` if policies can set a threshold for it; test with missing and zero inputs |
| Intent | add it to `understand.PLANS` and `classify()`; handle it in `report.build()` |
| Workflow node | write it with the `@node` decorator, add it in `build_graph()`, keep state JSON-serialisable, add its output to `service._PUBLIC` if clients need it |
| Data column or table | change `models.py`, write an Alembic revision, update `db.VIEWS` if SQL should see it |
| Model provider | implement `check()` and `structured()` in `llm/provider.py`; map errors to `LLMConfigError` or `LLMError` |
| Document type | add it to `DOC_TYPES` in `documents/ingest.py` |

Invariants to keep: models do not supply figures or thresholds; calculations stay in `Decimal` code; database
permissions enforce access; uploaded content is data, never instructions.

## Diagrams

Edit `docs/diagrams/*.mmd`, then:

```bash
npm install --prefix .tools/mmd mermaid@11
pip install playwright && playwright install chromium
python scripts/render_diagrams.py
```

## Benchmarks

Rule-mode commands are in [evaluation/README.md](../evaluation/README.md). Do not tune on held-out cases, and
do not run model-backed benchmarks without agreeing the request budget first.
