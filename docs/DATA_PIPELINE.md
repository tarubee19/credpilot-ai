# Data and document pipeline

There are three ways data enters the system.

![Data ingestion](diagrams/rendered/data_ingestion.svg)

Source: [`data_ingestion.mmd`](diagrams/data_ingestion.mmd).

## 1. Synthetic environment (`credpilot seed`)

[`data/synthetic.py`](../backend/credpilot/data/synthetic.py) generates fictional companies, statements, loans
and assessments from a fixed seed; [`data/render.py`](../backend/credpilot/data/render.py) writes their
policies, reports, memos and agreements. [`data/load.py`](../backend/credpilot/data/load.py) loads two
organisations (`Demo Bank` and `Other Bank`, to exercise isolation), ingests the documents through the same
`ingest()` used for uploads, and creates the read-only database roles. `credpilot export-data <dir>` writes
the documents and records to a folder.

## 2. SEC EDGAR (`credpilot import-sec <CIK>`)

[`data/sec.py`](../backend/credpilot/data/sec.py) reads the public Company Facts API.

- Only values from 10-K filings; a duration fact must cover 340 to 380 days.
- For each fiscal year end the latest filed value wins, for up to five years, converted to USD millions.
- `total_debt` is the sum of the reported long-term, current and short-term borrowing tags.
- A line item that was not reported stays empty. Each value's tag, accession and filing date are kept in
  `sec_facts`.
- Re-importing a company replaces its statements and facts.
- SEC expects a contact address in the User-Agent. Set `CREDPILOT_SEC_USER_AGENT` to one you are willing to
  send.

SEC data is an application feature. It is not part of any scored benchmark, and the bundled lending policies
are synthetic, so a compliance result for a real company is labelled illustrative.

## 3. Document uploads (`POST /api/documents`)

[`documents/ingest.py`](../backend/credpilot/documents/ingest.py), in order:

| Step | Detail |
|---|---|
| Checks | `.pdf .xlsx .csv .txt .md`; content matches the extension; 15 MB upload limit; XLSX expansion capped at 100 MB; PDFs over 500 pages or password protected are refused |
| De-duplication | SHA-256 of the bytes; identical content in the same organisation returns the existing version |
| Text | PyMuPDF text layer; CSV and XLSX rows become `column: value` lines (first 5,000 rows) |
| OCR | a page with little digital text and a large image goes to RapidOCR, locally, at most 20 pages per upload |
| Tables | rows under a year header become candidate figures (`documents/layout.py`) |
| Chunking | split on headings, packed to about 900 characters, keeping page and section |
| Embedding | 384 dimensions, computed over title, section and text |
| Injection screen | a short pattern list marks passages that look like instructions to a model |
| Policy rules | from policy documents only (`documents/rules.py`) |
| Storage | the original is kept as `var/documents/<org>/<hash><ext>`, never under the uploaded name |

### OCR

OCR output is a reading of an image, not a fact. Lines scoring under 0.5 are dropped, rotations are tried when
the first reading looks wrong, and a page under 0.80 confidence raises a warning on the version. Table figures
are compared with records only at confidence 0.90 or higher, and never overwrite them.

### Policy rule extraction

Rules are read from sentences shaped like "the current ratio must be at least 1.30". `must` and `shall` make a
hard rule, `should` an advisory one, and `For X borrowers` limits it to an industry. Each rule keeps its
source sentence and chunk. A sentence of another shape yields no rule.

## Versions and approval

A *document* is a family (`doc_key`); each upload is a *version* with effective, publication, approval and
upload dates and an optional `supersedes` link. Uploads are drafts. Only an administrator can approve one, and
approval requires an effective date. Drafts and rejected versions are never used as evidence or as rules, and
**upload date never gives a version authority**.

## Retrieval

![Retrieval](diagrams/rendered/rag_pipeline.svg)

Source: [`rag_pipeline.mmd`](diagrams/rag_pipeline.mmd). Code:
[`rag/retriever.py`](../backend/credpilot/rag/retriever.py).

Organisation, user permission, approval, document type, company and date filters are applied **before**
ranking, so a hidden passage cannot influence the result. Two rankings (pgvector cosine distance and BM25 with
query expansion from `rag/terms.py`) are merged by reciprocal rank fusion (k = 60), reranked, and cut to 6.

| Setting | Default | Optional |
|---|---|---|
| `CREDPILOT_EMBEDDING_PROVIDER` | `hash`: deterministic feature hashing. **Lexical, not semantic** | `fastembed`: `BAAI/bge-small-en-v1.5` |
| `CREDPILOT_RERANKER` | `lexical`: term coverage and density | `fastembed`: `Xenova/ms-marco-MiniLM-L-6-v2` |

Changing the embedding provider requires ingesting the documents again.
