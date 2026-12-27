# Retrieval evaluation

Configurations, compared on identical questions with identical labels: **BM25 only**, **vector only** (pgvector cosine),
**hybrid** (BM25 + vector fused by reciprocal rank), **hybrid + reranking** (production). Switch added in this phase:
`retriever.search(..., mode=...)`; default behaviour unchanged (tested). Script: `evaluation/rag_ablation.py`.
Retrieval recall is **not** answer accuracy and not citation accuracy; those are in `final_citation_evaluation.md`.

## Sources and labels
- **FinQA** official dev split (external, MIT), all 883 questions: rank the page's own sentences and table rows against the
  annotated supporting facts. Recall@K = share of a question's gold facts in the top K. It is a development split of an external
  dataset, not a held-out test; it was not used to tune anything in this phase.
- **Independent benchmark document questions** (39 dev, 22 validation, 39 held-out) through the real retriever and database:
  the relevant passage is the one that has the expected document, version and exact quote. The expected passages are
  machine-derived, not human-reviewed.
Default embeddings are a hashed bag of words (offline); "vector" there is weak by construction. Real models are shown separately.

## FinQA, default offline models (hash embeddings, lexical reranker), 883 questions
| Configuration | R@1 | R@3 | R@5 | P@5 | MRR | nDCG@5 |
|---|---|---|---|---|---|---|
| bm25 | 0.470 | 0.736 | 0.834 | 0.265 | 0.770 | 0.739 |
| vector | 0.466 | 0.701 | 0.797 | 0.253 | 0.758 | 0.713 |
| hybrid | 0.484 | 0.728 | 0.824 | 0.263 | 0.781 | 0.740 |
| hybrid_rerank | 0.464 | 0.714 | 0.820 | 0.259 | 0.753 | 0.724 |

Recall@5 gain over BM25 only, paired bootstrap:
- vector only: -0.037 (95% CI -0.053 to -0.021); relative -4.4%
- hybrid (RRF): -0.010 (95% CI -0.023 to +0.002); relative -1.2%
- hybrid + rerank: -0.013 (95% CI -0.028 to +0.001); relative -1.6%
The production configuration's 0.820 reproduces the previously published figure. **On FinQA, hybrid + rerank is not better than
BM25 alone** (slightly worse, not significantly); it is better than vector only.

### FinQA with real local models
NOT COMPLETED. The run (fastembed bge-small embeddings and MiniLM cross-encoder on all 883 questions, CPU only) was stopped after about two hours with no result file. No number is reported for it. To run it (expect well over an hour): `CREDPILOT_EMBEDDING_PROVIDER=fastembed CREDPILOT_RERANKER=fastembed python evaluation/rag_ablation.py finqa`; `--limit 200` gives a seeded sample.

## Independent benchmark, document questions (default models)
**Held-out (39):**
| Configuration | R@1 | R@3 | R@5 | P@5 | MRR | nDCG@5 |
|---|---|---|---|---|---|---|
| bm25 | 0.333 | 0.462 | 0.718 | 0.144 | 0.436 | 0.503 |
| vector | 0.154 | 0.410 | 0.615 | 0.123 | 0.297 | 0.375 |
| hybrid | 0.231 | 0.385 | 0.615 | 0.123 | 0.349 | 0.414 |
| hybrid_rerank | 0.333 | 0.436 | 0.744 | 0.149 | 0.451 | 0.522 |

Recall@5 gain of hybrid + rerank — over vector only: +0.128 (95% CI -0.026 to +0.282); relative +20.8%; over BM25: +0.026 (95% CI -0.103 to +0.154); relative +3.6%; over plain hybrid: +0.128 (95% CI +0.026 to +0.231); relative +20.8%.

**Dev (39, tuned):**
| Configuration | R@1 | R@3 | R@5 | P@5 | MRR | nDCG@5 |
|---|---|---|---|---|---|---|
| bm25 | 0.923 | 1.000 | 1.000 | 0.200 | 0.962 | 0.972 |
| vector | 0.436 | 0.744 | 0.923 | 0.185 | 0.608 | 0.686 |
| hybrid | 0.590 | 0.974 | 1.000 | 0.200 | 0.767 | 0.827 |
| hybrid_rerank | 0.949 | 1.000 | 1.000 | 0.200 | 0.974 | 0.981 |

**Validation (22):**
| Configuration | R@1 | R@3 | R@5 | P@5 | MRR | nDCG@5 |
|---|---|---|---|---|---|---|
| bm25 | 1.000 | 1.000 | 1.000 | 0.200 | 1.000 | 1.000 |
| vector | 0.364 | 0.682 | 0.864 | 0.173 | 0.536 | 0.617 |
| hybrid | 0.636 | 0.955 | 0.955 | 0.191 | 0.765 | 0.813 |
| hybrid_rerank | 0.955 | 1.000 | 1.000 | 0.200 | 0.970 | 0.977 |

Correct document but wrong version at rank 1: 0 in every configuration and split, so version selection (by approval and effective
date, applied as a filter before ranking) did not cause misses.

## What supports a "Recall@K improved" claim
| Comparison | Held-out Recall@5 | Supported? |
|---|---|---|
| hybrid + rerank vs plain hybrid (RRF) | 0.615 → 0.744 (+20.8% relative) | **Yes**: interval excludes zero, n=39 |
| hybrid + rerank vs vector only | 0.615 → 0.744 (+20.8%) | Direction yes, interval includes zero |
| hybrid + rerank vs BM25 only | 0.718 → 0.744 (+3.6%) | **No** (interval includes zero); FinQA shows no gain either |
The honest summary: reranking is the component that helps; fusing BM25 with a hashed-vector ranking alone did not beat BM25. The
benefit over BM25 may appear with real embeddings (above); do not claim a gain over BM25 unless that row supports it.

## Failure examples and reproduction
Held-out misses are not itemised (the split is kept unspent). On dev and in the earlier analysis, misses are passages that
paraphrase the question without sharing its terms. Reproduce:
```bash
python evaluation/rag_ablation.py finqa
python evaluation/rag_ablation.py independent
CREDPILOT_EMBEDDING_PROVIDER=fastembed CREDPILOT_RERANKER=fastembed python evaluation/rag_ablation.py finqa
```
Files: `evaluation/results/ablation_finqa_*.json`, `ablation_independent_*.json`.
