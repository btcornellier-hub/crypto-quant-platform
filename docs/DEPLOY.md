# Deploying the bot (paper trading)

About 45–60 minutes, done once. Keep your password manager open.

## A. GitHub (stores the code)
1. Connect GitHub to Claude: https://claude.ai/connect-github
2. On github.com, click **New repository**. Name it `crypto-quant-platform`, choose **Private**, and **don't** add a README.
3. Tell Claude the repository's address (e.g. `yourname/crypto-quant-platform`). Claude pushes the code.

## B. Telegram bot (alerts on your phone)
1. In Telegram, open **@BotFather** and send `/newbot`. Pick any name and a username ending in `bot`.
2. BotFather replies with a **token**. Save it in your password manager. **Do not paste it into Claude.**

## C. Tailscale (private access to the dashboard)
1. Sign up at tailscale.com (the free plan is enough) and install the Tailscale app on your phone. Sign in.

## D. DigitalOcean server
1. Sign up at digitalocean.com and turn on two-factor authentication.
2. Click **Create → Droplets**:
   - Region: New York or San Francisco
   - Image: **Ubuntu 24.04 (LTS) x64**
   - Size: **Basic → Regular → 2 GB RAM / 1 CPU** (≈$12/mo)
   - Authentication: **Password**. Generate a strong one in your password manager.
   - Enable **Backups** (≈$2.40/mo)
   - Hostname: `crypto-bot`
3. When it's ready, open the droplet and click **Console** (top-right). A black terminal window opens.

## E. Run the setup (paste into the Console)
**E1.** Paste this and press Enter. It creates a read-only key so the server can download your code:
```bash
apt-get update && apt-get install -y git && ssh-keygen -t ed25519 -N "" -f /root/.ssh/deploy_key -C crypto-bot && cat /root/.ssh/deploy_key.pub
```
**E2.** Copy the line it prints, which starts with `ssh-ed25519`. (This is a *public* key and is safe to share.) On GitHub, open your repository → **Settings → Deploy keys → Add deploy key**. Paste it, title it `server`, and leave "Allow write access" **unchecked**.

**E3.** Paste this, replacing `YOURNAME` with your GitHub username:
```bash
git clone -c core.sshCommand="ssh -i /root/.ssh/deploy_key -o StrictHostKeyChecking=accept-new" git@github.com:YOURNAME/crypto-quant-platform.git /opt/crypto-quant-platform && bash /opt/crypto-quant-platform/scripts/server-setup.sh
```
**E4.** Follow the prompts:
- A Tailscale login link appears. Open it and approve.
- Paste the Telegram token when asked. Nothing shows as you paste; that's normal.
- Send your bot a message in Telegram.
- **Save the dashboard password** it shows you.

**E5.** At the end, it prints a dashboard address. Open it on your phone, with Tailscale switched on. Also send `/status` to your bot in Telegram.

## Everyday use
- Telegram commands: `/status` (open trades), `/profit` (results), `/daily` (by day), `/balance`, **`/stopentry`** (stop opening new trades), `/stop` (stop the bot)
- Health check from the Console: `bash /opt/crypto-quant-platform/scripts/status.sh`

## F. Monitoring (watchdog + weekly report)
1. Sign up free at **healthchecks.io**. Create a check named `crypto-bot` with **Period 5 minutes** and **Grace 10 minutes**. Copy its **ping URL** (`https://hc-ping.com/...`). Under **Integrations**, add email (default) and optionally Telegram.
2. In the server Console:
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-monitoring.sh
```
3. Paste the ping URL when asked. A sample weekly report arrives in Telegram.

What runs afterwards:
- **Every 5 minutes:** checks that the bot container is running and answering, and that disk and memory are OK. It Telegrams you on a problem (repeating at most hourly) and again on recovery, and tries an automatic restart. Healthchecks.io alerts you if the server goes completely silent.
- **Mondays at ~8:30am Eastern:** a Telegram report showing paper portfolio vs Bitcoin buy-and-hold, trades, fees and drawdown.

## G. Phase 1 install: risk supervisor, database, authenticator approvals, nightly backups
1. **Snapshot first.** DigitalOcean → crypto-bot → **Backups & Snapshots** → **Take Snapshot** (name it `before-phase1`).
2. In the server Console, type `bind 'set enable-bracketed-paste off'` and press Enter, then run:
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-phase1.sh
```
3. When the QR code appears: iPhone **Passwords** app → open or create an entry named `crypto-bot` → **Set Up Verification Code** → **Scan QR Code**. Don't screenshot the screen.
4. Enter the 6-digit code when asked. This records your approval of the risk limits (D11).
5. Check: `bash /opt/crypto-quant-platform/scripts/risk.sh status` should show **Risk limits file: APPROVED** and `v2-reference: NORMAL`.

