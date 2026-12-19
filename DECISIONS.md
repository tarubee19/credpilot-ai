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
| Gemini default `gemini-3.5-flash-lite` | Measured 2026-12-19: about 1 s per small call; `gemini-3.8-flash` took 16 s or timed out with 504 in three of four tries | A smaller model; accuracy not yet benchmarked |
| `generate_content`, not the newer `interactions` API | Faster in the same test (1 s vs 3 s), one finish reason and usage record to check | May need to move if Google retires it |
| Key, permission and model errors are fatal; other model errors degrade | A misconfiguration must not look like a working model | A live-mode outage gives partial answers |
| No model summary for data queries | The rows are the answer, and the number check rejected summaries that repeated the question's threshold | Terser output |
| Own JSON-schema check for model output | Only a small subset is used; no new dependency | Must be extended if schemas grow |
| Accounts created by administrators only | A lending tool has no anonymous sign-up; the organisation decides who sees what | No self-service reset |
| Logout and password change end **all** sessions (token version) | Revocation without a session store | No per-device sign-out |
| Lockout after 5 failures for 15 minutes | Slows guessing across rate-limit windows | Someone who knows an email can lock it |
| Policy documents cannot be restricted | Rules must apply identically to everyone | — |
| RapidOCR instead of Tesseract | Installs into the project environment; no system install; gives per-line confidence | Larger environment; several seconds a page on CPU |
| OCR page-flip classifier off | It read upside-down pages confidently in reverse line order | Rotation is found by re-reading the page |
| Table figures are candidates, not data | Uploaded content is untrusted | A person must enter real figures |
| Model-backed benchmarks need an explicit confirmation variable | An API key cannot show whether the account can be charged | One more step |
