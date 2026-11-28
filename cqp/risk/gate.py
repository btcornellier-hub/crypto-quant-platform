"""RiskGate: deterministic pre-trade checks and position sizing. Standard library only, so it can be
imported inside the Freqtrade container. Every function is pure (no I/O); callers supply the facts.

Design rule: when in doubt, block. Missing or stale information never results in a larger position.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .limits import Limits

# Modes written by the risk supervisor (see supervisor.py)
NORMAL = "NORMAL"
DAILY_LOCK = "DAILY_LOCK"          # daily loss limit hit: no new entries until next UTC day
WEEKLY_LOCK = "WEEKLY_LOCK"        # weekly loss limit hit: no entries; manual resume
HALTED = "HALTED"                  # drawdown limit hit: everything closed; manual resume
CONFIG_LOCK = "CONFIG_LOCK"        # risk limits file changed without approval
RECONCILING = "RECONCILING"        # account state unknown: no entries until reconciled
RESUMING = "RESUMING"              # owner approved a resume; supervisor re-enables entries next cycle
ENTRY_ALLOWED_MODES = {NORMAL}


@dataclass
class EntryContext:
    pair: str
    group: str | None                 # e.g. "meme"; correlated-position grouping
    equity: float                     # account equity, mark-to-market, USD
    open_exposure: float              # USD value of all open positions
    open_positions_in_group: int
    entries_today: int
    entry_price: float
    stop_price: float                 # planned stop; must be below entry (spot long)
    spread_pct: float | None          # (ask-bid)/mid; None = unknown
    volume_24h_usd: float | None      # None = unknown
    data_age_seconds: float | None    # age of the latest price; None = unknown
    move_1h_pct: float | None         # absolute % move over the last hour; None = unknown
    risk_mode: str | None             # from the supervisor state file; None = unreadable
    state_age_seconds: float | None   # age of the supervisor state file
    has_losing_position_in_pair: bool = False


@dataclass
class Decision:
    allowed: bool
    stake_usd: float = 0.0
    reasons: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)


def position_size(equity: float, entry_price: float, stop_price: float, limits: Limits,
                  open_exposure: float = 0.0) -> tuple[float, dict]:
    """USD stake such that a stop-out costs at most risk_per_trade_pct of equity INCLUDING round-trip
    fees and slippage, capped by max position and remaining exposure headroom."""
    a, c = limits.account, limits.costs
    if equity <= 0 or entry_price <= 0 or not (0 < stop_price < entry_price):
        return 0.0, {"error": "invalid equity/entry/stop"}
    stop_dist = (entry_price - stop_price) / entry_price
    loss_per_dollar = stop_dist + 2 * c["fee_per_side"] + c["slippage_allowance"]
    risk_budget = equity * a["risk_per_trade_pct"]
    by_risk = risk_budget / loss_per_dollar
    by_position = equity * a["max_position_pct"]
    by_exposure = max(0.0, equity * a["max_exposure_pct"] - open_exposure)
    stake = max(0.0, min(by_risk, by_position, by_exposure))
    binding = min((("risk", by_risk), ("position_cap", by_position), ("exposure_cap", by_exposure)),
                  key=lambda kv: kv[1])[0]
    return stake, {
        "stop_distance_pct": round(stop_dist * 100, 3),
        "loss_per_dollar_pct": round(loss_per_dollar * 100, 3),
        "risk_budget_usd": round(risk_budget, 2),
        "by_risk": round(by_risk, 2), "by_position": round(by_position, 2),
        "by_exposure": round(by_exposure, 2), "binding_constraint": binding,
    }


def check_entry(ctx: EntryContext, limits: Limits, min_stake_usd: float = 0.0) -> Decision:
    f, sup = limits.filters, limits.supervisor
    reasons: list[str] = []

    # 1. Supervisor state: must be readable, fresh and NORMAL (fail closed)
    if ctx.risk_mode is None or ctx.state_age_seconds is None:
        reasons.append("risk state unreadable")
    elif ctx.state_age_seconds > sup["state_file_max_age_seconds"]:
        reasons.append(f"risk state stale ({ctx.state_age_seconds:.0f}s)")
    elif ctx.risk_mode not in ENTRY_ALLOWED_MODES:
        reasons.append(f"risk mode {ctx.risk_mode}")

    # 2. Frequency, grouping, averaging down
    if ctx.entries_today >= f["max_entries_per_day"]:
        reasons.append("daily entry cap reached")
    if ctx.group and ctx.open_positions_in_group >= f["max_positions_per_group"]:
        reasons.append(f"group '{ctx.group}' position cap reached")
    if ctx.has_losing_position_in_pair and not f["allow_add_to_losing_position"]:
        reasons.append("adding to a losing position is prohibited")

    # 3. Market data quality and conditions (unknown = blocked)
    if ctx.data_age_seconds is None or ctx.data_age_seconds > f["max_data_age_seconds"]:
        reasons.append("price data missing or stale")
    if ctx.spread_pct is None or ctx.spread_pct > f["max_spread_pct"]:
        reasons.append("spread unknown or too wide")
    if ctx.move_1h_pct is None or abs(ctx.move_1h_pct) > f["flash_move_pct_1h"]:
        reasons.append("abnormal 1h move or unknown")

    # 4. Size
    stake, detail = position_size(ctx.equity, ctx.entry_price, ctx.stop_price, limits, ctx.open_exposure)
    if ctx.volume_24h_usd is None:
        reasons.append("24h volume unknown")
    else:
        stake = min(stake, ctx.volume_24h_usd * f["max_pct_of_24h_volume"])
    if stake <= 0 or stake < min_stake_usd:
        reasons.append(f"size below minimum ({stake:.2f} < {min_stake_usd:.2f})")

    if reasons:
        return Decision(False, 0.0, reasons, detail)
    return Decision(True, round(stake, 2), [], detail)
