# CredPilot AI: technical design

Paths are relative to the repository root. See also [Architecture](ARCHITECTURE.md).

## Technology stack

| Layer | Choice | Why |
|---|---|---|
| API | FastAPI, Pydantic | typed request validation and OpenAPI |
| Database | PostgreSQL with pgvector | relational facts, vectors and workflow checkpoints in one system, with real role permissions |
| ORM and migrations | SQLAlchemy 2, Alembic, psycopg 3 | |
| Orchestration | LangGraph with `PostgresSaver` | explicit graph, durable interrupt and resume |
| SQL parsing | SQLGlot | inspect the syntax tree instead of matching strings |
| Retrieval | pgvector, `rank-bm25`, optional `fastembed` | hybrid ranking that also runs offline |
| Documents | PyMuPDF, pandas, openpyxl, RapidOCR on ONNX Runtime | local OCR; no page image leaves the machine |
| Models | `google-genai`, `anthropic`, `openai` (optional extras) | one interface, explicit choice |
| Frontend | React 19, TypeScript, Vite, Tailwind | |
| Development database | `pixeltable-pgserver` | PostgreSQL with pgvector from a Python package, without Docker |

Python 3.11 or later is declared; development and CI configuration use 3.13.

## Backend structure

```
backend/credpilot/
  agents/    graph.py, understand.py, report.py, service.py
  api/       main.py
  data/      load.py, synthetic.py, render.py, sec.py
  documents/ ingest.py, ocr.py, layout.py, rules.py, access.py
  finance/   calc.py
  llm/       provider.py
  policy/    temporal.py, engine.py, conflicts.py
  rag/       retriever.py, embeddings.py, terms.py
  sql/       service.py, validator.py, executor.py, rules_generator.py, catalog.py
  accounts.py  cli.py  config.py  db.py  logs.py  models.py  security.py
migrations/versions/  0001_initial_schema.py, 0002_accounts_access_extraction.py
```

## API

All routes except `/health`, `/health/ready` and `/api/auth/login` require `Authorization: Bearer <token>`.
`/docs` and `/openapi.json` are served only outside production.

| Route | Minimum role | Purpose |
|---|---|---|
| `GET /health`, `GET /health/ready` | public | process; database and configured providers |
| `POST /api/auth/login` | public | token |
| `GET /api/me`, `POST /api/auth/logout`, `POST /api/auth/password` | viewer | session |
| `GET /api/users`, `POST /api/users`, `PATCH /api/users/{user_id}` | admin | accounts in own organisation |
| `GET /api/llm/status` | viewer | mode, model, whether the key is accepted |
| `GET /api/companies`, `GET /api/companies/{company_id}/financials` | viewer | records and ratios |
| `POST /api/query` | viewer | `{question, company_id?, as_of?, human_review?}` |
| `GET /api/workflows`, `GET /api/workflows/{workflow_id}` | viewer | history and trace |
| `POST /api/workflows/{workflow_id}/review` | analyst | `{action: accept\|reject\|escalate, note}` |
| `GET /api/documents`, `GET /api/document-versions/{version_id}/chunks`, `GET /api/chunks/{chunk_id}` | viewer | documents and passages |
| `GET /api/document-versions/{version_id}/file` | viewer with access | original upload |
| `POST /api/documents` | analyst | upload; always a draft |
| `PATCH /api/document-versions/{version_id}` | admin | approve, reject, set dates and supersession |
| `PUT /api/documents/{document_id}/access` | admin | `{restricted, user_ids}`; refused for policy types |
| `GET /api/policy?as_of=` | viewer | effective rules on a date |
| `GET /api/audit` | admin | audit events |
| `GET /api/evaluation` | viewer | `evaluation/results/latest.json` (rule-based original benchmark) |

Middleware applies a sliding-window limit per client (120/min, 10/min for login), rejects oversized bodies,
adds `X-Request-ID`, `nosniff` and `no-store`, and converts unhandled errors to a generic 500.
`LLMConfigError` becomes 503; ingestion and account errors become 422.

