# CV metric mapping

Re-verified against the raw result files on 2026-12-28. Every figure is measured, from the file named, on **synthetic or public
benchmarks, not on real startup work or users**. The independent benchmark was written by the application's author, checked by machine only,
never reviewed by a person, and not blind. "Held-out" means the `test` split (or the frozen private paraphrase half), not used to tune.

## Required table
| CV placeholder | Final value | Formula | Dataset | Split | Sample size | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| Bullet 1: X% analysis time reduction | none | (manual median - automated median) / manual median x 100 | no manual timing exists | n/a | 0 manual, 177 automated runs | `evaluation/results/workflow_timing.json` (automated side only) | **NOT MEASURED - DO NOT USE** (needs a human baseline) |
| Bullet 2: X% Text-to-SQL accuracy | **60.8%** (95% CI 47.1-73.0%) | queries whose rows equal the independently computed rows / queries | independent synthetic financial benchmark v1.0, SQL category | held-out `test` | 31 / 51 | `evaluation/independent/results/gemini_test.json` | **VERIFIED WITH QUALIFICATION** (live `gemini-3.5-flash-lite`, one run, machine-checked, own benchmark) |
| Bullet 2: Y benchmark queries | **51** (and 50 Spider) | count | same; Spider 1.0 dev sample | held-out; Spider dev | 51; 50 | `gemini_test.json`; `evaluation/public/results/spider_50.json` | **VERIFIED - USE IN CV**, quote with X |
| Bullet 3: X% Recall@K improvement | **+20.8% relative Recall@5** over hybrid *without* reranking (0.615 to 0.744; +12.8 points; 95% CI +4.0% to +47.4%) | (R@5 hybrid+rerank - R@5 hybrid) / R@5 hybrid | independent document questions with exact expected quote and version | held-out `test` | 39 | `evaluation/results/ablation_independent_hash_lexical.json` | **VERIFIED WITH QUALIFICATION**: baseline is un-reranked hybrid; not an improvement over BM25 alone (+3.6%, CI -14% to +25%); on FinQA (883) hybrid+rerank 0.820 is not above BM25 0.834 |
| Bullet 3: Y% citation | none | cited passages containing the expected quote / cited passages | same | held-out `test` | 8 / 21 = 38.1% (rules); 3 / 7 = 42.9% (Gemini) | `evaluation/independent/results/final_rules_test.json`, `gemini_test.json` | **NOT USABLE** (too low, small n). Separate: 100% of generated claims pass quote and figure verification (24/24 rules, 17/17 Gemini) |
| Bullet 4: X% manual review reduction | none | (baseline review minutes - assisted minutes) / baseline x 100 | no review-effort data | n/a | 0 | `evaluation/results/manual_review_template.csv` (blank) | **NOT MEASURED - DO NOT USE** (needs a human baseline; the 109-case queue is an answer-verification list, unreviewed, and is not evidence) |
| Bullet 5: X% policy evaluation accuracy | **100%** (95% CI 85.1-100%) for temporal selection only | date questions with the right version and threshold / date questions that have a rule | independent benchmark, temporal category | held-out `test` | 22 / 22 (19 with a rule, 3 correct abstentions) | `final_rules_test.json`, `gemini_test.json`, `policy_metrics_rules.json` | **VERIFIED WITH QUALIFICATION**: not overall policy accuracy. Overall decision-exact is 8/24 = 33.3% (rules) and 12/24 = 50.0% (Gemini); human validation has NOT happened |

Reproduce: `python evaluation/independent/run.py --split test --label X` (rules, no requests; Gemini needs a key and requests, not repeated), `python evaluation/rag_ablation.py`,
`python evaluation/independent/policy_metrics.py`, `python evaluation/timing.py --repeats 3`. Source files: `backend/credpilot/sql/`, `backend/credpilot/rag/retriever.py`,
`backend/credpilot/policy/`. Other statuses: no placeholder here is "requires external infrastructure"; two need a human.

## What each figure is (formula, baseline, split, mode)
- **Text-to-SQL accuracy** = queries whose returned rows match the independently computed expected rows / queries. 51 held-out queries, live LLM.
  Rule parser on the same split: 17/51 (33.3%) at the first run, 21/51 (41.2%) after this phase's repair (both reproduced). Not Spider's official metric (Spider: result-set match against gold
  query, own adapter, sample of 50). Do not merge the Gemini, rules, Spider or paraphrase numbers; the paraphrase held-out (rules) is 58/114 = 50.9%.
- **Recall@5 improvement** = (Recall@5 candidate - Recall@5 baseline) / baseline; Recall@5 is the share of questions whose expected passage (document, version and exact
  quote) is in the top 5. Rule mode with the default offline hash embeddings and lexical reranker. 29 of 39 questions against 24 of 39. Retrieval only, not answer accuracy.
