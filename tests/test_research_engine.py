import json

import numpy as np
import pandas as pd
import pytest

from cqp.research import engine as E
from cqp.research.registry import HoldoutLocked
from cqp.research import registry as R
from cqp.research.signals import FAMILIES, add_features, load_frames
from cqp.research.run_v2 import limits_with_risk
from cqp.research.stats import bootstrap_mean_ci, deflated_sharpe, monte_carlo_drawdown, pbo_cscv


def synth(prices, group="core", vol=1e9):
    idx = pd.date_range("2024-01-01", periods=len(prices), freq="D", tz="UTC")
    p = np.asarray(prices, dtype=float)
    df = pd.DataFrame({"open": p, "high": p * 1.01, "low": p * 0.99, "close": p, "volume": vol / p}, index=idx)
    df["group"] = group
    df["vol30"] = 0.02
    df["med_dollar_vol30"] = vol
    df["eligible"] = True
    df["ret20"] = 0.0
    return df


def sig(df, entry_days=(), exit_days=(), stop_frac=0.05, max_hold=None):
    e = pd.Series(False, index=df.index); x = pd.Series(False, index=df.index)
    e.iloc[list(entry_days)] = True; x.iloc[list(exit_days)] = True
    return (e, x, pd.Series(stop_frac, index=df.index), max_hold)


def test_no_trades_no_costs():
    df = synth([100] * 60)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df)}, "2024-01-01", "2024-02-29")
    assert res.trades.empty and res.equity.iloc[-1] == pytest.approx(1000.0)


def test_flat_round_trip_loses_fees_and_spread():
    df = synth([100] * 60)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [10])}, "2024-01-01", "2024-02-29")
    t = res.trades.iloc[0]
    assert t.entry_date == df.index[6]                      # signal at close of day 5 -> fill at day 6 open
    assert t.pnl < 0 and t.fees > 0
    assert -t.pnl / (t.qty * 100) == pytest.approx(0.016 + 0.0002, rel=0.05)   # 2x0.8% fee + 2x half-spread


def test_position_size_respects_risk_and_caps():
    df = synth([100] * 60)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [10], stop_frac=0.03)}, "2024-01-01", "2024-02-29",
                limits=limits_with_risk(0.003))
    t = res.trades.iloc[0]
    notional = t.qty * t.entry
    # 0.3% of $1000 / (3% + 1.6% fees + 0.2% slippage) = $62.50 (RiskGate)
    assert notional == pytest.approx(62.5, rel=0.01)
    res2 = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [10], stop_frac=0.001)}, "2024-01-01", "2024-02-29")
    assert res2.trades.iloc[0].qty * res2.trades.iloc[0].entry <= 100.0 + 1e-6    # 10% position cap


def test_gap_below_stop_exits_at_open_not_stop():
    prices = [100] * 20 + [80] * 20
    df = synth(prices)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [], stop_frac=0.05)}, "2024-01-01", "2024-02-09")
    t = res.trades.iloc[0]
    assert t.reason == "stop" and t.exit_date == df.index[20]
    assert t.exit < 80.0                                   # filled at the gapped open (minus costs), not at 95


def test_execution_delay_stress_shifts_fills():
    df = synth([100] * 60)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [10])}, "2024-01-01", "2024-02-29", delay=1)
    assert res.trades.iloc[0].entry_date == df.index[7]


@pytest.mark.skipif(not (R.ROOT / 'user_data/data/kraken/BTC_USD-1d.feather').exists(),
                    reason='historical data not in repo (download with tools/fetch_history.py)')
def test_no_lookahead_real_data_and_family():
    fr = add_features(load_frames())
    params = json.loads(R.SPECS.read_text())["families"]["trend_breakout_v3"]["defaults"]
    full = E.run(fr, FAMILIES["trend_breakout_v3"](fr, params), "2020-01-01", "2021-12-31")
    cut = pd.Timestamp("2021-06-30", tz="UTC")
    trunc_frames = {k: v.loc[:cut].copy() for k, v in load_frames().items()}
    tf = add_features(trunc_frames)
    part = E.run(tf, FAMILIES["trend_breakout_v3"](tf, params), "2020-01-01", "2021-06-30")
    a = full.trades[full.trades.exit_date < cut - pd.Timedelta(days=1)].reset_index(drop=True)
    b = part.trades[part.trades.exit_date < cut - pd.Timedelta(days=1)].reset_index(drop=True)
    pd.testing.assert_frame_equal(a[["pair", "entry_date", "exit_date"]], b[["pair", "entry_date", "exit_date"]])
    assert np.allclose(a.pnl, b.pnl)


def test_tiny_risk_budget_blocks_wide_stop_trades():
    df = synth([100] * 40)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [3], [], stop_frac=0.80)}, "2024-01-01", "2024-02-09",
                limits=limits_with_risk(0.003))
    assert res.trades.empty                     # 0.3% risk / 82% loss-per-dollar = $3.67 < $5 minimum


