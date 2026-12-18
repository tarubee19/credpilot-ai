# Decisions

| Decision | Reason | Cost |
|---|---|---|
| Embedded PostgreSQL (`pixeltable-pgserver`) for development | No Docker or database server on the machine; same engine and pgvector as production | Extra optional dependency |
| Deterministic mock mode as default | No API key available; everything testable offline | Limited language understanding |
| Offline `hash` embeddings by default, `fastembed` optional | No downloads for tests; local models need no key | Default retrieval is lexical |
| Wide `financial_statements` table | Simple, reliable Text-to-SQL | New line items need a migration |
| Read-only views + one role per organisation | Isolation the database enforces | Role management |
| Most nodes are plain code | Calculations and rules must be reproducible | Less "agentic" than the label suggests |
| Answers assembled from claims; model narrative optional | Every statement is checkable | Stiff prose |
| Policies stored as typed documents | One versioning mechanism | No separate policy tables |
| No Redis/Celery | Ingestion takes well under a second here | Large uploads block a request |
| Checkpoint tables created by `migrate` | `CREATE INDEX CONCURRENTLY` deadlocked against an open request transaction | — |
| No foundation-model training or fine-tuning | System-engineering project | — |
