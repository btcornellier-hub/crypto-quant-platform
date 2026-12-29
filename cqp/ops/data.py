"""Read-only operational data for reports and the Telegram assistant. Deterministic; no AI.
Everything here is labelled by source: PAPER (simulated bots), BACKTEST (research files), LIVE (none yet)."""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from cqp.risk.statefile import read_state

APP = Path(os.environ.get("CQP_APP_DIR", "/app"))
REPO = Path(__file__).resolve().parents[2]


def _path(*candidates: Path) -> Path:
    return next((p for p in candidates if p.exists()), candidates[-1])


CONFIG_DIR = _path(APP / "config", REPO / "config")
RESEARCH_DIR = _path(APP / "research", REPO / "research")
STATE_DIR = Path(os.environ.get("CQP_STATE_DIR", "/risk_state"))
PRIVATE_CONFIG = Path(os.environ.get("CQP_PRIVATE_CONFIG", str(APP / "user_data" / "config.private.json")))


@dataclass
class BotInfo:
    name: str
    label: str
    api_url: str
    enforcement: str
    kind: str
    role: str
    started: str
    starting_capital: float


def load_bots() -> list[BotInfo]:
    out = []
    for b in json.loads((CONFIG_DIR / "bots.json").read_text()):
        if b.get("active_if_exists") and not Path(b["active_if_exists"]).exists():
            continue                                   # e.g. the live bot before go-live
        out.append(BotInfo(b["name"], b.get("label", b["name"]), b["api_url"], b["enforcement"], b.get("kind", "paper"),
                           b.get("role", ""), b.get("started", ""), float(b.get("starting_capital", 0))))
    return out


class BotAPI:
    def __init__(self, bot: BotInfo, auth: tuple[str, str], timeout: float = 15):
        self.bot, self.auth, self.timeout = bot, auth, timeout

    def get(self, path: str):
        r = requests.get(f"{self.bot.api_url}/{path}", auth=self.auth, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, payload: dict | None = None):
        r = requests.post(f"{self.bot.api_url}/{path}", auth=self.auth, json=payload or {}, timeout=self.timeout)
        r.raise_for_status()
        return r.json()


def api_auth() -> tuple[str, str]:
    cfg = json.loads(PRIVATE_CONFIG.read_text())["api_server"]
    return cfg["username"], cfg["password"]


# ---------------- bots ----------------
def bot_summary(api: BotAPI) -> dict:
    """Everything a report needs about one bot, from its own API. Raises on connection failure."""
    b = api.bot
    bal, prof, status = api.get("balance"), api.get("profit"), api.get("status")
    trades = api.get("trades?limit=500").get("trades", [])
    daily = api.get("daily?timescale=8").get("data", [])
    state = str(api.get("show_config").get("state", "unknown")).lower()
    equity = float(bal["total"])
    start_cap = b.starting_capital or float(bal.get("starting_capital") or equity)
    closed = [t for t in trades if not t.get("is_open")]
    fees = sum(float(t.get("fee_open_cost") or 0) + float(t.get("fee_close_cost") or 0) for t in trades) + \
        sum(float(t.get("fee_open_cost") or 0) for t in status)
    unrealized = sum(float(t.get("profit_abs") or 0) for t in status)
    open_value = sum(float(t.get("amount") or 0) * float(t.get("current_rate") or 0) for t in status)
    today = datetime.now(timezone.utc).date().isoformat()
    return {
        "bot": b.name, "label": b.label, "kind": b.kind.upper(), "role": b.role, "started": b.started,
        "state": state, "equity": equity, "starting_capital": start_cap,
        "return_since_start": equity / start_cap - 1 if start_cap else 0.0,
        "realized_pnl": float(prof.get("profit_closed_coin") or 0), "unrealized_pnl": unrealized,
        "today_pnl": next((float(d["abs_profit"]) for d in daily if d["date"] == today), 0.0),
        "last_7d_pnl": sum(float(d["abs_profit"]) for d in daily[:7]),
        "closed_trades": int(prof.get("closed_trade_count") or 0), "wins": int(prof.get("winning_trades") or 0),
        "losses": int(prof.get("losing_trades") or 0), "max_drawdown": float(prof.get("max_drawdown") or 0),
        "fees_paid": fees, "exposure": open_value / equity if equity else 0.0,
        "open_positions": [{"pair": t["pair"], "stake": round(float(t.get("stake_amount") or 0), 2),
                            "profit_pct": round(float(t.get("profit_pct") or 0), 2),
                            "stop": t.get("stop_loss_abs"), "opened": str(t.get("open_date", ""))[:16]}
                           for t in status],
        "recent_closed": [{"pair": t["pair"], "pnl": round(float(t.get("profit_abs") or 0), 2),
                           "pct": round(float(t.get("profit_pct") or 0), 2), "reason": t.get("exit_reason"),
                           "closed": str(t.get("close_date", ""))[:16]} for t in closed[-10:]],
        "closed_trade_pnls": [float(t.get("profit_abs") or 0) for t in closed],
    }


