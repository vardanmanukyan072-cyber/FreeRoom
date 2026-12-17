from datetime import date, time
from pathlib import Path

from freeroom.splan import in_range, parse_timetable, room_sort_key

FIXTURE = Path(__file__).with_name("fixture_room_week.html").read_text(encoding="utf-8")


def test_parses_all_bookings_with_days_and_times():
    bookings = parse_timetable(FIXTURE)
    assert len(bookings) == 18
    thursday = sorted((b for b in bookings if b.day == date(2026, 12, 17)), key=lambda b: b.start)
    assert [(b.start, b.end) for b in thursday] == [
        (time(8, 0), time(9, 30)),
        (time(9, 45), time(11, 15)),
        (time(11, 45), time(13, 15)),
        (time(13, 45), time(15, 15)),
        (time(15, 30), time(17, 0)),
    ]
    assert thursday[1].title == "Baustatik"


def test_titles_are_unescaped():
    titles = {b.title for b in parse_timetable(FIXTURE)}
    assert any("Strömungsmechanik" in t for t in titles)


def test_room_range():
    assert in_range("S0.01") and in_range("S1.33") and in_range("S0.57")
    assert not in_range("S1.46")
    assert not in_range("S-1.38")
    assert not in_range("S2.45")
    assert not in_range("A0.01a")
    assert room_sort_key("S0.9") < room_sort_key("S0.12")
