# Hybrid SQL + documents + calculation + policy evaluation

Source: the independent benchmark v1.0 (hand-written templates, ground truth from `truth.py`, which imports none of the
application's calculation, policy or temporal code). Counts are cases passed. Rule mode and Gemini are shown separately.

| Category | Rules dev | Rules validation | Rules held-out | Gemini dev | Gemini held-out |
|---|---|---|---|---|---|
| Numerical calculation (26 / 14 / 26) | 26 | 14 | **26/26** | 22 | 23/26 |
| Hybrid policy compliance (24 / 12 / 24) | 24 | 12 | **8/24** | 24 | 12/24 |
| Conflicting sources (9 / 6 / 9) | 9 | 5 | 5/9 | 9 | 9/9 |
| Abstention / unsupported (22 / 11 / 22) | 22 | 11 | 16/22 | 22 | 22/22 |
Gemini dev figures include 26 cases with a failed model call that were not retried; the held-out Gemini run has none. Rules were
tuned on dev; Gemini prompts were not tuned. The two columns are therefore not a fair like-for-like comparison.

## Why held-out hybrid is 8/24 (investigated, not tuned)
Finding-level analysis of the held-out run (`evaluation/independent/policy_metrics.py`, aggregates only):
- 129 policy findings expected; **43 correct, 0 with a wrong status, 86 not produced at all**.
- Precision is 1.00 in every class (compliant, non-compliant, requires-review); recall is low because the assessment did not run.
- So the weakness is **understanding unfamiliar phrasing** (the question is not routed to an assessment), not the policy engine,
  the calculations or the verification step. Held-out numerical cases, where wording is simpler, pass 26/26.
No repair was made for this: the held-out wording has been seen only through totals, and any repair would need a new held-out set.
Gemini routed 13 held-out hybrid questions as `assessment` and 10 as `compliance`, and scored 12/24.

## Calculation edge cases
Covered by unit tests rather than this benchmark: missing inputs, zero denominators, negative values, Decimal rounding
(`tests/test_units.py` checks zero denominators, missing inputs and negative equity against exact Decimal strings; the
benchmark's numerical split has 24 ratio and 2 `unavailable` cases per split). A fresh edge-case
sweep across *different reporting periods and inconsistent units* was **not run** in this phase; the data model stores one
currency and millions as the unit, so unit mixing is not a case the system accepts.

## Ablation (components removed): NOT EXECUTED
The workflow has no switch that removes SQL, retrieval, calculation or verification while keeping the rest, and building one
was out of scope. No ablation numbers are reported. What exists instead are the retrieval-component ablation
(`final_rag_benchmark.md`) and the observation above that errors arise before the engines run.

## Reproduce
```bash
python evaluation/independent/run.py --split dev --label rules
python evaluation/independent/policy_metrics.py
```
