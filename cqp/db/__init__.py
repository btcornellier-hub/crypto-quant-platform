"""PostgreSQL access and migrations for the platform database."""
from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).parent / "migrations"


def dsn() -> str:
    if os.environ.get("CQP_DSN"):
        return os.environ["CQP_DSN"]
    pw_file = os.environ.get("CQP_DB_PASSWORD_FILE", "/run/secrets/pg_password")
    password = Path(pw_file).read_text().strip()
    host = os.environ.get("CQP_DB_HOST", "postgres")
    return f"postgresql://cqp:{password}@{host}:5432/cqp"


def connect(conninfo: str | None = None) -> psycopg.Connection:
    return psycopg.connect(conninfo or dsn(), autocommit=True)


def migrate(conn: psycopg.Connection) -> list[str]:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for f in sorted(MIGRATIONS.glob("*.sql")):
        if f.name in done:
            continue
        with conn.transaction():
            conn.execute(f.read_text())
            conn.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (f.name,))
        applied.append(f.name)
    return applied


def audit(conn: psycopg.Connection, actor: str, action: str, detail: dict | None = None) -> None:
    conn.execute("INSERT INTO audit_log(actor, action, detail) VALUES (%s, %s, %s)",
                 (actor, action, json.dumps(detail or {}, default=str)))
