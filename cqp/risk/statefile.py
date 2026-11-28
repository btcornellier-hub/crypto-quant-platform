"""Tiny JSON state file the supervisor writes and strategies read (no database driver needed in the
trading container). Writes are atomic; readers treat missing/corrupt/stale files as "unknown"."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path


def write_state(path: Path | str, bot: str, mode: str, reason: str, extra: dict | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"bot": bot, "mode": mode, "reason": reason, "written_at": time.time(), **(extra or {})}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state-")
    with os.fdopen(fd, "w") as f:
        json.dump(payload, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def read_state(path: Path | str) -> tuple[str | None, float | None, dict]:
    """Returns (mode, age_seconds, payload); (None, None, {}) when unreadable."""
    try:
        payload = json.loads(Path(path).read_text())
        return payload["mode"], max(0.0, time.time() - float(payload["written_at"])), payload
    except Exception:
        return None, None, {}
