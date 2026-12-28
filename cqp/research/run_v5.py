"""Protocol v5 runner (strategies/PROTOCOL_v5.md): kickstart variants of volume_breakout_v1.
  python -m cqp.research.run_v5"""
from __future__ import annotations

import json
from pathlib import Path

from . import registry
from .engine import run as engine_run
from .run_v2 import limits_with_risk
from .signals import FAMILIES, add_features, load_frames
from .stats import metrics

ROOT = Path(__file__).resolve().parents[2]
FAM, RISK = "volume_breakout_v1", 0.01
MAIN, FRESH = ("2020-01-01", "2026-10-31"), ("2026-11-01", "2026-11-30")
VARIANTS = {"base": {"N": 20, "vol_mult": 2.0}, "A": {"N": 10, "vol_mult": 2.0},
            "B": {"N": 20, "vol_mult": 1.5}, "C": {"N": 10, "vol_mult": 1.5}}


def go(fr, params, period, cost=1.0, purpose="v5"):
    res = engine_run(fr, FAMILIES[FAM](fr, params), *period, 1000.0, cost, 0, limits_with_risk(RISK))
    m = metrics(res.equity, res.trades, res.exposure)
    years = (res.equity.index[-1] - res.equity.index[0]).days / 365.25
    m["trades_per_year"] = m["trades"] / years if years > 0 else 0
    registry.record(FAM, dict(params, risk_per_trade=RISK, universe="all23"), f"{period[0]}..{period[1]}", cost, 0,
                    {k: m.get(k) for k in ("total_return", "max_drawdown", "sharpe", "trades", "profit_factor",
                                           "expectancy_r", "trades_per_year")}, purpose)
    return m


def main():
    fr = add_features(load_frames())
    out = {}
    for name, v in VARIANTS.items():
        p = {**json.loads(registry.SPECS.read_text())["families"][FAM]["defaults"], **v}
        out[name] = {"main": go(fr, p, MAIN, 1.0, "v5_main"), "main_1.5x": go(fr, p, MAIN, 1.5, "v5_main_1.5x"),
                     "fresh_nov2026": go(fr, p, FRESH, 1.0, "v5_fresh_info")}
    b = out["base"]["main"]
    for name in ("A", "B", "C"):
        m, m15 = out[name]["main"], out[name]["main_1.5x"]
        g = {"trades_per_year_ge_1.3x": m["trades_per_year"] >= 1.3 * b["trades_per_year"],
             "return_ge_80pct_and_pf_gt_1.2": m["total_return"] >= 0.8 * b["total_return"] and (m.get("profit_factor") or 0) > 1.2,
             "dd_not_worse_by_3pts": m["max_drawdown"] >= b["max_drawdown"] - 0.03,
             "positive_at_1.5x_costs": m15["total_return"] > 0}
        out[name]["gates"] = {k: bool(v) for k, v in g.items()}
        out[name]["passed"] = all(g.values())
    passed = [n for n in ("A", "B", "C") if out[n]["passed"]]
    out["chosen"] = max(passed, key=lambda n: out[n]["main"]["total_return"] / max(1e-9, -out[n]["main"]["max_drawdown"])) \
        if passed else None
    (ROOT / "research" / "results" / "protocol_v5.json").write_text(json.dumps(out, indent=1, default=str))
    for n in VARIANTS:
        m, m15, f = out[n]["main"], out[n]["main_1.5x"], out[n]["fresh_nov2026"]
        print(f"{n:4s} ret {m['total_return']:+7.1%} (1.5x {m15['total_return']:+6.1%}) dd {m['max_drawdown']:6.1%} "
              f"trades/yr {m['trades_per_year']:5.1f} PF {m.get('profit_factor') or 0:4.2f} avgR {m.get('expectancy_r') or 0:+.2f} "
              f"| Nov-2026 ret {f['total_return']:+.1%} trades {f['trades']}" + (f"  gates {out[n].get('gates')}" if n != "base" else ""))
    print("CHOSEN:", out["chosen"])


if __name__ == "__main__":
    main()
