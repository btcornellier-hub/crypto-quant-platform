"""Telegram management bot ("bot B"). Owner-only. Deterministic commands first; free text goes to the
AI assistant (read-only tools). Commands that INCREASE risk need an authenticator code; commands that
REDUCE risk (pause, emergency) do not, so you can always stop things quickly.
  python -m cqp.ai.bot      (container 'assistant')"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

from cqp import db
from cqp.ops import data as D
from cqp.ops import reports
from cqp.ops.telegram import Telegram
from cqp.risk import approvals
from cqp.risk.gate import NORMAL, RESUMING
from .assistant import Assistant
from .gateway import BudgetExceeded, Gateway

log = logging.getLogger("assistant-bot")
SECRETS = Path(os.environ.get("CQP_ASSISTANT_FILE", "/run/secrets/assistant"))

HELP = """Commands (PAPER trading; no real money):
/status: quick summary
/report: daily report now · /weekly: weekly report
/export: download all data as spreadsheets (CSV)
/risk: risk engine status
/budget: AI spending this month
/proposals: proposals awaiting your decision
/requests: research questions in the queue

Controls:
/pause: stop ALL bots from opening new trades (no code needed)
/unpause CODE: allow new trades again (authenticator code)
/resume BOT CODE reason…: clear a risk lock after review
/approve ID CODE · /reject ID: decide on a proposal
/emergency CONFIRM: stop new trades AND close all open positions

Or just ask a question, e.g. "Are we beating Bitcoin?" or "Why did we lose money this week?\""""


