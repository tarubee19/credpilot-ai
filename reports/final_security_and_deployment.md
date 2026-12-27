# Security, CI and deployment

## GitHub CI (first run, commit `0c35edb`, run 50523583534, read through the public API; logs not readable without a token)
| Job | Result | What it covers |
|---|---|---|
| frontend | **passed** | `npm ci`, lint, type check, build |
| security | **passed** | secret scan, `pip-audit`, `npm audit --audit-level=high` |
| images | **passed** | `docker compose up --build --wait` and a request to `/health/ready` on GitHub's Linux runner |
| backend | **failed at "Run ruff check ..."** | the remaining steps (mypy, pytest with PostgreSQL, wheel build, e2e, benchmark) did not run |
| live-llm | skipped | opt-in |
So Docker Compose **has been built and started healthy on a Linux runner** (not on this machine, and without the HTTPS overlay,
backup/restore or persistence checks). The earlier statement "never run" is out of date; see the documentation updates.

**Cause of the lint failure, reproduced and fixed locally:** in a clean checkout, `evaluation/independent/run.py` had an
import-order error (rule I001). It was invisible in the working folder because that environment has a PyPI package named
`build` that changes how Ruff classifies the benchmark's own `build` module. Fixed with an explicit suppression; verified by
running Ruff on a clean copy of the working tree (passes). **This is a local fix, not pushed**, so the remote run is still red.
The remaining backend steps have not run on Linux and could surface further failures.

## Local checks (this phase)
See `FINAL_PROJECT_COMPLETION_REPORT.md` for the full regression results.

## Security tests that exist and pass (functional tests, not an audit)
SQL: hostile statements, stacked statements, schema escapes and reader-role escape attempts rejected (e2e #13, `test_workflow.py`,
`test_units.py`); read-only role; statement timeout; row limit. Isolation: another organisation gets 404 on company, workflow,
document and question, and shared documents 0 (e2e #12, `test_accounts.py`). Documents: prompt-injection text is flagged and
excluded from evidence (`test_prompt_injection_is_excluded`); restricted documents hidden from users without permission; the approval gate for uploads
(e2e #10). Secrets: `scripts/check_secrets.py` clean over 204 files (and CI's security job passed on GitHub); no key in history.
Dependencies: `pip-audit` and `npm audit` passed in GitHub's security job.

## Not done
Docker on this machine (Docker is not installed); HTTPS overlay, backup/restore and persistence in containers (scripts exist,
never run); deployment (no host, domain or approval). No formal security audit or penetration test is claimed.
