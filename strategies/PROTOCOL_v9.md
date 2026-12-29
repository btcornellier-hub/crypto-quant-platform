# Protocol v9: adaptive strategy and risk selection, walk-forward (pre-registered 2026-12-29, before any v9 test)

**Question:** does choosing the strategy and risk level each month from recent results beat fixed settings, using only past data at each decision?

## Candidates (each simulated once, full period 2020-01 → 2026-11, all costs, the live risk-policy code, real funding for shorts)
| ID | Book | Risk / position cap / exposure cap |
|---|---|---|
| CASH | no positions | — |
| L1 | volume_breakout v1.1 long, 23 coins | 1% / 10% / 30% (current) |
| L2 | same | 2% / 20% / 60% |
| T1 | trend_breakout_v3 long (defaults), 23 coins | 1% / 10% / 30% |
| S1 | trend_breakdown_short_v1, BTC/ETH/SOL/XRP perps | 1% / 10% / 30% |
| LS1 | L1 + S1 in one account | 1% / 10% / 30% |
| LS2 | L2 + S1 in one account | 2% / 20% / 60% |

## Selection rule (fixed)
- On the first day of each month from **2021-01**, compute each candidate's **trailing 365-day Sharpe** from its daily returns.
- Hold the best one for the month. If none is above 0, hold CASH.
- **Switching cost:** 1% of capital each time the selection changes (conservative; covers closing and opening positions).

## Comparison (2021-01 → 2026-11)
The adaptive book vs static L1, static L2, BTC buy-and-hold.

## Gates (adaptive book, all required)
1. Net return > static L1.
2. Sharpe > static L1.
3. Max drawdown no worse than static L2's.

**Caveats, stated in advance:**
- The candidate strategies were developed on this same history (L1/L2 passed earlier tests; S1 failed).
- Switching between equity curves approximates closing and reopening positions.

**If it passes:** running it live means changing risk limits automatically, which current rules forbid without owner re-approval. That needs a new owner decision: a pre-approved envelope (e.g. risk 0–2%) within which the allocator may choose, with each switch logged and alerted.
