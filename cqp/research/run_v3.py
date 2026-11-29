"""Protocol v3 runner (strategies/PROTOCOL_v3.md): cross-asset out-of-sample gate on the 13 new coins,
plus an informational 23-coin vs 10-coin comparison. 1% risk per trade. Every run is logged.
  python -m cqp.research.run_v3"""
from __future__ import annotations

import json
from pathlib import Path

from . import registry
from .engine import run as engine_run
from .run_v2 import limits_with_risk
from .signals import FAMILIES, add_features, load_frames
from .stats import bootstrap_mean_ci, metrics

ROOT = Path(__file__).resolve().parents[2]
RISK, START, END, CAPITAL = 0.01, "2020-01-01", "2026-10-31", 1000.0
FAM = "volume_breakout_v1"
ORIGINAL10 = {"BTC/USD", "ETH/USD", "SOL/USD", "XRP/USD", "DOGE/USD", "PEPE/USD", "SHIB/USD", "BONK/USD",
              "PENGU/USD", "TRUMP/USD"}


def go(fr, sig_pairs, label, cost_mult=1.0, purpose="v3"):
    params = json.loads(registry.SPECS.read_text())["families"][FAM]["defaults"]
    sigs = FAMILIES[FAM](fr, params)
    sigs = {p: s for p, s in sigs.items() if p in sig_pairs}
    res = engine_run(fr, sigs, START, END, CAPITAL, cost_mult, 0, limits_with_risk(RISK))
    m = metrics(res.equity, res.trades, res.exposure)
    registry.record(FAM, dict(params, risk_per_trade=RISK, universe=label), "full_2020_2026", cost_mult, 0,
                    {k: m.get(k) for k in ("total_return", "cagr", "max_drawdown", "sharpe", "trades", "profit_factor",
                                           "expectancy_r", "avg_exposure")}, purpose)
    return res, m


def main():
    fr = add_features(load_frames())
    new = sorted(set(fr) - ORIGINAL10)
    out = {"new_coins": new}
    res_a, a = go(fr, set(new), "new13", 1.0, "v3_gate_A_base")
    _, a15 = go(fr, set(new), "new13", 1.5, "v3_gate_A_1.5x")
    gates = {"net_positive_1.5x": bool(a15["total_return"] > 0), "profit_factor_gt_1.1": bool((a.get("profit_factor") or 0) > 1.1),
             "trades_ge_30": bool(a["trades"] >= 30), "max_dd_ge_-20%": bool(a["max_drawdown"] >= -0.20)}
    out["test_A"] = {"base": a, "cost_1.5x": a15, "gates": gates, "passed": all(gates.values()),
                     "expectancy_r_ci90": bootstrap_mean_ci(res_a.trades.r.to_numpy()) if len(res_a.trades) > 1 else None,
                     "by_coin": res_a.trades.groupby("pair").pnl.agg(["count", "sum"]).round(2).to_dict("index")
                     if len(res_a.trades) else {}}
    res10, m10 = go(fr, ORIGINAL10, "orig10", 1.0, "v3_info_B")
    res23, m23 = go(fr, set(fr), "all23", 1.0, "v3_info_B")
    yrs = lambda m: max((len(m and res10.equity) or 1) / 365, 1e-9)
    out["test_B"] = {"orig10": m10, "all23": m23,
                     "trades_per_year_orig10": m10["trades"] / ((res10.equity.index[-1] - res10.equity.index[0]).days / 365.25),
                     "trades_per_year_all23": m23["trades"] / ((res23.equity.index[-1] - res23.equity.index[0]).days / 365.25)}
    (ROOT / "research" / "results" / "protocol_v3.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({"gate_A_passed": out["test_A"]["passed"], "gates": gates}, indent=1))


if __name__ == "__main__":
    main()
