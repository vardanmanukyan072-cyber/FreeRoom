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
from flask import Flask, abort, redirect, render_template, request, url_for

from . import campus_map, config, db, keepawake, logic
from .hours import opening_hours
from .names import short_description
from .splan import SplanClient, SplanError, building_of, is_wanted, room_sort_key

log = logging.getLogger("freeroom.app")
app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 7 * 24 * 3600   # phones keep the map photo for a week

_splan = SplanClient()
_splan_lock = threading.Lock()          # one sPlan request at a time
_live_cache: dict[tuple[int, date], tuple[float, list]] = {}
_sync_lock = threading.Lock()
_last_sync = 0.0
_etag: str | None = None
keepawake.start()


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


# Favorites, hidden rooms and the "free for at least" choice live in cookies,
# so every phone keeps its own and there are no accounts.
FAV_COOKIE = "fr_fav"
HIDE_COOKIE = "fr_hide"
MIN_COOKIE = "fr_min"
COOKIE_MAX_AGE = 2 * 365 * 24 * 3600
MIN_CHOICES = [0, 30, 60, 90, 120]


def _cookie_ids(name: str) -> set[int]:
    return {int(p) for p in request.cookies.get(name, "").split(".") if p.isdigit()}


def _set_cookie(resp, name: str, value: str) -> None:
    resp.set_cookie(name, value, max_age=COOKIE_MAX_AGE, samesite="Lax", httponly=True)


def _min_minutes() -> int:
    """The "free for at least" choice: from the address if given, else remembered."""
    raw = request.args.get("min")
    if raw is None:
        raw = request.cookies.get(MIN_COOKIE, "0")
    try:
        return max(0, min(int(raw), 24 * 60))
    except ValueError:
        return 0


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
        # Only what the visitor typed; an empty field stays empty in the form and in links.
        self.typed_from: dtime | None = None
        self.typed_to: dtime | None = None
        self.error: str | None = None
        self.building = (args.get("b") or "").strip().upper()   # "" = all buildings
        self.min_minutes = _min_minutes()
        # A range without "To" plus a minimum: free from start for at least that long.
        self.open_end = False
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
                self.typed_from = _parse_hhmm(args["from"])
            if args.get("to"):
                self.typed_to = _parse_hhmm(args["to"])
        except ValueError:
            self.error = "That date or time doesn't look right."
            return
        # An empty "From" means now, or opening time on another day.
        if self.typed_from:
            self.start = self.typed_from
        elif not self.is_today:
            self.start = self.day_open or _parse_hhmm(config.DAY_START)
        self.is_range = bool(self.typed_from or self.typed_to or not self.is_today)
        if not self.is_range:
            return
        if self.typed_to:
            self.end = self.typed_to
        elif self.min_minutes:
            self.open_end = True
            self.end = _add_minutes(self.start, self.min_minutes, self.day_end)
        else:
            self.end = self.day_end
        if self.end <= self.start:
            self.error = "The end time has to be after the start time."

    @property
    def is_today(self) -> bool:
        return self.day == self.now.date()

    @property
    def params(self) -> dict:
        """URL parameters that reproduce this query (for links to the room page)."""
        out = {}
        if self.building:
            out["b"] = self.building
        if self.is_range:
            out["day"] = self.day.isoformat()
            if self.typed_from:
                out["from"] = self.typed_from.strftime("%H:%M")
            if self.typed_to:
                out["to"] = self.typed_to.strftime("%H:%M")
        if request.args.get("at"):
            out["at"] = request.args["at"]
        return out

    @property
    def label(self) -> str:
        """'right now' or 'Tuesday 22.12., 13:00 to 15:00' for headings."""
        if not self.is_range:
            return "right now"
        day = self.day.strftime("%A %d.%m.")
        start = self.start.strftime("%H:%M")
        if self.open_end:
            return f"{day}, from {start} for at least {_duration(self.min_minutes)}"
        end = "end of day" if self.end == self.day_end else self.end.strftime("%H:%M")
        return f"{day}, {start} to {end}"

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


