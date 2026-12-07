# Stocks Protocol v1 Results (BACKTEST: historical simulation, 2026-12-07)

*Run under `strategies/STOCKS_PROTOCOL_v1.md`, which was committed before any stock data was downloaded.*
- $10,000 starting capital; all costs included; proposed stock risk limits (1.5% risk per trade); live risk code.
- Idle cash earns the T-bill rate.
- **Final test (holdout, Jan 2023 – Dec 2026) opened once per strategy.**
- Every run is logged in `research/stock_trial_registry.jsonl` (112 stock runs; 246 crypto + stock trials in total).
- Raw output: `research/results/stocks_protocol_v1.json`.

**Bias warning: results are optimistic.**
- 448 of 1,209 historical S&P 500 tickers have no price data (mostly acquired or bankrupt companies).
- Coverage rises from about 50% of member-days in 2001 to 96% in 2025. Older periods are the most flattering to the stock-picking strategies.
- SPY itself has no such bias.

## Plain-English reading
1. **In the final test (2023–2026) nothing beat simply holding SPY (+19.4%/yr) or QQQ (+26.7%/yr).** It was a strong bull market, not a bear market.
   - The best active results: dual momentum +12.6%/yr, leader breakout +10.5%/yr.
   - The volume-breakout strategies made only +1% to +3.5%/yr while about 80–90% invested.
2. **Only one strategy passed every gate: index dip-buying (uptrend).** It made +5.8%/yr with a −1.6% worst drop, but it was invested just 5% of the time.
   - T-bills alone paid +4.5%/yr, so the strategy added only about 1.3%/yr.
   - It is safe, not a return-maximizer.
3. **What breakouts are actually good for: losing less in bear markets.**
   - In the six S&P falls of 15% or more since 2000, the breakout strategies lost 2–16%, against SPY's 19–55%.
   - Over 2000–2026, volume breakout with a trailing stop made about 7.0%/yr with a −24% worst drop. SPY made 8.1%/yr with a −55% worst drop. That 7.0% is likely overstated because of the bias above.
   - In rising markets, the breakouts gave up far more upside than they saved in the falls.
4. **Why "so many go straight up" doesn't turn into profit** (study S1, all signals 2001–2026; `research/results/stocks_study_S1_breakouts.json`):
   - Of 8,573 volume breakouts, only **5.6%** rose 30% or more within 3 months, and 14.5% rose 20% or more.
   - **45% fell 8% (a typical stop) before ever reaching +20%.** 42% were below the entry price 3 months later.
   - The other way round: about 51 S&P stocks a year gain 50% or more within 3 months. A volume breakout flagged only **4–11%** of them in their first month.
     - Many of those runs start from beaten-down prices, such as the rebounds after the 2009 and 2020 crashes, not from breakouts to new highs.
   - The runners you remember are visible only in hindsight. You don't see the 85–95% of breakouts that never made a big move.
   - In the final test, the 5 best trades produced **3.6–4.4×** the total profit of the two volume-breakout strategies. The runners *were* caught; the many failed breakouts gave the profit back.
5. **Market filter** (no new entries while SPY is below its 200-day average): adopted by the pre-registered rule for all four breakout strategies, because it reduced losses. It did not rescue them in the final test.
6. **Tuning doesn't help.** The PBO overfitting score was 0.53–0.93 for the breakout and momentum grids: the best settings in one stretch of data were mostly below average in the rest. Tighter or looser stops would not have fixed this.
7. **Taxes widen the gap.** All strategy gains are short-term. In the final test, the after-tax total (illustrative 24% bracket) was 5–43% for the strategies against about 85% for SPY held and taxed at the long-term rate.

## Verdicts
| Strategy | Verdict | Why |
|---|---|---|
| Index dip-buying (uptrend) | **PAPER CANDIDATE** (low value) | Passed every gate, but only about 1.3%/yr above T-bills |
| Dual momentum | REJECT (gate: too few rebalances in 4 years; did not beat SPY) | Best risk-return candidate for a *passive* core; helped in the long 2000–02 and 2008 bears; not in 2018, 2020, 2022 or 2025 |
| All breakout, gap and momentum strategies | REJECT | Each lost to SPY held at the same average exposure |

