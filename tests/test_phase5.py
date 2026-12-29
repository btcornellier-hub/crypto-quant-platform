"""Reports, AI gateway (fake Claude client: no API calls, no cost), assistant tools and Telegram controls."""
import io
import json
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS

import psycopg
import pyotp
import pytest

from cqp import db
from cqp.ai import bot as B
from cqp.ai.assistant import TOOLS, Assistant
from cqp.ai.gateway import BudgetExceeded, Gateway, cost_of
from cqp.ops import data as D
from cqp.ops import reports
from cqp.risk.statefile import write_state

DSN = os.environ.get("CQP_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="CQP_TEST_DSN not set")
FX = Path(__file__).parent / "fixtures" / "ft"
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def env(tmp_path, monkeypatch):
    conn = psycopg.connect(DSN, autocommit=True)
    conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    db.migrate(conn)
    state = tmp_path / "state"; state.mkdir()
    write_state(state / "market.json", "market", "OK", "t", {
        "market_regime": {"label": "BEAR", "high_vol": False},
        "pairs": {"BTC/USD": {"mid": 59000.0, "regime": "BEAR", "spread_pct": 0.0001, "blocking": [],
                              "volume_24h_usd": 1.6e8, "costmin": 0.5},
                  "ETH/USD": {"mid": 1650.0, "regime": "BEAR", "spread_pct": 0.0001, "blocking": [],
                              "volume_24h_usd": 2.6e7, "costmin": 0.5}}})
    write_state(state / "v2-reference.json", "v2-reference", "NORMAL", "ok")
    write_state(state / "volume-breakout-v1.json", "volume-breakout-v1", "NORMAL", "ok")
    conn.execute("INSERT INTO regimes(day, pair, version, label, high_vol, close) VALUES "
                 "('2026-11-27','BTC/USD','regime-v0','BEAR',false,60000),('2026-11-27','ETH/USD','regime-v0','BEAR',false,1700)")
    conn.execute("INSERT INTO risk_state(bot, mode, reason) VALUES ('v2-reference','NORMAL','ok'),('volume-breakout-v1','NORMAL','ok')")
    priv = tmp_path / "priv.json"; priv.write_text(json.dumps({"api_server": {"username": "u", "password": "p"}}))
    monkeypatch.setattr(D, "STATE_DIR", state)
    monkeypatch.setattr(D, "PRIVATE_CONFIG", priv)
    monkeypatch.setattr(D, "CONFIG_DIR", REPO / "config")
    monkeypatch.setattr(D, "RESEARCH_DIR", REPO / "research")
    fixtures = {p.stem: json.loads(p.read_text()) for p in FX.glob("*.json")}
    calls = []

    def fake_get(self, path):
        return fixtures[path.split("?")[0]]

    def fake_post(self, path, payload=None):
        calls.append((self.bot.name, path, payload))
        return {"status": "ok"}
    monkeypatch.setattr(D.BotAPI, "get", fake_get)
    monkeypatch.setattr(D.BotAPI, "post", fake_post)
    secret = pyotp.random_base32()
    totp = tmp_path / "totp"; totp.write_text(secret)
    from cqp.risk import approvals
    monkeypatch.setattr(approvals, "TOTP_FILE", totp)
    yield NS(conn=conn, calls=calls, totp=pyotp.TOTP(secret))
    conn.close()


# ---------------- reports ----------------
def test_daily_and_weekly_reports(env):
    daily = reports.build(env.conn)
    assert "PAPER (simulated money)" in daily and "Bitcoin regime: BEAR" in daily
    assert "Benchmarks since 2026-11-28: Bitcoin -1.7%" in daily          # 59000 / 60000 - 1
    weekly = reports.build(env.conn, weekly=True)
    assert "Evidence" in weekly and "/30 trades" in weekly and "Recommendation" in weekly
    assert "Continue paper trading" in weekly


def test_weekly_flags_locked_bot(env):
    env.conn.execute("UPDATE risk_state SET mode='HALTED', reason='drawdown' WHERE bot='volume-breakout-v1'")
    assert "REVIEW NEEDED" in reports.build(env.conn, weekly=True)


def test_export_contains_all_files(env):
    z = zipfile.ZipFile(io.BytesIO(reports.export_zip(env.conn)))
    assert {"trades_v2-reference.csv", "trades_volume-breakout-v1.csv", "equity_snapshots.csv", "risk_events.csv",
            "regimes.csv", "ai_costs.csv", "README.txt"} <= set(z.namelist())
    assert z.read("trades_volume-breakout-v1.csv").decode().startswith("source,pair")


# ---------------- gateway ----------------
def usage(i=1000, o=200, cr=0, cw=0):
    return NS(input_tokens=i, output_tokens=o, cache_read_input_tokens=cr, cache_creation_input_tokens=cw)


class FakeClient:
    def __init__(self, responses):
        self.responses, self.requests = list(responses), []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw)
        return self.responses.pop(0)


