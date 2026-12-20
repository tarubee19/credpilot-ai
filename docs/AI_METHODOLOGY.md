# CredPilot AI: AI and ML methodology

## Summary: what is and is not a model

| Operation | Mechanism |
|---|---|
| Question classification | **LLM when configured**; regex classifier otherwise, or if the call fails |
| Refusing approvals, forecasts, prompt probing | rules, before any model call |
| Writing SQL | **LLM when configured**; rule-based parser only in rule mode |
| Validating and running SQL | SQLGlot and PostgreSQL |
| Embeddings and reranking | hashing and term scoring by default; optional local **ML models** |
| OCR | local **ML models** (PaddleOCR weights in RapidOCR) |
| Ratios | Python `Decimal` |
| Policy selection and compliance | database queries and Python |
| Conflict detection | regular expressions and arithmetic |
| Answer text | assembled by code from verified values and quoted sentences |
| Narrative summary | **LLM when configured**, optional, number-checked |

A rule-based result is not a model prediction and is never labelled as one. In rule mode every report ends
"Rule-based mode: no language model was used."

## Why a graph, not an autonomous agent

A credit question has a known set of steps, and several must never be skipped: permission, policy date,
verification. A fixed LangGraph graph makes that order testable and auditable, lets a run pause for a person
and resume from PostgreSQL, and keeps model calls to three named places. The model cannot choose tools, call
anything that writes, or decide compliance. The cost is less flexibility: a question that fits no intent is
not handled.

State (`agents/graph.State`) is JSON only. Nodes return partial updates; `trace`, `errors` and `llm_calls`
accumulate.

## Provider abstraction

`llm/provider.py` exposes one call: `structured(system, prompt, schema) -> (dict, Usage)`.

| Provider | Status |
|---|---|
| `mock` (default) | no model |
| `gemini` | live calls verified; benchmark finished ([results](../EVALUATION.md#live-gemini-benchmark)) |
| `anthropic`, `openai` | written; never run against the real service |

Gemini uses `generate_content` with `response_mime_type="application/json"`, a response JSON schema and at
most 8,192 output tokens. The reply is parsed and checked against the schema again in Python. A finish reason
other than `STOP`, invalid JSON or a schema mismatch is an error. Thinking tokens are counted as output.

LangChain is not used. LangGraph provides the workflow, and the call above is the only model interface.

## Where prompts are built

### 1. Query understanding (`agents/understand.py`)
System prompt: today's date, the organisation's company names, and the rule that only those names may be
returned and that `unsupported` is for forecasts, advice, money movement and off-topic questions. User
content: the question. Schema: `intent`, `companies`, `fiscal_year`, `as_of`, `refusal_reason`.

Guards on the reply: a company is accepted only if its first word appears in the question; a year or date only
if the question contains it or uses relative time words. The **intent is accepted as returned**.

### 2. Text-to-SQL (`sql/service.py`)
System prompt: write one PostgreSQL `SELECT` over the listed views, set `answerable` to false if the schema
cannot answer, never invent columns; followed by the live column catalogue and business notes. On failure the
error and the failed query are appended and the model retries.

### 3. Summary (`agents/graph.py`, `quality_control`)
Input: the question and the verified claim texts, as data. Instruction: at most 120 words, only facts and
numbers present, no recommendation. If the reply contains a number that is not in the claims it is asked once
to rewrite, then discarded. Skipped for data queries and insufficient evidence. The check covers numbers
only, **not meaning**.

## Retrieval and evidence selection

Hybrid ranking over filtered chunks ([design](TECHNICAL_DESIGN.md#embeddings-and-retrieval)). For a document
question the answer is the sentence or two with the highest term overlap after ignoring the company name; if
none overlaps, it abstains. No model writes document answers, so retrieval quality and sentence selection
determine correctness.

## Financial and temporal reasoning

Numbers are computed in `finance/calc.py`; the policy engine compares them with thresholds resolved for the
as-of date. A model can influence only *which* company, year and date are asked about, within the guards
above. Conflicting evidence is listed beside the result and lowers evidence quality.

## Citation verification and abstention

Every factual claim carries a citation that is re-checked before release
([Architecture §12](ARCHITECTURE.md#12-citations-and-provenance)). This checks that a quote exists and a
number reproduces. It does **not** check that a quoted sentence answers the question.

## Model errors and retries

| Kind | Examples | Effect |
|---|---|---|
| `LLMConfigError` | 401, 403, 404, 402, billing or free tier unavailable, missing SDK or key | request fails; no substitute |
| `quota` | 429 | treated as transient |
| `timeout`, `network`, `server` | 504, 503, connection errors | transient |
| `invalid_response` | bad JSON, schema mismatch, truncated | transient |

SDK retries: up to `CREDPILOT_LLM_MAX_ATTEMPTS` (default 3) on 429 and 5xx. Benchmarks force 1 so that every
request is counted.

Transient behaviour differs by step: classification falls back to rules; **SQL generation does not** and the
question goes unanswered; the summary is dropped. The result's `llm.mode` is then `degraded`.

## Observed behaviour with Gemini (development split)

From the development stage of the live run (193 cases). Held-out failures are not examined case by case:

- General threshold questions with no company ("What was the minimum quick ratio on 2025-01-01?") were often
  classified `unsupported`, so the system abstained (8 of 9 temporal failures).
- Some ratio and document lookups were classified `data_query`, so they went to SQL instead of the calculator
  or the documents.
- In 11 of 23 SQL failures the query selected the value without the company name column the benchmark's
  expected rows include.
- 27 of 286 requests failed with server errors.

A plausible cause of the routing errors is that the classification prompt names the intents without defining
them. This is **untested**. No prompt was changed; any change would be a new experiment needing a fresh
held-out set.

## Not done

No model was trained or fine-tuned. There is no free-form tool calling, conversation memory, or model-judged
evaluation.
