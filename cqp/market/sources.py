"""Public market data from Kraken (execution venue) and Coinbase (independent cross-check).
No API keys. Parsing is separated from HTTP so it can be tested against recorded responses."""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

import requests

KRAKEN = "https://api.kraken.com/0/public"
COINBASE = "https://api.exchange.coinbase.com"
UA = {"User-Agent": "cqp-market-monitor/1"}


@dataclass
class Quote:
    source: str
    pair: str
    bid: float
    ask: float
    last: float
    volume_24h_usd: float
    exchange_ts: float | None      # exchange-provided timestamp (epoch s), if any
    fetched_at: float

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    @property
    def spread_pct(self) -> float:
        return (self.ask - self.bid) / self.mid if self.mid > 0 else float("inf")


# ---------- Kraken ----------
def parse_kraken_ticker(payload: dict, key_to_pair: dict[str, str], fetched_at: float) -> dict[str, Quote]:
    """key_to_pair maps Kraken's result keys (e.g. 'XXBTZUSD') to our pair names (e.g. 'BTC/USD')."""
    if payload.get("error"):
        raise RuntimeError(f"kraken error: {payload['error']}")
    out = {}
    for key, t in payload["result"].items():
        pair = key_to_pair.get(key)
        if not pair:
            continue
        bid, ask, last = float(t["b"][0]), float(t["a"][0]), float(t["c"][0])
        vol_usd = float(t["v"][1]) * float(t["p"][1])           # 24h base volume × 24h VWAP
        out[pair] = Quote("kraken", pair, bid, ask, last, vol_usd, None, fetched_at)
    return out


def parse_kraken_assetpairs(payload: dict) -> dict[str, dict]:
    """result key -> {'wsname','altname','ordermin','costmin','status'}"""
    return {k: {"wsname": v.get("wsname"), "altname": v.get("altname"),
                "ordermin": float(v.get("ordermin") or 0), "costmin": float(v.get("costmin") or 0),
                "status": v.get("status", "unknown")}
            for k, v in payload["result"].items()}


def kraken_get(path: str, timeout: float = 20) -> dict:
    r = requests.get(f"{KRAKEN}/{path}", headers=UA, timeout=timeout)
    r.raise_for_status()
    return r.json()


def kraken_daily_closes(altname: str) -> list[tuple[float, float]]:
    """Up to ~720 most recent daily candles: [(epoch_s, close)], excluding today's unfinished candle."""
    data = kraken_get(f"OHLC?pair={altname}&interval=1440")
    if data.get("error"):
        raise RuntimeError(data["error"])
    rows = next(v for k, v in data["result"].items() if k != "last")
    return [(float(r[0]), float(r[4])) for r in rows[:-1]]


# ---------- Coinbase ----------
def parse_iso_utc(ts: str) -> float:
    """'2026-11-28T19:52:36.251139167Z' (nanoseconds, or no fraction at all) -> epoch seconds."""
    base = ts.rstrip("Z")
    if "." in base:
        head, frac = base.split(".", 1)
        base = f"{head}.{frac[:6]}"
    return datetime.fromisoformat(base + "+00:00").timestamp()


def parse_coinbase_ticker(payload: dict, pair: str, fetched_at: float) -> Quote:
    ts = payload.get("time")
    exch = parse_iso_utc(ts) if ts else None
    price = float(payload["price"])
    return Quote("coinbase", pair, float(payload["bid"]), float(payload["ask"]), price,
                 float(payload["volume"]) * price, exch, fetched_at)


def coinbase_ticker(product: str, pair: str, timeout: float = 15) -> Quote:
    r = requests.get(f"{COINBASE}/products/{product}/ticker", headers=UA, timeout=timeout)
    r.raise_for_status()
    return parse_coinbase_ticker(r.json(), pair, time.time())


def coinbase_products(timeout: float = 30) -> list[dict]:
    r = requests.get(f"{COINBASE}/products", headers=UA, timeout=timeout)
    r.raise_for_status()
    return r.json()
