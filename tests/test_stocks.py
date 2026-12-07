"""Stock research engine tests on synthetic data (no network). STOCKS_PROTOCOL_v1."""
import math

import numpy as np
import pandas as pd
import pytest

from cqp.risk import limits as L
from cqp.stocks import analysis as A
from cqp.stocks.data import build_panel, parse_chart
from cqp.stocks.engine import run_events, run_weights
from cqp.stocks.signals import (ALLOC_FAMILIES, EVENT_FAMILIES, EventSignals, features)

LIMITS = L.load(L.DEFAULT_PATH.parent / "stock_risk_limits.proposed.json")
DATES = pd.bdate_range("2019-01-01", periods=420)


def frame(close, vol=5e6, spread=0.01, seed=0):
    rng = np.random.default_rng(seed)
    c = pd.Series(close, index=DATES[:len(close)], dtype=float)
    o = c.shift(1).fillna(c.iloc[0])
    h = np.maximum(o, c) * (1 + spread)
    l = np.minimum(o, c) * (1 - spread)
    v = pd.Series(vol * (1 + 0.1 * rng.standard_normal(len(c))).clip(0.5), index=c.index)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": v, "raw_close": c})


def walk(n, drift=0.0005, sd=0.01, seed=1, start=100):
    rng = np.random.default_rng(seed)
    return start * np.exp(np.cumsum(drift + sd * rng.standard_normal(n)))


def make_panel(stocks: dict, membership=None):
    frames = {"SPY": frame(walk(len(DATES), seed=10)), "QQQ": frame(walk(len(DATES), seed=11)),
              "IEF": frame(walk(len(DATES), 0.0001, 0.003, 12)), "EFA": frame(walk(len(DATES), seed=13)),
              "^IRX": frame(np.full(len(DATES), 5.0))}
    frames.update(stocks)
    if membership is None:
        membership = pd.DataFrame({"ticker": list(stocks), "start_date": pd.Timestamp("2000-01-01"),
                                   "end_date": pd.NaT})
    p = build_panel(frames, membership, DATES)
    return p, features(p, set(stocks))


def blank(F):
    T, N = F.c.shape
    return EventSignals(np.zeros((T, N), bool), np.zeros((T, N), bool), np.full((T, N), 0.08), np.zeros((T, N)))


def test_entry_fills_next_open_not_signal_close():
    p, F = make_panel({"AAA": frame(walk(len(DATES), seed=2), vol=5e7)})
    s = blank(F)
    j, t = F.c.columns.get_loc("AAA"), 300
    s.entry[t, j] = True
    s.max_hold = 5
    res = run_events(F, s, "2019-06-01", None, LIMITS, cost_mult=0.0)
    tr = res.trades.iloc[0]
    assert tr.entry_date == DATES[t + 1]
    assert tr.entry == pytest.approx(F.o.iloc[t + 1, j], rel=1e-9)


def test_gap_through_stop_fills_at_open_and_loss_bounded_by_sizing():
    c = np.full(len(DATES), 100.0)
    c[302:] = 80.0                     # day 302 opens at 100? open = prior close -> set explicit gap below
    df = frame(c, vol=5e7, spread=0.0)
    df.iloc[302, df.columns.get_loc("open")] = 80.0
    p, F = make_panel({"AAA": df})
    s = blank(F)
    j = F.c.columns.get_loc("AAA")
    s.entry[300, j] = True
    res = run_events(F, s, "2019-06-01", None, LIMITS, cost_mult=0.0)
    tr = res.trades.iloc[0]
    assert tr.reason == "stop" and tr.exit == pytest.approx(80.0)
    # 8% planned stop, 20% gap: loss exceeds plan, but stake was capped by the 1.5% risk budget
    stake = tr.qty * tr.entry
    eq0 = res.equity.loc[:DATES[300]].iloc[-1]
    assert stake <= eq0 * 0.015 / (0.08 + 2 * 0.0005 + 0.001) + 1e-6


