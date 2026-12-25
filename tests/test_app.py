from datetime import date, datetime, time

import pytest

from freeroom import config, db
from freeroom.splan import Booking, Room, SplanClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    today = datetime.now(config.TZ).date()
    conn = db.connect(str(path))
    db.replace_all(
        conn,
        [Room(1, "S0.01", "Seminarraum"), Room(2, "S0.02", "Seminarraum"),
         Room(3, "R0.02", "Hörsaal"), Room(4, "S0.12", "Labor für Werkstoffprüfung")],
        {1: [Booking(today, time(9, 45), time(11, 15), "Baustatik")]},
        datetime.now(config.TZ),
    )
    db.set_meta(conn, "covered_from", today.isoformat())
    db.set_meta(conn, "covered_to", today.isoformat())
    conn.close()
    monkeypatch.setattr(config, "DB_PATH", str(path))
    monkeypatch.setattr(config, "DB_URL", "")
    # These tests run on whatever day it is, so open every building every day.
    monkeypatch.setattr(config, "BUILDING_HOURS_SPEC", "")
    from freeroom.app import app
    return app.test_client()


@pytest.fixture()
def week_client(tmp_path, monkeypatch):
    """The real opening hours, with a saved plan for the week of Mon 21.12.2026."""
    path = tmp_path / "week.db"
    conn = db.connect(str(path))
    db.replace_all(
        conn,
        [Room(1, "A0.10", "Seminarraum"), Room(2, "R0.02", "Hörsaal"), Room(3, "S0.02", "Seminarraum")],
        {},
        datetime.now(config.TZ),
    )
    db.set_meta(conn, "covered_from", "2026-12-21")
    db.set_meta(conn, "covered_to", "2026-12-27")
    conn.close()
    monkeypatch.setattr(config, "DB_PATH", str(path))
    monkeypatch.setattr(config, "DB_URL", "")
    import freeroom.app
    monkeypatch.setattr(freeroom.app, "live_bookings", lambda room_id, day: [])
    return freeroom.app.app.test_client()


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


def test_labs_are_hidden(client):
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert "S0.12" not in page


def test_building_picker_filters_rooms(client):
    page = client.get("/?at=10:00&b=R").get_data(as_text=True)
    assert ">R0.02<" in page and ">S0.02<" not in page
    assert 'aria-label="Building S' in page and 'aria-label="Building R' in page
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert ">R0.02<" in page and ">S0.02<" in page


def test_building_is_kept_in_range_search_links(client):
    page = client.get("/?b=R&from=12:00").get_data(as_text=True)
    assert 'name="b" value="R"' in page
    assert "b=R" in page.split('class="card"')[1]


def _cards(page):
    return page.split('class="card')[1:]


def test_minimum_filter_applies_and_is_remembered(client):
    page = client.get("/?at=08:00&min=120").get_data(as_text=True)
    assert ">S0.01<" not in page          # free 08:00-09:45 only
    assert ">S0.02<" in page
    page = client.get("/?at=08:00").get_data(as_text=True)   # cookie remembers 2 h
    assert ">S0.01<" not in page
    page = client.get("/?at=08:00&min=0").get_data(as_text=True)
    assert ">S0.01<" in page


def test_range_without_end_uses_minimum(client):
    page = client.get("/?from=08:00&min=60").get_data(as_text=True)
    assert ">S0.01<" in page and "for at least 1 h" in page
    page = client.get("/?from=09:00&min=60").get_data(as_text=True)
    assert ">S0.01<" not in page


def test_favorites_come_first_with_status(client):
    client.post("/prefs", data={"room": 1, "action": "fav", "next": "/"})
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert "Favorites" in page
    first = _cards(page)[0]
    assert ">S0.01<" in first and "taken" in first and "free at 11:15" in first
    page = client.get("/?at=08:00").get_data(as_text=True)
    assert ">S0.01<" in _cards(page)[0] and "until 09:45" in _cards(page)[0]
    assert page.count(">S0.01<") == 1


def test_hidden_rooms_leave_the_list_and_can_come_back(client):
    resp = client.post("/prefs", data={"room": 2, "action": "hide", "next": "/?at=10:00"})
    assert resp.status_code == 303 and resp.headers["Location"].endswith("/?at=10:00")
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert not any(">S0.02<" in c for c in _cards(page) if "plain" not in c)
    assert "1 hidden room" in page
    client.post("/prefs", data={"room": 2, "action": "unhide", "next": "/"})
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert "hidden room" not in page and ">S0.02<" in page


def test_prefs_rejects_outside_redirects(client):
    resp = client.post("/prefs", data={"room": 2, "action": "fav", "next": "//evil.example"})
    assert resp.headers["Location"] == "/"
    assert client.post("/prefs", data={"room": 2, "action": "nope"}).status_code == 400


