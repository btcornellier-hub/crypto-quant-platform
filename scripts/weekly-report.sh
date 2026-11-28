#!/usr/bin/env bash
# Weekly paper-trading report sent to Telegram (cron: Mondays). Read-only: never places or changes orders.
#   weekly-report.sh           -> send to Telegram
#   weekly-report.sh --print   -> print only (testing)
set -uo pipefail
REPO=${REPO:-/opt/crypto-quant-platform}
PRIV=${PRIV:-$REPO/user_data/config.private.json}
API=${API:-http://127.0.0.1:8080/api/v1}
START=$(cat /etc/crypto-bot/paper_start 2>/dev/null || echo 2026-11-28)
STARTING_CAPITAL=5000
U=$(jq -r '.api_server.username' "$PRIV")
P=$(jq -r '.api_server.password' "$PRIV")
api() { curl -fsS -m 30 -u "$U:$P" "$API/$1"; }

profit=$(api profit) || { echo "Bot API unreachable"; exit 1; }
bal=$(api balance)
status=$(api status)
trades=$(api "trades?limit=500")

total=$(jq -r '.total' <<<"$bal")
closed=$(jq -r '.closed_trade_count // 0' <<<"$profit")
wins=$(jq -r '.winning_trades // 0' <<<"$profit")
losses=$(jq -r '.losing_trades // 0' <<<"$profit")
dd=$(jq -r '(.max_drawdown // 0) * 100' <<<"$profit")
open_n=$(jq 'length' <<<"$status")
open_list=$(jq -r 'if length==0 then "  none" else map("  • \(.pair): \(((.profit_pct // 0)*100|round)/100)%") | join("\n") end' <<<"$status")
fees=$(jq '[.trades[] | ((.fee_open_cost // 0) + (.fee_close_cost // 0))] | add // 0' <<<"$trades")
since=$(date -u -d '7 days ago' +%Y-%m-%d)
wk_trades=$(jq --arg s "$since" '[.trades[] | select(.open_date >= $s or ((.close_date // "") >= $s))] | length' <<<"$trades")

# Bitcoin buy-and-hold over the same period (Kraken public daily candles; no account needed)
ts=$(date -u -d "$START" +%s)
ohlc=$(curl -fsS -m 30 "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440&since=$((ts - 86400))")
btc_start=$(jq -r --argjson t "$ts" '.result | to_entries[0].value | map(select(.[0] >= $t)) | .[0][1] // empty' <<<"$ohlc")
btc_now=$(curl -fsS -m 30 "https://api.kraken.com/0/public/Ticker?pair=XBTUSD" | jq -r '.result | to_entries[0].value.c[0]')
btc_7d=$(jq -r --argjson t "$(( $(date -u +%s) - 7*86400 ))" '.result | to_entries[0].value | map(select(.[0] >= $t)) | .[0][1] // empty' <<<"$ohlc")

pct() { awk -v a="$1" -v b="$2" 'BEGIN{ if (b+0==0) print "n/a"; else printf "%+.1f%%", (a/b-1)*100 }'; }
bot_ret=$(pct "$total" "$STARTING_CAPITAL")
btc_ret=$(pct "$btc_now" "${btc_start:-0}")
btc_wk=$(pct "$btc_now" "${btc_7d:-0}")
days=$(( ( $(date -u +%s) - ts ) / 86400 ))
verdict=$(awk -v b="$total" -v s="$STARTING_CAPITAL" -v n="$btc_now" -v o="${btc_start:-0}" 'BEGIN{
  if (o+0==0) { print "Bitcoin comparison unavailable"; exit }
  d=(b/s-1)*100-(n/o-1)*100;
  if (d>0.05) printf "Bot AHEAD of Bitcoin buy-and-hold by %.1f points", d;
  else if (d<-0.05) printf "Bot BEHIND Bitcoin buy-and-hold by %.1f points", -d;
  else print "Bot level with Bitcoin buy-and-hold" }')

report="📊 Weekly report — PAPER TRADING (simulated money)
Day ${days} since ${START}

Portfolio: \$$(printf '%.2f' "$total") (${bot_ret} vs \$5,000 start)
Bitcoin buy-and-hold, same period: ${btc_ret}
➡️ ${verdict}

This week: ${wk_trades} trade(s) opened/closed · Bitcoin ${btc_wk} over 7 days
All-time: ${closed} closed trades (${wins} wins / ${losses} losses) · fees \$$(printf '%.2f' "$fees") · worst drawdown $(printf '%.1f' "$dd")%
Open positions (${open_n}):
${open_list}

Reminder: a few weeks of results is not statistical evidence. No action needed unless the watchdog has sent alerts."

if [ "${1:-}" = "--print" ]; then echo "$report"; exit 0; fi
TOKEN=$(jq -r '.telegram.token' "$PRIV")
CHAT=$(jq -r '.telegram.chat_id' "$PRIV")
curl -fsS -m 20 "https://api.telegram.org/bot${TOKEN}/sendMessage" \
     --data-urlencode "chat_id=${CHAT}" --data-urlencode "text=${report}" >/dev/null && echo "Report sent."
