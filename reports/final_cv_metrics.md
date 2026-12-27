# CV metric mapping

Every figure below is measured, from the file named, on **synthetic or public benchmarks**, not on real startup work. All
independent-benchmark figures come from a benchmark written by the application's author, checked by machine only, never
reviewed by a person and not blind. Held-out means the 'test' split (or the frozen paraphrase half) that was not used to tune.

## Required table
| CV bullet | Variable | Verified value | Numerator | Denominator | Evaluation source | Confidence / status |
|---|---|---|---|---|---|---|
| 1 | X% end-to-end analysis time saved | **NOT MEASURED — DO NOT USE IN CV** | — | — | `evaluation/results/workflow_timing.json` (automated side only) | No manual baseline exists. Automated: median 0.82 s, p90 1.25 s per analysis (rule mode, laptop). |
| 2 | X% Text-to-SQL accuracy | **60.8%** (live Gemini, held-out) | 31 | 51 | `evaluation/independent/results/gemini_test.json` | 95% CI 47.1–73.2%; synthetic; machine-verified; Gemini `gemini-3.5-flash-lite` |
| 2 | Y benchmark queries | **51** held-out financial queries (plus 50 Spider dev queries) | — | — | same; `evaluation/public/results/spider_50.json` | Spider is a 50-question sample, 78% result-set match, 39/50 |
| 3 | X% Recall@K improvement | **+20.8% relative Recall@5** (0.615 → 0.744) of hybrid + rerank **over hybrid without reranking** | 29 of 39 found vs 24 of 39 | 39 held-out document questions | `evaluation/results/ablation_independent_hash_lexical.json` | +20.8% (95% CI +4.0% to +47.4%). **Not supported over BM25-only** (+3.6%, CI includes 0) and on FinQA hybrid+rerank is not above BM25 (0.820 vs 0.834). |
| 3 | Y% citation accuracy | **NOT MEASURED as a high figure — DO NOT USE** | 8 | 21 | `evaluation/independent/results/final_rules_test.json` | Held-out citation precision is 38.1% (rules; Gemini 3 of 7). Dev 0.90 is tuned. See alternatives. |
| 4 | X% manual review reduction | **NOT MEASURED — DO NOT USE IN CV** | — | — | none | No baseline of human review effort exists. |
| 5 | X% policy evaluation accuracy | **100%** for policy version and threshold chosen by date (temporal) | 22 | 22 | `evaluation/independent/results/policy_metrics_rules.json`, `final_rules_test.json` | 95% CI 85.1–100.0%. **This is not overall compliance accuracy**: decision-exact on held-out hybrid cases is 33.3% (8/24) with rules and 50.0% (12/24) with Gemini. |

## What each figure is (formula, baseline, split, mode)
- **Time saved** = (baseline − automated) / baseline × 100. No baseline, so no value. Fill `evaluation/results/manual_baseline_template.csv`.
- **Text-to-SQL accuracy** = queries whose returned rows match the independently computed expected rows / queries. Held-out split, 51 queries,
  live LLM. Rule parser on the same split: 21/51 = 41.2% after this phase's repair (17/51 before). Not Spider's official metric.
- **Recall@5 improvement** = (Recall@5 hybrid+rerank − Recall@5 baseline) / baseline. Baseline named in the row; Recall@5 is the share of
  questions whose expected passage (document, version and exact quote) is in the top 5. Rule mode, default offline models.
- **Citation precision** = cited passages containing the expected quote / cited passages. Held-out only.
- **Temporal accuracy** = date questions answered with the right policy version and threshold / date questions with a rule.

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
| OCR | 0.99–1.00 character accuracy; 26/26 table figures | `evaluation/ocr/` | clean synthetic pages |
| Engineering | 15/15 end-to-end scenarios; 160+ tests passing | `docs/E2E_RESULTS.md` | rule mode |

## Copy-ready CV pointers (numbers substituted only where measured)
1. Architected a LangGraph multi-agent platform with LLM tool calling and conditional workflows; a complete analysis runs in a median 0.8 s
   (rule mode, laptop). *[Do not add "cutting analysis time by X%": not measured.]*
2. Built a schema-aware Text-to-SQL agent with LLM query generation and PostgreSQL grounding behind a SQL validator and read-only roles,
   achieving **60.8% (31/51) execution accuracy on held-out synthetic financial queries** and **78% (39/50) result-set accuracy on a Spider sample**.
3. Engineered hybrid RAG with embeddings, BM25, pgvector and reranking on financial documents, improving Recall@5 by **20.8% relative over
   un-reranked hybrid retrieval** (held-out, n=39); every generated claim passed quote and figure verification (24/24). *[No citation-accuracy
   percentage: the measured held-out value, 38%, is not one to quote.]*
4. Combined SQL and RAG with deterministic Python calculations for ratio and policy checks (26/26 held-out calculations; 0 wrong policy findings
   among 43 produced). *[Do not add "cutting manual review by X%": not measured.]*
5. Implemented document versioning, temporal validation and human-in-the-loop review, selecting the correct policy version and threshold for
   **22/22 held-out date questions**, with no false conflicts reported. *[Not "X% policy evaluation accuracy": overall held-out decision accuracy is 33% rules / 50% Gemini.]*

If a recruiter asks, the honest framing is: a working prototype evaluated on synthetic and public benchmarks written by the author; strong
where the wording is familiar, and measurably weaker on unfamiliar wording.
