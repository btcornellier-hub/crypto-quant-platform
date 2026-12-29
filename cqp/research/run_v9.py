"""Protocol v9 runner. python -m cqp.research.run_v9"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from cqp.risk import limits as L
from . import registry
from .adaptive import walk_forward
from .carry import daily_funding
from .engine import run as engine_run
from .run_v6 import PRIMARY, SHORT_FEE
from .signals import FAMILIES, add_features, load_frames

ROOT = Path(__file__).resolve().parents[2]
START, END, WF = "2020-01-01", "2026-11-30", "2021-01-01"


def lim(r, p, x):
    raw = copy.deepcopy(L.load().raw)
    a = raw["account"]
    a["risk_per_trade_pct"], a["max_position_pct"], a["max_exposure_pct"] = r, p, x
    return L.Limits(raw=raw, sha256=f"v9-{r}-{p}-{x}")


def stats(eq):
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    tot = eq.iloc[-1] / eq.iloc[0] - 1
    return {"total_return": tot, "per_year": (1 + tot) ** (1 / yrs) - 1, "max_drawdown": float((eq / eq.cummax() - 1).min()),
            "sharpe": float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0}


def main():
    fa = add_features(load_frames())
    spec = json.loads(registry.SPECS.read_text())["families"]
    fs = {f"{c}/USD": daily_funding(c) for c in ("BTC", "ETH", "SOL", "XRP")}
    vb = FAMILIES["volume_breakout_v1"](fa, spec["volume_breakout_v1"]["defaults"])
    tb = FAMILIES["trend_breakout_v3"](fa, spec["trend_breakout_v3"]["defaults"])
    sh = FAMILIES["trend_breakdown_short_v1"]({k: fa[k] for k in PRIMARY}, spec["trend_breakdown_short_v1"]["defaults"])
    shf = {k + "|S": fa[k] for k in PRIMARY}
    shs = {k + "|S": v for k, v in sh.items()}
    books = {"L1": (fa, vb, (.01, .10, .30)), "L2": (fa, vb, (.02, .20, .60)), "T1": (fa, tb, (.01, .10, .30)),
             "S1": (shf, shs, (.01, .10, .30)), "LS1": ({**fa, **shf}, {**vb, **shs}, (.01, .10, .30)),
             "LS2": ({**fa, **shf}, {**vb, **shs}, (.02, .20, .60))}
    curves = {}
    for name, (fr, sg, (r, p, x)) in books.items():
        res = engine_run(fr, sg, START, END, 1000.0, 1.0, 0, lim(r, p, x), short_fee=SHORT_FEE, short_funding_series=fs)
        curves[name] = res.equity
    ad, picks = walk_forward(curves, WF)
    out = {"adaptive": stats(ad)}
    for k in ("L1", "L2", "T1", "S1", "LS1", "LS2"):
        out[k] = stats(curves[k].loc[WF:])
    btc = fa["BTC/USD"]["close"].loc[WF:END]
    out["BTC_hold"] = stats(btc / btc.iloc[0] * 1000)
    g = {"return_gt_L1": out["adaptive"]["total_return"] > out["L1"]["total_return"],
         "sharpe_gt_L1": out["adaptive"]["sharpe"] > out["L1"]["sharpe"],
         "dd_not_worse_than_L2": out["adaptive"]["max_drawdown"] >= out["L2"]["max_drawdown"]}
    out["gates"], out["passed"], out["picks"] = g, all(g.values()), picks
    yr = lambda e: (e.groupby(e.index.year).last() / e.groupby(e.index.year).last().shift(1).fillna(e.iloc[0]) - 1)
    out["by_year"] = {k: {int(y): float(v) for y, v in yr(s).items()} for k, s in
                      {"adaptive": ad, "L1": curves["L1"].loc[WF:], "L2": curves["L2"].loc[WF:], "LS2": curves["LS2"].loc[WF:]}.items()}
    registry.record("adaptive_selector_v1", {"candidates": list(books), "lookback": 365, "switch_cost": 0.01}, f"{WF}..{END}", 1.0, 0,
                    {k: round(v, 4) for k, v in out["adaptive"].items()}, "v9_walk_forward")
    (ROOT / "research" / "results" / "protocol_v9.json").write_text(json.dumps(out, indent=1, default=str))
    for k in ("adaptive", "L1", "L2", "T1", "S1", "LS1", "LS2", "BTC_hold"):
        s = out[k]
        print(f"{k:9s} total {s['total_return']:+8.1%} per-yr {s['per_year']:+6.1%} maxDD {s['max_drawdown']:6.1%} sharpe {s['sharpe']:.2f}")
    print("gates", g, "PASSED" if out["passed"] else "FAILED")
    from collections import Counter
    print("months picked:", dict(Counter(p[1] for p in picks)), "| switches:", sum(1 for a, b in zip(picks, picks[1:]) if a[1] != b[1]))
    print("by year:", json.dumps({k: {y: f"{v:+.1%}" for y, v in d.items()} for k, d in out["by_year"].items()}))
    print("last 6 picks:", picks[-6:])


if __name__ == "__main__":
    main()
