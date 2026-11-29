"""Risk supervisor: an independent process that measures each bot's account equity, applies the
approved loss policy, and enforces it through the bot's REST API. Deterministic; no AI involvement.

Paper bots: equity comes from the bot's simulated wallet (Freqtrade API).
Live bots (Phase 6): equity will come from the exchange with a separate READ-ONLY key.
Run:  python -m cqp.risk.supervisor   (inside the risk container; see docker-compose.yml)
"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from cqp import db
from . import limits as limits_mod
from .gate import DAILY_LOCK, HALTED, NORMAL, RECONCILING, WEEKLY_LOCK
from .policy import compute_metrics, decide, period_starts
from .reconcile import reconcile
from .live import ExchangeReader, approved_capital
from .statefile import write_state

log = logging.getLogger("risk-supervisor")
BOTS_FILE = Path(os.environ.get("CQP_BOTS_FILE", "/app/config/bots.json"))
LIMITS_FILE = Path(os.environ.get("CQP_LIMITS_FILE", "/app/config/risk_limits.json"))
PRIVATE_CONFIG = Path(os.environ.get("CQP_PRIVATE_CONFIG", "/app/user_data/config.private.json"))
READONLY_KEY = Path(os.environ.get("CQP_KRAKEN_READONLY", "/app/secrets_live/kraken_readonly.json"))
_reader = None


def market_prices() -> dict[str, float]:
    """Latest mid prices from the market monitor, keyed by base currency (for valuing differences)."""
    from .statefile import read_state
    _, _, payload = read_state(Path(os.environ.get("CQP_MARKET_STATE", "/risk_state/market.json")))
    return {p.split("/")[0]: float(v["mid"]) for p, v in (payload.get("pairs") or {}).items() if v.get("mid")}


_public = None


def public_price(currency: str) -> float | None:
    """Kraken public ticker (no key) for currencies the market monitor doesn't track."""
    global _public
    try:
        import ccxt
        _public = _public or ccxt.kraken({"enableRateLimit": True})
        return float(_public.fetch_ticker(f"{currency}/USD")["last"])
    except Exception:
        return None


def exchange_reader():
    global _reader
    if _reader is None:
        _reader = ExchangeReader(READONLY_KEY)
    return _reader
ACTOR = "risk-supervisor"


@dataclass
class Bot:
    name: str
    api_url: str
    enforcement: str          # 'enforce' | 'monitor'
    state_file: str
    label: str = ""
    kind: str = "paper"       # 'paper' | 'live'
    role: str = ""
    started: str = ""
    starting_capital: float = 0.0
    active_if_exists: str = ""   # e.g. /risk_state/live.enabled: bot is ignored until that file exists


