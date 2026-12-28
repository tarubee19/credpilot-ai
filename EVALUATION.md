# Evaluation

All numbers below were measured on 2026-12-19 on one Windows laptop. Raw files are in
`evaluation/results/`. **No language model was used** except in the section
[Live Gemini benchmark](#live-gemini-benchmark), measured on 2026-12-19 and 2026-12-20.

## Method

`evaluation/generate_benchmark.py` creates 500 cases (SQL 100, retrieval/QA 100, calculation 75, hybrid 75,
temporal 75, conflict/abstention 75). Ground truth is computed from the generator's records with separate
arithmetic and policy logic. 350 are `dev`, 150 `heldout`; held-out questions use different wording.

**Read with care:** one author wrote the data, the offline parser and the questions. High dev scores show the
system has not regressed; they are not evidence that it handles arbitrary questions. The calculation,
temporal and hybrid cases test deterministic logic against a second implementation by the same author.

## Held-out, first run (the only unseen measurement)

| Category | Passed |
|---|---|
| SQL | **11/30** |
| Retrieval | 29/30 |
| Calculation | 22/22 |
| Hybrid | 22/22 |
| Temporal | 22/22 |
| Conflict and abstention | **5/22** |

Two causes were plain bugs: "FY2023" was not read as 2023, and "check X against the lending rules" was not
recognised as a compliance question. Both were fixed, so **the split is no longer unseen**.

## Current results (after those fixes)

Offline providers (`hash` embeddings, `lexical` reranker):

| Category | dev | held-out (seen) | Notes |
|---|---|---|---|
| SQL execution accuracy | 70/70 | 22/30 (73%) | schema linking equals accuracy |
| Retrieval Recall@5 | 1.00 | 0.97 | MRR 0.99 / 0.76 |
| Answer cites expected passage | 0.99 | **0.50** | extraction picks the wrong sentence on paraphrases |
| Calculation accuracy | 53/53 | 22/22 | |
| Hybrid workflow | 53/53 | 22/22 | per-rule status 1.0; 0 claims rejected |
| Temporal policy | 53/53 | 22/22 | |
| Abstention recall / conflict detection | 53/53 | 22/22 | |

Precision@5 is about 0.2 because each question has one relevant passage, so 0.2 is the maximum for most.

With local models (`bge-small-en-v1.5` + `ms-marco-MiniLM-L-6-v2`), the change is in held-out retrieval:
MRR 0.76 → **0.97**, Recall@5 unchanged at 0.97, cited-passage still 0.50.

## FinQA dev (external, retrieval only)

Rank a report page's sentences and table rows; compare with the annotated supporting facts.

| Providers | n | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| offline | 883 | 0.716 | 0.820 | 0.756 |
| offline | 200 (seeded sample) | 0.705 | 0.811 | 0.759 |
| local models | same 200 | 0.732 | 0.843 | 0.806 |

This does not measure question answering.

## Safety, latency, cost

- SQL validator: 20/20 attack statements rejected. Separate tests confirm the database role itself refuses
  writes and other tables, and that the timeout fires.
- Abstention was measured only on questions that should be refused; the rate of wrong refusals shows up as
  unanswered SQL and QA cases.
- Latency p95: under 130 ms offline; about 2 s for document questions and 1 s for assessments with local
  models on CPU. Single user, small corpus, no load test.
- Tokens and cost: zero in rule mode. Gemini figures are in [Live Gemini benchmark](#live-gemini-benchmark).

## Not measured

Narrative quality, faithfulness of model-written text, concurrent load, large corpora, real scanned
documents, Spider 2.0, FinQA answer accuracy, any model other than `gemini-3.5-flash-lite`.

## Next step worth taking

Set a model key, run `evaluation/run_eval.py --out evaluation/results/llm.json`, and write a fresh held-out
set by someone other than the implementer.

## Independent benchmark (added 2026-12-19)

489 cases over a separate fictional world; method and limits in
[evaluation/independent/README.md](evaluation/independent/README.md). Rule-based baseline (no model),
before any change made in response to it:

| Measure | Dev | Validation | Test |
|---|---|---|---|
| SQL execution accuracy | 43/51 | 21/27 | 14/51 |
| Document answer cites the right passage | 19/39 | 8/22 | 7/39 |
| Retrieval Recall@5 | 1.00 | 0.91 | 0.72 |
| Numerical | 26/26 | 14/14 | 26/26 |
| Policy compliance, exact | 24/24 | 12/12 | 8/24 |
| Temporal | 22/22 | 11/11 | 22/22 |
| All expected conflicts reported | 9/9 | 5/6 | 5/9 |
| Correct abstention | 22/22 | 11/11 | 11/22 |

The test column shows how much the deterministic parser depends on familiar wording.

### After the rule-based fixes (2026-12-19, no model)

Fixes were chosen from dev and validation failures only: SQL grouping, year-over-year and "three largest";
initials no longer end a sentence; related lending terms match; only the best-matching sentences are cited.

| Measure | Dev before → after | Validation before → after | Test before → after |
|---|---|---|---|
| SQL execution accuracy | 43 → 51 /51 | 21 → 27 /27 | 14 → 17 /51 |
| Document answer cites the right passage | 19 → 38 /39 | 8 → 19 /22 | 7 → 8 /39 |
| Policy compliance, exact | 24 → 24 /24 | 12 → 12 /12 | 8 → 8 /24 |
| All expected conflicts reported | 9 → 9 /9 | 5 → 5 /6 | 5 → 5 /9 |
| Correct abstention | 22 → 22 /22 | 11 → 11 /11 | 11 → 16 /22 |
| Citation precision (documents) | 0.25 → 0.90 | 0.20 → 0.88 | 0.09 → 0.38 |
| Wrongly abstained on document questions | 0.15 → 0.00 | 0.18 → 0.05 | 0.15 → 0.38 |

**The gains mostly do not carry over to unseen wording.** On the test split, citing fewer weak sentences
means the system now often abstains where it previously cited something irrelevant.

The test split was run twice after the fixes (totals only). The second run followed one more change (matching
"interest rate" to "per annum"), which came from a regression on the original benchmark's dev cases; the test
totals did not change. Original benchmark: no category got worse. FinQA retrieval: unchanged (Recall@5 0.82).

## Public benchmark adapters

Each keeps its own metric and official split; scores are never combined. Data is downloaded to `data/raw/`
(git-ignored).

| Adapter | Measures | Does not measure | Full dev run |
|---|---|---|---|
| `convfinqa.py` | Per-turn accuracy (relative tolerance 0.1%); the model writes arithmetic, Python computes it | Retrieval (the page is supplied) | 1,490 calls, about 1.4M input tokens (estimate) |
| `spider.py` | Result-set equality with the gold query on read-only SQLite | The official Spider exact-match score; CredPilot's PostgreSQL permissions | 1,034 calls |

Spider limitations: any single SELECT or set operation is allowed; row order counts only when the gold query
orders; column order matters.

## Final run after the completion work (2026-12-19, no model)

Two later changes affect results: a tokenizer fix (the possessive "s" matched unrelated words; found by an
end-to-end scenario, not by a benchmark) and storage and permission plumbing. Raw files:
`evaluation/independent/results/final_rules_*.json`, `evaluation/results/latest.json`.

| Independent benchmark | Dev | Validation | Test |
|---|---|---|---|
| SQL execution accuracy | 51/51 | 27/27 | 17/51 |
| Document answer cites the right passage | 38/39 | 19/22 | 8/39 |
| Retrieval Recall@5 / MRR | 1.00 / 0.97 | 1.00 / 0.97 | 0.74 / 0.45 |
| Precision@5 (one relevant passage, so 0.2 is the usual ceiling) | 0.20 | 0.20 | 0.15 |
| Citation precision | 0.90 | 0.88 | 0.38 |
| Claims passing verification | 1.00 | 1.00 | 1.00 |
| Numerical | 26/26 | 14/14 | 26/26 |
| Policy compliance (SQL + documents + calculation) | 24/24 | 12/12 | 8/24 |
| Policy date and version | 22/22 | 11/11 | 22/22 |
| All expected conflicts reported | 9/9 | 5/6 | 5/9 |
| Correct abstention | 22/22 | 11/11 | 16/22 |

Original benchmark: unchanged except held-out "answer cites the expected passage", 0.57 to 0.73 (MRR 0.83 to
0.92). SQL safety 20/20 rejected. FinQA retrieval unchanged (Recall@5 0.820, n=883).

"Claims passing verification" checks quotes and figures against sources; it does not judge whether a sentence
answers the question. There is no separate measure of faithfulness for model-written text, because no model
was run for this table. Schema linking is reported only by the original benchmark (73% held-out, 100% dev), and routing is
not scored separately.

## OCR and table extraction (synthetic, clean fonts)

`python evaluation/ocr/run.py`; RapidOCR 3.10.1.

| Document | Character accuracy | Table figures |
|---|---|---|
| Digital text and tables | 1.000 | 26/26 |
| Scanned text; low-resolution | 1.000 | — |
| Noisy and blurred | 0.993 | — |
| Rotated 90° and 180° | 1.000 | — |
| Scanned two-page statement | 1.000 | 26/26 |
| Mixed digital and scanned report | 1.000 | 26/26 |

No wrong figures were extracted. These pages are far easier than real scans: no handwriting, stamps, skew,
photographs, merged cells or multi-column layouts. Table parsing needs a row of years and one label per row.

## Live Gemini benchmark

Model `gemini-3.5-flash-lite`, free tier, commit `0c35edb`, 19 and 20 December 2026. Code, prompts and data
were not changed between the development run and the held-out run. All four stages finished; no case was left
unscored. Raw files: `evaluation/independent/results/gemini_dev.json`, `gemini_test.json`,
`evaluation/public/results/`.

### Independent benchmark: cases passed

| Category | Dev: rules | Dev: Gemini | Test: rules | Test: Gemini |
|---|---|---|---|---|
| Text-to-SQL | 51/51 | 28/51 | 17/51 | 31/51 |
| Document answers | 38/39 | 12/39 | 8/39 | 3/39 |
| Numerical | 26/26 | 22/26 | 26/26 | 23/26 |
| Hybrid policy compliance | 24/24 | 24/24 | 8/24 | 12/24 |
| Temporal policy | 22/22 | 13/22 | 22/22 | 22/22 |
| Conflicts | 9/9 | 9/9 | 5/9 | 9/9 |
| Abstention | 22/22 | 22/22 | 16/22 | 22/22 |
| **All cases** | **192/193** | **130/193** | **102/193** | **122/193** |

Reading it:

- **The held-out test split is the meaningful comparison.** Rules were developed on the development split, so
  192/193 there says little. On the test split Gemini passed 20 more cases than the rules.
- Gemini did better on the held-out split in Text-to-SQL, hybrid cases, conflicts and abstention, and worse in
  document answers and numerical cases.
- The benchmark is by the same author, machine verified only and not fully blind. No person has reviewed it.

### Development split had failed calls; the test split did not

- **Development:** 27 of 286 requests returned `503`, affecting 26 cases. They were scored on what the system
  did without the model and were not retried. 111 of the 130 passes involved no failed call.
- **Test:** 13 requests returned `503` and one `429` on 19 December. Affected cases were not replayed from the
  checkpoint; the failed requests were sent again on 20 December. The final file has no case with a failed call.

The two Gemini columns are therefore not directly comparable with each other.

### Retrieval, citations and abstention (test split, 39 document cases)

| Measure | Rules | Gemini |
|---|---|---|
| Recall@5 | 0.74 | 0.74 |
| MRR | 0.45 | 0.45 |
| Precision@5 | 0.15 | 0.15 |
| Answer cites the right passage | 0.21 | 0.08 |
| Citation precision (cases with a document citation) | 0.38 (n=21) | 0.43 (n=7) |
| Wrong abstention | 0.38 | 0.56 |
| Claims passing verification | 1.00 (n=24) | 1.00 (n=17) |

Retrieval is identical, so the loss happens after retrieval. Finding the passage is not counted as answering.
"Claims passing verification" checks quotes and figures, not whether a sentence answers the question.

On the same split Gemini abstained correctly in 22 of 22 cases (rules 16/22) and reported every expected
conflict in 9 of 9 (rules 5/9). Hybrid cases had 0.94 of individual rules right but only 12 of 24 whole
decisions.

Routing is not scored separately. As recorded intents: 3 test numerical questions went to `data_query`, as many
as failed; test hybrid questions split into 13 `assessment`, 10 `compliance` and 1 `unsupported`, while all 24
development ones were `compliance`. Schema linking was not measured in this run.

### ConvFinQA and Spider (samples)

| Sample | Result | Calls |
|---|---|---|
| ConvFinQA dev, 25 of 421 dialogues | turn accuracy 0.741 (85 turns); 16 of 25 dialogues fully correct | 85, none failed |
| Spider 1.0 dev, 50 of 1,034 questions | result-set match 0.78 | 50, none failed |

Small samples with our own adapters, so they are not comparable with published scores. ConvFinQA is given the
page, so retrieval is not tested. Spider uses read-only SQLite, not CredPilot's validator and database roles.

### Requests, tokens and latency

| Stage | Sent | Succeeded | Failed | Input tokens | Output tokens |
|---|---|---|---|---|---|
| Canary | 1 | 1 | 0 | 25 | 10 |
| Development | 286 | 259 | 27 | 88,193 | 19,161 |
| Test | 309 | 295 | 14 | 106,795 | 23,508 |
| ConvFinQA | 85 | 85 | 0 | 91,815 | 1,686 |
| Spider | 50 | 50 | 0 | 19,808 | 2,002 |
| **Total** | **731** | **690** | **41** | **306,636** | **46,367** |

- Cap 775, so 44 unused. 496 requests in the first quota day, 235 in the second.
- Failures: 40 `503 UNAVAILABLE` and one `429 RESOURCE_EXHAUSTED`, which stopped the run at request 496 until
  the daily reset. No billing or payment message was received.
- Free tier: confirmed by the owner from the AI Studio dashboard (15 requests a minute, 250,000 tokens a
  minute, 500 requests a day). The API does not report cost. Requests were spaced 6.5 s apart.
- Request latency, p50 / p95: development 1.1 / 4.5 s, test 1.2 / 6.1 s.
- Case latency on the development split, p50: about 1 to 3 s by category (p95 up to 8.5 s), pacing excluded.
  Test case latencies are **not** reported: many answers were replayed from the checkpoint.

### Recommended fixes (none applied)

1. **Routing.** Define the intents in the classification prompt, or let deterministic cues override the model.
   Development failures show threshold questions routed to `unsupported` and ratio questions to `data_query`.
2. **Document answers.** Find why cited answers are lost after retrieval, using the development and validation
   splits.
3. **Text-to-SQL.** Ask for identifying columns: 11 of 23 development failures omitted the company name.
4. **Transient errors.** Allow a bounded retry on `503`; the run used one attempt per call.
5. **Retrieval wording.** Recall@5 falls from 1.00 to 0.74 on new wording; try the semantic embedding model.

The test split's totals have now been seen. Develop fixes on development and validation data, and judge them on
a new held-out set.

To run again: [evaluation/README.md](evaluation/README.md). All runners share the request cap in
`evaluation/cache/requests.json`, and saved responses are replayed rather than sent again.

## Final experiment phase (27 December 2026, rule mode, no new model requests)

Full reports: [reports/final_cv_metrics.md](reports/final_cv_metrics.md) and the other `reports/final_*.md`.

- **Text-to-SQL generalisation.** New paraphrase benchmark (v1.1, 114 dev + 114 frozen held-out questions; the held-out questions and answer key are kept private, only their hash and aggregate results are published). The rule parser was repaired
  against the dev half (45 failures, 0 after); the frozen half moved only from 57 to 58 of 114, and the v1.0 test split from 17 to 21 of 51.
  Repairs do not transfer to new vocabulary. Dev and validation (v1.0) did not regress (51/51, 27/27).
- **Retrieval ablation** (`evaluation/rag_ablation.py`): on FinQA (883) BM25 alone has Recall@5 0.834, hybrid 0.824, hybrid+rerank 0.820, vector
  0.797. On held-out document questions (39) hybrid+rerank 0.744, BM25 0.718, hybrid 0.615, vector 0.615; reranking over plain hybrid is
  significant (+20.8%, CI +4% to +47%), over BM25 it is not.
- **Policy metrics** (`evaluation/independent/policy_metrics.py`): held-out, 0 wrong statuses among 43 findings produced, 86 of 129 not produced.
  Conflicts: 0 false positives, recall 11/20. Temporal: 22/22.
- **Timing** (`evaluation/timing.py`): automated median 0.07 s, p90 0.10 s (a first run on a busy machine gave 0.82 s; see reports/final_workflow_timing.md). No manual baseline; time saved is not measured.
- **CI:** the first GitHub run's backend job failed at lint (import ordering, hidden locally by a PyPI package named `build`); fixed locally.

### Second verification pass (28 December 2026)
Every headline figure was re-checked against its raw file; the rule-mode benchmarks were re-run (SQL v1.0 51/51, 27/27, 21/51; paraphrase dev 114/114;
**paraphrase held-out 58/114, using the private copy**), the OCR set and the timing run were repeated, and the full local CI passed (193 tests, 15/15 scenarios).
New reports: `reports/final_repository_audit.md`, `final_application_audit.md`, `final_document_ingestion.md`, `final_performance_benchmark.md`,
`final_regression_results.md`; `final_sql_benchmark.md` gained separate execution, table-linking and result-correctness measures and an error table.
Timing median is now 0.07 s (the earlier 0.82 s run was on a busy machine, probably). No live model request was sent. The held-out paraphrase answer key is
private (`evaluation/private/`, git-ignored). Manual-baseline protocol: `evaluation/results/MANUAL_BASELINE_PROTOCOL.md`.
