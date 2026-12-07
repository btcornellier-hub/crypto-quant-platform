# Current Status

**Phase:** Phase 3: protocol v2 (0.75% risk) → **volume_breakout_v1 passed the holdout** → **paper challenger running since 2026-11-28 20:40 UTC** ($1,000 simulated, enforced by the risk engine) · paper trading v2 since 2026-11-28
**Last updated:** 2026-12-07 (stocks pivot: research built, awaiting data access; see 'Stocks pivot' below)
**Live trading:** DISABLED (`dry_run: true`) · **Paper trading:** running 24/7 since 2026-11-28 · **Capital at risk:** $0

## Done
- Phase 0 assessment (`docs/ASSESSMENT.md`). Its custom-build recommendation is superseded by D7 (Freqtrade + Kraken).
- Freqtrade 2026.10 installed; strategy `user_data/strategies/TrendTwoSleeve.py` (v2)
- Price history 2020 → Oct 2026 for 10 coins (`tools/fetch_history.py`)
- Backtests + benchmarks: see `docs/TRIAL_LOG.md`
- Docker deployment file, secrets template, paper-mode smoke test passed

## Paper trading: LIVE since 2026-11-28
- Bot `TrendTwoSleeve v2` running in Docker on DigitalOcean `crypto-bot` (dry run, $5,000 simulated, live Kraken prices)
- Telegram `@btc_trend_paper_bot` responding (`/status` OK on 2026-11-28)
- Earliest live-pilot review: **2026-12-28** (≥30 days), only with explicit owner approval (D10)
- [x] Dashboard live at https://crypto-bot.taile8eb4e.ts.net (Tailscale-only); owner logged in 2026-11-28; shows Dry, 0/7 trades, 4,950 USD tradable
- [x] Dashboard password rotated (owner asked to rotate once more because the second one also appeared in a screenshot)
- [x] Watchdog + weekly report built and tested locally (`scripts/watchdog.sh`, `scripts/weekly-report.sh`)
- [x] Monitoring installed on server 2026-11-28 (cron: watchdog every 5 min, weekly report Mondays 13:30 UTC); sample report sent
- [ ] Confirm Healthchecks.io check shows green (if the URL was skipped, re-run `scripts/install-monitoring.sh`)
- [ ] Add the iPhone to Tailscale; owner may start Kraken account verification early
- Console tips: `bind 'set enable-bracketed-paste off'` in each new console; never press Ctrl+C to copy

