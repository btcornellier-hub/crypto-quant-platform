# Validation Protocol v3: more coins + 1% risk (pre-registered 2026-11-29, before any v3 test)

**Owner decision D22:**
- risk per trade 0.75% → **1.0%** (limits v3; other limits unchanged)
- expand the coin universe so the strategy trades more often and evidence builds faster

## Universe (selected mechanically before testing; `research/universe_v3_selection.json`)
- **Rule:** Kraken USD spot pairs, online, 24h volume ≥ $1M on 2026-11-29, not stablecoins/fiat/commodity tokens, listed on Coinbase (cross-check) and with Binance history (backtest data); top 30 by volume. This gave 19 coins.
- **Deployed universe = the existing 10 + the 13 new rule-selected coins = 23 coins.** SHIB, BONK, PENGU and TRUMP fall below the $1M rule today but are kept for continuity, since $100 positions are far below 0.5% of their volume.
- **New coins (13):** ZEC, HYPE, NEAR, TAO, LTC, LINK, XLM, WLFI, SUI, ADA, BCH, QNT, ONDO.
- **Groups:**
  - core: BTC, ETH, SOL, XRP
  - meme: DOGE, PEPE, SHIB, BONK, PENGU, TRUMP (max 3 open)
  - alt: the 13 new coins (no extra group cap beyond the account limits)
- **Survivorship caveat:** coins are chosen by today's liquidity. XMR was excluded for lack of backtest data, and coins that died are absent. The engine's point-in-time liquidity filter applies on each historical day.

## Strategy
`volume_breakout_v1` with **unchanged default parameters** (`strategies/specs.json`). No other families in v3.

## Test A: cross-asset out-of-sample (the gate)
The 13 new coins were never used in any previous test, so they provide genuinely unseen evidence for the strategy's rules.
- Run on the **new coins only**, full history (2020-01-01 → 2026-10-31; each coin from its first data), at 1% risk, $1,000.
- **Gate (all required):**
  1. Net return > 0 at **1.5× costs**
  2. Profit factor > 1.1 at base costs
  3. ≥ 30 trades
  4. Max drawdown no worse than −20%

## Test B: full 23-coin universe (informational, not a gate)
- Same settings, full period, compared with the 10-coin universe.
- Purpose: show how much more often it trades (evidence speed) and how drawdown changes. Data for the original 10 coins was already seen.

## Outcomes
- **Gate passes:** paper challenger **volume_breakout_v1.1** (23 coins, 1% risk) replaces v1 in the same container. v1 had 0 trades, so no evidence is lost.
- **Gate fails:** keep v1 on its 10 coins, apply only the 1% risk change, and report the failure. Coins are not added.
- Every run is logged in `research/trial_registry.jsonl`.
