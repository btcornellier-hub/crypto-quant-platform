"""volume_breakout v1.4 candidate (PROTOCOL_v7): v1.1 signals/exits/stops/sizing with MAKER entries:
buy limit rests at entry-day open x (1 - ENTRY_OFFSET) for up to 24h; unfilled = trade skipped.
Research candidate; not deployed."""
import os

from VolumeBreakoutV1 import VolumeBreakoutV1


class VolumeBreakoutV1_4(VolumeBreakoutV1):
    ENTRY_OFFSET = float(os.environ.get("CQP_ENTRY_OFFSET", "0.0025"))

    def custom_entry_price(self, pair, trade, current_time, proposed_rate, entry_tag, side, **kwargs):
        return proposed_rate * (1 - self.ENTRY_OFFSET)
