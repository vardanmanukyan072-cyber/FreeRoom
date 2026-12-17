"""Download the timetables of all rooms in range into the SQLite cache.

Run it once a night (GitHub Actions does that), or by hand:

    python -m freeroom.refresh
"""

from __future__ import annotations

import argparse
import logging
from datetime import date, datetime, timedelta

from . import config, db
from .splan import SplanClient, in_range, room_sort_key

log = logging.getLogger("freeroom.refresh")


def refresh(db_path: str, weeks: int, start: date | None = None, client: SplanClient | None = None) -> int:
    client = client or SplanClient()
    today = start or datetime.now(config.TZ).date()
    monday = today - timedelta(days=today.weekday())

    rooms = sorted(
        (r for r in client.rooms() if in_range(r.name)),
        key=lambda r: room_sort_key(r.name),
    )
    if not rooms:
        raise SystemExit(f"No rooms between {config.ROOM_FIRST} and {config.ROOM_LAST} found in sPlan")
    log.info("Found %d rooms: %s", len(rooms), ", ".join(r.name for r in rooms))

    bookings = {r.id: [] for r in rooms}
    for week in range(weeks):
        day = monday + timedelta(weeks=week)
        pu = client.semester_for(day)
        for room in rooms:
            items = client.week_bookings(room.id, day, pu)
            bookings[room.id].extend(items)
            log.info("%s week of %s: %d bookings", room.name, day, len(items))

    conn = db.connect(db_path)
    db.replace_all(conn, rooms, bookings, datetime.now(config.TZ))
    db.set_meta(conn, "covered_from", monday.isoformat())
    db.set_meta(conn, "covered_to", (monday + timedelta(weeks=weeks, days=-1)).isoformat())
    conn.close()
    total = sum(len(v) for v in bookings.values())
    log.info("Saved %d bookings for %d rooms to %s", total, len(rooms), db_path)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=config.DB_PATH, help="SQLite file to write")
    parser.add_argument("--weeks", type=int, default=config.REFRESH_WEEKS, help="weeks to download, starting this week")
    parser.add_argument("--date", type=date.fromisoformat, help="pretend today is this date (YYYY-MM-DD)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    refresh(args.db, args.weeks, args.date)


if __name__ == "__main__":
    main()
