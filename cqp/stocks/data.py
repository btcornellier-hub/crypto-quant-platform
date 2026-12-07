"""Stock data (STOCKS_PROTOCOL_v1 §1): Yahoo Finance daily bars cached as feather files, point-in-time
S&P 500 membership, and the Panel container (dates x tickers numpy arrays) used by the engines.

Prices: open/high/low/close are adjusted for splits AND dividends (scaled by adjclose/close), so signals
and returns include dividends. `raw_close` x `volume` is the real traded dollar volume (liquidity filter)."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "user_data" / "data" / "stocks"
MEMBERSHIP = ROOT / "data_ref" / "sp500_ticker_start_end.csv"
ETFS = ["SPY", "QQQ", "IWM", "EFA", "IEF", "AGG", "TLT", "GLD", "BIL"]
TBILL = "^IRX"
START = "2000-01-01"
FIELDS = ("open", "high", "low", "close", "volume", "raw_close")


def yahoo_symbol(ticker: str) -> str:
    return ticker.replace(".", "-")


def parse_chart(payload: dict) -> pd.DataFrame | None:
    """Yahoo v8 chart JSON -> daily frame indexed by exchange-local date (naive)."""
    res = (payload.get("chart") or {}).get("result") or []
    if not res or not res[0].get("timestamp"):
        return None
    r = res[0]
    q = r["indicators"]["quote"][0]
    adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose")
    tz = r.get("meta", {}).get("exchangeTimezoneName") or "America/New_York"
    idx = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(tz).normalize().tz_localize(None)
    df = pd.DataFrame({k: pd.to_numeric(pd.Series(q.get(k)), errors="coerce").to_numpy(dtype=float)
                       for k in ("open", "high", "low", "close", "volume")}, index=idx)
    df["raw_close"] = df["close"]
    if adj is not None:
        ratio = pd.Series(adj, index=idx, dtype=float) / df["close"]
        for k in ("open", "high", "low", "close"):
            df[k] = df[k] * ratio
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[(df["close"] > 0) & (df["open"] > 0)]
    return df if len(df) else None


def fetch_one(ticker: str, session, start: str = START, retries: int = 3) -> pd.DataFrame | None:
    p1 = int(pd.Timestamp(start, tz="UTC").timestamp())
    p2 = int(time.time())
    url = (f"https://query2.finance.yahoo.com/v8/finance/chart/{yahoo_symbol(ticker)}"
           f"?period1={p1}&period2={p2}&interval=1d&events=div%2Csplit&includeAdjustedClose=true")
    for attempt in range(retries):
        resp = session.get(url, timeout=30)
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        resp.raise_for_status()
        return parse_chart(resp.json())
    return None


def cache_path(ticker: str) -> Path:
    return DATA / f"{yahoo_symbol(ticker).replace('^', '_')}.feather"


def load_cached(ticker: str) -> pd.DataFrame | None:
    p = cache_path(ticker)
    if not p.exists():
        return None
    df = pd.read_feather(p)
    return df.set_index("date").sort_index()


def save_cached(ticker: str, df: pd.DataFrame) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    df.rename_axis("date").reset_index().to_feather(cache_path(ticker))


def load_membership(path: Path = MEMBERSHIP) -> pd.DataFrame:
    m = pd.read_csv(path)
    m["start_date"] = pd.to_datetime(m["start_date"])
    m["end_date"] = pd.to_datetime(m["end_date"])     # NaT = still a member
    return m


def membership_tickers() -> list[str]:
    return sorted(load_membership()["ticker"].unique())


@dataclass
class Panel:
    dates: pd.DatetimeIndex
    tickers: list[str]
    f: dict[str, np.ndarray]                 # field -> (T, N) float array, NaN where no bar
    member: np.ndarray                       # (T, N) bool: point-in-time index member
    meta: dict = field(default_factory=dict)

    def df(self, name: str) -> pd.DataFrame:
        return pd.DataFrame(self.f[name], index=self.dates, columns=self.tickers)

    def col(self, ticker: str) -> int:
        return self.tickers.index(ticker)

    def slice(self, start: str, end: str | None = None) -> "Panel":
        mask = (self.dates >= pd.Timestamp(start)) & (self.dates <= pd.Timestamp(end or self.dates[-1]))
        return Panel(self.dates[mask], self.tickers, {k: v[mask] for k, v in self.f.items()},
                     self.member[mask], dict(self.meta))


def build_panel(frames: dict[str, pd.DataFrame], membership: pd.DataFrame | None,
                calendar: pd.DatetimeIndex) -> Panel:
    """Align frames on the trading calendar (SPY's dates). Tickers absent from membership are
    treated as always eligible (ETFs); others only inside their [start, end] membership intervals."""
    tickers = sorted(frames)
    T, N = len(calendar), len(tickers)
    f = {k: np.full((T, N), np.nan) for k in FIELDS}
    for j, t in enumerate(tickers):
        df = frames[t].reindex(calendar)
        for k in FIELDS:
            f[k][:, j] = df[k].to_numpy(dtype=float)
    member = np.zeros((T, N), dtype=bool)
    mem_tickers = set(membership["ticker"]) if membership is not None else set()
    for j, t in enumerate(tickers):
        if t not in mem_tickers:
            member[:, j] = True
            continue
        for _, r in membership[membership["ticker"] == t].iterrows():
            end = r["end_date"] if pd.notna(r["end_date"]) else calendar[-1]
            member[(calendar >= r["start_date"]) & (calendar <= end), j] = True
    return Panel(calendar, tickers, f, member)


def coverage_report(membership: pd.DataFrame, frames: dict[str, pd.DataFrame], calendar: pd.DatetimeIndex) -> dict:
    """Per year: share of point-in-time member-days for which price data exists (survivorship check)."""
    have = set(frames)
    out = {}
    years = sorted(set(calendar.year))
    for y in years:
        days = calendar[calendar.year == y]
        tot = got = 0
        for _, r in membership.iterrows():
            end = r["end_date"] if pd.notna(r["end_date"]) else calendar[-1]
            n = int(((days >= r["start_date"]) & (days <= end)).sum())
            if not n:
                continue
            tot += n
            if r["ticker"] in have:
                idx = frames[r["ticker"]].index
                got += int(((idx >= max(r["start_date"], days[0])) & (idx <= min(end, days[-1]))).sum())
        out[int(y)] = round(got / tot, 4) if tot else None
    return out


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str))
