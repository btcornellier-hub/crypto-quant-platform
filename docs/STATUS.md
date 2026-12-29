# Current Status

**Phase:** Phase 3: protocol v2 (0.75% risk) → **volume_breakout_v1 passed the holdout** → **paper challenger running since 2026-11-28 20:40 UTC** ($1,000 simulated, enforced by the risk engine) · paper trading v2 since 2026-11-28
**Last updated:** 2026-11-28 (owner paused work; see docs/ONE_PAGER.md) 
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

## 2026-12-29: v1.4 (limit-order entries) for the paper challenger: built, pending server install `scripts/install-v14.sh` (D29)
- Deployed config reproduces PROTOCOL_v7 primary exactly: +94.1%, PF 1.91, DD −11.4%, 162 trades (2023-01 → 2026-11, accounting A).
- Live bot (off) keeps v1.1 execution; a live switch to v1.4 would be a separate decision after paper fill evidence.

## Server follow-ups (2026-12-29)
- [x] Reddit: blocked: reddit.com/prefs/apps returns "Max clients have been reached" (Reddit gated new API apps in late 2026). Scout runs on news + CoinGecko; Reddit code path kept for later (owner decision 2026-12-29: skip for now; revisit if Reddit reopens access)
- [x] 30 Ubuntu updates applied and rebooted 2026-12-29 19:59 UTC; all 7 containers back, all bots NORMAL (do NOT run do-release-upgrade to 26.04 without a snapshot and a plan)
- [x] cloud-init: root password was stored in droplet setup data (SSH password login disabled); owner changed it with `passwd root` on 2026-12-29, so the stored copy is void. Notice file removal: owner step
- Leftover risk_state row for inactive volume-breakout-live (created 19:22 by the pre-update supervisor): status now shows it as INACTIVE and reports omit it
- Phase 6 live plumbing code is now on the server (pulled 2026-12-29); live remains OFF (no keys, no live.enabled)

## 2026-12-29: Trend breakout v3 paper bot at 2%: INSTALLED on the server 2026-12-29 (limits v4 approved with TOTP; all bots NORMAL; D28)
- Risk limits v4: `bot_overrides` (sizing only) for trend-breakout-v3: 2% / 20% / 60%. Other bots unchanged at 1% / 10% / 30%.
- Freqtrade check (1h detail, 23 coins, no supervisor halts): 2023-01 → 2026-11 +266% (CAGR 39.3%, PF 2.82, 133 trades, max underwater 14.3% equity / 26.8% balance); 2021-01 → 2026-11 +324% (CAGR 28.2%, PF 2.52, 181 trades, 25.3% / 36.6%).
- Expect the 10% drawdown halt to fire about twice a year (research engine: 15 halts 2020–2026); each restart needs the owner's code.
- BTC regime BEAR on 2026-12-29: the bot holds cash until it changes. Dashboard on Tailscale port 8444.

## 2026-12-29: Trend scout: INSTALLED on the server 2026-12-29 (first pass: 35 headlines, alert VVV; Reddit pending `set-reddit-key.sh`)
- Every 10 min (env CQP_SCOUT_MINUTES, min 5): CoinDesk/Cointelegraph/Decrypt RSS + CoinGecko trending (+ Reddit if `set-reddit-key.sh` run); verified against Kraken+Coinbase listing, ≥$1M volume, ≤0.5% spread, ≥60 days listed, volume ≥1.5× 7-day avg. Telegram alert = research lead only; 7-day cooldown per coin. First live dry run: VVV (trending #1, 2.8× volume), PUMP (#5, 2.1×).
- Reddit: environment tool cannot allowlist reddit.com for this dev workspace; server code path is unit-tested only.
- Risk grid (15 configs) + $20k bootstrap projection logged in TRIAL_LOG (in-sample, hypothetical).

## 2026-12-29: Protocol v9 adaptive selector: passed vs L1 (+96% vs +62%, 2021–26) but trailed fixed L2 (+134%), T1 (+118%), LS2 (+128%)

## 2026-12-29: derivatives (D26, research/paper, 1x)
- Kraken US perps: CFTC-regulated via Bitnomial; ~15% margin floor (~6.5x max), 8h funding, $0.0113/contract/side (fees waived to 2027-03-04)
- Freqtrade 2026.10 + `krakenfutures` verified 2026-12-29 in the dev environment: 194 USD perp pairs listed (PF_XBTUSD, PF_ETHUSD, PF_SOLUSD, PF_XRPUSD), live tickers and funding readable. This is Kraken's international futures venue; whether the same API serves US (Bitnomial) accounts is unverified. Exchange shows up to 100x/50x leverage: any paper futures bot must pin leverage to 1x
- Funding carry: FAILED (holdout −1.9%; 2020–24 +4.9%/yr). Real funding barely changes the v6 short results

## 2026-12-29: Protocol v7 maker entries PASSED (+94.1% vs +90.3%, PF 1.91 vs 1.84); v1.4 deployment awaiting owner approval

## 2026-12-29: short-side research (Protocol v6, D25 research-only)
- Both short families failed the pre-registered gates (lost 2020–2024, gained 2025–2026). Trend-short: +14.1% in 2022, +12.4% in 2026, −5% to −8% in up years
- Combined long+short (descriptive): +110% vs +101% long-only, same Sharpe (0.84 vs 0.85); smoother in bear years, worse in bull years
- Fee research: limit orders (0.40%/side) lift v1.1 Freqtrade backtest from +90% to +117% (upper bound). Candidate next test
- Kraken US perps exist since 2026-06-15 (BTC/ETH/SOL/XRP confirmed); Freqtrade compatibility unverified

## 2026-12-28: no paper trades yet; kickstart research (Protocol v5)
- v1.1 made 0 trades (2026-11-28 → 2026-12-27): no coin met the entry rule; 22/24 coins BEAR. Working as designed (stays in cash), not a bug
- Variants that trade more were tested: the best by the daily engine (C: 10-day high, 1.5× volume) was worse in Freqtrade (+53% vs +90%) and would have lost ~2% in December. Recommendation: keep v1.1
- Correction: v1.1 Freqtrade 2023–2026-10 = +90.3% (earlier report said +68.1%; not reproducible)

## Monthly coin-list refresh (D24): INSTALLED 2026-12-29 (December additions: VVV, PUMP, AVAX, INJ, AAVE, TON, ZRO → 30 coins)
- `cqp/market/universe_refresh.py`: fixed base 23 + up to 7 rule-selected extras (Kraken+Coinbase, ≥$1M/day, spread ≤0.5%, ≥60 days listed; no stablecoins). First run would add VVV.
- Read by market monitor, strategy risk grouping and the challenger (Freqtrade RemotePairList, append mode, path `file:///risk_state/universe.dynamic.json` relative to /freqtrade). Bot stops if the file is missing, so the installer always creates it first.
- Excluded from staleness checks (watchdog + report health)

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
