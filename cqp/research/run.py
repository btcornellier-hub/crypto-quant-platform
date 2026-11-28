"""Phase 3 validation runner: executes strategies/PROTOCOL.md exactly, logging every run.
  python -m cqp.research.run            (all families)
Outputs research/results/phase3.json and docs/PHASE3_VALIDATION.md."""
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import registry
from .engine import run as engine_run
from .signals import FAMILIES, add_features, load_frames
from .stats import (block_bootstrap_sharpe_ci, bootstrap_mean_ci, by_regime, deflated_sharpe, metrics,
                    monte_carlo_drawdown, pbo_cscv)

ROOT = Path(__file__).resolve().parents[2]
SPLITS = {"development": ("2020-01-01", "2022-12-31"), "validation": ("2023-01-01", "2025-06-30"),
          "holdout": ("2025-07-01", "2026-10-31")}
FEE = 0.008
CAPITAL = 1000.0


def benchmarks(fr, start, end) -> dict:
    def hold(weights: dict[str, float]):
        px = {p: fr[p]["close"].loc[start:end] for p in weights}
        idx = px[next(iter(px))].index
        eq = sum(CAPITAL * w * (1 - FEE) * px[p].reindex(idx).ffill() / px[p].iloc[0] for p, w in weights.items()
                 if w > 0)
        cash = CAPITAL * (1 - sum(weights.values()))
        return (eq + cash) * 1.0
    out = {}
    for name, w in {"BTC buy-and-hold": {"BTC/USD": 1.0}, "ETH buy-and-hold": {"ETH/USD": 1.0},
                    "50/50 BTC/ETH": {"BTC/USD": 0.5, "ETH/USD": 0.5},
                    "Exposure-matched 30% BTC / 70% cash": {"BTC/USD": 0.3}}.items():
        e = hold(w)
        m = metrics(e, pd.DataFrame())
        out[name] = {k: m[k] for k in ("total_return", "cagr", "max_drawdown", "sharpe")}
    out["Cash"] = {"total_return": 0.0, "cagr": 0.0, "max_drawdown": 0.0, "sharpe": 0.0}
    return out


def one(fr, family, params, split, cost_mult=1.0, delay=0, purpose="test"):
    start, end = SPLITS[split]
    if split == "holdout":
        registry.check_holdout(family)
    res = engine_run(fr, FAMILIES[family](fr, params), start, end, CAPITAL, cost_mult, delay)
    m = metrics(res.equity, res.trades, res.exposure)
    registry.record(family, params, split, cost_mult, delay,
                    {k: m.get(k) for k in ("total_return", "cagr", "max_drawdown", "sharpe", "trades",
                                           "profit_factor", "expectancy_r")}, purpose)
    return res, m


def main() -> None:
    specs = json.loads(registry.SPECS.read_text())["families"]
    fr = add_features(load_frames())
    btc_regime = fr["BTC/USD"]["btc_regime"]
    bench = {s: benchmarks(fr, *SPLITS[s]) for s in SPLITS}
    report: dict = {"benchmarks": bench, "families": {}}

    # Pass 1: development defaults + sensitivity grids (all families), collecting daily returns for DSR/PBO
    dev_returns: dict[str, pd.DataFrame] = {}
    all_trial_sr: list[float] = []
    for fam, spec in specs.items():
        d = spec["defaults"]
        res, m = one(fr, fam, d, "development", purpose="gate1_default")
        grid_keys = list(spec["grid"])
        configs = [dict(d, **dict(zip(grid_keys, vals))) for vals in itertools.product(*spec["grid"].values())] \
            if grid_keys else []
        grid_rows, cols = [], {"default": res.equity.pct_change()}
        for c in configs:
            if c == d:
                gm = m
                ge = res.equity
            else:
                gres, gm = one(fr, fam, c, "development", purpose="sensitivity")
                ge = gres.equity
            grid_rows.append({**{k: c[k] for k in grid_keys}, "total_return": gm["total_return"],
                              "sharpe": gm["sharpe"], "trades": gm["trades"]})
            cols[json.dumps(c, sort_keys=True)] = ge.pct_change()
        dev_returns[fam] = pd.DataFrame(cols)
        for col in dev_returns[fam]:
            r = dev_returns[fam][col].dropna()
            if r.std() > 0:
                all_trial_sr.append(r.mean() / r.std())
        positive = sum(1 for g in grid_rows if g["total_return"] > 0)
        plateau = (positive / len(grid_rows)) if grid_rows else (1.0 if m["total_return"] > 0 else 0.0)
        pf = m.get("profit_factor") or 0
        gate1 = bool(m["total_return"] > 0 and pf > 1.1 and plateau >= 0.6)
        report["families"][fam] = {"spec": spec, "development": m, "grid": grid_rows,
                                   "plateau_share_positive": plateau, "gate1": gate1,
                                   "pbo": pbo_cscv(dev_returns[fam].drop(columns=["default"]))
                                   if len(configs) > 2 else None}

    n_trials = len({(e["family"], json.dumps(e["params"], sort_keys=True)) for e in registry.entries()})
    sr_var = float(np.var(all_trial_sr)) if len(all_trial_sr) > 1 else 0.0
    report["n_trials"], report["trial_sr_var"] = n_trials, sr_var

    # Pass 2: validation (+ stress) for every family; holdout only for gate 1+2 survivors
    for fam, spec in specs.items():
        d, f = spec["defaults"], report["families"][fam]
        res_v, m_v = one(fr, fam, d, "validation", purpose="report_base")
        _, m_v15 = one(fr, fam, d, "validation", cost_mult=1.5, purpose="gate2")
        _, m_v2 = one(fr, fam, d, "validation", cost_mult=2.0, purpose="stress")
        _, m_v3 = one(fr, fam, d, "validation", cost_mult=3.0, purpose="stress")
        _, m_vd = one(fr, fam, d, "validation", delay=1, purpose="stress_delay")
        bench_sharpe = bench["validation"]["Exposure-matched 30% BTC / 70% cash"]["sharpe"]
        gate2 = bool(m_v15["total_return"] > 0 and m_v15["sharpe"] >= bench_sharpe)
        rets = res_v.equity.pct_change().dropna()
        f["validation"] = m_v
        f["stress"] = {"cost_1.5x": m_v15, "cost_2x": m_v2, "cost_3x": m_v3, "delay_1d": m_vd}
        f["gate2"] = gate2
        f["stats"] = {
            "expectancy_r_ci90": bootstrap_mean_ci(res_v.trades.r.to_numpy()) if len(res_v.trades) else None,
            "sharpe_ci90": block_bootstrap_sharpe_ci(rets),
            "deflated_sharpe": deflated_sharpe(rets, n_trials, sr_var),
            "monte_carlo_dd": monte_carlo_drawdown(res_v.trades.pnl.to_numpy(), CAPITAL) if len(res_v.trades) else None,
            "by_btc_regime": by_regime(res_v.equity, btc_regime),
            "exits": res_v.trades.reason.value_counts().to_dict() if len(res_v.trades) else {},
        }
        if f["gate1"] and gate2:
            res_h, m_h = one(fr, fam, d, "holdout", purpose="gate3")
            f["holdout"], f["gate3"] = m_h, bool(m_h["total_return"] > 0)
        else:
            f["holdout"], f["gate3"] = None, None
        f["classification"] = ("PAPER CHALLENGER CANDIDATE" if f["gate3"] else
                               "INVESTIGATE" if (f["gate1"] and gate2) else "REJECT")

    out = ROOT / "research" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "phase3.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps({k: v["classification"] for k, v in report["families"].items()}, indent=1))


if __name__ == "__main__":
    main()