def _add_minutes(t: dtime, minutes: int, cap: dtime) -> dtime:
    total = min(t.hour * 60 + t.minute + minutes, cap.hour * 60 + cap.minute)
    return dtime(total // 60, total % 60)


def _duration(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    if not rest:
        return f"{hours} h"
    if rest == 30:
        return f"{hours}.5 h"
    return f"{hours} h {rest} min"


def _at_least(minutes: int) -> str:
    """'30+ min', '1+ h' for the filter buttons."""
    return _duration(minutes).replace(" ", "+ ", 1) if minutes else "Any"


app.jinja_env.globals["short_description"] = short_description
app.jinja_env.globals["duration"] = _duration
app.jinja_env.globals["at_least"] = _at_least
app.jinja_env.globals["campus"] = campus_map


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
    favs, hidden = _cookie_ids(FAV_COOKIE), _cookie_ids(HIDE_COOKIE)
    ctx = dict(now=now, q=q, rooms=None, favorites=[], hidden_rooms=[], min_choices=MIN_CHOICES,
               refreshed_at=None, covered_from=None, covered_to=None, closed=False, buildings=[],
               free_counts={}, splan_paused=config.SPLAN_PAUSED)
    conn = _open_db()
    if conn is None:
        return _index_page(error="No timetable data yet. Run the nightly refresh first.", **ctx)
    try:
        ctx["covered_from"] = covered_from = db.get_meta(conn, "covered_from")
        ctx["covered_to"] = covered_to = db.get_meta(conn, "covered_to")
        ctx["refreshed_at"] = db.get_meta(conn, "refreshed_at")
        all_rooms = [r for r in db.rooms(conn) if is_wanted(r)]
        ctx["buildings"] = sorted({building_of(r.name) for r in all_rooms})
        ctx["hidden_rooms"] = sorted((r for r in all_rooms if r.id in hidden), key=lambda r: room_sort_key(r.name))
        visible = [r for r in all_rooms if r.id not in hidden]
        rooms = [r for r in visible if not q.building or building_of(r.name) == q.building]
        if q.error:
            return _index_page(error=q.error, **ctx)
        day = q.day.isoformat()
        if not (covered_from and covered_to and covered_from <= day <= covered_to):
            return _index_page(error=_not_covered(covered_from, covered_to), **ctx)
        bookings = db.bookings_on(conn, q.day)
    finally:
        conn.close()
    ctx["closed"] = q.day_open is None or (not q.is_range and not q.is_open())
    ctx["free_counts"] = {b: _free_count(b, visible, bookings, q) for b in ctx["buildings"]}
    ctx["rooms"] = _free_rooms([r for r in rooms if r.id not in favs], bookings, q)
    if not ctx["closed"]:
        ctx["favorites"] = [_favorite_status(r, bookings.get(r.id, []), q)
                            for r in sorted((r for r in rooms if r.id in favs), key=lambda r: room_sort_key(r.name))]
    return _index_page(error=None, **ctx)


def _free_rooms(rooms: list, bookings: dict, q: Query) -> list:
    """Longest free first, with the labs after all the other rooms."""
    found = logic.free_rooms(rooms, bookings, q.start, q.hours_for, q.min_minutes,
                             until=q.end if q.is_range else None)
    return sorted(found, key=lambda f: "lab" in short_description(f.room.description, f.room.name).lower())


def _minutes(start: dtime, end: dtime) -> int:
    return (end.hour - start.hour) * 60 + end.minute - start.minute


def _free_for(start: dtime, until: dtime, next_title: str | None) -> str:
    """'2 h 15 min free'. Nothing booked until closing reads better in words."""
    if next_title is None:
        return "free all day" if start.hour < 12 else "free till close"
    return f"{_duration(_minutes(start, until))} free"


def _busy_until(bookings: list, q: Query, closes: dtime) -> tuple[dtime, dtime] | None:
    """For a taken room: when it frees up, and until when it then stays free."""
    again = logic.free_again_at(bookings, q.start, closes)
    free = again and logic.free_until(bookings, again, closes)
    return (again, free[0]) if free else None


app.jinja_env.globals["minutes"] = _minutes
app.jinja_env.globals["free_for"] = _free_for


def _free_count(building: str, rooms: list, bookings: dict, q: Query) -> int | None:
    """Free rooms the visitor finds after tapping `building` on the map. None = closed."""
    # The end of the day depends on the building, so ask the question its link asks.
    there = Query({**q.params, "b": building}, q.now)
    if not there.is_open():
        return None
    return len(_free_rooms([r for r in rooms if building_of(r.name) == building], bookings, there))


def _favorite_status(room, bookings: list, q: Query) -> dict:
    opening = q.hours_for(room)
    if opening is None or not opening[0] <= q.start < opening[1]:
        opens = opening[0] if opening and q.start < opening[0] else None
        return dict(room=room, free=False, closed=True, opens=opens)
    found = q.check(bookings, room)
    if found:
        return dict(room=room, free=True, until=found[0], next_title=found[1])
    return dict(room=room, free=False, again=logic.free_again_at(bookings, q.start, opening[1]))


def _index_page(**ctx):
    resp = app.make_response(render_template("index.html", **ctx))
    # Back from a room page must show its new star, not a stored copy of the list.
    resp.headers["Cache-Control"] = "no-store"
    if "min" in request.args:
        _set_cookie(resp, MIN_COOKIE, str(ctx["q"].min_minutes))
    return resp


def _not_covered(covered_from: str | None, covered_to: str | None) -> str:
    if covered_from and covered_to:
        return f"The saved timetable only covers {covered_from} to {covered_to}."
    return "The saved timetable does not cover that day. Waiting for the next refresh."


def cached_live(room_id: int, day: date) -> tuple[float, list] | None:
    """(checked at, bookings) from a recent enough live check, else None."""
    hit = _live_cache.get((room_id, day))
    if hit and time.time() - hit[0] < config.LIVE_CACHE_SECONDS:
        return hit
    return None


def live_bookings(room_id: int, day: date) -> list:
    """One day's bookings for one room, straight from sPlan (cached for a few minutes)."""
    with _splan_lock:
        # Looked up inside the lock: whoever waited here may find the answer is already in.
        hit = cached_live(room_id, day)
        if hit:
            return hit[1]
        pu = _splan.semester_for(day)
        week = _splan.week_bookings(room_id, day, pu)
        items = sorted((b for b in week if b.day == day), key=lambda b: b.start)
        for key in [k for k, v in _live_cache.items() if time.time() - v[0] >= config.LIVE_CACHE_SECONDS]:
            del _live_cache[key]
        _live_cache[(room_id, day)] = (time.time(), items)
    return items


def _saved_bookings(conn, room_id: int, day: date) -> list | None:
    """The room's day from the saved plan, or None if the plan does not cover that day."""
    covered_from, covered_to = db.get_meta(conn, "covered_from"), db.get_meta(conn, "covered_to")
    if not (covered_from and covered_to and covered_from <= day.isoformat() <= covered_to):
        return None
    return sorted(db.bookings_on(conn, day).get(room_id, []), key=lambda b: b.start)


@app.get("/room/<int:room_id>")
def room(room_id: int):
    """The room's day. Answers at once from the saved plan; room.js then asks for
    the same page with live=1, which waits for sPlan."""
    conn = _open_db()
    if conn is None:
        abort(404)
    try:
        known = {r.id: r for r in db.rooms(conn)}
        if room_id not in known:
            abort(404)       # only rooms in our range; keeps sPlan traffic bounded
        now = _now()
        q = Query(request.args, now)
        if q.error:
            abort(400)
        saved = _saved_bookings(conn, room_id, q.day)
        refreshed_at = db.get_meta(conn, "refreshed_at")
    finally:
        conn.close()

    # source: where the bookings on the page come from.
    source, items, checked_at = "paused" if config.SPLAN_PAUSED else "saved", saved, None
    hit = cached_live(room_id, q.day)
    if hit or (request.args.get("live") and not config.SPLAN_PAUSED):
        try:
            items = hit[1] if hit else live_bookings(room_id, q.day)
            hit = hit or cached_live(room_id, q.day)
            source = "live"
            checked_at = datetime.fromtimestamp(hit[0], config.TZ) if hit else now
        except (SplanError, requests.RequestException, ValueError) as exc:
            log.warning("Live check failed: %s", exc)
            source = "failed"

    status = q.check(items, known[room_id]) if items is not None else None
    hours = q.hours_for(known[room_id])
    busy = None
    if items is not None and hours and not status and not q.is_range:
        busy = _busy_until(items, q, hours[1])
    return render_template(
        "room.html", room=known[room_id], now=now, q=q, source=source, bookings=items, status=status,
        hours=hours, busy=busy, checked_at=checked_at, refreshed_at=refreshed_at,
        live_url=url_for("room", room_id=room_id, **{**request.args.to_dict(), "live": 1}),
        is_favorite=room_id in _cookie_ids(FAV_COOKIE), is_hidden=room_id in _cookie_ids(HIDE_COOKIE))


@app.post("/prefs")
def prefs():
    """Star, unstar, hide or show a room, then go back to the page the visitor was on."""
    room_id = request.form.get("room", type=int)
    action = request.form.get("action", "")
    favs, hidden = _cookie_ids(FAV_COOKIE), _cookie_ids(HIDE_COOKIE)
    if room_id is None or action not in {"fav", "unfav", "hide", "unhide"}:
        abort(400)
    if action == "fav":
        favs.add(room_id)
        hidden.discard(room_id)
    elif action == "unfav":
        favs.discard(room_id)
    elif action == "hide":
        hidden.add(room_id)
        favs.discard(room_id)
    else:
        hidden.discard(room_id)
    target = request.form.get("next", "")
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        target = "/"
    resp = redirect(target, code=303)
    _set_cookie(resp, FAV_COOKIE, ".".join(map(str, sorted(favs))))
    _set_cookie(resp, HIDE_COOKIE, ".".join(map(str, sorted(hidden))))
    return resp


@app.get("/healthz")
def healthz():
    return {"ok": True, "has_db": os.path.exists(config.DB_PATH)}
