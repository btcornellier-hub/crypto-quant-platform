#!/usr/bin/env bash
# Switch the PAPER challenger from volume breakout v1.1 to v1.4: same signals, exits, stops and sizing; buy orders rest
# 0.25% below the price for up to 24 hours (maker fee) instead of buying instantly (owner decision D29). No risk-limit
# change, so no authenticator code. Open paper positions are kept and managed by v1.4 (identical exits). Safe to re-run.
#   git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-v14.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
grep -q '"dry_run": true' user_data/config.vb.json || { echo "SAFETY STOP: dry_run is not true in config.vb.json"; exit 1; }
grep -q 'strategy VolumeBreakoutV1_4' docker-compose.yml || { echo "Run git pull first."; exit 1; }
echo "==> Restarting the paper challenger as v1.4"
docker compose up -d --force-recreate freqtrade-vb >/dev/null
docker compose up -d --force-recreate assistant >/dev/null       # picks up the new bot label for reports
sleep 45
docker compose logs --tail 300 freqtrade-vb 2>/dev/null | grep -E "Using resolved strategy|Strategy using unfilledtimeout|Whitelist with|ERROR" | tail -4 | cut -c1-150 || true
docker compose exec -T risk python -m cqp.cli status
echo "DONE. The challenger now places resting limit buys. Telegram alerts still say '🧪 PAPER challenger (volume breakout)'."