def all_bots(auth=None) -> list[dict]:
    auth = auth or api_auth()
    out = []
    for b in load_bots():
        try:
            out.append(bot_summary(BotAPI(b, auth)))
        except Exception as e:
            out.append({"bot": b.name, "label": b.label, "kind": b.kind.upper(), "error": f"unreachable: {e}"})
    return out


# ---------------- risk, market, health ----------------
def risk_status(conn, days: int = 1) -> dict:
    active = {b.name for b in load_bots()}
    rows = [r for r in conn.execute("SELECT bot, mode, reason, since FROM risk_state ORDER BY bot").fetchall()
            if r[0] in active]                         # inactive bots (e.g. live before go-live) are not reported
    events = conn.execute("SELECT ts, bot, enforcement, from_mode, to_mode, reason FROM risk_events "
                          "WHERE ts > now() - make_interval(days => %s) ORDER BY ts", (days,)).fetchall()
    limits = json.loads((CONFIG_DIR / "risk_limits.json").read_text())
    return {"modes": [{"bot": r[0], "mode": r[1], "reason": r[2], "since": r[3].isoformat()} for r in rows],
            "events": [{"ts": e[0].isoformat()[:16], "bot": e[1], "enforcement": e[2], "change": f"{e[3]} -> {e[4]}",
                        "reason": e[5]} for e in events],
            "limits": {"version": limits.get("version"), **limits["account"]}}


def market_status() -> dict:
    mode, age, payload = read_state(STATE_DIR / "market.json")
    if mode is None:
        return {"error": "market monitor state unavailable"}
    pairs = payload.get("pairs", {})
    return {"data": mode, "age_s": round(age or 0), "bitcoin_regime": payload.get("market_regime", {}),
            "pairs": {p: {"regime": v.get("regime"), "spread_pct": v.get("spread_pct"),
                          "problems": v.get("blocking")} for p, v in pairs.items()}}


def system_health(bots: list[dict]) -> dict:
    files = {}
    for f in sorted(STATE_DIR.glob("*.json")):
        if f.name in ("universe.dynamic.json", "scout.json", "scout_history.json"):   # not heartbeats
            continue
        _, age, _ = read_state(f)
        files[f.stem] = None if age is None else round(age)
    stale = [k for k, v in files.items() if v is None or v > 300]
    down = [b["bot"] for b in bots if b.get("error")]
    return {"state_file_age_s": files, "stale": stale, "bots_unreachable": down, "ok": not stale and not down}


def data_quality(conn) -> list[dict]:
    rows = conn.execute("SELECT pair, flags, ts FROM data_quality_events WHERE cleared_at IS NULL ORDER BY ts").fetchall()
    return [{"pair": r[0], "flags": r[1], "since": r[2].isoformat()[:16]} for r in rows]


