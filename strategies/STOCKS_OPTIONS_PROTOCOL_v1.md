# Options Protocol v1: covered calls on SPY (pre-registered 2026-12-07, before any covered-call run)

**Owner decisions:** D30 allowed defined-risk options. The owner asked to "model the covered calls on SPY".

## Strategy `cc_spy_v1`
- Hold SPY, with dividends reinvested.
- At every month-end close, sell a call expiring at the next month-end on the whole holding. The previous call settles at intrinsic value at that close (equivalent to buying it back at expiry).
- Premium and settlement flow through SPY: premium is reinvested and payoffs are paid by selling shares. This is the BXM convention.

**Variants (fixed now):**

| Variant | Strike | When calls are sold |
|---|---|---|
| A | at the money | every month (BXM-like) |
| B | 2% out of the money | every month |
| C | 5% out of the money | every month |
| D | 2% out of the money | only when SPY < 200-day SMA at the month-end close; otherwise plain SPY |

## Pricing (MODELED)
- Black-Scholes on SPY's raw price; rate = 13-week T-bill.
- **Implied volatility = VIX** (real S&P 500 30-day implied volatility), reduced for out-of-the-money strikes by skew: IV = VIX × (1 − 4 × OTM%). That is 0.92× for 2% OTM and 0.80× for 5% OTM.
- Options are marked daily, so drawdowns are measured daily.

## Costs
- 1% of premium per option trade (spread).
- 0.05% on SPY trades.
- Stress test: 3× costs.

## Validation of the model
- Variant A is compared with the **real CBOE BXM index** (^BXM) over the same dates.
- If modeled A's CAGR differs from BXM by more than 1.5 points a year, results are flagged as unreliable.

## Reported
- CAGR, worst drop, Sharpe (above T-bills), each bear episode, the holdout period (2023 → latest) and the full period (2000 → latest).
- Benchmarks: SPY buy-and-hold, real BXM.
- **Taxes:** call premiums and settlements are short-term gains (qualitative note only).

## Decision rule
- **Paper candidate if:** a variant beats SPY on Sharpe in **both** the full period and the holdout, and loses less than SPY in at least 4 of the 6 bear episodes.
- **Return label:** "BEATS SPY" or "LOWER RETURN THAN SPY".
