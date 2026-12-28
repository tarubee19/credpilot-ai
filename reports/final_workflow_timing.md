# End-to-end analysis time

## Result: **time saved is NOT MEASURED — do not use in the CV**
A percentage of time saved needs a *manual baseline*: a person doing the same tasks (find the documents, pull the figures,
calculate, compare with policy, check citations, write up) with a clock. No such timing exists, and I will not estimate one
and present it as measured. What was measured is the automated side only.

## Automated time (measured, re-run 2026-12-28)
`evaluation/timing.py --repeats 3`: 59 dev-split tasks across six categories, 3 repeats (177 runs), one warm-up
discarded. Rule mode (no model), one local Windows laptop, one user, small synthetic corpus, complete workflow including
database queries, retrieval, calculation, policy evaluation, verification and report text. Commit `67f30bd-dirty` (the working tree
was the same code as the committed tree plus this phase's documentation).

| Overall | mean | median | p90 | p95 |
|---|---|---|---|---|
| seconds per analysis | 0.076 | 0.071 | 0.102 | 0.109 |

| Category | runs | mean s | median s | p90 s |
|---|---|---|---|---|
| conflict | 27 | 0.1 | 0.101 | 0.11 |
| hybrid | 30 | 0.094 | 0.092 | 0.11 |
| numerical | 30 | 0.068 | 0.067 | 0.076 |
| rag | 30 | 0.054 | 0.052 | 0.061 |
| sql | 30 | 0.063 | 0.061 | 0.071 |
| temporal | 30 | 0.08 | 0.078 | 0.092 |

**Correction:** the first timing run of this experiment (commit `8e622c5`) gave median 0.824 s and p90 1.254 s. Two later runs gave median
0.068 s and 0.071 s. On the same afternoon the whole local test pipeline also ran about six times faster than the first time (the unit
tests took 86 s, then 15 s), which points to the machine being busy during the first run, but that is an inference, not a measurement.
The latest run is used as the reference; the older raw file is in Git history. This does not change the conclusion below.

With Gemini, request latency adds roughly 1 to 6 s per model call (p50 1.2 s, p95 6.1 s measured); the workflow makes up to
three calls. Human review time was not measured (the review step is a pause, not a timed task). Failed runs and retries: none
occurred in rule mode; with a model, 503 responses occurred (see `final_llm_benchmark.md`).

## How to finish this measurement
`evaluation/results/manual_baseline_template.csv` lists the 59 tasks with columns for task type, difficulty, input, participant, start and end times, active and waiting time, each manual step, total, correctness and corrections; the full protocol is `evaluation/results/MANUAL_BASELINE_PROTOCOL.md`. Someone who does this work
fills in minutes per step. Then: time saved % = (baseline − automated) / baseline × 100, using the median per task, reported with
the number of tasks and who timed them. Without real analysts' timings this stays a *prototype benchmark*, not startup productivity.

Raw data: `evaluation/results/workflow_timing_raw.csv`, `workflow_timing.json`. Reproduce: `python evaluation/timing.py --repeats 3`.
