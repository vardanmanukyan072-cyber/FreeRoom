from datetime import date, time

from freeroom import config
from freeroom.hours import opening_hours, parse_building_hours

MONDAY, SATURDAY, SUNDAY = date(2026, 12, 21), date(2026, 12, 26), date(2026, 12, 27)


def test_parse_weekday_and_saturday():
    table = parse_building_hours("A=07:00-23:00/07:00-17:00, R=07:00-20:30")
    assert table["A"][0] == (time(7, 0), time(23, 0))
    assert table["A"][5] == (time(7, 0), time(17, 0))
    assert table["R"][4] == (time(7, 0), time(20, 30))
    assert table["R"][5] is None
    assert table["A"][6] is None


def test_default_hours_match_the_published_ones():
    assert opening_hours("A", MONDAY) == (time(7, 0), time(23, 0))
    assert opening_hours("R", MONDAY) == (time(7, 0), time(20, 30))
    assert opening_hours("E", MONDAY) == (time(7, 0), time(21, 0))
    assert opening_hours("E", SATURDAY) is None
    assert opening_hours("S", MONDAY) == (time(7, 0), time(21, 30))
    assert opening_hours("S", SATURDAY) == (time(7, 0), time(17, 0))
    assert opening_hours("R", SATURDAY) is None
    assert opening_hours("A", SUNDAY) is None


def test_building_without_entry_uses_day_start_and_end(monkeypatch):
    monkeypatch.setattr(config, "DAY_START", "08:00")
    monkeypatch.setattr(config, "DAY_END", "20:00")
    assert opening_hours("B", SUNDAY) == (time(8, 0), time(20, 0))
