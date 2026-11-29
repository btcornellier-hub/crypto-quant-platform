"""volume_breakout_v1: passed PROTOCOL_v2 (holdout) and PROTOCOL_v3 (13 unseen coins). Deployed as v1.1:
same rules, 23-coin universe (user_data/config.vb.json), 1% risk per trade (limits v3).
Paper challenger only. Parameters are frozen (strategies/specs.json defaults); any change = new version.

Entry: close above the prior 20-day high, volume > 2x its 20-day average, close in the top 25% of the day's range.
Exit:  close below the prior 10-day low, or 15 days held, or stop at entry - 2 x ATR(20).
Size:  RiskGate (1% of equity at risk incl. costs, 10% position cap, 30% exposure cap; limits v3)."""
from cqp.indicators import volume_breakout_signals

from cqp_base import RiskManagedStrategy


class VolumeBreakoutV1(RiskManagedStrategy):
    BOT_NAME = "volume-breakout-v1"
    startup_candle_count = 60
    max_hold_days = 15

    def populate_indicators(self, df, metadata):
        s = volume_breakout_signals(df, N=20, vol_mult=2.0)
        df["cqp_entry"], df["cqp_exit"], df["cqp_stop_frac"] = s["vb_entry"], s["vb_exit"], s["vb_stop_frac"]
        return df
