# Protocol v8: derivatives research (pre-registered 2026-12-29, before any v8 test). Authority: D26

**Data:**
- Binance USD-M perpetual funding rates (8-hourly), BTC/ETH/SOL/XRP, 2020-01 → 2026-11, used as a proxy for Kraken US perp funding (the venues differ; Kraken US also funds every 8h).
- Prices: existing daily spot data.

## Test A: funding carry (cash-and-carry), market-neutral
- **Position:** buy spot and short an equal amount of perp. Capital is split 50% spot / 50% perp margin, so perp notional equals spot notional (1x, no leverage).
- **Entry:** when the trailing 7-day average funding, annualised, is above **10%**.
- **Exit:** when the trailing 7-day average falls **below 0%**.
- **Signals:** evaluated daily at the close; executed at the next day's open.
- **Income:** funding received on the short perp notional (negative funding is paid).
- **Costs:**
  - spot 0.80% per side (taker), perp 0.05% per side
  - basis/slippage allowance 0.10% per side per leg
  - one round trip = about 1.9% of notional
- **Per-coin sleeve:** 25% of capital each.
- **Metric:** return on total capital.
- **Gates (all required):**
  1. Development 2020–2024 net > 0.
  2. Holdout 2025-01 → 2026-11 net > 0.
  3. Holdout annualised net > 3% (roughly a cash yield).
  4. Positive at 1.5× costs.
- **Report only:** results with spot maker fees (0.40%).

## Test B: re-run v6 short families with REAL funding (descriptive)
Same as Protocol v6, but funding is the actual daily sum of 8h rates on short notional (shorts receive positive funding) instead of 0 or a flat 10%. No gates; v6 verdicts stand.

**Risk:** price moves net out between spot and perp, except for basis risk. Exchange/counterparty and liquidation risk on the short leg (Kraken US margin floor ~15%; at 1x a liquidation needs roughly a 5–6× price rise) are noted, not modelled.
