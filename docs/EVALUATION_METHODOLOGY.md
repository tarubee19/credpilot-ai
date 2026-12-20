# CredPilot AI: evaluation methodology

Measured results and history are in [EVALUATION.md](../EVALUATION.md); the state of the live run is in the
[interim status report](../reports/INTERIM_PROJECT_STATUS.md).

## Objectives

1. Correctness of each capability on cases with independently computed answers.
2. Behaviour on wording the developer did not tune against.
3. Comparison of rule-based mode with a real model.
4. Abstention, safety and resource use.

## Datasets

| Benchmark | Size | Origin and ground truth | Evaluated |
|---|---|---|---|
| Original (`evaluation/benchmark/`) | 500: 350 dev, 150 held-out | generated; separate arithmetic and policy logic | rules only; held-out wording has been seen |
| Independent v1.0 (`evaluation/independent/`) | 489: 193 dev, 103 validation, 193 test | second fictional world, hand-written templates, separate ground-truth code | rules: all splits. Gemini: dev and test |
| [FinQA](https://github.com/czyssrs/FinQA) dev | 883 questions | external, MIT | retrieval only, no model |
| [ConvFinQA](https://github.com/czyssrs/ConvFinQA) dev | 421 dialogues; sample of 25 (85 calls) | external, MIT | Gemini |
| [Spider 1.0](https://yale-lily.github.io/spider) dev | 1,034 questions; sample of 50 | external, CC BY-SA 4.0 data | Gemini on the sample; all gold queries execute, which tests the adapter only |
| OCR collection (`evaluation/ocr/`) | 11 generated PDFs | constants | measured |
| End-to-end scenarios (`evaluation/e2e/`) | 15 | written expectations | passed in rule mode |

[SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) data can be loaded
into the application but is not part of a scored benchmark. Licences: [DATASETS.md](../DATASETS.md).
Spider 2.0 is not used.

## Independent benchmark design

| Category | Dev | Validation | Test |
|---|---|---|---|
| Text-to-SQL | 51 | 27 | 51 |
| Document retrieval and answers | 39 | 22 | 39 |
| Numerical | 26 | 14 | 26 |
| Hybrid (policy compliance) | 24 | 12 | 24 |
| Temporal policy | 22 | 11 | 22 |
| Conflicts | 9 | 6 | 9 |
| Abstention | 22 | 11 | 22 |

World seed 90210 (26 companies with their own policies, dates and documents), sampling seed 7712. No language
model wrote questions or answers. Splits use different wordings. File hashes are checked against a manifest
before every run, and `build.py --check` rebuilds and re-verifies.

Ground truth: SQL rows computed in Python and cross-checked with a separate query; document quotes located in
the named version after ingestion; figures, statuses and versions from `truth.py`, which imports none of the
application's calculation, policy or temporal code.

### Disclosures

- **The test split is not blind.** The same developer wrote the application and the templates. Protection is
  procedural: per-case test results are never written, and nothing is tuned on them.
- **No case has been reviewed by a person.** All 489 are machine verified only. A queue of 109 cases
  (5 disputed judgements, 104 spot checks) awaits review in `evaluation/independent/review_queue.csv`.
- Documents are short and clean; scores say nothing about real filings or real credit accuracy.
- Rule-based fixes made after the first run used dev and validation failures; test totals were observed
  twice afterwards.

## Metrics

| Category | Metric | Definition |
|---|---|---|
| SQL | execution accuracy | returned rows equal expected rows (column shape matters) |
| | answered | query ran |
| RAG | Recall@5, MRR, Precision@5 | passage from the right document version containing the quote; one relevant passage, so 0.2 is the usual precision ceiling |
| | answer correct, citation completeness | a cited quote contains the expected text |
| | citation precision | share of cited quotes that contain it |
| | claims passing verification | share surviving the verifier |
| Numerical | accuracy | calculated value equals expected, or correctly unavailable |
| Hybrid | decision exact, rule accuracy | per-rule statuses match |
| Temporal | accuracy | right version and threshold, quoted in the answer; or correct abstention |
| Conflict | detection, all detected | expected conflict types reported |
| Abstention | recall | refused when it should |
| All | false abstention, latency p50/p95, tokens | |

A retrieval hit is never counted as a correct answer. Not measured: faithfulness of model text, a separate
routing score (only the intents chosen are recorded), and schema linking outside the original benchmark.
FinQA: recall and MRR over page sentences and table rows. ConvFinQA: per-turn numeric accuracy, with the
model writing arithmetic and Python computing it. Spider: result-set equality on read-only SQLite, which is
not the official exact-match score and does not exercise CredPilot's PostgreSQL permissions. Scores from
different benchmarks are never combined.

## Live-model protocol

| Safeguard | Implementation (`evaluation/pacing.py`, `live_run.py`) |
|---|---|
| Free tier only | runner refuses without an explicit confirmation flag; 402, billing or free-tier errors stop the run |
| Hard cap 775 requests | shared ledger, counted before sending; includes canary, failures and retries |
| 500 per quota day | counted by Pacific date; the driver sleeps until reset |
| Under 10 requests a minute | 6.5 s minimum spacing |
| No hidden retries | `CREDPILOT_LLM_MAX_ATTEMPTS=1` required |
| Rate limit | stop, no retry |
| Outage | stop after 5 consecutive failures |
| No repeats | responses cached by hash of model, prompt and schema; bad or invalid answers are not re-asked |
| Data | synthetic and public only |

Run order: canary, dev, test (once), ConvFinQA, Spider. No prompt is tuned between dev and test. The test stage
was interrupted by the daily quota and continued the next day: successful responses were replayed and only the
failed or unsent requests were sent.

### Failed requests and fallbacks

A failed call is counted against the cap and recorded. The affected case is still scored, on what the system
actually returned: rule classification, an unanswered SQL question, or a report without summary. Each report
gives `cases_with_a_failed_model_call` and `passed_without_model_failure`, so passes that involved a fallback
are not credited to the model. Cases cut off by a stop are not scored and the file is named `_partial`.

Case order interleaves categories so that a partial run still samples each. Reported case latency excludes
pacing delays. Token counts come from the provider's usage metadata; cost is not reported by the API.

## Reproducibility

```bash
python evaluation/independent/build.py --check
python evaluation/independent/run.py --split dev --label mine     # rules unless a provider is configured
python evaluation/run_eval.py
```

Model output is not guaranteed to be deterministic; cached responses make a resumed run repeatable, but the
cache (`evaluation/cache/`) is not committed. Raw result files record commit, prompt version and benchmark
hash.
