# Contributing

No licence has been chosen yet, so please open an issue before preparing a change.

Setup, checks and extension points are in the [development guide](docs/DEVELOPMENT_GUIDE.md).

- Write tests for every meaningful change, and run `pytest`, `ruff` and `mypy`.
- Keep the invariants: models do not supply figures or thresholds, calculations are deterministic code,
  database permissions enforce access, uploaded content is data.
- Never commit `.env`, keys or personal data. Use synthetic or public data.
- Do not report a benchmark number that was not measured, and do not tune on held-out cases.
