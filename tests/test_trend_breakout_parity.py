import numpy as np
import pandas as pd

from cqp.indicators import trend_breakout_signals
from cqp.market.regime import classify_series
from cqp.research.signals import _breakout


def frame(seed, n=500):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.03, n)))
    idx = pd.date_range("2022-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"open": c * (1 + rng.normal(0, .005, n)), "high": c * 1.02, "low": c * 0.98, "close": c,
                         "volume": 1e6}, index=idx)


def test_bot_signals_match_research_family():
    from cqp.indicators import atr
    btc, coin = frame(1), frame(2)
    labels = pd.Series([r.label for r in classify_series(btc["close"].tolist())], index=btc.index)
    research = coin.assign(btc_regime=labels, atr20=atr(coin, 20))
    e, x, sf, _ = _breakout(research, 20, 10, 100, 2.5, True)
    bot = trend_breakout_signals(coin, labels == "BEAR")
    assert e.sum() > 5 and (bot["tb_entry"] == e).all()
    assert (bot["tb_exit"] == x).all()
    pd.testing.assert_series_equal(bot["tb_stop_frac"], sf, check_names=False)


def test_unknown_btc_regime_blocks_entries():
    coin = frame(3)
    bot = trend_breakout_signals(coin, pd.Series(np.nan, index=coin.index))
    assert not bot["tb_entry"].any()
