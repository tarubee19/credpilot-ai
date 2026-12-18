# CredPilot AI

Evidence-backed financial analysis and credit **decision support**. Ask a question in plain English;
CredPilot decides whether it needs the database, the documents, the calculator, the policy engine or all of
them, and returns a report in which each statement is tied to evidence.

It does not approve loans or move money. All bundled companies and policies are fictional.

**Principle:** language models interpret and coordinate; databases supply facts; Python computes metrics;
policy documents set the rules; a verifier checks the claims.

![Assessment](docs/screenshots/01-assessment.png)

## Status

Working locally with **no API key**, using a deterministic offline parser in place of a language model.
The Anthropic and OpenAI providers are implemented but **have never been run against a real API**.
Docker files and CI are written but **have never been executed**. See
[FINAL_IMPLEMENTATION_REPORT.md](FINAL_IMPLEMENTATION_REPORT.md).

## Quick start (no Docker, no database server)

Needs Python 3.11–3.13 and Node 20+. PostgreSQL with pgvector comes from a Python package.

```bash
python -m venv .venv
.venv/Scripts/activate            # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,llm,local-models,embedded-db]"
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

```bash
CREDPILOT_LLM_PROVIDER=anthropic        # needs ANTHROPIC_API_KEY or `ant auth login`
CREDPILOT_EMBEDDING_PROVIDER=fastembed  # local models, no key, ~1-2 s per document query on CPU
CREDPILOT_RERANKER=fastembed
```

Re-run `credpilot seed --reset` after changing the embedding provider (**this deletes all data**).

## Test and evaluate

```bash
pytest                                   # real PostgreSQL, a throwaway database
python evaluation/generate_benchmark.py
python evaluation/run_eval.py            # 500 cases
python evaluation/finqa_retrieval.py     # external retrieval benchmark
python tests/e2e/browser_smoke.py http://127.0.0.1:5173   # needs playwright + both servers
```

Results and their limits: [EVALUATION.md](EVALUATION.md).

## Documentation

[Architecture](ARCHITECTURE.md) · [Datasets](DATASETS.md) · [Evaluation](EVALUATION.md) ·
[Security](SECURITY.md) · [Deployment](DEPLOYMENT.md) · [Decisions](DECISIONS.md) ·
[Progress](PROGRESS.md) · [Plan](IMPLEMENTATION_PLAN.md)

## Main limitations

- Without a language model, only the supported question shapes are understood (held-out SQL: 73%).
- Document answers are extracted sentences, not composed prose.
- Policy rules are extracted only from sentences shaped like "X must be at least N".
- OCR runs only if Tesseract is installed and is untested.
- Uploads are processed synchronously; there is no background queue.
