# Risk Policy (approved by owner, decision D11, 2026-11-28)

These rules are enforced by deterministic code: `cqp/risk/`, tested in `tests/`. No strategy, AI agent or automated process can change or bypass them. The approved values live in `config/risk_limits.json`. **Any edit to that file locks new entries until the owner re-approves it with an authenticator code.**

## Account limits (measured on equity: cash + open positions at market, minus estimated exit fees)

| Rule | Limit | What happens when it's hit |
|---|---|---|
| Max position | 10% of equity | Order is sized down |
| Max total exposure | 30% of equity | New entries sized down or blocked |
| Planned loss per trade | 0.3% of equity, **including fees and slippage** | Position size = 0.3% × equity ÷ (stop distance + 1.8% costs) |
| Daily loss | 2% (from 00:00 UTC) | **DAILY_LOCK**: no new entries; open trades keep their stops; lifts automatically at 00:00 UTC |
| Weekly loss | 5% (from Monday 00:00 UTC) | **WEEKLY_LOCK**: no new entries, each open position cut by half; stays locked until the owner resumes with a code |
| Drawdown from peak | 10% | **HALTED**: all positions closed; stays halted until the owner resumes with a code and a written reason |
| Risk limits file edited without approval | — | **CONFIG_LOCK**: no new entries |
| Account state can't be verified | — | **RECONCILING**: no new entries until verified |

## Entry filters (every new trade)
- At most 6 new entries per day, and at most 3 open positions per correlated group (e.g. meme coins).
- No adding to a losing position: no averaging down, no martingale.
- Blocked if the price data is more than 5 minutes old, the spread is above 0.5%, the 1-hour move is above 15% (flash-crash guard), or volume data is missing.
- Position at most 0.5% of the coin's 24-hour trading volume.
- **When information is missing, the answer is "no".**

## Never permitted
Leverage, margin, futures, short selling, automatic deposits, withdrawal permissions on API keys, and automatic increases in capital or limits.

## Resuming after a lock
1. Review what happened: the Telegram alert, `risk.sh status`, and the dashboard.
2. Run in the server console:
   `bash /opt/crypto-quant-platform/scripts/risk.sh resume --bot NAME --code 123456 --reason "what I reviewed"`
3. The approval and reason go into the permanent audit log. Loss baselines restart from that moment.

## Known limitation (accepted, decision D12)
Sudden gaps, flash crashes and exchange outages can push losses beyond these limits before any order executes. At 30% exposure, an instant 50% crash would cost about 15% of equity. Exchange-side stop orders will be enabled before live trading to reduce this risk.

## Enforcement modes
- **enforce:** the supervisor pauses, reduces or exits positions through the bot's controls.
- **monitor:** it records and alerts but takes no action. Used only for the TrendTwoSleeve v2 paper reference (decision D13), so that its results stay comparable. v2 is not eligible for live trading.