# ---------------- benchmarks ----------------
def benchmark_since(conn, start: str) -> dict:
    """Buy-and-hold change since `start` using the regime table's daily closes and the latest mid price."""
    out = {}
    _, _, mkt = read_state(STATE_DIR / "market.json")
    for pair in ("BTC/USD", "ETH/USD"):
        row = conn.execute("SELECT close FROM regimes WHERE pair=%s AND day <= %s ORDER BY day DESC LIMIT 1",
                           (pair, start)).fetchone()
        now = (mkt.get("pairs", {}).get(pair, {}) or {}).get("mid")
        out[pair] = (now / float(row[0]) - 1) if row and now else None
    return out


# ---------------- costs ----------------
def costs(conn, bots: list[dict]) -> dict:
    cfg = json.loads((CONFIG_DIR / "costs.json").read_text())
    infra = sum(cfg["infrastructure_monthly_usd"].values())
    month0 = datetime.now(timezone.utc).date().replace(day=1)
    ai_mtd = float(conn.execute("SELECT coalesce(sum(usd), 0) FROM ai_costs WHERE ts >= %s", (month0,)).fetchone()[0])
    by_task = conn.execute("SELECT task, round(sum(usd)::numeric, 4) FROM ai_costs WHERE ts >= %s GROUP BY task",
                           (month0,)).fetchall()
    return {"infrastructure_monthly_usd": infra, "infrastructure_items": cfg["infrastructure_monthly_usd"],
            "ai_month_to_date_usd": round(ai_mtd, 4), "ai_budget_usd": cfg["ai_monthly_budget_usd"],
            "ai_by_task": {t: float(u) for t, u in by_task},
            "trading_fees_paper_usd": {b["bot"]: round(b.get("fees_paid", 0), 2) for b in bots if "error" not in b}}


# ---------------- research memory ----------------
def research_summary(conn, days: int = 7) -> dict:
    reg = RESEARCH_DIR / "trial_registry.jsonl"
    entries = [json.loads(l) for l in reg.read_text().splitlines() if l.strip()] if reg.exists() else []
    v2 = RESEARCH_DIR / "results" / "protocol_v2.json"
    verdicts = {k: v["classification"] for k, v in json.loads(v2.read_text())["families"].items()} if v2.exists() else {}
    journal = conn.execute("SELECT ts, kind, title FROM journal WHERE ts > now() - make_interval(days => %s) "
                           "ORDER BY ts DESC LIMIT 10", (days,)).fetchall()
    props = conn.execute("SELECT id, title, status, author FROM proposals WHERE status='open' ORDER BY id").fetchall()
    requests_open = conn.execute("SELECT id, title FROM journal WHERE kind='research_request' AND NOT ('done' = ANY(tags)) "
                                 "ORDER BY id DESC LIMIT 10").fetchall()
    return {"backtest_runs_logged": len(entries), "latest_verdicts_BACKTEST": verdicts,
            "journal_recent": [{"ts": j[0].isoformat()[:10], "kind": j[1], "title": j[2]} for j in journal],
            "open_proposals": [{"id": p[0], "title": p[1], "author": p[3]} for p in props],
            "open_research_requests": [{"id": r[0], "title": r[1]} for r in requests_open]}


# ---------------- evidence progress ----------------
def evidence_progress(bot: dict, min_days: int = 60, min_trades: int = 30) -> dict:
    started = bot.get("started")
    days = (datetime.now(timezone.utc).date() - date.fromisoformat(started)).days if started else 0
    pnls = bot.get("closed_trade_pnls", [])
    ci = None
    if len(pnls) >= 5:
        import random
        rnd = random.Random(7)
        means = sorted(sum(rnd.choice(pnls) for _ in pnls) / len(pnls) for _ in range(2000))
        ci = (round(means[100], 2), round(means[1899], 2))
    return {"days": days, "days_needed": min_days, "closed_trades": len(pnls), "trades_needed": min_trades,
            "avg_pnl_per_trade": round(sum(pnls) / len(pnls), 2) if pnls else None,
            "avg_pnl_ci90": ci, "meets_minimums": days >= min_days and len(pnls) >= min_trades}
