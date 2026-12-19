# Agent workflow (LangGraph)

The workflow is defined in [`backend/credpilot/agents/graph.py`](../backend/credpilot/agents/graph.py). It is
a **fixed graph of Python functions**, not a team of autonomous agents: no model chooses which node runs next
or which tool to call. Three nodes can call a model; the other ten never do.

![Agent workflow](diagrams/rendered/agent_workflow.svg)

Source: [`agent_workflow.mmd`](diagrams/agent_workflow.mmd). Purple nodes can call a model.

## State

`graph.State` is a `TypedDict` holding only JSON-serialisable values, so it can be checkpointed in PostgreSQL
and resumed. Nodes return partial updates. Three lists accumulate across nodes: `trace`, `errors` and
`llm_calls`.

| Group | Keys |
|---|---|
| Input | `question`, `org_id`, `hidden_documents`, `today`, `requested_company_id`, `requested_as_of`, `human_review` |
| Understanding | `intent`, `plan`, `companies`, `company`, `fiscal_year`, `as_of`, `abstain_reason`, `metrics` |
| Gathered | `resolved`, `history`, `statements`, `sql`, `evidence`, `excluded` |
| Analysis | `calculations`, `evaluation`, `conflicts` |
| Output | `claims`, `citations`, `rejected_claims`, `verification`, `evidence_quality`, `narrative`, `llm`, `answer`, `status`, `review` |

`org_id` and `hidden_documents` are computed from the signed-in user before the graph starts
([`agents/service.py`](../backend/credpilot/agents/service.py)). Nothing in the question can change them.

## Routing

`understand` chooses an intent, and the intent fixes the plan (`understand.PLANS`):

| Intent | Plan | Typical question |
|---|---|---|
| `assessment`, `compliance` | financial_data, retrieval, calculation, policy, conflicts | "Does ABC Ltd comply with our lending policy?" |
| `calculation` | financial_data, calculation, conflicts | "What is ABC Ltd's interest coverage?" |
| `data_query` | sql | "Which companies have a current ratio below 1.2?" |
| `policy_question`, `policy_change` | temporal, retrieval | "What changed in the lending thresholds?" |
| `document_question` | retrieval | "When does the ABC Ltd facility mature?" |
| `unsupported` | nothing | "Will revenue grow next year?" |

The only conditional edge follows `temporal`: to `financial_data`, to `retrieval`, to both (they run in the
same step and join at `calculate`), or straight to `synthesize` when nothing is to be gathered. A node whose
capability is not in the plan returns without doing anything.

## Nodes

Each graph node is shown with the name it records in the trace.

| Node (trace name) | Reads | Writes | Responsibility |
|---|---|---|---|
| `understand` (`query_understanding`) | question, company names | intent, companies, dates, plan, metrics | Refusal rules run first. Then a model classifies, or the regex classifier does. Model output is checked against known companies and the question's own words |
| `permission` (`permission_and_context`) | requested company | company, abstain_reason | The company must belong to the caller's organisation. Assessment-type questions need exactly one company |
| `plan` (`planner_router`) | plan | plan | Records the plan in the trace. It does not decide anything |
| `temporal` (`temporal_validation`) | as_of | resolved, history | Which approved policy, amendments and guidance applied on the date; for change questions, each historical state |
| `financial_data` | company or question | statements, sql, llm_calls | Data questions go to Text-to-SQL; otherwise statements are loaded and a fixed query produces the display table |
| `retrieval` | question, filters | evidence, excluded | Hybrid search. Passages flagged as injected instructions are listed as excluded |
| `calculate` (`financial_calculation`) | current statements | calculations | 14 metrics in `Decimal` |
| `policy` (`policy_evaluation`) | statements, resolved | evaluation | Compares each metric with the rule for the company's industry |
| `conflicts` (`conflict_detection`) | statements, documents, resolved | conflicts | Figure mismatches, gaps, restatements, threshold and version conflicts |
| `synthesize` (`answer_synthesis`) | everything gathered | claims, citations | Builds the answer as discrete claims in code |
| `verify` (`evidence_verification`) | claims, citations | claims, rejected_claims, verification | Re-checks each claim and drops failures |
| `quality` (`quality_control`) | claims, conflicts, errors | evidence_quality, narrative, answer, status | Rates the evidence, optionally asks a model for a summary, renders the report |
| `human_review` | evaluation, conflicts | review, answer | Interrupts when review was requested and the result is adverse or uncertain |

### Retrieval differs by intent

- **Assessment and compliance:** a fixed query about the company's commentary, limited to annual reports,
  memos and loan agreements, top 6. The relevance floor and the as-of date filter are **not** applied here;
  the passages are supporting commentary, and policy rules come from `temporal`.
- **Other document and policy questions:** the user's question, with the as-of filter (except for policy
  changes) and the relevance floor.

## Model calls

| Node | Call | If the call fails transiently |
|---|---|---|
| `understand` | intent, companies, year, date | the regex classifier is used |
| `financial_data` | SQL for data questions | **no fallback**: the answer says the model is unavailable |
| `quality` | summary of verified claims | the summary is omitted |

In each case the result is labelled `degraded`. A configuration error (bad key, unknown model, payment
required) is never absorbed: it fails the request with HTTP 503.

## Error handling

Every node except `human_review` is wrapped by `graph.node()`, which times it and writes a trace entry.

| Exception | Behaviour |
|---|---|
| LangGraph interrupt | propagates, which is how review pauses |
| Database `OperationalError` | retried, up to 3 attempts in total |
| `LLMConfigError` | propagates to the API |
| Anything else | added to `errors`; the run continues and the report states that output is missing |

## Interrupt and resume

Checkpoints are written by `PostgresSaver` under `thread_id = workflow_id`. `service.resume()` continues the
thread with `{action, note, reviewer_id}`. See the [human review flow](SECURITY_AND_RELIABILITY.md#human-review).
The graph result is also saved to `workflows`, and each trace entry to `agent_tasks`.
