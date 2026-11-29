import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest

from cqp import db
from cqp.execution.simulator import Book, limit_order, market_order, round_trip_cost
from cqp.market import monitor as mon_mod
from cqp.market.quality import assess, blocking_flags
from cqp.market.regime import classify_series
from cqp.market.sources import (Quote, parse_coinbase_ticker, parse_iso_utc, parse_kraken_assetpairs,
                                parse_kraken_ticker)
from cqp.risk.reconcile import reconcile

FX = Path(__file__).parent / "fixtures"
UNIVERSE = json.loads((Path(__file__).parents[1] / "config" / "universe.json").read_text())


def q(source="kraken", bid=100.0, ask=100.1, fetched=1000.0, exch=None, vol=1e7, pair="BTC/USD"):
    return Quote(source, pair, bid, ask, (bid + ask) / 2, vol, exch, fetched)


# ---------- parsing (recorded real responses, 2026-11-28) ----------
def test_parse_kraken_ticker_fixture():
    key_to_pair = {"XXBTZUSD": "BTC/USD", "XDGUSD": "DOGE/USD"}
    out = parse_kraken_ticker(json.loads((FX / "kr_ticker.json").read_text()), key_to_pair, 1.0)
    btc = out["BTC/USD"]
    assert btc.bid == 59289.0 and btc.ask == 59289.1 and btc.volume_24h_usd > 1e8
    assert 0 <= btc.spread_pct < 0.0001 and set(out) == {"BTC/USD", "DOGE/USD"}


def test_parse_kraken_assetpairs_has_minimums_for_universe():
    info = parse_kraken_assetpairs(json.loads((FX / "kr_assetpairs.json").read_text()))
    alts = {v["altname"] for v in info.values()}
    assert {p["kraken"] for p in UNIVERSE["pairs"]} <= alts
    btc = next(v for v in info.values() if v["altname"] == "XBTUSD")
    assert btc["ordermin"] == 0.00006 and btc["costmin"] == 0.5


def test_coinbase_products_cover_universe():
    ids = {p["id"] for p in json.loads((FX / "cb_products.json").read_text())}
    assert {p["coinbase"] for p in UNIVERSE["pairs"]} <= ids


def test_parse_coinbase_ticker_and_timestamps():
    t = parse_coinbase_ticker(json.loads((FX / "cb_btc_ticker.json").read_text()), "BTC/USD", 2.0)
    assert t.bid == 59279.87 and t.exchange_ts == pytest.approx(parse_iso_utc("2026-11-28T19:52:36.251139Z"))
    assert parse_iso_utc("2026-11-28T19:52:36Z") == datetime(2026, 11, 28, 19, 52, 36, tzinfo=timezone.utc).timestamp()


# ---------- data quality ----------
def test_quality_clean():
    r = assess("BTC/USD", q(), q("coinbase", 100.02, 100.08), 99.0, 1010.0, 1000.0)
    assert r.ok and r.move_1h_pct == pytest.approx(100.05 / 99 - 1)


@pytest.mark.parametrize("kw,flag", [
    (dict(kraken=None), "kraken_missing"),
    (dict(kraken=q(fetched=0.0)), "stale"),
    (dict(kraken=q(bid=101, ask=100)), "crossed_or_invalid_book"),
    (dict(kraken=q(bid=100, ask=101)), "wide_spread"),
    (dict(coinbase=q("coinbase", 102, 102.1)), "cross_source_deviation"),
    (dict(coinbase=None), "no_cross_check"),
    (dict(mid=80.0), "flash_move"),
])
def test_quality_flags(kw, flag):
    args = dict(kraken=q(), coinbase=q("coinbase", 100.02, 100.08), mid=99.0)
    args.update(kw)
    r = assess("BTC/USD", args["kraken"], args["coinbase"], args["mid"], 1000.0 + 10, 1000.0 if args["kraken"] else None)
    assert flag in r.flags


def test_wide_spread_and_missing_cross_check_do_not_block_by_themselves():
    r = assess("BTC/USD", q(bid=100, ask=101), None, None, 1001.0, 1000.0)
    assert set(r.flags) == {"wide_spread", "no_cross_check"} and blocking_flags(r) == []


# ---------- regime v0 ----------
def test_regime_labels_on_synthetic_trends():
    up = [100 * 1.01 ** i for i in range(300)]
    down = [100 * 0.99 ** i for i in range(300)]
    flat = [100 + (1 if i % 2 else -1) for i in range(300)]
    assert classify_series(up)[-1].label == "BULL"
    assert classify_series(down)[-1].label == "BEAR"
    assert classify_series(flat)[-1].label == "SIDEWAYS"
    assert classify_series(up)[50].label == "UNKNOWN"          # not enough history


def test_regime_has_no_lookahead():
    base = [100 * 1.01 ** i for i in range(250)]
    a = classify_series(base + [10.0] * 50)[249]
    b = classify_series(base)[249]
    assert (a.label, a.high_vol, a.ema) == (b.label, b.high_vol, b.ema)


