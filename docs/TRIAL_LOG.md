# Trial Log (every backtest run is recorded here, including failures)

Data: Binance spot USDT 1h candles (proxy for Kraken USD), resampled. Fees are charged on both entry and exit.
Development period: 2021-01-01 → 2023-12-31. Out-of-sample: 2024-01-01 → 2026-10-31, **used once for v2; now consumed.**
Benchmark numbers come from `tools/benchmarks.py` (each buy pays the same 0.8% fee).

| # | Date | Version | Period | Fee/side | Trades | Net result ($5k start) | Max drawdown (wallet) | Outcome |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-11-25 | v1 (4h) | Dev | 0.8% | 312 | +32% | 52% | **Rejected.** Fees ≈ $4.7k; meme stop bug (trailing from entry) |
| 2 | 2026-11-25 | v2 (daily) | Dev | 0.8% | 79 | +389% | 52% | Passed to OOS. **Concentrated:** one SOL trade (+486%) produced most of the profit |
| 3 | 2026-11-25 | v2 | **OOS** | 0.8% | 102 | +70.5% (CAGR 20.7%), Sharpe 0.77 | 34% | See below |
| 4 | 2026-11-25 | v2 | **OOS** | 1.2% (stress) | 102 | +53.9% (CAGR 16.5%), Sharpe 0.65 | 37% | Survives the cost stress |

## Out-of-sample comparison (2024-01 → 2026-10)
| | Total | CAGR | Max drawdown | Sharpe |
|---|---|---|---|---|
| **TrendTwoSleeve v2** | **+70.5%** | **+20.7%** | **−34%** | **0.77** |
| Buy & hold BTC | +75.6% | +22.0% | −53% | 0.66 |
| Buy & hold ETH | −4.1% | −1.5% | −68% | 0.31 |
| 50/50 BTC/ETH | +35.8% | +11.4% | −59% | 0.47 |
| Equal-weight BTC/ETH/SOL/XRP | +39.3% | +12.4% | −64% | 0.49 |
| Cash | 0% | 0% | 0% | — |

**Interpretation.** In the out-of-sample period, v2 made about the same money as simply holding BTC, with roughly a third smaller worst-case loss. It beat ETH, the 50/50 mix and the equal-weight basket. The meme sleeve contributed modestly (PEPE, PENGU and BONK were positive; SHIB and DOGE were slightly negative). The core BTC/ETH trades lost money; one XRP trade (+331%) carried the result.

**Statistical caution.** The p-value is 0.39, so the result is not statistically significant. Results depend on a few large trades. All gains would be short-term and taxed as ordinary income, while buy-and-hold BTC would mostly qualify for long-term rates. **After tax, buy-and-hold BTC was likely as good or better over this window.** The genuine, demonstrated benefit is smaller drawdowns, not higher returns.

## Baseline study B1 (2026-11-28): fixed 3% stop / 6% target bracket, random entries
Not a strategy test. It measures the cost hurdle for the owner-proposed reference exits. 4,000 random hourly entries per coin, 2021-01 → 2026-10 (Binance proxy data); first touch of +6% / −3% (stop assumed first if both occur in the same hour).

| Coin | Win rate | Median hours to exit | Net EV/trade @0.8% taker/side | @0.4% maker/side |
|---|---|---|---|---|
| BTC | 35.7% | 52 | −1.39% | −0.59% |
| ETH | 35.6% | 30 | −1.40% | −0.60% |
| SOL | 32.7% | 15 | −1.65% | −0.85% |
| DOGE | 30.9% | 17 | −1.82% | −1.02% |

Break-even win rate ≈ 51% (taker) / 42% (maker). Conclusion: this bracket requires a very large entry edge plus maker execution; keep it as a reference only (PLATFORM_V2_PLAN §4.2).

## Descriptive study B2 (2026-11-28): regime classifier v0 on BTC daily, 2020 → Oct 2026
Not a strategy test. It checks that the pre-registered labels match known history. Uses Binance proxy data. **Note:** it includes the 2025-07+ holdout period, but only for this filter's descriptive check; no strategy was evaluated.

| Year | BEAR | BULL | SIDEWAYS |
|---|---|---|---|
| 2021 | 24% | 63% | 13% |
| 2022 | 91% | 1% | 8% |
| 2023 | 13% | 70% | 17% |
| 2024 | 11% | 70% | 19% |
| 2025 | 28% | 51% | 21% |
| 2026 (to Oct) | 60% | 27% | 13% |

BTC next-30-day return after each label (overlapping windows, in-sample):
- BEAR: mean +1.7% / median +1.5% (n=791)
- BULL: mean +6.4% / median +2.0% (n=1203)
- SIDEWAYS: mean +3.8% / median +2.5% (n=352)

**Interpretation:** the labels are sensible, but the label alone is a weak predictor. Its value must be shown as a filter inside strategies (Phase 3). Classifier fix before any historical use: a minimum 1% EMA slope over 20 days for BULL/BEAR (flat markets were mislabelled in unit tests).

## Descriptive study B3 (2026-11-29): profit given back after a peak (volume_breakout_v1, 23 coins, 1% risk, 2020 → Oct 2026)
Analysis re-run of an already-logged configuration, recorded in the registry as `analysis_rerun_mfe_giveback`. Peaks use daily intraday highs, so not all of the gap is capturable.
- 207 trades, net P&L ≈ $1,013.
- 38 trades (18%) were up ≥10% at some point but closed at a loss.
- 32 trades peaked at ≥15% and kept less than 1/3 of the peak; 20 of them ended as losses. Profit given back from the peak on those 32 ≈ $1,178.
- The largest winners kept most of their gains (PEPE peak +298% → exit +218%; ADA +184% → +162%).

**Conclusion:** a break-even / trailing-stop exit is worth testing as a pre-registered variant (v1.2), ideally side by side in paper trading. Pending owner approval of the +$12/mo server upgrade.

## Protocol v4 (2026-11-29): volume breakout v1.2 "protect gains" exit: **REJECTED**
Pre-registered rule: break-even stop once the price is +10%; trail 10% below the peak once it's +20%. 23 coins, 1% risk.

| | Research engine 2020 → 2026-10 | Freqtrade (hourly stops) 2023 → 2026-10 |
|---|---|---|
| v1.1 (current) | +101%, max DD −17%, 207 trades, win 43% | +68%, max DD −12%, 169 trades, win 36% |
| v1.2 (protect gains) | +6%, max DD −20%, 251 trades, win 56% | **−22%**, max DD −27%, 220 trades, win 54% |

- v1.2 kept only 21% of the profit from v1.1's 10 biggest winners (PEPE +$149 became −$4).
- The trailing stop sells on normal crypto pullbacks (daily swings of 5–10%) before the big runs continue.
- **Lesson:** the profit "given back" (study B3) is the price of catching the big runs that pay for the whole strategy. Tightening exits raises the win rate but destroys the edge.
- Not deployed, so no server upgrade needed. Any future exit idea must be a new pre-registered hypothesis (e.g. much wider trails), tested on new paper data.
