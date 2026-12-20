# CredPilot AI: interim project status

> **Superseded.** This is the snapshot from before the run finished and before the push. For the final
> results see [EVALUATION.md](../EVALUATION.md#live-gemini-benchmark).

As of **19 December 2026, 16:25 IST**. Branch `dev`, nothing pushed. Code under test: commit `8ae2ca3`.

## In one paragraph

The application works end to end locally and its tests pass. The first real-model benchmark is paused on a quota limit. The
development split is finished and Gemini scored **lower** than the rule-based baseline on it; the held-out
test split is partly run. Containers and CI have never run and nothing is deployed.

## Implemented

API with authentication, roles and tenant isolation; synthetic and SEC data; ingestion with OCR, approval and
versioning; hybrid retrieval with citations and abstention; Text-to-SQL with validator and read-only roles;
financial calculations; policy and temporal engine; conflict detection; LangGraph workflow with human review;
claim verification; React interface. Detail and inventory:
[implementation report](../docs/IMPLEMENTATION_REPORT.md).

## Tested

160 tests passed, 1 live test skipped; Ruff and mypy clean; 15/15 end-to-end scenarios and a browser smoke
test (both rule mode, before the latest commits).

## Live Gemini benchmark

Source: the checkpoint ledger, the driver log and the finished dev result file, read without touching the
running process.

| Item | Status |
|---|---|
| Model | `gemini-3.5-flash-lite`, free tier per the AI Studio dashboard (15 RPM, 250,000 TPM, 500 requests/day) |
| Canary | passed: 1 request, correct answer, 25 input / 10 output tokens, 1.2 s |
| Dev stage | **finished**, 193/193 cases |
| Test stage | **paused** partway (about 125 of 193 cases scored), stopped 16:22 IST |
| ConvFinQA, Spider | not started |
| Requests used | 496 of 775; 279 left |
| Rate-limit or billing responses | one `429 RESOURCE_EXHAUSTED` at 496 requests; no billing message |
| Failed requests | 40 `503 unavailable` (27 in dev, 13 in test) and the one 429 |

**Schedule:** one automatic resume after the quota reset, about 13:35 IST on 20 December. Completed requests
are replayed from the cache and are not sent again. It depends on the machine staying on. Partial test totals
are in `gemini_test_partial.json`; they are not final results and nothing is tuned on them.

### Dev split, interim

From `evaluation/independent/results/gemini_dev.json` (committed).

| Category | Rule-based | Gemini |
|---|---|---|
| SQL execution accuracy | 51/51 | 28/51 |
| Document answers | 38/39 | 12/39 (Recall@5 1.00; wrong abstention 0.46) |
| Numerical | 26/26 | 22/26 |
| Hybrid policy compliance | 24/24 | 24/24 |
| Temporal policy | 22/22 | 13/22 |
| Conflicts | 9/9 | 9/9 |
| Abstention | 22/22 | 22/22 |

286 requests, 259 successful, 27 failed; 88,193 input and 19,161 output tokens; request latency p50 1.1 s,
p95 4.5 s. 26 cases had a failed model call; 111 of the 130 passes involved none.

Reading it fairly:
- Rules were tuned on this split, so the comparison favours them. The held-out test is the meaningful one.
- 11 of 23 SQL failures selected the value without the company name column; strict row comparison counts that
  as wrong.
- Most temporal and many document failures are routing errors by the model
  ([analysis](../docs/AI_METHODOLOGY.md#observed-behaviour-with-gemini-development-split)).
- Nothing was tuned in response. Test uses the same code and prompts.

## Known technical limitations

Routing quality; extracted-sentence answers; BM25 rebuilt in memory per query; OCR inside the request;
in-memory rate limit; review decisions only append a note and self-review is possible; summary checked for
numbers but not meaning. Full list: [architecture](../docs/ARCHITECTURE.md#20-current-limitations).

## Deployment status

Not deployed. Docker is not installed on the development machine, so no image has been built. The CI workflow
has never run.

## Incomplete

Test, ConvFinQA and Spider results; final update of `EVALUATION.md`, `PROGRESS.md` and
`FINAL_IMPLEMENTATION_REPORT.md`; human review of 109 queued cases; container and CI verification; licence.

## Next steps

1. Let the resumed run finish; do not change code, prompts or data until then.
2. Publish the results, including failures and unfinished cases.
3. Treat any routing fix as a new experiment with a new held-out set.
4. Human review, then container build and CI.
