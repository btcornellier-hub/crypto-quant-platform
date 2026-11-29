"""REJECTED 2026-11-29 (PROTOCOL_v4 sanity check failed: engine +6% vs +101%; Freqtrade -22% vs +68%). NOT DEPLOYED.
Kept for the record. volume_breakout v1.2 = v1.1 + gain protection (strategies/PROTOCOL_v4.md).
- Break-even: once the price has reached +10% above entry, stop >= entry + 1.8% (fees + slippage).
- Trailing: once the price has reached +20%, stop >= 10% below the highest price since entry.
Everything else (entries, initial 2xATR stop, 10-day-low exit, 15-day limit, RiskGate sizing) is identical to v1.1."""
from freqtrade.strategy import stoploss_from_absolute

from VolumeBreakoutV1 import VolumeBreakoutV1

BREAKEVEN_AT, BREAKEVEN_STOP, TRAIL_AT, TRAIL_PCT = 0.10, 0.018, 0.20, 0.10


class VolumeBreakoutV1_2(VolumeBreakoutV1):
    BOT_NAME = "volume-breakout-v1.2"

    def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, after_fill, **kwargs):
        sf = trade.get_custom_data("stop_frac")
        if sf is None:
            return None
        open_rate = trade.open_rate
        peak = max(trade.max_rate or open_rate, current_rate)
        stop = open_rate * (1 - float(sf))                          # initial stop (as v1.1)
        gain = peak / open_rate - 1
        if gain >= BREAKEVEN_AT:
            stop = max(stop, open_rate * (1 + BREAKEVEN_STOP))
        if gain >= TRAIL_AT:
            stop = max(stop, peak * (1 - TRAIL_PCT))
        return stoploss_from_absolute(stop, current_rate, is_short=trade.is_short, leverage=trade.leverage)