Data: 2000-01-03 → 2026-12-04; 761 of 1209 historical S&P 500 tickers have price data. Holdout ['2023-01-01', '2026-12-04']. Total logged trials (crypto + stocks): 246.

Coverage of member-days with data: 2001 49%, 2004 52%, 2007 58%, 2010 65%, 2013 70%, 2016 76%, 2019 84%, 2022 91%, 2025 96%

### Holdout (opened once)

| Strategy | CAGR | CAGR 2× costs | Worst drop | Sharpe* | Trades/rebal. | Avg invested | SPY at same exposure | Verdict | vs SPY |
|---|---|---|---|---|---|---|---|---|---|
| Crypto volume breakout (unchanged) | +2.3% | +0.3% | -16.3% | -0.02 | 448 | +79% | +83.5% total | **REJECT** | LOWER RETURN THAN SPY |
| Volume breakout + trailing stop | +3.5% | +3.2% | -16.8% | 0.00 | 82 | +91% | +92.8% total | **REJECT** | LOWER RETURN THAN SPY |
| Leader breakout (trend template) | +10.5% | +9.5% | -26.3% | 0.36 | 242 | +89% | +91.3% total | **REJECT** | LOWER RETURN THAN SPY |
| Gap-and-go (news/earnings gaps) | +1.3% | +0.7% | -21.7% | -0.14 | 130 | +64% | +70.9% total | **REJECT** | LOWER RETURN THAN SPY |
| Top-20 momentum rotation | +7.2% | +6.7% | -47.3% | 0.25 | 46 | +89% | +91.8% total | **REJECT** | LOWER RETURN THAN SPY |
| Dual momentum (stocks/bonds) | +12.6% | +12.3% | -18.8% | 0.56 | 11 | +100% | +100.4% total | **REJECT** | LOWER RETURN THAN SPY |
| Index dip-buying (uptrend) | +5.8% | +5.3% | -1.6% | 0.53 | 94 | +5% | +23.2% total | **PAPER CANDIDATE** | LOWER RETURN THAN SPY |
| Index dip-buying (downtrend) | +5.3% | +5.3% | -1.4% | 0.31 | 8 | +0% | +19.3% total | **REJECT** | LOWER RETURN THAN SPY |
| *SPY buy & hold* | +19.4% | | -18.8% | 0.95 | | | | | |
| *T-bills (cash)* | +4.5% | | +0.0% | -2.49 | | | | | |
| *QQQ buy & hold* | +26.7% | | -22.8% | 1.02 | | | | | |
| *60/40 SPY/IEF* | +12.3% | | -10.6% | 0.79 | | | | | |
| *DCA into SPY (12 months)* | +16.4% | | -18.8% | 0.82 | | | | | |

*Sharpe = return above T-bills ÷ volatility.

### Gates detail