def test_free_rooms_end_when_their_building_closes(week_client):
    page = week_client.get("/?day=2026-12-21&from=18:00").get_data(as_text=True)
    assert "until 23:00" in page and "until 20:30" in page and "until 21:30" in page
    assert "until 22:00" not in page
    assert "free till close" in page


def test_saturday_leaves_out_building_r(week_client):
    page = week_client.get("/?day=2026-12-26&from=10:00").get_data(as_text=True)
    assert ">A0.10<" in page and ">S0.02<" in page and ">R0.02<" not in page
    assert "until 17:00" in page


def test_sunday_is_closed(week_client):
    page = week_client.get("/?day=2026-12-27&from=10:00").get_data(as_text=True)
    assert "closed all day on Sunday" in page


def test_room_page_shows_closing_time(week_client):
    page = week_client.get("/room/2?day=2026-12-21&from=18:00").get_data(as_text=True)
    assert "until 20:30" in page and "closes at 20:30" in page
    page = week_client.get("/room/2?day=2026-12-27&from=10:00").get_data(as_text=True)
    assert "Building closed on Sunday" in page


def test_favorite_in_a_closed_building_says_so(week_client):
    week_client.post("/prefs", data={"room": 2, "action": "fav", "next": "/"})
    page = week_client.get("/?day=2026-12-26&from=10:00").get_data(as_text=True)
    first = _cards(page)[0]
    assert ">R0.02<" in first and "closed" in first and "building closed" in first


def _count(page, building):
    return page.split(f'aria-label="Building {building}, ')[1].split('"')[0]


def test_map_links_each_building_and_shows_free_rooms(client):
    page = client.get("/?at=10:00").get_data(as_text=True)
    svg = page.split("<svg")[1].split("</svg>")[0]
    assert "b=R" in svg and "b=S" in svg
    assert "b=A" not in svg                 # no rooms saved for A in this plan
    assert _count(page, "S") == "1 free"    # S0.01 is taken, S0.12 is a lab
    assert _count(page, "R") == "1 free"
    assert "Bayerische Vermessungsverwaltung" in page and "CC BY 4.0" in page


def test_map_photo_and_script_are_served(client):
    assert client.get("/static/campus.webp").status_code == 200
    page = client.get("/?at=10:00").get_data(as_text=True)
    script = page.split('<script src="')[1].split('"')[0]
    assert client.get(script).status_code == 200


def test_map_counts_favorites_but_not_hidden_rooms(client):
    client.post("/prefs", data={"room": 2, "action": "fav", "next": "/"})
    assert _count(client.get("/?at=10:00").get_data(as_text=True), "S") == "1 free"
    client.post("/prefs", data={"room": 2, "action": "hide", "next": "/"})
    assert _count(client.get("/?at=10:00").get_data(as_text=True), "S") == "0 free"


def test_map_counts_stay_the_same_when_a_building_is_selected(week_client):
    # R closes at 20:30, so at 21:00 only A and S have rooms, whichever building is in view.
    for b in ("", "&b=A", "&b=S"):
        page = week_client.get("/?day=2026-12-21&from=21:00" + b).get_data(as_text=True)
        assert _count(page, "A") == "1 free"
        assert _count(page, "R") == "closed"
        assert _count(page, "S") == "1 free"


def test_building_without_an_outline_still_gets_a_button(client, monkeypatch):
    conn = db.connect(config.DB_PATH)
    with conn:
        conn.execute("INSERT INTO rooms(id, name) VALUES (9, 'B0.01')")
    conn.close()
    import freeroom.app
    monkeypatch.setattr(freeroom.app, "is_wanted", lambda room: True)
    page = client.get("/?at=10:00&b=B").get_data(as_text=True)
    assert ">Building B</a>" in page and ">B0.01<" in page


def _field(page, name):
    return page.split(f'name="{name}"')[1].split("</label>")[0]


def test_empty_times_mean_now(client):
    page = client.get("/?at=10:00&day=&from=&to=").get_data(as_text=True)
    assert "Now, " in page and ">S0.02<" in page and ">S0.01<" not in page
    assert ">now<" in _field(page, "from") and ">till end<" in _field(page, "to")
    assert 'value=""' in _field(page, "from")


def test_only_an_end_time_searches_from_now(client):
    page = client.get("/?at=08:00&from=&to=12:00").get_data(as_text=True)
    assert "08:00 to 12:00" in page
    assert ">S0.02<" in page and ">S0.01<" not in page
    assert 'value=""' in _field(page, "from") and 'value="12:00"' in _field(page, "to")