def test_high_vol_overlay():
    calm = [100 * (1.001 if i % 2 else 0.999) ** 1 * (1 + 0.0005 * i) for i in range(400)]
    wild = calm + [calm[-1] * (1.08 if i % 2 else 0.93) for i in range(40)]
    assert not classify_series(calm)[-1].high_vol
    assert classify_series(wild)[-1].high_vol


# ---------- execution simulator ----------
BOOK = Book(bid=100.0, ask=100.1, volume_24h_usd=50_000_000, daily_vol=0.04)


def test_market_buy_pays_ask_plus_impact_and_fee():
    f = market_order("buy", 100.0, BOOK, 0.008)
    assert f.filled and f.price > BOOK.ask and f.fee == pytest.approx(0.8)
    assert f.cost_vs_mid_pct < 0.001                 # tiny order in a deep market


def test_market_sell_receives_bid_minus_impact():
    f = market_order("sell", 100.0, BOOK, 0.008)
    assert f.filled and f.price < BOOK.bid


def test_exchange_minimums_enforced():
    assert not market_order("buy", 0.40, BOOK, 0.008, costmin=0.5).filled
    assert "minimum quantity" in market_order("buy", 1.0, BOOK, 0.008, ordermin=0.05).reason


def test_impact_grows_with_size_and_thin_markets():
    thin = Book(1.0, 1.001, volume_24h_usd=20_000, daily_vol=0.10)
    big = market_order("buy", 2_000, thin, 0.008)
    assert big.cost_vs_mid_pct > 0.02                 # 10% of daily volume -> heavy impact
    assert not market_order("buy", 10, Book(1, 1.01, 0), 0.008).filled


def test_limit_requires_trade_through_and_partial_fills():
    touch = [{"high": 101, "low": 99.0, "volume_usd": 1e6}]
    assert not limit_order("buy", 99.0, 100, touch, 0.004).filled                  # only touched
    thin = [{"high": 101, "low": 98.5, "volume_usd": 500}, {"high": 101, "low": 98.0, "volume_usd": 300}]
    f = limit_order("buy", 99.0, 100, thin, 0.004)
    assert f.filled and f.reason == "partially filled" and f.notional == pytest.approx(80.0)


def test_round_trip_cost_includes_fees_spread_impact():
    c = round_trip_cost(100, BOOK, 0.008)
    assert 0.016 < c < 0.018


# ---------- reconciliation ----------
def test_reconcile_matches_real_paper_wallet_shape():
    trades = [{"pair": "BTC/USD", "amount": 0.01565311}]
    hold = {"BTC": 0.01565311, "USD": 4071.87}
    assert reconcile(trades, hold, {"BTC": 59000}).ok


@pytest.mark.parametrize("hold", [{"BTC": 0.0078, "USD": 1}, {"BTC": 0.0157, "ETH": 1.0, "USD": 1}, {"USD": 1}])
def test_reconcile_flags_differences(hold):
    r = reconcile([{"pair": "BTC/USD", "amount": 0.0157}], hold, {"BTC": 59000, "ETH": 3000})
    assert not r.ok


def test_reconcile_ignores_dust():
    assert reconcile([], {"BTC": 0.00001, "USD": 5}, {"BTC": 59000}).ok


# ---------- monitor with a real database ----------
DSN = os.environ.get("CQP_TEST_DSN")


@pytest.mark.skipif(not DSN, reason="CQP_TEST_DSN not set")
def test_monitor_cycle_end_to_end(tmp_path, monkeypatch):
    conn = psycopg.connect(DSN, autocommit=True)
    conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    db.migrate(conn)
    monkeypatch.setattr(mon_mod, "STATE_FILE", tmp_path / "market.json")
    alerts = []
    m = mon_mod.Monitor(conn, UNIVERSE, alerts.append)
    m.refresh_kraken_pairs(json.loads((FX / "kr_assetpairs.json").read_text()))
    m.refresh_coinbase_listings(json.loads((FX / "cb_products.json").read_text()))
    assert conn.execute("SELECT count(*) FROM asset_listings").fetchone()[0] == 2 * len(UNIVERSE["pairs"])

    # regimes from synthetic closes
    days = [(datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=i)).timestamp() for i in range(300)]
    m.update_regimes({p: [(d, 100 * 1.005 ** i) for i, d in enumerate(days)] for p in m.pairs})
    assert m.regime_cache["BTC/USD"]["label"] == "BULL"

    now = datetime(2026, 11, 28, 20, 0, tzinfo=timezone.utc)
    kr = {"BTC/USD": q(fetched=now.timestamp())}
    cb = {"BTC/USD": q("coinbase", 100.02, 100.08)}
    m.last_kraken_ok = now.timestamp()
    for i in range(3):                                   # other pairs missing -> alert after 3 cycles
        state = m.cycle(kr, cb, now + timedelta(minutes=i))
    assert state["pairs"]["BTC/USD"]["blocking"] == [] and state["pairs"]["BTC/USD"]["regime"] == "BULL"
    assert "kraken_missing" in state["pairs"]["ETH/USD"]["blocking"]
    assert len([a for a in alerts if "ETH/USD" in a]) == 1                       # alerted once, not every minute
    assert state["pairs"]["BTC/USD"]["ordermin"] == 0.00006
    written = json.loads((tmp_path / "market.json").read_text())
    assert written["market_regime"]["label"] == "BULL" and written["mode"] == "OK"
    # recovery clears the event and notifies
    kr_all = {p: q(fetched=(now + timedelta(minutes=5)).timestamp(), pair=p) for p in m.pairs}
    cb_all = {p: q("coinbase", 100.02, 100.08, pair=p) for p in m.pairs}
    m.cycle(kr_all, cb_all, now + timedelta(minutes=5))
    assert any("healthy again" in a for a in alerts)
    assert conn.execute("SELECT count(*) FROM data_quality_events WHERE cleared_at IS NULL").fetchone()[0] == 0
    conn.close()


