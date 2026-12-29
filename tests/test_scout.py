from datetime import datetime, timedelta, timezone

from cqp.market import scout as S


def test_count_mentions_ticker_dollar_and_name_rules():
    titles = ["$PEPE rallies as memecoins wake up", "Solana network upgrade goes live", "The SEC and the ETF: what now",
              "NEAR protocol news", "PEPE and DOGE lead gains", "One more day"]
    c = S.count_mentions(titles, {"PEPE", "SOL", "DOGE", "NEAR", "ONE"}, {"SOL": "Solana", "PEPE": "Pepe", "NEAR": "Near"})
    assert c["PEPE"] == 2                      # $PEPE and bare PEPE, once per headline
    assert c["SOL"] == 1                       # by name
    assert c["DOGE"] == 1
    assert "NEAR" not in c                     # common-word coins only count as $NEAR
    assert "ONE" not in c


def test_baseline_needs_three_prior_days():
    h = {"2026-12-20": {"X": 1}, "2026-12-21": {"X": 2}}
    assert S.baseline(h, "X", "2026-12-23") is None
    h["2026-12-22"] = {}
    assert S.baseline(h, "X", "2026-12-23") == 1.0


def mkt(**kw):
    m = {"on_kraken": True, "on_coinbase": True, "volume_24h_usd": 5e6, "spread": 0.001, "days_listed": 400,
         "volume_ratio": 2.0, "rank": 80}
    m.update(kw)
    return m


def test_evaluate_requires_signal_rising_volume_and_all_checks():
    assert S.evaluate("AAA", 9, 1.0, None, mkt())["alert"]                       # 9 >= 3 x 1.0 and volume rising
    assert not S.evaluate("AAA", 9, 1.0, None, mkt(volume_ratio=1.1))["alert"]   # volume not rising
    assert not S.evaluate("AAA", 9, 1.0, None, mkt(on_coinbase=False))["alert"]  # fails legitimacy
    assert not S.evaluate("AAA", 9, 1.0, None, mkt(days_listed=20))["alert"]     # too new
    assert not S.evaluate("AAA", 9, 1.0, None, mkt(volume_24h_usd=4e5))["alert"] # too thin
    assert not S.evaluate("AAA", 9, None, None, mkt())["alert"]                  # no baseline yet, not trending
    assert S.evaluate("AAA", 0, None, 3, mkt())["alert"]                         # trending top 7 is enough
    assert not S.evaluate("USDC", 0, None, 1, mkt())["alert"]                    # stablecoin excluded
    assert not S.evaluate("AAA", 0, None, 3, None)["alert"]                      # not on Kraken/Coinbase


def test_alert_text_strips_links_and_marks_research_only():
    e = S.evaluate("AAA", 0, None, 2, mkt())
    t = S.format_alert(e, False, ["Buy now http://evil.example/x " + "x" * 200])
    assert "research lead, not a trade" in t and "http" not in t and "NOT in the bots' coin list" in t
    assert len(max(t.splitlines(), key=len)) < 400


def test_run_once_dedupes_alerts_and_tolerates_source_failures(tmp_path, monkeypatch):
    now = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(S, "fetch_rss", lambda url: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(S, "fetch_trending", lambda: {"AAA": 1})
    monkeypatch.setattr(S, "fetch_names", lambda: {"AAA": {"name": "Alpha", "rank": 50}})
    monkeypatch.setattr(S.sources, "kraken_get", lambda p: {"result": {"AAAUSD": {"wsname": "AAA/USD", "status": "online", "altname": "AAAUSD"}}})
    monkeypatch.setattr(S, "market_snapshot", lambda syms: {"AAA": {"on_kraken": True, "on_coinbase": True, "kraken_alt": "AAAUSD",
                                                                  "volume_24h_usd": 3e6, "spread": 0.002}})
    monkeypatch.setattr(S, "kraken_volume_history", lambda alt: (300, 2.5))
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    sent = []
    d = S.run_once(tmp_path, set(), sent.append, None, now)
    assert d["alerts_sent"] == ["AAA"] and len(sent) == 1 and len(d["sources_failed"]) == 3
    d2 = S.run_once(tmp_path, set(), sent.append, None, now + timedelta(hours=6))
    assert d2["alerts_sent"] == [] and len(sent) == 1                             # 7-day cooldown
    d3 = S.run_once(tmp_path, set(), sent.append, None, now + timedelta(days=8))
    assert d3["alerts_sent"] == ["AAA"]