## Database

| Table | Model | Notes |
|---|---|---|
| `organisations` | `Organisation` | tenant root |
| `role_orgs` | `RoleOrg` | maps a reader role to one organisation |
| `users` | `User` | role, `active`, `token_version`, `failed_logins`, `locked_until` |
| `companies` | `Company` | unique per organisation |
| `financial_statements` | `FinancialStatement` | unique (company, year, version); one `is_current`; 21 line items as `Numeric(20,3)` |
| `sec_facts` | `SecFact` | tag, accession, filing date |
| `loans`, `credit_assessments` | `Loan`, `CreditAssessment` | |
| `documents` | `Document` | family: `doc_key`, type, `restricted` |
| `document_versions` | `DocumentVersion` | effective, publication, approval and upload dates, `approval_status`, `supersedes_id`, content hash, warnings, `extraction`, `storage_path` |
| `document_access` | `DocumentAccess` | users allowed on a restricted document |
| `chunks` | `Chunk` | page, section, text, `suspicious`, `embedding vector(384)`, HNSW cosine index |
| `policy_rules` | `PolicyRule` | metric, operator, threshold, severity, industry, source quote |
| `workflows`, `agent_tasks` | `Workflow`, `AgentTask` | result JSON, tokens, per-node trace |
| `audit_events` | `AuditEvent` | |

LangGraph's checkpoint tables are created during migration.

### Read-only analytics surface

`db.VIEWS` defines `analytics.companies`, `financials`, `financial_history`, `loans` and
`credit_assessments`. Each filters on `(select org_id from public.role_orgs where role_name = current_user)`
and is created with `security_barrier`. `ensure_reader_role()` creates `cp_reader_<database>_<org>` with an
HMAC-derived password, `default_transaction_read_only`, a statement timeout, a connection limit of 10, and
`SELECT` on those views only.

## SQL generation and execution

`sql.service.answer(org_id, question)` returns `ok`, `unanswerable` or `error`.

1. Generate: model (`schema_text()` plus `catalog.NOTES`, response `{sql, answerable}`) or
   `rules_generator.generate()`.
2. `validator.validate()`: at most 4,000 characters, exactly one statement, `Select` or `Union`, no write or
   session constructs, no recursive CTE, allow-listed functions, only `analytics.<view>`, row limit added or
   reduced to `sql_max_rows` (200).
3. `executor.execute()`: connect as the reader role, read-only, `set local statement_timeout` (5,000 ms),
   roll back afterwards.
4. On rejection or database error, send the message back to the model, at most `sql_max_retries` (2) times.
   Each attempt is one model request.

## Financial calculations

`finance.calc.SPECS` holds label, formula, unit and inputs for 14 metrics; `calculate()` and
`calculate_all()` return `Result(metric, fiscal_year, status, value, reason, inputs)`. Values are rounded
half-up to 4 places; display uses 2.

## Documents

`documents.ingest.ingest()`:

- Allowed: `.pdf .xlsx .csv .txt .md`. Content must match the extension; PDFs over 500 pages or password
  protected are refused; XLSX expansion is capped at 100 MB; upload limit 15 MB.
- Identical content (SHA-256) within an organisation returns the existing version.
- A PDF page with little digital text and a large image is read by OCR (200 DPI, at most 20 pages per
  upload). Rotations are tried when the first reading looks wrong. Lines under score 0.5 are dropped; pages
  under 0.80 confidence raise a warning.
- `layout.statement_figures()` reads tables that have a year header row. These candidates are stored in
  `extraction` and used only for conflict detection; they never overwrite statements.
- `chunk_pages()` splits on headings and packs to about 900 characters.
- `rules.extract_rules()` matches sentences such as "the current ratio must be at least 1.30"; "should" makes
  a rule advisory, "For X borrowers" scopes it to an industry. Sentences of other shapes yield no rule.
- Originals are stored under `var/documents/<org>/<hash><ext>`.

## Embeddings and retrieval

