"""NOT ADOPTED (2026-12-28): passed PROTOCOL_v5 in the daily research engine (+183% vs +101%) but was clearly worse in the
higher-fidelity Freqtrade check (+53% vs +90%, profit factor 1.40 vs 1.84). Kept for the record.
volume_breakout v1.3 = v1.1 with a 10-day breakout window and a 1.5x volume requirement (PROTOCOL_v5, variant C).
Both settings come from the original pre-registered sensitivity grid. Exits, stops, 15-day limit, RiskGate sizing,
23-coin universe and all risk limits are unchanged. Paper challenger; parameters frozen."""
from cqp.indicators import volume_breakout_signals

from VolumeBreakoutV1 import VolumeBreakoutV1


class VolumeBreakoutV1_3(VolumeBreakoutV1):
    BOT_NAME = "volume-breakout-v1"          # same risk-engine identity (config cqp_bot_name decides)

    def populate_indicators(self, df, metadata):
        s = volume_breakout_signals(df, N=10, vol_mult=1.5)
        df["cqp_entry"], df["cqp_exit"], df["cqp_stop_frac"] = s["vb_entry"], s["vb_exit"], s["vb_stop_frac"]
        return df
