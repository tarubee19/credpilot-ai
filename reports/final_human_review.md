# Human-in-the-loop review

## The 109-case queue is not a list of runtime review cases
`evaluation/independent/review_queue.csv` is a **ground-truth audit**: 5 disputed cases (the application and expected answer
disagreed on dev or validation) and 104 seeded spot-checks (5 per category per split), each to be marked correct / wrong /
ambiguous by a person. Composition: 36 dev, 38 validation, 35 held-out; categories sql, rag, numerical, hybrid, temporal, conflict,
abstention. **No row has a reviewer, verdict or notes; no human review has taken place.** I did not fill any in. The file is
review-ready, and the held-out rows carry no application answer, so reviewing them cannot be used to tune.
Your list of error categories (unsupported answer, incorrect citation, uncertain routing, and so on) therefore cannot be applied
to this file; applying it to runtime outputs would need a review log, which the application keeps only as a note on the answer.

## Workflow verification (existing tests, all passing in the last full run)
| Property | Evidence |
|---|---|
| Checkpoint created and the run pauses before review | `test_human_review_interrupts_and_resumes_from_checkpoint`; e2e #11 `first=awaiting_review` |
| Resumes from the stored state | same tests; `resumed=answered` |
| Review state survives a restart | e2e #15: paused review resumed after a server restart |
| No duplicate execution | e2e #11 `replay=409`; `test_review_cannot_be_replayed` (the pending state is claimed atomically) |
| A viewer cannot decide | e2e #11 `viewer=403` |

## What the review mechanism is (accurate description)
Review is **advisory**. A reviewer's decision is appended to the answer as a note; a "reject" still leaves the workflow's
status as `answered`. It is not an approval gate, and the reviewer who started a run can decide it (no separation of duties).
This is recorded in `docs/LIMITATIONS.md`. Nothing here should be described as "enforced human approval".
Not done: an audit-history table beyond the stored note; a measure of how often review changed an answer.
