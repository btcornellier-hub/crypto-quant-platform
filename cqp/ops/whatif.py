"""Deterministic 'what if we used more capital?' analysis (no AI, no forecasts of returns).
Shows how position sizes, liquidity limits, exchange minimums and fixed costs change with capital."""
from __future__ import annotations

import json

from cqp.risk import limits as L
from cqp.risk.gate import position_size
from cqp.risk.statefile import read_state
from . import data as D

TYPICAL_STOP = 0.09          # volume breakout stops are ~2x ATR, typically 7-12% below entry


def capital_analysis(capital: float, conn=None) -> dict:
    lim = L.load(D.CONFIG_DIR / "risk_limits.json")
    stake, detail = position_size(capital, 100.0, 100.0 * (1 - TYPICAL_STOP), lim, 0.0)
    _, _, mkt = read_state(D.STATE_DIR / "market.json")
    liq = {}
    for pair, v in (mkt.get("pairs") or {}).items():
        vol = v.get("volume_24h_usd") or 0
        cap = vol * lim.filters["max_pct_of_24h_volume"]
        liq[pair] = {"max_position_by_liquidity_usd": round(cap, 2), "limits_this_capital": cap < stake,
                     "exchange_min_order_usd": v.get("costmin")}
    costs = json.loads((D.CONFIG_DIR / "costs.json").read_text())
    fixed_year = 12 * (sum(costs["infrastructure_monthly_usd"].values()) + costs["ai_monthly_budget_usd"])
    return {
        "capital_usd": capital,
        "typical_position_usd": round(stake, 2), "binding_constraint": detail.get("binding_constraint"),
        "max_loss_per_trade_usd_planned": round(capital * lim.account["risk_per_trade_pct"], 2),
        "max_invested_usd": round(capital * lim.account["max_exposure_pct"], 2),
        "daily_weekly_drawdown_stop_usd": [round(capital * lim.account[k], 2)
                                           for k in ("daily_loss_pct", "weekly_loss_pct", "max_drawdown_pct")],
        "pairs_where_liquidity_caps_position": [p for p, v in liq.items() if v["limits_this_capital"]],
        "liquidity_by_pair": liq,
        "fixed_costs_per_year_usd_max": round(fixed_year, 2),
        "return_needed_to_cover_fixed_costs": round(fixed_year / capital, 4) if capital else None,
        "notes": ["Returns are NOT forecast here: past paper/backtest results don't scale reliably.",
                  "Capital increases are never automatic and require the evidence minimums plus owner approval.",
                  "Fees scale with trade size; fixed costs do not, so larger capital dilutes fixed costs."],
    }
