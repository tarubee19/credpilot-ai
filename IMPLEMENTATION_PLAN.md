# Implementation plan and checklist

Ticked means built **and** exercised by a test or a run. Unticked items say what is missing.

- [x] 0 Repository inspection, architecture, specification
- [x] 1 Synthetic data, document generators, 500-case benchmark with held-out split, licences
  - [x] ConvFinQA and Spider adapters
  - [x] Their model results (samples of 25 dialogues and 50 questions)
  - [ ] Spider 2.0
- [x] 2 FastAPI, models, migrations (upgrade/downgrade checked), auth, roles, tenancy, logging
  - [x] User management, sessions, lockout, per-document permissions
  - [ ] MFA, self-service password reset
- [x] 3 Synthetic and SEC data, provenance, restatements, missing values
- [x] 4 PDF/CSV/XLSX ingestion, hashing, dedup, versions, approval, effective dates
  - [x] OCR for scanned, rotated and mixed PDFs; table figures (synthetic documents only)
- [x] 5 pgvector + BM25 + fusion + reranking, filters, citations, unanswerable handling
- [x] 6 Text-to-SQL: catalogue, validation, read-only role, timeout, limits, logging (offline parser)
  - [ ] LLM generation and retry loop against a real model
- [x] 7 Calculation engine
- [x] 8 Policy evaluation
- [x] 9 LangGraph: routing, parallel branches, checkpoints, retries, human-review interrupt
- [x] 10 Temporal resolution and conflict detection
- [x] 11 Claim verification, abstention, evidence quality
- [x] 12 Tests and evaluation
  - [x] Independent 489-case benchmark, review queue, 15 end-to-end scenarios
  - [ ] Model-backed benchmark; human review of cases; load tests
- [x] 13 Frontend (browser smoke test passed)
  - [ ] Frontend unit tests
- [ ] 14 Deployment: Docker, nginx, TLS overlay, backup scripts, CI written; **never built or run**; not deployed; no monitoring
- [x] 15 Documentation and report