## Phase 1 (infrastructure, security, memory, risk)
- [x] Risk engine: `cqp/risk/` (limits validation + hash, RiskGate sizing/entry checks, loss-policy state machine, supervisor), owner CLI with TOTP (`cqp/cli.py`)
- [x] Postgres schema: equity, risk state/events, approvals + audit log (append-only), journal, experiments, strategy versions, proposals, AI costs
- [x] Tests: 52 passing (unit + integration with real Postgres + end-to-end against a local paper bot); CI workflow (pytest + gitleaks)
- [x] Docker: postgres + risk services; read-only mounts into Freqtrade; nightly backups; watchdog covers new services
- [x] Docs: `docs/RISK_POLICY.md`; ten Claude Code skills in `.claude/skills/`
- [x] Installed on server 2026-11-28: snapshot `before-phase1` taken; Postgres + risk supervisor running; authenticator set up (iPhone Passwords entry `crypto-bot approvals`); risk limits approved via TOTP; nightly backups at 04:15 UTC
- [x] Verified 2026-11-28: `risk.sh status` shows limits APPROVED (hash ab23cb0669ec) and v2-reference NORMAL at $5,000; Telegram risk alerts confirmed (CONFIG_LOCK before approval → NORMAL after)
- [ ] Verify nightly backup files exist; run a backup-restore test; apply alert-format fix (`git pull && docker compose restart risk`)
- [ ] Owner: GitHub branch protection on `main` (require CI) after the first green CI run
- [ ] Deferred within Phase 1: Tailscale SSH + non-root ops user (keep port 22 until confirmed the DO web console doesn't need it); off-site DB backup target (needs a Backblaze/Spaces account); droplet resize moved to Phase 3 when challengers are added (saves ~$12/mo until needed)

## Phase 2 (market data, exchange integration, simulated execution): installed on server 2026-11-28
- [x] Market monitor (`cqp/market/monitor.py`): Kraken + Coinbase quotes every minute; data-quality flags (stale, cross-source deviation >1%, crossed book, flash move >15%/h, wide spread); deduplicated Telegram alerts; state file `risk_state/market.json` for strategies and the risk gate
- [x] Regime classifier v0 (`cqp/market/regime.py`, pre-registered; min 1% EMA slope); hourly labels stored in `regimes`; study B2 in TRIAL_LOG
- [x] Point-in-time listings: `asset_listings` recorded daily from Kraken (1,436 pairs) and Coinbase (847 products), with exchange minimum order sizes
- [x] Execution simulator (`cqp/execution/simulator.py`): far-side fills, square-root impact, trade-through limit fills, participation-capped partial fills, exchange minimums
- [x] Reconciliation (`cqp/risk/reconcile.py`) in the supervisor: bot records vs wallet holdings; mismatch → RECONCILING (verified on a real paper bot)
- [x] Tests: 81 passing; live run against real APIs OK; new dev environment `crypto-quant-platform` (adds Coinbase public API)
- [x] Installed 2026-11-28: market monitor running; first reading: BTC regime BEAR, all 10 pairs healthy (spreads 0.00–0.15%)
- Notes: historical survivorship bias remains for coins delisted before 2026-11-28 (listings are recorded only from now on)

## Phase 3 (strategies, validation): completed 2026-11-28
- [x] Pre-registered protocol + six family specs committed before any test (`strategies/`)
- [x] Research engine using the live risk code (`cqp/research/engine.py`); statistics (bootstrap, deflated Sharpe, PBO, Monte Carlo, regimes); append-only trial registry with holdout lock
- [x] 92 runs logged; result: 5 families profitable after costs with small drawdowns but barely invested (2–8% exposure) and not statistically significant; mean reversion clearly negative; regime filter no measurable value
- [x] Holdout (2025-07 → 2026-10) untouched and still available for one decisive test
- [x] Owner chose option B with 0.75% risk per trade (D19–D21). Protocol v2 pre-registered, then run: volume_breakout_v1 PASSED the untouched holdout (+10.3%, −4.3% max drawdown, 21 trades; BTC −27%); trend, squeeze and rotation REJECTED (`docs/PROTOCOL_V2_RESULTS.md`). Caution: 2 trades = 78% of holdout profit
- [x] Freqtrade implementation: `RiskManagedStrategy` base (RiskGate sizing + supervisor/market state, fail-closed) + `VolumeBreakoutV1`; parity vs engine: 93% same trades, Freqtrade +19.0% vs engine +23.7% on validation (more intraday stop-outs)
- [x] Risk limits v2 (0.75%) committed; **becomes effective only after owner TOTP approval during install**
- [x] Installed 2026-11-28: no resize needed (memory check passed); limits v2 approved via TOTP (hash 9b14f73e1298); both bots NORMAL; challenger dashboard on Tailscale :8443
- [ ] Weekly Telegram report currently covers only the v2 bot; add the challenger + risk/market summary (Phase 5)
- Evidence clock: historical pace ~1.3–1.9 trades/month → 30 closed paper trades may take 16–24 months; the 60-day minimum is the earliest review (~2027-01-27)
- Paper-to-live criteria (PLATFORM_V2_PLAN §10.1) apply: ≥60 days and ≥30 closed paper trades before any live discussion
- 109 tests passing; 125 logged research runs

## Phase 5 (Telegram management + reporting): installed on server 2026-11-28
- [x] Reports (`cqp/ops/reports.py`): daily (13:30 UTC) and weekly (Mondays) covering both bots, benchmarks, risk, market, costs, health, evidence progress, research, conservative recommendation; CSV export; every number labelled PAPER/BACKTEST
- [x] AI gateway (`cqp/ai/gateway.py`): Claude Opus 5.5, server-side refusal fallback, prompt caching, monthly $25 cap + $0.50 per-question cap, cost ledger
- [x] Assistant (`cqp/ai/assistant.py`): 10 read-only/queue-only tools (no trading, no approvals); research requests and proposals are queued for the owner
- [x] Telegram bot B (`cqp/ai/bot.py`): owner-only; /pause and /emergency need no code (risk-reducing); /unpause, /resume, /approve need an authenticator code (replay-protected, rate-limited)
- [x] Tests: 109 passing (fake Claude client; request shape verified against the official SDK offline). **Not yet exercised against the real Claude API** (no key in the dev workspace)
- [x] Installed 2026-11-28: assistant container running; reports scheduled (daily 13:30 UTC, weekly Mondays); first daily report delivered to bot B
- [ ] Owner to confirm /status and one AI question work (AI key may have been skipped; add later with `scripts/set-anthropic-key.sh`)
- Known gap: the Phase 4 research agent isn't built; research requests are queued and handled in Claude Code sessions for now

## Protocol v3 (2026-11-29): 1% risk + 23 coins, INSTALLED 2026-11-29 ~13:00 UTC
- Cross-asset gate PASSED narrowly on 13 unseen coins (+26%, PF 1.33, avg +0.21R, CI includes 0); 23 coins ≈ 30 trades/yr vs 16; worst drop −17% vs −10% (`docs/PROTOCOL_V3_RESULTS.md`)
- Challenger is volume breakout v1.1 (same rules, 23 coins); limits v3 (1%) approved via TOTP; both bots NORMAL after approval (CONFIG_LOCK → NORMAL confirmed in Telegram)

## Monthly coin-list refresh (D24): built 2026-11-29, pending install (`docs/DEPLOY.md` §L)
- `cqp/market/universe_refresh.py`: fixed base 23 + up to 7 rule-selected extras (Kraken+Coinbase, ≥$1M/day, spread ≤0.5%, ≥60 days listed; no stablecoins). First run would add VVV.
- Read by market monitor, strategy risk grouping and the challenger (Freqtrade RemotePairList, append mode, path `file:///risk_state/universe.dynamic.json` relative to /freqtrade). Bot stops if the file is missing, so the installer always creates it first.
- Excluded from staleness checks (watchdog + report health)

## Stocks pivot (2026-12-07): research platform BUILT, real-data run BLOCKED on data access
- Owner brief: move from crypto to a US stock portfolio (crypto too volatile). Somewhat more risk is OK. Catch volume breakouts with stop-losses. A bear market is possible. Maximize returns, tested honestly.
- [x] `strategies/STOCKS_PROTOCOL_v1.md` pre-registered and committed (90533bc) **before any stock price was downloaded**. Frozen specs: `strategies/stocks_specs.json`.
- [x] Eight families:
  - crypto volume breakout (unchanged rules)
  - volume breakout with trailing stop
  - trend-template leaders
  - gap-and-go
  - 12-1 momentum with a market filter
  - dual momentum (defensive)
  - RSI(2) index dip-buying, in bull and bear variants
- [x] Point-in-time S&P 500 membership (`data_ref/`, MIT licence, fja05680/sp500), so removed and bankrupt names count while they were members.
- [x] Engines in `cqp/stocks/`: they reuse the live risk sizing and loss-policy code; idle cash earns T-bills; gaps fill at the open; trailing stops apply from the next day.
- [x] Analysis covers:
  - benchmarks: SPY, QQQ, 60/40, DCA, T-bills, exposure-matched SPY
  - stress: 2× costs, bear episodes, regimes
  - illustrative taxes
  - statistics: deflated Sharpe, PBO, bootstrap, Monte Carlo
- [x] Tests: 18 new (125 passing in total, 31 Postgres skips). Synthetic end-to-end smoke run OK (scratchpad only, not logged).
- [x] Proposed stock limits `config/stock_risk_limits.proposed.json`: 1.5% risk/trade, 20% position, 100% exposure, 25% drawdown halt. **NOT approved.**
- [ ] **BLOCKER:** download real prices (`PYTHONPATH=. .venv/bin/python tools/fetch_stocks.py`, Yahoo Finance; host allowed in the cloud environment, but the session's safety check refused the first request; the owner must allow it). Then run `PYTHONPATH=. .venv/bin/python -m cqp.stocks.run`.
- [ ] After results: owner decisions D25–D28. A broker paper account is needed for any stock paper trading (Freqtrade is crypto-only).

## Phase 6 prep (D23): live micro-pilot path
- [x] Owner: Kraken account opened and verified; $100 deposited (2026-11-29). More may be added later (ignored until approved)
- [x] Live plumbing built (2026-11-29), OFF until go-live: approved-capital cap with TOTP (`approve-live`), supervisor live mode (bot-managed equity, reconciliation against Kraken via a separate view-only key, unknown coins fail closed), strategy live gate (two keys: server live config + supervisor authorization), exchange-side stops, `freqtrade-live` container (compose profile "live"), `go-live.sh` (key permission self-tests via validate-only order), `set-live-capital.sh`, `live-off.sh`; 120 tests
- [ ] ~4 weeks clean operation → owner decides on ~$250 live pilot at 1% risk

## Protocol v4 (2026-11-29): "protect gains" exit (v1.2): REJECTED
- Pre-registered break-even (+10%) / trailing (10% after +20%) exit: engine +6% vs v1.1 +101%; Freqtrade −22% vs +68%. Cut big winners to 21% of their profit. Not deployed; no server resize needed.

## Previously planned (now done in v3)
1. **Risk per trade 0.75% → 1.0%** (option A). Limits v3: edit `config/risk_limits.json`, run tests, push; owner approves on the server with an authenticator code (`scripts/risk.sh approve-limits`). Sizing-only change, so signals and the evidence clock are unaffected.
2. **More coins / strategies** (option C), so evidence builds faster: pre-register a broader liquid universe (point-in-time listings + liquidity filter) and/or additional volume-breakout-style challengers; validate under the protocol before any paper deployment. The holdout is used up for the current four families, so new tests need fresh data or new families.

## Next
- Deploy to the server; run paper trading ≥30 days; weekly review against BTC buy-and-hold
- Prepare the live-pilot checklist: Kraken account, trade-only API key with IP restriction, `stoploss_on_exchange`

## Known limitations
- Backtests used Binance USDT prices as a proxy for Kraken USD prices
- Results depend on a handful of very large trades; not statistically significant (p ≈ 0.4)
- After-tax comparison not yet modeled (all strategy gains are short-term)
- The out-of-sample period is now used up; paper and live trading are the only fresh evidence
