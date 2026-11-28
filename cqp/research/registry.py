"""Append-only trial registry. Every engine run through cqp.research.run is recorded here
automatically (including failures), and the holdout can be opened only once per spec version."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "research" / "trial_registry.jsonl"
SPECS = ROOT / "strategies" / "specs.json"


class HoldoutLocked(RuntimeError):
    pass


def spec_hash(family: str) -> str:
    fam = json.loads(SPECS.read_text())["families"][family]
    return hashlib.sha256(json.dumps(fam, sort_keys=True).encode()).hexdigest()[:16]


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def entries() -> list[dict]:
    if not REGISTRY.exists():
        return []
    return [json.loads(l) for l in REGISTRY.read_text().splitlines() if l.strip()]


def check_holdout(family: str) -> None:
    h = spec_hash(family)
    if any(e["family"] == family and e["split"] == "holdout" and e["spec_hash"] == h for e in entries()):
        raise HoldoutLocked(f"holdout already opened for {family} spec {h}; a new spec version is required")


def record(family: str, params: dict, split: str, cost_mult: float, delay: int, summary: dict,
           purpose: str) -> dict:
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    e = {"id": len(entries()) + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "family": family, "spec_hash": spec_hash(family), "commit": _commit(), "split": split,
         "params": params, "cost_mult": cost_mult, "delay": delay, "purpose": purpose,
         "summary": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in summary.items()}}
    with REGISTRY.open("a") as f:
        f.write(json.dumps(e, default=str) + "\n")
    return e
