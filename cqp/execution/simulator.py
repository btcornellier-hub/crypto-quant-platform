"""Realistic execution simulator for paper trading research and backtest cost overlays.
Deliberately pessimistic: when unsure, the simulated fill is worse, later, or doesn't happen.

Model (documented assumptions, to be recalibrated from our own market snapshots):
- Market orders fill at the far side of the book (ask for buys, bid for sells) plus market impact.
- Market impact follows the square-root rule: impact = Y × daily volatility × sqrt(order / daily volume),
  Y = 1.0 (a conservative textbook value).
- Limit orders fill only if price trades THROUGH the limit (merely touching = no fill).
- Each candle can absorb at most PARTICIPATION of its volume; the rest of the order stays unfilled.
- Exchange minimums (Kraken 'ordermin' in coin units and 'costmin' in USD) are enforced.
- Order acknowledgement delay is modeled by the caller using the NEXT candle, never the signal candle.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

IMPACT_Y = 1.0
PARTICIPATION = 0.10


@dataclass
class Book:
    bid: float
    ask: float
    volume_24h_usd: float
    daily_vol: float = 0.04          # daily return volatility (fraction), e.g. ~4% for BTC

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2


@dataclass
class Fill:
    filled: bool
    reason: str
    price: float = 0.0
    qty: float = 0.0
    notional: float = 0.0
    fee: float = 0.0
    cost_vs_mid_pct: float = 0.0     # spread + impact, as a fraction of notional (excludes fee)


def check_minimums(qty: float, notional: float, ordermin: float = 0.0, costmin: float = 0.0) -> str | None:
    if qty < ordermin:
        return f"below exchange minimum quantity ({qty:.8g} < {ordermin:.8g})"
    if notional < costmin:
        return f"below exchange minimum order value (${notional:.2f} < ${costmin:.2f})"
    return None


def market_impact(notional: float, book: Book) -> float:
    if book.volume_24h_usd <= 0:
        return float("inf")
    return IMPACT_Y * book.daily_vol * math.sqrt(notional / book.volume_24h_usd)


def market_order(side: str, notional_usd: float, book: Book, fee_rate: float,
                 ordermin: float = 0.0, costmin: float = 0.0) -> Fill:
    if side not in ("buy", "sell"):
        raise ValueError(side)
    if not (book.bid > 0 and book.ask >= book.bid):
        return Fill(False, "invalid order book")
    impact = market_impact(notional_usd, book)
    if not math.isfinite(impact):
        return Fill(False, "no volume information")
    price = book.ask * (1 + impact) if side == "buy" else book.bid * (1 - impact)
    qty = notional_usd / price
    problem = check_minimums(qty, notional_usd, ordermin, costmin)
    if problem:
        return Fill(False, problem)
    cost = abs(price / book.mid - 1)
    return Fill(True, "filled", price, qty, notional_usd, notional_usd * fee_rate, cost)


def limit_order(side: str, limit_price: float, notional_usd: float, candles: list[dict], fee_rate: float,
                ordermin: float = 0.0, costmin: float = 0.0) -> Fill:
    """candles: subsequent candles [{'high','low','volume_usd'}...] within the order's time-in-force.
    Fills only when price trades through the limit; partial fills capped by participation."""
    qty_target = notional_usd / limit_price
    problem = check_minimums(qty_target, notional_usd, ordermin, costmin)
    if problem:
        return Fill(False, problem)
    filled_usd = 0.0
    for c in candles:
        through = c["low"] < limit_price if side == "buy" else c["high"] > limit_price
        if not through:
            continue
        filled_usd += min(notional_usd - filled_usd, PARTICIPATION * float(c.get("volume_usd", 0.0)))
        if filled_usd >= notional_usd - 1e-9:
            break
    if filled_usd <= 0:
        return Fill(False, "limit not reached (or only touched)")
    reason = "filled" if filled_usd >= notional_usd - 1e-9 else "partially filled"
    return Fill(True, reason, limit_price, filled_usd / limit_price, filled_usd, filled_usd * fee_rate, 0.0)


def round_trip_cost(notional: float, book: Book, fee_rate: float) -> float:
    """Total expected cost (fraction of notional) to enter and exit at market: fees + spread + impact."""
    half_spread = (book.ask - book.bid) / book.mid / 2
    return 2 * (fee_rate + half_spread + market_impact(notional, book))
