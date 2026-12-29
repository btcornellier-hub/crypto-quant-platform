"""volume_breakout v1.4 candidate (PROTOCOL_v7): v1.1 signals/exits/stops/sizing with MAKER entries:
buy limit rests ENTRY_OFFSET (0.25%) below the proposed price for up to 24h (config.vb.json unfilledtimeout); unfilled =
trade skipped. Exits are unchanged (instant). Passed PROTOCOL_v7: +94.1% vs +90.3% (2023-01 -> 2026-11, all exits taker).
Deployed to the PAPER challenger 2026-12-29 (owner decision D29), replacing v1.1. Parameters frozen."""
import os

from VolumeBreakoutV1 import VolumeBreakoutV1


class VolumeBreakoutV1_4(VolumeBreakoutV1):
    ENTRY_OFFSET = float(os.environ.get("CQP_ENTRY_OFFSET", "0.0025"))

    def custom_entry_price(self, pair, trade, current_time, proposed_rate, entry_tag, side, **kwargs):
        return proposed_rate * (1 - self.ENTRY_OFFSET)
