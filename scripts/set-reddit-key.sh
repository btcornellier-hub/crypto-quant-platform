#!/usr/bin/env bash
# Optional: let the trend scout read Reddit. Create a free "script" app at https://www.reddit.com/prefs/apps
# (any name; redirect uri http://localhost:8080), then run this as root. Input is hidden; stored only on this server.
#   bash /opt/crypto-quant-platform/scripts/set-reddit-key.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
read -rp  "Reddit app client ID (the short string under the app name): " ID
read -rsp "Reddit app secret (hidden), then Enter: " SEC; echo
clean() { local v=${1//$'\e[200~'/}; v=${v//$'\e[201~'/}; printf '%s' "$v" | tr -d '[:space:]'; }
ID=$(clean "$ID"); SEC=$(clean "$SEC")
CODE=$(curl -s -o /dev/null -w '%{http_code}' -u "$ID:$SEC" -A "cqp-scout/1.0" -d grant_type=client_credentials https://www.reddit.com/api/v1/access_token)
[ "$CODE" = "200" ] || { echo "Reddit rejected those credentials (HTTP $CODE). Nothing changed."; exit 1; }
mkdir -p secrets_scout
TMP=$(mktemp); jq -n --arg i "$ID" --arg s "$SEC" '{client_id:$i, client_secret:$s}' > "$TMP"
install -m 400 -o 1000 -g 1000 "$TMP" secrets_scout/reddit.json; shred -u "$TMP" 2>/dev/null || true
docker compose restart market >/dev/null
echo "Saved. The scout will include Reddit from its next pass (within 6 hours; restarted now, so within a minute)."
