"""
Venus Agent — SQLite Async Database Layer

Auto-migrating schema, connection pooling, and all table definitions.
"""

from __future__ import annotations

import logging
from pathlib import Path

import aiosqlite

from venus.config import settings

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Schema definitions
# ──────────────────────────────────────────────

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS conversations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    summary     TEXT    DEFAULT '',
    active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role            TEXT    NOT NULL CHECK(role IN ('user','assistant','system','tool')),
    content         TEXT    NOT NULL,
    msg_type        TEXT    NOT NULL DEFAULT 'text',
    tool_calls      TEXT    DEFAULT NULL,
    tool_results    TEXT    DEFAULT NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

CREATE TABLE IF NOT EXISTS facts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    topic       TEXT    NOT NULL,
    content     TEXT    NOT NULL,
    confidence  TEXT    NOT NULL DEFAULT 'unverified'
                        CHECK(confidence IN ('verified','unverified','user_stated','outdated')),
    source      TEXT    DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    expires_at  TEXT    DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS opportunities (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT    NOT NULL,
    description     TEXT    NOT NULL DEFAULT '',
    source_url      TEXT    DEFAULT '',
    category        TEXT    DEFAULT 'general',
    urgency         TEXT    DEFAULT 'medium' CHECK(urgency IN ('low','medium','high','critical')),
    potential_value  TEXT    DEFAULT '',
    status          TEXT    DEFAULT 'new'
                            CHECK(status IN ('new','evaluated','in_progress','dismissed','completed')),
    notes           TEXT    DEFAULT '',
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS identity_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type  TEXT    NOT NULL,
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS scheduled_tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_type   TEXT    NOT NULL,
    payload     TEXT    DEFAULT '{}',
    next_run    TEXT    NOT NULL,
    interval_s  INTEGER DEFAULT NULL,
    enabled     INTEGER NOT NULL DEFAULT 1,
    last_run    TEXT    DEFAULT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_messages_conv   ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_time   ON messages(created_at);
CREATE INDEX IF NOT EXISTS idx_facts_topic     ON facts(topic);
CREATE INDEX IF NOT EXISTS idx_opps_status     ON opportunities(status);
CREATE INDEX IF NOT EXISTS idx_opps_created    ON opportunities(created_at);
"""


class Database:
    """Async SQLite database manager — singleton per app lifecycle."""

    _instance: Database | None = None
    _db: aiosqlite.Connection | None = None

    def __new__(cls) -> Database:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    async def connect(self) -> None:
        if self._db is not None:
            return

        db_path = Path(settings.memory.db_full_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        self._db = await aiosqlite.connect(str(db_path))
        self._db.row_factory = aiosqlite.Row
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.execute("PRAGMA foreign_keys=ON")
        await self._db.executescript(SCHEMA_SQL)
        await self._db.commit()

        logger.info("Database connected: %s", db_path)

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None
            logger.info("Database closed")

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Database not connected. Call await db.connect() first.")
        return self._db

    # ── Convenience query helpers ──

    async def execute(self, sql: str, params: tuple = ()) -> aiosqlite.Cursor:
        cursor = await self.conn.execute(sql, params)
        await self.conn.commit()
        return cursor

    async def fetch_one(self, sql: str, params: tuple = ()) -> dict | None:
        cursor = await self.conn.execute(sql, params)
        row = await cursor.fetchone()
        if row is None:
            return None
        return dict(row)

    async def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        cursor = await self.conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def insert(self, table: str, data: dict) -> int:
        cols = ", ".join(data.keys())
        placeholders = ", ".join(["?"] * len(data))
        sql = f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"
        cursor = await self.conn.execute(sql, tuple(data.values()))
        await self.conn.commit()
        return cursor.lastrowid  # type: ignore


# Global accessor
db = Database()
