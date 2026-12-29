# Protocol v6: short-side strategies (pre-registered 2026-12-29, before any short test)

**Authority:** D25, owner instruction "Run the tests on shorts". Research and backtest only; no paper or live deployment without a further decision.

**Instrument assumed:** Kraken Pro US perpetual futures (CFTC-regulated, via Bitnomial; launched 2026-06-15; confirmed assets BTC, ETH, SOL, XRP). Prices: the existing Binance spot daily data, used as a proxy for perp prices (perps track spot via funding).

## Families (mirror images of the existing long rules; defaults only, no parameter search)
| Family | Entry (at close, filled next open) | Exit | Stop | Max hold |
|---|---|---|---|---|
| `volume_breakdown_short_v1` | close < lowest low of prior 20 days AND volume > 2× SMA20(volume) AND close in bottom 25% of day's range | close > highest high of prior 10 days | entry + 2×ATR(20) | 15 days |
| `trend_breakdown_short_v1` | close < lowest low of prior 20 days AND close < EMA(100) AND BTC regime ≠ BULL | close > highest high of prior 10 days | entry + 2.5×ATR(20) | none |

**Sizing and limits:** identical to live (RiskGate, risk_limits v3): 1% risk per trade including costs, 10% position cap, 30% exposure cap, daily/weekly/drawdown policy. Notional ≤ 30% of equity means no effective leverage.

## Costs
- **Base:** futures fee 0.05% per side (Kraken futures tier-1 taker), plus the engine's spread and impact model, with no funding.
- **Stress (all must pass):**
  - 1.5× costs
  - funding charged to shorts at 10%/yr of notional
  - spot-level fees (0.80% per side)

## Data split
- **Development:** 2020-01-01 → 2024-12-31.
- **Holdout (never used for shorts):** 2025-01-01 → 2026-11-30. Opened once.

## Universes
- **Primary (decides pass/fail):** BTC, ETH, SOL, XRP.
- **Secondary (information only; perp availability unverified):** all 23 coins.

## Pass gates (primary universe, holdout; all required)
1. Net return > 0 and profit factor > 1.2.
2. Positive under each stress test separately.
3. Max drawdown no worse than −15%.
4. Development period also positive (no sign flip).

**Report only (no gate):** a combined book (long v1.1 on 23 coins + any passing short family on the primary 4) vs long-only, over the full period and the holdout.