def test_planned_stop_loss_within_risk_budget():
    c = np.full(len(DATES), 100.0)
    c[305:] = 90.0
    df = frame(c, vol=5e7, spread=0.0)
    df["open"] = df["close"].shift(1).fillna(100.0)
    df.iloc[305, df.columns.get_loc("open")] = 100.0
    df.iloc[305, df.columns.get_loc("low")] = 90.0
    p, F = make_panel({"AAA": df})
    s = blank(F)
    s.entry[300, F.c.columns.get_loc("AAA")] = True
    res = run_events(F, s, "2019-06-01", None, LIMITS, cost_mult=1.0)
    tr = res.trades.iloc[0]
    assert tr.reason == "stop"
    eq0 = res.equity.loc[:DATES[300]].iloc[-1]
    assert -tr.pnl <= eq0 * 0.015


def test_trailing_stop_uses_highest_close_and_applies_next_day():
    c = np.full(len(DATES), 100.0)
    c[301:311] = np.linspace(101, 150, 10)
    c[311:] = 150.0
    df = frame(c, vol=5e7, spread=0.0)
    df.iloc[312, df.columns.get_loc("low")] = 130.0     # 150 * (1-0.10) = 135 trail -> hit
    p, F = make_panel({"AAA": df})
    s = blank(F)
    s.trail = 0.10
    s.entry[300, F.c.columns.get_loc("AAA")] = True
    res = run_events(F, s, "2019-06-01", None, LIMITS, cost_mult=0.0)
    tr = res.trades.iloc[0]
    assert tr.reason == "trail_stop" and tr.exit_date == DATES[312]
    assert tr.exit == pytest.approx(135.0)


def test_cash_earns_tbill_rate():
    p, F = make_panel({"AAA": frame(walk(len(DATES)))})
    res = run_events(F, blank(F), "2019-01-01", None, LIMITS)
    n = len(res.equity)
    assert res.equity.iloc[-1] == pytest.approx(10_000 * (1 + 0.05 / 252) ** n, rel=1e-9)


def test_membership_gates_eligibility():
    mem = pd.DataFrame({"ticker": ["AAA"], "start_date": [DATES[350]], "end_date": [pd.NaT]})
    p, F = make_panel({"AAA": frame(walk(len(DATES)), vol=5e7)}, mem)
    assert not F.eligible["AAA"].iloc[300]
    assert F.eligible["AAA"].iloc[360]


@pytest.mark.parametrize("fam", sorted(EVENT_FAMILIES))
def test_event_families_have_no_lookahead(fam):
    stocks = {t: frame(walk(len(DATES), 0.001, 0.02, k), vol=5e7) for k, t in enumerate(["AAA", "BBB", "CCC"])}
    _, F1 = make_panel(stocks)
    stocks2 = {t: df.copy() for t, df in stocks.items()}
    for df in stocks2.values():
        df.iloc[350:] *= 1.7
    _, F2 = make_panel(stocks2)
    params = {"N": 20, "vol_mult": 2.0, "init_stop": 0.08, "trail": 0.15, "gap": 0.05, "thr": 10}
    a, b = EVENT_FAMILIES[fam](F1, params), EVENT_FAMILIES[fam](F2, params)
    np.testing.assert_array_equal(a.entry[:350], b.entry[:350])
    np.testing.assert_array_equal(a.exit[:350], b.exit[:350])


@pytest.mark.parametrize("fam", sorted(ALLOC_FAMILIES))
def test_alloc_families_no_lookahead(fam):
    stocks = {t: frame(walk(len(DATES), 0.001, 0.02, k), vol=5e7) for k, t in enumerate(["AAA", "BBB", "CCC"])}
    _, F1 = make_panel(stocks)
    s2 = {t: df.copy() for t, df in stocks.items()}
    for df in s2.values():
        df.iloc[350:] *= 0.3
    _, F2 = make_panel(s2)
    p = {"k": 2, "lookback": 6}
    W1, W2 = ALLOC_FAMILIES[fam](F1, p), ALLOC_FAMILIES[fam](F2, p)
    cut = DATES[349]
    pd.testing.assert_frame_equal(W1.loc[:cut], W2.loc[:cut])


