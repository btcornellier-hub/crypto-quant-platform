"""RiskManagedStrategy: every new strategy inherits this. Sizing and entry approval go through
cqp.risk.gate (the owner-approved limits), using the risk supervisor's and market monitor's state files.
Subclasses only define signals (columns cqp_entry, cqp_exit, cqp_stop_frac) and optional max_hold_days.

Fail-closed: in dry-run/live, if the supervisor or market state is missing or stale, entries are refused.
In backtests the state files don't exist, so only sizing, frequency and group limits are applied."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy, stoploss_from_open

from cqp.risk import limits as cqp_limits
from cqp.risk.gate import EntryContext, check_entry, position_size
from cqp.risk.live import live_entry_check
from cqp.risk.statefile import read_state

log = logging.getLogger(__name__)


def _first_existing(*paths: str) -> Path:
    for p in paths:
        if p and Path(p).exists():
            return Path(p)
    raise FileNotFoundError(paths)


_REPO = Path(__file__).resolve().parents[2]
LIMITS_FILE = _first_existing(os.environ.get("CQP_LIMITS_FILE", ""), "/freqtrade/cqp_config/risk_limits.json",
                              str(_REPO / "config" / "risk_limits.json"))
UNIVERSE_FILE = _first_existing(os.environ.get("CQP_UNIVERSE_FILE", ""), "/freqtrade/cqp_config/universe.json",
                                str(_REPO / "config" / "universe.json"))
STATE_DIR = Path(os.environ.get("CQP_STATE_DIR", "/freqtrade/risk_state"))
MIN_STAKE_USD = 5.0


class RiskManagedStrategy(IStrategy):
    INTERFACE_VERSION = 3
    BOT_NAME = "unnamed"            # must match config/bots.json 'name'
    timeframe = "1d"
    can_short = False
    stoploss = -0.99                # backstop only; the real stop is set per trade from cqp_stop_frac
    use_custom_stoploss = True
    minimal_roi = {"0": 100}
    use_exit_signal = True
    process_only_new_candles = True
    position_adjustment_enable = False
    max_hold_days: int | None = None

    def bot_start(self, **kwargs) -> None:
        # state-file name: per-bot config ("cqp_bot_name") so the same strategy can run as paper and live bots
        self.cqp_name = self.config.get("cqp_bot_name", self.BOT_NAME)
        # approved limits, with this bot's approved sizing overrides (bot_overrides in risk_limits.json) applied
        self.cqp_limits = cqp_limits.load(LIMITS_FILE).for_bot(self.cqp_name)
        self.cqp_groups = {p["pair"]: p["group"] for p in json.loads(UNIVERSE_FILE.read_text())["pairs"]}

    def _group(self, pair: str) -> str:
        """Base universe groups, plus monthly dynamic additions (decision D24); unknown coins count as 'alt'."""
        if pair not in self.cqp_groups:
            try:
                for c in json.loads((STATE_DIR / "universe.dynamic.json").read_text()).get("meta", []):
                    self.cqp_groups.setdefault(c["pair"], c.get("group", "alt"))
            except Exception:
                pass
        return self.cqp_groups.get(pair, "alt")

    # ---------- helpers ----------
    def _live(self) -> bool:
        return self.dp.runmode.value in ("dry_run", "live")

    def _last_signal_row(self, pair: str):
        df, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        return None if df is None or df.empty else df.iloc[-1]

    def _open_trades(self):
        return Trade.get_trades_proxy(is_open=True)

    # ---------- sizing ----------
    def custom_stake_amount(self, pair, current_time, current_rate, proposed_stake, min_stake, max_stake,
                            leverage, entry_tag, side, **kwargs) -> float:
        row = self._last_signal_row(pair)
        if row is None or not (0 < float(row.get("cqp_stop_frac", 0) or 0) < 0.9):
            log.info("%s: no valid stop distance yet (data not analyzed); not sizing", pair)
            return 0.0
        equity = self.wallets.get_total_stake_amount()
        exposure = sum(t.stake_amount for t in self._open_trades())
        stop_price = current_rate * (1 - float(row["cqp_stop_frac"]))
        stake, detail = position_size(equity, current_rate, stop_price, self.cqp_limits, exposure)
        stake = min(stake, max_stake)
        if stake < max(MIN_STAKE_USD, min_stake or 0):
            log.info("%s: size %.2f below minimum (%s)", pair, stake, detail.get("binding_constraint"))
            return 0.0
        return stake

    # ---------- approval ----------
    def confirm_trade_entry(self, pair, order_type, amount, rate, time_in_force, current_time, entry_tag, side,
                            **kwargs) -> bool:
        opens = self._open_trades()
        day0 = current_time.replace(hour=0, minute=0, second=0, microsecond=0)
        entries_today = sum(1 for t in Trade.get_trades_proxy() if t.open_date_utc >= day0)
        group = self._group(pair)
        in_group = sum(1 for t in opens if self._group(t.pair) == group)
        if entries_today >= self.cqp_limits.filters["max_entries_per_day"]:
            log.info("%s: entry refused: daily entry cap", pair)
            return False
        if group == "meme" and in_group >= self.cqp_limits.filters["max_positions_per_group"]:
            log.info("%s: entry refused: meme group cap", pair)
            return False
        if not self._live():
            return True                     # backtest: sizing + frequency/group limits only
        mode, age, payload = read_state(STATE_DIR / f"{self.cqp_name}.json")
        ok, why = live_entry_check(bool(self.config.get("dry_run", True)), payload,
                                   self.config.get("available_capital"))
        if not ok:
            log.info("%s: entry refused: %s", pair, why)
            return False
        mkt_mode, mkt_age, mkt = read_state(STATE_DIR / "market.json")
        m = (mkt.get("pairs") or {}).get(pair, {}) if mkt_mode == "OK" else {}
        row = self._last_signal_row(pair)
        stop_frac = float(row["cqp_stop_frac"]) if row is not None else 0.0
        ctx = EntryContext(
            pair=pair, group=group, equity=self.wallets.get_total_stake_amount(),
            open_exposure=sum(t.stake_amount for t in opens), open_positions_in_group=in_group,
            entries_today=entries_today, entry_price=rate, stop_price=rate * (1 - stop_frac),
            spread_pct=m.get("spread_pct"), volume_24h_usd=m.get("volume_24h_usd"),
            data_age_seconds=(m.get("data_age_s") or 0) + (mkt_age or 0) if m else None,
            move_1h_pct=m.get("move_1h_pct") if m.get("move_1h_pct") is not None else (0.0 if m else None),
            risk_mode=mode, state_age_seconds=age)
        if m.get("blocking"):
            log.info("%s: entry refused, market data problems %s", pair, m["blocking"])
            return False
        decision = check_entry(ctx, self.cqp_limits, MIN_STAKE_USD)
        if not decision.allowed:
            log.info("%s: entry refused by RiskGate: %s", pair, "; ".join(decision.reasons))
        return decision.allowed

    # ---------- stops and exits ----------
    def order_filled(self, pair, trade, order, current_time, **kwargs) -> None:
        if order.ft_order_side == trade.entry_side and trade.get_custom_data("stop_frac") is None:
            row = self._last_signal_row(pair)
            if row is not None:
                trade.set_custom_data("stop_frac", float(row["cqp_stop_frac"]))

    def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, after_fill, **kwargs):
        sf = trade.get_custom_data("stop_frac")
        if sf is None:
            return None
        return stoploss_from_open(-float(sf), current_profit, is_short=trade.is_short, leverage=trade.leverage)

    def custom_exit(self, pair, trade, current_time: datetime, current_rate, current_profit, **kwargs):
        if self.max_hold_days and current_time - trade.open_date_utc >= timedelta(days=self.max_hold_days):
            return "time"
        return None

    # ---------- signals from subclass columns ----------
    def populate_entry_trend(self, df, metadata):
        df.loc[df["cqp_entry"].fillna(False) & (df["volume"] > 0), "enter_long"] = 1
        return df

    def populate_exit_trend(self, df, metadata):
        df.loc[df["cqp_exit"].fillna(False), "exit_long"] = 1
        return df