- **Crypto volume breakout (unchanged)**: failed ['beats_exposure_matched_spy', 'val_cagr_gt_0_at_2x']; deflated-Sharpe prob 0.10; expectancy CI [-0.08, 0.11]; after-tax (24%) +8.1% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit 4.38
- **Volume breakout + trailing stop**: failed ['beats_exposure_matched_spy', 'dev_pbo_lt_0.5']; deflated-Sharpe prob 0.11; expectancy CI [-0.12, 0.72]; after-tax (24%) +11.4% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit 3.64
- **Leader breakout (trend template)**: failed ['beats_exposure_matched_spy', 'val_cagr_gt_0_at_2x']; deflated-Sharpe prob 0.31; expectancy CI [0.02, 0.35]; after-tax (24%) +35.6% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit 1.13
- **Gap-and-go (news/earnings gaps)**: failed ['beats_exposure_matched_spy', 'dev_pbo_lt_0.5']; deflated-Sharpe prob 0.07; expectancy CI [-0.33, 0.14]; after-tax (24%) +4.8% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit —
- **Top-20 momentum rotation**: failed ['beats_exposure_matched_spy', 'max_dd_ge_-30%', 'dev_pbo_lt_0.5']; deflated-Sharpe prob 0.23; expectancy CI —; after-tax (24%) +21.7% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit —
- **Dual momentum (stocks/bonds)**: failed ['beats_exposure_matched_spy', 'enough_evidence']; deflated-Sharpe prob 0.46; expectancy CI —; after-tax (24%) +43.4% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit —
- **Index dip-buying (uptrend)**: failed none; deflated-Sharpe prob 0.43; expectancy CI [0.02, 0.2]; after-tax (24%) +22.7% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit 0.53
- **Index dip-buying (downtrend)**: failed ['enough_evidence']; deflated-Sharpe prob 0.22; expectancy CI [-0.24, 0.94]; after-tax (24%) +21.5% vs SPY after-tax (15% LT) +85.4%; top-5 trades share of profit 1.61

### Development and validation (defaults)

| Strategy | Dev CAGR | Dev worst drop | Val CAGR | Val 2× costs | Val worst drop | Dev PBO | Market filter adopted? |
|---|---|---|---|---|---|---|---|
| Crypto volume breakout (unchanged) | +3.9% | -46.7% | +1.1% | -2.1% | -41.0% | — | yes |
| Volume breakout + trailing stop | +4.5% | -43.3% | +5.7% | +5.5% | -21.3% | 0.53 | yes |
| Leader breakout (trend template) | +0.8% | -36.8% | -3.9% | -4.7% | -47.0% | 0.39 | yes |
| Gap-and-go (news/earnings gaps) | +2.5% | -33.6% | +5.6% | +4.9% | -18.3% | 0.59 | yes |
| Top-20 momentum rotation | +11.2% | -22.3% | +5.0% | +4.5% | -33.1% | 0.93 | n/a |
| Dual momentum (stocks/bonds) | +8.8% | -20.1% | +5.8% | +5.6% | -33.7% | 0.06 | n/a |
| Index dip-buying (uptrend) | +2.6% | -4.0% | +1.2% | +0.9% | -3.0% | 0.04 | n/a |
| Index dip-buying (downtrend) | +2.8% | -7.6% | +1.0% | +0.9% | -4.7% | 0.00 | n/a |

### Bear markets (SPY fell ≥15%, peak to trough; full-period run with frozen defaults)

| Strategy | 2000-03→2002-10 (SPY -48%) | 2007-10→2009-03 (SPY -55%) | 2018-09→2018-12 (SPY -19%) | 2020-02→2020-03 (SPY -34%) | 2022-01→2022-10 (SPY -24%) | 2025-02→2025-04 (SPY -19%) |
|---|---|---|---|---|---|---|
| Crypto volume breakout (unchanged) | -7% | -7% | -11% | -6% | -3% | -10% |
| Volume breakout + trailing stop | -2% | -12% | -16% | -12% | -4% | -6% |
| Leader breakout (trend template) | +3% | -10% | -13% | -16% | -9% | -12% |
| Gap-and-go (news/earnings gaps) | +8% | +2% | -5% | -2% | -3% | -6% |
| Top-20 momentum rotation | +10% | +1% | -31% | -13% | -11% | -17% |
| Dual momentum (stocks/bonds) | +3% | -3% | -19% | -34% | -19% | -19% |
| Index dip-buying (uptrend) | +10% | +2% | -1% | -0% | -1% | -1% |
| Index dip-buying (downtrend) | +4% | +3% | -3% | +1% | +4% | +1% |
| *SPY buy & hold* | -48% | -55% | -19% | -34% | -24% | -19% |
| *T-bills (cash)* | +10% | +2% | +1% | +0% | +1% | +1% |
| *QQQ buy & hold* | -83% | -52% | -22% | -28% | -34% | -23% |
| *DCA into SPY (12 months)* | -43% | -55% | -19% | -34% | -24% | -19% |

