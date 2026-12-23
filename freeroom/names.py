"""Short English names for sPlan's long German room descriptions."""

from __future__ import annotations

import re

# The first word found in a description decides the name, so order matters.
KINDS = [
    ("pc-raum", "Computer lab"),
    ("maclab", "Mac lab"),
    ("physik-praktikum", "Physics lab"),
    ("sammlung chemie", "Chemistry collection"),
    ("hörsaal", "Lecture hall"),
    ("seminarraum", "Seminar room"),
    ("übungsraum", "Exercise room"),
    ("studierzimmer", "Study room"),
    ("masterraum", "Master's room"),
    ("scale-up", "SCALE-UP room"),
    ("werkstoffzentrum", "Materials centre"),
    ("werkstoffprüfung", "Materials testing"),
    ("klimakammer", "Climate chamber"),
    ("mikrotom", "Microtome room"),
]


def short_description(description: str, room_name: str = "") -> str:
    """'PC-Raum *** Raumreservierung über ...' -> 'Computer lab'."""
    text = description.split("**")[0].strip()      # booking notes and contacts follow the stars
    if text == room_name:
        return ""                                   # sPlan has nothing to say about this room
    for word, kind in KINDS:
        if word in text.lower():
            return kind
    return re.split(r"\s*[(/:]", text)[0]           # unknown: keep the words before any detail
