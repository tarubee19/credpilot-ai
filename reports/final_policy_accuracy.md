# Policy evaluation accuracy (rule mode, independent benchmark)

Definition: for each hybrid case the application must produce a status for every policy rule (`compliant`, `non_compliant`,
`requires_review`, `indeterminate`). **Decision-exact** = every rule's status right in a case. **Finding accuracy** = share of
individual rule statuses right (a rule with no finding counts as missing, i.e. wrong). Ground truth: `truth.py`, machine-verified,
**not reviewed by a person**; same author as the application.

| Split | Cases | Decision-exact | Findings | Finding accuracy | Macro F1* |
|---|---|---|---|---|---|
| Dev (tuned) | 24 | 24/24 | 130/130 | 100.0% | 1.00 |
| Validation (tuned) | 12 | 12/12 | 57/57 | 100.0% | 1.00 |
| **Held-out** | 24 | **8/24 = 33.3% (95% CI 18.0–53.3%)** | **43/129 = 33.3% (95% CI 25.8–41.8%)** | 33.3% | 0.6783 |
*over classes that have cases in that split; the held-out split has no `indeterminate` finding.

## Held-out confusion matrix (expected rows, predicted columns)
| | compliant | non_compliant | requires_review | indeterminate | no finding |
|---|---|---|---|---|---|
| compliant (116) | 35 | 0 | 0 | 0 | 81 |
| non_compliant (9) | 0 | 5 | 0 | 0 | 4 |
| requires_review (4) | 0 | 0 | 3 | 0 | 1 |
Per class (held-out): precision 1.00 / 1.00 / 1.00; recall 0.30 / 0.56 / 0.75. **No finding was given the wrong status.**

## What this does and does not support
- It supports: *when the system evaluates a policy rule, it gets the status right* (precision 1.0 on 43 held-out findings) and
  *the rule version and threshold chosen by date are right* (22/22, see `final_temporal_conflict_evaluation.md`).
- It does not support a single "policy evaluation accuracy" of 90% or more on unfamiliar phrasing: the held-out decision-exact
  figure is 33% with rules and 50% (12/24) with Gemini.
- Not measured: indeterminate-class precision and recall on held-out (no cases), cases for unapproved policies or missing
  financial information as separate classes (they surface as `requires_review` / abstentions), and human-review-required as a class.
- Abstention accuracy: 16/22 (rules) and 22/22 (Gemini) on held-out; every unsupported question type tested, including injection,
  was declined by Gemini; rules failed 6.

## Reproduce
`python evaluation/independent/policy_metrics.py` → `evaluation/independent/results/policy_metrics_rules.json`
