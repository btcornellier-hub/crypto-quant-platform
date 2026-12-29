import copy
import json

import pytest

from cqp.risk import limits as L
from cqp.risk.gate import (CONFIG_LOCK, DAILY_LOCK, HALTED, NORMAL, RECONCILING, EntryContext,
                           check_entry, position_size)


def with_risk(risk):
    base = L.load()
    raw = copy.deepcopy(base.raw)
    raw["account"]["risk_per_trade_pct"] = risk
    return L.Limits(raw=raw, sha256="test")


@pytest.fixture
def limits():
    """Math tests use the v1 risk value (0.3%) so the hand-computed numbers stay readable."""
    return with_risk(0.003)


def ctx(**kw):
    base = dict(pair="BTC/USD", group=None, equity=1000.0, open_exposure=0.0, open_positions_in_group=0,
                entries_today=0, entry_price=100.0, stop_price=97.0, spread_pct=0.0005,
                volume_24h_usd=50_000_000, data_age_seconds=10, move_1h_pct=0.01,
                risk_mode=NORMAL, state_age_seconds=30)
    base.update(kw)
    return EntryContext(**base)


# ---------- approved limits file ----------
def test_limits_file_matches_owner_decisions_d11_d20_d22_d28():
    lim = L.load()
    a = lim.account
    assert (a["max_position_pct"], a["max_exposure_pct"], a["risk_per_trade_pct"]) == (0.10, 0.30, 0.01)
    assert (a["daily_loss_pct"], a["weekly_loss_pct"], a["max_drawdown_pct"]) == (0.02, 0.05, 0.10)
    assert lim.raw["version"] == 4
    ov = {k: v for k, v in lim.raw["bot_overrides"].items() if not k.startswith("$")}
    assert ov == {"trend-breakout-v3": {"risk_per_trade_pct": 0.02, "max_position_pct": 0.20, "max_exposure_pct": 0.60}}


def test_v2_risk_sizing():
    # 0.75% of $1000 / (3% stop + 1.8% costs) = $156.25 -> capped at the 10% position limit ($100)
    stake, d = position_size(1000, 100, 97, with_risk(0.0075))
    assert stake == pytest.approx(100.0) and d["binding_constraint"] == "position_cap"


def test_approved_file_matches_owner_decision_d11(limits):
    a = limits.account
    assert (a["max_position_pct"], a["max_exposure_pct"], a["risk_per_trade_pct"]) == (0.10, 0.30, 0.003)
    assert (a["daily_loss_pct"], a["weekly_loss_pct"], a["max_drawdown_pct"]) == (0.02, 0.05, 0.10)
    assert limits.filters["allow_add_to_losing_position"] is False


@pytest.mark.parametrize("path,value", [
    (("account", "max_exposure_pct"), 1.5),        # leverage
    (("account", "max_position_pct"), 0.5),        # above hard ceiling
    (("account", "daily_loss_pct"), 0.0),
    (("account", "max_position_pct"), 0.40),
    (("entry_filters", "allow_add_to_losing_position"), True),   # martingale / averaging down
    (("costs", "fee_per_side"), -0.01),
])
def test_invalid_limits_rejected(limits, path, value):
    raw = copy.deepcopy(limits.raw)
    raw[path[0]][path[1]] = value
    with pytest.raises(L.LimitsError):
        L.validate(raw)


def test_hash_changes_when_file_changes(tmp_path, limits):
    p = tmp_path / "l.json"
    p.write_text(json.dumps(limits.raw))
    h1 = L.load(p).sha256
    raw = copy.deepcopy(limits.raw); raw["account"]["max_position_pct"] = 0.09
    p.write_text(json.dumps(raw))
    assert L.load(p).sha256 != h1


# ---------- sizing ----------
def test_sizing_includes_fees_and_slippage(limits):
    # 3% stop + 2*0.8% fees + 0.2% slippage = 4.8% loss per dollar -> 0.3% of 1000 / 4.8% = 62.50
    stake, d = position_size(1000, 100, 97, limits)
    assert stake == pytest.approx(62.5, rel=1e-6)
    assert d["binding_constraint"] == "risk"
    # worst-case loss at the stop equals the risk budget
    assert stake * 0.048 == pytest.approx(3.0)


def test_sizing_capped_by_position_limit(limits):
    stake, d = position_size(1000, 100, 99.9, limits)     # tiny stop would allow a huge position
    assert stake == pytest.approx(100.0) and d["binding_constraint"] == "position_cap"


def test_sizing_capped_by_exposure_headroom(limits):
    stake, d = position_size(1000, 100, 99.9, limits, open_exposure=260)
    assert stake == pytest.approx(40.0) and d["binding_constraint"] == "exposure_cap"
    assert position_size(1000, 100, 99.9, limits, open_exposure=300)[0] == 0


@pytest.mark.parametrize("entry,stop", [(100, 100), (100, 101), (100, 0), (0, 0)])
def test_sizing_rejects_invalid_stops(limits, entry, stop):
    assert position_size(1000, entry, stop, limits)[0] == 0


# ---------- entry checks (fail closed) ----------
def test_clean_entry_allowed(limits):
    d = check_entry(ctx(), limits, min_stake_usd=5)
    assert d.allowed and d.stake_usd == pytest.approx(62.5)


@pytest.mark.parametrize("override,reason_fragment", [
    (dict(risk_mode=None, state_age_seconds=None), "unreadable"),
    (dict(state_age_seconds=999), "stale"),
    (dict(risk_mode=DAILY_LOCK), "DAILY_LOCK"),
    (dict(risk_mode=HALTED), "HALTED"),
    (dict(risk_mode=CONFIG_LOCK), "CONFIG_LOCK"),
    (dict(risk_mode=RECONCILING), "RECONCILING"),
    (dict(entries_today=6), "entry cap"),
    (dict(group="meme", open_positions_in_group=3), "group"),
    (dict(has_losing_position_in_pair=True), "losing position"),
    (dict(data_age_seconds=None), "stale"),
    (dict(data_age_seconds=301), "stale"),
    (dict(spread_pct=None), "spread"),
    (dict(spread_pct=0.01), "spread"),
    (dict(move_1h_pct=0.2), "1h move"),
    (dict(move_1h_pct=None), "1h move"),
    (dict(volume_24h_usd=None), "volume unknown"),
    (dict(open_exposure=300), "below minimum"),
])
def test_entry_blocked(limits, override, reason_fragment):
    d = check_entry(ctx(**override), limits, min_stake_usd=5)
    assert not d.allowed and d.stake_usd == 0
    assert any(reason_fragment in r for r in d.reasons), d.reasons


def test_liquidity_caps_size(limits):
    d = check_entry(ctx(volume_24h_usd=4000), limits)       # 0.5% of $4,000 = $20
    assert d.allowed and d.stake_usd == pytest.approx(20.0)


def test_bot_registry_loads_with_metadata_and_unknown_fields(tmp_path, monkeypatch):
    import json as _j
    from cqp.risk import supervisor as S
    reg = _j.loads((L.DEFAULT_PATH.parent / "bots.json").read_text())
    reg[0]["some_future_field"] = 1
    f = tmp_path / "bots.json"; f.write_text(_j.dumps(reg))
    monkeypatch.setattr(S, "BOTS_FILE", f)
    bots = S.load_bots()
    assert {b.name for b in bots} == {"v2-reference", "volume-breakout-v1", "trend-breakout-v3"}   # live bot inactive
    assert next(b for b in bots if b.name == "volume-breakout-v1").enforcement == "enforce"
