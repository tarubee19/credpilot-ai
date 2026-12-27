# Scope and limitations

## Intended use

Decision support for a credit analyst, on synthetic and public data. It does not approve or reject loans, move
money, forecast or give investment advice.

## Capability limits

| Area | Limit |
|---|---|
| Question understanding | a fixed set of intents; unfamiliar wording often fails in rule mode |
| Document answers | extracted sentences chosen by term overlap, not composed prose |
| Retrieval | the default embedding is lexical, not semantic |
| Policy rules | extracted only from sentences shaped like "X must be at least N" |
| Verification | checks that quotes exist and numbers reproduce, not that they answer the question; SQL rows are not re-queried |
| Model summary | checked for new numbers only, not meaning |
| Human review | the decision appends a note and does not block the answer; self-review is possible |
| Injection screen | a short pattern list |

## Operational limits

- One process: no queue or worker. OCR runs inside the upload request.
- Rate limiting is in memory, so it does not span processes.
- BM25 is rebuilt for each query over every candidate chunk, which will not scale to a large corpus.
- Logs, per-node traces and an audit table exist. Metrics, tracing and alerting do not.
- No MFA or self-service password reset.
- Python dependencies have lower bounds only; they are not locked.

## Verification limits

| Item | State |
|---|---|
| Container images, Docker Compose | built and started healthy once in remote CI; **never run locally** |
| HTTPS overlay, backup and restore scripts | written, **never executed** |
| GitHub Actions workflow | one run: frontend, security and image jobs passed; **backend job failed at lint** (fixed locally, not pushed) |
| Anthropic and OpenAI providers | written, never run against the real service |
| Cloud or production deployment | none |
| Security audit | none |

## Evaluation limits

- The independent benchmark is machine verified only. **No case has been reviewed by a person.**
- Its test split is **not blind**: the same developer wrote the application and the templates.
- Rules were developed against the development split, so development scores do not show generalisation.
- Documents are short, clean and synthetic. Results say nothing about accuracy on real filings or real credit
  decisions.
- With a real model, 122 of 193 held-out cases passed and only 3 of 39 document answers; see
  [evaluation](../EVALUATION.md#live-gemini-benchmark).
- OCR was measured on generated, clean-font pages only.

## Licence

No licence has been chosen. Under default copyright, others may read the code but are not granted rights to
reuse it. Third-party datasets keep their own licences ([DATASETS.md](../DATASETS.md)).
