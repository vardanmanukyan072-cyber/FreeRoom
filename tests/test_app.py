from datetime import date, datetime, time

import pytest

from freeroom import config, db
from freeroom.splan import Booking, Room


@pytest.fixture()
def client(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    today = datetime.now(config.TZ).date()
    conn = db.connect(str(path))
    db.replace_all(
        conn,
        [Room(1, "S0.01", "Seminarraum"), Room(2, "S0.02", "Seminarraum")],
        {1: [Booking(today, time(9, 45), time(11, 15), "Baustatik")]},
        datetime.now(config.TZ),
    )
    db.set_meta(conn, "covered_from", today.isoformat())
    db.set_meta(conn, "covered_to", today.isoformat())
    conn.close()
    monkeypatch.setattr(config, "DB_PATH", str(path))
    monkeypatch.setattr(config, "DB_URL", "")
    from freeroom.app import app
    return app.test_client()


def test_index_lists_only_free_rooms(client):
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert "S0.02" in page
    assert "S0.01" not in page


def test_index_shows_until(client):
    page = client.get("/?at=08:00").get_data(as_text=True)
    assert "until 09:45" in page


def test_unknown_room_is_404(client):
    assert client.get("/room/999").status_code == 404


def test_range_excludes_rooms_booked_inside_it(client):
    page = client.get("/?from=09:00&to=12:00").get_data(as_text=True)
    assert "S0.02" in page
    assert ">S0.01<" not in page


def test_range_touching_a_booking_is_free(client):
    page = client.get("/?from=11:15&to=13:00").get_data(as_text=True)
    assert ">S0.01<" in page


def test_range_without_end_means_rest_of_day(client):
    page = client.get("/?from=12:00").get_data(as_text=True)
    assert ">S0.01<" in page and "end of day" in page


def test_range_end_before_start_shows_error(client):
    page = client.get("/?from=15:00&to=13:00").get_data(as_text=True)
    assert "has to be after" in page


def test_day_outside_saved_plan_shows_message(client):
    page = client.get("/?day=2030-01-07&from=10:00").get_data(as_text=True)
    assert "only covers" in page
