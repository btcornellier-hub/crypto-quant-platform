"""trend_breakout_v3 at 2% risk per trade: PAPER bot only (owner decision D28, 2026-12-29).
Best of 15 risk/strategy settings in the 2020-01 -> 2026-11 risk grid (research engine: +962%, max drawdown -35%).
That selection is in-sample: this bot exists to collect live paper evidence. Parameters frozen; any change = new version.

Entry: close above the prior 20-day high AND above its 100-day EMA AND the BTC regime is not BEAR.
Exit:  close below the prior 10-day low, or stop at entry - 2.5 x ATR(20). No time limit.
Size:  RiskGate with this bot's approved override (bot_overrides in config/risk_limits.json):
       2% of equity at risk incl. costs, 20% position cap, 60% exposure cap. Loss limits are account-wide."""
import pandas as pd
from freqtrade.strategy import informative

from cqp.indicators import trend_breakout_signals
from cqp.market.regime import classify_series

from cqp_base import RiskManagedStrategy


class TrendBreakoutV3(RiskManagedStrategy):
    BOT_NAME = "trend-breakout-v3"
    startup_candle_count = 400          # EMA(100) and the regime classifier need a long warm-up
    max_hold_days = None

    @informative("1d", "BTC/USD")
    def populate_indicators_btc(self, df, metadata):
        df["bear"] = [int(r.label == "BEAR") for r in classify_series(df["close"].tolist())]
        return df

    def populate_indicators(self, df, metadata):
        bear = df["btc_usd_bear_1d"] == 1 if "btc_usd_bear_1d" in df else pd.Series(True, index=df.index)
        s = trend_breakout_signals(df, bear)
        df["cqp_entry"], df["cqp_exit"], df["cqp_stop_frac"] = s["tb_entry"], s["tb_exit"], s["tb_stop_frac"]
        return df
