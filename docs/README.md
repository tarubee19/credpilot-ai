# Documentation

## By topic

| Document | What it covers |
|---|---|
| [Architecture](ARCHITECTURE.md) | components, query lifecycle, design principles |
| [Agent workflow](AGENT_WORKFLOW.md) | LangGraph nodes, state, routing, errors |
| [Technical design](TECHNICAL_DESIGN.md) | backend modules, configuration, implementation details |
| [AI methodology](AI_METHODOLOGY.md) | where models are used and where they are not, and why |
| [Data pipeline](DATA_PIPELINE.md) | SEC import, synthetic data, documents, OCR, retrieval |
| [Database design](DATABASE_DESIGN.md) | schema, ER diagram, read-only views, migrations |
| [Security and reliability](SECURITY_AND_RELIABILITY.md) | access control, SQL safety, verification, review |
| [API reference](API_REFERENCE.md) | endpoints, roles, errors |
| [Evaluation methodology](EVALUATION_METHODOLOGY.md) | datasets, metrics, live-run protocol |
| [Development guide](DEVELOPMENT_GUIDE.md) | setup, checks, how to extend |
| [Deployment guide](DEPLOYMENT_GUIDE.md) | local, Docker and HTTPS |
| [Limitations](LIMITATIONS.md) | what it does not do and what is unverified |
| [Implementation report](IMPLEMENTATION_REPORT.md) | what was built and how it was verified |

## By reader

- **Evaluating the project:** [README](../README.md), [Architecture](ARCHITECTURE.md),
  [Evaluation methodology](EVALUATION_METHODOLOGY.md), [Limitations](LIMITATIONS.md).
- **AI engineers:** [Agent workflow](AGENT_WORKFLOW.md), [AI methodology](AI_METHODOLOGY.md),
  [Data pipeline](DATA_PIPELINE.md).
- **Backend engineers:** [Technical design](TECHNICAL_DESIGN.md), [Database design](DATABASE_DESIGN.md),
  [API reference](API_REFERENCE.md), [Security and reliability](SECURITY_AND_RELIABILITY.md).

## Records and working notes

[Results history](../EVALUATION.md) · [Decisions](../DECISIONS.md) · [Datasets](../DATASETS.md) ·
[Progress](../PROGRESS.md) · [Interim status](../reports/INTERIM_PROJECT_STATUS.md) ·
[Final implementation report](../FINAL_IMPLEMENTATION_REPORT.md) · [End-to-end results](E2E_RESULTS.md)

The root `ARCHITECTURE.md` and `DEPLOYMENT.md` are earlier short versions; the documents in this folder are
current.

Diagram sources are in [`diagrams/`](diagrams) and rendered images in
[`diagrams/rendered/`](diagrams/rendered).
