"""SQLite store for the cached room timetables."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, time as dtime
from typing import Iterable

from .splan import Booking, Room

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bookings (
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    day     TEXT NOT NULL,   -- YYYY-MM-DD
    start   TEXT NOT NULL,   -- HH:MM
    "end"   TEXT NOT NULL,   -- HH:MM
    title   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS bookings_day ON bookings(day, room_id);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def replace_all(conn: sqlite3.Connection, rooms: Iterable[Room],
                bookings: dict[int, list[Booking]], refreshed_at: datetime) -> None:
    """Swap in a fresh snapshot in one transaction."""
    with conn:
        conn.execute("DELETE FROM bookings")
        conn.execute("DELETE FROM rooms")
        conn.executemany(
            "INSERT INTO rooms(id, name, description) VALUES (?, ?, ?)",
            [(r.id, r.name, r.description) for r in rooms],
        )
        conn.executemany(
            'INSERT INTO bookings(room_id, day, start, "end", title) VALUES (?, ?, ?, ?, ?)',
            [
                (room_id, b.day.isoformat(), b.start.strftime("%H:%M"), b.end.strftime("%H:%M"), b.title)
                for room_id, items in bookings.items()
                for b in items
            ],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('refreshed_at', ?)",
            (refreshed_at.isoformat(timespec="seconds"),),
        )


def rooms(conn: sqlite3.Connection) -> list[Room]:
    return [Room(r["id"], r["name"], r["description"]) for r in conn.execute("SELECT * FROM rooms")]


def bookings_on(conn: sqlite3.Connection, day: date) -> dict[int, list[Booking]]:
    out: dict[int, list[Booking]] = {}
    for r in conn.execute('SELECT room_id, start, "end", title FROM bookings WHERE day = ?', (day.isoformat(),)):
        out.setdefault(r["room_id"], []).append(
            Booking(day, dtime.fromisoformat(r["start"]), dtime.fromisoformat(r["end"]), r["title"])
        )
    return out


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None
