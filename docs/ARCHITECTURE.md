# CredPilot AI: system architecture

Describes the application code as of commit `8ae2ca3`. Companion documents:
[Technical design](TECHNICAL_DESIGN.md) · [AI methodology](AI_METHODOLOGY.md) ·
[Evaluation methodology](EVALUATION_METHODOLOGY.md) · [Implementation report](IMPLEMENTATION_REPORT.md) ·
[Deployment guide](DEPLOYMENT_GUIDE.md)

## 1. Project overview and problem statement

A credit analyst's question ("Does ABC Ltd comply with our lending policy?") needs figures from a database,
clauses from documents, ratios computed correctly, the policy version that was in force on a given date, and a
check for sources that disagree. CredPilot AI gathers these, returns an answer as discrete claims that each
point to evidence, and abstains when the evidence does not support an answer.

It is **decision support**. It does not approve or reject loans, move money or forecast. Bundled companies and
policies are fictional.

## 2. Design goals and engineering principles

| Principle | How the code enforces it |
|---|---|
| Models interpret and coordinate; they do not supply facts | Figures come from SQL and `finance/calc.py`; claims are assembled by `agents/report.py` |
| Python computes | All ratios are `Decimal` arithmetic in `finance/calc.py` |
| Policies set the rules | Thresholds are extracted from approved documents (`documents/rules.py`), never typed into code |
| Permissions, not prompts, are the security boundary | Per-organisation read-only PostgreSQL roles over filtered views (`db.py`) |
| Uploaded content is untrusted | Uploads are drafts; injection-like passages are excluded; upload date never gives authority |
| Say when you do not know | Abstention in understanding, retrieval, SQL and evidence-quality stages |
| No false confidence | Evidence quality is `sufficient`, `partial` or `insufficient`, with reasons; no probabilities |

## 3. High-level architecture

![System architecture](diagrams/rendered/system_architecture.svg)

Source: [`system_architecture.mmd`](diagrams/system_architecture.mmd).

One process serves the API and runs workflows and ingestion. There is no queue or separate worker.

## 4. Components

| Component | What it does and why | Inputs → outputs | Talks to | Key decision |
|---|---|---|---|---|
| `api/main.py` | HTTP surface; the only entry point for users | requests → JSON | all below | every query is scoped by the caller's `org_id`; foreign ids look like 404 |
| `agents/graph.py` | Orders the steps of one question | question and user context → final state | all engines | a fixed graph, not free-form tool calling |
| `agents/understand.py` | Turns a question into intent, company, year, date, plan | text → dict | model (optional) | model output is checked against known companies and the question's own words |
| `sql/` | Question to a validated, executed `SELECT` | text → rows | model or rule parser, PostgreSQL | two independent barriers: parser allow-list and database role |
| `rag/` | Finds passages that answer a question | query and filters → ranked hits | `chunks` | permissions, approval and date filters apply **before** ranking |
| `documents/` | Reads uploads into text, chunks, candidate figures and rules | bytes → `document_versions`, `chunks`, `policy_rules` | OCR, embeddings | low-confidence readings are flagged, not trusted |
| `finance/calc.py` | 14 financial metrics | statements → value or "unavailable" with reason | none | a missing input never becomes zero |
| `policy/temporal.py` | Which rules applied on a date | org and date → rules with provenance | policy tables | approval and effective dates decide, not upload order |
| `policy/engine.py` | Compares metrics with rules | ratios and rules → status per rule | none | pure function |
| `policy/conflicts.py` | Reports disagreements between sources | statements, documents, rules → findings | `chunks`, documents | report, never silently pick |
| `agents/report.py` | Builds claims and citations, re-verifies, renders | state → answer | database | a claim that fails verification is removed |
| `llm/provider.py` | The only module that calls a model | system, prompt, JSON schema → object and token usage | provider SDK | configuration errors are fatal; transient errors are labelled |

## 5. Query lifecycle

```mermaid
sequenceDiagram
  participant U as User
  participant A as API
  participant G as LangGraph
  participant D as PostgreSQL
  participant M as Model (optional)
  U->>A: POST /api/query
  A->>A: token, rate limit, role
  A->>D: documents hidden from this user
  A->>G: invoke(question, org, hidden documents, date)
  G->>M: classify question (skipped if a refusal rule matches)
  G->>D: company belongs to organisation?
  G->>D: resolve policy for the as-of date
  alt data question
    G->>M: write SQL
    G->>D: run as read-only role
  else documents and figures
    G->>D: statements and passages
    G->>G: calculate, evaluate policy, detect conflicts
  end
  G->>G: build claims
  G->>D: verify claims against sources
  G->>M: optional summary of verified claims
  G->>D: checkpoint
  G-->>A: state (or interrupt for review)
  A->>D: save workflow, tasks, audit event
  A-->>U: answer, claims, citations, trace
```

## 6. Agent workflow (LangGraph)

![Agent workflow](diagrams/rendered/agent_workflow.svg)

Source: [`agent_workflow.mmd`](diagrams/agent_workflow.mmd).

Each node is wrapped to time itself and append a trace entry. A step that raises an unexpected error records
it and the answer says which output is missing. Model configuration errors, interrupts and database
connection errors are re-raised; the last are retried up to 3 times.

Plans by intent (`understand.PLANS`):

| Intent | Capabilities |
|---|---|
| `assessment`, `compliance` | financial data, retrieval, calculation, policy, conflicts |
| `calculation` | financial data, calculation, conflicts |
| `data_query` | SQL |
| `policy_question`, `policy_change` | temporal, retrieval |
| `document_question` | retrieval |
| `unsupported` | none (abstain) |

