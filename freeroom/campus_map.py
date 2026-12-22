"""Shapes for the clickable campus map, drawn on top of static/campus.webp.

All points are pixels in the original aerial photo; VIEW is the part of it that
campus.webp shows (left, top, width, height). Building names come from the
university's campus plan. To put another building on the map, add its outline,
label and color here.
"""

from __future__ import annotations

Point = tuple[int, int]

VIEW = (400, 250, 1040, 1095)

# The construction site in the top right, covered by the list of buildings.
CORNER: list[Point] = [(912, 240), (853, 700), (1450, 832), (1450, 240)]

OUTLINES: dict[str, list[Point]] = {
    "A": [(553, 304), (625, 310), (588, 640), (513, 628)],
    "E": [(783, 1041), (874, 1055), (866, 1105), (860, 1105), (858, 1135), (863, 1138),
          (853, 1204), (846, 1204), (841, 1234), (757, 1223), (762, 1188), (774, 1108)],
    "R": [(943, 1063), (1333, 1122), (1322, 1207), (1312, 1222), (1300, 1328), (1228, 1320),
          (1242, 1190), (1205, 1185), (1188, 1312), (1112, 1305), (1126, 1168), (1030, 1155),
          (1018, 1286), (940, 1278), (960, 1148), (932, 1142)],
    "S": [(1000, 828), (1077, 838), (1060, 962), (1148, 975), (1165, 855), (1238, 864),
          (1222, 985), (1318, 1000), (1333, 880), (1405, 890), (1390, 998), (1358, 996),
          (1348, 1076), (946, 1017), (956, 950), (985, 952)],
}
LABELS: dict[str, Point] = {"A": (569, 470), "E": (812, 1155), "R": (1150, 1130), "S": (1190, 1012)}
COLORS = {"A": "#2563eb", "E": "#15803d", "R": "#db2777", "S": "#ea580c"}

# Named on the map for orientation only.
OTHER_LABELS: dict[str, Point] = {
    "B": (810, 380), "C": (730, 575), "D": (848, 905), "F": (610, 1100),
    "G": (446, 1080), "H": (676, 992), "I": (525, 972), "K": (685, 915), "L": (530, 835),
    "M": (705, 805), "T": (1384, 1160),
}


def svg_points(points: list[Point]) -> str:
    """The points in the form an SVG <polygon> wants."""
    return " ".join(f"{x},{y}" for x, y in points)