def test_another_day_without_times_starts_at_opening(week_client):
    page = week_client.get("/?day=2026-12-26&from=&to=").get_data(as_text=True)
    assert "07:00 to end of day" in page
    assert ">from opening<" in _field(page, "from") and 'value=""' in _field(page, "from")
    assert "from=" not in _cards(page)[0].split('"')[2]     # links keep the field empty too
    page = week_client.get("/?day=2026-12-26&from=&to=09:00").get_data(as_text=True)
    assert "07:00 to 09:00" in page


def test_minimum_shows_in_the_empty_end_field(client):
    page = client.get("/?at=08:00&min=60").get_data(as_text=True)
    assert ">for 1+ h<" in _field(page, "to")
    assert "Free for at least</span>" not in page and ">30+ min</a>" in page


@pytest.mark.parametrize("query", ["from=abc", "from=10:00&to=abc"])
def test_broken_time_shows_error(client, query):
    resp = client.get("/?" + query)
    assert resp.status_code == 200 and "look right" in resp.get_data(as_text=True)


def test_photo_credit_is_in_the_footer(client):
    page = client.get("/?at=10:00").get_data(as_text=True)
    assert "CC BY 4.0" in page.split("<footer>")[1]
    assert "CC BY 4.0" not in page.split("<footer>")[0]


@pytest.fixture()
def splan_calls(monkeypatch):
    """Replace the live check, with an empty cache, and count how often it is asked."""
    import freeroom.app
    calls = []
    monkeypatch.setattr(config, "SPLAN_PAUSED", False)
    monkeypatch.setattr(freeroom.app, "_live_cache", {})
    monkeypatch.setattr(freeroom.app._splan, "semester_for", lambda day: 1)

    def week_bookings(room_id, day, pu):
        calls.append(room_id)
        return [Booking(day, time(14, 0), time(15, 30), "Extra lecture")]

    monkeypatch.setattr(freeroom.app._splan, "week_bookings", week_bookings)
    return calls


def test_room_page_shows_the_saved_plan_without_waiting_for_splan(client, splan_calls):
    page = client.get("/room/1?at=08:00").get_data(as_text=True)
    assert "Baustatik" in page and "until 09:45" in page
    assert "live=1" in page and "Checking sPlan" in page
    assert not splan_calls


def test_live_room_page_is_checked_once_and_then_cached(client, splan_calls):
    page = client.get("/room/1?at=08:00&live=1").get_data(as_text=True)
    assert "Extra lecture" in page and "Checked live" in page
    page = client.get("/room/1?at=08:00").get_data(as_text=True)
    assert "Extra lecture" in page and "data-live" not in page
    assert splan_calls == [1]


def test_room_page_keeps_the_saved_plan_if_splan_fails(client, splan_calls, monkeypatch):
    import freeroom.app

    def down(*args):
        raise freeroom.app.SplanError("down")

    monkeypatch.setattr(freeroom.app._splan, "week_bookings", down)
    page = client.get("/room/1?at=08:00&live=1").get_data(as_text=True)
    assert "Could not reach sPlan" in page and "Baustatik" in page


def test_paused_room_page_never_asks_splan(client, splan_calls, monkeypatch):
    monkeypatch.setattr(config, "SPLAN_PAUSED", True)
    for url in ("/room/1?at=08:00", "/room/1?at=08:00&live=1"):
        page = client.get(url).get_data(as_text=True)
        assert "Baustatik" in page and "Showing the saved plan" in page
        assert "data-live" not in page
    assert "Live checks are paused" in client.get("/?at=08:00").get_data(as_text=True)
    assert not splan_calls


def test_semester_list_is_asked_only_once(monkeypatch):
    splan = SplanClient()
    asked = []

    def get_json(**params):
        asked.append(params)
        return [{"id": "7", "startdate": "2026-10-01", "enddate": "2027-03-14"}]

    monkeypatch.setattr(splan, "_get_json", get_json)
    assert splan.semester_for(date(2026, 12, 1)) == splan.semester_for(date(2027, 1, 1)) == 7
    assert len(asked) == 1


def test_cards_say_how_long_a_room_stays_free(client):
    page = client.get("/?at=09:30").get_data(as_text=True)
    assert "free all day" in page
    card = _cards(page)[-1]
    assert ">S0.01<" in card and "15 min free" in card and "soon" in card


def test_labs_come_after_other_rooms(client):
    conn = db.connect(config.DB_PATH)
    with conn:
        conn.execute("INSERT INTO rooms(id, name, description) VALUES (9, 'A0.01', 'Physik-Praktikum: Optik')")
    conn.close()
    page = client.get("/?at=08:00").get_data(as_text=True)
    assert ">A0.01<" in _cards(page)[-1]


def test_taken_room_page_says_when_it_is_free_again(client, splan_calls):
    page = client.get("/room/1?at=10:00").get_data(as_text=True)
    assert "free again at 11:15" in page