- **Citation precision** = cited passages containing the expected quote / cited passages. Citation completeness (answer cites the right passage) is 8/39 = 20.5%. Different things.
- **Temporal accuracy** = date questions answered with the right policy version and threshold (quote shown) / date questions with a rule; plus correct abstention when no rule applies.

## Alternatives that are supported, if a placeholder cannot be defended
| Claim | Value | Source | Notes |
|---|---|---|---|
| Spider dev sample, Gemini | 78.0% (39/50), CI 78.0% (64.8–87.2%) | `public/results/spider_50.json` | public benchmark, sample of 50, own adapter |
| ConvFinQA dev sample, Gemini | 74.1% of turns (63/85), CI 74.1% (63.9–82.2%) | `public/results/convfinqa_25.json` | 25 dialogues |
| Gemini vs rules, whole held-out benchmark | 122/193 = 63.2% (56.2–69.7%) vs 102/193 = 52.8% (45.8–59.8%) | `gemini_test.json`, `final_rules_test.json` | not a fair like-for-like comparison (see `final_llm_benchmark.md`) |
| Policy findings that were wrong | 0 of 43 produced (precision 100%) | `policy_metrics_rules.json` | but 86 of 129 not produced |
| Reported conflicts that were not real | 0 false positives (11 of 11 reported were real) | same | recall 55% rules, 100% Gemini |
| Generated claims whose quotes and figures verify | 100% (24/24 rules, 17/17 Gemini) held-out | `final_rules_test.json`, `gemini_test.json` | checks existence of quotes and figures, not relevance |
| Abstention on unsupported questions | 22/22 with Gemini; 16/22 rules | same | held-out |
| FinQA retrieval, 883 questions, default models | Recall@5 0.820, MRR 0.753 (BM25 alone 0.834) | `ablation_finqa_hash_lexical.json` | external dataset, development split |
| Calculations on held-out numerical cases | 26/26 rules (Gemini 23/26) | `final_rules_test.json` | |
| OCR | 0.99–1.00 character accuracy; 108/108 numbers, 78/78 table figures | `evaluation/ocr/results.json` | 11 clean synthetic documents; not real scans |
| Engineering | 15/15 end-to-end scenarios; 193 automated tests passing | `docs/E2E_RESULTS.md`, `final_regression_results.md` | rule mode |

## Copy-ready CV pointers (numbers substituted only where measured)
Why the original wording needs a change: the system is a fixed 13-node LangGraph workflow in which a model only interprets the question, writes SQL and drafts
a summary (see `final_application_audit.md`). It is not a set of autonomous agents, so "multi-agent" and "autonomous workflows" are not supported. "Text-to-SQL agent" is
better said as "Text-to-SQL pipeline". Nothing else in the structure needs to change.

1. Architected a LangGraph-orchestrated financial analysis workflow (13 nodes, PostgreSQL checkpointing, LLM tool calling for question understanding and SQL, deterministic
   Python calculations, human-in-the-loop interrupt); one end-to-end analysis completes in a median 0.07 s locally (rule mode).
   *[Leave out "cutting analysis time by X%": no manual baseline.]*
2. Built a schema-aware Text-to-SQL pipeline with LLM query generation, SQLGlot validation and read-only PostgreSQL roles, achieving **60.8% (31/51) execution accuracy on held-out
   synthetic financial queries** and **78% (39/50) result-set accuracy on a Spider dev sample**.
3. Engineered hybrid RAG with embeddings, BM25, pgvector and reranking on financial documents, improving held-out Recall@5 by **20.8% relative to un-reranked hybrid retrieval**
   (0.62 to 0.74, n=39); every generated claim passed quote and figure verification (24/24). *[No citation-accuracy percentage: the measured held-out value, 38%, is not one to quote.]*
4. Combined SQL and RAG with deterministic Python calculations for ratio and policy checks (26/26 held-out calculations; no wrong policy status among the 43 produced).
   *[Leave out "cutting manual review by X%": not measured.]*
5. Implemented document versioning, temporal validation and human-in-the-loop review, selecting the correct policy version and threshold for **22/22 held-out date questions**
   with no false conflicts reported. *[Not "X% policy evaluation accuracy": overall held-out decision accuracy is 33% (rules) and 50% (Gemini), and nobody has reviewed the cases.]*

If a recruiter asks, the honest framing is: a working prototype evaluated on synthetic and public benchmarks written by the author; strong where the wording is
familiar, and measurably weaker on unfamiliar wording (rule parser 51% on held-out paraphrases, 61% for the live model on the original held-out queries).