| Setting | Default | Alternative |
|---|---|---|
| `CREDPILOT_EMBEDDING_PROVIDER` | `hash`: feature hashing, lexical only | `fastembed`: `BAAI/bge-small-en-v1.5` |
| `CREDPILOT_RERANKER` | `lexical`: term coverage and density | `fastembed`: `Xenova/ms-marco-MiniLM-L-6-v2` |

Both vector sizes are 384. `retriever.search()` filters, ranks by cosine distance and BM25 (pool of 30,
with query expansion from `rag/terms.py`), fuses with reciprocal rank (k = 60), reranks, and `relevant()`
applies a floor (0.30 lexical, 0.02 cross-encoder). Changing the embedding provider requires re-ingestion.

## Policy dates, verification and citations

See [Architecture §10–12](ARCHITECTURE.md#10-policy-versioning-and-temporal-reasoning). Entry points:
`policy.temporal.resolve()`, `policy.engine.evaluate()`, `policy.conflicts`, `agents.report.build()`,
`verify()`, `evidence_quality()`, `render()`.

## Users and permissions

`accounts.py`: administrators create accounts; no self-registration. Password at least 12 characters and not
trivially guessable; 5 failures lock for 15 minutes; one error message for all login failures. An
administrator cannot disable or demote themselves. `documents/access.py` computes hidden documents for a user
and also hides stored answers that quote them.

## Human review

`graph.n_human_review` raises a LangGraph interrupt. `service.resume()` continues the thread. The API first
moves the row from `awaiting_review` to `reviewing` in one update, so a review cannot be replayed.

## Frontend

`main.tsx` (login, shell, model status), `Ask.tsx` (question, report, evidence, SQL, ratios, policy, review),
`views.tsx` (companies, documents, policy timeline, history, evaluation), `Users.tsx`, `ui.tsx`, `api.ts`.
The token is kept in `sessionStorage`. The Vite development server proxies `/api` and `/health` to
`127.0.0.1:8000`.

## Configuration

Read by `config.Settings` from `CREDPILOT_*` variables and `.env` (`GEMINI_API_KEY` without prefix). The
template is [.env.example](../.env.example); never commit `.env`.

| Variable | Default |
|---|---|
| `CREDPILOT_ENV` | `development` |
| `CREDPILOT_DATABASE_URL` | empty = embedded PostgreSQL |
| `CREDPILOT_VAR_DIR` | `var/` |
| `CREDPILOT_JWT_SECRET` | generated into `var/` in development; required in production |
| `CREDPILOT_JWT_TTL_MINUTES` | 480 |
| `CREDPILOT_LLM_PROVIDER` | `mock` (no model) |
| `CREDPILOT_GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `CREDPILOT_LLM_TIMEOUT_S`, `CREDPILOT_LLM_MAX_ATTEMPTS` | 45, 3 |
| `CREDPILOT_SQL_TIMEOUT_MS`, `CREDPILOT_SQL_MAX_ROWS`, `CREDPILOT_SQL_MAX_RETRIES` | 5000, 200, 2 |
| `CREDPILOT_MAX_UPLOAD_MB`, `CREDPILOT_OCR_ENABLED` | 15, true |
| `CREDPILOT_RATE_LIMIT_PER_MINUTE`, `CREDPILOT_LOGIN_RATE_LIMIT_PER_MINUTE` | 120, 10 |
| `CREDPILOT_LOG_FORMAT` | `text` |

Production startup fails on wildcard CORS, a missing database URL or a secret under 32 characters. A live
provider without a key fails at startup rather than falling back.

## Migrations

`credpilot migrate` runs Alembic to head. `0001` creates the schema, views and checkpoint tables; `0002` adds
account security, document access and extraction metadata. `credpilot seed` migrates first; the container
entrypoint migrates on every start. After restoring to a new server or rotating the JWT secret, run
`credpilot ensure-roles`.

## Error handling

See [Architecture §18](ARCHITECTURE.md#18-errors-and-fallbacks).
