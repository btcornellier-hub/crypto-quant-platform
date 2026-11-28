---
name: backtesting
description: Run or design historical backtests for the crypto platform's Freqtrade strategies under the validation protocol (fixed data splits, realistic costs, trial logging). Use for any strategy test, benchmark comparison or validation report.
---
# Backtesting

**Rules** (docs/PLATFORM_V2_PLAN.md §6):
- Pre-register the strategy spec before testing.
- **Log every run** in `docs/TRIAL_LOG.md`, including failures. From Phase 3, the experiments table does this automatically.
- Use the fixed splits: development up to 2022-12-31; validation 2023-01 to 2025-06; holdout from 2025-07, opened once per version.
- Never choose periods to make results look good.

**Tools:**
- `tools/fetch_history.py` downloads data.
- `tools/benchmarks.py` computes buy-and-hold benchmarks.
- Run backtests with `.venv/bin/freqtrade backtesting -c user_data/config.json -c user_data/config.sandbox.json --userdir user_data -s <Strategy> --timerange A-B --timeframe-detail 1h --fee 0.008`.
- Also run with `--fee 0.012` as a stress test.

**Reporting:**
- Compare against BTC, ETH, 50/50, DCA and cash, after costs.
- State the trial count, p-value and confidence.
- Label results as BACKTEST.
