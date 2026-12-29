"""Funding carry (cash-and-carry) simulator, PROTOCOL_v8 test A. Delta-neutral: long spot + equal short perp.
Per coin sleeve = `sleeve` of starting capital; half buys spot, half is perp margin (perp notional = spot notional, 1x).
Daily: sleeve equity += notional * daily_funding while in position. Entry/exit costs on both legs."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

FUND = Path(__file__).resolve().parents[2] / "user_data" / "data" / "funding"


def daily_funding(coin: str) -> pd.Series:
    d = pd.read_feather(FUND / f"{coin}_funding.feather")
    s = d.set_index("time")["rate"]
    s.index = s.index.floor("D")
    return s.groupby(level=0).sum()


def simulate(coins, start, end, p, capital=1000.0, cost_mult=1.0):
    side_cost = cost_mult * (p["spot_fee"] + p["perp_fee"] + 2 * p["slip"])      # per side, as fraction of notional
    curves, trades = {}, []
    for c in coins:
        f = daily_funding(c)
        ann = f.rolling(p["window_days"]).mean() * 365
        f, ann = f.loc[start:end], ann.loc[start:end]
        eq, inpos, notional, entry_day, acc = capital * p["sleeve"], False, 0.0, None, 0.0
        pend = None
        out = []
        for d in f.index:
            if pend == "enter" and not inpos:
                notional = eq / 2
                eq -= notional * side_cost
                inpos, entry_day, acc = True, d, 0.0
            elif pend == "exit" and inpos:
                eq -= notional * side_cost
                trades.append({"coin": c, "entry": entry_day, "exit": d, "days": (d - entry_day).days, "funding_usd": acc,
                               "cost_usd": 2 * notional * side_cost})
                inpos = False
            pend = None
            if inpos:
                inc = notional * float(f.loc[d])
                eq += inc
                acc += inc
            a = ann.loc[d]
            if not inpos and a > p["enter_ann"]:
                pend = "enter"
            elif inpos and a < p["exit_ann"]:
                pend = "exit"
            out.append((d, eq - (notional * side_cost if inpos else 0.0)))   # mark net of the exit cost
        if inpos:
            trades.append({"coin": c, "entry": entry_day, "exit": f.index[-1], "days": (f.index[-1] - entry_day).days,
                           "funding_usd": acc, "cost_usd": 2 * notional * side_cost, "open": True})
        curves[c] = pd.Series(dict(out))
    sleeves = pd.DataFrame(curves).ffill().fillna(capital * p["sleeve"])
    total = sleeves.sum(axis=1) + capital * (1 - p["sleeve"] * len(coins))
    return total, pd.DataFrame(trades), sleeves
