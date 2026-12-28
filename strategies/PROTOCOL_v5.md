# Protocol v5: "kickstart" variants (pre-registered 2026-12-28, before any v5 test)

**Context:**
- Paper challenger v1.1 made **0 trades** from 2026-11-28 to 2026-12-27. Kraken daily data confirms no coin met all three entry conditions; 22 of 24 coins are in a BEAR regime.
- The owner asked whether a strategy could trade more often.
- A variant is acceptable only if it trades more **without materially worse results**.

## Variants
All are volume_breakout_v1 with one or two settings changed. Every setting comes from the original pre-registered sensitivity grid (`specs.json`), so none was invented after seeing data.

| Variant | Breakout window N | Volume multiple | Notes |
|---|---|---|---|
| base (v1.1) | 20 days | 2.0× | current paper challenger |
| A | **10** days | 2.0× | the only variant that would have signalled in Dec 2026 (3 signals) |
| B | 20 days | **1.5×** | 0 signals in Dec 2026 |
| C | **10** days | **1.5×** | 3 signals in Dec 2026 |

Everything else is unchanged: exits, stops, 15-day limit, 1% risk, all limits, 23 coins, costs.

## Data
- **Main (already seen, so weaker evidence):** 2020-01 → 2026-10.
- **Fresh (never tested):** 2026-11 (one month; Binance proxy data). Reported only; far too short to decide anything.

## Gate for a variant to replace v1.1 as the paper challenger (all required, on the main period)
1. Trades per year ≥ **1.3×** base.
2. Net return ≥ **80%** of base's, and profit factor > 1.2.
3. Max drawdown no worse than base's by more than **3 points**.
4. Still positive at **1.5× costs**.

If several pass, choose the one with the higher return/drawdown ratio. If none pass, keep v1.1: **no change**.

## Honesty clause
Results on the main period are on data this family has already been tested on, so a pass shows "trades more without obviously hurting", not proof of a better edge. Any adopted variant restarts the paper evidence clock; v1.1's clock has 0 trades, so nothing is lost.
