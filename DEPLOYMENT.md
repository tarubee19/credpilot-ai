# Deployment

> Step-by-step commands: [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md). This file adds hosting notes.

**Not deployed.** The compose stack was built and reached healthy once on GitHub's Linux runner (CI job `images`, run of
19 December 2026, `/health/ready` answered). It has never been built or run on the development machine (Docker is not
installed there), and the TLS overlay, backup and restore scripts have not been executed.
Expect to fix something on first build.

## 1. Install Docker (your step; not done for you)

Docker Desktop is a large system install that needs WSL2. On this machine C: is tight, so after installing move
the disk image to E: (Settings > Resources > Advanced > Disk image location). In an administrator PowerShell:

```powershell
winget install -e --id Docker.DockerDesktop
```

## 2. Run locally in containers

```bash
cp .env.example .env   # set POSTGRES_PASSWORD (URL-safe), CREDPILOT_JWT_SECRET (32+), CREDPILOT_DEMO_PASSWORD
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 600
curl -fsS http://127.0.0.1:8080/health/ready
docker compose exec backend credpilot ask "What is the revenue of ABC Ltd in 2024?"
docker compose restart && curl -fsS --retry 30 --retry-delay 2 --retry-all-errors http://127.0.0.1:8080/health/ready
```

Tests inside a container (the image has no dev tools or tests, so mount them):

```bash
docker compose exec -T db psql -U credpilot -c "create database credpilot_test"
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests" -u root --entrypoint sh backend -c \
  'pip install -q pytest && CREDPILOT_TEST_DATABASE_URL="${CREDPILOT_DATABASE_URL%/*}/credpilot_test" CREDPILOT_ENV=development pytest -q tests/test_api.py tests/test_workflow.py'
```

Still to verify on first run: image build (especially the OCR libraries), pgvector extension, migrations,
health checks, persistence across restart, graceful shutdown.

## 3. Public HTTPS

On a Linux host with Docker, ports 80 and 443 open and a DNS name pointing at it:

```bash
export CREDPILOT_DOMAIN=credpilot.example.com
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait
CREDPILOT_ADMIN_PASSWORD='choose-a-long-one' docker compose exec -e CREDPILOT_ADMIN_PASSWORD backend \
  credpilot create-admin --org "Your Org" --email you@example.com
```

The overlay turns demo seeding off. Seeding creates accounts that share one password; do not use it in public.

## Backup and restore

```bash
sh scripts/backup.sh                    # database dump + uploaded files under backups/
sh scripts/restore.sh backups/<stamp> --yes   # REPLACES current data
```

Keep `CREDPILOT_JWT_SECRET` with the backup plan: read-only role passwords derive from it. After changing it,
run `docker compose exec backend credpilot ensure-roles`. These scripts have not been run.

## Where to host

Nothing here was signed up for, and current free-tier terms should be read on the provider's own pages.

| Option | Fit | Watch for |
|---|---|---|
| One virtual machine running the compose stack | Simplest: matches what is written here | Memory for OCR and local models; you patch and back it up |
| Container host plus managed PostgreSQL with pgvector (for example Neon or Supabase) | Less to operate | The app creates one read-only role per organisation, so the database account needs `CREATEROLE`; verify that before choosing |
| Free tiers generally | Demo only, synthetic data | Sleeping instances, expiring databases, small memory |

## Settings

| Variable | Production |
|---|---|
| `CREDPILOT_ENV=production` | requires a database URL, a 32+ character secret, explicit CORS origins; hides `/docs` |
| `CREDPILOT_CORS_ORIGINS` | your HTTPS origin |
| `CREDPILOT_LOG_FORMAT=json` | one JSON object per line with request ids |
| `CREDPILOT_VAR_DIR` | persistent volume holding uploaded originals |
| `CREDPILOT_LLM_PROVIDER`, `GEMINI_API_KEY` | from the host's secret store, never in the image |

Health: `/health` (process) and `/health/ready` (database). There is no error-reporting service or metrics;
errors are logged with the request id. Run one API process, or move rate limiting to the proxy.

## Local commands

`credpilot migrate | seed [--reset] | import-sec CIK... | ask "..." | create-admin | ensure-roles | serve`