def resp(blocks, stop, model="claude-opus-5-5", u=None):
    return NS(content=blocks, stop_reason=stop, model=model, usage=u or usage())


def test_cost_formula():
    assert cost_of("claude-opus-5-5", usage(1_000_000, 0)) == pytest.approx(4.0)
    assert cost_of("claude-opus-5-5", usage(0, 1_000_000)) == pytest.approx(20.0)
    assert cost_of("unknown-model", usage(1_000_000, 0)) == pytest.approx(10.0)        # pessimistic


def test_tool_loop_records_costs_and_uses_safe_request_shape(env):
    fc = FakeClient([
        resp([NS(type="tool_use", id="t1", name="get_market_status", input={})], "tool_use"),
        resp([NS(type="text", text="Bitcoin is in a BEAR regime (PAPER context).")], "end_turn"),
    ])
    gw = Gateway(env.conn, "k", 25.0, client=fc)
    a = Assistant(env.conn, gw)
    turn = a.ask("What's the market doing?")
    assert "BEAR" in turn.text and turn.tool_calls == 1
    req = fc.requests[0]
    assert req["model"] == "claude-opus-5-5" and req["fallbacks"] == "default"
    assert req["betas"] == ["server-side-fallback-2026-07-01"] and req["cache_control"] == {"type": "ephemeral"}
    assert all(t.get("strict") for t in req["tools"]) and "thinking" not in req
    tool_results = [c for m in fc.requests[1]["messages"] if m["role"] == "user" and isinstance(m["content"], list)
                    for c in m["content"] if isinstance(c, dict) and c.get("type") == "tool_result"]
    assert tool_results and tool_results[0]["tool_use_id"] == "t1" and "BEAR" in tool_results[0]["content"]
    assert env.conn.execute("SELECT count(*), sum(usd) FROM ai_costs").fetchone()[0] == 2


def test_budget_enforced_before_calling(env):
    env.conn.execute("INSERT INTO ai_costs(task, model, usd) VALUES ('x', 'claude-opus-5-5', 25.01)")
    fc = FakeClient([])
    with pytest.raises(BudgetExceeded):
        Gateway(env.conn, "k", 25.0, client=fc).run("t", "s", [{"role": "user", "content": "hi"}], [], lambda n, i: "")
    assert fc.requests == []


def test_per_request_cap_stops_runaway_loops(env):
    loop = resp([NS(type="tool_use", id="t", name="get_costs", input={})], "tool_use", u=usage(100_000, 5_000))
    fc = FakeClient([loop] * 10)
    turn = Gateway(env.conn, "k", 25.0, per_request_cap_usd=0.50, client=fc).run(
        "t", "s", [{"role": "user", "content": "q"}], [], lambda n, i: "{}")
    assert turn.stop_reason == "budget" and len(fc.requests) == 1               # $0.50 spent in one call


