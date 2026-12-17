from datetime import date, time

from freeroom.logic import free_rooms, free_until
from freeroom.splan import Booking, Room

D = date(2026, 12, 17)
END = time(22, 0)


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
    result = free_rooms(rooms, bookings, time(10, 30), END)
    assert [f.room.name for f in result] == ["S0.01", "S0.02"]
    assert free_rooms(rooms, bookings, time(10, 30), END, min_minutes=60)[0].room.name == "S0.01"
    assert len(free_rooms(rooms, bookings, time(10, 30), END, min_minutes=60)) == 1
