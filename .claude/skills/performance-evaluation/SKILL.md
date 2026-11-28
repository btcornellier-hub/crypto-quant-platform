---
name: performance-evaluation
description: Evaluate paper/live/backtest performance of the crypto platform's strategies against benchmarks with statistical honesty. Use for weekly reviews, scorecards, promotion/retirement recommendations or "are we beating Bitcoin?" questions.
---
# Performance evaluation

**Label every number** as LIVE, PAPER, BACKTEST or HYPOTHETICAL.

**Metrics:**
- net return after fees, max drawdown, Sharpe/Sortino, profit factor
- expectancy per trade (in R), win rate, average win/loss
- exposure and capital utilization
- comparison with BTC/ETH buy-and-hold and cash over the same window

**Statistics:**
- Give sample size and confidence intervals.
- Compare a losing streak with the strategy's Monte Carlo range before calling it deterioration.
- Never recommend parameter changes from short-term results.

**Recommendations** — one of: keep, investigate, reduce, suspend, or promote. Promotion and capital changes require owner approval.

**Data sources:** Freqtrade API/DB per bot; `equity_snapshots` and `risk_events` in Postgres; `scripts/weekly-report.sh`.
