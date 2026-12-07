# Covered Calls on SPY: Results (MODELED option prices, 2026-12-07)

**Basis:**
- Protocol `strategies/STOCKS_OPTIONS_PROTOCOL_v1.md`, committed before the run.
- SPY daily prices 2000-01 → 2026-12-04, with dividends.
- **Calls priced with Black-Scholes using the real VIX.** These are NOT real option prices.
- Runs are logged in `research/stock_trial_registry.jsonl`; raw output in `research/results/stocks_covered_calls_v1.json`.

**Validation problem (pre-registered step could not run):**
- Yahoo has no CBOE BXM history after ~1999, and its option chains need a session token, so the model could not be checked against real prices.
- The headline numbers below are contradicted by the real-world record: the real BXM index has roughly matched the S&P 500 over long periods with smaller swings, and covered-call funds lagged in the 2023–24 rally.
- **Treat the extra return as a model artefact. Trust the drawdown pattern.**

## Results as modeled (IV = VIX, the pre-registered assumption)
| | 2000–2026 CAGR | Worst drop | Sharpe | 2023–2026 CAGR | Worst drop |
|---|---|---|---|---|---|
| SPY buy & hold | +8.0% | −55% | 0.40 | +19.4% | −19% |
| A: at the money, monthly | +13.9% | −34% | 0.84 | +20.0% | −14% |
| B: 2% out of the money, monthly | +13.3% | −37% | 0.74 | +20.4% | −16% |
| C: 5% out of the money, monthly | +10.2% | −45% | 0.53 | +19.3% | −18% |
| D: 2% OTM only when SPY < 200-day average | +9.5% | −39% | 0.50 | +15.9% | −18% |

**Costs barely matter:** with 3× costs the results move by less than 1 point a year.

## Why the model is optimistic
The model's edge is just the gap between the premium collected and what the calls pay out:
- An at-the-money call collected 2.40% of SPY's value per month in premium.
- When SPY rose, the call paid out 2.01% per month on average.
- That leaves a net of about 5%/yr, coming from the VIX (average 19.8) being above SPY's realized volatility (average 16.2).

Sellers are really paid for that gap, but the VIX itself runs above at-the-money call volatility, so pricing calls at the VIX overstates the premium. The results depend heavily on this assumption:

| At-the-money implied vol | 2000–2026 CAGR | 2023–2026 CAGR | 2000–2026 worst drop |
|---|---|---|---|
| = VIX (pre-registered) | +13.9% | +20.0% | −34% |
| 0.85 × VIX | +9.3% | +15.9% | −36% |
| **0.80 × VIX** | **+7.8%** (≈ SPY) | **+14.6%** (lags SPY by ~5 pts) | **−37%** |
| 0.75 × VIX | +6.4% | +13.3% | −37% |

The 0.80× row reproduces the well-known real-world pattern: about the same long-run return as SPY, a smaller worst drop, and lagging badly in strong rallies. **That is the most realistic reading.**

## Bear markets (full-period run, IV = VIX; covered-call losses likely understated)
| | 2000–02 | 2007–09 | 2018 | 2020 | 2022 | 2025 |
|---|---|---|---|---|---|---|
| SPY | −48% | −55% | −19% | −34% | −24% | −19% |
| A: at the money | −4% | −23% | −15% | −27% | −12% | −14% |
| B: 2% OTM | −21% | −33% | −16% | −29% | −17% | −16% |
| C: 5% OTM | −37% | −45% | −19% | −32% | −22% | −18% |

- Covered calls cushion **slow, grinding bear markets** (2000–02, 2022) far more than **fast crashes** (2020, 2025): you still own the shares, and one month of premium is small against a 30% drop.
- **Their returns by market trend:** they kept gaining when SPY was above its 200-day average (+24% to +27%/yr annualized) and still lost money below it (−8% to −22%/yr).

## Verdict
- **The mechanical gates said PAPER CANDIDATE for A, B and C**, but the validation step could not be run, so the verdict is downgraded to **UNVALIDATED**.
- **Realistic expectation:**
  - **Return:** roughly SPY's return or a little less over a full cycle.
  - **Drawdowns:** about one-third smaller in long bear markets, little help in crashes.
  - **Rallies:** a large lag (e.g. about −5 points a year in 2023–26).
  - **Taxes:** all premiums are short-term income.
- It is a **risk-reduction / income tool, not a return-maximizer**.
- **Cheapest real validation:** sell monthly SPY covered calls in a broker *paper* account for 3–6 months and compare real fills with this model.
