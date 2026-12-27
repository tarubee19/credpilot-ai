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

## Reproduce
```bash
python evaluation/independent/paraphrase.py build              # dev half; the held-out half only if evaluation/private/ exists
python evaluation/independent/paraphrase.py run --split dev  --label rules_after
python evaluation/independent/paraphrase.py run --split test --label rules_after   # held-out; totals only; needs the private folder
python evaluation/independent/run.py --split test --label sqlfix --category sql
pytest tests/test_sql_paraphrase.py
```
Raw files: `evaluation/independent/results/para_rules_{before,after}_{dev,test}.json`, `sqlfix_*.json`.
