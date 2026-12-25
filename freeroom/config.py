"""Settings shared by the scraper and the web app.

Every value can be overridden with an environment variable of the same name.
"""

import os
from zoneinfo import ZoneInfo

SPLAN_BASE = os.environ.get("SPLAN_BASE", "https://splan.th-rosenheim.de/splan/json")
# sPlan "planning unit" (semester). 0 / empty means: pick the one that covers today.
SPLAN_PU = int(os.environ.get("SPLAN_PU", "0") or 0)
# sPlan location id. 3 = Campus Rosenheim.
SPLAN_LOC = int(os.environ.get("SPLAN_LOC", "3"))

# Buildings we care about (the letters room names start with), comma separated.
BUILDINGS = [b.strip().upper() for b in os.environ.get("BUILDINGS", "A,E,R,S").split(",") if b.strip()]
# Rooms whose name or description contains one of these words are skipped
# (case-insensitive). "labor" drops labs such as "Labor für Werkstoffprüfung";
# building E also has labs with English names. E1.13 has no description in sPlan
# and is never booked, so we can't tell what it is and don't call it free.
EXCLUDE_WORDS = [
    w.strip().lower()
    for w in os.environ.get("EXCLUDE_WORDS", "labor,project lab,product lab,senslab,e1.13").split(",")
    if w.strip()
]

# Paused: the web app never contacts sPlan and room pages show the saved plan.
# On since the university's website went down on 23.12.2026. Set the default
# back to "0" when it works again, and enable the refresh workflow (see README).
SPLAN_PAUSED = os.environ.get("SPLAN_PAUSED", "1").strip().lower() not in {"", "0", "false", "no"}

# Seconds to wait between two requests to sPlan, so we stay polite.
REQUEST_DELAY = float(os.environ.get("REQUEST_DELAY", "1.5"))
USER_AGENT = os.environ.get(
    "USER_AGENT", "FreeRoom/0.1 (student hobby project; low-volume, cached)"
)

# The site's public address; Render sets this one itself.
PUBLIC_URL = os.environ.get("RENDER_EXTERNAL_URL", "")
# How often the app visits itself so Render's free tier doesn't put it to sleep
# (it does after 15 minutes without visitors). 0 turns this off.
KEEP_AWAKE_SECONDS = int(os.environ.get("KEEP_AWAKE_SECONDS", "600"))

# How many weeks ahead the nightly refresh downloads (1 = this week only).
REFRESH_WEEKS = int(os.environ.get("REFRESH_WEEKS", "2"))

DB_PATH = os.environ.get("DB_PATH", "freeroom.db")
# Where the web app downloads the nightly database from (optional).
DB_URL = os.environ.get("DB_URL", "")
# How often the web app looks for a newer database at DB_URL (a cheap
# conditional request; it only downloads when the file changed).
DB_SYNC_SECONDS = int(os.environ.get("DB_SYNC_SECONDS", "600"))
# How long a live check of one room is trusted before we ask sPlan again.
LIVE_CACHE_SECONDS = int(os.environ.get("LIVE_CACHE_SECONDS", "300"))
# How long the list of semesters is remembered.
SEMESTER_CACHE_SECONDS = int(os.environ.get("SEMESTER_CACHE_SECONDS", str(6 * 3600)))

# Building opening hours during the lecture period, as published on
# https://www.th-rosenheim.de/die-hochschule/standorte/campus-rosenheim
# Format: <building>=<Mon-Fri opens-closes>[/<Saturday opens-closes>],...
# Sundays are closed. A room is never reported free outside these hours.
BUILDING_HOURS_SPEC = os.environ.get(
    "BUILDING_HOURS",
    "A=07:00-23:00/07:00-17:00,E=07:00-21:00,R=07:00-20:30,S=07:00-21:30/07:00-17:00",
)
# Hours for buildings that have no entry above (every day).
DAY_START = os.environ.get("DAY_START", "07:30")
DAY_END = os.environ.get("DAY_END", "22:00")

TZ = ZoneInfo("Europe/Berlin")

