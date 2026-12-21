"""When each building is open, so a room is never shown free after closing."""

from __future__ import annotations

from datetime import date, time as dtime

from . import config

Opening = tuple[dtime, dtime]          # (opens, closes)
WeekHours = list[Opening | None]       # Monday..Sunday, None = closed all day


def parse_building_hours(spec: str) -> dict[str, WeekHours]:
    """'A=07:00-23:00/07:00-17:00,R=07:00-20:30' -> hours per building.

    The first range is Monday to Friday, the optional second one Saturday.
    Sundays are always closed.
    """
    table: dict[str, WeekHours] = {}
    for entry in spec.split(","):
        if not entry.strip():
            continue
        building, _, ranges = entry.partition("=")
        weekday, _, saturday = ranges.partition("/")
        table[building.strip().upper()] = (
            [_parse_range(weekday)] * 5 + [_parse_range(saturday) if saturday.strip() else None, None]
        )
    return table


def _parse_range(text: str) -> Opening:
    opens, _, closes = text.strip().partition("-")
    return dtime.fromisoformat(opens.strip()), dtime.fromisoformat(closes.strip())


def opening_hours(building: str, day: date) -> Opening | None:
    """When `building` is open on `day`, or None if it is closed all day.

    Buildings without their own entry use DAY_START to DAY_END every day.
    """
    week = parse_building_hours(config.BUILDING_HOURS_SPEC).get(building.upper())
    if week is None:
        return dtime.fromisoformat(config.DAY_START), dtime.fromisoformat(config.DAY_END)
    return week[day.weekday()]
