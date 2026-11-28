#!/usr/bin/env bash
# Nightly backup of the platform database and each bot's trade history. Run by cron (04:15 UTC).
# Copies are kept on the server for 14 days; weekly droplet backups keep them off-server.
set -euo pipefail
REPO=/opt/crypto-quant-platform
DEST=/var/backups/crypto-bot
STAMP=$(date -u +%Y%m%d-%H%M)
mkdir -p "$DEST" && chmod 700 "$DEST"
cd "$REPO"
docker compose exec -T postgres pg_dump -U cqp -d cqp --format=custom > "$DEST/cqp-$STAMP.dump"
for db in user_data/*.sqlite; do
  [ -f "$db" ] || continue
  sqlite3 "$db" ".backup '$DEST/$(basename "$db" .sqlite)-$STAMP.sqlite'"
done
find "$DEST" -type f -mtime +14 -name '*-2*' -delete
SIZE=$(du -sh "$DEST" | cut -f1)
echo "$(date -u) backup ok ($SIZE total)"
