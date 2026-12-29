"""Daily-bar portfolio backtester that enforces the SAME risk code as live trading:
cqp.risk.gate.position_size (0.3% risk incl. costs, 10% position, 30% exposure) and
cqp.risk.policy (daily/weekly/drawdown limits). Fills are pessimistic (strategies/PROTOCOL.md)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from cqp.execution.simulator import IMPACT_Y
from cqp.risk import limits as L
from cqp.risk.gate import DAILY_LOCK, HALTED, NORMAL, WEEKLY_LOCK, position_size
from cqp.risk.policy import compute_metrics, decide

HALF_SPREAD = {"core": 0.0001, "meme": 0.0008}
MIN_STAKE_USD = 5.0
HALT_COOLOFF_DAYS = 7


@dataclass
class Position:
    pair: str
    qty: float
    entry_price: float
    stop: float
    entry_date: pd.Timestamp
    risk_usd: float
    fees: float
    group: str
    peak: float = 0.0
    protected: bool = False
    side: int = 1          # +1 long, -1 short (PROTOCOL_v6)


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame
    exposure: pd.Series
    events: list = field(default_factory=list)


def _cost_frac(row, group, notional, cost_mult):
    spread = HALF_SPREAD.get(group, 0.0008)
    vol = row["vol30"] if not math.isnan(row["vol30"]) else 0.05
    dv = row["med_dollar_vol30"] if row["med_dollar_vol30"] and not math.isnan(row["med_dollar_vol30"]) else 1e6
    impact = IMPACT_Y * vol * math.sqrt(max(notional, 0) / dv)
    return cost_mult * (spread + impact)


def run(frames: dict[str, pd.DataFrame], signals: dict, start: str, end: str, capital: float = 1000.0,
        cost_mult: float = 1.0, delay: int = 0, limits=None, protect: dict | None = None,
        short_fee: float | None = None, short_funding_annual: float = 0.0,
        short_funding_series: dict | None = None) -> Result:
    """protect (PROTOCOL_v4), e.g. {"breakeven_at": .10, "breakeven_stop": .018, "trail_at": .20, "trail_pct": .10}:
    raised stops are computed at the day's close from the day's high and apply from the NEXT day (pessimistic).
    Shorts (PROTOCOL_v6): a signal tuple with a 5th element -1 is a short. Collateral model: no cash is spent at
    entry (fees only), P&L = qty * (entry - exit). short_fee overrides the per-side fee for shorts (x cost_mult);
    short_funding_annual is charged daily on short notional (positive = cost to shorts).
    short_funding_series: {pair: daily funding rate Series}; shorts receive positive funding (PROTOCOL_v8 B)."""
    limits = limits or L.load()
    fee = limits.costs["fee_per_side"] * cost_mult
    sfee = fee if short_fee is None else short_fee * cost_mult

    def fee_of(side):
        return fee if side > 0 else sfee
    dates = sorted(set().union(*[df.loc[start:end].index for df in frames.values()]))
    cash, positions, trades, eq_hist, expo, events = capital, {}, [], [], [], []
    mode, mode_since, reset_at = NORMAL, None, None
    pending_exit: dict[str, tuple[str, float, pd.Timestamp]] = {}   # pair -> (reason, fraction, decided)
    pending_entry: list[tuple[str, float, pd.Timestamp]] = []   # (pair, stop_frac, signal_date)
    entries_today: dict = {}

    def row(pair, d):
        df = frames[pair]
        return df.loc[d] if d in df.index else None

    def close_position(pos, d, price, reason, fraction=1.0):
        nonlocal cash
        qty = pos.qty * fraction
        notional = qty * price
        r = row(pos.pair, d)
        slip = _cost_frac(r, pos.group, notional, cost_mult) if r is not None else 0.001
        entry_fee_share = pos.fees * fraction
        if pos.side > 0:
            fill = price * (1 - slip)
            proceeds = qty * fill
            f = proceeds * fee
            cash += proceeds - f
            pnl = proceeds - f - qty * pos.entry_price - entry_fee_share
        else:
            fill = price * (1 + slip)
            f = qty * fill * sfee
            gross = qty * (pos.entry_price - fill)
            cash += gross - f
            pnl = gross - f - entry_fee_share
        trades.append({"pair": pos.pair, "side": "long" if pos.side > 0 else "short", "group": pos.group, "entry_date": pos.entry_date, "exit_date": d,
                       "entry": pos.entry_price, "exit": fill, "qty": qty, "pnl": pnl,
                       "fees": f + entry_fee_share, "r": pnl / (pos.risk_usd * fraction) if pos.risk_usd else 0.0,
                       "reason": reason, "days": (d - pos.entry_date).days})
        pos.qty -= qty
        pos.fees -= entry_fee_share
        pos.risk_usd *= (1 - fraction)
        if pos.qty <= 1e-12:
            del positions[pos.pair]

    for i, d in enumerate(dates):
        # 1) Open: exits first, then entries (orders decided at an earlier close)
        for pair, (reason, frac, when) in list(pending_exit.items()):
            if pair not in positions:
                pending_exit.pop(pair)
                continue
            if (d - when).days < 1 + delay:
                continue
            if (r := row(pair, d)) is not None:
                close_position(positions[pair], d, r["open"], reason, frac)
                pending_exit.pop(pair)
        still_pending = []
        for pair, stop_frac, sig_date in pending_entry:
            side = signals[pair][4] if len(signals[pair]) > 4 else 1
            if (d - sig_date).days < 1 + delay:
                still_pending.append((pair, stop_frac, sig_date))
                continue
            r = row(pair, d)
            if r is None or pair in positions or mode != NORMAL:
                continue
            equity_prev = eq_hist[-1][1] if eq_hist else capital
            open_exposure = sum(p.qty * row(p.pair, d)["open"] for p in positions.values() if row(p.pair, d) is not None)
            stake, _ = position_size(equity_prev, r["open"], r["open"] * (1 - stop_frac), limits, open_exposure)
            if side > 0:
                stake = min(stake, cash / (1 + fee))
            if stake < MIN_STAKE_USD:
                continue
            slip0 = _cost_frac(r, r["group"], stake, cost_mult)
            fill = r["open"] * (1 + slip0 * side)
            qty = stake / fill
            f = stake * fee_of(side)
            cash -= (stake + f) if side > 0 else f
            stop = fill * (1 - stop_frac * side)
            risk_usd = qty * abs(fill - stop) + 2 * f + qty * fill * limits.costs["slippage_allowance"]
            positions[pair] = Position(pair, qty, fill, stop, d, risk_usd, f, r["group"], side=side)
        pending_entry = still_pending

        # 2) Intraday stops (pessimistic gap handling)
        for pair, pos in list(positions.items()):
            r = row(pair, d)
            if r is None:
                continue
            if pos.side > 0 and r["low"] <= pos.stop:
                close_position(pos, d, min(r["open"], pos.stop), "protect_stop" if pos.protected else "stop")
            elif pos.side < 0 and r["high"] >= pos.stop:
                close_position(pos, d, max(r["open"], pos.stop), "stop")

        # 2b) Gain protection: raise stops at today's close for tomorrow
        if protect:
            for pair, pos in positions.items():
                r = row(pair, d)
                if r is None or pos.side < 0:
                    continue
                pos.peak = max(pos.peak or pos.entry_price, float(r["high"]))
                gain = pos.peak / pos.entry_price - 1
                new = pos.stop
                if gain >= protect["breakeven_at"]:
                    new = max(new, pos.entry_price * (1 + protect["breakeven_stop"]))
                if gain >= protect["trail_at"]:
                    new = max(new, pos.peak * (1 - protect["trail_pct"]))
                if new > pos.stop:
                    pos.stop, pos.protected = new, True

        # 3) Close: mark to market net of exit fee, record
        if short_funding_annual:
            for p in positions.values():
                if p.side < 0 and (r := row(p.pair, d)) is not None:
                    cash -= p.qty * r["close"] * short_funding_annual / 365.0
        if short_funding_series:
            for p in positions.values():
                fs = short_funding_series.get(p.pair.split("|")[0])
                if p.side < 0 and fs is not None and d in fs.index and (r := row(p.pair, d)) is not None:
                    cash += p.qty * r["close"] * float(fs.loc[d])      # shorts RECEIVE positive funding
        value, gross_notional = 0.0, 0.0
        for p in positions.values():
            r = row(p.pair, d)
            if r is None:
                continue
            notional = p.qty * r["close"]
            gross_notional += notional
            value += notional * (1 - fee) if p.side > 0 else p.qty * (p.entry_price - r["close"]) - notional * sfee
        equity = cash + value
        eq_hist.append((d, equity))
        expo.append((d, gross_notional / equity if equity > 0 else 0))

        # 4) Account loss policy (same code as the live supervisor)
        if mode in (HALTED, WEEKLY_LOCK) and mode_since is not None and (d - mode_since).days >= HALT_COOLOFF_DAYS:
            mode, mode_since, reset_at = NORMAL, d, d
            events.append((d, "resume_after_cooloff"))
        m = compute_metrics(eq_hist[-400:], d.to_pydatetime(), reset_at=reset_at.to_pydatetime() if reset_at is not None else None)
        out = decide(m, limits, mode, mode_since.to_pydatetime() if mode_since is not None else None, d.to_pydatetime())
        if out.mode != mode:
            events.append((d, f"{mode}->{out.mode}: {out.reason}"))
            if "exit_all" in out.actions:
                pending_exit.update({p: ("risk_halt", 1.0, d) for p in positions})
            elif "reduce" in out.actions:
                pending_exit.update({p: ("risk_weekly_reduce", limits.account["weekly_breach_reduce_fraction"], d)
                                     for p in positions})
            mode, mode_since = out.mode, d

        # 5) Signals at today's close -> orders for a later open
        for pair, pos in positions.items():
            entry_s, exit_s, _, max_hold = signals[pair][:4]
            if pair in pending_exit:
                continue
            if d in exit_s.index and bool(exit_s.loc[d]):
                pending_exit[pair] = ("signal", 1.0, d)
            elif max_hold and (d - pos.entry_date).days >= max_hold:
                pending_exit[pair] = ("time", 1.0, d)
        if mode == NORMAL:
            cands = []
            for pair, sig in signals.items():
                entry_s, stop_frac, side = sig[0], sig[2], (sig[4] if len(sig) > 4 else 1)
                r = row(pair, d)
                if r is None or pair in positions or not bool(r["eligible"]):
                    continue
                if d in entry_s.index and bool(entry_s.loc[d]) and not math.isnan(stop_frac.loc[d]):
                    cands.append((side * (r["ret20"] if not math.isnan(r["ret20"]) else 0.0), pair, float(stop_frac.loc[d])))
            groups = {}
            for p in positions.values():
                groups[p.group] = groups.get(p.group, 0) + 1
            n = 0
            for _, pair, sf in sorted(cands, reverse=True):
                g = frames[pair]["group"].iloc[0]
                if n >= limits.filters["max_entries_per_day"]:
                    break
                if g == "meme" and groups.get(g, 0) >= limits.filters["max_positions_per_group"]:
                    continue
                if sf <= 0 or sf >= 0.9:
                    continue
                pending_entry.append((pair, sf, d))
                groups[g] = groups.get(g, 0) + 1
                n += 1

    # Close anything still open at the last close (marked, for accounting)
    last = dates[-1]
    for pos in list(positions.values()):
        close_position(pos, last, row(pos.pair, last)["close"], "end_of_test")
    eq = pd.Series(dict(eq_hist))
    return Result(eq, pd.DataFrame(trades), pd.Series(dict(expo)), events)
