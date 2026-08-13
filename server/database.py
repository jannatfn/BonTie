"""
server/database.py

SQLite schema and a thread-safe connection wrapper.

BonTie uses ONE sqlite3 connection shared across all client-handler
threads, guarded by a single re-entrant lock (`Database.lock`). SQLite
file-based databases do not handle many concurrent writer connections
well (you get "database is locked" errors), so serializing access
through one connection + one lock is the simplest correct approach for
a course project. All manager classes (auth, message, room, admin)
receive the same Database instance and use `with db.lock:` around every
read-modify-write sequence.

Every query in this file (and in the manager modules that use it) uses
parameterized placeholders ("?") -- never raw string interpolation --
which is what prevents SQL injection regardless of what a client sends
as a username, room name, or message body.
"""

import os
import sqlite3
import threading

from shared.config import DATA_DIR, DB_PATH
from shared.utils import get_logger

logger = get_logger("database")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT UNIQUE NOT NULL,
    salt            TEXT NOT NULL,
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL DEFAULT 'USER',
    created_at      REAL NOT NULL,
    last_login_at   REAL
);

CREATE TABLE IF NOT EXISTS banned_users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT UNIQUE NOT NULL,
    banned_by       TEXT NOT NULL,
    reason          TEXT,
    banned_at       REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS rooms (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    room_name       TEXT UNIQUE NOT NULL,
    created_by      TEXT NOT NULL,
    created_at      REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS room_members (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    room_name       TEXT NOT NULL,
    username        TEXT NOT NULL,
    joined_at       REAL NOT NULL,
    UNIQUE(room_name, username)
);

CREATE TABLE IF NOT EXISTS room_join_requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    room_name       TEXT NOT NULL,
    username        TEXT NOT NULL,
    requested_at    REAL NOT NULL,
    UNIQUE(room_name, username)
);

-- Unified message table for public, private, and room messages.
-- scope: 'public' | 'private' | 'room'
-- recipient holds a username (private) or a room_name (room); NULL for public.
CREATE TABLE IF NOT EXISTS messages (
    message_id      TEXT PRIMARY KEY,
    scope           TEXT NOT NULL,
    sender          TEXT NOT NULL,
    recipient       TEXT,
    text            TEXT NOT NULL,
    reply_to        TEXT,
    created_at      REAL NOT NULL,
    state           TEXT NOT NULL DEFAULT 'SENT',
    delivered_at    REAL,
    read_at         REAL
);

CREATE INDEX IF NOT EXISTS idx_messages_recipient_state
    ON messages(recipient, state);

CREATE TABLE IF NOT EXISTS moderation_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    action          TEXT NOT NULL,
    actor            TEXT NOT NULL,
    target          TEXT NOT NULL,
    reason          TEXT,
    created_at      REAL NOT NULL
);
"""


class Database:
    def __init__(self, db_path: str = DB_PATH):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.db_path = db_path
        # check_same_thread=False because many client-handler threads share
        # this single connection; correctness across threads is guaranteed
        # by always acquiring `self.lock` before touching the connection.
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.lock = threading.RLock()
        self._init_schema()
        logger.info(f"Database ready at {self.db_path}")

    def _init_schema(self):
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        """Run a single parameterized write/read statement and commit."""
        with self.lock:
            cur = self.conn.execute(query, params)
            self.conn.commit()
            return cur

    def query_one(self, query: str, params: tuple = ()):
        with self.lock:
            cur = self.conn.execute(query, params)
            return cur.fetchone()

    def query_all(self, query: str, params: tuple = ()):
        with self.lock:
            cur = self.conn.execute(query, params)
            return cur.fetchall()

    def close(self):
        with self.lock:
            self.conn.close()
