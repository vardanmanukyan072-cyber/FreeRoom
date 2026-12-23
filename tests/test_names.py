import pytest

from freeroom.names import short_description


@pytest.mark.parametrize("description, short", [
    ("PC-Raum *** Raumreservierung über Rechenzentrum", "Computer lab"),
    ("Seminarraum (Show Room IAB) *** Raumreservierung über Frohwein -2304", "Seminar room"),
    ("Physik-Praktikum: Moderne Meßmethoden (Elektrik)", "Physics lab"),
    ("Hörsaal (Anton-Kathrein-Saal)", "Lecture hall"),
    ("Material Science", "Material Science"),
    ("Something new (details) ** call us **", "Something new"),
    ("A0.07", ""),
    ("", ""),
])
def test_short_description(description, short):
    assert short_description(description, "A0.07") == short
