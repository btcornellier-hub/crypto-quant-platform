# Protocol v2 Results: 0.75% risk per trade (BACKTEST: historical simulation)

*Run 2026-11-28 under `strategies/PROTOCOL_v2.md`, committed before running. $1,000 starting capital, all costs included, live risk code. **Holdout (Jul 2025 – Oct 2026) opened once per family.** Every run is in `research/trial_registry.jsonl` (124 runs to date).*

## Decisive test: the untouched holdout (Jul 2025 – Oct 2026; Bitcoin fell 27%, worst drop −53%)

| Strategy | Return | Return at 1.5× costs | Worst drop | Trades | Avg invested | Bitcoin at same exposure | Verdict |
|---|---|---|---|---|---|---|---|
| trend_breakout_v3 | -2.0% | -2.5% | -14.3% | 34 | 7.5% | -2.0% | **REJECT** |
| volume_breakout_v1 | +10.3% | +9.0% | -4.3% | 21 | 4.0% | -1.1% | **PAPER CHALLENGER CANDIDATE** |
| squeeze_breakout_v1 | +3.2% | -0.2% | -11.6% | 43 | 7.5% | -2.0% | **REJECT** |
| rs_rotation_v1 | -5.0% | -5.1% | -12.8% | 25 | 9.2% | -2.5% | **REJECT** |
| *Bitcoin buy-and-hold (100%)* | -27.2% | — | -53.0% | — | 100% | — | — |

## Illustrative: what higher risk per trade does (Jan 2020 – Jun 2025, data already seen, not used for decisions)

| Strategy | 0.3% risk | 0.5% | 0.75% | 1.0% |
|---|---|---|---|---|
| trend_breakout_v3 | +79% (drop -10%) | +139% (drop -14%) | +194% (drop -18%) | +224% (drop -20%) |
| volume_breakout_v1 | +26% (drop -3%) | +46% (drop -6%) | +54% (drop -8%) | +73% (drop -10%) |
| squeeze_breakout_v1 | +16% (drop -5%) | +26% (drop -9%) | +41% (drop -11%) | +50% (drop -15%) |
| rs_rotation_v1 | +91% (drop -13%) | +127% (drop -15%) | +147% (drop -20%) | +217% (drop -25%) |
| *Bitcoin buy-and-hold* | +1376% (drop -77%) | | | |

## Plain-English reading
- **More risk per trade means more money and bigger drops, roughly in proportion.** The quality of the signals doesn't change. Over 2020–mid 2025, trend following at 0.75% would have turned $1,000 into about $2,940 (+194%), with a worst drop of −18%. Holding Bitcoin turned it into about $14,800, with a −77% drop along the way.
- **In the final 16 months, a falling market, every strategy lost far less than Bitcoin** (−5% to +10% vs −27%).
- **Only volume breakout passed every pre-registered gate:** +10.3% (+9.0% at 1.5× costs), worst drop −4.3%, 21 trades, 11 winners.
- **Caution:** two July 2025 meme-coin trades (BONK +$34, PENGU +$46) produced $80 of the $103 profit. Without them, the 16-month profit is $23. The 90% confidence interval for per-trade expectancy is +0.05R to +1.40R: positive, but wide.
- **With 65 strategy configurations tested overall, one pass out of four could still be luck.** That is why it goes to **paper trading only**, where new, unseen data decides. Real money still requires PLATFORM_V2_PLAN §10.1: at least 60 days and 30 trades of paper, plus your approval.
- Trend following, squeeze and rotation are **rejected** (negative at 1.5× costs on the holdout). The holdout is now used for these four families; future ideas need new data, which paper trading will supply.
