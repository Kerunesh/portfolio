"""SQLite storage: one file, created on first start. No ORM: the schema is small and explicit."""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    phone       TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL DEFAULT '',
    role        TEXT NOT NULL DEFAULT 'client' CHECK (role IN ('client', 'admin')),
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS login_codes (
    phone       TEXT PRIMARY KEY,
    code_hash   TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    attempts    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token       TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS halls (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS coaches (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS directions (
    id     INTEGER PRIMARY KEY,
    name   TEXT NOT NULL UNIQUE,
    color  TEXT NOT NULL DEFAULT '#8b5cf6'
);

-- A pass type is what the studio sells: "8 classes / 30 days", "Unlimited / 30 days", "Single class".
CREATE TABLE IF NOT EXISTS pass_types (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    visits      INTEGER,                -- NULL = unlimited
    days_valid  INTEGER NOT NULL,
    price       INTEGER NOT NULL,       -- UAH
    active      INTEGER NOT NULL DEFAULT 1
);

-- A pass is a pass type issued to a client.
CREATE TABLE IF NOT EXISTS passes (
    id            INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pass_type_id  INTEGER NOT NULL REFERENCES pass_types(id),
    visits_left   INTEGER,              -- NULL = unlimited
    starts_on     TEXT NOT NULL,        -- YYYY-MM-DD
    expires_on    TEXT NOT NULL,        -- YYYY-MM-DD, inclusive
    issued_at     TEXT NOT NULL,
    note          TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS classes (
    id            INTEGER PRIMARY KEY,
    direction_id  INTEGER NOT NULL REFERENCES directions(id),
    coach_id      INTEGER NOT NULL REFERENCES coaches(id),
    hall_id       INTEGER NOT NULL REFERENCES halls(id),
    starts_at     TEXT NOT NULL,        -- YYYY-MM-DDTHH:MM, studio local time
    duration_min  INTEGER NOT NULL DEFAULT 60,
    capacity      INTEGER NOT NULL,
    cancelled     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS bookings (
    id          INTEGER PRIMARY KEY,
    class_id    INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pass_id     INTEGER REFERENCES passes(id),
    status      TEXT NOT NULL CHECK (status IN
                  ('booked', 'cancelled', 'late_cancel', 'attended', 'no_show', 'class_cancelled')),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- One active booking per client per class; cancelled rows stay as history.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_booking
    ON bookings(class_id, user_id) WHERE status = 'booked';
CREATE INDEX IF NOT EXISTS classes_by_time ON classes(starts_at);
CREATE INDEX IF NOT EXISTS bookings_by_user ON bookings(user_id);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn


class transaction:
    """BEGIN IMMEDIATE … COMMIT: takes the write lock up front, so two clients
    booking the last spot at the same moment cannot both get it."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def __enter__(self):
        self.conn.execute("BEGIN IMMEDIATE")
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        self.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        return False
