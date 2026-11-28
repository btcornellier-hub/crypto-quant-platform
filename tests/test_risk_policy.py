from datetime import datetime, timedelta, timezone

import pytest

from cqp.risk import limits as L
from cqp.risk.gate import CONFIG_LOCK, DAILY_LOCK, HALTED, NORMAL, RECONCILING, RESUMING, WEEKLY_LOCK
from cqp.risk.policy import compute_metrics, decide, period_starts

UTC = timezone.utc
MON = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)          # a Monday


@pytest.fixture
def limits():
    return L.load()


def hist(*pts):
    return [(MON + timedelta(hours=h), e) for h, e in pts]


def test_period_starts():
    day, week = period_starts(datetime(2026, 12, 3, 15, 30, tzinfo=UTC))   # Thursday
    assert day == datetime(2026, 12, 3, tzinfo=UTC) and week == MON


def test_metrics_include_unrealized_and_baselines():
    h = hist((0, 1000), (10, 1050), (30, 1020))            # day 2 starts at 1050 (last point before 24h)
    m = compute_metrics(h, MON + timedelta(hours=30))
    assert m.hwm == 1050 and m.week_start == 1000 and m.day_start == 1050
    assert m.drawdown == pytest.approx(1 - 1020 / 1050)


def test_normal_within_limits(limits):
    m = compute_metrics(hist((0, 1000), (5, 990)), MON + timedelta(hours=5))
    out = decide(m, limits, NORMAL, None, MON + timedelta(hours=5))
    assert out.mode == NORMAL and out.actions == []


def test_daily_breach_pauses_then_auto_clears_next_day(limits):
    now = MON + timedelta(hours=5)
    m = compute_metrics(hist((0, 1000), (5, 979)), now)    # -2.1%
    out = decide(m, limits, NORMAL, None, now)
    assert out.mode == DAILY_LOCK and out.actions == ["pause"] and out.new_event
    # intraday recovery does NOT lift the lock
    m2 = compute_metrics(hist((0, 1000), (5, 979), (8, 1000)), now + timedelta(hours=3))
    out2 = decide(m2, limits, DAILY_LOCK, now, now + timedelta(hours=3))
    assert out2.mode == DAILY_LOCK and out2.actions == []
    # next UTC day -> resume
    nxt = MON + timedelta(days=1, hours=1)
    m3 = compute_metrics(hist((0, 1000), (5, 979), (25, 985)), nxt)
    out3 = decide(m3, limits, DAILY_LOCK, now, nxt)
    assert out3.mode == NORMAL and out3.actions == ["resume"]


def test_weekly_breach_latches_and_reduces(limits):
    # lose 1.9%/day for three days: never trips daily, trips weekly on day 3
    pts = [(0, 1000), (23, 981), (24, 981), (47, 962.4), (48, 962.4), (71, 944.1)]
    now = MON + timedelta(hours=71)
    m = compute_metrics(hist(*pts), now)
    out = decide(m, limits, NORMAL, None, now)
    assert out.mode == WEEKLY_LOCK and out.actions == ["pause", "reduce"]
    # stays latched even after recovery and a new week
    later = MON + timedelta(days=8)
    m2 = compute_metrics(hist(*pts, (8 * 24, 1100)), later)
    out2 = decide(m2, limits, WEEKLY_LOCK, now, later)
    assert out2.mode == WEEKLY_LOCK and out2.actions == [] and not out2.new_event


def test_drawdown_halts_and_exits_all(limits):
    now = MON + timedelta(days=3)
    pts = [(0, 1000), (24, 1100), (48, 1080), (72, 989)]   # 10.1% below the 1100 peak
    m = compute_metrics(hist(*pts), now)
    out = decide(m, limits, NORMAL, None, now)
    assert out.mode == HALTED and out.actions == ["pause", "exit_all"]


def test_escalation_from_weekly_to_halted(limits):
    now = MON + timedelta(days=4)
    m = compute_metrics(hist((0, 1000), (96, 899)), now)
    out = decide(m, limits, WEEKLY_LOCK, now - timedelta(days=1), now)
    assert out.mode == HALTED and "exit_all" in out.actions and out.new_event


def test_resume_resets_baselines(limits):
    halted_at = MON + timedelta(days=2)
    resumed = halted_at + timedelta(hours=1)
    pts = hist((0, 1000), (48, 890), (49, 890), (50, 885))
    m = compute_metrics(pts, MON + timedelta(hours=50), reset_at=resumed)
    assert m.hwm == 890 and m.drawdown == pytest.approx(1 - 885 / 890)
    out = decide(m, limits, RESUMING, resumed, MON + timedelta(hours=50))
    assert out.mode == NORMAL and out.actions == ["resume"]


def test_config_and_data_problems_block_without_trading_actions(limits):
    now = MON + timedelta(hours=2)
    m = compute_metrics(hist((0, 1000), (2, 1000)), now)
    assert decide(m, limits, NORMAL, None, now, config_ok=False).mode == CONFIG_LOCK
    out = decide(m, limits, NORMAL, None, now, data_ok=False)
    assert out.mode == RECONCILING and out.actions == ["pause"]


def test_loss_takes_precedence_over_config_problem(limits):
    now = MON + timedelta(hours=2)
    m = compute_metrics(hist((0, 1000), (2, 970)), now)
    assert decide(m, limits, NORMAL, None, now, config_ok=False).mode == DAILY_LOCK
