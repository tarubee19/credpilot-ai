# Manual baseline protocol (time saved and manual-review reduction)

Nothing here has been run. No person has filled either sheet, so **no time-saved or review-reduction percentage exists**.

## Time saved (CV bullet 1)
1. Take the 59 tasks in `manual_baseline_template.csv` (the same tasks as the automated timing in `workflow_timing_raw.csv`).
2. Each participant (anonymous id) gets the same source material the system uses (the seeded database export and the
   policy and report documents) and the expected output format. No participant sees the expected answer.
3. They answer each task by hand with a clock, recording start, end, active, waiting and the per-step minutes. Randomise task order
   and let each participant do a different subset; record at least 3 participants and at least 20 tasks each type you will quote.
4. Score each manual answer against the expected output (`answer_correct_vs_expected`). Report correctness next to time.
5. Compute `((median manual minutes - median automated minutes) / median manual minutes) x 100`, with sample size and a
   bootstrap interval. Quote it only for the task types measured. Automated time is `python evaluation/timing.py`.
6. Exclude no task silently: list dropped tasks and why.

## Manual review reduction (CV bullet 4)
A review task is one case where a person must decide whether a computed finding or answer is right.
Use `manual_review_template.csv`. Take a sample of real or synthetic cases NOT from the 109-case answer-verification queue.
Each case is reviewed twice by different people or on different days: once with only source documents (baseline) and once with
the system's answer and evidence (assisted). Record minutes, decision, corrections, wrongly escalated and wrongly auto-resolved.
Reduction in review effort = `(baseline median minutes - assisted median minutes) / baseline median minutes x 100`, reported
with the error counts, because less time is worthless if more wrong answers pass.
