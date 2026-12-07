"""Stocks Protocol v1 runner (strategies/STOCKS_PROTOCOL_v1.md). Every run is logged in
research/stock_trial_registry.jsonl; the holdout is opened once per family spec.
  PYTHONPATH=. .venv/bin/python -m cqp.stocks.run"""
from __future__ import annotations

import copy
import hashlib
import itertools
import json
import subprocess
import sys

import numpy as np
import pandas as pd

from cqp.research import stats as S
from cqp.risk import limits as L

from . import analysis as A
from . import data as D
from .engine import Result, run_events, run_weights
from .signals import ALLOC_FAMILIES, EVENT_FAMILIES, features

SPECS = D.ROOT / "strategies" / "stocks_specs.json"
LIMITS_PATH = D.ROOT / "config" / "stock_risk_limits.proposed.json"
OUT = D.ROOT / "research" / "results" / "stocks_protocol_v1.json"
SUMMARY_KEYS = ("total_return", "cagr", "max_drawdown", "sharpe", "sortino", "trades", "rebalances", "win_rate",
                "profit_factor", "expectancy_r", "avg_exposure", "fees_usd", "avg_days_held", "same_day_stops",
                "top5_share_of_profit", "best_trade_ret", "worst_trade_ret")


def commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=D.ROOT, text=True).strip()
    except Exception:
        return "unknown"


def spec_hash(fam: str, specs: dict) -> str:
    return hashlib.sha256(json.dumps(specs["families"][fam], sort_keys=True).encode()).hexdigest()[:16]


def limits_with_risk(risk: float):
    base = L.load(LIMITS_PATH)
    raw = copy.deepcopy(base.raw)
    raw["account"]["risk_per_trade_pct"] = risk
    L.validate(raw)
    return L.Limits(raw=raw, sha256=f"stock-research-{risk}")


class Runner:
    def __init__(self, F, specs):
        self.F, self.specs = F, specs
        self.cap = specs["capital"]
        self.base_limits = L.load(LIMITS_PATH)
        self.fee = self.base_limits.costs["fee_per_side"]
        self.commit = commit()
        self.sr_pool: list[float] = []
        self.cache: dict = {}

    def run(self, fam, params, split, start, end, cost_mult=1.0, risk=None, purpose="", log=True) -> tuple[Result, dict]:
        kind = self.specs["families"][fam]["kind"]
        key = (fam, json.dumps(params, sort_keys=True), start, end, cost_mult, risk)
        if key in self.cache:
            return self.cache[key]
        if kind == "event":
            lim = limits_with_risk(risk) if risk else self.base_limits
            res = run_events(self.F, EVENT_FAMILIES[fam](self.F, params), start, end, lim, self.cap, cost_mult)
        else:
            res = run_weights(self.F, ALLOC_FAMILIES[fam](self.F, params), start, end, self.fee, self.cap, cost_mult)
        m = A.metrics(res)
        r = A.excess(res.equity.pct_change().dropna())
        if r.std() > 0:
            self.sr_pool.append(float(r.mean() / r.std()))
        if log:
            A.record(fam, spec_hash(fam, self.specs), self.commit, split,
                     dict(params, risk_per_trade=risk or self.base_limits.account["risk_per_trade_pct"]),
                     cost_mult, {k: m.get(k) for k in SUMMARY_KEYS}, purpose)
        self.cache[key] = (res, m)
        return res, m


def grid(spec: dict):
    g = spec["grid"]
    if not g:
        return [dict(spec["defaults"])]
    keys = sorted(g)
    return [dict(spec["defaults"], **dict(zip(keys, vals))) for vals in itertools.product(*(g[k] for k in keys))]


def brief(m: dict) -> dict:
    return {k: (round(m[k], 4) if isinstance(m.get(k), float) else m.get(k)) for k in SUMMARY_KEYS if k in m}


def load_all():
    tickers = [p.stem.replace("_", "^", 1) if p.stem.startswith("_") else p.stem for p in D.DATA.glob("*.feather")]
    frames = {}
    for t in tickers:
        df = D.load_cached(t)
        if df is not None and len(df):
            frames[t.replace("-", ".") if t not in D.ETFS and not t.startswith("^") else t] = df
    mem = D.load_membership()
    cal = frames["SPY"].loc[D.START:].index
    cal = cal[cal < pd.Timestamp.now(tz="America/New_York").normalize().tz_localize(None)]   # drop today's incomplete bar
    panel = D.build_panel(frames, mem, cal)
    stocks = set(mem["ticker"]) & set(frames)
    return panel, frames, mem, cal, stocks


