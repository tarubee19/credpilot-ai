# Evaluation

> 19 December 2026: a live Gemini run is in progress, so statements below that no model benchmark has run are
> out of date. See [reports/INTERIM_PROJECT_STATUS.md](reports/INTERIM_PROJECT_STATUS.md).

All numbers below were measured on 2026-12-19 on one Windows laptop. Raw files are in
`evaluation/results/`. **No language model was used.**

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
- Tokens and cost: zero, because no model was called. Unmeasured with a real provider.

## Not measured

Real-LLM accuracy, narrative quality, concurrent load, large corpora, scanned documents, Spider, Spider 2.0,
ConvFinQA, FinQA answer accuracy.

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

## Public benchmark adapters (no model results yet)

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
was run. Schema linking is reported only by the original benchmark (73% held-out, 100% dev), and routing is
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

## Model-backed evaluation: not run

The model was confirmed available through metadata calls; **no benchmark request was sent**, because whether
the account can be charged cannot be read with an API key. To run it after checking that no billing account is
linked to the project (Google AI Studio), in Git Bash:

```bash
export CREDPILOT_FREE_TIER_CONFIRMED=1 CREDPILOT_LLM_PROVIDER=gemini CREDPILOT_LLM_MAX_ATTEMPTS=1
python evaluation/independent/run.py --split dev --label gemini     # about 320 requests (estimate)
python evaluation/independent/run.py --split test --label gemini    # about 320, run once
python evaluation/public/convfinqa.py --limit 25 --pause 4.5        # 85
python evaluation/public/spider.py --limit 50 --pause 4.5           # 50
```

Requests are spaced 4.5 s apart and saved in `evaluation/cache/`. A rate-limit response stops the run and
writes a `_partial` result. All runners share a hard cap of 775 requests
(`evaluation/cache/requests.json`); running the same command later continues without repeating completed calls. This
was tested against a local fake endpoint, not Google. Daily free limits are not published reliably, so the run
may take more than one day. Do not change prompts after looking at test results.

