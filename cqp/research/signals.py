"""Data loading, indicators and the six pre-registered signal families (strategies/specs.json).
Every signal on day t uses only data up to and including day t's close."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from cqp.indicators import atr, rsi, volume_breakout_signals
from cqp.market.regime import classify_series

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "user_data" / "data" / "kraken"
UNIVERSE = json.loads((ROOT / "config" / "universe.json").read_text())
KRAKEN_VOLUME_FACTOR = 0.1     # proxy data is Binance volume; Kraken trades roughly an order of magnitude less
MIN_HISTORY_DAYS = 120
MIN_MEDIAN_DOLLAR_VOLUME = 1_000_000


def load_frames() -> dict[str, pd.DataFrame]:
    frames = {}
    for p in UNIVERSE["pairs"]:
        f = DATA / f"{p['pair'].replace('/', '_')}-1d.feather"
        df = pd.read_feather(f).set_index("date").sort_index()
        df.index = df.index.tz_convert("UTC").normalize()
        df["group"] = p["group"]
        frames[p["pair"]] = df
    return frames


def add_features(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    btc = frames["BTC/USD"]
    btc_regime = pd.Series([r.label for r in classify_series(btc["close"].tolist())], index=btc.index)
    out = {}
    for pair, df in frames.items():
        df = df.copy()
        df["atr20"] = atr(df, 20)
        df["ret1"] = df["close"].pct_change()
        df["vol30"] = df["ret1"].rolling(30).std()
        df["dollar_vol"] = df["close"] * df["volume"] * KRAKEN_VOLUME_FACTOR
        df["med_dollar_vol30"] = df["dollar_vol"].rolling(30).median()
        df["eligible"] = (np.arange(len(df)) >= MIN_HISTORY_DAYS) & (df["med_dollar_vol30"] >= MIN_MEDIAN_DOLLAR_VOLUME)
        df["regime"] = [r.label for r in classify_series(df["close"].tolist())]
        df["btc_regime"] = btc_regime.reindex(df.index).ffill().fillna("UNKNOWN")
        df["ret20"] = df["close"].pct_change(20)
        out[pair] = df
    return out


# ---------- families: each returns (entry, exit, stop_frac, max_hold) per pair ----------
def _breakout(df, N, M, ema, atr_mult, btc_filter):
    hh = df["high"].rolling(N).max().shift(1)
    ll = df["low"].rolling(M).min().shift(1)
    e = df["close"].ewm(span=ema, adjust=False).mean()
    entry = (df["close"] > hh) & (df["close"] > e)
    if btc_filter:
        entry &= df["btc_regime"] != "BEAR"
    return entry, df["close"] < ll, atr_mult * df["atr20"] / df["close"], None


def trend_breakout_v3(frames, p):
    return {k: _breakout(df, p["N"], p["M"], p["ema"], p["atr_mult"], p["btc_filter"]) for k, df in frames.items()}


regime_filter_test = trend_breakout_v3


def rs_rotation_v1(frames, p):
    L, k = p["L"], p["k"]
    rets = pd.DataFrame({pair: df["close"].pct_change(L) for pair, df in frames.items()})
    elig = pd.DataFrame({pair: df["eligible"] for pair, df in frames.items()}).fillna(False)
    ranks = rets.where(elig).rank(axis=1, ascending=False)
    out = {}
    for pair, df in frames.items():
        monday = pd.Series(df.index.dayofweek == 0, index=df.index)
        r, rk = rets[pair].reindex(df.index), ranks[pair].reindex(df.index)
        bear = df["btc_regime"] == "BEAR"
        entry = monday & (rk <= k) & (r > 0) & ~bear
        exit_ = monday & ((rk > k + 2) | rk.isna() | (r <= 0) | bear)
        out[pair] = (entry, exit_, p["atr_mult"] * df["atr20"] / df["close"], None)
    return out


def squeeze_breakout_v1(frames, p):
    out = {}
    for pair, df in frames.items():
        sma = df["close"].rolling(20).mean()
        sd = df["close"].rolling(20).std()
        upper = sma + 2 * sd
        bw = (4 * sd) / sma
        thresh = bw.rolling(180).quantile(p["pctl"] / 100)
        recent_min = bw.rolling(5).min()
        entry = (recent_min <= thresh) & (df["close"] > upper)
        out[pair] = (entry, df["close"] < sma, p["atr_mult"] * df["atr20"] / df["close"], 20)
    return out


def volume_breakout_v1(frames, p):
    out = {}
    for pair, df in frames.items():
        s = volume_breakout_signals(df, p["N"], p["vol_mult"])
        out[pair] = (s["vb_entry"], s["vb_exit"], s["vb_stop_frac"], 15)
    return out


def range_reversion_v1(frames, p):
    out = {}
    for pair, df in frames.items():
        entry = (df["regime"] == "SIDEWAYS") & (rsi(df["close"], 2) < p["rsi_thr"])
        exit_ = df["close"] > df["close"].rolling(5).mean()
        out[pair] = (entry, exit_, 2.0 * df["atr20"] / df["close"], p["max_hold"])
    return out


# ---------- short families (PROTOCOL_v6): 5th tuple element -1 marks a short ----------
def volume_breakdown_short_v1(frames, p):
    out = {}
    for pair, df in frames.items():
        ll = df["low"].rolling(p["N"]).min().shift(1)
        hh10 = df["high"].rolling(10).max().shift(1)
        vavg = df["volume"].rolling(20).mean().shift(1)
        rng = (df["high"] - df["low"]).replace(0, np.nan)
        weak = (df["high"] - df["close"]) / rng >= 0.75
        entry = (df["close"] < ll) & (df["volume"] > p["vol_mult"] * vavg) & weak
        out[pair] = (entry, df["close"] > hh10, 2.0 * df["atr20"] / df["close"], 15, -1)
    return out


def trend_breakdown_short_v1(frames, p):
    out = {}
    for pair, df in frames.items():
        ll = df["low"].rolling(p["N"]).min().shift(1)
        hh = df["high"].rolling(p["M"]).max().shift(1)
        e = df["close"].ewm(span=p["ema"], adjust=False).mean()
        entry = (df["close"] < ll) & (df["close"] < e) & (df["btc_regime"] != "BULL")
        out[pair] = (entry, df["close"] > hh, p["atr_mult"] * df["atr20"] / df["close"], None, -1)
    return out


FAMILIES = {
    "trend_breakout_v3": trend_breakout_v3,
    "regime_filter_test": regime_filter_test,
    "rs_rotation_v1": rs_rotation_v1,
    "squeeze_breakout_v1": squeeze_breakout_v1,
    "volume_breakout_v1": volume_breakout_v1,
    "range_reversion_v1": range_reversion_v1,
    "volume_breakdown_short_v1": volume_breakdown_short_v1,
    "trend_breakdown_short_v1": trend_breakdown_short_v1,
}
