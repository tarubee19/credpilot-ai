# QLoRA fine-tuning experiment (Text-to-SQL)

Question: does fine-tuning Qwen2.5-Coder-1.5B-Instruct with 4-bit QLoRA improve CredPilot's Text-to-SQL accuracy
over the same model untuned, on questions it never saw?

**Status: in progress. No result is reported until both models have been scored on the held-out sets.**

| Step | File | Notes |
|---|---|---|
| 1. Training data | `build_train.py` -> `data/train.jsonl`, `data/train_manifest.json` | public dev wording only; SQL from the rule-based generator, kept only if it executes and matches independent ground truth; every instance in the v1.0 validation/test splits or the private paraphrase test is excluded (compared by SQL text) |
| 2. Untuned baseline | `serve_local.py --mode base`, `eval_local.py` | same prompt, validator, read-only role and retries as the Gemini benchmark |
| 3. Training | `train_qlora.py` | hyper-parameters fixed before any held-out score exists |
| 4. Tuned model | `serve_local.py --mode tuned`, `eval_local.py` | each held-out set scored once per model; totals only |

Runs on one 6 GB laptop GPU in an isolated environment (`.tools/ft/`, not committed). The model runs in a
separate localhost process; nothing is sent to an external service.

Limits to keep in mind: the training and test questions share one fictional schema and company set, so a gain
shows adaptation to this schema, not general Text-to-SQL ability; the labels come from a rule-based generator;
one training run, one seed.