def test_buy_and_hold_tracks_price():
    p, F = make_panel({"AAA": frame(walk(len(DATES)))})
    F.rf_daily[:] = 0.0
    W = pd.DataFrame([pd.Series({"SPY": 1.0}, index=F.c.columns).fillna(0.0)], index=[DATES[99]])
    res = run_weights(F, W, str(DATES[100].date()), None, 0.0, cost_mult=0.0)
    spy = F.c["SPY"]
    expected = spy.iloc[-1] / F.o["SPY"].iloc[100]
    assert res.equity.iloc[-1] / 10_000 == pytest.approx(expected, rel=1e-9)


def test_bear_episodes_mechanical():
    s = pd.Series([100, 110, 90, 85, 100, 120, 118, 119, 121], index=DATES[:9], dtype=float)
    ep = A.bear_episodes(s, 0.15)
    assert len(ep) == 1 and ep[0][0] == DATES[1] and ep[0][1] == DATES[3]
    assert ep[0][2] == pytest.approx(85 / 110 - 1)


def test_after_tax_reduces_only_gain_years():
    eq = pd.Series(np.linspace(10_000, 12_000, 400), index=pd.bdate_range("2020-01-01", periods=400))
    trades = pd.DataFrame({"exit_date": [pd.Timestamp("2020-06-01"), pd.Timestamp("2021-03-01")],
                           "pnl": [-500.0, 2_500.0]})
    from cqp.stocks.engine import Result
    at = A.after_tax_equity(Result(eq, trades, pd.Series(dtype=float)), 0.24)
    assert at.loc["2020-12-31"] == pytest.approx(eq.loc["2020-12-31"])          # loss year: no tax
    assert at.iloc[-1] < eq.iloc[-1]
    assert eq.iloc[-1] - at.iloc[-1] == pytest.approx(0.24 * 2000, rel=0.05)    # carry-forward used


def test_parse_chart_adjusts_for_dividends():
    payload = {"chart": {"result": [{"timestamp": [1704205800, 1704292200], "meta": {"exchangeTimezoneName": "America/New_York"},
               "indicators": {"quote": [{"open": [10, 11], "high": [12, 12], "low": [9, 10], "close": [11, 11.5],
                                         "volume": [100, 200]}], "adjclose": [{"adjclose": [10.0, 11.5]}]}}]}}
    df = parse_chart(payload)
    assert list(df.index.strftime("%Y-%m-%d")) == ["2024-01-02", "2024-01-03"]
    assert df["close"].iloc[0] == pytest.approx(10.0) and df["raw_close"].iloc[0] == 11
    assert df["open"].iloc[0] == pytest.approx(10 * 10 / 11)


# ---------------- covered calls (STOCKS_OPTIONS_PROTOCOL_v1) ----------------
def _cc_inputs(path):
    idx = pd.bdate_range("2020-01-01", periods=len(path))
    spy = pd.DataFrame({"close": path, "raw_close": path}, index=idx)
    return spy, pd.Series(20.0, index=idx), pd.Series(0.0, index=idx)


def test_covered_call_beats_flat_market_and_caps_rally():
    from cqp.stocks.covered_calls import simulate
    spy, vix, rf = _cc_inputs(np.full(300, 100.0))
    res = simulate(spy, vix, rf, "2020-01-01", "2021-12-31", 0.02, False)
    assert res.equity.iloc[-1] > 10_000 * 1.02            # premium income in a flat market
    spy, vix, rf = _cc_inputs(100 * 1.003 ** np.arange(300))  # ~+2.5%/month rally
    res = simulate(spy, vix, rf, "2020-01-01", "2021-12-31", 0.0, False)
    assert res.equity.iloc[-1] < 10_000 * spy["close"].iloc[-1] / 100   # upside given up


def test_covered_call_conditional_sells_nothing_in_uptrend():
    from cqp.stocks.covered_calls import simulate
    spy, vix, rf = _cc_inputs(100 * 1.001 ** np.arange(400))
    res = simulate(spy, vix, rf, "2020-11-01", "2021-07-31", 0.02, True)
    assert dict(res.events)["months_with_call_sold"] == 0
