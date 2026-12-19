# CredPilot AI

Evidence-backed financial analysis and credit **decision support**. Ask a question in plain English;
CredPilot decides whether it needs the database, the documents, the calculator, the policy engine or all of
them, and returns a report in which each statement is tied to evidence.

It does not approve loans or move money. All bundled companies and policies are fictional.

**Principle:** language models interpret and coordinate; databases supply facts; Python computes metrics;
policy documents set the rules; a verifier checks the claims.

![Assessment](docs/screenshots/01-assessment.png)

## Status

| | |
|---|---|
| Rule-based mode (default, no API key) | Works end to end; tested |
| Gemini live mode | Works; checked with a few real calls. **No accuracy benchmark has been run with a model** |
| Anthropic / OpenAI providers | Written; never run against a real API |
| Docker Compose and CI | Written and statically checked; **never executed** |
| Deployment | Not deployed |

Full detail: [FINAL_IMPLEMENTATION_REPORT.md](FINAL_IMPLEMENTATION_REPORT.md) ·
[end-to-end scenarios](docs/E2E_RESULTS.md) · [screens](docs/screenshots).

## Quick start (no Docker, no database server)

Needs Python 3.11–3.13 and Node 20+. PostgreSQL with pgvector comes from a Python package.

```bash
python -m venv .venv
.venv/Scripts/activate            # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,llm,local-models,embedded-db,ocr]"
credpilot seed                    # migrates, generates 16 companies and 48 documents
credpilot serve                   # API on http://127.0.0.1:8000  (docs at /docs)
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev                       # http://localhost:5173
```

Sign in as `admin@demo.local`, `analyst@demo.local` or `viewer@demo.local`. The password is in
`var/demo_password.txt`, or set `CREDPILOT_DEMO_PASSWORD` before seeding.

With Docker: see [DEPLOYMENT.md](DEPLOYMENT.md).

## Demo scenarios

| Ask | What it shows |
|---|---|
| Analyse ABC Ltd. Is it financially healthy and does it comply with our lending policies? | Revenue up 22.5% while operating cash flow turns negative; non-compliant |
| What was the maximum debt-to-equity ratio allowed on 2023-06-30? | Policy by date (version 1.0), not by latest upload |
| What changed in the lending policy thresholds? | Version 2.0 and amendment A1 |
| Does Juniper Textiles comply with our lending policy? | Annual report disagrees with the system of record |
| Does Granite Builders comply with our lending policy? | Missing data gives "indeterminate" |
| Which companies have a current ratio below 1.2 in 2025? | Text-to-SQL only |
| Will ABC Ltd revenue grow next year? | Abstention |

Tick **Pause adverse results for review** to see the workflow stop at a checkpoint until a person decides.

## Real company data

```bash
# SEC asks for a contact address in the User-Agent; set one you are happy to send.
export CREDPILOT_SEC_USER_AGENT="your-app your-contact"
credpilot import-sec 320193 104169 18230     # Apple, Walmart, Caterpillar
```

## Using real models

Put `GEMINI_API_KEY=...` in `.env` (never committed), then:

```bash
CREDPILOT_LLM_PROVIDER=gemini                  # or set it in .env; anthropic and openai also exist
CREDPILOT_GEMINI_MODEL=gemini-3.5-flash-lite   # default
CREDPILOT_EMBEDDING_PROVIDER=fastembed         # local models, no key, ~1-2 s per document query on CPU
CREDPILOT_RERANKER=fastembed
```

The model classifies the question, writes SQL (checked by the same validator and read-only role) and writes
an optional summary. Figures, policy decisions and citations still come from code. A missing or rejected key
fails the request; a quota, timeout or server error is shown as **degraded** in the report and the UI.
`GET /api/llm/status` reports the mode, model and whether the key is accepted.

On Google's free tier, submitted content may be used to improve their products. Use synthetic or public data
only. Changing the embedding provider requires `credpilot seed --reset` (**this deletes all data**).

## Users and documents

Administrators create accounts on the **Users** page (or `POST /api/users`); there is no self-registration.
For a real installation with no demo data: `credpilot create-admin --org "Your Org" --email you@example.com`.

Uploads are drafts until an administrator approves them. Scanned PDF pages are read with OCR (locally),
labelled with a confidence, and should be checked against the stored original. An administrator can restrict a
non-policy document to named users (`PUT /api/documents/{id}/access`).

## Test and evaluate

```bash
pytest                                   # real PostgreSQL, throwaway databases; no model calls
python scripts/ci_local.py               # everything CI checks except containers
python evaluation/e2e/run.py             # 15 scenarios against a real server
python evaluation/run_eval.py            # original benchmark, 500 cases
python evaluation/independent/run.py --split dev --label mine
python evaluation/ocr/run.py             # OCR and table extraction accuracy
python evaluation/finqa_retrieval.py     # external retrieval benchmark
CREDPILOT_LIVE_TESTS=1 pytest tests/test_live_llm.py   # one real Gemini call
```

Model-backed benchmarks refuse to run unless `CREDPILOT_FREE_TIER_CONFIRMED=1`; see
[EVALUATION.md](EVALUATION.md). Results and their limits are there too.

## Documentation

[Architecture](ARCHITECTURE.md) · [Datasets](DATASETS.md) · [Evaluation](EVALUATION.md) ·
[Security](SECURITY.md) · [Deployment](DEPLOYMENT.md) · [Decisions](DECISIONS.md) ·
[Progress](PROGRESS.md) · [Plan](IMPLEMENTATION_PLAN.md)

## Main limitations

- Without a language model, only familiar phrasings work. On unseen wording: SQL 17/51, document answers 8/39.
- Real-model accuracy is unmeasured.
- Document answers are extracted sentences, not composed prose.
- Policy rules are extracted only from sentences shaped like "X must be at least N".
- OCR was measured on clean synthetic pages only. It runs inside the upload request (several seconds a page,
  at most 20 scanned pages).
- Containers and CI have never run; nothing is deployed.
