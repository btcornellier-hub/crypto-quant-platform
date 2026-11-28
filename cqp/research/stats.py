"""Validation statistics. References:
- Deflated Sharpe Ratio: Bailey & Lopez de Prado (2014), "The Deflated Sharpe Ratio".
- Probability of Backtest Overfitting via CSCV: Bailey, Borwein, Lopez de Prado & Zhu (2017).
- Sharpe standard error under non-normal returns: Mertens (2002) / Lo (2002)."""
from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
from scipy.stats import norm

DAYS = 365


def metrics(equity: pd.Series, trades: pd.DataFrame, exposure: pd.Series | None = None) -> dict:
    eq = equity.dropna()
    r = eq.pct_change().dropna()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    total = eq.iloc[-1] / eq.iloc[0] - 1
    dd = (eq / eq.cummax() - 1).min()
    sd = r.std()
    down = r[r < 0].std()
    out = {
        "start": str(eq.index[0].date()), "end": str(eq.index[-1].date()),
        "total_return": total, "cagr": (1 + total) ** (1 / years) - 1 if total > -1 else -1.0,
        "max_drawdown": dd, "sharpe": (r.mean() / sd * math.sqrt(DAYS)) if sd > 0 else 0.0,
        "sortino": (r.mean() / down * math.sqrt(DAYS)) if down and down > 0 else 0.0,
        "days": len(eq), "avg_exposure": float(exposure.mean()) if exposure is not None and len(exposure) else None,
        "trades": int(len(trades)),
    }
    if len(trades):
        w, l_ = trades[trades.pnl > 0], trades[trades.pnl <= 0]
        out.update({
            "win_rate": len(w) / len(trades),
            "avg_win": w.pnl.mean() if len(w) else 0.0, "avg_loss": l_.pnl.mean() if len(l_) else 0.0,
            "profit_factor": (w.pnl.sum() / -l_.pnl.sum()) if len(l_) and l_.pnl.sum() < 0 else float("inf"),
            "expectancy_usd": trades.pnl.mean(), "expectancy_r": trades.r.mean(),
            "fees_usd": trades.fees.sum(), "avg_days_held": trades.days.mean(),
        })
    else:
        out.update({"win_rate": None, "profit_factor": None, "expectancy_usd": None, "expectancy_r": None,
                    "fees_usd": 0.0})
    return out


def bootstrap_mean_ci(x: np.ndarray, n: int = 5000, level: float = 0.90, seed: int = 7) -> tuple[float, float]:
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    a = (1 - level) / 2
    return float(np.quantile(means, a)), float(np.quantile(means, 1 - a))


def block_bootstrap_sharpe_ci(returns: pd.Series, block: int = 20, n: int = 2000, level: float = 0.90,
                              seed: int = 7) -> tuple[float, float]:
    r = returns.dropna().to_numpy()
    if len(r) < block * 3:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    nb = math.ceil(len(r) / block)
    out = []
    for _ in range(n):
        starts = rng.integers(0, len(r) - block, nb)
        s = np.concatenate([r[i:i + block] for i in starts])[:len(r)]
        out.append(s.mean() / s.std() * math.sqrt(DAYS) if s.std() > 0 else 0.0)
    a = (1 - level) / 2
    return float(np.quantile(out, a)), float(np.quantile(out, 1 - a))


def deflated_sharpe(returns: pd.Series, n_trials: int, sr_trials_var: float) -> dict:
    """Probability that the true (per-period) Sharpe exceeds the expected maximum Sharpe of n_trials
    unskilled strategies. sr_trials_var: variance of per-period Sharpe ratios across trials."""
    r = returns.dropna().to_numpy()
    T = len(r)
    if T < 30 or r.std() == 0:
        return {"dsr": float("nan"), "sr": 0.0, "sr0": float("nan")}
    sr = r.mean() / r.std()
    skew = float(pd.Series(r).skew())
    kurt = float(pd.Series(r).kurt()) + 3
    emc = 0.5772156649
    n = max(int(n_trials), 2)
    sr0 = math.sqrt(max(sr_trials_var, 1e-12)) * ((1 - emc) * norm.ppf(1 - 1 / n) + emc * norm.ppf(1 - 1 / (n * math.e)))
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    z = (sr - sr0) * math.sqrt(T - 1) / denom
    return {"dsr": float(norm.cdf(z)), "sr_annual": sr * math.sqrt(DAYS), "sr0_annual": sr0 * math.sqrt(DAYS)}


def pbo_cscv(perf: pd.DataFrame, s: int = 8) -> float:
    """perf: daily returns, columns = configurations. Fraction of combinatorial splits in which the
    in-sample best configuration ranks below the median out of sample."""
    perf = perf.dropna(how="all").fillna(0.0)
    if perf.shape[1] < 2 or len(perf) < s * 10:
        return float("nan")
    chunks = np.array_split(np.arange(len(perf)), s)
    logits = []
    for is_idx in itertools.combinations(range(s), s // 2):
        oos_idx = [i for i in range(s) if i not in is_idx]
        is_rows = np.concatenate([chunks[i] for i in is_idx])
        oos_rows = np.concatenate([chunks[i] for i in oos_idx])
        sr_is = perf.iloc[is_rows].mean() / perf.iloc[is_rows].std().replace(0, np.nan)
        sr_oos = perf.iloc[oos_rows].mean() / perf.iloc[oos_rows].std().replace(0, np.nan)
        best = sr_is.idxmax()
        rank = (sr_oos.rank(pct=True))[best]
        rank = min(max(rank, 1e-6), 1 - 1e-6)
        logits.append(math.log(rank / (1 - rank)))
    return float(np.mean(np.array(logits) <= 0))


def monte_carlo_drawdown(trade_pnls: np.ndarray, capital: float, n: int = 2000, seed: int = 7) -> dict:
    """Reshuffle trade order: distribution of max drawdown if the same trades came in a different order."""
    x = np.asarray(trade_pnls, dtype=float)
    if len(x) < 5:
        return {"p50": float("nan"), "p95": float("nan")}
    rng = np.random.default_rng(seed)
    dds = []
    for _ in range(n):
        eq = capital + np.cumsum(rng.permutation(x))
        peak = np.maximum.accumulate(np.concatenate([[capital], eq]))[1:]
        dds.append(float((eq / peak - 1).min()))
    return {"p50": float(np.median(dds)), "p95": float(np.quantile(dds, 0.05))}


def by_regime(equity: pd.Series, regime: pd.Series) -> dict:
    r = equity.pct_change().dropna()
    lab = regime.reindex(r.index).ffill()
    out = {}
    for k, g in r.groupby(lab):
        out[k] = {"days": int(len(g)), "ann_return": float((1 + g).prod() ** (365 / max(len(g), 1)) - 1)}
    return out
