"""Protocol v8 runner (strategies/PROTOCOL_v8.md). python -m cqp.research.run_v8"""
from __future__ import annotations

import json
from pathlib import Path

from . import registry
from .carry import daily_funding, simulate
from .engine import run as engine_run
from .run_v2 import limits_with_risk
from .run_v6 import PRIMARY, SHORT_FEE, SHORTS
from .signals import FAMILIES, add_features, load_frames
from .stats import metrics

ROOT = Path(__file__).resolve().parents[2]
COINS = ["BTC", "ETH", "SOL", "XRP"]
DEV, HOLD = ("2020-01-01", "2024-12-31"), ("2025-01-01", "2026-11-30")


def carry_stats(total, trades, start, end):
    yrs = (total.index[-1] - total.index[0]).days / 365.25
    ret = total.iloc[-1] / 1000 - 1
    dd = (total / total.cummax() - 1).min()
    return {"total_return": ret, "annualised": (1 + ret) ** (1 / yrs) - 1 if yrs > 0 else 0, "max_drawdown": dd,
            "round_trips": len(trades), "funding_usd": float(trades["funding_usd"].sum()) if len(trades) else 0.0,
            "cost_usd": float(trades["cost_usd"].sum()) if len(trades) else 0.0,
            "days_in_market_avg": float(trades["days"].mean()) if len(trades) else 0.0}


def main():
    spec = json.loads(registry.SPECS.read_text())["families"]
    p = spec["funding_carry_v1"]["defaults"]
    registry.check_holdout("funding_carry_v1")
    out = {"A": {}}
    for name, per, split, cm, extra in [("dev", DEV, "2020-01-01..2024-12-31", 1.0, {}), ("hold", HOLD, "holdout", 1.0, {}),
                                        ("hold_1.5x", HOLD, "holdout", 1.5, {}), ("hold_spot_maker", HOLD, "holdout", 1.0, {"spot_fee": 0.004}),
                                        ("dev_spot_maker", DEV, "2020-01-01..2024-12-31", 1.0, {"spot_fee": 0.004})]:
        pp = {**p, **extra}
        tot, tr, _ = simulate(COINS, *per, pp, 1000.0, cm)
        st = carry_stats(tot, tr, *per)
        registry.record("funding_carry_v1", {**pp, "coins": COINS}, split, cm, 0, st, "v8_" + name)
        out["A"][name] = st
    a = out["A"]
    out["A"]["gates"] = g = {"dev_positive": a["dev"]["total_return"] > 0, "hold_positive": a["hold"]["total_return"] > 0,
                             "hold_annualised_gt_3pct": a["hold"]["annualised"] > 0.03, "hold_1.5x_positive": a["hold_1.5x"]["total_return"] > 0}
    out["A"]["passed"] = all(g.values())
    # B: v6 shorts with real funding (descriptive)
    fa = add_features(load_frames())
    fr = {k: fa[k] for k in PRIMARY}
    fs = {f"{c}/USD": daily_funding(c) for c in COINS}
    out["B"] = {}
    for fam in SHORTS:
        sig = FAMILIES[fam](fr, spec[fam]["defaults"])
        for name, per in (("dev", DEV), ("hold", HOLD)):
            res = engine_run(fr, sig, *per, 1000.0, 1.0, 0, limits_with_risk(0.01), short_fee=SHORT_FEE, short_funding_series=fs)
            m = metrics(res.equity, res.trades, res.exposure)
            s = {k: m.get(k) for k in ("total_return", "max_drawdown", "trades", "profit_factor")}
            registry.record(fam, {"universe": "primary4", "funding": "binance_actual"}, f"{per[0]}..{per[1]}", 1.0, 0, s, "v8_B_descriptive")
            out["B"][f"{fam}_{name}"] = s
    (ROOT / "research" / "results" / "protocol_v8.json").write_text(json.dumps(out, indent=1, default=str))
    for k in ("dev", "hold", "hold_1.5x", "dev_spot_maker", "hold_spot_maker"):
        s = a[k]
        print(f"A carry {k:16s} total {s['total_return']:+6.1%} ann {s['annualised']:+5.1%} dd {s['max_drawdown']:6.1%} "
              f"round trips {s['round_trips']:3d} funding ${s['funding_usd']:7.2f} costs ${s['cost_usd']:6.2f} avg days {s['days_in_market_avg']:.0f}")
    print("A gates:", g, "PASSED" if out["A"]["passed"] else "FAILED")
    for k, v in out["B"].items():
        print(f"B {k:36s} total {v['total_return']:+6.1%} dd {v['max_drawdown']:6.1%} trades {v['trades']} PF {v.get('profit_factor') or 0:.2f}")


if __name__ == "__main__":
    main()
