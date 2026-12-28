# Application audit

Method: read the code, run the automated suites, and run the 15 end-to-end scenarios against a real server over HTTP (rule mode, synthetic data,
embedded PostgreSQL). Results are in `reports/final_regression_results.md` and `docs/E2E_RESULTS.md`. A feature is marked "tested" only if a test or
scenario exercises it.

## Is it multi-agent? No: say "LangGraph-orchestrated workflow"
`backend/credpilot/agents/graph.py` builds one `StateGraph` with 13 fixed nodes: `understand, permission, plan, temporal, financial_data, retrieval,
calculate, policy, conflicts, synthesize, verify, quality, human_review`. Edges are fixed, with one conditional branch after `temporal` (which of
the data and retrieval nodes to run, from the plan) and a human-review interrupt after `quality`. Only `understand`, the SQL generator and the
summary written in `synthesize` can call a language model; it interprets the question, writes SQL and drafts a narrative; the calculations, policy rules, temporal selection,
conflict checks and verification are deterministic Python. Nodes do not choose their own tools or goals, do not negotiate, and there is no
loop in which a model decides the next step. That is a workflow with tool-using LLM components, **not a set of autonomous agents**, so the CV
should not say "multi-agent" or "autonomous workflows". It is state-checkpointed (PostgresSaver), retries database errors three times, and
resumes after a human interrupt.

## Feature inventory and evidence
| Area | What exists | Evidence |
|---|---|---|
| API | 26 FastAPI routes: health, auth (login, logout, password), users, companies and financials, documents (upload, versions, chunks, file, access), policy, query, workflows, review, audit, evaluation, LLM status | `tests/test_api.py` (9 tests) |
| Authentication and sessions | hashed passwords, expiring sessions, logout and password change end old sessions, lockout after repeated failures, disabled or demoted users lose access at once | `tests/test_accounts.py` (12 tests) |
| Authorisation | roles (admin, analyst, viewer), per-organisation isolation, restricted documents invisible to others, viewers cannot decide a review | accounts and API tests; e2e scenarios 11 and 12 |
| Error handling | unexpected errors reveal nothing; production refuses unsafe settings; input limits | `test_unexpected_errors_reveal_nothing`, `test_production_refuses_unsafe_settings`, `test_input_limits` |
| Text-to-SQL | rule parser or LLM, SQLGlot validator, read-only role per organisation over `analytics` views only | SQL tests in `tests/test_units.py`, `tests/test_sql_paraphrase.py`; e2e 1 and 13 |
| RAG | BM25 + vector (pgvector) + RRF + rerank, version-aware | ablation, e2e 2 |
| Documents and OCR | PDF/text upload, OCR (RapidOCR) for scanned and rotated pages, versioning, approval, restricted access | `tests/test_documents_ocr.py` (9), API upload tests; e2e 9 and 10 |
| Calculations | ratios and year-on-year changes in Python with status and reasons | unit tests; benchmark numerical cases 26/26 held-out (rules) |
| Policy, temporal and conflicts | effective dates, supersession, amendments, conflicts between documents and database | e2e 5, 6, 7; `final_temporal_conflict_evaluation.md` |
| Verification and abstention | claims checked against evidence; abstains on missing evidence | e2e 8; benchmark abstention |
| Human review | interrupt, role-checked decision, resume once, replay refused (409), survives restart | `test_review_cannot_be_replayed`, e2e 11 and 15 |
| Audit log | admin-only audit endpoint | `test_audit_is_admin_only` |
| Database | PostgreSQL + pgvector, Alembic migrations, seed data, upgrade keeps rows | `tests/test_ops.py`, `credpilot seed` |
| Frontend | React + TypeScript + Vite: Ask, Companies, Documents, Policy timeline, History, Evaluation, Users, Account | lint, type check and production build in CI; no automated component tests |

## The user journey (13 steps in the brief)
Steps 1 to 12 are exercised through the API in e2e scenarios 1 to 15 (login, question, interpretation, SQL validation, retrieval, calculations,
policy and date checks, conflicts, verification, abstention, review, restart). Step 13 (presentation in the frontend): the screens were driven in a
headless browser in an earlier session (`tests/e2e/browser_smoke.py`, screenshots in `docs/screenshots`). **That browser run was not repeated in
this phase** because it needs Playwright and a Chromium download, which was not installed. Responsive behaviour is therefore not tested here.

## Defects found in this audit
- None in the 15 scenarios. The earlier remote CI failure was a lint ordering issue (fixed).
- The review mechanism is advisory: a reject note is appended and the workflow still ends "answered" (known, documented in `final_human_review.md`).
- The frontend has no unit or component tests.

## Not verified
Database permissions under a hostile live model, load behaviour, and the browser UI in this phase.
