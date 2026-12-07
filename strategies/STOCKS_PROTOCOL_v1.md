# Stocks Validation Protocol v1 (pre-registered 2026-12-07, BEFORE any stock price data was downloaded)

**Owner brief (2026-12-07):** move from crypto to a US stock portfolio, because crypto is too volatile. Accept somewhat more risk than the crypto setup. Main goal: **catch volume-driven breakouts for big upside, with stop-losses that cut losers quickly**. Expect a possible bear market. Maximize returns, but test honestly.

The crypto rules carry over unchanged:
- No leverage, shorting, options, or inverse/leveraged ETFs (P1). Changing this needs a new logged owner decision.
- Spot (cash) long-only.
- Strategies only propose trades. Sizing and the account loss limits come from the same risk code as live trading (`cqp.risk.gate.position_size`, `cqp.risk.policy.decide`).
- Every run is logged in `research/stock_trial_registry.jsonl`. The holdout is opened once per family version.

## 1. Data (fixed now)
- **Prices:** daily OHLCV adjusted for splits and dividends (Yahoo Finance chart API), 2000-01-01 → latest available.
  - Signals use adjusted prices.
  - The liquidity filter uses raw close × volume.
- **Universe: point-in-time S&P 500 membership** (`data_ref/sp500_ticker_start_end.csv`, from github.com/fja05680/sp500, updated 2026-09).
  - A stock is eligible on day *t* only if it was an index member on *t*.
  - Members removed after 2026-09 keep their last known status.
- **Liquidity filter on day *t*:** price ≥ $5, 20-day median dollar volume ≥ $20M, ≥ 250 days of history.
- **Known bias (reported, not hidden):** Yahoo has no data for many delisted or acquired companies.
  - Coverage (the share of member-days with data) is reported for each year.
  - Missing names are disproportionately failures, so **results are biased upward**. Treat them as an optimistic ceiling.
  - Tickers reused by a different company are a further small error source.
- **ETFs:**
  - Benchmarks and allocation strategies: SPY, QQQ, IWM, EFA, IEF, AGG, TLT, GLD, BIL.
  - Cash yield: 13-week T-bill (^IRX). **Idle cash earns the T-bill rate in every strategy and benchmark.**

## 2. Splits (fixed now)
| Split | Dates | Bear markets inside |
|---|---|---|
| Development (tuning allowed, grids only) | 2000-01-01 → 2012-12-31 | 2000–02 dot-com, 2008–09 GFC, 2011 |
| Validation (defaults only) | 2013-01-01 → 2022-12-31 | 2018 Q4, 2020 COVID crash, 2022 bear |
| **Holdout (opened once)** | 2023-01-01 → latest | 2025 tariff shock, plus whatever the data shows |

## 3. Costs, account and risk (research settings, proposed limits, NOT approved for live)
- **Capital:** $10,000 (illustrative; results are in %). Fractional shares are assumed.
- **Costs:**
  - Commission $0.
  - `fee_per_side` 0.05%: spread and regulatory fees.
  - Square-root market impact.
  - Slippage allowance 0.10% in sizing.
  - **Stress test: 2× costs.**
- **Fills:** signals are computed at day *t*'s close. Orders fill at day *t+1*'s open, never the signal close.
- **Gaps:** a stop hit by a gap fills at the open, not at the stop price.
- **Proposed stock limits** (`config/stock_risk_limits.proposed.json`, owner asked for "a little more risky"):

  | Limit | Value |
  |---|---|
  | Risk per trade | 1.5% of equity (costs included) |
  | Max position | 20% |
  | Max exposure | 100% (no leverage) |
  | Daily loss limit | 4% |
  | Weekly loss limit | 8% |
  | Drawdown halt | 25% |
  | Max entries per day | 4 |
  | Halt resume | after 7 days (research convention) |

  All values are within the hard ceilings in `cqp/risk/limits.py`.
- **Risk sweep (illustrative):** 0.75% / 1.0% / 1.5% / 2.0% risk per trade, on development + validation only.

## 4. Strategy families (rules and defaults fixed now; grids for the development split only)
"Breakout day" B means: close > highest high of the prior N days.

