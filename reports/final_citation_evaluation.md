# Citation and evidence evaluation

Definitions used by the benchmark scorer (`evaluation/independent/run.py`, `eval_rag`):
- **Citation precision** = cited document passages that contain the expected quote / all document passages cited in the answer.
- **Citation completeness (answer correct)** = the answer cites at least one passage containing the expected quote / document questions.
- **Claims passing verification** = share of generated claims whose quotes and figures are found in their cited sources. This checks
  that quotes exist and figures match; it does **not** judge whether a sentence answers the question.
A retrieval hit is never counted as a correct citation: the cited text itself must contain the expected quote.

## Results (document questions)
| Split | Mode | Answer cites the right passage | Citation precision | Wrong abstention | Claims passing verification |
|---|---|---|---|---|---|
| Dev (tuned) | rules | 38/39 | 0.90 | — | 1.00 |
| Validation (tuned) | rules | 19/22 | 0.88 | — | 1.00 |
| **Held-out** | rules | **8/39 = 20.5%** | **0.381 (n=21 answers with a citation)** | 0.385 | 1.00 (n=24) |
| **Held-out** | Gemini | **3/39 = 7.7%** | **0.429 (n=7)** | 0.564 | 1.00 (n=17) |
| Dev | Gemini | 12/39 | — | 0.461 | 1.00 |

## What is and is not supported
- Supported: claims that were made verified at 100% of 24 (rules) and 17 (Gemini) held-out claims — the system does not state a
  quote or figure that is absent from its source.
- **Not supported: a high citation accuracy.** On held-out wording only 38% of cited passages (rules) and 43% (Gemini, 3 of 7)
  contain the expected quote, and most questions get no document answer at all. The dev figures (0.88–0.90) are tuned and must not
  be quoted as a result.
- Not measured: citation completeness at the level of *every factual claim in a long report* (the benchmark has one expected quote
  per question); human judgement of whether a cited passage supports a claim (the review queue is unreviewed).

Reproduce: `python evaluation/independent/run.py --split test --label rules --category rag` (totals only for the held-out split).
