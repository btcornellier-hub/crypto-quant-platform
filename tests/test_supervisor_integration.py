"""Supervisor + database + CLI against a real PostgreSQL (CQP_TEST_DSN) and a fake Freqtrade bot."""
import json
import os
from datetime import datetime, timedelta, timezone

import psycopg
import pyotp
import pytest

from cqp import cli, db
from cqp.risk import limits as L
from cqp.risk.gate import DAILY_LOCK, HALTED, NORMAL
from cqp.risk.statefile import read_state
from cqp.risk.supervisor import Bot, tick

DSN = os.environ.get("CQP_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="CQP_TEST_DSN not set")
UTC = timezone.utc


class FakeBot:
    def __init__(self):
        self.total, self.trades, self.state, self.calls, self.fail = 1000.0, [], "running", [], False

    def account(self):
        if self.fail:
            raise ConnectionError("timeout")
        ov = sum(t["amount"] * t["current_rate"] for t in self.trades)
        return self.total, ov, self.trades, self.state

    def pause(self):
        self.calls.append("pause"); self.state = "paused"

    def resume(self):
        self.calls.append("resume"); self.state = "running"

    def exit_trade(self, tid, amount=None):
        self.calls.append(("exit", tid, amount))


@pytest.fixture
def conn():
    c = psycopg.connect(DSN, autocommit=True)
    c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    db.migrate(c)
    lim = L.load()
    c.execute("INSERT INTO approvals(kind, subject, verified_by) VALUES ('risk_limits', %s, 'totp')", (lim.sha256,))
    yield c
    c.close()


def mkbot(tmp_path, enforcement="enforce"):
    return Bot(name="t", api_url="x", enforcement=enforcement, state_file=str(tmp_path / "t.json"))


def test_normal_tick_writes_snapshot_and_state(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    out = tick(conn, bot, fb, lim, {}, datetime(2026, 12, 1, 1, tzinfo=UTC))
    assert out["mode"] == NORMAL
    mode, age, _ = read_state(bot.state_file)
    assert mode == NORMAL and age < 5
    assert conn.execute("SELECT count(*) FROM equity_snapshots").fetchone()[0] == 1


def test_daily_breach_pauses_once_and_resumes_next_day(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    tick(conn, bot, fb, lim, {}, t0)
    fb.total = 975
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))["mode"] == DAILY_LOCK
    tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=2))
    assert fb.calls == ["pause"]                                  # idempotent: paused once
    assert conn.execute("SELECT count(*) FROM risk_events").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM audit_log").fetchone()[0] >= 1
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(days=1))["mode"] == NORMAL
    assert fb.calls == ["pause", "resume"]


def test_owner_manual_pause_is_never_overridden(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    fb.state = "paused"                                           # owner used /stopentry
    tick(conn, bot, fb, lim, {}, t0)
    tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))
    assert "resume" not in fb.calls


def test_halt_exits_all_latches_and_requires_code(conn, tmp_path, monkeypatch):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    fb.trades = [{"trade_id": 7, "amount": 1.0, "current_rate": 100.0}]
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    tick(conn, bot, fb, lim, {}, t0)
    fb.total = 890
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))["mode"] == HALTED
    assert ("exit", "all", None) in fb.calls
    fb.total = 1200                                               # recovery does not unlatch
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(days=9))["mode"] == HALTED

    secret = pyotp.random_base32()
    totp_file = tmp_path / "totp"; totp_file.write_text(secret)
    monkeypatch.setattr(cli, "TOTP_FILE", totp_file)
    monkeypatch.setenv("CQP_DSN", DSN)
    assert cli.main(["resume", "--bot", "t", "--code", "000000", "--reason", "x"]) == 1   # wrong code
    assert cli.main(["resume", "--bot", "t", "--code", pyotp.TOTP(secret).now(), "--reason", "reviewed"]) == 0
    fb.trades = []
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(days=9, minutes=1))["mode"] == NORMAL
    assert fb.calls[-1] == "resume"
    kinds = [r[0] for r in conn.execute("SELECT action FROM audit_log ORDER BY id")]
    assert "totp_failed" in kinds and "resume" in kinds


def test_unapproved_limits_change_locks_entries(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    conn.execute("INSERT INTO approvals(kind, subject, verified_by) VALUES ('risk_limits', 'other-hash', 'totp')")
    assert tick(conn, bot, fb, lim, {}, datetime(2026, 12, 1, 1, tzinfo=UTC))["mode"] == "CONFIG_LOCK"


def test_unreachable_bot_marks_reconciling(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    tick(conn, bot, fb, lim, {}, t0)
    fb.fail = True
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))["mode"] == "RECONCILING"
    assert read_state(bot.state_file)[0] == "RECONCILING"


