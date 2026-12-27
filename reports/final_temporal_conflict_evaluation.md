# Policy versioning, temporal reasoning and conflict detection

Reported separately; they are never combined into one percentage. Rule mode, independent benchmark, counts from
`evaluation/independent/results/policy_metrics_rules.json` (aggregates; no per-case output for the held-out split).

## Temporal policy (right version and threshold for a date, or a correct abstention)
| Split | Rule questions | Correct version and threshold | No-rule questions | Correctly abstained |
|---|---|---|---|---|
| Dev | 21 | 21 | 1 | 1 |
| Validation | 9 | 9 | 2 | 2 |
| **Held-out** | 19 | **19** | 3 | **3** |
Held-out: **22 of 22 = 100.0% (95% CI 85.1–100.0%)**. Gemini also scored 22/22 held-out (13/22 on dev, from routing errors).

## Conflict detection (types reported against types expected)
| Split | Cases | Cases with all expected types found | True positives | **False positives** | Missed | Precision | Recall |
|---|---|---|---|---|---|---|---|
| Dev | 9 | 9 | 20 | 0 | 0 | 1.0 | 1.0 |
| Validation | 6 | 5 | 13 | 0 | 1 | 1.0 | 0.9286 |
| **Held-out** | 9 | 5 | 11 | **0** | 9 | **1.0** | **0.55** |
No false conflicts on any split; recall on held-out is 11 of 20 expected types (55%), and 9/9 with Gemini. Misses are again cases
where the question was not recognised as a compliance question, not mis-ranking of documents.

## Lifecycle scenarios already tested (end-to-end, HTTP, rule mode; `docs/E2E_RESULTS.md`, 15/15 at commit `5d589ad`)
Draft has no effect and the analyst gets 403 on approval (#10); effective dates choose version 1.0 then 2.0 (#5); amendments
override base rules and superseded or unapproved versions are listed as not applied (#6); a document figure that disagrees with
the database is reported (#7); a paused review survives a restart (#15). The benchmark's "unapproved draft" conflict appears
in every company's case. Upload date never makes a document authoritative.
Not separately tested: a future-dated amendment that applies only from its date, and documents with missing approval metadata
beyond the draft case. Both are supported by the effective-date filter but have no dedicated scenario; listed as a gap.

## Reproduce
`python evaluation/independent/policy_metrics.py` · `python evaluation/e2e/run.py` · `pytest tests/test_workflow.py`
