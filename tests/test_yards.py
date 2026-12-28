"""Courtyards and yards are open to the sky, porches and galleries have a roof"""

import os
import sys

import ifcopenshell.geom
import ifcopenshell.util.shape
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from molior import Molior  # noqa: E402
from molior.rooms import rooms_to_faces_and_widgets  # noqa: E402

SHARE = os.path.join(ROOT, "share")
BLANK = {side: "blank" for side in ("south", "east", "north")}


def room(x0, x1, usage, z=0.0, style="default", height=3.0, y0=0.0, y1=6.0, **sides):
    return {
        "vertices": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
        "elevation": z,
        "height": height,
        "usage": usage,
        "stylename": style,
        "face_styles": ["", ""]
        + [sides.get(side, "") for side in ("south", "east", "north", "west")],
    }


def build(rooms):
    faces, widgets = rooms_to_faces_and_widgets(rooms)
    model = Molior.from_faces_and_widgets(faces=faces, widgets=widgets, share_dir=SHARE)
    model.execute()
    return model


def boxes(model, ifc_class, name=None):
    """Lowest and highest corner of each element"""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    result = []
    for element in model.file.by_type(ifc_class):
        if name and element.Name != name:
            continue
        shape = ifcopenshell.geom.create_shape(settings, element)
        verts = ifcopenshell.util.shape.get_vertices(shape.geometry)
        result.append((verts.min(axis=0), verts.max(axis=0)))
    return result


def roofed(model, x, y=3.0):
    return any(
        low[0] < x < high[0] and low[1] < y < high[1]
        for low, high in boxes(model, "IfcRoof")
    )


def test_sahn_is_open():
    model = build([room(0, 5, "living"), room(5, 10, "sahn")])
    assert roofed(model, 2)
    assert not roofed(model, 7)


def test_yard_with_walls_is_open():
    model = build([room(0, 5, "living"), room(5, 10, "outside", **BLANK)])
    assert roofed(model, 2)
    assert not roofed(model, 7)


def test_yard_between_rooms_is_open():
    walls = {"south": "blank", "north": "blank"}
    rooms = [room(0, 5, "living"), room(5, 10, "outside", **walls)]
    assert not roofed(build(rooms + [room(10, 14, "living")]), 7)


def test_yard_with_a_gate_is_open():
    walls = {**BLANK, "south": "sheffield-street"}
    model = build([room(0, 5, "living"), room(5, 10, "outside", **walls)])
    assert not roofed(model, 7)


def test_porch_has_a_roof():
    model = build([room(0, 5, "living"), room(5, 10, "outside")])
    assert roofed(model, 7)
    assert model.file.by_type("IfcColumn")


def test_gallery_beside_a_sahn_has_a_roof():
    walls = {"south": "blank", "north": "blank"}
    rooms = [room(0, 5, "living"), room(5, 7, "outside", **walls)]
    model = build(rooms + [room(7, 12, "sahn")])
    assert roofed(model, 6)
    assert not roofed(model, 10)


@pytest.mark.parametrize("usage", ["sahn", "outside"])
def test_wall_facing_a_yard_has_a_parapet(usage):
    model = build([room(0, 5, "living"), room(5, 10, usage, **BLANK)])
    parapets = boxes(model, "IfcWall", "parapet")
    # one on each side of the room, including the one facing the yard
    assert len(parapets) == 4
    assert any(low[0] > 4.5 and high[0] < 5.5 for low, high in parapets)
    # and none around the yard
    assert all(high[0] < 5.5 for _, high in parapets)


def test_tall_yard_has_no_floor_in_the_middle():
    rooms = []
    for z in (0.0, 3.0):
        rooms += [room(0, 5, "living", z), room(5, 10, "outside", z, **BLANK)]
    model = build(rooms)
    assert not roofed(model, 7)
    slabs = boxes(model, "IfcSlab") + [
        box for box in boxes(model, "IfcCovering") if box[1][2] - box[0][2] < 0.1
    ]
    assert not [low for low, high in slabs if low[0] < 7 < high[0] and 1 < low[2] < 5]
