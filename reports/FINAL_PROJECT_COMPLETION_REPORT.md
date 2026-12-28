# Final project completion report

Phases of 27 and 28 December 2026 (the second pass is section 16). Nothing was pushed. All figures are from files in this repository; every report below states its own
caveats. **The project is not experimentally complete**: three of the five CV placeholders cannot be filled (see section 15).

## 1. Already complete at the start
Application, 160 tests, 15 end-to-end scenarios, independent benchmark v1.0 in rule mode, a finished live Gemini run (731 of 775 requests),
ConvFinQA and Spider samples, FinQA retrieval, OCR, 22 commits on GitHub (`dev`), documentation package. Detail: `reports/final_experiment_audit.md`.

## 2. What remained
Retrieval configuration ablation; Text-to-SQL generalisation; per-class policy metrics; timing; the first CI result; a CV metric mapping.
Things that need people or other infrastructure: manual baselines, human review, Docker locally.

## 3. What I executed
| Work | Result | Report |
|---|---|---|
| Paraphrase Text-to-SQL benchmark (new), parser repair on dev, frozen held-out | held-out 57 → 58 of 114; dev 69 → 114 of 114 | `final_sql_benchmark.md` |
| Retrieval ablation, FinQA 883 and independent 39/22/39 | hybrid+rerank beats un-reranked hybrid, not BM25 | `final_rag_benchmark.md` |
| Citation definitions and results | held-out precision 38% (rules), 43% (Gemini, n=7) | `final_citation_evaluation.md` |
| Policy confusion matrices, conflict precision/recall | 0 wrong statuses of 43 produced; 86 of 129 not produced | `final_policy_accuracy.md`, `final_temporal_conflict_evaluation.md` |
| Workflow timing, 177 runs | median 0.07 s, p90 0.10 s (re-run; first run 0.82 s, see timing report) | `final_workflow_timing.md` |
| First GitHub CI run read through the public API | frontend, security, images passed; backend failed at lint | `final_security_and_deployment.md` |
| Full local CI | all green (section 5) | this file |

## 4. Code changed and why
- `sql/rules_generator.py`, `sql/catalog.py`: business vocabulary from the dev set; "total"/"bottom" no longer read inside column names; "who",
  "went up", "industry breakdown", "grade", watchlist wording; **writes, forecasts and opinions are declined** instead of answered with an unrelated
  query; a company name containing an industry word no longer adds a nonexistent column filter. Safety layers untouched.
- `rag/retriever.py`: optional `mode` (bm25 / vector / hybrid / hybrid_rerank) for the ablation; the default is the production path (tested).
- `evaluation/independent/run.py`: one import-order line for Ruff (the first remote CI failure). New: `paraphrase.py`, `policy_metrics.py`,
  `rag_ablation.py`, `timing.py`; tests `test_sql_paraphrase.py` (31) and one retrieval-mode test.
- Documents: stale "never run" statements about CI and Docker corrected. `CLAUDE.md` still says Docker Compose is "unverified"; I left your
  instruction file alone.

## 5. Tests
`python scripts/ci_local.py` (run after the changes): ruff, mypy (44 files), backend build, benchmark integrity ("reproduced"), frontend lint, types and
build, `npm audit` (0), tests: units 67, workflow 25, api 40, accounts 16, documents 13 = **161 passed**, end-to-end **15/15**, secret scan clean.
The 31 new SQL regression tests were run separately and pass (31/31), and `ci_local.py` now includes them. Ruff and mypy also pass on a **clean copy**
of the working tree. Failures: none. Not run: Linux-only steps (pytest against the pgvector service container, wheel build on Linux),
Docker locally, `tests/test_live_llm.py` (opt-in, needs a key, would send a request).

## 6. Original against final
| Measure | Before | After |
|---|---|---|
| SQL, v1.0 held-out (rules) | 17/51 | 21/51 |
| SQL, v1.0 dev / validation (rules) | 51/51, 27/27 | 51/51, 27/27 |
| SQL, paraphrase held-out (rules) | 57/114 | 58/114 |
| FinQA Recall@5 (default models) | 0.820 | 0.820 (reproduced; BM25 alone 0.834) |
| Held-out hybrid policy decisions | 8/24 | 8/24 (investigated, not changed) |
| Held-out temporal, conflicts | 22/22, 5/9 | unchanged |

## 7. Live model status
No new requests (cap 775, 731 used). Results of the finished run are in `final_llm_benchmark.md`. Anthropic and OpenAI have never run live.

