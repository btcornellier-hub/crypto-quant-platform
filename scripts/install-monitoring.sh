#!/usr/bin/env bash
# One-time install of the watchdog (every 5 min) and the weekly report (Mondays 13:30 UTC ≈ 8:30am Eastern).
# Run as root:  bash /opt/crypto-quant-platform/scripts/install-monitoring.sh
set -euo pipefail
REPO=/opt/crypto-quant-platform
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
mkdir -p /etc/crypto-bot && chmod 700 /etc/crypto-bot
[ -f /etc/crypto-bot/paper_start ] || echo 2026-11-28 > /etc/crypto-bot/paper_start

if [ ! -s /etc/crypto-bot/healthcheck_url ]; then
  read -rp "Paste your Healthchecks.io ping URL (or press Enter to skip): " HC
  HC=${HC//$'\e[200~'/}; HC=${HC//$'\e[201~'/}
  HC=$(printf '%s' "$HC" | tr -d '[:space:]')
  case "$HC" in
    https://hc-ping.com/*) printf '%s' "$HC" > /etc/crypto-bot/healthcheck_url
                           chmod 600 /etc/crypto-bot/healthcheck_url
                           echo "Healthchecks URL saved." ;;
    "") echo "Skipped Healthchecks (Telegram alerts still work). Re-run this script later to add it." ;;
    *)  echo "That doesn't look like a https://hc-ping.com/... URL; skipped. Re-run to try again." ;;
  esac
fi

chmod +x "$REPO"/scripts/*.sh
cat > /etc/cron.d/crypto-bot <<C
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
*/5 * * * * root $REPO/scripts/watchdog.sh >> /var/log/crypto-bot-watchdog.log 2>&1
30 13 * * 1 root $REPO/scripts/weekly-report.sh >> /var/log/crypto-bot-report.log 2>&1
C
chmod 644 /etc/cron.d/crypto-bot

echo "Running the watchdog once..."
"$REPO/scripts/watchdog.sh" && echo "Watchdog OK (no message means no problems)."
echo "Sending a sample weekly report to Telegram..."
"$REPO/scripts/weekly-report.sh"
echo "DONE. Watchdog runs every 5 minutes; weekly report every Monday ~8:30am Eastern."
