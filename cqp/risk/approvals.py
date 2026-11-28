"""Authenticator (TOTP) verification shared by the server CLI and the Telegram assistant.
- At most 5 failed codes per hour (then locked out for the rest of the hour).
- A code can be used only once (replay protection), even inside its validity window."""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import pyotp

from cqp import db

TOTP_FILE = Path(os.environ.get("CQP_TOTP_FILE", "/run/secrets/totp_secret"))
FAIL_WINDOW_S, MAX_FAILS = 3600, 5


def verify(conn, code: str, actor: str = "owner", totp_file: Path | None = None) -> tuple[bool, str]:
    code = str(code).strip()
    fails = conn.execute("SELECT count(*) FROM audit_log WHERE action='totp_failed' "
                         "AND ts > now() - make_interval(secs => %s)", (FAIL_WINDOW_S,)).fetchone()[0]
    if fails >= MAX_FAILS:
        return False, "Too many failed codes in the last hour. Try again later."
    if not (len(code) == 6 and code.isdigit()):
        db.audit(conn, actor, "totp_failed", {"reason": "format"})
        return False, "That isn't a 6-digit code."
    secret = (totp_file or TOTP_FILE).read_text().strip()
    totp = pyotp.TOTP(secret)
    if not totp.verify(code, valid_window=1):
        db.audit(conn, actor, "totp_failed", {})
        return False, "Code rejected. Use the current code from 'crypto-bot approvals'."
    digest = hashlib.sha256(f"{code}:{int(time.time()) // 30}".encode()).hexdigest()[:16]
    recent = conn.execute("SELECT count(*) FROM audit_log WHERE action='totp_used' AND detail->>'code' IN (%s, %s) "
                          "AND ts > now() - interval '3 minutes'",
                          (digest, hashlib.sha256(f"{code}:{int(time.time()) // 30 - 1}".encode()).hexdigest()[:16])
                          ).fetchone()[0]
    if recent:
        db.audit(conn, actor, "totp_failed", {"reason": "replay"})
        return False, "That code was already used. Wait for the next one."
    db.audit(conn, actor, "totp_used", {"code": digest})
    return True, "ok"
