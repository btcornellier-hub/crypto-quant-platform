"""Features and the eight pre-registered stock families (strategies/stocks_specs.json, STOCKS_PROTOCOL_v1 §4).
Every value on day t uses only data up to and including day t's close; orders fill at a LATER open."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import TBILL, Panel

MIN_PRICE = 5.0
MIN_DOLLAR_VOL = 20e6
MIN_HISTORY = 250
TD_MONTH, TD_YEAR = 21, 252


@dataclass
class EventSignals:
    entry: np.ndarray            # (T, N) bool, decided at close t
    exit: np.ndarray             # (T, N) bool, decided at close t
    stop_frac: np.ndarray        # (T, N) initial stop distance below the fill, as a fraction
    score: np.ndarray            # (T, N) ranking when there are more candidates than slots
    max_hold: int | None = None  # trading days
    trail: float | None = None   # trailing stop: fraction below the highest close since entry
    stop_level: np.ndarray | None = None   # optional absolute stop price (e.g. gap-day low)
    stop_cap: float | None = None          # with stop_level: stop never further than this below the fill


@dataclass
class Features:
    o: pd.DataFrame
    h: pd.DataFrame
    l: pd.DataFrame
    c: pd.DataFrame
    v: pd.DataFrame
    atr20: pd.DataFrame
    eligible: pd.DataFrame
    stock_cols: np.ndarray       # (N,) bool: S&P member tickers (not ETFs / index series)
    spy_close: pd.Series
    market_ok: pd.Series         # SPY close > SPY SMA200
    rf_daily: pd.Series          # T-bill return per trading day


def atr(h: pd.DataFrame, l: pd.DataFrame, c: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    pc = c.shift(1)
    tr = np.maximum(h - l, np.maximum((h - pc).abs(), (l - pc).abs()))
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def rsi(c: pd.DataFrame, n: int) -> pd.DataFrame:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def features(p: Panel, stock_tickers: set[str]) -> Features:
    o, h, l, c, v = (p.df(k) for k in ("open", "high", "low", "close", "volume"))
    raw = p.df("raw_close")
    dv = (raw * v).rolling(20, min_periods=15).median()
    hist = c.notna().cumsum()
    elig = (raw >= MIN_PRICE) & (dv >= MIN_DOLLAR_VOL) & (hist >= MIN_HISTORY) & pd.DataFrame(
        p.member, index=p.dates, columns=p.tickers)
    stock_cols = np.array([t in stock_tickers for t in p.tickers])
    spy = c["SPY"]
    if TBILL in c.columns:
        rf = (c[TBILL].ffill().fillna(0.0) / 100 / TD_YEAR).clip(lower=0)
    else:
        rf = pd.Series(0.0, index=p.dates)
    return Features(o, h, l, c, v, atr(h, l, c), elig.fillna(False), stock_cols, spy,
                    (spy > spy.rolling(200).mean()).fillna(False), rf)


def _top_of_range(F: Features, q: float) -> pd.DataFrame:
    rng = (F.h - F.l).replace(0, np.nan)
    return (F.c - F.l) / rng >= q


def _finish(F: Features, entry: pd.DataFrame, exit_: pd.DataFrame, stop_frac, mkt_filter: bool,
            stocks_only: bool = True, **kw) -> EventSignals:
    entry = entry.fillna(False) & F.eligible
    if stocks_only:
        entry &= pd.DataFrame(np.broadcast_to(F.stock_cols, entry.shape), index=entry.index, columns=entry.columns)
    if mkt_filter:
        entry = entry.mul(F.market_ok, axis=0).astype(bool)
    vr = (F.v / F.v.rolling(50).mean().shift(1)).fillna(0)
    score = F.c.pct_change(20).fillna(0) + 1e-4 * vr.clip(upper=100)
    sf = stop_frac if isinstance(stop_frac, pd.DataFrame) else pd.DataFrame(stop_frac, index=F.c.index, columns=F.c.columns)
    return EventSignals(entry.to_numpy(bool), exit_.fillna(False).to_numpy(bool), sf.to_numpy(float),
                        score.to_numpy(float), **kw)


# ---------------- 1. svb_v1: crypto volume breakout, unchanged rules ----------------
def svb_v1(F: Features, p: dict) -> EventSignals:
    N, vm = p["N"], p["vol_mult"]
    hh = F.h.rolling(N).max().shift(1)
    ll = F.l.rolling(10).min().shift(1)
    vavg = F.v.rolling(20).mean().shift(1)
    entry = (F.c > hh) & (F.v > vm * vavg) & _top_of_range(F, 0.75)
    return _finish(F, entry, F.c < ll, 2.0 * F.atr20 / F.c, p.get("mkt_filter", False), max_hold=15)


# ---------------- 2. vbo_trail_v1: volume breakout, trailing stop, let winners run ----------------
def vbo_trail_v1(F: Features, p: dict) -> EventSignals:
    hh = F.h.rolling(50).max().shift(1)
    vavg = F.v.rolling(50).mean().shift(1)
    entry = (F.c > hh) & (F.v >= p["vol_mult"] * vavg) & _top_of_range(F, 0.75) & (F.c > F.c.rolling(50).mean())
    no_exit = pd.DataFrame(False, index=F.c.index, columns=F.c.columns)
    return _finish(F, entry, no_exit, p["init_stop"], p.get("mkt_filter", False), trail=p["trail"])


# ---------------- 3. leader_bo_v1: trend-template leaders breaking out ----------------
def leader_bo_v1(F: Features, p: dict) -> EventSignals:
    c = F.c
    s50, s150, s200 = (c.rolling(n).mean() for n in (50, 150, 200))
    hi52, lo52 = F.h.rolling(TD_YEAR).max(), F.l.rolling(TD_YEAR).min()
    r12 = c.pct_change(TD_YEAR)
    rs = r12.where(F.eligible & F.stock_cols).rank(axis=1, pct=True)
    stage2 = ((c > s50) & (s50 > s150) & (s150 > s200) & (s200 > s200.shift(20)) &
              (c >= 0.75 * hi52) & (c >= 1.3 * lo52) & (rs >= 0.70))
    hh = F.h.rolling(20).max().shift(1)
    vavg = F.v.rolling(50).mean().shift(1)
    entry = stage2 & (c > hh) & (F.v >= 1.5 * vavg)
    return _finish(F, entry, c < s50, p["init_stop"], p.get("mkt_filter", False), trail=p["trail"])


# ---------------- 4. gap_go_v1: news/earnings gap continuation ----------------
def gap_go_v1(F: Features, p: dict) -> EventSignals:
    pc = F.c.shift(1)
    vavg = F.v.rolling(50).mean().shift(1)
    entry = (F.o >= (1 + p["gap"]) * pc) & (F.v >= p["vol_mult"] * vavg) & (F.c >= F.o) & _top_of_range(F, 0.70)
    no_exit = pd.DataFrame(False, index=F.c.index, columns=F.c.columns)
    sig = _finish(F, entry, no_exit, 0.12, p.get("mkt_filter", False), trail=p["trail"], max_hold=60,
                  stop_level=F.l.to_numpy(float), stop_cap=0.12)
    return sig


# ---------------- 7/8. index RSI(2) dip-buying (SPY, QQQ only) ----------------
def _idx_rsi2(F: Features, thr: float, above: bool) -> EventSignals:
    c = F.c
    r2 = rsi(c, 2)
    s200 = c.rolling(200).mean()
    trend = (c > s200) if above else (c < s200)
    entry = (r2 < thr) & trend
    cols = [t for t in c.columns if t not in ("SPY", "QQQ")]
    entry[cols] = False
    exit_ = c > c.rolling(5).mean()
    return _finish(F, entry, exit_, 2.0 * F.atr20 / c, False, stocks_only=False, max_hold=10)


def idx_rsi2_v1(F: Features, p: dict) -> EventSignals:
    return _idx_rsi2(F, p["thr"], True)


def idx_rsi2_bear_v1(F: Features, p: dict) -> EventSignals:
    return _idx_rsi2(F, p["thr"], False)


# ---------------- 5/6. allocation families: target weights at month-end closes ----------------
def month_ends(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(idx, index=idx)
    return pd.DatetimeIndex(s.groupby([idx.year, idx.month]).max().values)


def xs_mom_v1(F: Features, p: dict) -> pd.DataFrame:
    c = F.c
    mom = c.shift(TD_MONTH) / c.shift(TD_YEAR) - 1
    me = month_ends(c.index)
    W = pd.DataFrame(np.nan, index=me, columns=c.columns)
    for d in me:
        row = pd.Series(0.0, index=c.columns)
        if bool(F.market_ok.loc[d]):
            m = mom.loc[d].where(F.eligible.loc[d] & F.stock_cols).dropna()
            top = m.sort_values(ascending=False).index[:p["k"]]
            if len(top):
                row[top] = 1.0 / len(top)
        W.loc[d] = row
    return W


def tbill_index(F: Features) -> pd.Series:
    return (1 + F.rf_daily).cumprod()


def dual_mom_v1(F: Features, p: dict) -> pd.DataFrame:
    c, L = F.c, p["lookback"] * TD_MONTH
    tb = tbill_index(F)
    me = month_ends(c.index)
    W = pd.DataFrame(np.nan, index=me, columns=c.columns)
    for d in me:
        i = c.index.get_loc(d)
        if i < L:
            continue
        row = pd.Series(0.0, index=c.columns)
        r = lambda t: c[t].iloc[i] / c[t].iloc[i - L] - 1
        rtb = tb.iloc[i] / tb.iloc[i - L] - 1
        spy = r("SPY")
        efa = r("EFA") if not np.isnan(c["EFA"].iloc[i - L]) else -np.inf
        if spy > rtb:
            row["SPY" if spy >= efa else "EFA"] = 1.0
        elif not np.isnan(c["IEF"].iloc[i]) and not np.isnan(c["IEF"].iloc[i - L]):
            row["IEF"] = 1.0
        W.loc[d] = row
    return W.dropna(how="all")


EVENT_FAMILIES = {"svb_v1": svb_v1, "vbo_trail_v1": vbo_trail_v1, "leader_bo_v1": leader_bo_v1,
                  "gap_go_v1": gap_go_v1, "idx_rsi2_v1": idx_rsi2_v1, "idx_rsi2_bear_v1": idx_rsi2_bear_v1}
ALLOC_FAMILIES = {"xs_mom_v1": xs_mom_v1, "dual_mom_v1": dual_mom_v1}
