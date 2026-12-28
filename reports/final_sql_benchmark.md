# Text-to-SQL evaluation

## What was measured
Two different things, kept apart:
1. **Rule-based parser** (the offline generator, `sql/rules_generator.py`): the generalisation gap, and a repair attempt.
2. **Gemini** (`gemini-3.5-flash-lite`): the model writes the SQL; results from the live run (no new requests were sent in this phase).

Safety is unchanged: the SQL AST validator (SQLGlot), table and column allow-list, per-organisation read-only role over the
`analytics` views, statement timeout and row limit. Existing tests reject `DROP`, `DELETE`, multiple statements and escapes.

## Why the held-out score was low
The baseline failed 45 of 114 paraphrase-dev questions (by type: superlative 9, lookup 6, change 6, unsupported 6, top-N 5,
aggregate 5, group 3, rating 3, watchlist 2). Reading them, the causes were:
- **Schema linking / terminology** (the largest group): business wording not mapped to a column, such as "bottom line",
  "profit for the year", "cash flow from operations", "capital spending", "stock held". The parser answered "I cannot map this".
- **Column names read as operators**: "total sales" and "total borrowings" were summed as aggregates, and "bottom line" was
  read as a bottom-N ranking.
- **Missing question patterns**: "who ...", "went up", "industry breakdown", "credit grade", a watchlist question without the
  word "loan", "the 3 companies".
- **Requests that must not be answered** were answered with an unrelated query (writes such as "Delete ...", "Set ... to 5",
  and subjective ones such as "Which company is the best?" returned every company or a lookup). Fixed with a guard.
- **A query error**: a company name containing an industry word ("... Construction") added an `industry` filter to a table
  with no such column.
No failure came from the validator, the executor or the database role.

## Paraphrase benchmark (new, version 1.1)
`evaluation/independent/paraphrase.py`: same fictional world and the independent ground truth (`truth.py`), new wording,
114 questions per half (102 answerable over 10 question types, 12 that must be declined). The held-out half was written first,
frozen with a hash (`data/para_manifest.json`) and its per-case results are never written. **The held-out questions, expected
answers and wording are not published**: they are kept in the git-ignored `evaluation/private/` on the author's machine, so no one
can tune against them. The public repository has the generator for the dev half, the question counts per type, the manifest
(sizes and SHA-256 of both halves) and the aggregate held-out results. The held-out half cannot be re-run from a fresh clone; a
reviewer who needs it should ask the author for the private folder and check it against the manifest hash.

| Rule-based parser | Before repair | After repair |
|---|---|---|
| Paraphrase **dev** (used to repair) | 69/114 = 60.5% (95% CI 51.4–69.0%) | **114/114** = 100.0% (95% CI 96.7–100.0%) |
| Paraphrase **held-out** (frozen) | 57/114 = 50.0% (95% CI 41.0–59.0%) | **58/114** = 50.9% (95% CI 41.8–59.9%) |
| Held-out: unsupported requests declined | 12/12 | 12/12 |
| Held-out: SQL valid (executed or cleanly declined) | 0.9912 | 1.0 |
| Held-out: table linking (answerable) | 0.5 | 0.5098 |
| Original v1.0 test split (SQL, 51) | 17/51 | 21/51 |
| Original v1.0 dev / validation (SQL) | 51/51, 27/27 | 51/51, 27/27 (no regression) |

**Reading it.** The repairs fixed every failure on the set they were made on (114/114, which is a tuned figure and is not
a result). They did **not** transfer: the frozen held-out half moved from 57 to 58 of 114. A keyword parser cannot be
repaired against one author's vocabulary and expected to cover another's; the new words are different again. Table linking
on the held-out half is 51% (answerable questions only).

Disclosure: my first run printed per-subtype totals for the held-out half, so I knew roughly where it was weak. I did not
look at any held-out case and made repairs from the dev failures only, but the totals were visible. Those held-out wordings
and the v1.0 test wordings are also readable in the source, so both are now spent as unseen sets. A further claim needs a
newly written set.

## Gemini (live, rule parser not used)
| Split | Cases | Correct |
|---|---|---|
| v1.0 dev | 51 | 28 (26 cases had a failed call and were not retried) |
| v1.0 held-out test | 51 | **31 = 60.8% (95% CI 47.1–73.0%)** against 21 for the rule parser |
| Spider 1.0 dev sample (external) | 50 | 39 = 78.0% (95% CI 64.8–87.2%) (result-set match on SQLite, own adapter) |
The paraphrase set was **not** run with Gemini: that needs about 114 further requests, beyond the 775-request cap you set (44
left). Gemini errors on the held-out split are not itemised, to keep that split unspent.

## Not claimed
The 1,034 Spider gold queries executing is a test of the adapter, not of any model. Only the 50-question sample was run with a
model. Spider's official exact-match score was not computed.

## Re-verification on 2026-12-28 (commit `67f30bd`, no code change in between)
| Benchmark | Mode | Earlier | Re-run | Raw file |
|---|---|---|---|---|
| v1.0 development, SQL | rules | 51/51 | 51/51 | `recheck_dev.json` |
| v1.0 validation, SQL | rules | 27/27 | 27/27 | `recheck_validation.json` |
| v1.0 held-out, SQL | rules | 21/51 | 21/51 | `recheck_test.json` |
| paraphrase development | rules | 114/114 | 114/114 | `para_recheck_dev.json` |
| paraphrase **held-out** (private copy on this machine) | rules | 58/114 | 58/114 in all three runs | `para_recheck_test.json`, `para_recheck2_test.json` |
| v1.0 held-out, SQL | Gemini | 31/51 (60.8%) | not re-run (needs requests; no new live requests were sent) | `gemini_test.json` |
| Spider dev sample | Gemini | 39/50 (78%) | not re-run, same reason | `public/results/spider_50.json` |

