# Evaluation

Method and interpretation: [docs/EVALUATION_METHODOLOGY.md](../docs/EVALUATION_METHODOLOGY.md). Results
history: [EVALUATION.md](../EVALUATION.md).

| Path | What it is |
|---|---|
| `benchmark/`, `generate_benchmark.py`, `run_eval.py` | original benchmark, 500 generated cases |
| `independent/` | independent benchmark, 489 cases ([details](independent/README.md)) |
| `public/spider.py`, `public/convfinqa.py` | adapters for external datasets |
| `finqa_retrieval.py` | retrieval-only evaluation on FinQA |
| `ocr/` | OCR and table-extraction collection and results |
| `e2e/` | end-to-end scenarios against a running server |
| `results/`, `independent/results/` | recorded result files, each naming its providers and commit |
| `pacing.py`, `canary.py`, `live_run.py` | request cap, pacing and checkpointing for live runs |

## Rule mode (no key, no cost)

```bash
python evaluation/run_eval.py
python evaluation/independent/build.py --check
python evaluation/independent/run.py --split dev --label mine
python evaluation/e2e/run.py
python evaluation/ocr/run.py
```

External datasets are not included. Their sources and licences are in [DATASETS.md](../DATASETS.md).

## Live models

These spend provider quota. The runners refuse to start unless the free tier is explicitly confirmed, count
every request against a shared cap and stop on billing errors. Agree a budget before running them.
`evaluation/cache/` holds checkpoints and per-case model output; it is git-ignored and must stay local.

## Held-out data

The test files are in the repository so results can be checked. Do not use them, or their per-case outcomes,
to tune prompts or rules.
