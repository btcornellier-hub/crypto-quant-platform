"""Daily and weekly owner reports (deterministic, no AI). Labels every number's source.
  python -m cqp.ops.reports daily|weekly|print-daily|print-weekly|export"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from cqp import db
from . import data as D
from .telegram import Telegram

ASSISTANT_SECRETS = Path(os.environ.get("CQP_ASSISTANT_FILE", "/run/secrets/assistant"))


def money(x) -> str:
    return "n/a" if x is None else (f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}")


def pct(x, digits=1) -> str:
    return "n/a" if x is None else f"{x * 100:+.{digits}f}%"


def _bot_block(b: dict, weekly: bool) -> list[str]:
    if b.get("error"):
        return [f"• {b['label']}: ⚠️ {b['error']}"]
    lines = [f"• {b['label']} [{b['kind']}]",
             f"  Value {money(b['equity'])} ({pct(b['return_since_start'])} since {b['started']}, start {money(b['starting_capital'])})",
             f"  Today {money(b['today_pnl'])} · 7 days {money(b['last_7d_pnl'])} · realized {money(b['realized_pnl'])} · unrealized {money(b['unrealized_pnl'])}",
             f"  Trades closed {b['closed_trades']} ({b['wins']}W/{b['losses']}L) · fees {money(b['fees_paid'])} · invested {b['exposure']:.0%} · worst drop {b['max_drawdown']:.1%}"]
    for p in b["open_positions"]:
        lines.append(f"  ↳ open {p['pair']}: {money(p['stake'])} at {p['profit_pct']:+.1f}%, stop {p['stop']}")
    if weekly:
        for t in b["recent_closed"][-5:]:
            lines.append(f"  ↳ closed {t['pair']} {money(t['pnl'])} ({t['pct']:+.1f}%, {t['reason']}) {t['closed']}")
    return lines


def build(conn, weekly: bool = False) -> str:
    bots = D.all_bots()
    risk = D.risk_status(conn, days=7 if weekly else 1)
    mkt = D.market_status()
    health = D.system_health(bots)
    cost = D.costs(conn, bots)
    dq = D.data_quality(conn)
    now = datetime.now(timezone.utc).strftime("%a %d %b %Y")
    L = [f"{'📊 WEEKLY' if weekly else '🗓 DAILY'} REPORT · {now}",
         ("⚠️ Includes LIVE (real money) results, marked [LIVE]. Other bots are [PAPER] (simulated)."
          if any(b.get("kind") == "LIVE" for b in bots) else
          "All results below are PAPER (simulated money). No real money is at risk."), ""]
    L.append("1) Money")
    for b in bots:
        L += _bot_block(b, weekly)
    start = min((b.get("started") for b in bots if b.get("started")), default=None)
    if start:
        bm = D.benchmark_since(conn, start)
        L.append(f"  Benchmarks since {start}: Bitcoin {pct(bm.get('BTC/USD'))} · Ethereum {pct(bm.get('ETH/USD'))} · cash +0.0%")
    L += ["", "2) Risk"]
    for m in risk["modes"]:
        L.append(f"  {m['bot']}: {m['mode']}" + ("" if m["mode"] == "NORMAL" else f" ({m['reason']})"))
    L.append(f"  Limits v{risk['limits']['version']}: {risk['limits']['risk_per_trade_pct']:.2%} per trade, "
             f"max {risk['limits']['max_exposure_pct']:.0%} invested, daily/weekly/drawdown "
             f"{risk['limits']['daily_loss_pct']:.0%}/{risk['limits']['weekly_loss_pct']:.0%}/{risk['limits']['max_drawdown_pct']:.0%}")
    if risk["events"]:
        L.append(f"  Risk events ({'7 days' if weekly else '24h'}):")
        L += [f"   - {e['ts']} {e['bot']}: {e['change']} ({e['reason']})" for e in risk["events"][-8:]]
    else:
        L.append("  No risk events.")
    L += ["", "3) Market"]
    if mkt.get("error"):
        L.append(f"  ⚠️ {mkt['error']}")
    else:
        reg = mkt["bitcoin_regime"]
        counts: dict = {}
        for v in mkt["pairs"].values():
            counts[v["regime"]] = counts.get(v["regime"], 0) + 1
        L.append(f"  Bitcoin regime: {reg.get('label', 'UNKNOWN')}{' (high volatility)' if reg.get('high_vol') else ''} · "
                 + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))
        L.append("  Data problems: " + (", ".join(f"{d['pair']} {d['flags']}" for d in dq) if dq else "none"))
    L += ["", "4) Costs"]
    L.append(f"  Infrastructure ≈ {money(cost['infrastructure_monthly_usd'])}/month · AI {money(cost['ai_month_to_date_usd'])} "
             f"of {money(cost['ai_budget_usd'])} budget this month · paper trading fees "
             + ", ".join(f"{k} {money(v)}" for k, v in cost["trading_fees_paper_usd"].items()))
    L += ["", "5) System health: " + ("✅ all services reporting" if health["ok"] else
                                      f"⚠️ stale: {health['stale']} unreachable: {health['bots_unreachable']}")]
    if weekly:
        L += ["", "6) Evidence (is there a real edge yet?)"]
        for b in bots:
            if b.get("error"):
                continue
            e = D.evidence_progress(b)
            ci = f", 90% range of avg/trade {money(e['avg_pnl_ci90'][0])} to {money(e['avg_pnl_ci90'][1])}" if e["avg_pnl_ci90"] else ""
            L.append(f"  {b['bot']}: {e['days']}/{e['days_needed']} days, {e['closed_trades']}/{e['trades_needed']} trades"
                     f"{', avg ' + money(e['avg_pnl_per_trade']) + '/trade' if e['avg_pnl_per_trade'] is not None else ''}{ci}")
        r = D.research_summary(conn)
        L += ["", "7) Research"]
        L.append(f"  Backtest runs logged: {r['backtest_runs_logged']} · latest BACKTEST verdicts: "
                 + ", ".join(f"{k}={v}" for k, v in r["latest_verdicts_BACKTEST"].items()))
        L += [f"  Open request #{q['id']}: {q['title']}" for q in r["open_research_requests"]]
        L += [f"  Proposal #{p['id']} awaiting you: {p['title']}" for p in r["open_proposals"]]
        L += ["", "8) Recommendation"]
        L.append("  " + recommendation(bots, risk))
        L.append("  Decisions needed from you: " + ("approve/reject open proposals (/proposals)" if r["open_proposals"]
                                                    else "none this week"))
    return "\n".join(L)


def recommendation(bots: list[dict], risk: dict) -> str:
    """Conservative, rule-based. Never recommends adding capital before the evidence minimums are met."""
    locked = [m["bot"] for m in risk["modes"] if m["mode"] in ("HALTED", "WEEKLY_LOCK")]
    if locked:
        return f"REVIEW NEEDED: {', '.join(locked)} hit a loss limit. Read the risk events, then decide whether to resume."
    unreachable = [b["bot"] for b in bots if b.get("error")]
    if unreachable:
        return f"Check the server: {', '.join(unreachable)} not reachable."
    ready = [b["bot"] for b in bots if not b.get("error") and D.evidence_progress(b)["meets_minimums"]]
    if ready:
        return (f"{', '.join(ready)} met the paper minimums: schedule a go/no-go review (PLATFORM_V2_PLAN §10.1). "
                "No capital change is automatic.")
    return "Continue paper trading. Not enough evidence yet for any capital decision."


def export_zip(conn) -> bytes:
    """CSV exports for spreadsheets/ChatGPT/tax review: trades per bot, equity, risk events, regimes."""
    buf = io.BytesIO()
    auth = D.api_auth()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for b in D.load_bots():
            try:
                trades = D.BotAPI(b, auth).get("trades?limit=500").get("trades", [])
            except Exception:
                trades = []
            cols = ["pair", "open_date", "close_date", "open_rate", "close_rate", "amount", "stake_amount",
                    "profit_abs", "profit_pct", "fee_open_cost", "fee_close_cost", "exit_reason", "enter_tag"]
            s = io.StringIO(); w = csv.writer(s); w.writerow(["source"] + cols)
            for t in trades:
                w.writerow([b.kind.upper()] + [t.get(c) for c in cols])
            z.writestr(f"trades_{b.name}.csv", s.getvalue())
        for name, q in {"equity_snapshots.csv": "SELECT bot, ts, equity, open_value, source FROM equity_snapshots ORDER BY ts",
                        "risk_events.csv": "SELECT ts, bot, enforcement, from_mode, to_mode, reason FROM risk_events ORDER BY ts",
                        "regimes.csv": "SELECT day, pair, version, label, high_vol, close FROM regimes ORDER BY day, pair",
                        "ai_costs.csv": "SELECT ts, task, model, input_tokens, output_tokens, cache_read_tokens, usd FROM ai_costs ORDER BY ts"}.items():
            cur = conn.execute(q)
            s = io.StringIO(); w = csv.writer(s); w.writerow([d.name for d in cur.description])
            w.writerows(cur.fetchall())
            z.writestr(name, s.getvalue())
        z.writestr("README.txt", "Exported from crypto-bot. Trades are PAPER (simulated) unless marked LIVE.\n"
                                 "Equity snapshots are minute-level paper account values used by the risk engine.\n")
    return buf.getvalue()


def telegram_from_secrets() -> Telegram:
    s = json.loads(ASSISTANT_SECRETS.read_text())
    return Telegram(s["telegram_token"], s["chat_id"])


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "print-daily"
    conn = db.connect()
    db.migrate(conn)
    if cmd in ("print-daily", "print-weekly"):
        print(build(conn, weekly=cmd == "print-weekly"))
        return 0
    tg = telegram_from_secrets()
    if cmd in ("daily", "weekly"):
        tg.send(build(conn, weekly=cmd == "weekly"))
    elif cmd == "export":
        tg.send_document(f"crypto-bot-export-{datetime.now(timezone.utc):%Y%m%d}.zip", export_zip(conn),
                         "Data export (PAPER results). Open the CSVs in Excel/Sheets.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
