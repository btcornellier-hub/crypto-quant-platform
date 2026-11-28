---
name: strategy-development
description: Create or revise trading strategies for the crypto platform (Freqtrade, spot long-only), including pre-registered specs, versioning and RiskGate integration. Use when proposing, writing or changing any strategy.
---
# Strategy development

1. **Write a spec first:** `strategies/<name>/SPEC.md` covering hypothesis, economic rationale, rules, parameter ranges, universe, timeframe and the trial budget. Commit it before testing.
2. **Integrate risk:** new strategies must size and confirm entries through `cqp.risk.gate` (Phase 3 base class). v2 is the only exception: a frozen, monitor-only reference.
3. **Version, don't overwrite:** any material rule change is a new version, which restarts validation and paper trading.
4. **Respect the cost reality:** Kraken retail fees are about 0.8%/side taker. Prefer low turnover and maker orders (see TRIAL_LOG baseline study B1).
5. **No forbidden mechanics:** no leverage, no shorts, no averaging down.
6. **Route through validation:** use the backtesting skill, then propose the strategy as a paper challenger. The owner approves anything involving real money.
