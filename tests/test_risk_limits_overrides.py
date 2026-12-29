import copy
import json

import pytest

from cqp.risk import limits as L


def base():
    return json.loads(open(L.DEFAULT_PATH).read())


def test_repo_limits_valid_and_override_applies_to_named_bot_only():
    lim = L.load()
    tb = lim.for_bot("trend-breakout-v3")
    assert tb.account["risk_per_trade_pct"] == 0.02 and tb.account["max_position_pct"] == 0.20
    assert tb.account["max_exposure_pct"] == 0.60
    assert tb.account["max_drawdown_pct"] == lim.account["max_drawdown_pct"]          # loss limits unchanged
    assert tb.sha256 == lim.sha256
    vb = lim.for_bot("volume-breakout-v1")
    assert vb is lim and vb.account["risk_per_trade_pct"] == 0.01


@pytest.mark.parametrize("ov, msg", [
    ({"max_drawdown_pct": 0.5}, "only sizing keys"),
    ({"daily_loss_pct": 0.05}, "only sizing keys"),
    ({"risk_per_trade_pct": 0.03}, "must be in"),
    ({"max_position_pct": 0.30}, "must be in"),
    ({"max_exposure_pct": 1.5}, "must be in"),
    ({"max_position_pct": 0.25, "max_exposure_pct": 0.2}, "cannot exceed"),
    ({}, "non-empty"),
])
def test_overrides_rejected(ov, msg):
    raw = base()
    raw["bot_overrides"] = {"x": ov}
    with pytest.raises(L.LimitsError, match=msg):
        L.validate(raw)


def test_position_size_uses_override():
    from cqp.risk.gate import position_size
    lim = L.load()
    s1, _ = position_size(1000, 100, 91, lim, 0)
    s2, _ = position_size(1000, 100, 91, lim.for_bot("trend-breakout-v3"), 0)
    assert s1 == pytest.approx(10 / (0.09 + 0.018), rel=0.02)
    assert s2 == pytest.approx(2 * s1, rel=0.02)
