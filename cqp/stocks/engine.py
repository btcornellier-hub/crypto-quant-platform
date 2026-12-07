"""Daily stock portfolio engines (STOCKS_PROTOCOL_v1 §3).

run_events: trading families. Sizing = cqp.risk.gate.position_size (the live code), account loss limits =
cqp.risk.policy.decide (the live code). Signals at close t -> orders at the open of t+1+delay.
Stops: intraday, gaps fill at the open (pessimistic). Trailing stops are raised at the close from the
highest close and apply from the next day. Idle cash earns the T-bill rate.

run_weights: allocation families and benchmarks. Target weights decided at a close, traded at the next
open, drift in between. Not subject to per-trade sizing (portfolio allocations); costs on turnover."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from cqp.execution.simulator import IMPACT_Y
from cqp.risk.gate import HALTED, NORMAL, WEEKLY_LOCK, position_size
from cqp.risk.policy import compute_metrics, decide

from .signals import EventSignals, Features

MIN_STAKE_USD = 50.0
HALT_COOLOFF_DAYS = 7


@dataclass
class Pos:
    j: int
    qty: float
    entry: float
    stop: float
    i_entry: int
    risk_usd: float
    fees: float
    peak_close: float
    init_stop: float = 0.0


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame
    exposure: pd.Series
    events: list = field(default_factory=list)
    rebalances: int = 0


class _Mkt:
    """Numpy views of the features for fast per-day access."""

    def __init__(self, F: Features, start: str, end: str | None):
        idx = F.c.index
        m = (idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(end or idx[-1]))
        self.rows = np.flatnonzero(m)
        self.dates = idx
        self.o, self.h, self.l, self.c = (x.to_numpy(float) for x in (F.o, F.h, F.l, F.c))
        dv = (F.c * F.v).rolling(20, min_periods=5).median()   # adjusted dollar volume, for impact only
        self.dv = dv.to_numpy(float)
        self.vol = F.c.pct_change().rolling(20, min_periods=5).std().to_numpy(float)
        self.rf = F.rf_daily.to_numpy(float)
        cc = F.c.ffill()
        self.last_close = cc.to_numpy(float)
        lv = F.c.notna().to_numpy()
        self.last_valid = np.array([np.flatnonzero(lv[:, j]).max() if lv[:, j].any() else -1 for j in range(lv.shape[1])])
        self.tickers = list(F.c.columns)

    def slip(self, i, j, notional, cost_mult):
        vol = self.vol[i, j] if not math.isnan(self.vol[i, j]) else 0.02
        dv = self.dv[i, j] if self.dv[i, j] > 0 and not math.isnan(self.dv[i, j]) else 1e8
        return cost_mult * IMPACT_Y * vol * math.sqrt(max(notional, 0.0) / dv)


def run_events(F: Features, sig: EventSignals, start: str, end: str | None, limits, capital: float = 10_000.0,
               cost_mult: float = 1.0, delay: int = 0, risk_policy: bool = True) -> Result:
    M = _Mkt(F, start, end)
    fee = limits.costs["fee_per_side"] * cost_mult
    slip_allow = limits.costs["slippage_allowance"]
    max_entries = limits.filters["max_entries_per_day"]
    cash, pos, trades, eq_hist, expo, events = capital, {}, [], [], [], []
    pol_hist: list = []
    mode, mode_since, reset_at = NORMAL, None, None
    pend_exit: dict[int, tuple[str, float, int]] = {}
    pend_entry: list[tuple[int, int]] = []

    def close_pos(p: Pos, i, price, reason, fraction=1.0):
        nonlocal cash
        qty = p.qty * fraction
        fill = price * (1 - M.slip(i, p.j, qty * price, cost_mult))
        proceeds = qty * fill
        f = proceeds * fee
        cash += proceeds - f
        ef = p.fees * fraction
        pnl = proceeds - f - qty * p.entry - ef
        trades.append({"ticker": M.tickers[p.j], "entry_date": M.dates[p.i_entry], "exit_date": M.dates[i],
                       "entry": p.entry, "exit": fill, "qty": qty, "pnl": pnl, "fees": f + ef,
                       "r": pnl / (p.risk_usd * fraction) if p.risk_usd else 0.0, "reason": reason,
                       "days": int(i - p.i_entry), "same_day": bool(i == p.i_entry),
                       "ret": fill / p.entry - 1})
        p.qty -= qty
        p.fees -= ef
        p.risk_usd *= (1 - fraction)
        if p.qty <= 1e-12:
            del pos[p.j]

    for i in M.rows:
        d = M.dates[i]
        cash *= 1 + M.rf[i]
        # 1) open: exits, then entries
        for j, (reason, frac, i_dec) in list(pend_exit.items()):
            if j not in pos:
                pend_exit.pop(j)
                continue
            if i - i_dec < 1 + delay:
                continue
            if not math.isnan(M.o[i, j]):
                close_pos(pos[j], i, M.o[i, j], reason, frac)
                pend_exit.pop(j)
        keep = []
        for j, i_sig in pend_entry:
            if i - i_sig < 1 + delay:
                keep.append((j, i_sig))
                continue
            op = M.o[i, j]
            if math.isnan(op) or j in pos or mode != NORMAL:
                continue
            eq_prev = eq_hist[-1][1] if eq_hist else capital
            open_expo = sum(p.qty * (M.o[i, p.j] if not math.isnan(M.o[i, p.j]) else M.last_close[i - 1, p.j])
                            for p in pos.values())
            fill_est = op
            sf = sig.stop_frac[i_sig, j]
            stop_px = fill_est * (1 - sf)
            if sig.stop_level is not None:
                lvl = sig.stop_level[i_sig, j]
                stop_px = max(lvl, fill_est * (1 - sig.stop_cap)) if not math.isnan(lvl) else stop_px
                if stop_px >= fill_est:            # gapped below the planned stop: skip
                    continue
            stake, _ = position_size(eq_prev, fill_est, stop_px, limits, open_expo)
            stake = min(stake, cash / (1 + fee))
            if stake < MIN_STAKE_USD:
                continue
            fill = op * (1 + M.slip(i, j, stake, cost_mult))
            qty = stake / fill
            f = stake * fee
            cash -= stake + f
            stop = stop_px * fill / fill_est if sig.stop_level is None else stop_px
            risk_usd = qty * (fill - stop) + 2 * f + qty * fill * slip_allow
            pos[j] = Pos(j, qty, fill, stop, i, risk_usd, f, fill, stop)
        pend_entry = keep

        # 2) intraday stops; delisted / data ended -> close at last known price
        for j, p in list(pos.items()):
            if i > M.last_valid[j]:
                close_pos(p, i, M.last_close[M.last_valid[j], j], "data_end")
                continue
            lo = M.l[i, j]
            if not math.isnan(lo) and lo <= p.stop:
                close_pos(p, i, min(M.o[i, j], p.stop), "trail_stop" if p.stop > p.init_stop + 1e-12 else "stop")

        # 3) close: trailing stops for tomorrow, mark to market
        mtm = 0.0
        for j, p in pos.items():
            cl = M.c[i, j]
            if not math.isnan(cl):
                p.peak_close = max(p.peak_close, cl)
                if sig.trail:
                    p.stop = max(p.stop, p.peak_close * (1 - sig.trail))
            mtm += p.qty * M.last_close[i, j]
        equity = cash + mtm * (1 - fee)
        eq_hist.append((d, equity))
        du = d.tz_localize("UTC").to_pydatetime()
        pol_hist.append((du, equity))
        expo.append((d, mtm / equity if equity > 0 else 0.0))

        # 4) account loss policy (live code)
        if risk_policy:
            if mode in (HALTED, WEEKLY_LOCK) and mode_since is not None and (d - mode_since).days >= HALT_COOLOFF_DAYS:
                mode, mode_since, reset_at = NORMAL, d, d
                events.append((d, "resume_after_cooloff"))
            utc = lambda x: x.tz_localize("UTC").to_pydatetime() if x is not None else None
            m = compute_metrics(pol_hist[-300:], du, reset_at=utc(reset_at))
            out = decide(m, limits, mode, utc(mode_since), du)
            if out.mode != mode:
                events.append((d, f"{mode}->{out.mode}: {out.reason}"))
                if "exit_all" in out.actions:
                    pend_exit.update({j: ("risk_halt", 1.0, i) for j in pos})
                elif "reduce" in out.actions:
                    pend_exit.update({j: ("risk_weekly_reduce", limits.account["weekly_breach_reduce_fraction"], i)
                                      for j in pos})
                mode, mode_since = out.mode, d

        # 5) signals at the close
        for j, p in pos.items():
            if j in pend_exit:
                continue
            if sig.exit[i, j]:
                pend_exit[j] = ("signal", 1.0, i)
            elif sig.max_hold and i - p.i_entry >= sig.max_hold:
                pend_exit[j] = ("time", 1.0, i)
        if mode == NORMAL:
            cand = np.flatnonzero(sig.entry[i])
            if len(cand):
                cand = [j for j in cand if j not in pos and not math.isnan(sig.stop_frac[i, j])
                        and 0 < sig.stop_frac[i, j] < 0.5]
                cand.sort(key=lambda j: -sig.score[i, j])
                pend_entry.extend((j, i) for j in cand[:max_entries])

    last = M.rows[-1]
    for p in list(pos.values()):
        close_pos(p, last, M.last_close[last, p.j], "end_of_test")
    eq = pd.Series(dict(eq_hist))
    return Result(eq, pd.DataFrame(trades), pd.Series(dict(expo)), events)


def run_weights(F: Features, W: pd.DataFrame, start: str, end: str | None, fee_per_side: float,
                capital: float = 10_000.0, cost_mult: float = 1.0) -> Result:
    """W: rows = decision closes, columns = tickers, values = target weights (rest = T-bills).
    Realized gains are tracked with average cost, for the tax estimate."""
    M = _Mkt(F, start, end)
    fee = fee_per_side * cost_mult
    cols = {t: k for k, t in enumerate(M.tickers)}
    W = W.loc[(W.index >= M.dates[M.rows[0]] - pd.Timedelta(days=40)) & (W.index <= M.dates[M.rows[-1]])]
    decisions = {M.dates.get_loc(d): row for d, row in W.iterrows() if d in M.dates}
    # A decision before the window start is executed at the first open of the window
    first_i = M.rows[0]
    pre = [k for k in decisions if k < first_i]
    if pre:
        decisions[first_i - 1] = decisions[max(pre)]
    cash, units, basis = capital, np.zeros(len(M.tickers)), np.zeros(len(M.tickers))
    eq_hist, expo, trades, n_reb = [], [], [], 0
    pending = decisions[first_i - 1].dropna().to_dict() if (first_i - 1) in decisions else None
    for i in M.rows:
        d = M.dates[i]
        cash *= 1 + M.rf[i]
        if pending is not None:
            px = np.where(np.isnan(M.o[i]), M.last_close[i - 1], M.o[i])
            px = np.nan_to_num(px)
            held = units * px
            eq_open = cash + held.sum()
            target = np.zeros(len(M.tickers))
            for t, w in pending.items():
                if w and w > 0 and t in cols and px[cols[t]] > 0 and not math.isnan(M.o[i, cols[t]]):
                    target[cols[t]] = w * eq_open
            delta = target - held
            traded = False
            for j in np.argsort(delta):                     # sells first
                if abs(delta[j]) < max(1.0, 0.001 * eq_open) or px[j] <= 0:
                    continue
                s = M.slip(i, j, abs(delta[j]), cost_mult)
                if delta[j] < 0:
                    q = min(units[j], -delta[j] / px[j])
                    fill = px[j] * (1 - s)
                    proceeds = q * fill
                    avg = basis[j] / units[j] if units[j] > 0 else 0
                    trades.append({"ticker": M.tickers[j], "exit_date": d, "pnl": proceeds * (1 - fee) - q * avg,
                                   "fees": proceeds * fee})
                    cash += proceeds * (1 - fee)
                    basis[j] -= q * avg
                    units[j] -= q
                else:
                    spend = min(delta[j], cash / (1 + fee))
                    if spend <= 0:
                        continue
                    fill = px[j] * (1 + s)
                    units[j] += spend / fill
                    basis[j] += spend * (1 + fee)
                    cash -= spend * (1 + fee)
                traded = True
            n_reb += int(traded)
            pending = None
        mtm = float(np.nansum(units * M.last_close[i]))
        equity = cash + mtm * (1 - fee)
        eq_hist.append((d, equity))
        expo.append((d, mtm / equity if equity > 0 else 0.0))
        if i in decisions:
            pending = decisions[i].dropna().to_dict()
    eq = pd.Series(dict(eq_hist))
    # unrealized gains at the end, for tax purposes
    last = M.rows[-1]
    unreal = float(np.nansum(units * M.last_close[last]) - basis.sum())
    tr = pd.DataFrame(trades)
    res = Result(eq, tr, pd.Series(dict(expo)), [], n_reb)
    res.events.append(("unrealized_gain_at_end", unreal))
    return res