## 8–12. Findings in one place
- **Retrieval:** reranking helps (+20.8% held-out over plain hybrid); fusing BM25 with a weak vector side did not beat BM25. Version selection never failed.
- **Citations:** claims are verified (24/24, 17/17) but held-out citation precision is 38% / 43%.
- **Text-to-SQL:** Gemini 31/51 beats rules 21/51 held-out; rule repairs do not generalise; unsupported requests are now declined.
- **Hybrid / policy:** failures are missing findings caused by unfamiliar phrasing, never wrong statuses. Temporal selection 22/22.
- **Manual review and time saved:** not measured.

## 13. Deployment and CI
Compose stack healthy once on a GitHub Linux runner; not run locally; no HTTPS, backup or persistence checks; not deployed. The remote backend job
is red until the local lint fix is pushed, and its later steps have never run on Linux.

## 14. Remaining blockers
A person to time manual work and review effort; a new held-out set for any further parser or prompt change; a push (needs your approval) to re-run
CI; Docker on this machine (system install, needs your approval); a new request budget for any more live evaluation.

## 15. CV metrics and defensibility
See `reports/final_cv_metrics.md` for the table and copy-ready bullets. Defensible: SQL accuracy 60.8% (31/51, live, held-out) and Spider 78% (39/50);
Recall@5 +20.8% over un-reranked hybrid (not over BM25); temporal version selection 22/22 (not overall policy accuracy). **Not measured:** time saved,
manual review reduction, citation accuracy.

## Reproduce
```bash
python scripts/ci_local.py
python evaluation/independent/paraphrase.py run --split dev --label rules_after
python evaluation/rag_ablation.py finqa && python evaluation/rag_ablation.py independent
python evaluation/independent/policy_metrics.py
python evaluation/timing.py --repeats 3
```

## 16. Second verification pass (28 December 2026)
Re-verified headline numbers against raw files, re-ran the rule-mode benchmarks (including the private held-out paraphrase half: 58/114 again), OCR and timing,
wrote the five missing reports, added the manual-baseline protocol and review template, corrected CV bullet 1 (the system is a LangGraph workflow, not multi-agent),
ran the full local CI (193 tests, 15/15 scenarios) and checked a clean-checkout lint. Corrections found: the first timing run (0.82 s median) was
slower than two later runs (0.07 s; probably a busy machine); one held-out re-run had one transient SQL error. No live model request was sent.

## 17. Where each required topic is covered
| Topic | Where |
|---|---|
| Overview, architecture, features, stack | `final_application_audit.md`, `README.md`, `docs/ARCHITECTURE.md` |
| Database, LLM integration | `docs/ARCHITECTURE.md`, `final_llm_benchmark.md` |
| Text-to-SQL | `final_sql_benchmark.md` |
| RAG and retrieval | `final_rag_benchmark.md` |
| Citation evaluation | `final_citation_evaluation.md` |
| Financial calculations, hybrid reasoning | `final_hybrid_evaluation.md` |
| Temporal policy reasoning, conflicts, policy accuracy | `final_temporal_conflict_evaluation.md`, `final_policy_accuracy.md` |
| Human-in-the-loop | `final_human_review.md` |
| OCR and ingestion | `final_document_ingestion.md` |
| Security, CI, Docker | `final_security_and_deployment.md`, `final_regression_results.md` |
| Performance, timing | `final_performance_benchmark.md`, `final_workflow_timing.md`, `final_manual_review_efficiency.md` |
| CV metrics | `final_cv_metrics.md` |
| Repository and GitHub status | `final_repository_audit.md` |

## 18. Final status
| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| Application and workflow | Complete with limitations | 15/15 scenarios, 193 tests | browser UI run not repeated; no frontend unit tests |
| Text-to-SQL | Complete with limitations | held-out 31/51 (Gemini), 21/51 and 58/114 (rules) | does not generalise to new wording; a new held-out set is needed |
| Retrieval (hash embeddings) | Complete with limitations | ablation FinQA 883 and held-out 39 | real-model FinQA ablation did not finish |
| Citation | Partially complete | precision 38% held-out (n=21) | improvement needs a new held-out set |
| Hybrid and calculations | Complete with limitations | 26/26 calculations; hybrid decision-exact 33% rules, 50% Gemini | component-removal ablation not built |
| Policy, temporal, conflicts | Complete with limitations | temporal 22/22; 86 of 129 findings not produced | wording coverage |
| Human review (workflow) | Complete with limitations | tests and scenario 11 | no person has reviewed the 109-case queue |
| Time saved, manual review reduction | Not measured | protocol and templates only | needs people |
| OCR and ingestion | Complete with limitations | 11 synthetic documents | real scans not tested |
| Security | Complete with limitations | tests, scans, 0 vulnerabilities | no external audit or pen test |
| Docker and deployment | Requires external validation | GitHub image job passed once | not run locally; no deployment |
| Remote CI | Partially complete | first run: backend red | push needed to re-run |
| Live LLM evaluation | Complete with limitations | 731 of 775 requests | no further requests authorised |
