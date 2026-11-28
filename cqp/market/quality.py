"""Data-quality checks on live quotes. Pure functions: callers supply quotes and history."""
from __future__ import annotations

from dataclasses import dataclass, field

from .sources import Quote

MAX_AGE_S = 300            # matches risk_limits entry_filters.max_data_age_seconds
MAX_CROSS_DEVIATION = 0.01 # Kraken vs Coinbase mid
MAX_SPREAD = 0.005
FLASH_MOVE_1H = 0.15


@dataclass
class PairQuality:
    pair: str
    mid: float | None
    spread_pct: float | None
    volume_24h_usd: float | None
    data_age_s: float | None
    move_1h_pct: float | None
    deviation_pct: float | None
    flags: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.flags


def assess(pair: str, kraken: Quote | None, coinbase: Quote | None, mid_1h_ago: float | None,
           now: float, last_kraken_success: float | None) -> PairQuality:
    """Kraken is the execution venue and therefore the primary price; Coinbase is the cross-check."""
    flags: list[str] = []
    if kraken is None:
        flags.append("kraken_missing")
        age = None if last_kraken_success is None else now - last_kraken_success
        return PairQuality(pair, None, None, None, age, None, None,
                           flags + (["stale"] if age is None or age > MAX_AGE_S else []))
    q = PairQuality(pair, kraken.mid, kraken.spread_pct, kraken.volume_24h_usd,
                    max(0.0, now - kraken.fetched_at), None, None)
    if not (kraken.bid > 0 and kraken.ask > 0 and kraken.ask >= kraken.bid):
        flags.append("crossed_or_invalid_book")
    if q.data_age_s > MAX_AGE_S:
        flags.append("stale")
    if q.spread_pct > MAX_SPREAD:
        flags.append("wide_spread")
    if coinbase is None:
        flags.append("no_cross_check")
    else:
        q.deviation_pct = abs(kraken.mid / coinbase.mid - 1) if coinbase.mid > 0 else None
        if q.deviation_pct is None or q.deviation_pct > MAX_CROSS_DEVIATION:
            flags.append("cross_source_deviation")
        if coinbase.exchange_ts and now - coinbase.exchange_ts > MAX_AGE_S * 4:
            flags.append("coinbase_stale")          # informational: low-activity product
    if mid_1h_ago and mid_1h_ago > 0:
        q.move_1h_pct = kraken.mid / mid_1h_ago - 1
        if abs(q.move_1h_pct) > FLASH_MOVE_1H:
            flags.append("flash_move")
    q.flags = flags
    return q


BLOCKING = {"kraken_missing", "stale", "crossed_or_invalid_book", "cross_source_deviation", "flash_move"}


def blocking_flags(q: PairQuality) -> list[str]:
    """Flags that should stop new entries in this pair (wide spread is handled by RiskGate itself)."""
    return [f for f in q.flags if f in BLOCKING]
