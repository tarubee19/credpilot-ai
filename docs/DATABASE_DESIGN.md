# Database design

One PostgreSQL database with the `pgvector` extension holds relational data, embeddings, workflow checkpoints
and the read-only query surface. Models are in [`models.py`](../backend/credpilot/models.py).

## Entity relationships

```mermaid
erDiagram
  organisations ||--o{ users : has
  organisations ||--o{ companies : has
  organisations ||--o{ role_orgs : "reader role"
  organisations ||--o{ audit_events : logs
  companies ||--o{ financial_statements : "versions per year"
  companies ||--o{ sec_facts : provenance
  companies ||--o{ loans : has
  companies ||--o{ credit_assessments : has
  companies |o--o{ documents : "optional owner"
  documents ||--o{ document_versions : has
  document_versions |o--o{ document_versions : supersedes
  document_versions ||--o{ chunks : contains
  document_versions ||--o{ policy_rules : yields
  chunks ||--o{ policy_rules : "source sentence"
  documents ||--o{ document_access : "restricted to"
  users ||--o{ document_access : granted
  users ||--o{ workflows : asks
  workflows ||--o{ agent_tasks : traces
```

Every tenant-owned row carries `org_id` with `ON DELETE CASCADE`. `agent_tasks` is scoped through its
workflow.

## Tables

| Table | Important columns | Constraints and indexes |
|---|---|---|
| `organisations` | `name` | unique name |
| `users` | `role`, `active`, `token_version`, `failed_logins`, `locked_until` | unique email |
| `companies` | `industry`, `ticker`, `cik`, `is_synthetic` | unique (org, name) |
| `financial_statements` | `fiscal_year`, `statement_version`, `is_current`, `is_restatement`, `currency`, `unit`, `source_ref`, 21 line items `Numeric(20,3)` | unique (company, year, version) |
| `sec_facts` | `tag`, `value`, `accession`, `filed` | |
| `loans` | `principal`, `outstanding`, `interest_rate`, `status` | |
| `credit_assessments` | `rating`, `outcome`, `note` | |
| `documents` | `doc_key`, `doc_type`, `restricted` | unique (org, doc_key) |
| `document_versions` | effective, publication, approval and upload dates, `approval_status`, `supersedes_id`, `content_hash`, `warnings`, `extraction`, `storage_path` | unique (document, label); unique (org, content_hash) |
| `document_access` | `document_id`, `user_id` | composite primary key |
| `chunks` | `page`, `section`, `text`, `suspicious`, `embedding vector(384)` | **HNSW index, cosine** |
| `policy_rules` | `metric`, `operator`, `threshold`, `severity`, `industry`, `quote` | |
| `workflows`, `agent_tasks` | `status`, `result` (JSONB), token counts, per-node trace | |
| `audit_events` | `action`, `detail` (JSONB) | |

`org_id` and the main foreign keys are indexed. LangGraph's checkpoint tables are created by
`credpilot migrate`.

## Read-only analytics surface

Text-to-SQL cannot see the tables. It sees five views in schema `analytics`, defined in
[`db.py`](../backend/credpilot/db.py): `companies`, `financials` (current statements only),
`financial_history` (every version), `loans` and `credit_assessments`.

- Each view filters on `(select org_id from public.role_orgs where role_name = current_user)` and is created
  with `security_barrier`. A query cannot change which role it is connected as.
- Each organisation has a login role `cp_reader_<database>_<org>`: `SELECT` on those views only,
  `default_transaction_read_only`, a statement timeout and a limit of 10 connections.
- The role password is derived by HMAC from the application secret.

## Migrations

| Revision | Adds |
|---|---|
| [`0001`](../migrations/versions/0001_initial_schema.py) | schema, HNSW index, analytics views |
| [`0002`](../migrations/versions/0002_accounts_access_extraction.py) | session versioning and lockout, restricted documents, extraction metadata, stored file path |

`credpilot migrate` runs Alembic to head and creates the checkpoint tables. After restoring to another server,
or rotating the secret, run `credpilot ensure-roles`.

## Development database

With `CREDPILOT_DATABASE_URL` empty, the application starts an embedded PostgreSQL under `var/pgdata` using
the optional `pixeltable-pgserver` package. This is for development only; production mode requires a real
database URL.