def test_refusal_handled(env):
    fc = FakeClient([resp([], "refusal")])
    turn = Gateway(env.conn, "k", 25.0, client=fc).run("t", "s", [{"role": "user", "content": "q"}], [], lambda n, i: "")
    assert turn.stop_reason == "refusal"


def test_assistant_tools_are_read_or_queue_only(env):
    names = {t["name"] for t in TOOLS}
    forbidden = {"place_order", "forceenter", "set_risk", "approve", "resume", "unpause", "edit_strategy"}
    assert not names & forbidden
    a = Assistant(env.conn, None)
    out = json.loads(a.execute("create_research_request", {"title": "Higher min volume", "question": "Does 3x help?"}))
    assert out["status"].startswith("queued")
    p = json.loads(a.execute("create_proposal", {"title": "Try 3x volume", "body": "..."}))
    assert env.conn.execute("SELECT status FROM proposals WHERE id=%s", (p["proposal_id"],)).fetchone()[0] == "open"
    w = json.loads(a.execute("what_if_capital", {"capital_usd": 5000}))
    assert w["max_invested_usd"] == 1500 and w["typical_position_usd"] <= 500


# ---------------- Telegram controls ----------------
def test_pause_needs_no_code_and_hits_every_bot(env):
    bot = B.Bot(env.conn, NS(send_document=lambda *a, **k: None), None)
    assert "Paused" in bot.handle("/pause")
    assert {(n, p) for n, p, _ in env.calls} == {("v2-reference", "stopentry"), ("volume-breakout-v1", "stopentry"),
                                                 ("trend-breakout-v3", "stopentry")}


def test_unpause_requires_valid_unused_code(env):
    bot = B.Bot(env.conn, None, None)
    assert "Code rejected" in bot.handle("/unpause 000000") or "isn't" in bot.handle("/unpause 000000")
    code = env.totp.now()
    assert "Resumed" in bot.handle(f"/unpause {code}")
    assert "already used" in bot.handle(f"/unpause {code}")                     # replay blocked


def test_unpause_skips_risk_locked_bots(env):
    env.conn.execute("UPDATE risk_state SET mode='WEEKLY_LOCK' WHERE bot='volume-breakout-v1'")
    out = B.Bot(env.conn, None, None).handle(f"/unpause {env.totp.now()}")
    assert "skipped" in out and ("volume-breakout-v1", "start", None) not in env.calls


def test_resume_and_approve_flows(env):
    env.conn.execute("UPDATE risk_state SET mode='HALTED' WHERE bot='volume-breakout-v1'")
    bot = B.Bot(env.conn, None, None)
    assert "Usage" in bot.handle("/resume volume-breakout-v1")
    assert "resume approved" in bot.handle(f"/resume volume-breakout-v1 {env.totp.now()} reviewed the losses")
    assert env.conn.execute("SELECT mode FROM risk_state WHERE bot='volume-breakout-v1'").fetchone()[0] == "RESUMING"
    pid = env.conn.execute("INSERT INTO proposals(author, title, body) VALUES ('t','x','y') RETURNING id").fetchone()[0]
    import time; time.sleep(0)
    out = bot.handle(f"/approve {pid} 111111")
    assert "Approved" not in out
    assert env.conn.execute("SELECT count(*) FROM approvals WHERE kind='resume'").fetchone()[0] == 1


def test_emergency_requires_confirm(env):
    bot = B.Bot(env.conn, None, None)
    assert "CONFIRM" in bot.handle("/emergency")
    assert env.calls == []
    bot.handle("/emergency CONFIRM")
    assert ("volume-breakout-v1", "forceexit", {"tradeid": "all", "ordertype": "market"}) in env.calls


def test_free_text_without_ai_key(env):
    assert "isn't configured" in B.Bot(env.conn, None, None).handle("are we beating bitcoin?")


def test_health_ignores_monthly_coin_list(env):
    (D.STATE_DIR / "universe.dynamic.json").write_text('{"pairs": [], "updated_at": "2026-11-01T00:00:00+00:00"}')
    assert D.system_health([])["ok"]
