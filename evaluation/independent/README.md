# Independent benchmark (version 1.0)

489 cases over a second fictional world (26 companies, its own policies, dates, thresholds and document
wording), built so the application is not scored on the data and phrasing it was developed against.

| Category | Dev | Validation | Test |
|---|---|---|---|
| Text-to-SQL | 51 | 27 | 51 |
| Document retrieval and answers | 39 | 22 | 39 |
| Numerical | 26 | 14 | 26 |
| Hybrid (policy compliance) | 24 | 12 | 24 |
| Temporal policy | 22 | 11 | 22 |
| Conflicts | 9 | 6 | 9 |
| Abstention | 22 | 11 | 22 |

```bash
python evaluation/independent/build.py --check      # rebuild, re-verify and compare hashes
python evaluation/independent/run.py --split dev --label baseline
```

## Provenance and verification
- World seed 90210, sampling seed 7712. Questions come from hand-written templates; **no language model**
  wrote questions or answers. Splits use different wordings.
- SQL: the expected rows are computed in Python and must match a separately written query on the base tables.
- Documents: each quote must be found in the named document version after ingestion; the chunk index, page,
  section and quote hash are recorded.
- Figures, policy statuses and policy versions come from `truth.py`, which imports none of the application's
  calculation, policy or temporal code.
- **No case has been manually reviewed by a person.**

## Judgement calls a reviewer should check
- A rule written for one industry replaces the general rule for that industry only.
- A value that passes the policy but not a stricter risk guideline is `requires_review`.
- A general threshold question ("the minimum current ratio") expects the general rule, not the construction one.
- Every company has the guideline/policy and unapproved-draft conflicts; all listed conflicts must be reported.

## Limits
- The same developer wrote the application and these templates, so the test split is **not blind**. It is
  protected only by never writing its per-case results (`run.py`) and by not tuning on it.
- Documents are short and clean, so retrieval is easier than on real filings.
- Companies and figures are invented; scores say nothing about real-world credit accuracy.
