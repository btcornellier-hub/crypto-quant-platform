# Validation Protocol v2: higher risk per trade (pre-registered 2026-11-28, before any v2 run)

**Owner decision D20 (2026-11-28):** "slightly less risk aversion". Risk per trade is raised from **0.3% → 0.75%** of equity, including costs. All other approved limits are unchanged: 10% max position, 30% max exposure, 2% daily / 5% weekly / 10% drawdown limits, entry filters. For research only; live/paper use requires the owner's authenticator re-approval of `config/risk_limits.json`.

**D21:** benchmarks are matched to each strategy's **actual** average exposure. Applies to v2 versions only, never to re-scoring Phase 3.

## Families retested (unchanged default parameters from `specs.json`)
- trend_breakout_v3
- volume_breakout_v1
- squeeze_breakout_v1
- rs_rotation_v1

These are the four distinct families that passed gate 1 in Phase 3. regime_filter_test is a variant of trend_breakout_v3. range_reversion_v1 was decisively rejected and stays rejected. **No parameter changes; no new families.**

## Data
- **Decisive test: the holdout**, 2025-07-01 → 2026-10-31, never opened before. Opened exactly once per family under v2 (base costs and 1.5× costs in the same session).
- **Secondary (already seen in Phase 3, so weaker evidence):** the validation period 2023-01-01 → 2025-06-30 at 0.75% risk.
- **Illustrative only (seen data, not used for any decision):** a risk sweep at 0.3% / 0.5% / 0.75% / 1.0% over development + validation, to show the money vs. drawdown trade-off.

## Gates: all must pass on the holdout
1. Net return > 0 at **1.5× costs**.
2. Net return (base costs) ≥ **exposure-matched Bitcoin**: BTC bought at the start in proportion to the strategy's average holdout exposure, rest in cash, same fees.
3. Max drawdown no worse than −15% (above the 10% account limit, allowing for gaps).

**Secondary:** validation net return > 0 at 1.5× costs. If this fails, the family is downgraded to INVESTIGATE even if the holdout passes.

## Outcome rules
- **Pass:** PAPER CHALLENGER CANDIDATE. Paper trading only; live trading still requires PLATFORM_V2_PLAN §10.1 and owner approval.
- **No family passes: STOP RULE.** I recommend pausing active strategy development (option A) rather than further revisions on exhausted data.
- Multiple testing: the trial count carries over from Phase 3 (61 configurations), plus 4 here. Reported, not used as a gate given the single holdout opening.
