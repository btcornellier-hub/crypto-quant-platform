"""Protocol v2 runner (strategies/PROTOCOL_v2.md): 0.75% risk per trade, exposure-matched benchmark,
single holdout opening per family. Every run is logged to the trial registry.
  python -m cqp.research.run_v2"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pandas as pd

from cqp.risk import limits as L
from . import registry
from .engine import run as engine_run
from .run import FEE, SPLITS
from .signals import FAMILIES, add_features, load_frames
from .stats import bootstrap_mean_ci, metrics, monte_carlo_drawdown

ROOT = Path(__file__).resolve().parents[2]
FAMS = ["trend_breakout_v3", "volume_breakout_v1", "squeeze_breakout_v1", "rs_rotation_v1"]
RISK = 0.0075
SWEEP = [0.003, 0.005, 0.0075, 0.010]
CAPITAL = 1000.0


def limits_with_risk(risk: float):
    base = L.load()
    raw = copy.deepcopy(base.raw)
    raw["account"]["risk_per_trade_pct"] = risk
    L.validate(raw)
    return L.Limits(raw=raw, sha256=f"research-risk-{risk}")


def run_once(fr, fam, params, split, start, end, risk, cost_mult=1.0, purpose="v2"):
    res = engine_run(fr, FAMILIES[fam](fr, params), start, end, CAPITAL, cost_mult, 0, limits_with_risk(risk))
    m = metrics(res.equity, res.trades, res.exposure)
    registry.record(fam, dict(params, risk_per_trade=risk), split, cost_mult, 0,
                    {k: m.get(k) for k in ("total_return", "cagr", "max_drawdown", "sharpe", "trades",
                                           "profit_factor", "expectancy_r", "avg_exposure")}, purpose)
    return res, m


def matched_btc(fr, start, end, weight):
    px = fr["BTC/USD"]["close"].loc[start:end]
    eq = CAPITAL * (1 - weight) + CAPITAL * weight * (1 - FEE) * px / px.iloc[0]
    eq = eq * 1.0
    eq.iloc[-1] = CAPITAL * (1 - weight) + (eq.iloc[-1] - CAPITAL * (1 - weight)) * (1 - FEE)   # exit fee
    m = metrics(eq, pd.DataFrame())
    return {"weight": weight, "total_return": m["total_return"], "max_drawdown": m["max_drawdown"]}


def main() -> None:
    specs = json.loads(registry.SPECS.read_text())["families"]
    fr = add_features(load_frames())
    out = {"risk_per_trade": RISK, "families": {}, "sweep": {}}

    # Illustrative risk sweep on already-seen data (development + validation), not used for decisions
    s0, e0 = SPLITS["development"][0], SPLITS["validation"][1]
    for fam in FAMS:
        out["sweep"][fam] = {}
        for risk in SWEEP:
            _, m = run_once(fr, fam, specs[fam]["defaults"], "dev+validation", s0, e0, risk, purpose="v2_sweep_illustrative")
            out["sweep"][fam][str(risk)] = {k: m[k] for k in ("total_return", "cagr", "max_drawdown", "sharpe",
                                                              "trades", "avg_exposure")}
    btc = matched_btc(fr, s0, e0, 1.0)
    out["sweep_btc_buy_and_hold"] = btc

    for fam in FAMS:
        d = specs[fam]["defaults"]
        f = {}
        # Secondary: validation (seen in Phase 3)
        _, v15 = run_once(fr, fam, d, "validation", *SPLITS["validation"], RISK, 1.5, "v2_secondary")
        res_v, v = run_once(fr, fam, d, "validation", *SPLITS["validation"], RISK, 1.0, "v2_secondary_base")
        f["validation"], f["validation_1.5x"] = v, v15
        f["validation_matched_btc"] = matched_btc(fr, *SPLITS["validation"], v["avg_exposure"] or 0.0)
        # Decisive: holdout, opened once (lock checked before either run)
        registry.check_holdout(fam)
        res_h, h = run_once(fr, fam, d, "holdout", *SPLITS["holdout"], RISK, 1.0, "v2_gate")
        _, h15 = run_once(fr, fam, d, "holdout", *SPLITS["holdout"], RISK, 1.5, "v2_gate")
        mb = matched_btc(fr, *SPLITS["holdout"], h["avg_exposure"] or 0.0)
        f["holdout"], f["holdout_1.5x"], f["holdout_matched_btc"] = h, h15, mb
        f["holdout_trades"] = res_h.trades[["pair", "entry_date", "exit_date", "pnl", "r", "reason"]].assign(
            entry_date=lambda x: x.entry_date.astype(str), exit_date=lambda x: x.exit_date.astype(str)
        ).to_dict("records") if len(res_h.trades) else []
        f["holdout_expectancy_r_ci90"] = bootstrap_mean_ci(res_h.trades.r.to_numpy()) if len(res_h.trades) > 1 else None
        f["holdout_mc_dd"] = monte_carlo_drawdown(res_h.trades.pnl.to_numpy(), CAPITAL) if len(res_h.trades) > 4 else None
        g1 = bool(h15["total_return"] > 0)
        g2 = bool(h["total_return"] >= mb["total_return"])
        g3 = bool(h["max_drawdown"] >= -0.15)
        sec = bool(v15["total_return"] > 0)
        f["gates"] = {"holdout_positive_1.5x": g1, "beats_matched_btc": g2, "drawdown_ok": g3, "validation_secondary": sec}
        f["classification"] = ("PAPER CHALLENGER CANDIDATE" if g1 and g2 and g3 and sec else
                               "INVESTIGATE" if g1 and g2 and g3 else "REJECT")
        out["families"][fam] = f
    out["holdout_btc_buy_and_hold"] = matched_btc(fr, *SPLITS["holdout"], 1.0)
    p = ROOT / "research" / "results" / "protocol_v2.json"
    p.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v["classification"] for k, v in out["families"].items()}, indent=1))


if __name__ == "__main__":
    main()
