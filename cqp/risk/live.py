"""Live-trading authorization (Phase 6, decision D23). Two independent keys must both say yes before a real
order: (1) the server-side live config written by scripts/go-live.sh, (2) an owner approval recorded with an
authenticator code, which the supervisor publishes in the bot's state file. Capital is capped at the approved
amount; extra money in the exchange account is ignored until the owner approves a higher amount."""
from __future__ import annotations

import json
from pathlib import Path


def approved_capital(conn, bot: str) -> float | None:
    row = conn.execute("SELECT note FROM approvals WHERE kind='live_capital' AND subject=%s ORDER BY id DESC LIMIT 1",
                       (bot,)).fetchone()
    if not row:
        return None
    try:
        return float(json.loads(row[0])["capital_usd"])
    except Exception:
        return None


def live_entry_check(dry_run: bool, state_payload: dict, available_capital: float | None) -> tuple[bool, str]:
    """Called by the strategy before every entry. Paper bots always pass this check."""
    if dry_run:
        return True, "paper"
    if not state_payload.get("live_authorized"):
        return False, "live trading not authorized by the owner"
    approved = state_payload.get("approved_capital")
    if approved is None or available_capital is None:
        return False, "approved capital unknown"
    if float(available_capital) > float(approved) + 0.01:
        return False, f"bot capital ${available_capital} exceeds approved ${approved}"
    return True, "live authorized"


class ExchangeReader:
    """Read-only view of exchange balances using a separate VIEW-ONLY API key (never the trading key)."""

    def __init__(self, key_file: Path):
        import ccxt
        cfg = json.loads(Path(key_file).read_text())
        self.ex = ccxt.kraken({"apiKey": cfg["key"], "secret": cfg["secret"], "enableRateLimit": True})

    def holdings(self) -> dict[str, float]:
        bal = self.ex.fetch_balance()
        return {c: float(v) for c, v in (bal.get("total") or {}).items() if v}
