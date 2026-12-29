#!/usr/bin/env bash
# Runs every 5 minutes (cron). Checks the bot is alive; alerts on Telegram when it goes down
# and again when it recovers; pings Healthchecks.io so you're alerted even if the whole server dies.
set -uo pipefail
REPO=/opt/crypto-quant-platform
PRIV="$REPO/user_data/config.private.json"
STATE_DIR=/var/lib/crypto-bot
mkdir -p "$STATE_DIR"
HC_URL=$(cat /etc/crypto-bot/healthcheck_url 2>/dev/null || true)
TOKEN=$(jq -r '.telegram.token' "$PRIV")
CHAT=$(jq -r '.telegram.chat_id' "$PRIV")

tg() { curl -sS -m 20 "https://api.telegram.org/bot${TOKEN}/sendMessage" \
         --data-urlencode "chat_id=${CHAT}" --data-urlencode "text=$1" >/dev/null || true; }

problems=()
running=$(docker inspect -f '{{.State.Running}}' freqtrade 2>/dev/null || echo false)
if [ "$running" != "true" ]; then
  problems+=("bot container is not running")
  if (cd "$REPO" && docker compose up -d >/dev/null 2>&1); then
    sleep 20
    [ "$(docker inspect -f '{{.State.Running}}' freqtrade 2>/dev/null)" = "true" ] \
      && problems+=("(automatic restart attempted and succeeded)")
  fi
fi
if ! curl -fsS -m 10 http://127.0.0.1:8080/api/v1/ping | grep -q pong; then
  problems+=("bot is not answering (API ping failed)")
fi
# Phase 1 services (only checked once installed)
if docker inspect risk >/dev/null 2>&1; then
  for c in risk postgres $(for o in market freqtrade-vb freqtrade-tb assistant freqtrade-live; do docker inspect $o >/dev/null 2>&1 && echo $o; done); do
    [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = "true" ] || problems+=("$c container is not running")
  done
  # risk supervisor (per bot) and market monitor rewrite their state files every minute; stale = stuck
  for f in "$REPO"/risk_state/*.json; do
    [ -f "$f" ] || continue
    [ "$(basename "$f")" = "universe.dynamic.json" ] && continue      # updated monthly by design
    case "$(basename "$f")" in scout.json|scout_history.json) continue ;; esac   # trend scout writes every ~10 min; not a 1-minute heartbeat
    age=$(( $(date +%s) - $(stat -c %Y "$f") ))
    [ "$age" -gt 300 ] && problems+=("$(basename "$f" .json) state not updated for ${age}s (service stuck?)")
  done
fi
disk=$(df --output=pcent / | tail -1 | tr -dc '0-9')
[ "${disk:-0}" -ge 85 ] && problems+=("disk is ${disk}% full")
mem=$(free | awk '/Mem:/ {printf "%d", ($3/$2)*100}')
[ "${mem:-0}" -ge 92 ] && problems+=("memory is ${mem}% used")

state=$(cat "$STATE_DIR/state" 2>/dev/null || echo up)
now=$(date +%s)
if [ ${#problems[@]} -gt 0 ]; then
  msg="⚠️ crypto-bot problem: $(IFS='; '; echo "${problems[*]}")"
  last=$(cat "$STATE_DIR/last_alert" 2>/dev/null || echo 0)
  # alert on first detection, then at most once an hour while the problem persists
  if [ "$state" != "down" ] || [ $((now - last)) -ge 3600 ]; then
    tg "$msg"
    echo "$now" > "$STATE_DIR/last_alert"
  fi
  echo down > "$STATE_DIR/state"
  [ -n "$HC_URL" ] && curl -fsS -m 10 --retry 3 --data-raw "$msg" "$HC_URL/fail" >/dev/null
else
  if [ "$state" = "down" ]; then tg "✅ crypto-bot recovered: all checks passing again."; fi
  echo up > "$STATE_DIR/state"
  [ -n "$HC_URL" ] && curl -fsS -m 10 --retry 3 "$HC_URL" >/dev/null
fi
exit 0