def main():
    specs = json.loads(SPECS.read_text())
    panel, frames, mem, cal, stocks = load_all()
    F = features(panel, stocks)
    A.RF = F.rf_daily
    R = Runner(F, specs)
    sp = specs["splits"]
    dev, val = sp["dev"], sp["validation"]
    hold = [sp["holdout"][0], str(cal[-1].date())]
    stress = specs["stress_cost_mult"]
    out = {"data": {"first": str(cal[0].date()), "last": str(cal[-1].date()), "tickers_with_data": len(stocks),
                    "membership_tickers": int(mem["ticker"].nunique()),
                    "coverage_by_year": D.coverage_report(mem, frames, cal)},
           "holdout_period": hold, "families": {}}
    print("coverage:", out["data"]["coverage_by_year"], flush=True)

    # 1) development grids (tuning allowed) + PBO
    for fam, spec in specs["families"].items():
        cfgs = grid(spec)
        rets = {}
        for k, p in enumerate(cfgs):
            res, m = R.run(fam, p, "dev", *dev, purpose="stocks_v1_dev_grid")
            rets[f"c{k}"] = res.equity.pct_change()
        try:
            pbo = S.pbo_cscv(pd.DataFrame(rets)) if len(cfgs) > 1 else None
        except ValueError:          # e.g. no configuration traded in some sub-period
            pbo = None
        res, m = R.run(fam, spec["defaults"], "dev", *dev, purpose="stocks_v1_dev_default")
        out["families"][fam] = {"dev_default": brief(m), "dev_grid_pbo": pbo,
                                "dev_grid": [dict(p=p, **{k: brief(R.cache[(fam, json.dumps(p, sort_keys=True), *dev, 1.0, None)][1]).get(k)
                                                         for k in ("cagr", "max_drawdown", "sharpe", "trades")}) for p in cfgs]}
        print(fam, "dev", brief(m)["cagr"], "pbo", pbo, flush=True)

    # 2) validation (defaults) + market-filter test, decided on validation and frozen
    for fam, spec in specs["families"].items():
        p = dict(spec["defaults"])
        _, mv = R.run(fam, p, "validation", *val, purpose="stocks_v1_val")
        _, mv2 = R.run(fam, p, "validation", *val, cost_mult=stress, purpose="stocks_v1_val_stress")
        fo = out["families"][fam]
        fo.update(val_default=brief(mv), val_stress=brief(mv2))
        if fam in specs["market_filter_families"]:
            pf = dict(p, mkt_filter=True)
            R.run(fam, pf, "dev", *dev, purpose="stocks_v1_mktfilter_dev")
            _, mf = R.run(fam, pf, "validation", *val, purpose="stocks_v1_mktfilter_val")
            _, mf2 = R.run(fam, pf, "validation", *val, cost_mult=stress, purpose="stocks_v1_mktfilter_val_stress")
            adopt = (mf2["cagr"] > mv2["cagr"]) and (mf["max_drawdown"] >= mv["max_drawdown"] - 0.03)
            fo["mkt_filter"] = {"val_with_filter": brief(mf), "val_with_filter_stress": brief(mf2), "adopted": bool(adopt)}
        print(fam, "val", brief(mv)["cagr"], flush=True)

    # 3) risk sweep (illustrative, dev+val only)
    for fam in ("svb_v1", "vbo_trail_v1", "leader_bo_v1", "gap_go_v1"):
        p = dict(specs["families"][fam]["defaults"])
        if out["families"][fam].get("mkt_filter", {}).get("adopted"):
            p["mkt_filter"] = True
        out["families"][fam]["risk_sweep_dev_val"] = {
            str(rk): brief(R.run(fam, p, "dev_val", dev[0], val[1], risk=rk, purpose="stocks_v1_risk_sweep")[1])
            for rk in specs["risk_sweep"]}

    # 4) holdout: opened once per family spec
    episodes = A.bear_episodes(F.spy_close)
    out["bear_episodes"] = [{"from": str(a.date()), "to": str(b.date()), "spy": round(x, 4)} for a, b, x in episodes]
    for fam, spec in specs["families"].items():
        fo = out["families"][fam]
        h = spec_hash(fam, specs)
        if A.holdout_opened(fam, h):
            fo["holdout"] = "ALREADY OPENED for this spec; not re-run"
            continue
        p = dict(spec["defaults"])
        if fo.get("mkt_filter", {}).get("adopted"):
            p["mkt_filter"] = True
        res, mh = R.run(fam, p, "holdout", *hold, purpose="stocks_v1_holdout")
        _, mh2 = R.run(fam, p, "holdout", *hold, cost_mult=stress, purpose="stocks_v1_holdout_stress")
        bm = A.benchmarks(F, hold[0], hold[1], R.fee, R.cap, exposure=mh["avg_exposure"])
        bmm = {k: brief(A.metrics(v)) for k, v in bm.items()}
        n_evidence = mh["trades"] if spec["kind"] == "event" else mh["rebalances"]
        gates = {"cagr_gt_0_at_2x_costs": bool(mh2["cagr"] > 0),
                 "beats_exposure_matched_spy": bool(mh["total_return"] >= bmm["SPY at strategy exposure"]["total_return"]),
                 "max_dd_ge_-30%": bool(mh["max_drawdown"] >= -0.30),
                 "enough_evidence": bool(n_evidence >= (30 if spec["kind"] == "event" else 24))}
        secondary = {"val_cagr_gt_0_at_2x": bool(fo["val_stress"]["cagr"] > 0),
                     "dev_pbo_lt_0.5": bool(fo["dev_grid_pbo"] is None or fo["dev_grid_pbo"] < 0.5)}
        verdict = "PAPER CANDIDATE" if all(gates.values()) else "REJECT"
        if verdict == "PAPER CANDIDATE" and not all(secondary.values()):
            verdict = "INVESTIGATE"
        spy_v = A.benchmarks(F, val[0], val[1], R.fee, R.cap)["SPY buy & hold"]
        beats = (mh["cagr"] >= bmm["SPY buy & hold"]["cagr"]) and (fo["val_default"]["cagr"] >= A.metrics(spy_v)["cagr"])
        at = A.after_tax_equity(res)
        fo["holdout_result"] = {
            "params": p, "base": brief(mh), "stress_2x": brief(mh2), "benchmarks": bmm, "gates": gates,
            "secondary": secondary, "verdict": verdict, "return_label": "BEATS SPY" if beats else "LOWER RETURN THAN SPY",
            "after_tax_total_return_24pct": float(at.iloc[-1] / at.iloc[0] - 1),
            "spy_after_tax_15pct_lt": A.buy_hold_after_tax(bm["SPY buy & hold"].equity),
            "regimes": A.by_market_regime(res.equity, F.market_ok),
            "exit_reasons": mh.get("exit_reasons"),
            "top_trades": res.trades.sort_values("pnl", ascending=False).head(5)[["ticker", "entry_date", "exit_date", "ret", "pnl"]]
            .to_dict("records") if len(res.trades) and "ret" in res.trades else []}
        fo["_holdout_res"] = res
        print(fam, "HOLDOUT", verdict, brief(mh)["cagr"], flush=True)

    # 5) full-period view (defaults, frozen filter choice) for bear-market behaviour; informational
    for fam, spec in specs["families"].items():
        p = dict(spec["defaults"])
        if out["families"][fam].get("mkt_filter", {}).get("adopted"):
            p["mkt_filter"] = True
        res, m = R.run(fam, p, "full_info", dev[0], hold[1], purpose="stocks_v1_full_info")
        out["families"][fam]["full_period"] = {"metrics": brief(m), "bear_episodes": A.episode_returns(res.equity, episodes),
                                               "regimes": A.by_market_regime(res.equity, F.market_ok)}
    full_bm = A.benchmarks(F, dev[0], hold[1], R.fee, R.cap)
    out["full_period_benchmarks"] = {k: {"metrics": brief(A.metrics(v)), "bear_episodes": A.episode_returns(v.equity, episodes)}
                                     for k, v in full_bm.items()}

    # 6) statistics with the total trial count (crypto + stocks)
    n_trials, sr_var = A.total_trials(), float(np.var(R.sr_pool)) if len(R.sr_pool) > 1 else 1e-6
    for fam, fo in out["families"].items():
        res = fo.pop("_holdout_res", None)
        if res is not None:
            fo["holdout_result"]["stats"] = A.stat_tests(res, n_trials, sr_var)

    # 7) pre-registered combination, only if dual momentum and a breakout family both pass
    passed = [f for f, fo in out["families"].items() if isinstance(fo.get("holdout_result"), dict)
              and fo["holdout_result"]["verdict"] == "PAPER CANDIDATE"]
    brk = [f for f in passed if f in specs["market_filter_families"]]
    if "dual_mom_v1" in passed and brk:
        best = max(brk, key=lambda f: out["families"][f]["val_default"]["sharpe"])
        a = R.cache[next(k for k in R.cache if k[0] == "dual_mom_v1" and k[2] == hold[0] and k[4] == 1.0)][0].equity
        b = R.cache[next(k for k in R.cache if k[0] == best and k[2] == hold[0] and k[4] == 1.0)][0].equity
        blend = (1 + 0.5 * a.pct_change().fillna(0) + 0.5 * b.pct_change().fillna(0)).cumprod() * R.cap
        out["core_sat_v1"] = {"breakout": best, "note": "daily-return blend approximates a monthly 50/50 rebalance",
                              "metrics": brief(A.metrics(Result(blend, pd.DataFrame(), pd.Series(dtype=float))))}
    else:
        out["core_sat_v1"] = "not evaluated: pre-registered condition (dual_mom_v1 and a breakout family both pass) not met"

    out["n_trials_total"] = n_trials
    D.write_json(OUT, out)
    print("wrote", OUT)


if __name__ == "__main__":
    sys.exit(main())
