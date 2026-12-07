"""Covered calls on SPY (strategies/STOCKS_OPTIONS_PROTOCOL_v1.md). MODELED option prices:
Black-Scholes with IV = VIX x (1 - 4 x OTM) x iv_mult, marked daily. Runs are logged in the stock registry.
  PYTHONPATH=. .venv/bin/python -m cqp.stocks.covered_calls"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import analysis as A
from . import data as D
from .engine import Result
from .run import brief, commit
from .signals import month_ends

PROTOCOL = D.ROOT / "strategies" / "STOCKS_OPTIONS_PROTOCOL_v1.md"
OUT = D.ROOT / "research" / "results" / "stocks_covered_calls_v1.json"
VARIANTS = {"A_atm_monthly": (0.0, False), "B_2pct_otm_monthly": (0.02, False),
            "C_5pct_otm_monthly": (0.05, False), "D_2pct_otm_only_below_200d": (0.02, True)}
OPT_COST, SPY_FEE = 0.01, 0.0005


def bs_call(S, K, T, r, s):
    if T <= 1e-9 or s <= 0:
        return max(S - K, 0.0)
    d1 = (math.log(S / K) + (r + s * s / 2) * T) / (s * math.sqrt(T))
    return S * norm.cdf(d1) - K * math.exp(-r * T) * norm.cdf(d1 - s * math.sqrt(T))


def simulate(spy: pd.DataFrame, vix: pd.Series, rf_annual: pd.Series, start: str, end: str, otm: float,
             only_below_200d: bool, cost_mult: float = 1.0, iv_mult: float = 1.0, capital: float = 10_000.0) -> Result:
    adj, raw = spy["close"], spy["raw_close"]
    sma200 = adj.rolling(200).mean()
    idx = adj.loc[start:end].index
    me = set(month_ends(adj.index))
    q = capital * (1 - SPY_FEE * cost_mult) / adj.loc[idx[0]]       # SPY units (adjusted)
    short = None                                                    # (contracts in raw shares, strike, expiry date)
    eq, expo, cashflows = [], [], []
    month_list = sorted(d for d in me if idx[0] <= d <= idx[-1])
    nxt = {d: (month_list[k + 1] if k + 1 < len(month_list) else None) for k, d in enumerate(month_list)}
    for d in idx:
        S, A_, r = raw.loc[d], adj.loc[d], float(rf_annual.loc[d])
        iv = float(vix.loc[d]) / 100 * max(1 - 4 * otm, 0.6) * iv_mult
        if d in me:
            if short is not None:                                   # settle the expiring call at intrinsic value
                c, K, _ = short
                pay = c * max(S - K, 0.0)
                q -= pay / A_ * (1 + SPY_FEE * cost_mult) if pay > 0 else 0.0
                cashflows.append((d, -pay))
                short = None
            exp = nxt.get(d)
            if exp is not None and (not only_below_200d or (not math.isnan(sma200.loc[d]) and A_ < sma200.loc[d])):
                c = q * A_ / S                                     # cover the whole holding
                K = S * (1 + otm)
                T = max(np.busday_count(d.date(), exp.date()), 1) / 252
                prem = c * bs_call(S, K, T, r, iv) * (1 - OPT_COST * cost_mult)
                q += prem / A_ * (1 - SPY_FEE * cost_mult)
                cashflows.append((d, prem))
                short = (c, K, exp)
        liab = 0.0
        if short is not None:
            c, K, exp = short
            T = max(np.busday_count(d.date(), exp.date()), 0) / 252
            liab = c * bs_call(S, K, T, r, iv) * (1 + OPT_COST * cost_mult)   # cost to buy back now
        e = q * A_ - liab
        eq.append((d, e))
        expo.append((d, 1.0))
    res = Result(pd.Series(dict(eq)), pd.DataFrame(), pd.Series(dict(expo)))
    cf = pd.Series(dict(cashflows)) if cashflows else pd.Series(dtype=float)
    res.events.append(("net_option_income_usd", float(cf.sum()) if len(cf) else 0.0))
    res.events.append(("months_with_call_sold", int((cf > 0).sum()) if len(cf) else 0))
    return res


def main():
    spy = D.load_cached("SPY")
    vix = D.load_cached("^VIX")["close"].reindex(spy.index).ffill()
    irx = D.load_cached("^IRX")["close"].reindex(spy.index).ffill().fillna(0) / 100
    cal = spy.index[spy.index < pd.Timestamp.now(tz="America/New_York").normalize().tz_localize(None)]
    spy = spy.loc[cal]
    rf_daily = (irx / 252).clip(lower=0)
    A.RF = rf_daily
    last = str(cal[-1].date())
    periods = {"full": ("2000-01-03", last), "holdout": ("2023-01-01", last)}
    sh = hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()[:16]
    cm = commit()
    episodes = A.bear_episodes(spy["close"])
    sma_ok = (spy["close"] > spy["close"].rolling(200).mean())
    out = {"pricing": "MODELED: Black-Scholes, IV = VIX x skew; not validated against real option prices",
           "data_last": last, "bear_episodes": [{"from": str(a.date()), "to": str(b.date()), "spy": round(x, 4)} for a, b, x in episodes],
           "periods": {}}

    def spy_bh(s, e):
        px = spy["close"].loc[s:e]
        return Result(10_000 * (1 - SPY_FEE) * px / px.iloc[0], pd.DataFrame(), pd.Series(1.0, index=px.index))

    for pname, (s, e) in periods.items():
        po = {"SPY buy & hold": {"metrics": brief(A.metrics(spy_bh(s, e))),
                                 "bear_episodes": A.episode_returns(spy_bh(s, e).equity, episodes)}}
        for v, (otm, cond) in VARIANTS.items():
            res = simulate(spy, vix, irx, s, e, otm, cond)
            m = A.metrics(res)
            A.record("cc_spy_v1", sh, cm, pname, {"variant": v, "otm": otm, "only_below_200d": cond}, 1.0,
                     {k: m.get(k) for k in ("total_return", "cagr", "max_drawdown", "sharpe", "sortino")}, "options_v1")
            stress = A.metrics(simulate(spy, vix, irx, s, e, otm, cond, cost_mult=3.0))
            sens = {f"iv_x{k}": round(A.metrics(simulate(spy, vix, irx, s, e, otm, cond, iv_mult=k))["cagr"], 4)
                    for k in (0.9, 1.1)}
            po[v] = {"metrics": brief(m), "cagr_3x_costs": round(stress["cagr"], 4), "cagr_iv_sensitivity": sens,
                     "net_option_income_usd": round(res.events[0][1], 0), "months_with_call_sold": res.events[1][1],
                     "bear_episodes": A.episode_returns(res.equity, episodes),
                     "regimes": A.by_market_regime(res.equity, sma_ok)}
            print(pname, v, brief(m)["cagr"], brief(m)["max_drawdown"], brief(m)["sharpe"], flush=True)
        out["periods"][pname] = po
    full, hold = out["periods"]["full"], out["periods"]["holdout"]
    verdicts = {}
    for v in VARIANTS:
        n_eps = len(full[v]["bear_episodes"])
        better = sum(1 for a, b in zip(full[v]["bear_episodes"], full["SPY buy & hold"]["bear_episodes"]) if a["strategy"] > b["strategy"])
        sharpe_ok = (full[v]["metrics"]["sharpe"] > full["SPY buy & hold"]["metrics"]["sharpe"] and
                     hold[v]["metrics"]["sharpe"] > hold["SPY buy & hold"]["metrics"]["sharpe"])
        verdicts[v] = {"beats_spy_sharpe_both_periods": bool(sharpe_ok), "bear_episodes_lost_less": f"{better}/{n_eps}",
                       "verdict": "PAPER CANDIDATE" if sharpe_ok and better >= 4 else "REJECT",
                       "return_label": "BEATS SPY" if (full[v]["metrics"]["cagr"] >= full["SPY buy & hold"]["metrics"]["cagr"] and
                                                     hold[v]["metrics"]["cagr"] >= hold["SPY buy & hold"]["metrics"]["cagr"]) else "LOWER RETURN THAN SPY"}
    out["verdicts"] = verdicts
    D.write_json(OUT, out)
    print(json.dumps(verdicts, indent=1))


if __name__ == "__main__":
    main()
