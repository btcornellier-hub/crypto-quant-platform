#!/usr/bin/env bash
# Add or replace the Anthropic API key used by the Telegram assistant. The key is typed hidden and stored
# only on this server (/etc/crypto-bot/assistant.json). Run as root:
#   bash /opt/crypto-quant-platform/scripts/set-anthropic-key.sh
set -euo pipefail
SECRET=/etc/crypto-bot/assistant.json
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
[ -s "$SECRET" ] || { echo "Run install-phase5.sh first."; exit 1; }
read -rsp "Paste the Anthropic API key (hidden), then Enter: " KEY; echo
KEY=${KEY//$'\e[200~'/}; KEY=${KEY//$'\e[201~'/}; KEY=$(printf '%s' "$KEY" | tr -d '[:space:]')
CODE=$(curl -s -o /dev/null -w '%{http_code}' https://api.anthropic.com/v1/models -H "x-api-key: $KEY" -H "anthropic-version: 2023-06-01")
[ "$CODE" = "200" ] || { echo "Anthropic rejected that key (HTTP $CODE). Nothing changed."; exit 1; }
TMP=$(mktemp)
jq --arg k "$KEY" '.anthropic_api_key = $k' "$SECRET" > "$TMP"
install -m 400 -o 1000 -g 1000 "$TMP" "$SECRET"
shred -u "$TMP" 2>/dev/null || true
cd /opt/crypto-quant-platform && docker compose up -d --force-recreate assistant >/dev/null
echo "Key saved and assistant restarted. Ask bot B a question to try it."