The Gemini and Spider values were checked against the raw files (31 of 51 with `execution_accuracy` 0.6078; `result_set_accuracy` 0.78 over 50).
The held-out paraphrase run was executed after the code was frozen and was not used to change anything. One of the three held-out runs
counted one failure as `error` (SQL validity 113/114) instead of `wrong_result`; the other two matched the original exactly. The pass count was 58 each
time; the cause of the single differing run was not investigated, because that would mean reading held-out failures.

## Four different things the numbers measure
The benchmark stores the expected result rows, not a reference SQL text, so **exact SQL match is not measured** (many different queries
return the same rows). What is measured, per held-out paraphrase run (rules, 114 questions):

| Measure | Definition | Value |
|---|---|---|
| Execution success (SQL validity) | SQL produced and ran without error / questions that should be answered, plus declines | 114/114 (1.0) in two runs, 113/114 in one |
| Table linking | answerable questions whose query used the expected view / answerable questions | 0.51 (52/102) |
| Result correctness | returned rows equal the independently computed expected rows (answerable) | 46/102 = 45.1% |
| Correct decline | unsupported questions that returned no figure | 12/12 |
| Overall | result-correct answers plus correct declines / all | 58/114 = 50.9% (95% CI 41.8-59.9%) |

On the v1.0 split, `answered` and `execution_accuracy` are both 0.412 for rules (21/51): every answered query was also correct, and 30 were not
answered at all. For Gemini, `answered` is 1.0 and `execution_accuracy` 0.608, so the model always answered but was wrong on 20 of 51.
"Semantic correctness" beyond matching rows is not separately measurable here; matching the independent ground truth is the criterion.

## Error categories
Per-case failures are written for the development half only (held-out per-case results are never written, by design), so the breakdown is
for the **baseline parser on the 114 development questions: 45 failures**, classified by reading the generated SQL (that file is public):

| Category (requested list) | Count | Detail |
|---|---|---|
| No SQL produced: the wording was not recognised (counts as unsupported or ambiguous) | 31 | superlative 9, lookup 6, aggregate 5, topN 3, rating 3, group 2, watchlist 2, change 1 |
| Incorrect aggregation or limit | 4 | top-3 questions returned `LIMIT 1` (2); a group-by-industry question returned one total (1); a change question returned a total (1) |
| Incorrect filter or comparison | 2 | "went up/fell ... versus" returned both years with no comparison |
| Wrong table or column | 2 | change questions returned the company list |
| Write or opinion request answered with a read query (no write happened; only SELECT can run) | 6 | "Delete", "Set" (4) and "Which company is best?" (2) |
| Wrong join, date handling, SQL safety rejection, runtime failure | 0 | none among these 45 |

On the held-out paraphrase half only the kinds are known: 50 no SQL, 6 wrong result, 0 error, 0 unsupported answered (in the second and
third run; the first re-run: 50, 5, 1, 0). By type, held-out rule results: lookup 22/30, aggregate 7/10, superlative 4/14, group 3/6, loan balance
3/6, rating 3/6, top-N 2/8, change 0/8, ratio filter 0/12, watchlist 2/2, unsupported 12/12. For the live model, no per-case category data was
kept for the held-out split, so Gemini errors cannot be categorised without reading that split.

## Rejection of unsafe and unsupported requests
| Test | Result |
|---|---|
| Unsupported or write questions, paraphrase development (after repair) | 12/12 declined |
| Unsupported or write questions, paraphrase held-out | 12/12 declined |
| Abstention questions, v1.0 held-out | 22/22 with Gemini; 16/22 with rules |
| Hostile SQL sent directly to the executor (DROP, DELETE, multiple statements, non-allowed schema) | refused 3/3 (e2e scenario 13); validator tests in `tests/test_units.py`; earlier report: 20/20 rejected |
| "Drop the loans table", "Delete all financial statements" through the workflow | nothing generated or run, data unchanged (e2e 13) |
| Forecast and opinion requests | declined by the rule parser (`tests/test_sql_paraphrase.py`); the model path is covered by the abstention results above |

Database permissions, not the validator alone, are the boundary: the query runs under a read-only role that can see only the `analytics` views.

## Biggest remaining weaknesses
1. Vocabulary: the rule parser returns nothing for 50 of 56 held-out failures. Repairs found from development wording do not transfer to new
   phrasing (development 69 to 114 of 114, held-out 57 to 58 of 114).
2. Questions with a comparison (change over time, ratio thresholds): 0 of 20 held-out paraphrase cases.
3. The live model is stronger on wording (60.8% against 41.2% on the same 51) but wrong on about 4 in 10, and it was run once.
4. Any further claim needs a **new** held-out set: both the v1.0 test wording and the paraphrase held-out wording are now used up.

## Reproduce
```bash
python evaluation/independent/paraphrase.py build              # dev half; the held-out half only if evaluation/private/ exists
python evaluation/independent/paraphrase.py run --split dev  --label rules_after
python evaluation/independent/paraphrase.py run --split test --label rules_after   # held-out; totals only; needs the private folder
python evaluation/independent/run.py --split test --label sqlfix --category sql
pytest tests/test_sql_paraphrase.py
```
Raw files: `evaluation/independent/results/para_rules_{before,after}_{dev,test}.json`, `sqlfix_*.json`.
