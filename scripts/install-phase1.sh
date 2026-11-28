#!/usr/bin/env bash
# Phase 1 install: PostgreSQL (research memory + audit trail), the independent risk supervisor,
# authenticator-code approvals, and nightly backups. Safe to re-run.
#   bash /opt/crypto-quant-platform/scripts/install-phase1.sh
set -euo pipefail
REPO=/opt/crypto-quant-platform
SECRETS=/etc/crypto-bot
say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "Please run as root."; exit 1; }
cd "$REPO"

say "0/6 Safety check"
read -rp "Did you take a DigitalOcean snapshot of crypto-bot today? (yes/no): " SNAP
[ "$SNAP" = "yes" ] || { echo "Please take a snapshot first (Droplet > Backups & Snapshots > Take Snapshot), then re-run."; exit 1; }
grep -q '"dry_run": true' user_data/config.json || { echo "SAFETY STOP: dry_run is not true."; exit 1; }

say "1/6 Tools"
apt-get install -y qrencode sqlite3 >/dev/null

say "2/6 Secrets (stored only on this server)"
mkdir -p "$SECRETS" && chmod 700 "$SECRETS"
if [ ! -s "$SECRETS/pg_password" ]; then
  openssl rand -hex 24 > "$SECRETS/pg_password"
fi
NEW_TOTP=no
if [ ! -s "$SECRETS/totp_secret" ]; then
  head -c 20 /dev/urandom | base32 | tr -d '=\n' > "$SECRETS/totp_secret"
  NEW_TOTP=yes
fi
chown 1000:1000 "$SECRETS/pg_password" "$SECRETS/totp_secret"
chmod 400 "$SECRETS/pg_password" "$SECRETS/totp_secret"
mkdir -p "$REPO/risk_state" && chown 1000:1000 "$REPO/risk_state"

say "3/6 Starting PostgreSQL and the risk supervisor"
docker compose up -d --build postgres risk
docker compose up -d freqtrade          # picks up read-only risk mounts (paper bot restarts briefly)
sleep 15
docker compose ps

say "4/6 Authenticator setup (for approving risk changes and resumes)"
if [ "$NEW_TOTP" = yes ]; then
  SECRET=$(cat "$SECRETS/totp_secret")
  URI="otpauth://totp/crypto-bot:owner?secret=${SECRET}&issuer=crypto-bot"
  echo "On your iPhone: open the Passwords app > tap + (or open an existing entry) > 'Set Up Verification Code'"
  echo "> 'Scan QR Code', and scan this code. Label it 'crypto-bot'."
  echo
  qrencode -t ANSIUTF8 "$URI"
  echo
  echo "If scanning doesn't work, choose 'Enter Setup Key' and type: $SECRET"
  echo "Do NOT screenshot this screen or share the key."
  read -rp "Press Enter once the authenticator shows a 6-digit code for crypto-bot... " _
  clear
else
  echo "Authenticator already set up."
fi

say "5/6 Approve the risk limits (decision D11) with your first code"
for i in 1 2 3; do
  read -rp "Enter the current 6-digit code: " CODE
  if docker compose exec -T risk python -m cqp.cli approve-limits --code "$CODE" --note "D11 approved 2026-11-28"; then
    break
  fi
done
docker compose exec -T risk python -m cqp.cli status

say "6/6 Nightly backups (database + trade history, kept 14 days)"
chmod +x "$REPO"/scripts/*.sh
cat > /etc/cron.d/crypto-bot-backup <<C
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
15 4 * * * root $REPO/scripts/backup.sh >> /var/log/crypto-bot-backup.log 2>&1
C
"$REPO/scripts/backup.sh"
echo
echo "DONE. Risk supervisor is running. Check anytime with:  bash $REPO/scripts/risk.sh status"
