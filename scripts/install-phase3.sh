#!/usr/bin/env bash
# Phase 3 install: paper challenger "volume breakout v1" next to the v2 reference bot, and risk limits v2
# (0.75% risk per trade, owner decision D20), which you approve with your authenticator code. Safe to re-run.
#   bash /opt/crypto-quant-platform/scripts/install-phase3.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
for c in user_data/config.json user_data/config.vb.json; do
  grep -q '"dry_run": true' "$c" || { echo "SAFETY STOP: dry_run is not true in $c"; exit 1; }
done

echo "==> 1/5 Memory check (a second bot needs ~400 MB)"
AVAIL=$(free -m | awk '/Mem:/ {print $7}')
echo "Available memory: ${AVAIL} MB"
if [ "$AVAIL" -lt 500 ]; then
  echo "Not enough free memory. Resize the droplet to 4 GB first (decision D14), then re-run."; exit 1
fi

echo "==> 2/5 Private settings for the challenger (copied from the main bot; stays on this server)"
if [ ! -s user_data/config.vb.private.json ]; then
  jq '{exchange: {name: "kraken", key: "", secret: ""},
       telegram: {enabled: false, token: "", chat_id: ""},
       api_server: (.api_server + {listen_port: 8081}),
       webhook: {enabled: true, format: "form",
         url: ("https://api.telegram.org/bot" + .telegram.token + "/sendMessage"),
         entry_fill: {chat_id: .telegram.chat_id, text: "🧪 PAPER challenger (volume breakout) BOUGHT {pair} at {open_rate}, stake ${stake_amount}"},
         exit_fill:  {chat_id: .telegram.chat_id, text: "🧪 PAPER challenger (volume breakout) SOLD {pair}: profit ${profit_amount} ({exit_reason})"}}}' \
     user_data/config.private.json > user_data/config.vb.private.json
  chmod 600 user_data/config.vb.private.json && chown 1000:1000 user_data/config.vb.private.json
fi

echo "==> 3/5 Starting the challenger bot (PAPER, \$1,000 simulated)"
docker compose up -d freqtrade-vb
sleep 20

echo "==> 4/5 Approve risk limits v2 (risk per trade 0.3% -> 0.75%; all other limits unchanged)"
for i in 1 2 3; do
  read -rp "Enter the current 6-digit code from 'crypto-bot approvals': " CODE
  if docker compose exec -T risk python -m cqp.cli approve-limits --code "$CODE" --note "v2: 0.75% risk per trade (D20)"; then
    break
  fi
done

echo "==> 5/5 Private dashboard for the challenger (Tailscale only)"
tailscale serve --bg --https=8443 http://127.0.0.1:8081 >/dev/null
HOST=$(tailscale status --json | jq -r '.Self.DNSName' | sed 's/\.$//')
sleep 60
docker compose exec -T risk python -m cqp.cli status
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
echo
echo "DONE. Challenger dashboard: https://$HOST:8443  (log in with the same owner username/password)"