def test_gap_crash_trips_account_loss_limit():
    prices = [100] * 10 + [35] * 30             # overnight -65% gap jumps every stop
    dfs = {f"C{i}/USD": synth(prices) for i in range(4)}
    sigs = {k: sig(v, [3], [], stop_frac=0.03) for k, v in dfs.items()}
    res = E.run(dfs, sigs, "2024-01-01", "2024-02-09")
    assert any(m in str(ev[1]) for ev in res.events for m in ("HALTED", "WEEKLY_LOCK", "DAILY_LOCK"))
    assert res.equity.min() < 1000 * 0.9        # losses CAN exceed the 10% limit on gaps (documented, D12)


def test_holdout_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "REGISTRY", tmp_path / "reg.jsonl")
    R.check_holdout("squeeze_breakout_v1")
    R.record("squeeze_breakout_v1", {}, "holdout", 1.0, 0, {}, "test")
    with pytest.raises(HoldoutLocked):
        R.check_holdout("squeeze_breakout_v1")


def test_stats_sanity():
    rng = np.random.default_rng(1)
    x = rng.normal(1, 1, 400)
    lo, hi = bootstrap_mean_ci(x)
    assert lo < x.mean() < hi and hi - lo < 0.25
    noise = pd.DataFrame(rng.normal(0, 0.01, (800, 12)))
    assert 0.2 < pbo_cscv(noise) < 0.8                    # pure noise: overfitting ~ coin flip
    r = pd.Series(rng.normal(0.0005, 0.01, 1000))
    assert deflated_sharpe(r, 100, 0.0004)["dsr"] < deflated_sharpe(r, 2, 0.0004)["dsr"]   # more trials -> harder
    mc = monte_carlo_drawdown(rng.normal(1, 10, 100), 1000)
    assert mc["p95"] <= mc["p50"] <= 0

PROTECT = {"breakeven_at": 0.10, "breakeven_stop": 0.018, "trail_at": 0.20, "trail_pct": 0.10}


def test_protect_trailing_locks_in_gain():
    prices = [100] * 7 + [110, 120, 125, 125, 112, 101, 101, 101] + [101] * 10
    df = synth(prices)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [], stop_frac=0.09)}, "2024-01-01", "2024-02-29",
                limits=limits_with_risk(0.01), protect=PROTECT)
    t = res.trades.iloc[0]
    assert t.reason == "protect_stop" and t.pnl > 0
    assert t.exit > 110                        # trailed ~10% below the ~126 peak, not ridden back to 101
    base = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [], stop_frac=0.09)}, "2024-01-01", "2024-02-29",
                 limits=limits_with_risk(0.01))
    assert base.trades.iloc[0].pnl < t.pnl     # without protection the gain is given back


def test_protect_breakeven_prevents_loss_on_gradual_fall():
    prices = [100] * 7 + [112, 112, 108, 104, 100, 96, 92] + [92] * 10
    df = synth(prices)
    res = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [], stop_frac=0.09)}, "2024-01-01", "2024-02-29",
                limits=limits_with_risk(0.01), protect=PROTECT)
    t = res.trades.iloc[0]
    assert t.reason == "protect_stop"
    # synthetic days open at their close, so the fall to 100 arrives as a small gap below the 101.8 stop:
    # sold near break-even (~100) instead of riding down to 92
    assert 99.5 < t.exit < 102 and t.pnl > -3


def test_protect_cannot_beat_an_overnight_gap():
    prices = [100] * 7 + [112, 112, 90] + [90] * 10                    # opens far below the raised stop
    df = synth(prices)
    t = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [], stop_frac=0.09)}, "2024-01-01", "2024-02-29",
              limits=limits_with_risk(0.01), protect=PROTECT).trades.iloc[0]
    assert t.reason == "protect_stop" and t.exit < 90 and t.pnl < 0    # gap risk remains (documented, D12)


# ---------- shorts (PROTOCOL_v6) ----------
def ssig(df, entry_days=(), exit_days=(), stop_frac=0.05, max_hold=None):
    return sig(df, entry_days, exit_days, stop_frac, max_hold) + (-1,)


def test_short_profits_when_price_falls_and_costs_are_charged():
    df = synth([100] * 10 + list(np.linspace(100, 80, 20)) + [80] * 30)
    res = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], [30], stop_frac=0.10)}, "2024-01-01", "2024-02-29",
                short_fee=0.0005)
    t = res.trades.iloc[0]
    assert t.side == "short" and t.entry_date == df.index[6]
    gross = t.qty * (t.entry - t.exit)
    assert t.pnl > 0 and t.pnl == pytest.approx(gross - t.fees, rel=1e-9)
    assert t.fees == pytest.approx(t.qty * t.entry * 0.0005 + t.qty * t.exit * 0.0005, rel=1e-6)
    assert res.equity.iloc[-1] == pytest.approx(1000 + t.pnl, rel=1e-9)


