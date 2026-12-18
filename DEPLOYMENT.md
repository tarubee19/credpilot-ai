# Deployment

**Not deployed. The Docker files have never been built or run** (Docker was not available on the build
machine). Expect to fix something on first build.

## Docker Compose

```bash
cp .env.example .env      # set POSTGRES_PASSWORD, CREDPILOT_JWT_SECRET (32+ chars), CREDPILOT_DEMO_PASSWORD
docker compose up -d --build --wait
curl http://127.0.0.1:8080/health/ready
```

Open http://127.0.0.1:8080. Use a URL-safe `POSTGRES_PASSWORD` (it is placed in a connection URL).
The backend migrates on start and seeds demo data unless `CREDPILOT_SEED_DEMO=false`.

The database user needs `CREATEROLE` and permission to create the `vector` extension. The compose user is a
superuser; on managed PostgreSQL, grant those explicitly.

Redis and Celery are not used.

## Local commands

| Task | Command |
|---|---|
| Migrate | `credpilot migrate` |
| Seed | `credpilot seed` (`--reset` deletes all data first) |
| Ingest SEC data | `credpilot import-sec CIK...` |
| Ask | `credpilot ask "..."` |
| Tests | `pytest` |
| Benchmark | `python evaluation/generate_benchmark.py && python evaluation/run_eval.py` |

## Before any real deployment

1. Run CI and the compose stack; fix what they find.
2. Set `CREDPILOT_SEED_DEMO=false` and create real users (there is no user API yet).
3. Terminate TLS, restrict CORS, add a content security policy.
4. Back up PostgreSQL; ship logs; monitor `/health/ready`.
5. Run one API process, or move rate limiting to the proxy.
6. Read the gaps in [SECURITY.md](SECURITY.md).
