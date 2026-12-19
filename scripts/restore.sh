#!/bin/sh
# Restore a backup made by backup.sh. This REPLACES the current database and files.
#   sh scripts/restore.sh <backup-directory> --yes
set -eu
dir="${1:?backup directory}"
[ "${2:-}" = "--yes" ] || { echo "this overwrites current data; repeat with --yes"; exit 1; }
docker compose stop backend frontend
docker compose exec -T db pg_restore -U credpilot --clean --if-exists --no-owner -d credpilot < "$dir/database.dump"
docker compose run --rm -T --no-deps --entrypoint sh backend -c "tar -C /app/var -xzf -" < "$dir/files.tar.gz"
docker compose up -d --wait
# Reader roles live outside the database dump; reseeding them is required on a new server.
docker compose exec -T backend credpilot ensure-roles
