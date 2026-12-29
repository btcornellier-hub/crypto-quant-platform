#!/usr/bin/env bash
# Trend scout (news + CoinGecko trending + optional Reddit, verified against Kraken/Coinbase market data).
# Research alerts only; it never trades. Safe to re-run.
#   git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-scout.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
mkdir -p secrets_scout && chown 1000:1000 secrets_scout && chmod 700 secrets_scout
echo "==> Rebuilding the risk/market image (adds the safe XML parser), ~1-2 minutes"
docker compose build risk >/dev/null
echo "==> Restarting the market monitor and risk engine (the scout runs its first pass now)"
docker compose up -d --force-recreate risk market >/dev/null
for i in $(seq 1 36); do [ -s risk_state/scout.json ] && break; sleep 5; done
if [ -s risk_state/scout.json ]; then
  jq -r '"Scout ran at \(.ran_at): \(.headlines_24h) headlines in the last 24h; alerts sent: \(.alerts_sent | if length==0 then "none" else join(", ") end); sources failed: \(.sources_failed | if length==0 then "none" else join(", ") end)"' risk_state/scout.json
else
  echo "Scout has not finished its first pass yet; check again in a few minutes: jq . risk_state/scout.json"
fi
docker compose ps --format '{{.Name}}: {{.Status}}' | grep -E "risk|market"
echo "DONE. The scout runs every 10 minutes. Alerts arrive in Telegram. Optional Reddit: bash scripts/set-reddit-key.sh"
