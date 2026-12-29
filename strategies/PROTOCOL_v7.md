# Protocol v7: maker (resting limit order) execution for volume_breakout v1.1 (pre-registered 2026-12-29)

**Change tested:** execution only; signals, exits, stops and sizing are unchanged.
- Today v1.1 prices limit orders on the "other" side of the book, so they fill at once as taker (0.80% fee on Kraken tier 1).
- The maker version rests the buy order **below the open** of the entry day and waits up to **24 hours**. If unfilled, it's cancelled and the trade is skipped.

## Model (Freqtrade backtest, 2023-01-01 → 2026-11-30, hourly fill checks, 23 coins)
- **Entry:** limit at entry-day open × (1 − offset). Filled only if the price trades down to it within 24h. **Primary offset 0.25%**; sensitivity 0.10% and 0.50% (reported, not gated).
- **Fees:** entries 0.40% (maker).
- **Exit accounting A (primary, conservative):** every exit pays taker 0.80%.
- **Exit accounting B (upper bound, report only):** signal and time exits pay maker 0.40% at the open; stop exits pay taker 0.80%.
- **Baseline:** v1.1 as deployed (all taker, 0.80%) on the same period and data: +90.3%, PF 1.84, 168 trades.

## Adoption gate (offset 0.25%, accounting A; all required)
1. Net return > baseline.
2. Profit factor ≥ baseline.
3. Max drawdown no worse than baseline by more than 3 points.

If it passes, it becomes v1.4 (paper), replacing v1.1's execution after owner approval. Also reported: entry fill rate (filled / signalled), and the trades missed.

Caveat: the data has been used before for this signal family. The change affects costs and fills, not signal selection.