## H. Phase 2 install: market monitor + reconciliation
In the server Console (type `bind 'set enable-bracketed-paste off'` first in a new console):
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-phase2.sh
```
It finishes by printing the market regime and each coin's spread and data problems. No accounts, keys or money involved.

## I. Phase 3 install: paper challenger "volume breakout v1" + risk limits v2 (0.75% per trade)
In the server Console (type `bind 'set enable-bracketed-paste off'` first):
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-phase3.sh
```
- If it reports not enough memory, resize the droplet to 4 GB first (decision D14, about +$12/mo), then re-run.
- When asked, enter the 6-digit code from the `crypto-bot approvals` entry. **This is your approval of the 0.75% risk per trade.**
- The challenger's trades arrive in Telegram marked 🧪 PAPER. Its dashboard is at `https://<your-tailscale-name>:8443`.

## J. Phase 5: management bot ("bot B"), daily/weekly reports, AI assistant
**Before you start (on your phone/desktop):**
1. **Create bot B** in Telegram: @BotFather → `/newbot` → name it e.g. `Crypto Assistant`, with a username ending in `bot`. Save its token in iPhone Passwords. **Don't paste it in chat.** It must be a *new* bot, separate from the trading-alerts bot.
2. **Optional, for free-text questions: an Anthropic API key.** This is billed separately from your Claude subscription.
   - Go to console.anthropic.com and sign in.
   - Under **Billing**, add a card and buy a small amount of credits (e.g. $10).
   - Under **Limits**, set a **monthly spend limit of $25** (hard cap).
   - Under **API keys**, create a key named `crypto-bot`. Save it in iPhone Passwords.

**Install** (server Console; type `bind 'set enable-bracketed-paste off'` first):
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-phase5.sh
```
Paste bot B's token and, optionally, the API key when asked. Both stay hidden. Then open bot B in Telegram and send `/help`.
To add or replace the API key later: `bash /opt/crypto-quant-platform/scripts/set-anthropic-key.sh`

## K. Protocol v3: 1% risk per trade + 23-coin universe
Server Console (type `bind 'set enable-bracketed-paste off'` first):
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-v3.sh
```
Enter your `crypto-bot approvals` code when asked. **This is your approval of 1% risk per trade.**

## L. Monthly automatic coin-list refresh (decision D24)
Server Console (type `bind 'set enable-bracketed-paste off'` first):
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/install-universe-refresh.sh
```
Afterwards it runs by itself on the 1st of each month. The fixed 23 coins always stay; up to 7 extras are added or removed by rule (Kraken + Coinbase listed, ≥ $1M/day, tight spread, listed ≥ 60 days).

## M. Phase 6 go-live: live micro-pilot on Kraken (only after ~4 weeks of clean running + your decision, D23)
**1. Create two API keys on Kraken** (Settings → API → Create API key; labels may differ slightly):

| | Trading key (`crypto-bot-trade`) | View-only key (`crypto-bot-view`) |
|---|---|---|
| Query Funds | ✅ | ✅ |
| Query Open Orders & Trades | ✅ | ✅ |
| Query Closed Orders & Trades | ✅ | ✅ |
| Create & Modify Orders | ✅ | ❌ |
| Cancel/Close Orders | ✅ | ❌ |
| Withdraw / Deposit / Earn / Export / Ledger / anything else | ❌ | ❌ |
| IP address restriction | ✅ your server's public IP (shown in DigitalOcean) | ✅ same |

Save each key and private key in iPhone Passwords. **Never paste them in chat.** Keep **only US dollars** in this Kraken account (plus whatever the bot buys); other coins held there make the risk engine block trading.

**2. Run on the server** (resize to 4 GB first if the script asks):
```bash
git -C /opt/crypto-quant-platform pull && bash /opt/crypto-quant-platform/scripts/go-live.sh
```
The script tests that the trading key can trade and the view-only key **cannot** (using a validate-only test order that is never placed), asks for the capital cap (default $100), and records your approval with your authenticator code.

**Change the cap later** (after depositing more): `bash /opt/crypto-quant-platform/scripts/set-live-capital.sh`
**Turn live off:** `/emergency CONFIRM` in bot B, or `bash /opt/crypto-quant-platform/scripts/live-off.sh`
