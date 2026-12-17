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
from .splan import SplanClient, SplanError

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
    day_end = _parse_hhmm(config.DAY_END)
    min_minutes = request.args.get("min", default=0, type=int)
    conn = _open_db()
    if conn is None:
        return render_template("index.html", now=now, rooms=None, error="No timetable data yet. Run the nightly refresh first.")
    try:
        covered_from = db.get_meta(conn, "covered_from")
        covered_to = db.get_meta(conn, "covered_to")
        refreshed_at = db.get_meta(conn, "refreshed_at")
        today = now.date().isoformat()
        if not (covered_from and covered_to and covered_from <= today <= covered_to):
            return render_template("index.html", now=now, rooms=None, refreshed_at=refreshed_at,
                                   error="The saved timetable does not cover today. Waiting for the next refresh.")
        free = logic.free_rooms(db.rooms(conn), db.bookings_on(conn, now.date()), now.time(), day_end, min_minutes)
    finally:
        conn.close()
    too_early = now.time() < _parse_hhmm(config.DAY_START)
    return render_template("index.html", now=now, rooms=free, refreshed_at=refreshed_at,
                           closed=now.time() >= day_end or too_early, min_minutes=min_minutes)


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
    day_end = _parse_hhmm(config.DAY_END)
    try:
        items = live_bookings(room_id, now.date())
    except (SplanError, requests.RequestException) as exc:
        log.warning("Live check failed: %s", exc)
        return render_template("room.html", room=known[room_id], now=now, error=True, bookings=[], status=None)
    status = logic.free_until(items, now.time(), day_end)
    return render_template("room.html", room=known[room_id], now=now, error=False, bookings=items, status=status)


@app.get("/healthz")
def healthz():
    return {"ok": True, "has_db": os.path.exists(config.DB_PATH)}
