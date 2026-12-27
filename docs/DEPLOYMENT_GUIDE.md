# CredPilot AI: deployment guide

**Status: not deployed.** Commands are checked against the repository's files. Labels:

- **Verified:** run on the Windows development machine.
- **UNVERIFIED:** written and read through, never executed. (Exception: the base Docker Compose stack was built and
  started healthy once in GitHub CI; it has not been run on the development machine.)

## Prerequisites

Python 3.11 or later (3.13 used here), Node 20 or later (22 used here), Git. For containers, Docker with
Compose. For an external database, PostgreSQL 16 with pgvector.

## Local development (Verified on Windows)

```bash
python -m venv .venv
source .venv/Scripts/activate          # PowerShell: .\.venv\Scripts\activate   Linux: source .venv/bin/activate
pip install -e ".[dev,llm,local-models,embedded-db,ocr]"
cp .env.example .env                   # keep CREDPILOT_LLM_PROVIDER=mock to use no model
credpilot seed                         # migrates, then loads synthetic data
credpilot serve                        # http://127.0.0.1:8000, API docs at /docs
```

Second terminal:

```bash
cd frontend
npm ci
npm run dev                            # http://localhost:5173
```

Demo accounts `admin@demo.local`, `analyst@demo.local`, `viewer@demo.local`; the password is
`CREDPILOT_DEMO_PASSWORD` or the generated `var/demo_password.txt`.

## Database

With `CREDPILOT_DATABASE_URL` empty, an embedded PostgreSQL starts under `var/pgdata` (development only).

For your own server (**UNVERIFIED** outside the CI definition):

```bash
CREDPILOT_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/credpilot
```

The account needs `CREATEROLE` (the application creates one read-only role per organisation) and the right to
run `create extension vector`, which the first migration does.

## Migrations: run before starting the application

```bash
credpilot migrate
```

Required on a new database and after every upgrade when you start the API yourself. `credpilot seed` and the
container entrypoint do it for you. `credpilot serve` does not.

## Environment variables

See [.env.example](../.env.example) and [Technical design](TECHNICAL_DESIGN.md#configuration). In production
you must set `CREDPILOT_ENV=production`, `CREDPILOT_DATABASE_URL`, `CREDPILOT_JWT_SECRET` (32+ characters)
and explicit `CREDPILOT_CORS_ORIGINS`. Keep keys in the host's secret store, never in Git or images.

For a live model, set `CREDPILOT_LLM_PROVIDER` and the matching key. On Gemini's free tier, submitted content
may be used to improve Google's products: use synthetic or public data only.

## Docker (built and started in remote CI; not run locally)

```bash
cp .env.example .env      # set POSTGRES_PASSWORD (URL-safe), CREDPILOT_JWT_SECRET, CREDPILOT_DEMO_PASSWORD
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 600
curl -fsS http://127.0.0.1:8080/health/ready
```

`db` is `pgvector/pgvector:pg16`; `backend` runs migrations and, unless `CREDPILOT_SEED_DEMO=false`, seeds
demo data; `frontend` is nginx on `127.0.0.1:8080`, proxying `/api` and `/health`.

## HTTPS (UNVERIFIED)

On a Linux host with ports 80 and 443 open and a DNS name pointing at it:

```bash
export CREDPILOT_DOMAIN=credpilot.example.com
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait
read -rsp "Admin password: " CREDPILOT_ADMIN_PASSWORD; export CREDPILOT_ADMIN_PASSWORD; echo
docker compose exec -e CREDPILOT_ADMIN_PASSWORD backend \
  credpilot create-admin --org "Your Org" --email you@example.com
```

The overlay adds a Caddy TLS proxy and turns demo seeding off.

## Backup and restore (UNVERIFIED)

```bash
sh scripts/backup.sh                              # database dump and uploaded files under backups/
sh scripts/restore.sh backups/<timestamp> --yes   # REPLACES current data
```

The archives contain all data; store them encrypted. Keep `CREDPILOT_JWT_SECRET` safe with them.

## Troubleshooting

| Symptom | Likely cause and action |
|---|---|
| `/health/ready` returns 503 | migrations not applied: `credpilot migrate` |
| Startup says a secret, URL or origin is required | production validation; set the variable |
| Queries return 503 "Language model unavailable" | key, model or billing state rejected; check `GET /api/llm/status` |
| Reports say DEGRADED | quota, timeout or provider error; rules covered only classification |
| SQL questions fail with a role or password error | `credpilot ensure-roles` (after restore or secret rotation) |
| Upload warns that OCR is unavailable | install the `ocr` extra |
| 429 from the API | in-memory rate limit; see `CREDPILOT_RATE_LIMIT_PER_MINUTE` |
| Frontend "Cannot reach the API" | backend not running on port 8000 |

Run one API process, or move rate limiting to the proxy. Hosting options: [DEPLOYMENT.md](../DEPLOYMENT.md).
