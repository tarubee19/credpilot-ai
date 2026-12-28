# Repository audit

Written 2026-12-28 from the working tree and `git`, before any change in this phase.

## Git state
| Item | Value |
|---|---|
| Branch | `dev` (local); also local `backup/dev-before-heldout-scrub` |
| Remote | `origin` = https://github.com/tarubee19/credpilot-ai (only `dev` exists there, at `0c35edb`) |
| Local `dev` | 6 commits ahead of `origin/dev`, 0 behind (`67f30bd` at the start of this phase) |
| Pushed since `0c35edb`? | **No.** `git ls-remote --heads origin` lists only `dev` at `0c35edb`, so none of the six rewritten commits is on GitHub |
| Working tree at start | clean except one untracked local file, `evaluation/independent/results/gemini_test_partial.json` (not intended for publishing) |
| Author identity | all commits use the same author as the earlier pushed commits (the university e-mail address, accepted earlier) |

The six local commits (after the held-out scrub): `65bdf95`, `8e622c5`, `fb92a58`, `162c541`, `07a1373`, `67f30bd`.

## Private held-out benchmark
| Check | Result |
|---|---|
| `evaluation/private/` is git-ignored | yes (`.gitignore:27`) |
| Anything under `evaluation/private/` tracked | 0 files |
| Held-out questions, answers or wording in tracked files | none found (searched the six commits for distinctive held-out phrases) |
| Public generator reveals held-out wording | no: `paraphrase.py` holds the dev wording only; the held-out wording is loaded from the private folder |
| Private copy still reproduces the manifest hash | yes: `build` regenerates a byte-identical file (`fa4d7bbc…`), and the held-out run reports the same result (below) |
| Clean checkout without the private folder | `build` makes the dev half and keeps the held-out hash; `run --split test` stops with "the held-out split is private and not on this machine" (both executed) |
| Backup branch | local only, contains the pre-scrub key, **must not be pushed** (the remote has no such branch) |

Remaining disclosure, accepted earlier: the held-out half's aggregate results (totals, per-type pass counts, failure kinds) and the
manifest hash are public; the v1.0 held-out set (`data/test.json`) was published in the first push.

One weakness remains: the seed (5521) is public, but the held-out wording is not, so the questions cannot be regenerated from it.

## Provenance inconsistencies found
- Raw result JSON files record the commit as `65bdf95-dirty`, `0c35edb`, or similar. `-dirty` means "that parent plus uncommitted work later
  committed as `8e622c5`". They were produced by the code now in the repository; the raw files are left unchanged on purpose.
- `docs/E2E_RESULTS.md` named the pre-rewrite hash `d035448`, which no longer exists. It is regenerated at the final clean commit (see
  `final_regression_results.md`).
- One re-run of the held-out paraphrase benchmark gave 113/114 SQL validity and one failure counted as `error` instead of `wrong_result`;
  two other runs matched the original exactly (58/114, validity 1.0). Pass counts were identical in all three runs. See `final_sql_benchmark.md`.
- The automated workflow time in the earlier timing run (median 0.82 s) was about 11 times the two runs repeated in this phase (median 0.07 s).
  The earlier run was probably slowed by other work on the same machine, but that was not verified. See `final_workflow_timing.md`.

## GitHub CI
The only remote run (`50523583534`, commit `0c35edb`, 2026-12-19) failed: frontend, security and Docker image jobs passed, the backend job
failed at the Ruff step (an import-order error hidden locally by a PyPI package named `build`). The fix is in local commit `8e622c5` and is
not on GitHub, so **remote CI is still red and has not been re-run**. Local lint passes on a clean `git archive` copy with Ruff 0.17.8.

## Layout inventory
`backend/credpilot` (API, agents graph, sql, rag, finance, policy, documents, llm, security), `migrations`, `frontend`, `evaluation`
(benchmarks, ablation, ocr, e2e, timing, independent/, public/), `tests` (13 test files), `scripts`, `docs`, `reports`, `docker-compose*.yml`
and Dockerfiles, `.github/workflows`. Tool and runtime state (`.venv`, `.tools`, `var`, `evaluation/cache`) is git-ignored. The nested
`credpilot-ai/` folder is an unrelated empty clone and was left alone.
