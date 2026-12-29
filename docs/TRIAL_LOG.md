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

## Protocol v5 (2026-12-28): "kickstart" variants: research engine PASS, Freqtrade check FAIL → **not adopted**
Context: v1.1 made 0 paper trades from 2026-11-28 to 2026-12-27. Kraken data confirms no coin met the entry rule; 22 of 24 coins were BEAR; the high-volume days were sell-offs.

| Variant | Engine 2020 → 2026-10 | Trades/yr | Freqtrade 2023-01 → 2026-11 (hourly stops) |
|---|---|---|---|
| base v1.1 (20d, 2.0×) | +101%, DD −16.6% | 30 | **+90%**, PF 1.84, DD −11.5%, 43/yr |
| A (10d, 2.0×) | +117%, DD −16.7% | 34 | — (failed engine gate) |
| B (20d, 1.5×) | +146%, DD −19.3% | 40 | — |
| C (10d, 1.5×), selected by the engine rule | +183%, DD −18.8% | 49 | **+53%**, PF 1.40, DD −12.7%, 63/yr |

- November 2026 (fresh data): 0 trades for every variant.
- December 2026 (Kraken data): C would have taken 3 trades (2 stop-outs, 1 flat), about **−2% of the account** after risk sizing.
- **Decision recommended:** keep v1.1. The daily engine flatters faster-signal variants; the hourly-stop engine, which matches live behaviour more closely, contradicts it.
- **Reproducibility note:** the v4 Freqtrade figure for v1.1 (+68.1%, 169 trades) does not reproduce. Both the current code and the v4 commit give **+90.3% / 168 trades** for the same period on today's data. v1.2 reproduces (−22.4% vs −22.1%), so the v4 rejection stands. The +68% likely came from a local data difference in the earlier workspace, which no longer exists.

## Protocol v6 (2026-12-29): short-side strategies via perpetual futures (D25, research only), **both FAILED**
Base costs: 0.05%/side futures fee plus spread/impact, 1% risk, all limits. Primary universe BTC/ETH/SOL/XRP. Development 2020–2024; holdout 2025-01 → 2026-11 (opened once).

| Family (primary 4) | Dev 2020–24 | Holdout | Holdout PF / DD / trades | 1.5× costs | 10%/yr funding | Spot fees |
|---|---|---|---|---|---|---|
| volume_breakdown_short_v1 | −1.2% | +3.7% | 1.66 / −3.6% / 16 | +3.7% | +3.3% | +1.9% |
| trend_breakdown_short_v1 | −6.1% | **+10.3%** | 2.20 / −7.9% / 33 | +10.1% | +8.8% | +6.7% |

Failed gate: development period negative (gate 4). The all-23-coin universe (information only) was weaker: trend-short holdout +2.1%, PF 1.08.

**Descriptive (not a test), trend-short on the 4 coins by year:** 2020 −0.7%, 2021 −5.3%, **2022 +14.1%** (BTC −65%), 2023 −7.8%, 2024 −5.2%, 2025 −1.9%, **2026 +12.4%** (BTC −33%).

**Descriptive combined book (long v1.1 23 coins + trend-short 4 coins), 2020-01 → 2026-11:** +110.3%, max DD −17.4%, Sharpe 0.84, 306 trades, vs long-only +101.3%, −16.6%, 0.85, 207. By year (combined vs long): 2022 +5.0% vs −7.6%; 2026 +28.4% vs +11.7%; 2021 +0.2% vs +6.0%; 2023 −7.2% vs −0.9%; 2024 +30.9% vs +40.2%.

