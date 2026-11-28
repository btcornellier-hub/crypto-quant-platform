#!/usr/bin/env bash
# Phase 5 install: Telegram management bot ("bot B"), daily + weekly reports, optional AI assistant.
# Secrets (bot B token, Anthropic API key) are typed here, hidden, and stored only on this server.
#   bash /opt/crypto-quant-platform/scripts/install-phase5.sh
set -euo pipefail
REPO=/opt/crypto-quant-platform
SECRET=/etc/crypto-bot/assistant.json
cd "$REPO"
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
for c in user_data/config.json user_data/config.vb.json; do
  grep -q '"dry_run": true' "$c" || { echo "SAFETY STOP: dry_run is not true in $c"; exit 1; }
done
clean() { local v="$1"; v=${v//$'\e[200~'/}; v=${v//$'\e[201~'/}; printf '%s' "$v" | tr -d '[:space:]'; }

echo "==> 1/5 Memory check"
AVAIL=$(free -m | awk '/Mem:/ {print $7}'); echo "Available: ${AVAIL} MB"
[ "$AVAIL" -ge 250 ] || { echo "Not enough memory; resize the droplet to 4 GB (D14) and re-run."; exit 1; }

if [ ! -s "$SECRET" ]; then
  echo "==> 2/5 Management bot (bot B) token"
  while true; do
    read -rsp "Paste the NEW bot's token from @BotFather (hidden), then Enter: " TOK; echo
    TOK=$(clean "$TOK")
    NAME=$(curl -sS "https://api.telegram.org/bot${TOK}/getMe" | jq -r '.result.username // empty')
    [ -n "$NAME" ] && { echo "Token accepted for @${NAME}."; break; }
    echo "Telegram rejected that token. Copy the newest token for the NEW bot and try again."
  done
  OLD=$(jq -r '.telegram.token' user_data/config.private.json)
  [ "$TOK" != "$OLD" ] || { echo "That is the trading-alerts bot's token. Bot B must be a NEW bot."; exit 1; }
  CHAT=$(jq -r '.telegram.chat_id' user_data/config.private.json)
  echo "Now open @${NAME} in Telegram and tap Start (or send 'hi')."
  read -rp "Press Enter after you've done that... " _

  echo "==> 3/5 Anthropic API key for the AI assistant (optional; press Enter to skip)"
  read -rsp "Paste the API key (hidden), or just press Enter: " KEY; echo
  KEY=$(clean "$KEY")
  if [ -n "$KEY" ]; then
    CODE=$(curl -s -o /dev/null -w '%{http_code}' https://api.anthropic.com/v1/models \
           -H "x-api-key: $KEY" -H "anthropic-version: 2023-06-01")
    [ "$CODE" = "200" ] || { echo "Anthropic rejected that key (HTTP $CODE). Re-run the script to try again."; exit 1; }
    echo "API key accepted."
  else
    echo "Skipped: commands and reports will work; free-text questions will say the AI isn't configured."
  fi
  jq -n --arg t "$TOK" --arg c "$CHAT" --arg k "$KEY" \
     '{telegram_token: $t, chat_id: $c, anthropic_api_key: $k, model: "claude-opus-5-5"}' > "$SECRET"
  chown 1000:1000 "$SECRET" && chmod 400 "$SECRET"
else
  echo "==> 2-3/5 Assistant settings already exist; leaving them unchanged."
fi

echo "==> 4/5 Building and starting the assistant"
docker compose up -d --build risk
docker compose up -d assistant market freqtrade-vb
sleep 10
docker compose ps --format 'table {{.Name}}\t{{.Status}}'

echo "==> 5/5 Reports schedule (daily 13:30 UTC ≈ 8:30am Eastern; weekly on Mondays) + first report now"
cat > /etc/cron.d/crypto-bot <<C
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
*/5 * * * * root $REPO/scripts/watchdog.sh >> /var/log/crypto-bot-watchdog.log 2>&1
30 13 * * 2-7 root cd $REPO && docker compose exec -T assistant python -m cqp.ops.reports daily >> /var/log/crypto-bot-report.log 2>&1
30 13 * * 1 root cd $REPO && docker compose exec -T assistant python -m cqp.ops.reports weekly >> /var/log/crypto-bot-report.log 2>&1
C
chmod 644 /etc/cron.d/crypto-bot
docker compose exec -T assistant python -m cqp.ops.reports daily && echo "First daily report sent to bot B."
echo
echo "DONE. In Telegram, open bot B and send /help. Try: /status, /report, or ask 'Are we beating Bitcoin?'"
