# Crypto Quant Platform: One-Page Summary (as of 2026-11-28)

**Goal:** a small, automated, evidence-driven crypto trading side venture that catches trends without daily attention. It proves an edge with paper money before risking real capital (planned start: $1,000).

## What's running (24/7, PAPER money only; no real funds at risk)
| Piece | What it does |
|---|---|
| **Server** (DigitalOcean, ~$15/mo) | Runs everything; firewall; private access via Tailscale; weekly backups + nightly database backups |
| **Bot 1: TrendTwoSleeve v2** ($5,000 simulated) | Original trend strategy; reference only; not eligible for real money |
| **Bot 2: Volume Breakout v1** ($1,000 simulated) | Buys coins breaking out on unusually high volume; the only strategy that passed every test |
| **Risk engine** | Enforces your limits every minute: 0.75% risk per trade, 10% max position, 30% max invested, 2% / 5% / 10% daily / weekly / drawdown stops. Cannot be overridden by any strategy or AI |
| **Market monitor** | Kraken + Coinbase prices every minute; bad-data alerts; bull / bear / sideways regime (currently **BEAR**) |
| **Telegram** | Bot A: trade alerts. Bot B: daily/weekly reports, `/status`, `/export`, `/pause`, `/emergency`, plain-English questions (AI, capped at $25/mo) |
| **Watchdog** | Alerts you if anything stops; Healthchecks.io alerts if the whole server goes silent |

## What we learned (BACKTEST: historical simulation)
- **Fees are the main enemy.** Kraken's retail fees of about 0.8% per trade side ruled out fast-trading and buy-the-dip strategies, which lost money in every test.
- **At 0.3% risk per trade**, all 6 strategy types were rejected: profitable but barely invested, so the money was too small to matter.
- **At 0.75% risk (your call)**, on 16 months of never-used data during which Bitcoin fell 27%, **Volume Breakout gained +10%** with a worst drop of −4%. Caution: only 21 trades, and 2 of them made most of the profit.
- **Holding Bitcoin made far more in bull markets**, with much larger crashes (−77% in 2022). These strategies are lower-risk, lower-return.
- **Every test is pre-registered and logged** (125 runs). Results can't be cherry-picked.

## Safeguards you control
- Real-money trading is **off**. Turning it on needs your written approval plus code changes.
- Risk-limit changes, resumes after a shutdown, and approvals need your **authenticator code** (iPhone Passwords: "crypto-bot approvals").
- Withdrawal permissions will never be enabled. Secrets live only on the server, never in chat or GitHub.
- The AI can read and suggest, never trade or approve.

## Your accounts
GitHub (code + docs) · DigitalOcean (server) · Tailscale (private access) · Telegram (2 bots) · Healthchecks.io · iPhone Passwords (all secrets) · *Anthropic API (optional, for AI questions)* · *Kraken (only when going live)*

## Costs
About **$15/month** for infrastructure, plus **up to $25/month** for AI if enabled. Paper trading fees are simulated. At $1,000 of capital, costs exceed likely profits: this phase is about proving an edge, not income.

## What's next
1. **Let paper trading run.** Read the daily report (~8:30am ET); use `/pause` if anything looks wrong.
2. **Earliest review: late January 2027** (60 days). Real money needs **≥30 completed paper trades**, which may take 1–2 years at this strategy's pace.
3. **Optional:** add the Anthropic API key; delete the `before-phase1` snapshot; set the DigitalOcean $25 billing alert; test a backup restore.
4. **Not built yet:** Phase 4 (an AI research agent that tests queued ideas on its own) and Phase 6 (live trading with a small amount, after evidence plus your approval).

**To resume with Claude:** say "resume the crypto platform". The status, decision log and all results are in the GitHub repo (`docs/STATUS.md`).
