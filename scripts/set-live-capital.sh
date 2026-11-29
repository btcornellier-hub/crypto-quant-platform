#!/usr/bin/env bash
# Change the live bot's capital cap (e.g. after depositing more). Needs your authenticator code.
# Extra money in Kraken is ignored until you run this. Run as root:
#   bash /opt/crypto-quant-platform/scripts/set-live-capital.sh
set -euo pipefail
cd /opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
[ -s user_data/config.live.private.json ] || { echo "Live trading isn't set up (run go-live.sh first)."; exit 1; }
CUR=$(jq -r '.available_capital' user_data/config.live.private.json)
USD=$(docker compose exec -T risk python -c '
from cqp.risk.live import ExchangeReader
from pathlib import Path
h = ExchangeReader(Path("/app/secrets_live/kraken_readonly.json")).holdings()
print("%.2f" % h.get("USD", 0))')
echo "Current cap: \$$CUR · USD cash on Kraken: \$$USD (plus any coins the bot holds)"
read -rp "New capital cap in USD: " CAP
python3 -c "import sys; c=float('$CAP'); sys.exit(0 if 5 <= c <= 100000 else 1)" || { echo "Enter an amount between \$5 and \$100,000."; exit 1; }
for i in 1 2 3; do
  read -rp "Enter the current 6-digit code to approve a \$$CAP cap: " CODE
  if docker compose exec -T risk python -m cqp.cli approve-live --bot volume-breakout-live --capital "$CAP" --code "$CODE" --note "cap change from $CUR"; then
    OK=1; break
  fi
done
[ "${OK:-0}" = 1 ] || { echo "Not approved. Nothing changed."; exit 1; }
TMP=$(mktemp); jq --argjson c "$CAP" '.available_capital = $c' user_data/config.live.private.json > "$TMP"
install -m 600 -o 1000 -g 1000 "$TMP" user_data/config.live.private.json; rm -f "$TMP"
docker compose --profile live restart freqtrade-live
echo "Cap changed to \$$CAP. The live bot restarted; open positions and their exchange stops are kept."
