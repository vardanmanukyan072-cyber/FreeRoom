# FreeRoom

Which rooms in buildings A, E, R and S on campus Rosenheim are free right now, and until when. Labs are left out.

FreeRoom reads the public [TH Rosenheim sPlan](https://splan.th-rosenheim.de/splan/mobile). Every night (with a backup run before morning, and two more on weekdays to catch same-day changes) it saves every room's timetable into a small SQLite file. The web page uses that file to list free rooms instantly, and when you tap a room it shows the saved day at once and then asks sPlan again for just that room, so you see a live answer before you walk over.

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

On a phone the free rooms come first: tap a building button above the list, or "Show map" for the campus map, and "Later…" for another day or time. Tap a building to see only its rooms, and "All" or "Show all" to go back. On a computer the map stays on the left while the room list scrolls on the right. The number next to each building is how many of its rooms are free at the chosen time.

Use the Day / From / To form to find rooms free for a whole time range, for example 13:00 to 18:00. An empty "From" means now, or opening time on another day. An empty "To" means the rest of the day.

Use the "30+ min" to "2+ h" buttons to skip short gaps, for example only rooms free for an hour or more. The page remembers that choice. With no "To", it then finds rooms free for at least that long from "From".

Tap the star next to a room to make it a favorite. Favorites stay on top of the list and show whether they are free or taken, and when they free up. Open a room and tap "Hide this room" to drop rooms you can't use; hidden rooms are listed at the bottom with a "Show again" button. Favorites, hidden rooms and the minimum are kept in cookies on your phone, so there are no accounts. Starring and hiding update the page in place (`freeroom/static/prefs.js`); without JavaScript the page reloads instead.

Add `?at=10:00` to the address to see what the page would show at another time today.

Run the tests with `pytest`.

## Settings

All settings live in `freeroom/config.py` and can be changed with environment variables, for example `BUILDINGS=A,B,E,R,S` to add a building, `EXCLUDE_WORDS` to change which kinds of rooms are hidden (it replaces the default list), or `REQUEST_DELAY=2` to be even gentler with sPlan.

Rooms are only listed while their building is open, using the lecture-period hours from the [campus page](https://www.th-rosenheim.de/die-hochschule/standorte/campus-rosenheim): A Mon–Fri 07:00–23:00 and Sat 07:00–17:00, E Mon–Fri 07:00–21:00, R Mon–Fri 07:00–20:30, S Mon–Fri 07:00–21:30 and Sat 07:00–17:00, closed on Sundays. Change them with `BUILDING_HOURS`, for example `BUILDING_HOURS=A=07:00-23:00/07:00-17:00,R=07:00-20:30`.

## Campus map

The photo is `freeroom/static/campus.webp`, cropped and dimmed from the DOP20 aerial photo by the [Bayerische Vermessungsverwaltung](https://geodaten.bayern.de/opengeodata/) (CC BY 4.0, so the credit line at the bottom of the page has to stay). The clickable outlines, labels and colors are in `freeroom/campus_map.py`. A building without an outline there gets a plain button under the map.

`freeroom/static/campus.js` fetches the page of each building in the background, so a tap on the map switches the list at once instead of loading a new page. Without JavaScript the same links load normally.

## Hosting (free)

1. The **Nightly timetable refresh** workflow in the Actions tab publishes `freeroom.db` to the `data` branch. Run it once by hand with "Run workflow" after merging.
2. On [Render](https://render.com), create a new Blueprint from this repository. `render.yaml` sets up a free web service that checks the `data` branch for a newer database every 10 minutes.

The free Render tier sleeps after 15 minutes without visitors, and waking it takes about 30 seconds. To avoid that, the app requests its own `/healthz` every 10 minutes (`freeroom/keepawake.py`; `KEEP_AWAKE_SECONDS=0` turns it off). Running all month uses up to 744 of the workspace's 750 free hours, so a second free service in the same Render workspace would run out.

## Ideas for later

- Filters: room type (lecture room vs lab), projector, seats
- Other buildings and campuses
