#!/usr/bin/env bash
# Switch the live micro-pilot OFF: stop new trades, sell open positions at market, stop the live bot.
# No authenticator code needed (it only reduces risk). Run as root:
#   bash /opt/crypto-quant-platform/scripts/live-off.sh
set -uo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
U=$(jq -r '.api_server.username' user_data/config.private.json); P=$(jq -r '.api_server.password' user_data/config.private.json)
API=http://127.0.0.1:8083/api/v1
echo "==> Stopping new trades and closing open positions"
curl -fsS -u "$U:$P" -X POST "$API/stopentry" >/dev/null && echo "new trades stopped" || echo "could not reach the live bot"
curl -fsS -u "$U:$P" -X POST "$API/forceexit" -H 'Content-Type: application/json' -d '{"tradeid":"all","ordertype":"market"}' >/dev/null \
  && echo "sell orders sent" || echo "no positions or bot unreachable"
sleep 30
curl -fsS -u "$U:$P" "$API/status" | jq -r 'if length==0 then "no open positions" else "STILL OPEN: \(map(.pair)|join(", "))" end' || true
docker compose --profile live rm -sf freqtrade-live
rm -f risk_state/live.enabled
echo "Live bot stopped. Check Kraken for any open orders. For a full lock-down, delete the API keys on Kraken."
