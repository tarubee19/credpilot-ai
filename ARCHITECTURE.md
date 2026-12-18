# Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI: auth, roles, tenancy]
  API --> G[LangGraph workflow]
  G --> RO[(analytics views<br/>read-only role per org)]
  G --> DB[(PostgreSQL + pgvector)]
  G --> CALC[Decimal calculation engine]
  G --> POL[Policy + temporal engine]
  G -.optional.-> LLM[Anthropic / OpenAI]
```

## Workflow

```mermaid
flowchart TD
  U[understand] --> P[permission and context] --> R[planner/router] --> T[temporal validation]
  T -->|data needed| F[financial data / Text-to-SQL]
  T -->|documents needed| Q[retrieval]
  T -->|abstaining| S
  F --> C[calculate]
  Q --> C
  C --> E[policy evaluation] --> X[conflict detection] --> S[synthesis: claims]
  S --> V[evidence verification] --> QC[quality control] --> H{review requested and adverse?}
  H -->|yes| I[interrupt: wait for a person] --> END
  H -->|no| END
```

Financial data and retrieval run in the same superstep and join at `calculate`. State is JSON-only and
checkpointed in PostgreSQL, so a paused workflow can be resumed by another process. Transient database errors
are retried up to 3 times; any other step failure is recorded and reported as a limitation in the answer.

## Nodes

Most nodes are deterministic code, not agents. A model is used in three places at most.

| Node | Input → output | Model? | May access | On failure | Tests |
|---|---|---|---|---|---|
| understand | question → intent, company, date | optional, output validated against known companies | company names | falls back to rules | units, workflow |
| permission | company → allowed or abstain | no | companies of the caller's org | abstain | api, workflow |
| plan | intent → capabilities (`PLANS`) | no | none | — | routing test |
| temporal | date → effective rules | no | policy tables | reported | temporal tests |
| financial_data | question → SQL rows / statements | optional (SQL only), validated | read-only views | bounded retries, then "cannot answer" | sql, timeout, role tests |
| retrieval | query → passages | no (embeddings, reranker) | chunks of the org | reported | injection test, benchmark |
| calculate | statements → ratios with inputs | no | state only | "unavailable" + reason | formula tests |
| policy | ratios + rules → statuses | no | state only | "indeterminate" | benchmark |
| conflicts | statements, documents, rules → findings | no | org data | reported | conflict tests |
| synthesize | findings → claims + citations | no | state only | — | workflow |
| verify | claims → claims minus unsupported | no | source rows | claim removed | tamper test |
| quality | claims → evidence quality, answer | optional narrative, rejected if it adds numbers | verified claim text | narrative dropped | units |
| human_review | interrupt / resume | no | — | stays pending | resume, replay tests |

Model prompts and output schemas live next to their callers: `agents/understand.py`, `sql/service.py`,
`agents/graph.py` (narrative).

## Data model

```mermaid
erDiagram
  organisations ||--o{ users : has
  organisations ||--o{ companies : has
  organisations ||--o{ role_orgs : "maps reader role"
  companies ||--o{ financial_statements : "versioned per year"
  companies ||--o{ sec_facts : provenance
  companies ||--o{ loans : has
  companies ||--o{ credit_assessments : has
  companies |o--o{ documents : "optional owner"
  documents ||--o{ document_versions : has
  document_versions |o--o| document_versions : supersedes
  document_versions ||--o{ chunks : "text + vector(384)"
  document_versions ||--o{ policy_rules : "extracted thresholds"
  chunks ||--o{ policy_rules : "source quote"
  users ||--o{ workflows : asks
  workflows ||--o{ agent_tasks : trace
  organisations ||--o{ audit_events : logs
```

Policies are documents of type `lending_policy`, `policy_amendment` or `risk_guideline`; their versions are
`document_versions`. Metrics are calculated on demand rather than stored.

## Policy precedence

1. Approved lending-policy version in force on the date (superseded versions excluded).
2. Approved amendments effective on the date, issued after that version started; later ones override.
3. Risk guidelines never override the policy. A difference is reported as a conflict, and a value that passes
   the policy but fails the stricter guideline becomes "requires review".

Drafts, rejected, expired and future versions are listed as not applied. Upload date never decides.

## API

Interactive reference at `/docs`. All routes except health and login need a bearer token.

| Route | Role |
|---|---|
| `POST /api/auth/login`, `GET /api/me` | any |
| `GET /api/companies`, `/api/companies/{id}/financials` | viewer |
| `POST /api/query`, `GET /api/workflows[/{id}]` | viewer |
| `POST /api/workflows/{id}/review` | analyst |
| `GET /api/documents`, `/api/document-versions/{id}/chunks`, `/api/chunks/{id}`, `/api/policy` | viewer |
| `POST /api/documents` (always creates a draft) | analyst |
| `PATCH /api/document-versions/{id}` (approve/reject) | admin |
| `GET /api/audit` | admin |
| `GET /api/evaluation`, `/health`, `/health/ready` | viewer / public |

## Layout

```
backend/credpilot/  agents/ api/ data/ documents/ finance/ llm/ policy/ rag/ sql/
migrations/         Alembic
evaluation/         benchmark generator, runner, FinQA retrieval, results
tests/              unit, workflow, API, browser smoke
frontend/           React + TypeScript + Tailwind
docker/             images, nginx, entrypoint
```