This is a graph of mostly deterministic functions. It is not a set of autonomous agents.

## 7. Text-to-SQL

![Text-to-SQL execution](diagrams/rendered/query_execution.svg)

Source: [`query_execution.mmd`](diagrams/query_execution.mmd).

Accepted: one `SELECT` or `UNION`, allow-listed functions, only the views `analytics.companies`,
`financials`, `financial_history`, `loans` and `credit_assessments`, with a row limit of 200. The rule parser
returns nothing rather than guessing.

## 8. Document ingestion and retrieval

![Ingestion and retrieval](diagrams/rendered/rag_pipeline.svg)

Source: [`rag_pipeline.mmd`](diagrams/rag_pipeline.mmd).

## 9. Financial calculations

Revenue and profit growth, gross, operating and net margins, current and quick ratios, debt-to-equity,
interest coverage, operating and free cash flow, cash conversion, operating-cash-flow growth and working
capital. Each result carries its formula and every input with statement id, year, currency and unit. A metric
is `unavailable`, with a reason, when an input is missing, a denominator is zero, equity or net income makes
the ratio meaningless, or periods use different units.

## 10. Policy versioning and temporal reasoning

1. Approved `lending_policy` version covering the date; superseded versions are excluded.
2. Approved `policy_amendment` versions covering the date and issued on or after that version's start; later
   ones override rule by rule, keyed on (metric, industry).
3. Approved `risk_guideline` versions are *guidance*. A difference is reported as a conflict; a value that
   passes the policy but fails a stricter guideline becomes "requires review".

Drafts, rejected, expired and future versions are listed as not applied, with the reason.

## 11. Conflicting evidence

| Finding | Severity | Trigger |
|---|---|---|
| `figure_mismatch` | high | an approved document states a figure more than 0.5% from the system of record |
| `missing_period`, `balance_sheet_imbalance`, `mixed_units` | high | statement series problems |
| `restatement` | medium | a restated year is in use |
| `threshold_conflict` | medium | guideline and policy disagree |
| `overlapping_versions` | high | two approved versions cover a date without a supersedes link |
| `unapproved_version` | info | a draft exists and was ignored |

Calculations always use the system of record.

## 12. Citations and provenance

| Claim kind | Citation | Re-checked before release |
|---|---|---|
| document, policy | chunk id and exact quote | quote is in the chunk, same organisation, version approved, policy covers the date |
| calculation, observation | metric, year, formula, inputs | recalculated and compared |
| data | the executed SQL and row count | a citation must exist; rows are not re-queried |
| conflict, limitation | chunk id where relevant | not verified |

Claims that fail are moved to `rejected_claims` with the reason.

## 13. Abstention and human review

Abstention happens when a refusal rule matches (approve or move money, forecasts, prompt probing), the
company is unknown or not the caller's, SQL cannot answer, no passage clears the relevance floor, or no
supported claim remains.

![Human review](diagrams/rendered/human_review.svg)

Source: [`human_review.mmd`](diagrams/human_review.mmd).

Two limits: the decision only appends a note (a rejected draft still ends with status `answered`), and
nothing stops the person who asked from being the reviewer.

A second control point sits in ingestion: a document has no effect until an administrator approves it.

## 14. Data model

The entity-relationship diagram and table list are in [Database design](DATABASE_DESIGN.md).

## 15. API and frontend

FastAPI serves JSON under `/api` plus `/health` and `/health/ready`; see the route table in
[Technical design](TECHNICAL_DESIGN.md#api). The React app has pages for Ask, Companies, Documents, Policy,
History, Evaluation, Users (administrators) and Account. It holds no business logic.

## 16. Authentication and authorisation

Email and password (scrypt), signed HS256 token valid 8 hours, carrying a per-user version so that logout,
password, role or activation changes end all sessions. Roles: viewer < analyst < admin. Restricted documents
are visible to administrators and listed users only.

## 17. Security and tenant isolation

Organisation filters in the API, per-organisation database roles for generated SQL, permission filters before
retrieval, upload checks, injection flagging, security headers and a secret scan. Details and known gaps:
[SECURITY.md](../SECURITY.md). Not audited or penetration-tested.

## 18. Errors and fallbacks

| Failure | Behaviour |
|---|---|
| Model key or model rejected, payment required, free tier unavailable | request fails with 503; rules are **not** substituted |
| Quota, timeout, server or invalid output while **classifying** | rule classifier is used; result labelled degraded |
| Same while **writing SQL** | no fallback: the question is answered with "the language model is unavailable" |
| Same while **summarising** | summary omitted; result labelled degraded |
| Summary uses a number not in the claims | rewritten once, then dropped |
| A workflow step raises | recorded, shown as a limitation |
| Database connection error | step retried up to 3 times |
| Anything else in the API | generic 500 with a request id |

## 19. Logging and observability

Implemented: request log with request id and duration, SQL log, model token and latency log, a JSON log
format, per-workflow node trace and token counts in the database, and an audit table. **Not implemented:**
metrics, tracing, alerting, error reporting.

## 20. Current limitations

- One process; rate limiting is in memory.
- BM25 is rebuilt per query over every candidate chunk loaded into memory, so it will not scale to a large
  corpus.
- OCR runs inside the upload request.
- Without a model, unfamiliar wording often fails. With Gemini, document answers and numerical cases scored
  **lower** than rules on the held-out split ([evaluation](../README.md#evaluation)).
- Document answers are extracted sentences, not composed prose.
- The compose stack came up healthy once in remote CI, the CI backend job has not yet passed, and nothing is deployed.
