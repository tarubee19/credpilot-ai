# End-to-end analysis time

## Result: **time saved is NOT MEASURED — do not use in the CV**
A percentage of time saved needs a *manual baseline*: a person doing the same tasks (find the documents, pull the figures,
calculate, compare with policy, check citations, write up) with a clock. No such timing exists, and I will not estimate one
and present it as measured. What was measured is the automated side only.

## Automated time (measured)
`evaluation/timing.py --repeats 3`: 59 dev-split tasks across six categories, 3 repeats (177 runs), one warm-up
discarded. Rule mode (no model), one local Windows laptop, one user, small synthetic corpus, complete workflow including
database queries, retrieval, calculation, policy evaluation, verification and report text. Commit `65bdf95-dirty`.

| Overall | mean | median | p90 |
|---|---|---|---|
| seconds per analysis | 0.894 | 0.824 | 1.254 |

| Category | runs | mean s | median s | p90 s |
|---|---|---|---|---|
| conflict | 27 | 1.01 | 0.906 | 1.138 |
| hybrid | 30 | 0.999 | 0.944 | 1.385 |
| numerical | 30 | 0.906 | 0.838 | 1.403 |
| rag | 30 | 0.669 | 0.706 | 0.842 |
| sql | 30 | 0.779 | 0.699 | 1.176 |
| temporal | 30 | 1.013 | 0.964 | 1.314 |

With Gemini, request latency adds roughly 1 to 6 s per model call (p50 1.2 s, p95 6.1 s measured); the workflow makes up to
three calls. Human review time was not measured (the review step is a pause, not a timed task). Failed runs and retries: none
occurred in rule mode; with a model, 503 responses occurred (see `final_llm_benchmark.md`).

## How to finish this measurement
`evaluation/results/manual_baseline_template.csv` lists the 59 tasks with a column per manual step. Someone who does this work
fills in minutes per step. Then: time saved % = (baseline − automated) / baseline × 100, using the median per task, reported with
the number of tasks and who timed them. Without real analysts' timings this stays a *prototype benchmark*, not startup productivity.

Raw data: `evaluation/results/workflow_timing_raw.csv`, `workflow_timing.json`. Reproduce: `python evaluation/timing.py --repeats 3`.
