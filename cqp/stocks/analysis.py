"""Metrics, benchmarks, taxes, regimes and bear episodes for stock research (STOCKS_PROTOCOL_v1 §5-6).
Statistical tests are reused from cqp.research.stats; annualisation uses 252 trading days."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from cqp.research import stats as S

from .engine import Result, run_weights
from .signals import Features, month_ends

TD = 252
RF: pd.Series | None = None      # daily T-bill return; set by the runner. Sharpe/DSR use returns ABOVE it.


def excess(r: pd.Series) -> pd.Series:
    return r - RF.reindex(r.index).fillna(0.0) if RF is not None else r
ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "research" / "stock_trial_registry.jsonl"
CRYPTO_REGISTRY = ROOT / "research" / "trial_registry.jsonl"


# ---------------- core metrics ----------------
def metrics(res: Result) -> dict:
    m = S.metrics(res.equity, res.trades if len(res.trades) and "r" in res.trades else pd.DataFrame(
        columns=["pnl", "r", "fees", "days"]), res.exposure)
    r = excess(res.equity.pct_change().dropna())
    sd, down = r.std(), r[r < 0].std()
    m["sharpe"] = float(r.mean() / sd * math.sqrt(TD)) if sd > 0 else 0.0
    m["sortino"] = float(r.mean() / down * math.sqrt(TD)) if down and down > 0 else 0.0
    m["rebalances"] = res.rebalances
    t = res.trades
    if len(t) and "r" in t:
        m["same_day_stops"] = int(t["same_day"].sum())
        wins = t.pnl[t.pnl > 0].sort_values(ascending=False)
        tot = t.pnl.sum()
        m["top5_share_of_profit"] = float(wins.head(5).sum() / tot) if tot > 0 else None
        m["best_trade_ret"] = float(t.ret.max())
        m["worst_trade_ret"] = float(t.ret.min())
        m["exit_reasons"] = t.reason.value_counts().to_dict()
    return m


def stat_tests(res: Result, n_trials: int, sr_var: float) -> dict:
    out = {}
    r = excess(res.equity.pct_change().dropna())
    if len(res.trades) and "r" in res.trades and len(res.trades) > 1:
        out["expectancy_r_ci90"] = S.bootstrap_mean_ci(res.trades.r.to_numpy())
        out["mc_drawdown"] = S.monte_carlo_drawdown(res.trades.pnl.to_numpy(), float(res.equity.iloc[0]))
    lo, hi = S.block_bootstrap_sharpe_ci(r)
    k = math.sqrt(TD / S.DAYS)
    out["sharpe_ci90"] = (lo * k, hi * k)
    dsr = S.deflated_sharpe(r, n_trials, sr_var)
    out["deflated_sharpe_prob"] = dsr.get("dsr")
    out["n_trials_for_dsr"] = n_trials
    return out


# ---------------- taxes (illustrative, §6) ----------------
def after_tax_equity(res: Result, st_rate: float = 0.24) -> pd.Series:
    """Realized gains taxed per calendar year at st_rate, with loss carry-forward, paid at year end.
    Approximation: each payment reduces equity proportionally from that date on."""
    eq = res.equity.copy()
    if not len(res.trades):
        return eq
    by_year = res.trades.groupby(pd.to_datetime(res.trades.exit_date).dt.year).pnl.sum()
    carry, factor = 0.0, pd.Series(1.0, index=eq.index)
    for y in sorted(by_year.index):
        gain = by_year[y] + carry
        if gain <= 0:
            carry = gain
            continue
        carry = 0.0
        yr = eq[eq.index.year == y]
        if not len(yr):
            continue
        d, e = yr.index[-1], yr.iloc[-1] * factor.loc[yr.index[-1]]
        tax = gain * st_rate
        factor.loc[eq.index > d] *= max(0.0, 1 - tax / e)
        factor.loc[d] *= max(0.0, 1 - tax / e)
    return eq * factor


def buy_hold_after_tax(eq: pd.Series, lt_rate: float = 0.15) -> float:
    gain = eq.iloc[-1] - eq.iloc[0]
    return float((eq.iloc[-1] - max(gain, 0) * lt_rate) / eq.iloc[0] - 1)


# ---------------- benchmarks (§6) ----------------
def benchmarks(F: Features, start: str, end: str | None, fee: float, capital: float = 10_000.0,
               exposure: float | None = None) -> dict[str, Result]:
    idx = F.c.loc[start:end].index
    d0 = idx[0] - pd.Timedelta(days=1)
    cols = F.c.columns
    one = lambda w: pd.DataFrame([pd.Series(w, index=cols).fillna(0.0)], index=[F.c.index[F.c.index.get_loc(idx[0]) - 1]]) \
        if F.c.index.get_loc(idx[0]) > 0 else pd.DataFrame([pd.Series(w, index=cols).fillna(0.0)], index=[idx[0]])
    out = {"SPY buy & hold": run_weights(F, one({"SPY": 1.0}), start, end, fee, capital),
           "T-bills (cash)": run_weights(F, one({}), start, end, fee, capital)}
    if F.c["QQQ"].loc[start:end].notna().mean() > 0.95:
        out["QQQ buy & hold"] = run_weights(F, one({"QQQ": 1.0}), start, end, fee, capital)
    if F.c["IEF"].loc[start:end].notna().mean() > 0.95:
        me = [d for d in month_ends(F.c.index) if pd.Timestamp(start) - pd.Timedelta(days=40) <= d <= idx[-1]]
        W = pd.DataFrame([pd.Series({"SPY": 0.6, "IEF": 0.4}, index=cols).fillna(0.0)] * len(me), index=me)
        out["60/40 SPY/IEF"] = run_weights(F, W, start, end, fee, capital)
    me = [d for d in month_ends(F.c.index) if d >= idx[0]][:12]
    W = pd.DataFrame([pd.Series({"SPY": (k + 1) / 12}, index=cols).fillna(0.0) for k in range(len(me))], index=me)
    out["DCA into SPY (12 months)"] = run_weights(F, W, start, end, fee, capital)
    if exposure is not None:
        out["SPY at strategy exposure"] = run_weights(F, one({"SPY": float(exposure)}), start, end, fee, capital)
    return out


# ---------------- regimes and bear episodes (§6) ----------------
def bear_episodes(spy: pd.Series, threshold: float = 0.15) -> list[tuple[pd.Timestamp, pd.Timestamp, float]]:
    """Mechanical: from a running peak to the lowest close before a new peak, if the fall is >= threshold."""
    spy = spy.dropna()
    out, peak_d, peak = [], spy.index[0], spy.iloc[0]
    trough_d, trough = peak_d, peak
    for d, v in spy.items():
        if v >= peak:
            if (peak - trough) / peak >= threshold:
                out.append((peak_d, trough_d, trough / peak - 1))
            peak_d, peak, trough_d, trough = d, v, d, v
        elif v < trough:
            trough_d, trough = d, v
    if (peak - trough) / peak >= threshold:
        out.append((peak_d, trough_d, trough / peak - 1))
    return out


def episode_returns(eq: pd.Series, episodes) -> list[dict]:
    rows = []
    for a, b, spy_dd in episodes:
        e = eq.loc[a:b]
        if len(e) < 5:
            continue
        rows.append({"from": str(a.date()), "to": str(b.date()), "spy": round(spy_dd, 4),
                     "strategy": round(float(e.iloc[-1] / e.iloc[0] - 1), 4),
                     "strategy_worst": round(float((e / e.cummax() - 1).min()), 4)})
    return rows


def by_market_regime(eq: pd.Series, market_ok: pd.Series) -> dict:
    r = eq.pct_change().dropna()
    lab = market_ok.reindex(r.index).map({True: "SPY above 200d", False: "SPY below 200d"})
    out = {}
    for k, g in r.groupby(lab):
        out[k] = {"days": int(len(g)), "ann_return": float((1 + g).prod() ** (TD / max(len(g), 1)) - 1)}
    return out


# ---------------- registry (append-only, §0) ----------------
def registry_entries(path: Path = REGISTRY) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def total_trials() -> int:
    return len(registry_entries(REGISTRY)) + len(registry_entries(CRYPTO_REGISTRY))


def holdout_opened(family: str, spec_hash: str) -> bool:
    return any(e["family"] == family and e["split"] == "holdout" and e["spec_hash"] == spec_hash
               for e in registry_entries())


def record(family, spec_hash, commit, split, params, cost_mult, summary, purpose) -> None:
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    e = {"id": len(registry_entries()) + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "family": family, "spec_hash": spec_hash, "commit": commit, "split": split, "params": params,
         "cost_mult": cost_mult, "purpose": purpose,
         "summary": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in summary.items()
                     if not isinstance(v, (dict, list))}}
    with REGISTRY.open("a") as f:
        f.write(json.dumps(e, default=str) + "\n")
