#!/usr/bin/env bash
# Phase 2 install: market monitor (Kraken + Coinbase public data, quality checks, regimes, listings)
# and position reconciliation in the risk supervisor. No accounts or keys needed. Safe to re-run.
#   bash /opt/crypto-quant-platform/scripts/install-phase2.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
grep -q '"dry_run": true' user_data/config.json || { echo "SAFETY STOP: dry_run is not true."; exit 1; }
echo "==> Starting the market monitor and restarting the risk supervisor (adds reconciliation)"
docker compose up -d --build risk
docker compose up -d market
docker compose restart risk
echo "==> Waiting for the first market reading (first run downloads ~2 years of daily prices; ~1 minute)"
for i in $(seq 1 24); do
  [ -s risk_state/market.json ] && break
  sleep 5
done
docker compose ps
if [ -s risk_state/market.json ]; then
  docker compose exec -T market python - <<'PY'
import json
s = json.load(open("/risk_state/market.json"))
print(f"\nMarket regime (Bitcoin): {s['market_regime'].get('label')}  | data: {s['mode']}")
for p, v in s["pairs"].items():
    spread = (v["spread_pct"] or 0) * 100
    print(f"  {p:10s} {v['regime']:9s} spread {spread:5.2f}%  problems: {', '.join(v['blocking']) or 'none'}")
PY
  echo "DONE. Market monitor is running."
else
  echo "No market reading yet. Check: docker compose logs --tail 40 market"
fi
