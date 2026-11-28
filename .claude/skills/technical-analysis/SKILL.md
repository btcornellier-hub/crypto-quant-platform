---
name: technical-analysis
description: Compute and interpret technical indicators (trend, momentum, volatility, volume, regime) for the crypto platform's strategies. Use when designing signals or explaining why a strategy entered/exited.
---
# Technical analysis

- Indicators are calculated by deterministic code (TA-Lib/pandas in strategies), never by the AI.
- **No look-ahead:** rolling windows must use prior candles only (`.shift(1)`), matching `TrendTwoSleeve.py`.
- **Explaining trades:** reference the strategy's documented rules and the logged indicator values. Avoid narrative storytelling.
