"""The FreeRoom web page.

    flask --app freeroom.app run        # local
    gunicorn freeroom.app:app            # production (Render etc.)
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import threading
import time
from datetime import date, datetime, time as dtime

import requests
from flask import Flask, abort, render_template, request

from . import config, db, logic
from .hours import opening_hours
from .splan import SplanClient, SplanError, building_of, is_wanted

log = logging.getLogger("freeroom.app")
app = Flask(__name__)

_splan = SplanClient()
_splan_lock = threading.Lock()          # one sPlan request at a time
_live_cache: dict[tuple[int, date], tuple[float, list]] = {}
_sync_lock = threading.Lock()
_last_sync = 0.0
_etag: str | None = None


def _parse_hhmm(value: str) -> dtime:
    return dtime.fromisoformat(value)


def sync_database(force: bool = False) -> None:
    """Download the nightly database from DB_URL if it changed."""
    global _last_sync, _etag
    if not config.DB_URL:
        return
    if not force and time.time() - _last_sync < config.DB_SYNC_SECONDS:
        return
    if not _sync_lock.acquire(blocking=False):
        return
    try:
        headers = {"If-None-Match": _etag} if _etag and os.path.exists(config.DB_PATH) else {}
        resp = requests.get(config.DB_URL, headers=headers, timeout=30)
        _last_sync = time.time()
        if resp.status_code == 304:
            return
        resp.raise_for_status()
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(config.DB_PATH)))
        with os.fdopen(fd, "wb") as fh:
            fh.write(resp.content)
        shutil.move(tmp, config.DB_PATH)      # atomic swap on the same disk
        _etag = resp.headers.get("ETag")
        log.info("Downloaded fresh database (%d bytes)", len(resp.content))
    except Exception:  # keep serving the old copy if the download fails
        log.exception("Database sync failed")
    finally:
        _sync_lock.release()


def _now() -> datetime:
    override = request.args.get("at")
    now = datetime.now(config.TZ)
    if override:
        try:
            t = _parse_hhmm(override)
            now = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
        except ValueError:
            pass
    return now


class Query:
    """What the visitor asked for: "free now" or "free on <day> from <start> to <end>"."""

    def __init__(self, args, now: datetime):
        self.now = now
        self.day = now.date()
        self.start = now.time().replace(second=0, microsecond=0)
        self.end: dtime | None = None   # None = "from start, as long as possible"
        self.is_range = False
        self.error: str | None = None
        self.building = (args.get("b") or "").strip().upper()   # "" = all buildings
        try:
            if args.get("day"):
                self.day = date.fromisoformat(args["day"])
        except ValueError:
            self.day_end = _parse_hhmm(config.DAY_END)
            self.error = "That date or time doesn't look right."
            return
        openings = [o for o in (opening_hours(b, self.day) for b in self.buildings) if o]
        # Opening hours of the buildings in view: "end of day" is when the last one closes.
        self.day_open = min((o[0] for o in openings), default=None)
        self.day_end = max((o[1] for o in openings), default=_parse_hhmm(config.DAY_END))
        try:
            if args.get("from"):
                self.start = _parse_hhmm(args["from"])
                self.is_range = True
                self.end = _parse_hhmm(args["to"]) if args.get("to") else self.day_end
            elif self.day != now.date():
                # Another day without a start time: look at the whole day.
                self.start = self.day_open or _parse_hhmm(config.DAY_START)
                self.end = self.day_end
                self.is_range = True
        except ValueError:
            self.error = "That date or time doesn't look right."
            return
        if self.is_range and self.end <= self.start:
            self.error = "The end time has to be after the start time."

    @property
    def params(self) -> dict:
        """URL parameters that reproduce this query (for links to the room page)."""
        out = {}
        if self.building:
            out["b"] = self.building
        if self.is_range:
            out["day"] = self.day.isoformat()
            out["from"] = self.start.strftime("%H:%M")
            if self.end and self.end != self.day_end:
                out["to"] = self.end.strftime("%H:%M")
        if request.args.get("at"):
            out["at"] = request.args["at"]
        return out

    @property
    def buildings(self) -> list[str]:
        return [self.building] if self.building else config.BUILDINGS

    def is_open(self) -> bool:
        """Is any building in view open at the start time on that day?"""
        return any(o and o[0] <= self.start < o[1]
                   for o in (opening_hours(b, self.day) for b in self.buildings))

    def hours_for(self, room) -> tuple[dtime, dtime] | None:
        return opening_hours(building_of(room.name), self.day)

    def check(self, bookings: list, room) -> tuple[dtime, str | None] | None:
        opening = self.hours_for(room)
        if opening is None or self.start < opening[0]:
            return None
        if self.is_range:
            return logic.free_between(bookings, self.start, self.end, opening[1])
        return logic.free_until(bookings, self.start, opening[1])


def _open_db():
    if not os.path.exists(config.DB_PATH):
        return None
    return db.connect(config.DB_PATH)


@app.before_request
def _maybe_sync():
    if config.DB_URL:
        if not os.path.exists(config.DB_PATH):
            sync_database(force=True)
        else:
            threading.Thread(target=sync_database, daemon=True).start()


@app.get("/")
def index():
    now = _now()
    q = Query(request.args, now)
    min_minutes = request.args.get("min", default=0, type=int)
    ctx = dict(now=now, q=q, rooms=None, min_minutes=min_minutes, refreshed_at=None,
               covered_from=None, covered_to=None, closed=False, buildings=[])
    conn = _open_db()
    if conn is None:
        return render_template("index.html", error="No timetable data yet. Run the nightly refresh first.", **ctx)
    try:
        ctx["covered_from"] = covered_from = db.get_meta(conn, "covered_from")
        ctx["covered_to"] = covered_to = db.get_meta(conn, "covered_to")
        ctx["refreshed_at"] = db.get_meta(conn, "refreshed_at")
        all_rooms = [r for r in db.rooms(conn) if is_wanted(r)]
        ctx["buildings"] = sorted({building_of(r.name) for r in all_rooms})
        rooms = [r for r in all_rooms if not q.building or building_of(r.name) == q.building]
        if q.error:
            return render_template("index.html", error=q.error, **ctx)
        day = q.day.isoformat()
        if not (covered_from and covered_to and covered_from <= day <= covered_to):
            return render_template("index.html", error=_not_covered(covered_from, covered_to), **ctx)
        if q.is_range:
            free = logic.free_rooms(rooms, db.bookings_on(conn, q.day), q.start, q.hours_for, until=q.end)
        else:
            free = logic.free_rooms(rooms, db.bookings_on(conn, q.day), q.start, q.hours_for, min_minutes)
    finally:
        conn.close()
    ctx["rooms"] = free
    ctx["closed"] = q.day_open is None or (not q.is_range and not q.is_open())
    return render_template("index.html", error=None, **ctx)


def _not_covered(covered_from: str | None, covered_to: str | None) -> str:
    if covered_from and covered_to:
        return f"The saved timetable only covers {covered_from} to {covered_to}."
    return "The saved timetable does not cover that day. Waiting for the next refresh."


def live_bookings(room_id: int, day: date) -> list:
    """Today's bookings for one room, straight from sPlan (cached for a few minutes)."""
    key = (room_id, day)
    hit = _live_cache.get(key)
    if hit and time.time() - hit[0] < config.LIVE_CACHE_SECONDS:
        return hit[1]
    with _splan_lock:
        pu = _splan.semester_for(day)
        week = _splan.week_bookings(room_id, day, pu)
    items = sorted((b for b in week if b.day == day), key=lambda b: b.start)
    _live_cache[key] = (time.time(), items)
    return items


@app.get("/room/<int:room_id>")
def room(room_id: int):
    conn = _open_db()
    if conn is None:
        abort(404)
    try:
        known = {r.id: r for r in db.rooms(conn)}
    finally:
        conn.close()
    if room_id not in known:
        abort(404)       # only rooms in our range; keeps sPlan traffic bounded
    now = _now()
    q = Query(request.args, now)
    if q.error:
        abort(400)
    ctx = dict(room=known[room_id], now=now, q=q, bookings=[], status=None, error=False, hours=None)
    try:
        items = live_bookings(room_id, q.day)
    except (SplanError, requests.RequestException) as exc:
        log.warning("Live check failed: %s", exc)
        return render_template("room.html", **{**ctx, "error": True})
    return render_template("room.html", **{**ctx, "bookings": items, "status": q.check(items, known[room_id]),
                                            "hours": q.hours_for(known[room_id])})


@app.get("/healthz")
def healthz():
    return {"ok": True, "has_db": os.path.exists(config.DB_PATH)}
