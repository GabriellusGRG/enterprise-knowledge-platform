"""Database boundaries shared by queries, ingestion and maintenance."""

import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
LOCK = 730514
HEX = re.compile(r"[0-9a-f]{64}\Z")
IDENTIFIER = r"^[a-z0-9][a-z0-9-]{0,63}$"


def connect(role="READ"):
    return psycopg.connect(os.environ[f"EKP_{role}_DSN"], row_factory=dict_row)


@contextmanager
def maintenance(db):
    """Serialize ingestion, review and the supported backup workflow."""
    db.execute("SELECT pg_advisory_lock(%s)", (LOCK,))
    db.commit()
    try:
        yield
    finally:
        db.rollback()
        db.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))
        db.commit()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def original_key(digest):
    if not HEX.fullmatch(digest):
        raise ValueError("Invalid SHA-256")
    return f"originals/{digest[:2]}/{digest}"


def audit(db, actor, event, *, job=None, source=None, **detail):
    db.execute(
        """INSERT INTO audit_events (actor, event, job_id, source_record_id, detail)
           VALUES (%s, %s, %s, %s, %s)""",
        (actor, event, job, source, Jsonb(detail)),
    )


def migrate(db):
    with maintenance(db):
        with db.transaction():
            db.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
            applied = {row["version"] for row in db.execute("SELECT version FROM schema_migrations")}
            for path in sorted((ROOT / "migrations").glob("[0-9][0-9][0-9]_*.sql")):
                if path.name not in applied:
                    db.execute(path.read_text())
                    db.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.name,))
