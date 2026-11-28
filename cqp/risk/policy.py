"""Account-level loss policy: a pure state machine. Given equity history and the current latch,
decide the risk mode and which one-time actions are due. No I/O here; supervisor.py does that.

Approved procedures (D11):
  daily loss  >= daily_loss_pct  -> DAILY_LOCK: block new entries; auto-clears at the next UTC day
  weekly loss >= weekly_loss_pct -> WEEKLY_LOCK: block entries + reduce each open position by
                                    weekly_breach_reduce_fraction (once); manual resume with code
  drawdown    >= max_drawdown_pct-> HALTED: exit all positions (once); manual resume with code
Severity order: HALTED > WEEKLY_LOCK > DAILY_LOCK. Latched modes never clear automatically.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .gate import CONFIG_LOCK, DAILY_LOCK, HALTED, NORMAL, RECONCILING, RESUMING, WEEKLY_LOCK
from .limits import Limits

LATCHED = {WEEKLY_LOCK, HALTED}
SEVERITY = {NORMAL: 0, RESUMING: 0, RECONCILING: 1, CONFIG_LOCK: 1, DAILY_LOCK: 2, WEEKLY_LOCK: 3, HALTED: 4}


@dataclass
class Metrics:
    equity: float
    hwm: float
    day_start: float
    week_start: float

    @property
    def drawdown(self) -> float:
        return 0.0 if self.hwm <= 0 else max(0.0, 1 - self.equity / self.hwm)

    @property
    def daily_loss(self) -> float:
        return 0.0 if self.day_start <= 0 else max(0.0, 1 - self.equity / self.day_start)

    @property
    def weekly_loss(self) -> float:
        return 0.0 if self.week_start <= 0 else max(0.0, 1 - self.equity / self.week_start)


@dataclass
class Outcome:
    mode: str
    reason: str
    new_event: bool                       # mode became more severe -> alert + actions
    actions: list[str] = field(default_factory=list)   # "pause", "resume", "reduce", "exit_all"


def period_starts(now: datetime) -> tuple[datetime, datetime]:
    now = now.astimezone(timezone.utc)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=day.weekday())          # Monday 00:00 UTC
    return day, week


def compute_metrics(history: list[tuple[datetime, float]], now: datetime,
                    reset_at: datetime | None = None, hwm: float | None = None) -> Metrics:
    """history: (timestamp, equity) ascending, must include the latest point.
    reset_at: time of the last owner-approved resume. Baselines (high-water mark, day start, week
    start) restart from that moment, so an approved resume isn't immediately re-tripped by the
    loss that caused the lock. Every resume is logged in the audit trail."""
    if not history:
        raise ValueError("no equity history")
    day0, week0 = period_starts(now)
    if reset_at is not None:
        day0, week0 = max(day0, reset_at), max(week0, reset_at)
    equity = history[-1][1]

    def first_at_or_after(t0: datetime) -> float:
        before = [e for t, e in history if t <= t0]
        if before:
            return before[-1]                      # equity at the boundary
        return next(e for t, e in history if t >= t0)

    pts = [e for t, e in history if reset_at is None or t >= reset_at] or [equity]
    peak = max(max(pts), hwm if hwm is not None else 0.0, equity)
    return Metrics(equity=equity, hwm=peak, day_start=first_at_or_after(day0),
                   week_start=first_at_or_after(week0))


def decide(m: Metrics, limits: Limits, current_mode: str, mode_since: datetime | None,
           now: datetime, config_ok: bool = True, data_ok: bool = True) -> Outcome:
    a = limits.account
    if m.drawdown >= a["max_drawdown_pct"]:
        target, why = HALTED, f"drawdown {m.drawdown:.2%} >= {a['max_drawdown_pct']:.0%}"
    elif m.weekly_loss >= a["weekly_loss_pct"]:
        target, why = WEEKLY_LOCK, f"weekly loss {m.weekly_loss:.2%} >= {a['weekly_loss_pct']:.0%}"
    elif m.daily_loss >= a["daily_loss_pct"]:
        target, why = DAILY_LOCK, f"daily loss {m.daily_loss:.2%} >= {a['daily_loss_pct']:.0%}"
    elif not config_ok:
        target, why = CONFIG_LOCK, "risk limits file differs from the approved version"
    elif not data_ok:
        target, why = RECONCILING, "account state could not be verified"
    else:
        target, why = NORMAL, "within limits"

    # Latched modes persist until a manual, code-verified resume (handled outside this function)
    if current_mode in LATCHED and SEVERITY[current_mode] >= SEVERITY[target]:
        return Outcome(current_mode, f"latched since {mode_since:%Y-%m-%d %H:%M} UTC" if mode_since
                       else "latched", new_event=False)

    # A daily lock lasts for the rest of the UTC day even if equity recovers intraday
    if current_mode == DAILY_LOCK and target in (NORMAL, RECONCILING, CONFIG_LOCK) and mode_since:
        day0, _ = period_starts(now)
        if mode_since >= day0:
            return Outcome(DAILY_LOCK, "daily lock holds until 00:00 UTC", new_event=False)

    new_event = SEVERITY[target] > SEVERITY.get(current_mode, 0) or (
        target != current_mode and target in LATCHED)
    actions: list[str] = []
    if target == NORMAL and current_mode != NORMAL:
        actions.append("resume")
    elif target != NORMAL and new_event:
        actions.append("pause")
        if target == WEEKLY_LOCK:
            actions.append("reduce")
        if target == HALTED:
            actions.append("exit_all")
    return Outcome(target, why, new_event, actions)
