"""Owner controls, run on the server via scripts/risk.sh. Every consequential command requires a
6-digit authenticator (TOTP) code and is written to the append-only approvals/audit tables.

  status                       show each bot's risk mode and metrics
  approve-limits --code N      approve the current config/risk_limits.json (records its hash)
  resume --bot NAME --code N   clear a lock/halt for one bot (baselines restart from now)
  totp-setup                   create the authenticator secret (first time only)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pyotp

from cqp import db
from cqp.risk import limits as limits_mod
from cqp.risk.gate import NORMAL, RESUMING

TOTP_FILE = Path(os.environ.get("CQP_TOTP_FILE", "/run/secrets/totp_secret"))
LIMITS_FILE = Path(os.environ.get("CQP_LIMITS_FILE", "/app/config/risk_limits.json"))
FAIL_WINDOW_S, MAX_FAILS = 3600, 5


def verify_code(conn, code: str) -> bool:
    fails = conn.execute("SELECT count(*) FROM audit_log WHERE actor='owner' AND action='totp_failed' "
                         "AND ts > now() - make_interval(secs => %s)", (FAIL_WINDOW_S,)).fetchone()[0]
    if fails >= MAX_FAILS:
        print("Too many failed codes in the last hour. Try again later.")
        return False
    secret = TOTP_FILE.read_text().strip()
    ok = pyotp.TOTP(secret).verify(str(code).strip(), valid_window=1)
    if not ok:
        db.audit(conn, "owner", "totp_failed", {})
        print("Code rejected. Use the current 6-digit code from your authenticator for 'crypto-bot'.")
    return ok


def cmd_status(conn, _args):
    rows = conn.execute("SELECT bot, mode, reason, since, reset_at FROM risk_state ORDER BY bot").fetchall()
    approved = conn.execute("SELECT subject, ts FROM approvals WHERE kind='risk_limits' ORDER BY id DESC LIMIT 1").fetchone()
    current = limits_mod.load(LIMITS_FILE).sha256
    print(f"Risk limits file: {'APPROVED' if approved and approved[0] == current else 'NOT APPROVED'}"
          f" (hash {current[:12]})")
    for bot, mode, reason, since, reset_at in rows:
        eq = conn.execute("SELECT equity, ts FROM equity_snapshots WHERE bot=%s ORDER BY ts DESC LIMIT 1", (bot,)).fetchone()
        print(f"- {bot}: {mode} ({reason}) since {since:%Y-%m-%d %H:%M} UTC"
              + (f"; equity ${float(eq[0]):,.2f} at {eq[1]:%H:%M} UTC" if eq else ""))


def cmd_approve_limits(conn, args):
    lim = limits_mod.load(LIMITS_FILE)          # validates against hard ceilings
    if not verify_code(conn, args.code):
        return 1
    conn.execute("INSERT INTO approvals(kind, subject, note, verified_by) VALUES ('risk_limits', %s, %s, 'totp')",
                 (lim.sha256, args.note or f"version {lim.raw.get('version')}"))
    db.audit(conn, "owner", "approve_risk_limits", {"sha256": lim.sha256, "account": lim.account})
    print(f"Approved risk limits version {lim.raw.get('version')} (hash {lim.sha256[:12]}).")
    return 0


def cmd_resume(conn, args):
    row = conn.execute("SELECT mode, reason FROM risk_state WHERE bot=%s", (args.bot,)).fetchone()
    if not row:
        print(f"Unknown bot {args.bot!r}.")
        return 1
    if row[0] == NORMAL:
        print(f"{args.bot} is already NORMAL; nothing to resume.")
        return 0
    if not args.reason:
        print("Please add --reason \"...\" (what you reviewed before resuming). It is stored in the audit log.")
        return 1
    if not verify_code(conn, args.code):
        return 1
    now = datetime.now(timezone.utc)
    conn.execute("INSERT INTO approvals(kind, subject, note, verified_by) VALUES ('resume', %s, %s, 'totp')",
                 (args.bot, args.reason))
    conn.execute("UPDATE risk_state SET mode=%s, reason=%s, since=%s, reset_at=%s, actions_done='[\"pause\"]', "
                 "updated_at=now() WHERE bot=%s", (RESUMING, "owner approved resume", now, now, args.bot))
    db.audit(conn, "owner", "resume", {"bot": args.bot, "from_mode": row[0], "reason": args.reason})
    print(f"{args.bot}: resume approved. The supervisor re-enables entries within about a minute; "
          "loss baselines restart from now.")
    return 0


def cmd_totp_setup(_conn, args):
    if TOTP_FILE.exists() and TOTP_FILE.read_text().strip():
        print("An authenticator secret already exists; not replacing it.")
        return 1
    secret = pyotp.random_base32()
    TOTP_FILE.write_text(secret)
    os.chmod(TOTP_FILE, 0o600)
    uri = pyotp.TOTP(secret).provisioning_uri(name="owner", issuer_name="crypto-bot")
    print(uri)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="risk")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    a = sub.add_parser("approve-limits"); a.add_argument("--code", required=True); a.add_argument("--note")
    r = sub.add_parser("resume"); r.add_argument("--bot", required=True); r.add_argument("--code", required=True)
    r.add_argument("--reason")
    sub.add_parser("totp-setup")
    args = p.parse_args(argv)
    if args.cmd == "totp-setup":
        return cmd_totp_setup(None, args)
    conn = db.connect()
    db.migrate(conn)
    return {"status": cmd_status, "approve-limits": cmd_approve_limits, "resume": cmd_resume}[args.cmd](conn, args) or 0


if __name__ == "__main__":
    sys.exit(main())
