# Security

Not audited or penetration-tested. Treat as a demonstration until reviewed.

## Controls, with where they are tested

| Risk | Control |
|---|---|
| SQL writes or reading other tables | One login role per organisation with SELECT on `analytics` views only; views filter on `current_user`, which a query cannot change (`test_reader_role_cannot_escape`) |
| Dangerous SQL from a model | SQLGlot allow-list: single SELECT, listed views and functions, row cap (`test_unsafe_sql_is_rejected`) |
| Runaway queries | Statement timeout on the role and per transaction; row limit; 10 connections per role |
| Cross-organisation access | Every API query filters by `org_id`; foreign ids return 404 (`test_organisation_isolation`) |
| Prompt injection in documents | Flagged passages are excluded from evidence and rule extraction; only approved versions are used; models never get tools that write (`test_prompt_injection_is_excluded`) |
| Malicious uploads changing policy | Uploads are drafts; only an admin approves; approval is never read from file content |
| Invented figures | Numbers come from code; a model narrative with an unknown number is discarded |
| Credentials | scrypt hashes; 12-character minimum; signed expiring tokens; 10 login attempts/minute/client; 15-minute lockout after 5 failures; same message for every failure (`test_accounts.py`) |
| Stolen or stale sessions | Logout, password change, role change and disabling end all sessions (`test_logout_and_password_change_end_old_sessions`) |
| Account administration across tenants | Admins manage only their own organisation; cannot disable or demote themselves |
| Restricted documents | Filtered before retrieval, in listings, passages, originals, conflicts and stored answers (`test_restricted_document_is_invisible_to_other_users`) |
| Hostile or broken files | Extension and content must match; archive expansion, page and size limits; stored under a content hash, never a user-supplied name |
| Internal errors | Generic 500 with a request id; API docs off in production; CSP and framing headers in nginx |
| Secrets in the frontend or Git | `scripts/check_secrets.py` scans tracked files and the built bundle |
| Replayed review | The pending state is claimed atomically (`test_review_cannot_be_replayed`) |
| Provider key exposure | Read server-side only, held as a secret value, never sent to the browser; provider error text is not passed on (`test_key_is_not_exposed`) |
| Silent fallback passed off as a model answer | A missing or rejected key returns 503; transient failures are labelled degraded (`test_llm.py`) |
| Secrets in Git | `.env`, `var/`, keys ignored |

## Known gaps

- The injection filter is a short pattern list and is easy to evade. It is one layer; the structural controls
  above matter more.
- If the SQL validator were bypassed, the reader role could still call functions such as `pg_sleep` (bounded
  by timeout), change its own session settings, and create temporary tables.
- Reader role passwords derive from the JWT secret; rotating it requires re-running `seed` or
  `ensure_reader_role` for each organisation.
- Rate limiting is in memory and per process.
- The web token is in `sessionStorage`, readable by any script injected into the page. The CSP (nginx only)
  reduces that risk but does not remove it.
- No MFA, self-service password reset or per-device sign-out. Lockout lets someone who knows an email lock it.
- Email addresses are unique across organisations, so "address not available" reveals that one exists.
- OCR and PDF parsing run in the API process; a crafted file can consume CPU for minutes.
- Restricting a document does not erase what people already saw or downloaded.
- The base compose file has no TLS (it binds to localhost). `docker-compose.prod.yml` adds a Caddy TLS proxy;
  neither has been run. Stored files and backups are not encrypted by the application.
- Uploaded files are not virus-scanned; PDF parsing of hostile files relies on PyMuPDF.
- In live mode the provider receives the question, your organisation's company names, the analytics schema
  and the verified statements. Statements can quote uploaded documents and include financial figures.
- Gemini's free tier may use submitted content to improve Google's products, with possible human review, and
  its terms say not to submit sensitive, confidential or personal information. Use synthetic or public data.
- A model summary is checked for numbers that are not in the verified statements, **not** for meaning: it
  could misstate which rule passed. It is labelled as model-written; the findings below it are authoritative.
- Dependencies are lower-bounded, not locked (Python). The frontend has a lockfile.

## Known dependency advisory

| Advisory | Package | Status | Why it is accepted |
|---|---|---|---|
| GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940) | Pillow 13.0.0 | no fixed release exists (13.0.0 is the newest) | the flaw is an integer overflow in `ImageMath` divide/modulo on crafted TIFFs; this code base never calls `ImageMath`. CI ignores this one identifier only; remove the exception when Pillow publishes a fix. |