| # | Family | Entry (at next open) | Stop / exit | Defaults | Dev grid |
|---|---|---|---|---|---|
| 1 | `svb_v1`: crypto volume breakout, unchanged | B with N=20; volume > 2× 20-day average; close in top 25% of the day's range | Stop at entry − 2×ATR(20); exit on close < 10-day low; 15-day time limit | N=20, vol_mult=2 | none (cross-asset test of the crypto rules) |
| 2 | `vbo_trail_v1`: volume breakout, let winners run | B with N=50; volume ≥ 2.5× 50-day average; close in top 25% of range; close > 50-day SMA | Initial stop at entry − `init_stop`; **trailing stop at `trail` below the highest close**, raised at the close and effective next day; no time limit | init_stop=8%, trail=15% | init_stop {6, 8, 10}%, trail {10, 15, 20, 25}% |
| 3 | `leader_bo_v1`: trend-template leaders | Stage 2: close > SMA50 > SMA150 > SMA200; SMA200 up over 20 days; close ≥ 0.75× 52-week high; close ≥ 1.3× 52-week low; 12-month return in the universe's top 30%. Plus B with N=20 on volume ≥ 1.5× 50-day average | Initial stop at entry − 8%; exit on close < SMA50 or trailing stop 20% below the highest close | as stated | init_stop {6, 8, 10}%, trail {15, 20, 25}% |
| 4 | `gap_go_v1`: news/earnings gap continuation | Open ≥ 1.05× prior close; volume ≥ 3× 50-day average; close ≥ open; close in top 30% of range | Initial stop at the gap day's low (capped at 12% below entry); trailing stop 15% below the highest close; 60-day time limit | gap=5%, vol_mult=3 | gap {4, 6, 8}%, trail {10, 15, 20}% |
| 5 | `xs_mom_v1`: cross-sectional momentum (Jegadeesh-Titman 12-1) | Monthly: equal-weight top 20 eligible stocks by 12-1-month return. **Market filter:** if SPY < its 200-day SMA at month end, hold T-bills | Monthly rebalance | k=20 | k {10, 20, 40} |
| 6 | `dual_mom_v1`: Antonacci dual momentum (defensive core) | Monthly: if SPY's 12-month return > T-bill return, hold the better of SPY and EFA; else hold IEF | Monthly rebalance | lookback=12 | lookback {6, 9, 12} |
| 7 | `idx_rsi2_v1`: index dip-buying (Connors) | SPY or QQQ: RSI(2) < 10 and close > SMA200 | Exit on close > SMA5, 10-day limit, stop 2×ATR(20) | thr=10 | thr {5, 10, 15} |
| 8 | `idx_rsi2_bear_v1`: bear-market dip-buying | Same as 7, but only when close < SMA200; RSI(2) < 5 | Same as 7 | thr=5 | thr {3, 5, 10} |

- **Entry ranking (families 1–4):** when there are more candidates than slots, rank by 20-day return, then volume ratio.
- **Market-filter test (like crypto family 6):** families 1–4 are also run with a filter that blocks entries while SPY < its 200-day SMA, on development + validation.
  - The filter is adopted for the holdout run only if it improves validation return at 2× costs **and** does not worsen max drawdown by more than 3 points.
  - This decision is made on validation, then frozen.
- **Combination (`core_sat_v1`, pre-registered):** 50% `dual_mom_v1` + 50% the best breakout family (by validation Sharpe), rebalanced monthly. Evaluated on the holdout only if both parts pass the gates.

## 5. Gates (holdout; all must pass for PAPER CANDIDATE)
1. Net CAGR > 0 at **2× costs**.
2. Net return ≥ **exposure-matched SPY**: SPY in proportion to the strategy's average exposure, the rest in T-bills.
3. Max drawdown no worse than −30%.
4. ≥ 30 trades (trade families) or ≥ 24 rebalances (allocation families).

**Secondary (downgrade to INVESTIGATE if failed):**
- Validation net CAGR > 0 at 2× costs.
- Development grid PBO < 0.5.

**Return label (informational, this is the owner's main question):**
- "BEATS SPY": holdout and validation net CAGR ≥ SPY buy-and-hold.
- Otherwise "LOWER RETURN THAN SPY" (even if it passed on risk-adjusted terms).

## 6. Reported for every family (same as crypto, plus more)
- **Performance:** total return, CAGR, max drawdown, Sharpe, Sortino, trades, win rate, profit factor, expectancy (R), average days held, average exposure, fees, same-day stop-outs (pattern-day-trader relevance).
- **Statistics:**
  - bootstrap 90% CI of expectancy
  - block-bootstrap Sharpe CI
  - **deflated Sharpe ratio** using the total trial count across crypto and stocks
  - PBO (CSCV) on the development grid
  - Monte Carlo reshuffled drawdown (p50/p95)
- **Regimes and stress:** returns by market regime (SPY above/below its 200-day SMA), and per **bear episode**, defined mechanically as SPY falling ≥ 15% from its prior peak, measured peak to trough.
- **Concentration:** share of profit from the top 5 trades.
- **Benchmarks** (same period, same costs, cash at T-bill rate): SPY buy-and-hold, QQQ buy-and-hold, 60/40 SPY/IEF (monthly rebalance), DCA into SPY over 12 months, T-bills, exposure-matched SPY.
- **Taxes (illustrative):**
  - Strategy realized gains taxed yearly at an **assumed 24% short-term federal rate**, with loss carry-forward. Florida has no state income tax.
  - Buy-and-hold taxed once at the end at an assumed 15% long-term rate.
  - The owner's real bracket may differ; this is not tax advice.

## 7. Outcomes
- **Pass:** PAPER CANDIDATE.
  - Paper trading only, through a broker paper account. Not built yet; needs a broker decision.
  - Live trading needs the owner's explicit approval and an authenticator-approved stock limits file.
- **No family passes:** say so plainly and recommend the best passive or defensive option the data supports.
- **Multiple testing:** the crypto trial count (134) carries over and is added to the stock trial count for the deflated Sharpe ratio.
