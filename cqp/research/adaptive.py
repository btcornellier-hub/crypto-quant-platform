"""Walk-forward selector (PROTOCOL_v9): monthly pick of the candidate with the best trailing-365d Sharpe."""
from __future__ import annotations

import numpy as np
import pandas as pd


def walk_forward(curves: dict[str, pd.Series], start: str, lookback_days: int = 365, switch_cost: float = 0.01):
    """curves: {name: daily equity}. CASH is implicit. Returns (equity series, picks list)."""
    rets = pd.DataFrame({k: v.pct_change() for k, v in curves.items()}).fillna(0.0)
    rets["CASH"] = 0.0
    tz = rets.index.tz
    months = pd.date_range(pd.Timestamp(start).tz_localize(tz) if tz else pd.Timestamp(start), rets.index[-1], freq="MS")
    eq, cur, picks, val = [], None, [], 1000.0
    for i, m in enumerate(months):
        end = months[i + 1] if i + 1 < len(months) else rets.index[-1] + pd.Timedelta(days=1)
        hist = rets.loc[(rets.index < m) & (rets.index >= m - pd.Timedelta(days=lookback_days))]
        sd = hist.std().replace(0, np.nan)
        sharpe = (hist.mean() / sd * np.sqrt(365)).drop("CASH").dropna()
        pick = sharpe.idxmax() if len(sharpe) and sharpe.max() > 0 else "CASH"
        if cur is not None and pick != cur:
            val *= 1 - switch_cost
        cur = pick
        picks.append((m.date().isoformat(), pick, round(float(sharpe.max()), 2) if len(sharpe) else None))
        for d, r in rets.loc[(rets.index >= m) & (rets.index < end), pick].items():
            val *= 1 + r
            eq.append((d, val))
    return pd.Series(dict(eq)), picks
