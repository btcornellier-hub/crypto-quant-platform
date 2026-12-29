"""Loading, validating and fingerprinting the approved risk limits. Standard library only."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "risk_limits.json"

# Absolute ceilings no configuration may exceed, whatever is approved (defence in depth).
HARD_CEILINGS = {
    "max_position_pct": 0.25,
    "max_exposure_pct": 1.00,   # spot only: can never exceed 100% of equity (no leverage)
    "risk_per_trade_pct": 0.02,
    "daily_loss_pct": 0.10,
    "weekly_loss_pct": 0.20,
    "max_drawdown_pct": 0.30,
}


# Per-bot overrides may change position SIZING only. Loss limits (daily/weekly/drawdown) are always account-wide.
OVERRIDE_KEYS = {"risk_per_trade_pct", "max_position_pct", "max_exposure_pct"}


class LimitsError(ValueError):
    pass


@dataclass(frozen=True)
class Limits:
    raw: dict
    sha256: str

    @property
    def account(self) -> dict:
        return self.raw["account"]

    @property
    def filters(self) -> dict:
        return self.raw["entry_filters"]

    @property
    def costs(self) -> dict:
        return self.raw["costs"]

    @property
    def supervisor(self) -> dict:
        return self.raw["supervisor"]

    def for_bot(self, name: str) -> "Limits":
        """Limits for one bot: the account section with that bot's approved sizing overrides applied.
        Same sha256 (the owner approves the whole file, overrides included)."""
        ov = (self.raw.get("bot_overrides") or {}).get(name)
        if not ov:
            return self
        raw = {**self.raw, "account": {**self.raw["account"], **{k: v for k, v in ov.items() if k in OVERRIDE_KEYS}}}
        return Limits(raw=raw, sha256=self.sha256)


def file_sha256(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate(raw: dict) -> None:
    try:
        acct, filt, costs = raw["account"], raw["entry_filters"], raw["costs"]
    except KeyError as e:
        raise LimitsError(f"missing section {e}") from e
    for key, ceiling in HARD_CEILINGS.items():
        v = acct.get(key)
        if not isinstance(v, (int, float)) or not (0 < v <= ceiling):
            raise LimitsError(f"account.{key}={v!r} must be in (0, {ceiling}]")
    if acct["max_position_pct"] > acct["max_exposure_pct"]:
        raise LimitsError("max_position_pct cannot exceed max_exposure_pct")
    if not (acct["daily_loss_pct"] <= acct["weekly_loss_pct"] <= acct["max_drawdown_pct"]):
        raise LimitsError("expected daily_loss_pct <= weekly_loss_pct <= max_drawdown_pct")
    if not (0 < acct.get("weekly_breach_reduce_fraction", 0) <= 1):
        raise LimitsError("weekly_breach_reduce_fraction must be in (0, 1]")
    if filt.get("allow_add_to_losing_position") is not False:
        raise LimitsError("averaging down into losing positions must stay disabled")
    for key in ("max_entries_per_day", "max_positions_per_group", "max_data_age_seconds"):
        if not isinstance(filt.get(key), int) or filt[key] <= 0:
            raise LimitsError(f"entry_filters.{key} must be a positive integer")
    for bot, ov in (raw.get("bot_overrides") or {}).items():
        if bot.startswith("$"):
            continue
        if not isinstance(ov, dict) or not ov:
            raise LimitsError(f"bot_overrides.{bot} must be a non-empty object")
        bad = set(ov) - OVERRIDE_KEYS
        if bad:
            raise LimitsError(f"bot_overrides.{bot}: only sizing keys may be overridden, not {sorted(bad)}")
        merged = {**acct, **ov}
        for key in OVERRIDE_KEYS:
            v = merged[key]
            if not isinstance(v, (int, float)) or not (0 < v <= HARD_CEILINGS[key]):
                raise LimitsError(f"bot_overrides.{bot}.{key}={v!r} must be in (0, {HARD_CEILINGS[key]}]")
        if merged["max_position_pct"] > merged["max_exposure_pct"]:
            raise LimitsError(f"bot_overrides.{bot}: max_position_pct cannot exceed max_exposure_pct")
    for key in ("fee_per_side", "slippage_allowance"):
        v = costs.get(key)
        if not isinstance(v, (int, float)) or not (0 <= v < 0.05):
            raise LimitsError(f"costs.{key}={v!r} out of range")


def load(path: Path | str = DEFAULT_PATH) -> Limits:
    path = Path(path)
    raw = json.loads(path.read_text())
    validate(raw)
    return Limits(raw=raw, sha256=file_sha256(path))
