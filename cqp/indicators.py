"""Shared indicator formulas used by BOTH the research engine and the Freqtrade strategies, so a
backtest and a live bot compute identical values. pandas/numpy only; no side effects on import."""
from __future__ import annotations

import numpy as np
import pandas as pd


def atr(df: pd.DataFrame, n: int = 20) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def rsi(close: pd.Series, n: int) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def volume_breakout_signals(df: pd.DataFrame, N: int = 20, vol_mult: float = 2.0) -> pd.DataFrame:
    """volume_breakout_v1 (strategies/specs.json): entry, exit and stop fraction for each day."""
    hh = df["high"].rolling(N).max().shift(1)
    ll = df["low"].rolling(10).min().shift(1)
    vavg = df["volume"].rolling(20).mean().shift(1)
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    strong = (df["close"] - df["low"]) / rng >= 0.75
    out = pd.DataFrame(index=df.index)
    out["vb_entry"] = (df["close"] > hh) & (df["volume"] > vol_mult * vavg) & strong
    out["vb_exit"] = df["close"] < ll
    out["vb_stop_frac"] = 2.0 * atr(df, 20) / df["close"]
    return out


def trend_breakout_signals(df: pd.DataFrame, btc_bear: pd.Series, N: int = 20, M: int = 10, ema: int = 100,
                           atr_mult: float = 2.5) -> pd.DataFrame:
    """trend_breakout_v3 (strategies/specs.json defaults), identical to cqp.research.signals._breakout.
    Entry: close > prior N-day high AND close > EMA(ema) AND BTC regime is not BEAR (btc_bear aligned to df).
    Exit: close < prior M-day low. Stop: atr_mult x ATR(20) below entry. All rolling windows use prior candles."""
    hh = df["high"].rolling(N).max().shift(1)
    ll = df["low"].rolling(M).min().shift(1)
    e = df["close"].ewm(span=ema, adjust=False).mean()
    entry = (df["close"] > hh) & (df["close"] > e) & ~(btc_bear.astype(float).fillna(1.0) > 0)
    return pd.DataFrame({"tb_entry": entry, "tb_exit": df["close"] < ll,
                         "tb_stop_frac": atr_mult * atr(df, 20) / df["close"]}, index=df.index)
