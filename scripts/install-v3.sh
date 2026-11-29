#!/usr/bin/env bash
# Protocol v3 rollout: risk per trade 1% (limits v3, you approve with your authenticator code) and the
# 23-coin universe for the paper challenger + market monitor. Safe to re-run.
#   bash /opt/crypto-quant-platform/scripts/install-v3.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
for c in user_data/config.json user_data/config.vb.json; do
  grep -q '"dry_run": true' "$c" || { echo "SAFETY STOP: dry_run is not true in $c"; exit 1; }
done
echo "==> 1/3 Restarting the market monitor (23 coins) and the challenger bot (v1.1, 23 coins)"
docker compose restart market freqtrade-vb risk assistant
sleep 20
echo "==> 2/3 Approve risk limits v3 (risk per trade 0.75% -> 1%; all other limits unchanged)"
for i in 1 2 3; do
  read -rp "Enter the current 6-digit code from 'crypto-bot approvals': " CODE
  if docker compose exec -T risk python -m cqp.cli approve-limits --code "$CODE" --note "v3: 1% risk per trade (D22)"; then
    break
  fi
done
echo "==> 3/3 Checking (about a minute)"
sleep 60
docker compose exec -T risk python -m cqp.cli status
docker compose logs --tail 200 freqtrade-vb 2>/dev/null | grep -m1 "Whitelist with" | cut -c1-120 || true
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
echo "DONE. In Telegram (bot B) send /status."
