# Manual review reduction

## Result: **NOT MEASURED — do not use in the CV**
The bullet "cutting manual review by X%" compares human effort before and after. Neither side exists as data: there is no
baseline of human review steps or minutes per case, and no analyst used the system. Review effort cannot be derived from
benchmark pass rates, and a benchmark pass rate is not a reduction in anyone's work.

## What is measurable and was measured (not a substitute)
These describe whether the system hands work to a person when it should and avoids doing so when it can:
| Measure (held-out, rule mode unless stated) | Result |
|---|---|
| Unsupported or out-of-scope questions correctly declined (abstention) | 16/22 rules; 22/22 Gemini |
| Policy findings produced that were wrong | 0 of 43 (precision 1.00) |
| Policy findings **not produced** (would need manual work) | 86 of 129 (67%) |
| Conflicts reported that were not real | 0 (no false positives); 11 of 20 expected found |
| Claims passing quote and figure verification | 100% of 24 (rules) |
Reading: the system rarely produces a wrong policy finding but, on unfamiliar wording, often produces none, so on held-out
wording it would *not* have saved the review it was meant to save. Incorrectly skipping review (a wrong finding) was not observed.

## How to measure it properly
Define the steps (document lookup, figure retrieval, ratio calculation, policy comparison, citation check, correction). For a
fixed set of cases, have a person do them without the tool and with it, recording steps and minutes per case, cases needing
correction, and cases correctly escalated. Reduction % = (baseline − with-tool) / baseline × 100, reported with correctness
(a skipped but necessary review counts as a failure). The timing template in `evaluation/results/` can be extended for this.
