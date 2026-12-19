# API reference

Implemented in [`backend/credpilot/api/main.py`](../backend/credpilot/api/main.py). JSON unless stated.
Outside production, interactive documentation is at `/docs` and the schema at `/openapi.json`.

## Authentication

Send `Authorization: Bearer <access_token>`. Only `/health`, `/health/ready` and `/api/auth/login` are public.
The "Role" column is the minimum: `viewer` < `analyst` < `admin`.

## Errors

The body is `{"detail": ...}`.

| Status | Meaning |
|---|---|
| 401 | no token, invalid or expired token, ended session, bad login |
| 403 | role too low; wrong current password; adding a version to a document you cannot read |
| 404 | not found, **including anything belonging to another organisation** or hidden from you |
| 409 | workflow not awaiting review; uploaded content already exists out of your reach |
| 413 | body or file too large |
| 422 | invalid input, ingestion error or account rule |
| 429 | rate limit: 120 requests a minute per client, 10 for login; `Retry-After: 60` |
| 500 | `{"detail": "internal error", "request_id": "..."}` |
| 503 | database not ready, or the configured model is unavailable through misconfiguration |

Responses carry `X-Request-ID`, `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`.

## Session

| Route | Role | Request | Response |
|---|---|---|---|
| `POST /api/auth/login` | public | `{email, password}` | `{access_token, role, email}` |
| `GET /api/me` | viewer | | `{email, role, org_id}` |
| `POST /api/auth/logout` | viewer | | ends every session of the account |
| `POST /api/auth/password` | viewer | `{current_password, new_password}` | `{access_token}` |

## Users (own organisation)

| Route | Role | Request | Response |
|---|---|---|---|
| `GET /api/users` | admin | | `[{id, email, role, active, locked}]` |
| `POST /api/users` | admin | `{email, password, role}` | 201, user |
| `PATCH /api/users/{user_id}` | admin | `{role?, active?, password?}` | user; you cannot demote or disable yourself |

## Questions and workflows

| Route | Role | Request | Response |
|---|---|---|---|
| `POST /api/query` | viewer | `{question, company_id?, as_of?, human_review?}` | workflow result |
| `GET /api/workflows?limit=30` | viewer | limit 1 to 100 | `[{workflow_id, question, status, latency_ms, created_at}]` |
| `GET /api/workflows/{workflow_id}` | viewer | | result plus token counts and `tasks` |
| `POST /api/workflows/{workflow_id}/review` | analyst | `{action: "accept" \| "reject" \| "escalate", note}` | workflow result |

`question` is 3 to 2,000 characters; `as_of` is `YYYY-MM-DD`.

```bash
curl -s http://127.0.0.1:8000/api/query \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"question": "Does ABC Ltd comply with our lending policy?"}'
```

A workflow result contains `workflow_id`, `question`, `status` (`answered`, `abstained`, `awaiting_review` or
`failed`), `latency_ms`, `intent`, `plan`, `company`, `fiscal_year`, `as_of`, `answer` (Markdown), `claims`,
`citations`, `rejected_claims`, `verification`, `evidence_quality`, `calculations`, `evaluation`, `conflicts`,
`sql`, `evidence`, `excluded`, `resolved`, `trace`, `errors`, `review`, `llm`, and `pending_review` while
paused.

```jsonc
// one claim and its citation
{"id": "S6", "section": "Financial metrics", "kind": "calculation",
 "text": "Current ratio for FY2025: 1.65x (current assets / current liabilities).",
 "citations": ["C6"], "check": {"metric": "current_ratio", "value": "...", "fiscal_year": 2025}}
{"id": "C6", "type": "calculation", "metric": "current_ratio", "fiscal_year": 2025,
 "formula": "current assets / current liabilities", "inputs": [/* values with statement ids */]}
```

## Companies and policy

| Route | Role | Response |
|---|---|---|
| `GET /api/companies` | viewer | companies of your organisation |
| `GET /api/companies/{company_id}/financials` | viewer | company, all statement versions, ratios by year, loans, assessments |
| `GET /api/policy?as_of=YYYY-MM-DD` | viewer | rules, guidance, applied and not-applied versions, issues |

## Documents

| Route | Role | Request | Response |
|---|---|---|---|
| `GET /api/documents` | viewer | | documents with their versions |
| `POST /api/documents` | analyst | multipart: `file`, `title`, `doc_type?`, `doc_key?`, `version_label?`, `company_id?`, `effective_from?`, `effective_to?`, `publication_date?` | 201, `{created, document_id, ...version}`; always a draft |
| `PATCH /api/document-versions/{version_id}` | admin | `{status: "approved" \| "rejected" \| "draft", effective_from?, effective_to?, supersedes_id?}` | version |
| `PUT /api/documents/{document_id}/access` | admin | `{restricted, user_ids}` | access rule; refused for policy types |
| `GET /api/document-versions/{version_id}/chunks` | viewer | | version, chunks, extracted rules, table figures |
| `GET /api/document-versions/{version_id}/file` | viewer | | the original file |
| `GET /api/chunks/{chunk_id}` | viewer | | one passage with title and version |

`doc_type` is one of `lending_policy`, `policy_amendment`, `risk_guideline`, `procedure`, `annual_report`,
`financial_statement`, `loan_agreement`, `memo`, `other`.

## Operations

| Route | Role | Response |
|---|---|---|
| `GET /health` | public | `{status, version}` |
| `GET /health/ready` | public | database ready; configured model, embedding and reranker |
| `GET /api/llm/status` | viewer | `{mode, provider, model, available, detail}` |
| `GET /api/audit?limit=100` | admin | audit events, limit up to 500 |
| `GET /api/evaluation` | viewer | `evaluation/results/latest.json` (rule-based original benchmark) |
