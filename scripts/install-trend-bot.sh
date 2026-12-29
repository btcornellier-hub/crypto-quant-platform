#!/usr/bin/env bash
# Paper bot: trend breakout v3 at 2% risk per trade (owner decision D28). Adds risk limits v4 (a sizing override for
# this paper bot only; loss limits unchanged), which you approve with your authenticator code. Safe to re-run.
#   git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-trend-bot.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
grep -q '"dry_run": true' user_data/config.tb.json || { echo "SAFETY STOP: dry_run is not true in config.tb.json"; exit 1; }

echo "==> 1/6 Memory check (another bot needs ~400 MB)"
AVAIL=$(free -m | awk '/Mem:/ {print $7}')
echo "Available memory: ${AVAIL} MB"
if [ "$AVAIL" -lt 500 ]; then
  echo "Not enough free memory. In DigitalOcean: Droplet > Resize > 4 GB (about +\$12/month, decision D14), then re-run."; exit 1
fi

echo "==> 2/6 Private settings for the trend bot (copied from the main bot; stays on this server)"
if [ ! -s user_data/config.tb.private.json ]; then
  jq '{exchange: {name: "kraken", key: "", secret: ""},
       telegram: {enabled: false, token: "", chat_id: ""},
       api_server: (.api_server + {listen_port: 8082}),
       webhook: {enabled: true, format: "form",
         url: ("https://api.telegram.org/bot" + .telegram.token + "/sendMessage"),
         entry_fill: {chat_id: .telegram.chat_id, text: "🧪 PAPER trend bot (2% risk) BOUGHT {pair} at {open_rate}, stake ${stake_amount}"},
         exit_fill:  {chat_id: .telegram.chat_id, text: "🧪 PAPER trend bot (2% risk) SOLD {pair}: profit ${profit_amount} ({exit_reason})"}}}' \
     user_data/config.private.json > user_data/config.tb.private.json
  chmod 600 user_data/config.tb.private.json && chown 1000:1000 user_data/config.tb.private.json
fi

echo "==> 3/6 Reloading the risk engine and assistant with the new bot list"
docker compose up -d --force-recreate risk assistant >/dev/null
sleep 15

echo "==> 4/6 Approve risk limits v4: trend bot only = 2% risk per trade, 20% max position, 60% max invested."
echo "    Every other bot and every loss limit (2% day / 5% week / 10% drawdown) is unchanged."
for i in 1 2 3; do
  read -rp "Enter the current 6-digit code from 'crypto-bot approvals': " CODE
  if docker compose exec -T risk python -m cqp.cli approve-limits --code "$CODE" --note "v4: trend-breakout-v3 paper sizing override 2%/20%/60% (D28)"; then
    break
  fi
  [ "$i" -eq 3 ] && { echo "Not approved. All bots stay blocked from new entries until you run: bash scripts/risk.sh approve-limits"; exit 1; }
done

echo "==> 5/6 Starting the trend bot (PAPER, \$1,000 simulated)"
docker compose up -d freqtrade-tb
sleep 45
docker compose logs --tail 200 freqtrade-tb 2>/dev/null | grep -E "Whitelist with|ERROR" | tail -2 | cut -c1-140 || true

echo "==> 6/6 Private dashboard for the trend bot (Tailscale only)"
tailscale serve --bg --https=8444 http://127.0.0.1:8082 >/dev/null
HOST=$(tailscale status --json | jq -r '.Self.DNSName' | sed 's/\.$//')
sleep 30
docker compose exec -T risk python -m cqp.cli status
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
echo
echo "DONE. Trend bot dashboard: https://$HOST:8444  (same owner login). Trade alerts arrive in Telegram as '🧪 PAPER trend bot'."
