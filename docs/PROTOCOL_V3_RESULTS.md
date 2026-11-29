# Protocol v3 Results: 1% risk, 23 coins (BACKTEST: historical simulation)

*Run 2026-11-29 under `strategies/PROTOCOL_v3.md`, committed before testing. Strategy volume_breakout_v1 with unchanged rules; $1,000; all costs; live risk code. Period 2020-01 → 2026-10 (each coin from its first data).*

## Gate (Test A): the 13 coins never used before: **PASSED (narrowly)**
| | Return | Worst drop | Trades | Profit factor | Avg result per trade (R) |
|---|---|---|---|---|---|
| New 13 coins, base costs | +26.1% | -16.1% | 139 | 1.33 | +0.21 |
| New 13 coins, 1.5× costs | +16.8% | -18.0% | 139 | 1.21 | +0.14 |

The 90% confidence range for the average result per trade is **-0.05R to +0.49R. It includes zero.** By coin (trades, $): ADA 20/+182, BCH 21/-43, LINK 18/+71, LTC 23/-91, NEAR 18/+92, ONDO 1/+21, SUI 8/+27, TAO 7/-37, XLM 8/-1, ZEC 15/+40.

## Informational (Test B): universe size
| Universe | Return | Worst drop | Trades | Profit factor | Avg R | Trades/year |
|---|---|---|---|---|---|---|
| Original 10 coins | +93.9% | -10.4% | 108 | 2.37 | +0.88 | 15.8 |
| All 23 coins | +101.3% | -16.6% | 207 | 1.70 | +0.47 | 30.3 |

## Plain-English reading
- **On coins it had never seen, the strategy still made money**, so the rules aren't just fitted to the original coins. But its average result per trade was about **a quarter** of what it showed on the original 10. The edge looks real but thin, and the earlier results were probably flattered by a few meme-coin runs.
- **23 coins roughly doubles the number of trades (~16 → ~30 a year)**, so the 30-trade paper minimum could be reached in about a year instead of two.
- **The cost is deeper dips:** the historical worst drop went from −10% to about −17%. Expect the 10% account stop to trigger occasionally; you'd review and use `/resume`.
- Per the pre-registered rule, **volume breakout v1.1 (23 coins, 1% risk) replaces v1 as the paper challenger.** v1 had 0 trades, so no evidence was lost.