def test_monitor_only_bot_records_but_never_acts(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path, "monitor"), L.load()
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    tick(conn, bot, fb, lim, {}, t0)
    fb.total = 880
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))["mode"] == HALTED
    assert fb.calls == []
    assert conn.execute("SELECT enforcement FROM risk_events").fetchone()[0] == "monitor"


def test_audit_log_is_append_only(conn):
    db.audit(conn, "test", "x")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("DELETE FROM audit_log")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE approvals SET note='tampered'")


def test_reconciliation_mismatch_blocks_entries(conn, tmp_path):
    fb, bot, lim = FakeBot(), mkbot(tmp_path), L.load()
    fb.trades = [{"trade_id": 1, "pair": "BTC/USD", "amount": 0.01, "current_rate": 60000.0}]
    fb.last_holdings = {"BTC": 0.01, "USD": 400.0}
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    assert tick(conn, bot, fb, lim, {}, t0)["mode"] == NORMAL
    fb.last_holdings = {"BTC": 0.004, "USD": 400.0}             # wallet no longer matches bot records
    out = tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))
    assert out["mode"] == "RECONCILING" and out["reconciliation"][0]["currency"] == "BTC"
    fb.last_holdings = {"BTC": 0.01, "USD": 400.0}
    assert tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=2))["mode"] == NORMAL


# ---------------- Phase 6: live safeguards ----------------
from cqp.risk import supervisor as SUP
from cqp.risk.live import live_entry_check


def test_live_entry_check_rules():
    assert live_entry_check(True, {}, None)[0]                                   # paper always passes
    assert not live_entry_check(False, {}, 100)[0]                               # no authorization
    assert not live_entry_check(False, {"live_authorized": True, "approved_capital": 100}, 250)[0]   # over cap
    assert live_entry_check(False, {"live_authorized": True, "approved_capital": 100}, 100)[0]


def test_live_bot_needs_code_approval_and_reconciles_with_exchange(conn, tmp_path, monkeypatch):
    fb, lim = FakeBot(), L.load()
    bot = Bot(name="live1", api_url="x", enforcement="enforce", state_file=str(tmp_path / "live1.json"), kind="live")
    fb.trades = [{"trade_id": 1, "pair": "BTC/USD", "amount": 0.001, "current_rate": 60000.0}]

    class Ex:
        def __init__(self, h): self.h = h
        def holdings(self): return self.h
    monkeypatch.setattr(SUP, "exchange_reader", lambda: Ex({"USD": 300.0, "BTC": 0.001}))
    t0 = datetime(2026, 12, 1, 1, tzinfo=UTC)
    tick(conn, bot, fb, lim, {}, t0)
    assert read_state(bot.state_file)[2]["live_authorized"] is False             # no approval yet

    secret = pyotp.random_base32(); f = tmp_path / "totp"; f.write_text(secret)
    monkeypatch.setattr(cli, "TOTP_FILE", f); monkeypatch.setenv("CQP_DSN", DSN)
    assert cli.main(["approve-live", "--bot", "live1", "--capital", "100", "--code", pyotp.TOTP(secret).now()]) == 0
    tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=1))
    st = read_state(bot.state_file)[2]
    assert st["live_authorized"] is True and st["approved_capital"] == 100.0

    # someone buys ETH manually in the bot's Kraken account -> exchange no longer matches bot records
    monkeypatch.setattr(SUP, "exchange_reader", lambda: Ex({"USD": 300.0, "BTC": 0.001, "ETH": 0.5}))
    fb.trades[0]["current_rate"] = 60000.0
    out = tick(conn, bot, fb, lim, {}, t0 + timedelta(minutes=2))
    assert out["mode"] == "RECONCILING" and read_state(bot.state_file)[2]["live_authorized"] is False


def test_inactive_live_bot_is_ignored_until_enabled(tmp_path, monkeypatch):
    flag = tmp_path / "live.enabled"
    reg = [{"name": "p", "api_url": "x", "enforcement": "enforce", "state_file": "s"},
           {"name": "live", "api_url": "x", "enforcement": "enforce", "state_file": "s", "kind": "live",
            "active_if_exists": str(flag)}]
    f = tmp_path / "bots.json"; f.write_text(json.dumps(reg))
    monkeypatch.setattr(SUP, "BOTS_FILE", f)
    assert [b.name for b in SUP.load_bots()] == ["p"]
    flag.touch()
    assert [b.name for b in SUP.load_bots()] == ["p", "live"]


def test_repo_live_config_stays_paper():
    cfg = json.loads((L.DEFAULT_PATH.parent.parent / "user_data" / "config.live.json").read_text())
    assert cfg["dry_run"] is True and cfg["available_capital"] == 100
    assert cfg["order_types"]["stoploss_on_exchange"] is True
