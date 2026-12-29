# Changelog

Grouped from the Git history. No release has been tagged; the package version is 0.1.0.

## Unreleased (December 2026)

### Core
- Data models, migrations, synthetic data generator, ingestion and deterministic calculations.
- Text-to-SQL, hybrid retrieval, policy and temporal reasoning, LangGraph workflow.
- API, SEC importer, command line and tests; React interface.

### Models and evaluation
- Gemini provider with explicit live and rule-based modes.
- Independent benchmark with separately computed ground truth; Spider and ConvFinQA adapters.
- Request cap, pacing, checkpoints and a daily limit for live runs.
- Live Gemini results for the independent benchmark and ConvFinQA and Spider samples.
- Paraphrase Text-to-SQL benchmark, retrieval ablation modes, policy metrics, timing harness and final reports.
- Result charts (`docs/figures/`, `scripts/make_charts.py`), README results section and measurement-protocol flowchart.
- QLoRA fine-tuning experiment scaffolding (`evaluation/finetune/`): training-set builder, local inference server, trainer and evaluator. No results yet.
- Rule parser: more business wording, write/forecast/opinion requests declined, aggregate and ranking words no longer read inside column names.

### Accounts, documents and operations
- User management, restricted documents, OCR and table figures.
- End-to-end scenarios, secret scan, type checking, container and CI configuration (not yet executed).

### Fixed
- Checkpoint-setup deadlock, selected-company routing and parser errors.
- Grouping, comparison, sentence-splitting and citation-selection errors.
- Gemini timeout mapping and possessive tokenising.

### Documentation
- Technical documentation package, diagrams and this changelog.

### Held-out paraphrase answer key kept private
- The held-out paraphrase questions, expected answers and wording (`para_test.json`, the `test` wording) moved to the git-ignored
  `evaluation/private/` and were removed from the unpushed history. `paraphrase.py` loads them only when the folder exists; the
  public repository keeps the dev half, the manifest (sizes and SHA-256 of both halves) and aggregate held-out results.

### Second verification pass
- Re-ran rule-mode SQL and paraphrase benchmarks (the held-out half from the private copy), OCR and timing; added `reports/final_repository_audit.md`,
  `final_application_audit.md`, `final_document_ingestion.md`, `final_performance_benchmark.md`, `final_regression_results.md`.
- `evaluation/timing.py` now records p95, maximum and peak memory and no longer rewrites the manual-baseline template; the template gained
  the fields of a full protocol (`evaluation/results/MANUAL_BASELINE_PROTOCOL.md`, `manual_review_template.csv`).
- CV bullet 1 corrected from "multi-agent" to a LangGraph-orchestrated workflow (`reports/final_cv_metrics.md`).
