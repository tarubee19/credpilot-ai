# Datasets and provenance

Licence files were read from each repository on 2026-12-19. Check them again before redistributing anything.
No third-party dataset is committed to this repository.

| Source | Licence | Used for | Status |
|---|---|---|---|
| [SEC EDGAR Company Facts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | US government data; fair-access rules (identify yourself, ≤10 requests/s) | Real statements in the database | **Imported** Apple, Walmart, Caterpillar, 5 years each |
| [FinQA](https://github.com/czyssrs/FinQA) | MIT | External retrieval benchmark (dev split, 883 questions) | **Run** (retrieval only) |
| [ConvFinQA](https://github.com/czyssrs/ConvFinQA) | MIT | Multi-turn numerical reasoning (official dev split, 421 dialogues) | Adapter ready (`evaluation/public/convfinqa.py`); **not yet run with a model** |
| [Spider 1.0](https://yale-lily.github.io/spider) | Data CC BY-SA 4.0; code Apache-2.0 | Text-to-SQL (official dev split, 1,034 questions) | Adapter ready (`evaluation/public/spider.py`); all gold queries execute; **not yet run with a model** |
| [Spider 2.0](https://github.com/xlang-ai/Spider2) | MIT (repository) | Enterprise Text-to-SQL | Not used: needs a language model and cloud warehouses for much of it |

FinQA's test split was not downloaded or touched.

## SEC normalisation

Annual (10-K) USD facts only; quarterly durations are excluded. The latest filing wins for a period, so
restated values replace originals. Values are converted to millions. `total_debt` is the sum of reported
long-term, current and short-term debt tags and stays empty when none is reported; this is an approximation
that can differ from a company's own definition. Missing items stay empty. Source facts, tags, accession
numbers and filing dates are kept in `sec_facts`. Check imported figures against the filing before relying
on them.

## Synthetic environment (seed 4387)

`backend/credpilot/data/synthetic.py` and `render.py`; regenerate with `credpilot export-data data/generated`.

- 16 companies (14 in "Demo Bank", 2 in "Other Bank" for isolation tests), FY2021–FY2025, 80 statements.
- Scenarios: growth with falling cash flow, high leverage, declining liquidity, improving profit, negative
  working capital, missing year and inputs, restatement, conflicting figures, losses.
- Loans and past review records.
- Policies 1.0, 2.0, amendments A1 and A2 (future-dated), an unapproved 3.0 draft, conflicting risk
  guidelines, a procedure, annual reports, loan agreements, a CSV extract and a memo containing a prompt
  injection.

The documents are short and uniform. They test mechanics, not the difficulty of real filings.

## Independent benchmark world (seed 90210)

26 fictional companies with their own policies and documents, separate from the demo data. 489 cases in dev,
validation and test splits, machine-verified, **none reviewed by a person**. See
[evaluation/independent/README.md](evaluation/independent/README.md); the review queue is
`evaluation/independent/review_queue.csv` (109 cases).

## Synthetic scan collection

`evaluation/ocr/collection.py` generates 11 PDFs from constants: digital, scanned, low-resolution,
noisy and blurred, rotated 90° and 180°, multi-page statements, a mixed report and two policy versions.
No external documents or personal data are used.

## OCR models

RapidOCR ships PaddleOCR detection and recognition models (Apache-2.0) inside its Python package; check the
package's licence files before redistribution.
