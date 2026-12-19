# Security and reliability

**No security audit, penetration test or certification has been performed.** Treat the system as a
demonstration until reviewed. The control-by-control table with test names is in [SECURITY.md](../SECURITY.md).

## Design rule

Permissions and deterministic checks are the security boundary. Prompts are not: nothing relies on a model
obeying an instruction.

## Authentication and access

| Area | Behaviour | Code |
|---|---|---|
| Passwords | scrypt; at least 12 characters; 5 failures lock the account for 15 minutes; one message for every failure | `accounts.py`, `security.py` |
| Sessions | signed HS256 token, 8 hours; logout, password, role and activation changes end all sessions | `security.py`, `api/main.py` |
| Roles | `viewer` < `analyst` < `admin`; no self-registration | `api/main.py` |
| Tenancy | every API query filters by `org_id`; another organisation's ids return 404 | `api/main.py` |
| Restricted documents | filtered before retrieval, in listings, passages, downloads, conflict checks and stored answers | `documents/access.py` |

Within one organisation, any signed-in user can open any stored answer, unless it quotes a document that user
may not read.

## SQL safety

![Text-to-SQL](diagrams/rendered/query_execution.svg)

Source: [`query_execution.mmd`](diagrams/query_execution.mmd). Two independent barriers:

1. **Parser** (`sql/validator.py`): at most 4,000 characters; exactly one `SELECT` or `UNION`; no write,
   session or transaction constructs; no recursive CTE; allow-listed functions; only the analytics views; row
   limit capped at 200.
2. **Database** (`db.py`): a per-organisation read-only role over filtered views, with a statement timeout.

Why both: a generated query is untrusted input. The parser rejects what should not be asked, and the role
limits what can happen if the parser is wrong.

## Untrusted documents

Uploads are drafts until an administrator approves them. Approval state is never read from file content.
Passages matching injection patterns are excluded from evidence and rule extraction. The pattern list is short
and easy to evade, so it is one layer, not the defence.

## Evidence verification and abstention

![Evidence verification](diagrams/rendered/evidence_verification.svg)

Source: [`evidence_verification.mmd`](diagrams/evidence_verification.mmd). Code:
[`agents/report.py`](../backend/credpilot/agents/report.py).

| Claim kind | Checked before release |
|---|---|
| document, policy | the quote is in the cited chunk, same organisation, version approved, policy covers the date |
| calculation, observation | the metric is recalculated and must match |
| policy finding | the stated status must not contradict the numbers |
| data (SQL rows) | a citation must exist; the rows are **not** queried a second time |
| conflict, limitation | not verified |

Verification shows that a quote exists and a number reproduces. It does **not** show that a quoted sentence
answers the question.

The system abstains when a refusal rule matches (approve or move money, forecasts, prompt probing), the
company is unknown or not the caller's, SQL cannot answer, no passage clears the relevance floor, or no
supported claim remains. Evidence quality is `sufficient`, `partial` or `insufficient`, with reasons. It is a
rule-based category, **not a probability or a model confidence score**.

## Conflicting sources

Conflicts are **reported, not resolved**: a document figure differing from the system of record by more than
0.5%, missing years, restatements, unbalanced sheets, mixed units, guideline against policy, overlapping
versions and unapproved drafts. Where a result needs one value, the rule is fixed: calculations use the system
of record, and the lending policy takes precedence over a guideline.

## Human review

![Human review](diagrams/rendered/human_review.svg)

Source: [`human_review.mmd`](diagrams/human_review.mmd).

Review happens only when the asker sets `human_review` and the result is adverse or uncertain. The reviewer
sees the draft, the overall status, whether there are high-severity conflicts, and the full evidence. Two
limits to know:

- `accept`, `reject` and `escalate` all **only append a note**. A rejected draft still ends as `answered`.
- Nothing stops the person who asked from reviewing, if they are an analyst or administrator.

A separate control sits at ingestion: a document has no effect until an administrator approves it.

## Failure handling

| Failure | Behaviour |
|---|---|
| Model key or model rejected, payment required, free tier unavailable | HTTP 503; rules are not substituted |
| Model quota, timeout, server or invalid output | per step, see [model calls](AGENT_WORKFLOW.md#model-calls); result labelled degraded |
| Model summary contains a new number | one rewrite, then dropped. Only numbers are checked, not meaning |
| A workflow step raises | recorded and shown as a limitation |
| Database connection error | up to 3 attempts |
| Unhandled API error | generic 500 with a request id |

## Secrets and data sent to providers

Keys are read server-side from the environment or `.env` and never sent to the browser. `.env`, `var/`, key
files and benchmark checkpoints are git-ignored; `python scripts/check_secrets.py` scans tracked files and the
built frontend. In live mode the provider receives the question, the organisation's company names, the
analytics schema and the verified statements. Use only synthetic or public data with free tiers.
