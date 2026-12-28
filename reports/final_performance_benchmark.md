# Performance benchmark

Bounded, local, single-user measurements on the development laptop, rule mode (no model requests), synthetic data. **Not a production or
scalability claim**: there was no concurrent load test.

## End-to-end analysis time (automated)
`python evaluation/timing.py --repeats 3`: 59 development tasks from six categories, 3 repeats each (177 runs) after one discarded warm-up.
Raw: `evaluation/results/workflow_timing_raw.csv`, summary `workflow_timing.json` (commit `67f30bd-dirty`, 2026-12-28T04:06:48+00:00).

| Category | Runs | Mean s | Median s | p90 s |
|---|---|---|---|---|
| conflict | 27 | 0.1 | 0.101 | 0.11 |
| hybrid | 30 | 0.094 | 0.092 | 0.11 |
| numerical | 30 | 0.068 | 0.067 | 0.076 |
| rag | 30 | 0.054 | 0.052 | 0.061 |
| sql | 30 | 0.063 | 0.061 | 0.071 |
| temporal | 30 | 0.08 | 0.078 | 0.092 |
| **All** | 177 | 0.076 | 0.071 | 0.102 |

p95 0.109 s, max 0.159 s. Error rate: 0 of 177 runs ended in neither "answered" nor "abstained".
Throughput: the 177 runs took 13.5 s in sequence, about 13 analyses per second for one warm process; this is not a concurrent-user figure.
Peak resident memory of the benchmark process: 209.3 MB (sampled every 50 ms; with the default hash embeddings and lexical reranker, so no neural model is loaded).

**An earlier timing run (committed in `8e622c5`) reported a median of 0.824 s and p90 1.254 s for the same tasks.** Two runs in this phase gave
medians of 0.068 s and 0.071 s. The cause of the roughly 11-fold difference was not established (competing load is the likely explanation: the local test
suites also ran about six times faster later, 86 s against 15 s for the unit tests; this is an inference). The new numbers replace the old as the reference, and both raw files are kept in Git history.

## Component latencies from the benchmark result files
| Component | Mode | p50 | p95 | Source |
|---|---|---|---|---|
| Text-to-SQL answer, held-out 51 | rules | 6 ms | 110 ms | `sqlfix_test.json` |
| Text-to-SQL answer, held-out 51 | Gemini `gemini-3.5-flash-lite` | 1,026 ms | 2,409 ms | `gemini_test.json` |
| Document question, held-out 39 (retrieval + workflow) | rules | 620 ms | 1,479 ms | `final_rules_test.json` (earlier run, not repeated in this phase) |
| OCR, one scanned page | RapidOCR | 0.7 to 2.7 s per scanned page (9 pages, one 2-page file took 1.6 s) | longest 2.69 s | `evaluation/ocr/results.json` |

Live-model reliability in the Gemini run: 731 requests, 690 succeeded, 41 failed (40 HTTP 503 and 1 HTTP 429); the benchmark's retry and
degraded-mode handling is covered by e2e scenario 14.

## Not measured
Database query time and retrieval time as separate numbers (only inside the workflow time), concurrent users or requests per second, behaviour
under sustained load, memory of the API server with several users, and frontend rendering time. The shortest route: run the API under a
load tool (for example `locust`, installed in `.tools/`) against `credpilot serve` with 5 to 20 simulated users for a fixed 5 minutes.
