#!/bin/sh
set -e
credpilot migrate
# Demo accounts share one password; they have no place in production unless asked for.
if [ "${CREDPILOT_SEED_DEMO:-false}" = "true" ]; then
  credpilot seed
fi
# The API port is only published to the frontend proxy, so its forwarded headers are trusted.
exec uvicorn credpilot.api.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