Implementation facts: Freqtrade has no Kraken spot-margin support; it has a `krakenfutures` connector (Kraken's international futures venue). Compatibility with Kraken's US perps (listed on Bitnomial) is unverified.

## Protocol v7 (2026-12-29): maker (resting limit) entries for v1.1, **PASSED**
Freqtrade, 2023-01 → 2026-11, hourly fill checks, 23 coins, 1% risk. Buy limit rests below the entry-day open for up to 24h; unfilled = skipped.

| Version | Return | PF | Max DD | Trades | Entries timed out | Baseline trades missed |
|---|---|---|---|---|---|---|
| v1.1 baseline (all taker 0.8%) | +90.3% | 1.84 | −11.5% | 168 | — | — |
| **Maker entry, 0.25% below open, all exits taker (primary)** | **+94.1%** | **1.91** | −11.4% | 162 | 4 | 8 |
| same, signal/time exits also maker (upper bound) | +98.1% | 1.96 | −11.3% | 162 | 4 | 8 |
| 0.10% below open (sensitivity), A / B | +111.5% / +115.7% | 2.04 / 2.09 | −11.4% / −11.3% | 164 | 0 | 4 |
| 0.50% below open (sensitivity), A / B | +103.7% / +107.9% | 2.03 / 2.07 | −11.4% / −11.3% | 157 | 9 | 18 |

- Gates (primary): return > baseline ✔, PF ≥ baseline ✔, DD within 3 points ✔ → **pass**.
- Exits in the baseline: 93 stops (always taker), 68 time, 7 signal.
- The improvement is not monotonic in the offset (+3.8 to +21.2 points). Which trades get missed matters more than the fee saving.

## Risk scaling, descriptive (2026-12-29): volume_breakout v1.1, research engine, 2020-01 → 2026-11, $1,000
| Setting | Total | Per year | Max DD | Sharpe | Drawdown halts | Worst / best year |
|---|---|---|---|---|---|---|
| 1% risk, 10% pos, 30% exposure (current) | +101.3% | +10.7% | −16.6% | 0.85 | 3 | −7.6% / +40.2% |
| 2% risk, 20% pos, 60% exposure | +241.6% | +19.4% | −27.7% | 0.86 | 9 | −11.5% / +66.4% |
| 3% risk, 30% pos, 90% exposure | +66.0% | +7.6% | −59.7% | 0.39 | 21 | −24.1% / +71.2% |
| 3% risk, same caps, no drawdown halt | +148.6% | +14.1% | −50.4% | 0.56 | 0 | −20.6% / +79.7% |
| BTC buy-and-hold | +727.9% | +35.8% | −76.6% | — | — | −64.2% / +301.7% |
| ETH buy-and-hold | +1173.6% | +44.5% | −79.3% | — | — | −67.5% / +463.1% |

The 30% position size exceeds the code's hard cap (25%); it was used for research only.

## Protocol v8 (2026-12-29): derivatives research (D26)
**A. Funding carry (long spot + equal short perp, 1x), BTC/ETH/SOL/XRP, 25% sleeve each: FAILED**

| Period | Total | Per year | Max DD | Round trips | Funding earned | Costs |
|---|---|---|---|---|---|---|
| Dev 2020–2024 | +27.3% | +4.9% | −3.3% | 45 | $407.60 | $135.01 |
| Holdout 2025-01 → 2026-11 | **−1.9%** | −1.0% | −1.9% | 12 | $12.45 | $31.34 |
| Holdout, 1.5× costs | −3.4% | −1.8% | −3.5% | 12 | $12.39 | $46.74 |
| Holdout, spot maker fees (info) | −0.7% | −0.4% | −0.8% | 12 | $12.50 | $19.48 |
| Dev, spot maker fees (info) | +32.9% | +5.9% | −1.2% | 45 | $414.47 | $85.42 |

Failed gates: holdout net, holdout > 3%/yr, holdout at 1.5× costs. Funding compressed in 2025–2026; costs exceeded funding earned.

**B. v6 shorts with actual funding (descriptive):** trend-short dev −6.5% (was −6.1% with 0 funding), holdout +10.4% (was +10.3%); volume-short dev −2.0%, holdout +3.8%. Funding changes results by less than 0.5 points; v6 verdicts stand.

## Protocol v9 (2026-12-29): walk-forward adaptive selection: PASSED its gates (vs L1), but beaten by three fixed books
2021-01 → 2026-11, $1,000, monthly pick by trailing-365d Sharpe, 1% switching cost.

| Book | Total | Per year | Max DD | Sharpe |
|---|---|---|---|---|
| **Adaptive selector** | **+96.2%** | +12.1% | −27.5% | 0.76 |
| L1 v1.1 long 1% (current) | +62.2% | +8.5% | −16.6% | 0.70 |
| L2 v1.1 long 2% | +133.6% | +15.4% | −27.7% | 0.72 |
| T1 trend_breakout_v3 long 1% | +117.7% | +14.1% | −27.2% | **0.88** |
| S1 trend-short 4 perps 1% | +3.8% | +0.6% | −18.9% | 0.13 |
| LS1 L1+S1 1% | +70.0% | +9.4% | −18.0% | 0.71 |
| LS2 L2+S1 2% | +128.0% | +15.0% | −29.7% | 0.67 |
| BTC buy-and-hold | +103.2% | +12.7% | −76.6% | 0.49 |

- Months held: T1 22, S1 13, L1 12, L2 11, CASH 6, LS2 6, LS1 1. 12 switches. November 2026 pick: LS1.
- By year (adaptive / L2): 2021 +56.8% / +13.0%; 2022 −3.7% / −11.5%; 2023 −9.5% / −5.2%; 2024 +14.9% / +66.4%; 2025 +15.3% / +15.3%; 2026 +8.4% / +28.4%.
- The adaptive book beat L1 on return and Sharpe but trailed L2, T1 and LS2 on return, and T1 on Sharpe. Trailing-Sharpe switching lagged regime turns (it missed most of 2024's rise).
- Note: T1 (trend_breakout_v3) at 1% risk: +117.7%, Sharpe 0.88. It was rejected at 0.3% risk in Phase 3 and never re-tested at 1% with an untouched holdout.

## Risk grid, descriptive (2026-12-29): 15 configurations, research engine, 2020-01 → 2026-11, $1,000
Caps scale with risk: position = 10× risk (max 25%), exposure = 30× risk (max 100%).

| Book | Risk | Total | Per yr | Max DD | Sharpe | 2020–23 / 2024–26 per yr | Halts |
|---|---|---|---|---|---|---|---|
| VB | 1.0% | +101.3% | +10.7% | −16.6% | 0.85 | +4.8% / +18.9% | 3 |
| VB | 1.5% | +170.3% | +15.5% | −22.5% | 0.85 | +5.3% / +30.4% | 8 |
| VB | 2.0% | +241.6% | +19.4% | −27.7% | 0.86 | +8.5% / +36.2% | 9 |
| VB | 2.5% | +339.7% | +23.9% | −34.3% | 0.88 | +11.4% / +42.5% | 14 |
| VB | 3.0% | +139.2% | +13.4% | −54.8% | 0.55 | −0.8% / +35.7% | 21 |
| T1 | 1.0% | +221.0% | +18.4% | −27.2% | 1.10 | +25.1% / +8.7% | 6 |
| T1 | 1.5% | +488.2% | +29.2% | −33.9% | 1.25 | +38.6% / +16.7% | 12 |
| T1 | 2.0% | +961.6% | +40.7% | −35.3% | 1.38 | +53.1% / +24.5% | 15 |
| T1 | 2.5% | +644.5% | +33.7% | −43.9% | 1.07 | +45.3% / +18.1% | 20 |
| T1 | 3.0% | +889.1% | +39.3% | −53.4% | 1.09 | +45.4% / +29.7% | 23 |
| VB+T1 | 1.0% | +393.6% | +26.0% | −28.1% | 1.30 | +31.6% / +17.6% | 8 |
| VB+T1 | 1.5% | +906.0% | +39.6% | −37.8% | 1.39 | +46.1% / +30.6% | 14 |
| VB+T1 | 2.0% | +911.6% | +39.8% | −47.6% | 1.19 | +48.6% / +27.6% | 20 |
| VB+T1 | 2.5% | +741.6% | +36.1% | −53.2% | 1.02 | +31.8% / +40.8% | 22 |
| VB+T1 | 3.0% | +760.8% | +36.5% | −64.0% | 0.93 | +25.6% / +51.2% | 34 |

All in-sample: the best of 15 configurations is selected on the same data. T1 = trend_breakout_v3 (Phase 3 family, rejected at 0.3% risk).

**$20k, 10-year projection (hypothetical):** bootstrap of the daily returns above (30-day blocks, 10,000 paths, $40/mo costs, pre-tax). Medians at year 10: VB 1% $45.8k; VB 2% $105k; T1 2% $571k (10th–90th: $154k–$2.27M); VB+T1 1.5% $535k; BTC hold $406k (99% of BTC paths fell ≥50% at some point vs 4% for T1 2%).

## D28 trend bot, Freqtrade cross-check (2026-12-29): trend_breakout_v3 at 2% / 20% / 60%, 23 static coins, 1h stop detail
| Period | Total | CAGR | Profit factor | Trades | Max underwater (equity / balance) | Market change |
|---|---|---|---|---|---|---|
| 2023-01 → 2026-11 | +266.1% | 39.3% | 2.82 | 133 | 14.3% / 26.8% | +129.0% |
| 2021-01 → 2026-11 | +324.3% | 28.2% | 2.52 | 181 | 25.3% / 36.6% | +47.9% |
Freqtrade backtests do not apply the supervisor's loss halts; the research engine (which does) shows 15 drawdown halts 2020-01 → 2026-11 at this setting. In-sample selection (best of 15 grid settings).