class Bot:
    def __init__(self, conn, tg: Telegram, assistant: Assistant | None):
        self.conn, self.tg, self.assistant = conn, tg, assistant
        self.auth = D.api_auth()

    # ---------- helpers ----------
    def _apis(self):
        return [D.BotAPI(b, self.auth) for b in D.load_bots()]

    def _audit(self, action: str, detail: dict | None = None):
        db.audit(self.conn, "owner:telegram", action, detail or {})

    # ---------- commands ----------
    def handle(self, text: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        if not text.startswith("/"):
            return self.ask(text)
        cmd, *args = text.split()
        cmd = cmd.split("@")[0].lower()
        fn = getattr(self, "cmd_" + cmd[1:], None)
        return fn(args) if fn else "Unknown command. /help lists them."

    def cmd_start(self, _):
        return HELP

    cmd_help = cmd_start

    def cmd_status(self, _):
        lines = ["PAPER status:"]
        for b in D.all_bots():
            if b.get("error"):
                lines.append(f"• {b['bot']}: ⚠️ {b['error']}")
                continue
            lines.append(f"• {b['label']}: {reports.money(b['equity'])} ({reports.pct(b['return_since_start'])}), "
                         f"{len(b['open_positions'])} open, {b['closed_trades']} closed, bot {b['state']}")
        for m in D.risk_status(self.conn)["modes"]:
            lines.append(f"Risk {m['bot']}: {m['mode']}")
        reg = D.market_status().get("bitcoin_regime", {})
        lines.append(f"Bitcoin regime: {reg.get('label', 'UNKNOWN')}")
        return "\n".join(lines)

    def cmd_report(self, _):
        return reports.build(self.conn, weekly=False)

    def cmd_weekly(self, _):
        return reports.build(self.conn, weekly=True)

    def cmd_export(self, _):
        self.tg.send_document(f"crypto-bot-export-{datetime.now(timezone.utc):%Y%m%d}.zip", reports.export_zip(self.conn),
                              "Data export (PAPER results). Open the CSVs in Excel/Sheets.")
        return "Export sent."

    def cmd_risk(self, _):
        r = D.risk_status(self.conn, days=7)
        out = [f"{m['bot']}: {m['mode']} ({m['reason']})" for m in r["modes"]]
        out += [f"{e['ts']} {e['bot']}: {e['change']}" for e in r["events"][-8:]] or ["No risk events in 7 days."]
        return "\n".join(out)

    def cmd_budget(self, _):
        c = D.costs(self.conn, [])
        by = ", ".join(f"{k} ${v:.2f}" for k, v in c["ai_by_task"].items()) or "none"
        return f"AI this month: ${c['ai_month_to_date_usd']:.2f} of ${c['ai_budget_usd']:.2f} ({by})."

    def cmd_proposals(self, _):
        rows = self.conn.execute("SELECT id, title, author, ts FROM proposals WHERE status='open' ORDER BY id").fetchall()
        return "\n".join(f"#{r[0]} {r[1]} (by {r[2]}, {r[3]:%d %b})" for r in rows) or "No open proposals."

    def cmd_requests(self, _):
        rows = self.conn.execute("SELECT id, title, ts FROM journal WHERE kind='research_request' AND 'open' = ANY(tags) "
                                 "ORDER BY id").fetchall()
        return "\n".join(f"#{r[0]} {r[1]} ({r[2]:%d %b})" for r in rows) or "No queued research requests."

    def cmd_pause(self, _):
        done = []
        for api in self._apis():
            try:
                api.post("stopentry")
                done.append(api.bot.name)
            except Exception as e:
                done.append(f"{api.bot.name} FAILED ({e})")
        self._audit("pause_all", {"result": done})
        return "Paused new entries: " + ", ".join(done) + ". Open positions keep their stops. /unpause CODE to resume."

    def cmd_unpause(self, args):
        if not args:
            return "Usage: /unpause CODE"
        ok, msg = approvals.verify(self.conn, args[0], "owner:telegram")
        if not ok:
            return msg
        locked = [m["bot"] for m in D.risk_status(self.conn)["modes"] if m["mode"] not in (NORMAL, RESUMING)]
        done = []
        for api in self._apis():
            if api.bot.name in locked:
                done.append(f"{api.bot.name} skipped (risk engine {api.bot.name} is locked; use /resume)")
                continue
            api.post("start")
            done.append(api.bot.name)
        self._audit("unpause_all", {"result": done})
        return "Resumed: " + ", ".join(done)

    def cmd_resume(self, args):
        if len(args) < 3:
            return "Usage: /resume BOT CODE what-you-reviewed"
        bot, code, reason = args[0], args[1], " ".join(args[2:])
        row = self.conn.execute("SELECT mode FROM risk_state WHERE bot=%s", (bot,)).fetchone()
        if not row:
            return f"Unknown bot {bot}."
        if row[0] == NORMAL:
            return f"{bot} is already NORMAL."
        ok, msg = approvals.verify(self.conn, code, "owner:telegram")
        if not ok:
            return msg
        now = datetime.now(timezone.utc)
        self.conn.execute("INSERT INTO approvals(kind, subject, note, verified_by) VALUES ('resume', %s, %s, 'totp')",
                          (bot, reason))
        self.conn.execute("UPDATE risk_state SET mode=%s, reason=%s, since=%s, reset_at=%s, actions_done='[\"pause\"]', "
                          "updated_at=now() WHERE bot=%s", (RESUMING, "owner approved resume (telegram)", now, now, bot))
        self._audit("resume", {"bot": bot, "from_mode": row[0], "reason": reason})
        return f"{bot}: resume approved. Entries re-enable within about a minute; loss baselines restart now."

    def cmd_approve(self, args):
        if len(args) < 2 or not args[0].isdigit():
            return "Usage: /approve ID CODE"
        pid = int(args[0])
        row = self.conn.execute("SELECT title, status FROM proposals WHERE id=%s", (pid,)).fetchone()
        if not row or row[1] != "open":
            return f"No open proposal #{pid}."
        ok, msg = approvals.verify(self.conn, args[1], "owner:telegram")
        if not ok:
            return msg
        self.conn.execute("INSERT INTO approvals(kind, subject, note, verified_by) VALUES ('proposal', %s, %s, 'totp')",
                          (str(pid), row[0]))
        self.conn.execute("UPDATE proposals SET status='approved' WHERE id=%s", (pid,))
        self._audit("approve_proposal", {"id": pid, "title": row[0]})
        return (f"Approved #{pid}: {row[0]}. Nothing changes automatically: the change will be built and tested "
                "in a Claude Code session (say 'implement approved proposals').")

    def cmd_reject(self, args):
        if not args or not args[0].isdigit():
            return "Usage: /reject ID"
        n = self.conn.execute("UPDATE proposals SET status='rejected' WHERE id=%s AND status='open'", (int(args[0]),)).rowcount
        self._audit("reject_proposal", {"id": int(args[0])})
        return f"Rejected #{args[0]}." if n else f"No open proposal #{args[0]}."

    def cmd_emergency(self, args):
        if not args or args[0] != "CONFIRM":
            return "This stops ALL new trades and closes ALL open positions. Send /emergency CONFIRM to proceed."
        out = []
        for api in self._apis():
            try:
                api.post("stopentry")
                api.post("forceexit", {"tradeid": "all", "ordertype": "market"})
                out.append(f"{api.bot.name}: paused and closing all positions")
            except Exception as e:
                out.append(f"{api.bot.name}: FAILED ({e}). Use the dashboard or server console.")
        self._audit("emergency", {"result": out})
        return "\n".join(out) + "\nResume later with /unpause CODE."

    def ask(self, question: str) -> str:
        if not self.assistant:
            return "The AI assistant isn't configured (no API key). Commands still work: /help"
        try:
            turn = self.assistant.ask(question)
        except BudgetExceeded as e:
            return f"AI paused: {e}. Commands and reports still work. Budget resets on the 1st."
        except Exception as e:
            log.exception("assistant failed")
            return f"The assistant hit an error ({type(e).__name__}). Commands still work: /help"
        return f"{turn.text}\n\n(AI cost ${turn.cost_usd:.3f})"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    s = json.loads(SECRETS.read_text())
    conn = db.connect()
    db.migrate(conn)
    tg = Telegram(s["telegram_token"], s["chat_id"])
    costs = json.loads((D.CONFIG_DIR / "costs.json").read_text())
    assistant = None
    if s.get("anthropic_api_key"):
        gw = Gateway(conn, s["anthropic_api_key"], float(costs["ai_monthly_budget_usd"]),
                     model=s.get("model", "claude-opus-5-5"))
        assistant = Assistant(conn, gw)
    bot = Bot(conn, tg, assistant)
    owner = str(s["chat_id"])
    offset = None
    log.info("assistant bot running")
    while not stop["flag"]:
        try:
            for u in tg.updates(offset):
                offset = u["update_id"] + 1
                msg = u.get("message") or {}
                chat = str((msg.get("chat") or {}).get("id"))
                if chat != owner:
                    log.warning("ignored message from non-owner chat %s", chat)
                    continue
                text = msg.get("text", "")
                reply = bot.handle(text)
                if reply:
                    tg.send(reply)
        except Exception:
            log.exception("polling error")
            time.sleep(10)


if __name__ == "__main__":
    main()
