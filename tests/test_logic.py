from datetime import date, time

from freeroom.logic import free_again_at, free_between, free_rooms, free_until
from freeroom.splan import Booking, Room

D = date(2026, 12, 17)
END = time(22, 0)
OPEN = lambda room: (time(7, 0), END)  # noqa: E731


def b(start, end, title="Lecture"):
    return Booking(D, time.fromisoformat(start), time.fromisoformat(end), title)


def test_busy_room_is_not_free():
    assert free_until([b("09:45", "11:15")], time(10, 0), END) is None


def test_free_until_next_booking():
    assert free_until([b("08:00", "09:30"), b("11:45", "13:15", "Math")], time(10, 0), END) == (time(11, 45), "Math")


def test_free_rest_of_day():
    assert free_until([b("08:00", "09:30")], time(10, 0), END) == (END, None)


def test_booking_end_is_exclusive():
    assert free_until([b("08:00", "09:30")], time(9, 30), END) == (END, None)


def test_closed_after_day_end():
    assert free_until([], time(22, 30), END) is None


def test_sorted_longest_first_and_min_filter():
    rooms = [Room(1, "S0.02"), Room(2, "S0.01"), Room(3, "S1.01")]
    bookings = {1: [b("11:00", "12:00")], 3: [b("10:00", "11:00")]}
    result = free_rooms(rooms, bookings, time(10, 30), OPEN)
    assert [f.room.name for f in result] == ["S0.01", "S0.02"]
    assert free_rooms(rooms, bookings, time(10, 30), OPEN, min_minutes=60)[0].room.name == "S0.01"
    assert len(free_rooms(rooms, bookings, time(10, 30), OPEN, min_minutes=60)) == 1


def test_free_between_whole_range():
    items = [b("08:00", "09:30"), b("18:30", "20:00", "Evening")]
    assert free_between(items, time(13, 0), time(18, 0), END) == (time(18, 30), "Evening")


def test_free_between_rejects_overlap_inside_range():
    assert free_between([b("15:30", "17:00")], time(13, 0), time(18, 0), END) is None


def test_free_between_touching_edges_is_ok():
    items = [b("11:45", "13:00"), b("18:00", "19:00", "Next")]
    assert free_between(items, time(13, 0), time(18, 0), END) == (time(18, 0), "Next")


def test_free_between_rest_of_day():
    assert free_between([b("08:00", "09:30")], time(12, 0), END, END) == (END, None)
    assert free_between([b("20:00", "21:00")], time(12, 0), END, END) is None


def test_free_rooms_with_range():
    rooms = [Room(1, "S0.01"), Room(2, "S0.02")]
    bookings = {1: [b("15:30", "17:00")]}
    result = free_rooms(rooms, bookings, time(13, 0), OPEN, until=time(18, 0))
    assert [f.room.name for f in result] == ["S0.02"]


def test_short_free_room_is_listed_after_a_long_one():
    # Regression: the "until" argument used to be overwritten inside the loop,
    # so after the first free room every later room was checked as a range.
    rooms = [Room(1, "S0.01"), Room(2, "S0.02")]
    bookings = {2: [b("15:30", "17:00")]}
    result = free_rooms(rooms, bookings, time(14, 50), OPEN)
    assert [(f.room.name, f.free_until) for f in result] == [("S0.01", END), ("S0.02", time(15, 30))]


def test_free_again_follows_back_to_back_bookings():
    items = [b("11:15", "12:45"), b("09:45", "11:15"), b("14:00", "15:00")]
    assert free_again_at(items, time(10, 0), END) == time(12, 45)
    assert free_again_at([b("20:00", "22:00")], time(21, 0), END) is None


def test_rooms_close_with_their_building():
    rooms = [Room(1, "A0.01"), Room(2, "R0.01"), Room(3, "S0.01")]
    hours = {"A": (time(7, 0), time(23, 0)), "R": (time(7, 0), time(20, 30)), "S": None}
    result = free_rooms(rooms, {}, time(18, 0), lambda r: hours[r.name[0]])
    assert [(f.room.name, f.free_until, f.next_title) for f in result] == [
        ("A0.01", time(23, 0), None), ("R0.01", time(20, 30), None)]


def test_room_is_not_free_before_its_building_opens():
    rooms = [Room(1, "A0.01")]
    assert free_rooms(rooms, {}, time(6, 30), lambda r: (time(7, 0), END)) == []
