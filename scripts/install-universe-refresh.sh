#!/usr/bin/env bash
# Monthly automatic coin-list refresh (decision D24). Safe to re-run.
#   bash /opt/crypto-quant-platform/scripts/install-universe-refresh.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
grep -q '"dry_run": true' user_data/config.vb.json || { echo "SAFETY STOP: dry_run is not true."; exit 1; }
F=risk_state/universe.dynamic.json
if [ ! -s "$F" ]; then          # the challenger bot needs this file to exist before it starts
  echo '{"pairs": [], "refresh_period": 3600, "meta": [], "updated_at": "1970-01-01T00:00:00+00:00"}' > "$F"
  chown 1000:1000 "$F" && chmod 644 "$F"
fi
echo "==> Restarting the market monitor (runs the first refresh now; ~1 minute)"
docker compose restart market
for i in $(seq 1 30); do grep -q '"updated_at": "19' "$F" || break; sleep 5; done
echo "Extra coins this month: $(jq -r '.pairs | if length==0 then "none" else join(", ") end' "$F")"
echo "==> Restarting the challenger bot to load them"
docker compose restart freqtrade-vb
sleep 40
docker compose logs --tail 300 freqtrade-vb 2>/dev/null | grep "Whitelist with" | tail -1 | cut -c1-110 || true
echo "DONE. Refreshes run automatically on the 1st of each month; bot B tells you what changed."
