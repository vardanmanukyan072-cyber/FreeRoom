"""Small client for the public TH Rosenheim sPlan JSON endpoints.

sPlan has no documented API. The mobile site at /splan/mobile loads its data
from /splan/json?m=<method>; we call the same endpoints:

* m=getpus           -> list of semesters ("planning units")
* m=getros&loc=3     -> list of rooms on campus Rosenheim
* m=getTT&sel=ro...  -> HTML fragment with one room's week timetable

Responses are ISO-8859-1 encoded.
"""

from __future__ import annotations

import html
import json
import re
import time
from dataclasses import dataclass
from datetime import date, time as dtime

import requests
from bs4 import BeautifulSoup

from . import config


@dataclass(frozen=True)
class Room:
    id: int
    name: str
    description: str = ""


@dataclass(frozen=True)
class Booking:
    day: date
    start: dtime
    end: dtime
    title: str


class SplanError(RuntimeError):
    pass


class SplanClient:
    def __init__(self, base: str = config.SPLAN_BASE, delay: float = config.REQUEST_DELAY):
        self.base = base
        self.delay = delay
        self.session = requests.Session()
        self.session.headers["User-Agent"] = config.USER_AGENT
        self._last_request = 0.0
        self._semesters: tuple[float, list] | None = None   # (fetched at, m=getpus answer)

    def _get(self, **params) -> str:
        wait = self._last_request + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            resp = self.session.get(self.base, params=params, timeout=20)
        finally:
            self._last_request = time.monotonic()
        if resp.status_code != 200:
            raise SplanError(f"sPlan answered {resp.status_code} for {params.get('m')}")
        return resp.content.decode("iso-8859-1")

    def _get_json(self, **params):
        data = json.loads(self._get(**params))
        # sPlan wraps lists in one more list: [[{...}, {...}]]
        if isinstance(data, list) and len(data) == 1 and isinstance(data[0], list):
            data = data[0]
        return data

    def semester_for(self, day: date) -> int:
        if config.SPLAN_PU:
            return config.SPLAN_PU
        for pu in self._semester_list():
            if pu["startdate"] <= day.isoformat() <= pu["enddate"]:
                return int(pu["id"])
        raise SplanError(f"No sPlan semester covers {day}")

    def _semester_list(self) -> list:
        """The semester dates hardly ever change, so ask once and remember."""
        if self._semesters is None or time.monotonic() - self._semesters[0] >= config.SEMESTER_CACHE_SECONDS:
            self._semesters = (time.monotonic(), self._get_json(m="getpus"))
        return self._semesters[1]

    def rooms(self, loc: int = config.SPLAN_LOC) -> list[Room]:
        return [
            Room(int(r["id"]), r["shortname"], r.get("name") or "")
            for r in self._get_json(m="getros", loc=loc)
        ]

    def week_bookings(self, room_id: int, day: date, pu: int, loc: int = config.SPLAN_LOC) -> list[Booking]:
        """All bookings in the week (Mon-Sun) that contains `day`."""
        fragment = self._get(
            m="getTT", sel="ro", pu=pu, ro=room_id, sd="true",
            dfc=day.isoformat(), loc=loc, sa="false", cb="o",
        )
        return parse_timetable(fragment)


_TIME_RANGE = re.compile(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})")
_LEFT = re.compile(r"left:\s*(-?\d+)px")
_WIDTH = re.compile(r"width:\s*(\d+)px")


def parse_timetable(fragment: str) -> list[Booking]:
    """Turn the getTT HTML fragment into bookings.

    The fragment is a positioned grid: day headers (`.ttweekdaycell`) carry a
    `left`/`width` and a `data-date`; each booking (`.ttevent`) has a `left`
    that falls inside one day's column, and its text ends with "HH:MM-HH:MM".
    """
    soup = BeautifulSoup(fragment, "html.parser")

    columns: list[tuple[int, int, date]] = []
    for cell in soup.select(".ttweekdaycell"):
        style = cell.get("style", "")
        date_span = cell.select_one("[data-date]")
        left, width = _LEFT.search(style), _WIDTH.search(style)
        if not (date_span and left and width):
            continue
        columns.append((int(left.group(1)), int(width.group(1)), date.fromisoformat(date_span["data-date"])))
    if not columns:
        raise SplanError("Timetable has no day columns; sPlan layout may have changed")

    bookings: list[Booking] = []
    for event in soup.select(".ttevent"):
        left_match = _LEFT.search(event.get("style", ""))
        if not left_match:
            continue
        left = int(left_match.group(1))
        day = _column_for(columns, left)
        tooltip = event.select_one(".tooltip")
        text = (tooltip or event).get_text("\n")
        match = _TIME_RANGE.search(text)
        if day is None or not match:
            continue
        h1, m1, h2, m2 = (int(g) for g in match.groups())
        title = html.unescape(text.strip().split("\n")[0]).strip()
        bookings.append(Booking(day, dtime(h1, m1), dtime(h2, m2), title))
    return bookings


def _column_for(columns: list[tuple[int, int, date]], left: int) -> date | None:
    # Events sit 1px left of their column's edge, so allow a little slack.
    for col_left, width, day in columns:
        if col_left - 2 <= left < col_left + width:
            return day
    return None


def room_sort_key(name: str) -> tuple:
    """'S1.04a' -> ('S', 1, 4, 'a') so that ranges compare like humans expect."""
    m = re.fullmatch(r"([A-Za-z]+)(-?\d+)\.(\d+)([a-z]*)", name.strip())
    if not m:
        return (name, 0, 0, "")
    return (m.group(1).upper(), int(m.group(2)), int(m.group(3)), m.group(4))


def building_of(name: str) -> str:
    """'S1.04a' -> 'S', 'R-1.10' -> 'R'."""
    m = re.match(r"[A-Za-z]+", name.strip())
    return m.group(0).upper() if m else ""


def is_wanted(room: Room, buildings: list[str] = config.BUILDINGS,
              exclude_words: list[str] = config.EXCLUDE_WORDS) -> bool:
    """In one of our buildings, and not a lab (or other excluded kind of room)."""
    if building_of(room.name) not in buildings:
        return False
    if not re.fullmatch(r"[A-Za-z]+-?\d+\.\d+[a-z]*", room.name.strip()):
        return False    # skip odd entries that are not real room numbers
    text = f"{room.name} {room.description}".lower()
    return not any(word in text for word in exclude_words)
