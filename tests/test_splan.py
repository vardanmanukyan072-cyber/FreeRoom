from datetime import date, time
from pathlib import Path

from freeroom.splan import Room, building_of, is_wanted, parse_timetable, room_sort_key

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


def test_building_of():
    assert building_of("S1.04a") == "S"
    assert building_of("R-1.10") == "R"


def test_wanted_rooms_skip_labs_and_other_buildings():
    assert is_wanted(Room(1, "S0.01", "Seminarraum"))
    assert is_wanted(Room(2, "R0.02", "Hörsaal"))
    assert is_wanted(Room(3, "A1.03", "Hörsaal (Physik)"))
    assert not is_wanted(Room(4, "S0.12", "Labor für Werkstoffprüfung"))
    assert not is_wanted(Room(5, "A0.06a", "Forschungslabor"))
    assert not is_wanted(Room(6, "B0.01", "Seminarraum"))
    assert is_wanted(Room(7, "E0.01", "Hörsaal"))
    assert not is_wanted(Room(8, "E-1.04", "project lab (Weber, linke Seite)"))
    assert not is_wanted(Room(9, "E-1.09", "SensLab"))
    assert not is_wanted(Room(10, "E-1.12", "product lab"))
    assert room_sort_key("S0.9") < room_sort_key("S0.12")