class BotClient:
    def __init__(self, bot: Bot, user: str, password: str, timeout: float = 15):
        self.bot, self.auth, self.timeout = bot, (user, password), timeout

    def _get(self, path: str):
        r = requests.get(f"{self.bot.api_url}/{path}", auth=self.auth, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, payload: dict | None = None):
        r = requests.post(f"{self.bot.api_url}/{path}", auth=self.auth, json=payload or {}, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def account(self) -> tuple[float, float, list[dict], str]:
        """(equity_total, open_value, open_trades, bot_state). Also keeps the last balance for reconciliation."""
        bal = self._get("balance")
        trades = self._get("status")
        state = self._get("show_config").get("state", "unknown")
        open_value = sum(float(t.get("amount") or 0) * float(t.get("current_rate") or 0) for t in trades)
        self.last_holdings = {c["currency"]: float(c.get("balance") or 0) for c in bal.get("currencies", [])}
        total = float(bal.get("total_bot") or bal["total"]) if self.bot.kind == "live" else float(bal["total"])
        return total, open_value, trades, str(state).lower()

    def pause(self):
        return self._post("stopentry")

    def resume(self):
        return self._post("start")

    def exit_trade(self, trade_id, amount: float | None = None):
        payload = {"tradeid": str(trade_id), "ordertype": "market"}
        if amount is not None:
            payload["amount"] = amount
        return self._post("forceexit", payload)


def load_bots() -> list[Bot]:
    known = set(Bot.__dataclass_fields__)
    bots = [Bot(**{k: v for k, v in b.items() if k in known}) for b in json.loads(BOTS_FILE.read_text())]
    return [b for b in bots if not b.active_if_exists or Path(b.active_if_exists).exists()]


def telegram(cfg: dict, text: str) -> None:
    tg = cfg.get("telegram", {})
    if not tg.get("token") or not tg.get("chat_id"):
        return
    try:
        requests.post(f"https://api.telegram.org/bot{tg['token']}/sendMessage",
                      data={"chat_id": tg["chat_id"], "text": text}, timeout=15)
    except requests.RequestException:
        log.warning("telegram alert failed")


def approved_limits_hash(conn) -> str | None:
    row = conn.execute("SELECT subject FROM approvals WHERE kind='risk_limits' ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def get_state(conn, bot: str) -> dict:
    row = conn.execute("SELECT mode, reason, since, reset_at, actions_done FROM risk_state WHERE bot=%s",
                       (bot,)).fetchone()
    if not row:
        conn.execute("INSERT INTO risk_state(bot, mode, reason) VALUES (%s, %s, %s)", (bot, NORMAL, "initial"))
        return {"mode": NORMAL, "reason": "initial", "since": None, "reset_at": None, "actions_done": []}
    return dict(zip(("mode", "reason", "since", "reset_at", "actions_done"), row))


def run_actions(client: BotClient, actions: list[str], trades: list[dict], fraction: float,
                done: list[str]) -> list[str]:
    """Execute one-time actions not yet done for this event. Returns the updated done-list."""
    for action in actions:
        if action in done:
            continue
        if action == "pause":
            client.pause()
        elif action == "resume":
            if "pause" not in done:        # only undo a pause WE made; never override the owner's manual pause
                continue
            client.resume()
        elif action == "reduce":
            for t in trades:
                client.exit_trade(t["trade_id"], amount=float(t["amount"]) * fraction)
        elif action == "exit_all":
            client.exit_trade("all")
        done = done + [action]
    return done


def tick(conn, bot: Bot, client: BotClient | None, limits, cfg: dict, now: datetime) -> dict:
    st = get_state(conn, bot.name)
    config_ok = approved_limits_hash(conn) == limits.sha256
    data_ok, trades, bot_state = True, [], "unknown"
    try:
        equity, open_value, trades, bot_state = client.account()
        equity -= open_value * limits.costs["fee_per_side"]          # conservative: net of exit fees
        conn.execute("INSERT INTO equity_snapshots(bot, ts, equity, open_value, source) VALUES (%s,%s,%s,%s,%s)",
                     (bot.name, now, equity, open_value, "paper-api"))
    except Exception as e:                                          # never assume; mark unknown
        log.warning("%s: account fetch failed: %s", bot.name, e)
        data_ok = False
    recon_detail = None
    if data_ok and bot.kind == "live":
        try:
            holdings = exchange_reader().holdings()
        except Exception as e:
            log.warning("%s: exchange balance check failed: %s", bot.name, e)
            holdings, data_ok = None, False
        if holdings is not None:
            client.last_holdings = holdings
    if data_ok and getattr(client, "last_holdings", None) is not None:
        prices = market_prices()
        prices.update({t["pair"].split("/")[0]: float(t.get("current_rate") or 0) for t in trades})
        for cur in client.last_holdings:
            if cur not in prices and cur not in ("USD", "KFEE"):
                p = public_price(cur)            # e.g. dust of a coin dropped from the list: value it, don't guess
                if p:
                    prices[cur] = p
        rec = reconcile(trades, client.last_holdings, prices)
        if not rec.ok:
            data_ok, recon_detail = False, rec.mismatches
            log.warning("%s: reconciliation mismatch: %s", bot.name, rec.mismatches)

    _, week0 = period_starts(now)
    rows = conn.execute("SELECT ts, equity FROM equity_snapshots WHERE bot=%s AND ts >= %s ORDER BY ts",
                        (bot.name, week0 - timedelta(days=1))).fetchall()
    if not rows:
        write_state(bot.state_file, bot.name, RECONCILING, "no equity data yet")
        return {"mode": RECONCILING}
    hwm_row = conn.execute("SELECT max(equity) FROM equity_snapshots WHERE bot=%s AND (%s::timestamptz IS NULL OR ts >= %s)",
                           (bot.name, st["reset_at"], st["reset_at"])).fetchone()
    history = [(r[0], float(r[1])) for r in rows]
    m = compute_metrics(history, now, reset_at=st["reset_at"], hwm=float(hwm_row[0]) if hwm_row[0] else None)
    out = decide(m, limits, st["mode"], st["since"], now, config_ok=config_ok, data_ok=data_ok)

    metrics = {"equity": round(m.equity, 2), "hwm": round(m.hwm, 2), "drawdown": round(m.drawdown, 4),
               "daily_loss": round(m.daily_loss, 4), "weekly_loss": round(m.weekly_loss, 4),
               "bot_state": bot_state, "reconciliation": recon_detail or "ok"}
    done = st["actions_done"] if not out.new_event else []
    executed: list[str] = []
    if bot.enforcement == "enforce" and out.actions and data_ok:
        try:
            new_done = run_actions(client, out.actions, trades,
                                   limits.account["weekly_breach_reduce_fraction"], done)
            executed = [a for a in new_done if a not in done]
            done = new_done
        except Exception as e:
            log.error("%s: enforcement action failed: %s", bot.name, e)
            telegram(cfg, f"🚨 RISK ENGINE could not act on {bot.name}: {e}. Use /stopentry manually.")

    changed = out.mode != st["mode"]
    if changed or out.new_event:
        conn.execute("""INSERT INTO risk_events(bot, enforcement, from_mode, to_mode, reason, metrics, actions)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                     (bot.name, bot.enforcement, st["mode"], out.mode, out.reason, json.dumps(metrics),
                      json.dumps(executed)))
        db.audit(conn, ACTOR, f"mode {st['mode']} -> {out.mode}",
                 {"bot": bot.name, "reason": out.reason, "metrics": metrics, "executed": executed,
                  "enforcement": bot.enforcement})
        prefix = "🛑" if out.mode in (HALTED, WEEKLY_LOCK) else ("⚠️" if out.mode != NORMAL else "✅")
        tag = "" if bot.enforcement == "enforce" else " [MONITOR ONLY: no action taken]"
        telegram(cfg, f"{prefix} Risk engine · {bot.label or bot.name}{tag}\n{st['mode']} → {out.mode}: {out.reason}\n"
                      f"Equity ${m.equity:,.2f} · drawdown {m.drawdown:.1%} · day loss {m.daily_loss:.1%} · week loss {m.weekly_loss:.1%}"
                      + (f"\nActions: {', '.join(executed)}" if executed else "")
                      + ("\nManual resume required (authenticator code)." if out.mode in (HALTED, WEEKLY_LOCK) else ""))
    since = now if changed else st["since"]
    conn.execute("""UPDATE risk_state SET mode=%s, reason=%s, since=COALESCE(%s, since), actions_done=%s,
                    updated_at=now() WHERE bot=%s""",
                 (out.mode, out.reason, since, json.dumps(done), bot.name))
    extra = {"metrics": metrics, "enforcement": bot.enforcement}
    if bot.kind == "live":
        cap = approved_capital(conn, bot.name)
        extra.update({"live_authorized": cap is not None and out.mode == NORMAL, "approved_capital": cap})
    write_state(bot.state_file, bot.name, out.mode, out.reason, extra)
    return {"mode": out.mode, **metrics}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    conn = db.connect()
    db.migrate(conn)
    cfg = json.loads(PRIVATE_CONFIG.read_text())
    api = cfg["api_server"]
    while not stop["flag"]:
        now = datetime.now(timezone.utc)
        try:
            limits = limits_mod.load(LIMITS_FILE)
        except Exception as e:                                       # invalid file -> lock everything
            log.error("risk limits invalid: %s", e)
            for bot in load_bots():
                write_state(bot.state_file, bot.name, "CONFIG_LOCK", f"limits invalid: {e}")
            time.sleep(60)
            continue
        for bot in load_bots():
            try:
                tick(conn, bot, BotClient(bot, api["username"], api["password"]), limits, cfg, now)
            except Exception:
                log.exception("%s: tick failed", bot.name)
                write_state(bot.state_file, bot.name, RECONCILING, "supervisor error")
        time.sleep(limits.supervisor["poll_seconds"])


if __name__ == "__main__":
    main()
