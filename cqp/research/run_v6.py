"""Protocol v6 runner (strategies/PROTOCOL_v6.md): short-side families via perpetual futures.
  python -m cqp.research.run_v6"""
from __future__ import annotations

import json
from pathlib import Path

from . import registry
from .engine import run as engine_run
from .run_v2 import limits_with_risk
from .signals import FAMILIES, add_features, load_frames
from .stats import metrics

ROOT = Path(__file__).resolve().parents[2]
RISK, SHORT_FEE = 0.01, 0.0005
DEV, HOLD, FULL = ("2020-01-01", "2024-12-31"), ("2025-01-01", "2026-11-30"), ("2020-01-01", "2026-11-30")
PRIMARY = ["BTC/USD", "ETH/USD", "SOL/USD", "XRP/USD"]
SHORTS = ["volume_breakdown_short_v1", "trend_breakdown_short_v1"]
SCEN = {"base": dict(cost=1.0, fee=SHORT_FEE, funding=0.0), "cost_1.5x": dict(cost=1.5, fee=SHORT_FEE, funding=0.0),
        "funding_10pct": dict(cost=1.0, fee=SHORT_FEE, funding=0.10), "spot_fees": dict(cost=1.0, fee=0.008, funding=0.0)}


def summ(res, m):
    keys = ("total_return", "max_drawdown", "sharpe", "trades", "profit_factor", "expectancy_r", "win_rate", "exposure_mean")
    return {k: m.get(k) for k in keys}


def go(fr, sigs, period, scen, family, universe, split, purpose):
    s = SCEN[scen]
    res = engine_run(fr, sigs, *period, 1000.0, s["cost"], 0, limits_with_risk(RISK), short_fee=s["fee"],
                     short_funding_annual=s["funding"])
    m = metrics(res.equity, res.trades, res.exposure)
    registry.record(family, {"risk_per_trade": RISK, "universe": universe, "scenario": scen, **s}, split, s["cost"], 0,
                    summ(res, m), purpose)
    return m, res


def main():
    fr_all = add_features(load_frames())
    spec = json.loads(registry.SPECS.read_text())["families"]
    out = {}
    for fam in SHORTS:
        registry.check_holdout(fam)
        p = spec[fam]["defaults"]
        out[fam] = {}
        for uname, pairs in (("primary4", PRIMARY), ("all23", list(fr_all))):
            fr = {k: fr_all[k] for k in pairs}
            sigs = FAMILIES[fam](fr, p)
            r = {"dev_base": go(fr, sigs, DEV, "base", fam, uname, "2020-01-01..2024-12-31", "v6_dev")[0]}
            for sc in SCEN:
                r[f"hold_{sc}"] = go(fr, sigs, HOLD, sc, fam, uname, "holdout", "v6_holdout")[0]
            out[fam][uname] = r
        r = out[fam]["primary4"]
        h = r["hold_base"]
        gates = {"hold_return_pos_pf_gt_1.2": h["total_return"] > 0 and (h.get("profit_factor") or 0) > 1.2,
                 "stress_all_positive": all(r[f"hold_{sc}"]["total_return"] > 0 for sc in ("cost_1.5x", "funding_10pct", "spot_fees")),
                 "dd_ge_-15pct": h["max_drawdown"] >= -0.15,
                 "dev_positive": r["dev_base"]["total_return"] > 0}
        out[fam]["gates"] = gates
        out[fam]["passed"] = all(gates.values())
    # Report only: combined book (long v1.1 on all coins + passing short family on primary 4)
    passing = [f for f in SHORTS if out[f]["passed"]]
    comb = {}
    long_sigs = FAMILIES["volume_breakout_v1"](fr_all, spec["volume_breakout_v1"]["defaults"])
    for name, extra in [("long_only", None)] + [(f"long_plus_{f}", f) for f in passing]:
        fr, sigs = dict(fr_all), dict(long_sigs)
        if extra:
            ss = FAMILIES[extra]({k: fr_all[k] for k in PRIMARY}, spec[extra]["defaults"])
            for k, v in ss.items():
                fr[k + "|S"] = fr_all[k]
                sigs[k + "|S"] = v
        for per_name, per in (("full", FULL), ("holdout_period", HOLD)):
            res = engine_run(fr, sigs, *per, 1000.0, 1.0, 0, limits_with_risk(RISK), short_fee=SHORT_FEE)
            comb[f"{name}_{per_name}"] = summ(res, metrics(res.equity, res.trades, res.exposure))
    out["combined_report_only"] = comb
    (ROOT / "research" / "results" / "protocol_v6.json").write_text(json.dumps(out, indent=1, default=str))
    for fam in SHORTS:
        for u in ("primary4", "all23"):
            r = out[fam][u]
            print(f"{fam:26s} {u:8s} DEV {r['dev_base']['total_return']:+6.1%} | HOLD base {r['hold_base']['total_return']:+6.1%} "
                  f"dd {r['hold_base']['max_drawdown']:6.1%} PF {r['hold_base'].get('profit_factor') or 0:4.2f} n={r['hold_base']['trades']:3d} "
                  f"| 1.5x {r['hold_cost_1.5x']['total_return']:+6.1%} fund {r['hold_funding_10pct']['total_return']:+6.1%} "
                  f"spot {r['hold_spot_fees']['total_return']:+6.1%}")
        print("   gates:", out[fam]["gates"], "PASSED" if out[fam]["passed"] else "FAILED")
    for k, v in comb.items():
        print(f"{k:45s} ret {v['total_return']:+7.1%} dd {v['max_drawdown']:6.1%} trades {v['trades']}")


if __name__ == "__main__":
    main()
