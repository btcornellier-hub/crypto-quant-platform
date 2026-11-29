#!/usr/bin/env bash
# Phase 6: switch the live micro-pilot ON (real money on Kraken). Requires:
#   - a Kraken TRADING key (query + create/cancel orders; NO withdraw, NO deposit), IP-restricted to this server
#   - a Kraken VIEW-ONLY key (query funds + orders only)
#   - your authenticator code (records the approved capital cap)
# Keys are typed hidden and stored only on this server. Run as root:
#   bash /opt/crypto-quant-platform/scripts/go-live.sh
set -euo pipefail
REPO=/opt/crypto-quant-platform
cd "$REPO"
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
for c in user_data/config.json user_data/config.vb.json user_data/config.live.json; do
  grep -q '"dry_run": true' "$c" || { echo "SAFETY STOP: $c must stay dry_run=true in the repo."; exit 1; }
done
clean() { local v="$1"; v=${v//$'\e[200~'/}; v=${v//$'\e[201~'/}; printf '%s' "$v" | tr -d '[:space:]'; }
BOT=volume-breakout-live

echo "==> 1/7 Memory check (a third bot needs ~400 MB)"
AVAIL=$(free -m | awk '/Mem:/ {print $7}'); echo "Available: ${AVAIL} MB"
[ "$AVAIL" -ge 450 ] || { echo "Resize the droplet to 4 GB first (DigitalOcean > crypto-bot > Resize), then re-run."; exit 1; }

echo
echo "This turns on REAL-MONEY trading on Kraken with a hard capital cap, 1% risk per trade,"
echo "and all risk limits enforced. Stop anytime with /pause or /emergency in bot B, or scripts/live-off.sh."
read -rp "Type GO LIVE to continue: " CONFIRM
[ "$CONFIRM" = "GO LIVE" ] || { echo "Cancelled. Nothing changed."; exit 1; }

echo "==> 2/7 Building the risk image (adds exchange balance checks)"
docker compose up -d --build risk >/dev/null

check_key() {   # $1 key, $2 secret, $3 expect: trade|view  -> prints USD balance or fails
  printf '{"key": "%s", "secret": "%s", "expect": "%s"}' "$1" "$2" "$3" | docker compose exec -T risk python -c '
import json, sys, ccxt
k = json.load(sys.stdin)
ex = ccxt.kraken({"apiKey": k["key"], "secret": k["secret"]})
bal = ex.fetch_balance()
usd = float((bal.get("total") or {}).get("USD") or 0)
try:   # validate-only test order: Kraken checks it but never places it. Double safety: its value ($0.06) is also
       # below the Kraken $0.50 minimum, so even if the flag were ignored the order would be rejected, not placed.
    ex.create_order("BTC/USD", "limit", "buy", 0.00006, 1000, {"validate": "true"})
    can_trade = True
except ccxt.PermissionDenied:
    can_trade = False
except Exception as e:
    can_trade = "permission" not in str(e).lower()
if k["expect"] == "view" and can_trade:
    sys.exit("This key CAN place orders. The view-only key must NOT have order permissions.")
if k["expect"] == "trade" and not can_trade:
    sys.exit("This key cannot place orders. Enable Create & Modify Orders and Cancel/Close Orders.")
print(f"{usd:.2f}")
'
}

echo "==> 3/7 Kraken TRADING key"
echo "Required permissions: Query Funds, Query Open Orders & Trades, Query Closed Orders & Trades,"
echo "Create & Modify Orders, Cancel/Close Orders. NOT: Withdraw Funds, Deposit Funds, Earn, Export, Ledger."
read -rp "Confirm the trading key has NO withdrawal permission and is IP-restricted to this server (yes/no): " OK
[ "$OK" = "yes" ] || { echo "Please fix the key on Kraken first."; exit 1; }
read -rsp "Paste the trading API key (hidden): " TK; echo; TK=$(clean "$TK")
read -rsp "Paste the trading private key (hidden): " TS; echo; TS=$(clean "$TS")
USD=$(check_key "$TK" "$TS" trade) || { echo "Trading key check failed (see message above). Nothing changed."; exit 1; }
echo "Trading key OK. USD balance on Kraken: \$$USD"

echo "==> 4/7 Kraken VIEW-ONLY key (for the independent risk engine)"
read -rsp "Paste the view-only API key (hidden): " RK; echo; RK=$(clean "$RK")
read -rsp "Paste the view-only private key (hidden): " RS; echo; RS=$(clean "$RS")
check_key "$RK" "$RS" view >/dev/null || { echo "View-only key check failed (see message above). Nothing changed."; exit 1; }
echo "View-only key OK (confirmed it cannot place orders)."

echo "==> 5/7 Capital cap"
DEFAULT=$(python3 -c "print(min(100.0, float('$USD')))")
read -rp "Capital the bot may use, in USD [${DEFAULT}]: " CAP; CAP=${CAP:-$DEFAULT}
python3 -c "import sys; c=float('$CAP'); u=float('$USD'); sys.exit(0 if 5 <= c <= u else 1)" \
  || { echo "Capital must be between \$5 and your Kraken USD balance (\$$USD)."; exit 1; }
for i in 1 2 3; do
  read -rp "Enter the current 6-digit code from 'crypto-bot approvals' to approve \$$CAP live: " CODE
  if docker compose exec -T risk python -m cqp.cli approve-live --bot "$BOT" --capital "$CAP" --code "$CODE" --note "go-live"; then
    APPROVED=1; break
  fi
done
[ "${APPROVED:-0}" = 1 ] || { echo "Not approved. Nothing changed."; exit 1; }

echo "==> 6/7 Writing live settings (server only)"
umask 077
jq -n --arg k "$RK" --arg s "$RS" '{key: $k, secret: $s}' > secrets_live/kraken_readonly.json
jq --arg k "$TK" --arg s "$TS" --argjson cap "$CAP" '{
    dry_run: false, available_capital: $cap,
    exchange: {name: "kraken", key: $k, secret: $s},
    telegram: {enabled: false, token: "", chat_id: ""},
    api_server: (.api_server + {listen_port: 8083}),
    webhook: {enabled: true, format: "form",
      url: ("https://api.telegram.org/bot" + .telegram.token + "/sendMessage"),
      entry_fill: {chat_id: .telegram.chat_id, text: "💵 LIVE (real money) BOUGHT {pair} at {open_rate}, stake ${stake_amount}"},
      exit_fill:  {chat_id: .telegram.chat_id, text: "💵 LIVE (real money) SOLD {pair}: profit ${profit_amount} ({exit_reason})"}}}' \
   user_data/config.private.json > user_data/config.live.private.json
chown 1000:1000 secrets_live/kraken_readonly.json user_data/config.live.private.json
chmod 400 secrets_live/kraken_readonly.json && chmod 600 user_data/config.live.private.json
unset TK TS RK RS

echo "==> 7/7 Starting the live bot"
touch risk_state/live.enabled && chown 1000:1000 risk_state/live.enabled
docker compose restart risk >/dev/null
docker compose --profile live up -d freqtrade-live
sleep 75
docker compose exec -T risk python -m cqp.cli status
docker compose logs --tail 300 freqtrade-live 2>/dev/null | grep -E "Dry run is enabled|LIVE|Whitelist with|Traceback" | tail -3 | cut -c1-140 || true
echo
echo "DONE. LIVE micro-pilot running with a \$$CAP cap. Trades arrive in Telegram marked 💵 LIVE."
echo "Turn off: /emergency CONFIRM in bot B, or: bash $REPO/scripts/live-off.sh"
