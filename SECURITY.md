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
| Credentials | scrypt password hashes; signed expiring tokens; 10 login attempts/minute/client |
| Replayed review | The pending state is claimed atomically (`test_review_cannot_be_replayed`) |
| Secrets in Git | `.env`, `var/`, keys ignored |

## Known gaps

- The injection filter is a short pattern list and is easy to evade. It is one layer; the structural controls
  above matter more.
- If the SQL validator were bypassed, the reader role could still call functions such as `pg_sleep` (bounded
  by timeout), change its own session settings, and create temporary tables.
- Reader role passwords derive from the JWT secret; rotating it requires re-running `seed` or
  `ensure_reader_role` for each organisation.
- Rate limiting is in memory and per process.
- The web token is in `sessionStorage`, readable by any script injected into the page. No CSP is set.
- No token revocation, password change, MFA or account lockout; no user management API.
- No TLS in the compose file (it binds to localhost). Put a TLS proxy in front before exposing it.
- Uploaded files are not virus-scanned; PDF parsing of hostile files relies on PyMuPDF.
- Questions and verified statements are sent to the model provider when one is configured; document text is
  not, but statements may quote it. Do not enable a provider for confidential data without approval.
- Dependencies are lower-bounded, not locked (Python). The frontend has a lockfile.
