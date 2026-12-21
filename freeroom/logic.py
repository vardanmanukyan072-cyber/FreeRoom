"""Decide which rooms are free right now, and until when."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import time as dtime

from .hours import Opening
from .splan import Booking, Room, room_sort_key


@dataclass(frozen=True)
class FreeRoom:
    room: Room
    free_until: dtime          # next booking start, or closing time
    next_title: str | None     # what starts at free_until (None = the building closes)

    @property
    def minutes_free(self) -> int:
        return self.free_until.hour * 60 + self.free_until.minute


def free_until(bookings: list[Booking], now: dtime, day_end: dtime) -> tuple[dtime, str | None] | None:
    """Return (until, next booking title) if the room is free at `now`, else None."""
    if now >= day_end:
        return None
    upcoming: list[Booking] = []
    for b in bookings:
        if b.start <= now < b.end:
            return None
        if b.start > now:
            upcoming.append(b)
    if not upcoming:
        return day_end, None
    nxt = min(upcoming, key=lambda b: b.start)
    if nxt.start >= day_end:
        return day_end, None
    return nxt.start, nxt.title


def free_between(bookings: list[Booking], start: dtime, end: dtime,
                 day_end: dtime) -> tuple[dtime, str | None] | None:
    """If the room is free for the whole of [start, end), return how long it
    stays free after that (until, next booking title); otherwise None."""
    end = min(end, day_end)
    if start >= end:
        return None
    for b in bookings:
        if b.start < end and b.end > start:
            return None
    return free_until(bookings, start, day_end)


def free_rooms(rooms: list[Room], bookings: dict[int, list[Booking]], now: dtime,
               hours: Callable[[Room], Opening | None], min_minutes: int = 0,
               until: dtime | None = None) -> list[FreeRoom]:
    """Rooms free from `now` (through `until`, if given), longest free time first.

    `hours` says when a room's building is open; rooms in a building that is
    closed at `now` are left out, and no room is free past its closing time.
    """
    now_minutes = now.hour * 60 + now.minute
    result = []
    for room in rooms:
        opening = hours(room)
        if opening is None or now < opening[0]:
            continue
        closes = opening[1]
        items = bookings.get(room.id, [])
        if until is None:
            found = free_until(items, now, closes)
        else:
            found = free_between(items, now, until, closes)
        if found is None:
            continue
        free_to, title = found
        if free_to.hour * 60 + free_to.minute - now_minutes < min_minutes:
            continue
        result.append(FreeRoom(room, free_to, title))
    result.sort(key=lambda f: (-f.minutes_free, room_sort_key(f.room.name)))
    return result


def free_again_at(bookings: list[Booking], now: dtime, day_end: dtime) -> dtime | None:
    """When a busy room frees up, following back-to-back bookings. None if not again today."""
    at = now
    moved = True
    while moved:
        moved = False
        for b in bookings:
            if b.start <= at < b.end:
                at = b.end
                moved = True
    return at if at < day_end else None
