# Phase 3 Validation Protocol (pre-registered 2026-11-28, before any Phase 3 test was run)

Applies to every family in `specs.json`. Changing anything here or in `specs.json` after testing begins requires a new spec version, and every run is logged to `research/trial_registry.jsonl` automatically.

## Shared rules
- **Universe:** the 10 pairs in `config/universe.json`.
  - A pair is eligible on day *t* only with ≥120 days of history and a trailing 30-day median dollar volume ≥ $1M (point-in-time; uses only data up to *t*).
  - Survivorship caveat: all 10 coins exist today; coins that died earlier are absent.
- **Timing:** signals use day *t*'s close; orders fill at day *t+1*'s open. No same-bar fills.
- **Stops:** a stop price is fixed at entry.
  - If a day's low touches it, we exit at the stop price.
  - If the day *opens* below the stop, we exit at the open (gap, pessimistic).
- **Sizing:** `cqp.risk.gate.position_size` with the approved limits (0.3% equity risk including costs, 10% max position, 30% max exposure).
  - Max 6 entries per day; max 3 positions per group (meme); no adding to positions.
- **Account loss policy:** `cqp.risk.policy` (daily 2%, weekly 5%, drawdown 10%), evaluated on daily closes.
  - A halt in a backtest resumes after a 7-day cooling-off with reset baselines. This simulates an owner review; live, it needs the owner's code.
- **Costs** (base case):
  - 0.8% taker fee per side
  - plus half-spread: core 0.01%, meme 0.08% (rounded up from 2026-11-28 measurements)
  - plus square-root market impact (`cqp.execution.simulator`, using the pair's 30-day volatility and volume)
  - Stress cases: costs ×1.5, ×2 and ×3; plus a one-extra-day execution delay.
- **Data:** Binance USDT daily candles as a proxy for Kraken USD. Starting capital $1,000.

## Fixed data splits
- **Development:** start of data → 2022-12-31
- **Validation:** 2023-01-01 → 2025-06-30
- **Holdout:** 2025-07-01 → 2026-10-31. Opened **once per spec version**, only for families that pass validation; the registry refuses a second opening.

## Parameter discipline
- Each family has **default parameters fixed now**. Only the defaults are evaluated for pass/fail.
- The sensitivity grid runs on the development period only, to check for a plateau (robustness). **It is never used to choose parameters.**

## Benchmarks (same period, same costs)
- BTC buy-and-hold, ETH buy-and-hold, 50/50 BTC/ETH, monthly DCA into BTC, cash (0%)
- **Exposure-matched:** 30% BTC / 70% cash. This is the fair comparison, because strategies are capped at 30% exposure.

## Gates
1. **Development:** net return > 0 **and** profit factor > 1.1 **and** ≥ 60% of grid configurations net-positive (plateau).
2. **Validation:** net return > 0 at **1.5× costs** **and** Sharpe ≥ the exposure-matched benchmark's Sharpe.
3. **Holdout:** net return > 0 at base costs.

**Reporting:** trade count, bootstrap 90% CI of per-trade expectancy, deflated Sharpe probability (trial count = all configurations run across all families), Monte Carlo drawdown range, and results by BTC regime.

**Classification:**
- **Reject:** fails gate 1 or 2
- **Investigate:** passes 1–2 but fails 3, or the statistics are weak
- **Paper challenger candidate:** passes 1–3
- **No family may go live from backtests alone** (PLATFORM_V2_PLAN §10.1).
