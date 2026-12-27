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