# ---------- monthly coin-list refresh (D24) ----------
def _ticker(bid, ask, vol_base, vwap):
    return {"b": [str(bid)], "a": [str(ask)], "v": ["0", str(vol_base)], "p": ["0", str(vwap)]}


def test_universe_refresh_rule():
    from cqp.market.universe_refresh import select
    ap = {"K1": {"wsname": "NEW/USD", "altname": "NEWUSD", "status": "online"},
          "K2": {"wsname": "YOUNG/USD", "altname": "YOUNGUSD", "status": "online"},
          "K3": {"wsname": "USDC/USD", "altname": "USDCUSD", "status": "online"},
          "K4": {"wsname": "THIN/USD", "altname": "THINUSD", "status": "online"},
          "K5": {"wsname": "WIDE/USD", "altname": "WIDEUSD", "status": "online"},
          "K6": {"wsname": "NOCB/USD", "altname": "NOCBUSD", "status": "online"},
          "K7": {"wsname": "XBT/USD", "altname": "XBTUSD", "status": "online"},
          "K8": {"wsname": "WIF/USD", "altname": "WIFUSD", "status": "online"}}
    tk = {"K1": _ticker(1.0, 1.001, 3e6, 1.0), "K2": _ticker(1.0, 1.001, 3e6, 1.0), "K3": _ticker(1, 1.0001, 9e7, 1),
          "K4": _ticker(1.0, 1.001, 1e5, 1.0), "K5": _ticker(1.0, 1.02, 3e6, 1.0), "K6": _ticker(1.0, 1.001, 3e6, 1.0),
          "K7": _ticker(100, 100.01, 1e6, 100), "K8": _ticker(1.0, 1.001, 2e6, 1.0)}
    cb = {"NEW-USD", "YOUNG-USD", "USDC-USD", "THIN-USD", "WIDE-USD", "BTC-USD", "WIF-USD"}
    days = {"NEWUSD": 400, "YOUNGUSD": 20, "WIFUSD": 300}
    out = select(ap, tk, cb, {"BTC/USD"}, lambda alt: days.get(alt, 0))
    assert [c["pair"] for c in out] == ["NEW/USD", "WIF/USD"]     # young, stablecoin, thin, wide, no-Coinbase, base all excluded
    assert {c["pair"]: c["group"] for c in out} == {"NEW/USD": "alt", "WIF/USD": "meme"}


def test_monitor_includes_dynamic_coins(tmp_path, monkeypatch):
    dyn = tmp_path / "universe.dynamic.json"
    dyn.write_text(json.dumps({"pairs": ["VVV/USD"], "meta": [{"pair": "VVV/USD", "kraken": "VVVUSD",
                                                                "coinbase": "VVV-USD", "group": "alt"}],
                               "updated_at": "2026-11-29T00:00:00+00:00"}))
    monkeypatch.setattr(mon_mod, "DYNAMIC_FILE", dyn)
    m = mon_mod.Monitor(None, UNIVERSE)
    assert "VVV/USD" in m.pairs and len(m.pairs) == len(UNIVERSE["pairs"]) + 1
    monkeypatch.setattr(mon_mod, "DYNAMIC_FILE", tmp_path / "missing.json")
    assert mon_mod.Monitor(None, UNIVERSE).monthly_refresh_due()


def test_reconcile_unknown_coin_is_flagged_but_priced_dust_is_not():
    r = reconcile([], {"ETH": 0.5, "USD": 10}, {})                 # unknown value -> fail closed
    assert not r.ok and r.mismatches[0]["difference_usd"] is None
    assert reconcile([], {"ETH": 0.0001, "USD": 10}, {"ETH": 1600}).ok     # $0.16 of priced dust -> ignored
    assert reconcile([], {"KFEE": 500, "USD": 10}, {}).ok          # Kraken fee credits ignored