### Full period 2000 → latest (informational; includes data used for tuning)

| Strategy | CAGR | Worst drop | Sharpe* | Ann. return when SPY < 200d | Ann. return when SPY > 200d |
|---|---|---|---|---|---|
| Crypto volume breakout (unchanged) | +4.8% | -34.8% | 0.27 | -9.8% | +11.1% |
| Volume breakout + trailing stop | +7.0% | -24.2% | 0.45 | -13.5% | +16.4% |
| Leader breakout (trend template) | +3.4% | -35.9% | 0.17 | -13.5% | +11.0% |
| Gap-and-go (news/earnings gaps) | +4.2% | -21.7% | 0.26 | -3.0% | +7.2% |
| Top-20 momentum rotation | +8.3% | -47.3% | 0.40 | -17.8% | +20.7% |
| Dual momentum (stocks/bonds) | +8.3% | -33.7% | 0.49 | -17.7% | +20.7% |
| Index dip-buying (uptrend) | +2.6% | -4.0% | 0.31 | +0.7% | +3.3% |
| Index dip-buying (downtrend) | +2.5% | -7.6% | 0.22 | +2.8% | +2.4% |
| *SPY buy & hold* | +8.1% | -55.2% | 0.40 | | |
| *T-bills (cash)* | +1.9% | +0.0% | -0.55 | | |
| *QQQ buy & hold* | +8.2% | -83.0% | 0.36 | | |
| *DCA into SPY (12 months)* | +8.2% | -55.2% | 0.41 | | |

### Risk per trade (dev + validation, 2000–2022; illustrative)

| Strategy | 0.75% | 1.00% | 1.50% | 2.00% |
| Crypto volume breakout (unchanged) | +4.1% CAGR / -24% drop | +4.8% CAGR / -29% drop | +5.1% CAGR / -31% drop | +5.3% CAGR / -31% drop |
| Volume breakout + trailing stop | +6.9% CAGR / -19% drop | +6.6% CAGR / -20% drop | +7.3% CAGR / -24% drop | +7.2% CAGR / -25% drop |
| Leader breakout (trend template) | +3.4% CAGR / -32% drop | +3.6% CAGR / -37% drop | +1.9% CAGR / -35% drop | +1.8% CAGR / -41% drop |
| Gap-and-go (news/earnings gaps) | +4.0% CAGR / -12% drop | +4.3% CAGR / -13% drop | +4.7% CAGR / -17% drop | +4.7% CAGR / -18% drop |

Core/satellite combination: "not evaluated: pre-registered condition (dual_mom_v1 and a breakout family both pass) not met"

## Study S2: buying calls on volume breakouts (MODELED, not real option prices; after owner decision D30)
- **Setup:** the same 8,573 breakout signals (2001–2026).
- **Pricing:** Black-Scholes with implied volatility 1.2× the trailing 60-day realized volatility, plus 3% of the premium per side for the spread.
- **Sensitivity check:** implied volatility = realized volatility and 1% cost (best case).
- Files: `research/results/stocks_study_S2_calls_modeled*.json`.

| Call bought at the next open | Avg return per trade | Trades profitable | Lost >90% | Best case (cheap options) avg |
|---|---|---|---|---|
| 2-month, at the money, held to expiry | −16% | 33% | 46% | +3% |
| 2-month, 5% out of the money, held to expiry | −28% | 22% | 66% | −1% |
| 2-month, at the money, sold after 20 days | −10% | 35% | 6% | +0% |
| *Same trades in the stock itself* | *+1.2% avg move* | | | |

**Reading:** a 2-month at-the-money call costs roughly 6–10% of the stock price. The average breakout moves only about 1% in that time.
- Calls amplify the same weak signal and add time decay. The rare runners pay 2–10×, but about 2 in 3 calls lose money.
- Even with the cheapest plausible prices, the result is break-even.
- Real options on stocks that have just broken out on heavy volume are usually *more* expensive than this model assumes.
- **Verdict: no edge; not worth a paper test without a better signal.**
