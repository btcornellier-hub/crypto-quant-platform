# Phase 3 Validation Report (BACKTEST: historical simulation, not live results)

*Run 2026-11-28 under the pre-registered protocol (`strategies/PROTOCOL.md`, committed before testing). Starting capital $1,000. Costs: 0.8% fee per side + spread + market impact. Risk rules identical to the live risk engine. Every run (92) is logged in `research/trial_registry.jsonl`. **The holdout period (Jul 2025 – Oct 2026) was NOT opened**, because no family passed gates 1–2, so it remains clean for future tests.*

## Verdict
**All six families are REJECTED for promotion under the pre-registered gates.** None becomes a paper challenger candidate by the rules.

| Family | Gate 1 (development) | Gate 2 (validation vs benchmark) | Classification |
|---|---|---|---|
| trend_breakout_v3 | pass | FAIL | **REJECT** |
| regime_filter_test | pass | FAIL | **REJECT** |
| rs_rotation_v1 | pass | FAIL | **REJECT** |
| squeeze_breakout_v1 | pass | FAIL | **REJECT** |
| volume_breakout_v1 | pass | FAIL | **REJECT** |
| range_reversion_v1 | FAIL | FAIL | **REJECT** |

## Validation period (Jan 2023 – Jun 2025): strategies vs benchmarks

| | Total return | Max drawdown | Sharpe | Trades | Avg exposure | Expectancy per trade (R) [90% CI] | Deflated Sharpe prob. |
|---|---|---|---|---|---|---|---|
| trend_breakout_v3 | +29.1% | -9.6% | 1.10 | 85 | 7.5% | +1.07 [+0.30, +1.94] | 0.27 |
| regime_filter_test | +30.0% | -9.4% | 1.13 | 85 | 7.6% | +1.10 [+0.33, +1.97] | 0.29 |
| rs_rotation_v1 | +15.8% | -5.8% | 0.93 | 78 | 6.4% | +0.68 [-0.09, +1.67] | 0.19 |
| squeeze_breakout_v1 | +13.2% | -3.4% | 1.04 | 69 | 2.5% | +0.64 [+0.02, +1.45] | 0.22 |
| volume_breakout_v1 | +14.5% | -2.7% | 1.26 | 59 | 1.9% | +0.79 [+0.23, +1.48] | 0.35 |
| range_reversion_v1 | -3.7% | -4.1% | -0.97 | 127 | 0.9% | -0.10 [-0.17, -0.03] | 0.00 |
| *BTC buy-and-hold* | +544.8% | -28.1% | 1.78 | — | — | — | — |
| *ETH buy-and-hold* | +107.1% | -63.8% | 0.78 | — | — | — | — |
| *50/50 BTC/ETH* | +325.9% | -40.0% | 1.41 | — | — | — | — |
| *Exposure-matched 30% BTC / 70% cash* | +162.5% | -20.5% | 1.52 | — | — | — | — |
| *Cash* | +0.0% | 0.0% | 0.00 | — | — | — | — |

## Development period (2020 – 2022, incl. the 2022 crash)

| | Total return | Max drawdown | Sharpe | Trades | Sensitivity grid: share of settings profitable |
|---|---|---|---|---|---|
| trend_breakout_v3 | +38.7% | -6.8% | 1.41 | 37 | 100% |
| regime_filter_test | +35.1% | -8.1% | 1.28 | 47 | 100% |
| rs_rotation_v1 | +65.1% | -12.1% | 1.32 | 33 | 100% |
| squeeze_breakout_v1 | +2.2% | -5.2% | 0.28 | 48 | 78% |
| volume_breakout_v1 | +10.0% | -3.0% | 0.87 | 35 | 100% |
| range_reversion_v1 | -1.0% | -1.8% | -0.35 | 63 | 0% |
| *BTC buy-and-hold* | +129.7% | -76.6% | 0.76 | — | — |
| *ETH buy-and-hold* | +814.7% | -79.3% | 1.26 | — | — |
| *50/50 BTC/ETH* | +472.2% | -77.8% | 1.12 | — | — |
| *Exposure-matched 30% BTC / 70% cash* | +38.7% | -61.3% | 0.47 | — | — |
| *Cash* | +0.0% | 0.0% | 0.00 | — | — |

## Cost and delay stress (validation, total return)

| Family | Base | 1.5× costs | 2× | 3× | +1 day delay |
|---|---|---|---|---|---|
| trend_breakout_v3 | +29.1% | +27.0% | +21.5% | +20.9% | +28.2% |
| regime_filter_test | +30.0% | +27.9% | +22.3% | +18.2% | +29.0% |
| rs_rotation_v1 | +15.8% | +14.3% | +12.8% | +10.0% | +11.8% |
| squeeze_breakout_v1 | +13.2% | +11.4% | +9.7% | +6.3% | +14.9% |
| volume_breakout_v1 | +14.5% | +13.0% | +11.5% | +8.6% | +20.8% |
| range_reversion_v1 | -3.7% | -5.8% | -7.9% | -11.7% | -2.2% |

## What the evidence says (plain English)

1. **Five of six families made money after all costs, in both periods, and survived triple costs.** Their worst drawdowns were small (−3% to −12%). Per-trade expectancy was positive in the validation period, and for four of them the 90% confidence interval excludes zero: trend, regime-filter variant, squeeze and volume breakout. That is *some* evidence of a real, small edge.
2. **But they are not statistically convincing after accounting for 61 configurations tested.** Deflated Sharpe probabilities are 0.19–0.35, against the ~0.90 we require. The overfitting check (PBO ≈ 0.5 for trend and rotation) says in-sample rankings of settings carried little information. We used the pre-set defaults precisely for this reason.
3. **They fail gate 2 for a structural reason: they are barely invested.**
   - Average exposure was **2–8%** of capital, though up to 30% is allowed. The 0.3%-risk-per-trade rule combined with volatility-based stops (~10–15% below entry) produces ~2–3% positions, so the account is mostly cash.
   - The pre-registered benchmark held 30% in Bitcoin during a strong bull market (Bitcoin +545% in the validation period), and no mostly-cash strategy can match that Sharpe.
   - *This benchmark choice was ours and pre-registered. We do not change it after seeing results.*
4. **Mean reversion is decisively rejected.** It is negative in both periods, with a confidence interval entirely below zero. Fees destroy it, as predicted in the Phase 0 assessment.
5. **The Bitcoin regime filter added nothing measurable** (validation +29.1% with it vs +30.0% without).
6. **Business reality:**
   - The best family earned about **+11% a year** on $1,000 in validation, roughly **$110/year**, against **$540–720/year** of planned operating costs.
   - Over the same period, simply holding Bitcoin returned +545%, though with a −77% drawdown in 2022 that these strategies avoided.
   - **On this evidence, at this capital and these risk limits, the trading system cannot pay for itself.** A passive allocation sized to your risk tolerance would have produced far more money, with much larger swings.

## Integrity notes
- One engine smoke test (trial #1) was run before the registry existed; it is logged and counted.
- The validation period has now been used once by these families. Any revised version tested on it is weaker evidence; **the untouched holdout remains the decisive test** for any future revision.