def test_short_stop_above_entry_and_gap_fills_at_open():
    p = [100] * 10 + [130] * 50                      # gap up through the stop on day 10
    df = synth(p)
    res = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], stop_frac=0.10)}, "2024-01-01", "2024-02-29", short_fee=0.0005)
    t = res.trades.iloc[0]
    assert t.reason == "stop" and t.exit_date == df.index[10]
    assert t.exit == pytest.approx(130 * (1 + 0.0001), rel=0.01)   # filled at the gap open, worse than the 110 stop
    assert t.pnl < 0


def test_short_sizing_matches_long_and_uses_no_cash():
    df = synth([100] * 60)
    L3 = limits_with_risk(0.003)
    rl = E.run({"BTC/USD": df}, {"BTC/USD": sig(df, [5], [10], stop_frac=0.03)}, "2024-01-01", "2024-02-29", limits=L3)
    rs = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], [10], stop_frac=0.03)}, "2024-01-01", "2024-02-29", limits=L3)
    nl, ns = rl.trades.iloc[0], rs.trades.iloc[0]
    assert ns.qty * ns.entry == pytest.approx(nl.qty * nl.entry, rel=0.01)   # same RiskGate stake
    assert rs.exposure.max() <= 0.30 + 1e-9


def test_short_funding_cost_reduces_equity():
    df = synth([100] * 60)
    a = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], stop_frac=0.10)}, "2024-01-01", "2024-02-29", short_fee=0.0005)
    b = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], stop_frac=0.10)}, "2024-01-01", "2024-02-29", short_fee=0.0005,
              short_funding_annual=0.10)
    n = a.trades.iloc[0].qty * 100
    held = (a.trades.iloc[0].exit_date - a.trades.iloc[0].entry_date).days + 1
    assert a.equity.iloc[-1] - b.equity.iloc[-1] == pytest.approx(n * 0.10 / 365 * held, rel=0.05)


def test_short_entry_rule_mirrors_long():
    from cqp.research.signals import volume_breakdown_short_v1
    p = [100.0] * 30 + [90.0]
    df = synth(p)
    df.loc[df.index[-1], ["open", "high", "low", "close"]] = [100.0, 100.0, 89.0, 90.0]
    df.loc[df.index[-1], "volume"] = df["volume"].iloc[0] * 3
    df["atr20"] = 1.0; df["btc_regime"] = "BEAR"
    e, x, sf, mh, side = volume_breakdown_short_v1({"X": df}, {"N": 20, "vol_mult": 2.0})["X"]
    assert bool(e.iloc[-1]) and side == -1 and mh == 15


def test_short_funding_series_paid_to_shorts():
    df = synth([100] * 60)
    fs = pd.Series(0.001, index=df.index)                     # 0.1% per day, positive -> shorts receive
    a = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], stop_frac=0.10)}, "2024-01-01", "2024-02-29", short_fee=0.0005)
    b = E.run({"BTC/USD": df}, {"BTC/USD": ssig(df, [5], stop_frac=0.10)}, "2024-01-01", "2024-02-29", short_fee=0.0005,
              short_funding_series={"BTC/USD": fs})
    t = a.trades.iloc[0]
    held = (t.exit_date - t.entry_date).days + 1
    assert b.equity.iloc[-1] - a.equity.iloc[-1] == pytest.approx(t.qty * 100 * 0.001 * held, rel=0.02)


def test_carry_simulator_accrues_funding_and_costs(tmp_path, monkeypatch):
    from cqp.research import carry
    idx = pd.date_range("2024-01-01", periods=42, freq="8h", tz="UTC")       # 14 full days
    pd.DataFrame({"time": idx, "rate": 0.0005}).to_feather(tmp_path / "TST_funding.feather")   # 0.15%/day = 54.75%/yr
    monkeypatch.setattr(carry, "FUND", tmp_path)
    p = {"enter_ann": 0.10, "exit_ann": 0.0, "window_days": 2, "sleeve": 1.0, "spot_fee": 0.008, "perp_fee": 0.0005, "slip": 0.001}
    total, trades, _ = carry.simulate(["TST"], "2024-01-01", "2024-01-14", p, capital=1000.0)
    # enters on day 3 (signal day 2 close), notional 500; earns 0.75/day for 12 days (days 3..14); costs 2 x 500 x 1.05%
    assert len(trades) == 1 and trades.iloc[0].get("open")
    assert total.iloc[-1] == pytest.approx(1000 + 500 * 0.0015 * 12 - 2 * 500 * 0.0105, rel=1e-6)
