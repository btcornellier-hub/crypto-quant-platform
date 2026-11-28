"""Market regime classifier v0 (pre-registered 2026-11-28; parameters fixed, not optimized).

Inputs: daily closes. Labels:
  BULL      close > 100-day EMA and the EMA rose more than 1% over 20 days
  BEAR      close < 100-day EMA and the EMA fell more than 1% over 20 days
  SIDEWAYS  anything else (including a flat EMA: tiny drifts are noise, not trends)
Overlay: HIGH_VOL when 30-day realized volatility is above the 80th percentile of the trailing year.
Each label uses only data up to and including that day's close (no look-ahead).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

EMA_SPAN = 100
SLOPE_DAYS = 20
MIN_SLOPE = 0.01
VOL_WINDOW = 30
VOL_LOOKBACK = 365
VOL_PCTL = 0.80
MIN_HISTORY = EMA_SPAN + SLOPE_DAYS
VERSION = "regime-v0"


@dataclass
class Regime:
    label: str                 # BULL | BEAR | SIDEWAYS | UNKNOWN
    high_vol: bool
    close: float
    ema: float | None
    ema_slope_pct: float | None
    vol_30d_annual: float | None
    vol_pctl: float | None
    version: str = VERSION


def ema_series(xs: list[float], span: int) -> list[float]:
    k, out = 2 / (span + 1), []
    for i, x in enumerate(xs):
        out.append(x if i == 0 else x * k + out[-1] * (1 - k))
    return out


def realized_vol(closes: list[float], window: int) -> list[float | None]:
    rets = [None] + [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    out: list[float | None] = []
    for i in range(len(closes)):
        w = [r for r in rets[max(1, i - window + 1): i + 1] if r is not None]
        if len(w) < window:
            out.append(None)
        else:
            m = sum(w) / len(w)
            out.append(math.sqrt(sum((r - m) ** 2 for r in w) / (len(w) - 1)) * math.sqrt(365))
    return out


def classify_series(closes: list[float]) -> list[Regime]:
    """Label every day; days without enough history are UNKNOWN."""
    ema = ema_series(closes, EMA_SPAN)
    vol = realized_vol(closes, VOL_WINDOW)
    out = []
    for i, c in enumerate(closes):
        if i < MIN_HISTORY:
            out.append(Regime("UNKNOWN", False, c, None, None, vol[i], None))
            continue
        slope = ema[i] / ema[i - SLOPE_DAYS] - 1
        label = ("BULL" if c > ema[i] and slope > MIN_SLOPE else
                 "BEAR" if c < ema[i] and slope < -MIN_SLOPE else "SIDEWAYS")
        trailing = [v for v in vol[max(0, i - VOL_LOOKBACK + 1): i + 1] if v is not None]
        pctl = (sum(1 for v in trailing if v <= vol[i]) / len(trailing)) if vol[i] is not None and trailing else None
        out.append(Regime(label, bool(pctl is not None and pctl > VOL_PCTL and len(trailing) >= 180),
                          c, ema[i], slope, vol[i], pctl))
    return out


def classify_latest(closes: list[float]) -> Regime:
    return classify_series(closes)[-1] if closes else Regime("UNKNOWN", False, float("nan"), None, None, None, None)
