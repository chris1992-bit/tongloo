from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, user_id TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL, bio TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '', availability TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS capabilities (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, name TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'intermediate', evidence TEXT NOT NULL DEFAULT '', UNIQUE(user_id,name));
CREATE TABLE IF NOT EXISTS experiences (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, organization TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '', started_at TEXT, ended_at TEXT);
CREATE TABLE IF NOT EXISTS intents (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, statement TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', visibility TEXT NOT NULL DEFAULT 'private', created_at TEXT NOT NULL, canonical_statement TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS uq_network_intent_canonical ON intents(user_id,kind,canonical_statement) WHERE visibility='network' AND status='active' AND canonical_statement<>'';
CREATE TABLE IF NOT EXISTS connections (id TEXT PRIMARY KEY, requester_id TEXT NOT NULL, target_user_id TEXT NOT NULL, intent_id TEXT, purpose TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', consent_at TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outcomes (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, connection_id TEXT, summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'reported', metric TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (id TEXT PRIMARY KEY, user_id TEXT, action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id TEXT, metadata TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS idempotency_keys (user_id TEXT NOT NULL, tool TEXT NOT NULL, idem_key TEXT NOT NULL, response TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(user_id,tool,idem_key));
CREATE INDEX IF NOT EXISTS idx_cap_user ON capabilities(user_id); CREATE INDEX IF NOT EXISTS idx_exp_user ON experiences(user_id); CREATE INDEX IF NOT EXISTS idx_int_user ON intents(user_id); CREATE INDEX IF NOT EXISTS idx_conn_users ON connections(requester_id,target_user_id); CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return str(uuid.uuid4())


class Database:
    def __init__(self, url=None):
        self.url = url or os.getenv("DATABASE_URL", "sqlite:///./intent_network.db")
        self.sqlite = self.url.startswith("sqlite:///")
        if self.sqlite:
            path = self.url.removeprefix("sqlite:///")
            if path != ":memory:":
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            self.path = path
            self._conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys=ON")
            self.lock = RLock()
            if self._conn.execute(
                "SELECT 1 FROM sqlite_master WHERE name='intents'"
            ).fetchone() and not any(
                r[1] == "canonical_statement"
                for r in self._conn.execute("PRAGMA table_info(intents)")
            ):
                self._conn.execute(
                    "ALTER TABLE intents ADD COLUMN canonical_statement TEXT NOT NULL DEFAULT ''"
                )
            self._conn.executescript(SCHEMA)
            scripts = [
                Path(__file__).with_name(f).read_text()
                for f in ("registry.sql", "opportunities.sql")
            ]
            self._conn.executescript("BEGIN IMMEDIATE;" + "".join(scripts) + "COMMIT;")
        else:
            raise ValueError("Only SQLite URLs are supported")

    def ensure_user(self, user_id):
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("invalid identity")
        with self.lock, self._conn:
            self._conn.execute(
                """INSERT INTO user_registry
                SELECT ?,printf('%09d',next_number),? FROM user_number_sequence
                WHERE next_number<=999999999 AND NOT EXISTS(SELECT 1 FROM user_registry WHERE user_id=?)""",
                (user_id, now(), user_id),
            )
            row = self.one(
                "SELECT public_user_id FROM user_registry WHERE user_id=?", (user_id,)
            )
            if not row:
                raise OverflowError("USER_NUMBER_EXHAUSTED")
            return row["public_user_id"]

    public_user_id = ensure_user

    def internal_user_id(self, identifier):
        row = self.one(
            "SELECT user_id FROM user_registry WHERE public_user_id=?", (identifier,)
        )
        if not row:
            raise ValueError("unknown public number")
        return row["user_id"]

    @contextmanager
    def tx(self):
        yield self._conn
        if self.sqlite:
            self._conn.commit()

    def query(self, sql, params=()):
        cur = self._conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    def one(self, sql, params=()):
        cur = self._conn.execute(sql, params)
        r = cur.fetchone()
        return dict(r) if r else None

    def execute(self, sql, params=()):
        # Backward-compatible migration for legacy seven-column intent inserts.
        if (
            sql.strip().upper() == "INSERT INTO INTENTS VALUES (?,?,?,?,?,?,?)"
            and len(params) == 7
        ):
            import unicodedata

            canonical = " ".join(
                unicodedata.normalize("NFKC", str(params[3] or "")).casefold().split()
            )
            sql = "INSERT INTO intents VALUES (?,?,?,?,?,?,?,?)"
            params = tuple(params) + (canonical,)
        cur = self._conn.execute(sql, params)
        if self.sqlite:
            self._conn.commit()
        return cur.rowcount

    def audit(self, user, action, etype, eid=None, metadata=None):
        self.execute(
            "INSERT INTO audit_log VALUES (?,?,?,?,?,?,?)",
            (uid(), user, action, etype, eid, json.dumps(metadata or {}), now()),
        )
