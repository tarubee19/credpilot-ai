#!/bin/sh
# Back up the compose deployment: database dump plus uploaded files.
#   sh scripts/backup.sh [directory]
# The two archives contain all customer data: store them encrypted and restrict access.
set -eu
out="${1:-backups}/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$out"
docker compose exec -T db pg_dump -U credpilot --format=custom credpilot > "$out/database.dump"
docker compose exec -T backend tar -C /app/var -czf - . > "$out/files.tar.gz"
echo "written to $out"
