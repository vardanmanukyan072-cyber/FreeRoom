# FreeRoom

[![Tests](https://github.com/vardanmanukyan072-cyber/FreeRoom/actions/workflows/tests.yml/badge.svg)](https://github.com/vardanmanukyan072-cyber/FreeRoom/actions/workflows/tests.yml)

**Find a free room on campus Rosenheim: which ones are free right now, and for how long.**

**[Open the live site →](https://freeroom-dtjr.onrender.com)**

<p>
  <img src="docs/phone-list.png" width="260" alt="Phone view: a list of free rooms showing how long each stays free">
  <img src="docs/phone-map.png" width="260" alt="Phone view with the campus map open and the number of free rooms per building">
  <img src="docs/phone-room.png" width="260" alt="Room page: taken, free again at a given time, with the day's timetable">
</p>

<p>
  <img src="docs/computer.png" width="800" alt="Computer view: campus map on the left, search and free rooms on the right">
</p>

<sub>Aerial photo in the screenshots: <a href="https://geodaten.bayern.de/opengeodata/">Bayerische Vermessungsverwaltung</a>, CC BY 4.0, edited.</sub>

## The problem

The university's timetable ([sPlan](https://splan.th-rosenheim.de/splan/mobile)) shows one room at a time. To find somewhere to study between lectures you would have to open rooms one by one. FreeRoom checks all of them at once, for buildings A, E, R and S.

## Features

- Free rooms now, or for any day and time range in the saved plan
- How long each room stays free, and when a taken one frees up
- Clickable campus map and per-building counts
- Favorites and hidden rooms, without accounts
- A live check against sPlan when you open a room
- Separate layouts for phones and computers, and dark mode

## Built with

Python 3.12, Flask, SQLite, BeautifulSoup, plain JavaScript and CSS (no front-end framework), pytest, GitHub Actions and Render.

## Design decisions

| Problem | What FreeRoom does |
| --- | --- |
| sPlan has no documented API | Calls the endpoints its mobile site uses and parses the returned HTML grid. A missing grid raises an error instead of reporting every room as free. |
| Asking sPlan about every room on every visit would be slow and impolite | A scheduled GitHub Actions job saves all timetables to a SQLite file, with 1.5 s between requests. |
| No paid database or server | The job publishes the file to a `data` branch, and the web app downloads it when it changes. |
| The snapshot can be out of date | A room page shows the saved day at once, then swaps in a live answer. Live answers are cached for 5 minutes. |
| The hosting server is far from the users | `nav.js` swaps views in place and fetches buildings and rooms ahead of the tap. The links still work without JavaScript. |

## Using it

On a phone the free rooms come first: tap a building button above the list, or "Show map" for the campus map, and "Later…" for another day or time. Tap a building to see only its rooms, and "All" or "Show all" to go back. On a computer the map stays on the left while the room list scrolls on the right. The number next to each building is how many of its rooms are free at the chosen time.

Use the Day / From / To form to find rooms free for a whole time range, for example 13:00 to 18:00. An empty "From" means now, or opening time on another day. An empty "To" means the rest of the day.

Use the "30+ min" to "2+ h" buttons to skip short gaps, for example only rooms free for an hour or more. The page remembers that choice. With no "To", it then finds rooms free for at least that long from "From".

Tap the star next to a room to make it a favorite. Favorites stay on top of the list and show whether they are free or taken, and when they free up. Open a room and tap "Hide this room" to drop rooms you can't use; hidden rooms are listed at the bottom with a "Show again" button. Favorites, hidden rooms and the minimum are kept in cookies on your phone, so there are no accounts. Starring and hiding update the page in place (`freeroom/static/prefs.js`); without JavaScript the page reloads instead.

Add `?at=10:00` to the address to see what the page would show at another time today.

## How it works

```
GitHub Actions (nightly)            Web app (Flask, phone friendly)
python -m freeroom.refresh  ──►  freeroom.db on the "data" branch  ──►  list of free rooms
   ~140 requests, 1.5 s apart                                          tap a room → live check in sPlan
```

sPlan has no official API. The mobile site loads its data from `/splan/json?m=...`, and FreeRoom calls the same endpoints:

| Call | What it returns |
| --- | --- |
| `m=getpus` | semesters (`pu`), with start and end dates |
| `m=getros&loc=3` | all rooms on campus Rosenheim with their ids (S0.01 is id 231) |
| `m=getTT&sel=ro&ro=<id>&pu=<pu>&dfc=<date>&loc=3&sd=true&sa=false&cb=o` | one room's week as an HTML grid; `freeroom/splan.py` turns it into bookings |

## Run it on your laptop

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m freeroom.refresh            # takes about 4 minutes, writes freeroom.db
flask --app freeroom.app run          # open http://127.0.0.1:5000
```

Run the tests with `pytest`.

## Settings

All settings live in `freeroom/config.py` and can be changed with environment variables, for example `BUILDINGS=A,B,E,R,S` to add a building, `EXCLUDE_WORDS` to change which kinds of rooms are hidden (it replaces the default list), or `REQUEST_DELAY=2` to be even gentler with sPlan.

Rooms are only listed while their building is open, using the lecture-period hours from the [campus page](https://www.th-rosenheim.de/die-hochschule/standorte/campus-rosenheim): A Mon–Fri 07:00–23:00 and Sat 07:00–17:00, E Mon–Fri 07:00–21:00, R Mon–Fri 07:00–20:30, S Mon–Fri 07:00–21:30 and Sat 07:00–17:00, closed on Sundays. Change them with `BUILDING_HOURS`, for example `BUILDING_HOURS=A=07:00-23:00/07:00-17:00,R=07:00-20:30`.

## Campus map

The photo is `freeroom/static/campus.webp`, cropped and dimmed from the DOP20 aerial photo by the [Bayerische Vermessungsverwaltung](https://geodaten.bayern.de/opengeodata/) (CC BY 4.0, so the credit line at the bottom of the page has to stay). The clickable outlines, labels and colors are in `freeroom/campus_map.py`. A building without an outline there gets a plain button under the map.

`freeroom/static/nav.js` swaps views in place, so tapping a building, a time or a room does not load a new page. It fetches buildings ahead of time, and a room when the pointer reaches it. Without JavaScript the same links load normally.

## Hosting (free)

1. The **Nightly timetable refresh** workflow in the Actions tab publishes `freeroom.db` to the `data` branch. Run it once by hand with "Run workflow" after merging.
2. On [Render](https://render.com), create a new Blueprint from this repository. `render.yaml` sets up a free web service that checks the `data` branch for a newer database every 10 minutes.

The free Render tier sleeps after 15 minutes without visitors, and waking it takes about 30 seconds. To avoid that, the app requests its own `/healthz` every 10 minutes (`freeroom/keepawake.py`; `KEEP_AWAKE_SECONDS=0` turns it off). Running all month uses up to 744 of the workspace's 750 free hours, so a second free service in the same Render workspace would run out.

## Pausing sPlan requests

When the university's website is down, stop both things that contact sPlan:

- The scheduled refresh: in the Actions tab, open **Nightly timetable refresh** and choose "Disable workflow".
- The live check on room pages: set the default of `SPLAN_PAUSED` in `freeroom/config.py` to `"1"`.

The site then runs on the last saved plan, which covers two weeks. To resume, enable the workflow, start it once with "Run workflow", and set `SPLAN_PAUSED` back to `"0"`.

Both have been paused since 25.12.2026.

## Ideas for later

- Filters: room type (lecture room vs lab), projector, seats
- Other buildings and campuses
