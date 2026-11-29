# Protocol v4: protect gains (volume breakout v1.2), pre-registered 2026-11-29, before any v4 test

**Motivation:** study B3 (`docs/TRIAL_LOG.md`). 18% of trades were up ≥10% at some point but closed at a loss. The owner asked to capture more of the gains before they reverse.

## The rule: v1.2 = v1.1 plus one exit change, fixed now, no tuning
Entries, the initial stop (entry − 2×ATR), the 10-day-low exit and the 15-day time limit are all unchanged. Added:
1. **Break-even:** once the price has reached **+10%** above entry, the stop rises to **entry + 1.8%** (covers round-trip fees + slippage), so the trade can no longer end as a meaningful loss.
2. **Trailing:** once the price has reached **+20%**, the stop becomes **10% below the highest price reached** since entry, and only ever moves up.

These numbers come from study B3's descriptive bands (+10% / +15–20% peaks). They will not be changed after seeing results.

**Engine vs. live bot:**
- The research engine uses daily candles, so it raises the stop at the day's close, effective the next day. This is pessimistic: it can't know whether the high came before the low within a day.
- The live bot checks continuously, using the highest price it has recorded (`max_rate`).

## Sanity check (data already seen, so this is NOT proof)
- **Data:** 23 coins, 1% risk, $1,000, 2020-01 → 2026-10.
- Research engine: v1.1 vs v1.2.
- Freqtrade backtest (hourly detail): v1.1 vs v1.2, 2023-01 → 2026-10.
- **Gate:** v1.2 must not be clearly worse:
  - research-engine net return ≥ 80% of v1.1's
  - max drawdown no worse than v1.1's + 2 points
  - largest winners not truncated by more than half on average

## Decisive test: side-by-side paper trading
If the sanity check passes, v1.2 runs as a **second paper bot** next to v1.1, on the same 23 coins, live prices, risk limits v3 and $1,000 each. Both bots are compared once each has **≥ 30 closed trades**, on net P&L, max drawdown, profit given back from peaks, and P&L per trade. The owner then picks which continues. Neither is eligible for real money until PLATFORM_V2_PLAN §10.1 is met.
