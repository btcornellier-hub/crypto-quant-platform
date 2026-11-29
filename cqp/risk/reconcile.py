"""Reconciliation: does the bot's own record of open positions match the account's holdings?
Paper: the bot's simulated wallet. Live (Phase 6): the exchange balances via a read-only key.
Any unexplained difference -> RECONCILING (no new entries) until it is resolved."""
from __future__ import annotations

from dataclasses import dataclass, field

DUST_USD = 1.0          # differences below this value are ignored (rounding, fee dust)
REL_TOL = 0.01          # 1% relative tolerance on quantities
IGNORE = {"KFEE"}       # Kraken fee credits: not an asset the bot trades


@dataclass
class Reconciliation:
    ok: bool
    mismatches: list[dict] = field(default_factory=list)


def reconcile(open_trades: list[dict], holdings: dict[str, float], prices: dict[str, float],
              stake_currency: str = "USD") -> Reconciliation:
    """open_trades: bot records [{'pair': 'BTC/USD', 'amount': 0.01}...]
    holdings: account balances by currency {'BTC': 0.01, 'USD': 900.0}
    prices: last price by base currency, for valuing differences."""
    expected: dict[str, float] = {}
    for t in open_trades:
        base = t["pair"].split("/")[0]
        expected[base] = expected.get(base, 0.0) + float(t["amount"])
    mismatches = []
    for cur in set(expected) | {c for c in holdings if c != stake_currency and c not in IGNORE}:
        exp, act = expected.get(cur, 0.0), float(holdings.get(cur, 0.0))
        diff = act - exp
        rel = abs(diff) / exp if exp > 0 else (float("inf") if act > 0 else 0.0)
        price = prices.get(cur)
        if not price:
            # Can't value it: anything more than a trace amount of an unknown coin is a mismatch (fail closed)
            if abs(diff) > 1e-8 and rel > REL_TOL:
                mismatches.append({"currency": cur, "bot_records": exp, "account": act, "difference_usd": None})
            continue
        value = abs(diff) * float(price)
        if value > DUST_USD and rel > REL_TOL:
            mismatches.append({"currency": cur, "bot_records": exp, "account": act, "difference_usd": round(value, 2)})
    return Reconciliation(not mismatches, mismatches)
