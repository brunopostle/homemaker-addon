"""Which rule of openings.yml is used for the door between two rooms"""

import os
import sys

import pytest
from topologic_core import Face, Vertex

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from molior import Molior  # noqa: E402
from molior.rooms import rooms_to_faces_and_widgets  # noqa: E402
from molior.wall import inside_door  # noqa: E402

SHARE = os.path.join(ROOT, "share")


@pytest.mark.parametrize(
    "type_a, type_b, room",
    [
        ("circulation", "kitchen", "kitchen"),
        ("circulation", "living", "living"),
        ("circulation", "bedroom", "bedroom"),
        ("circulation", "toilet", "toilet"),
        ("bedroom", "toilet", "toilet"),
        ("circulation", "stair", "circulation"),
        ("kitchen", "living", "kitchen living"),
        # doors that Molior.refit_doors() can add
        ("bedroom", "living", "bedroom"),
        ("bedroom", "kitchen", "bedroom"),
        # a laundry doesn't have a wide door, and a shop is like a living room
        ("utility", "living", "kitchen"),
        ("retail", "stair", "living"),
        ("retail", "living", "living"),
    ],
)
def test_most_private_room(type_a, type_b, room):
    assert inside_door(type_a, type_b) == f"{room} inside door"
    assert inside_door(type_b, type_a) == f"{room} inside door"


def room(x0, x1, usage, style="default", y1=5.0):
    return {
        "vertices": [[x0, 0], [x1, 0], [x1, y1], [x0, y1]],
        "elevation": 0.0,
        "height": 3.0,
        "usage": usage,
        "stylename": style,
    }


def build(rooms):
    faces, widgets = rooms_to_faces_and_widgets(rooms)
    model = Molior.from_faces_and_widgets(faces=faces, widgets=widgets, share_dir=SHARE)
    model.execute()
    return model


def doors(model):
    """Rule and Type of each door between two rooms"""
    return {
        door.Name: door.IsTypedBy[0].RelatingType.Name
        for door in model.file.by_type("IfcDoor")
        if " inside " in door.Name
    }


def test_courtyard_bedrooms_have_doors():
    """Living rooms have a wide open arch, bedrooms and toilets have a door"""
    style = "courtyard"
    model = build(
        [
            room(0, 4, "bedroom", style),
            room(4, 7, "circulation", style),
            room(7, 12, "living", style),
        ]
    )
    result = doors(model)
    assert set(result) == {"bedroom inside door", "living inside door"}
    assert result["bedroom inside door"].startswith("door-three-panel")
    assert result["living inside door"].startswith("arch-")


@pytest.mark.parametrize(
    "length, typename", [(5.0, "door_inside_double"), (1.6, "door_inside")]
)
def test_kitchen_living_door_is_wide_if_it_fits(length, typename):
    rooms = [room(0, 5, "kitchen", y1=length), room(5, 10, "living", y1=length)]
    assert doors(build(rooms)) == {"kitchen living inside door": typename}


def test_narrower_door_under_a_sloping_ceiling():
    """Under the ridge there is only room for a single door"""
    faces = []
    for x0, x1 in ((0.0, 5.0), (5.0, 10.0)):
        faces += [
            [[x0, 0, 0], [x1, 0, 0], [x1, 5, 0], [x0, 5, 0]],
            [[x0, 0, 0], [x1, 0, 0], [x1, 0, 1], [x0, 0, 1]],
            [[x0, 5, 0], [x1, 5, 0], [x1, 5, 1], [x0, 5, 1]],
            [[x0, 0, 1], [x1, 0, 1], [x1, 2.5, 2.6], [x0, 2.5, 2.6]],
            [[x0, 5, 1], [x1, 5, 1], [x1, 2.5, 2.6], [x0, 2.5, 2.6]],
        ]
    for x in (0.0, 5.0, 10.0):
        faces.append([[x, 0, 0], [x, 5, 0], [x, 5, 1], [x, 2.5, 2.6], [x, 0, 1]])
    widgets = []
    for x, usage in ((2.5, "kitchen"), (7.5, "living")):
        vertex = Vertex.ByCoordinates(x, 2.0, 0.5)
        vertex.Set("usage", usage)
        widgets.append(vertex)
    model = Molior.from_faces_and_widgets(
        faces=[Face.ByVertices([Vertex.ByCoordinates(*v) for v in f]) for f in faces],
        widgets=widgets,
        share_dir=SHARE,
    )
    model.execute()
    assert doors(model) == {"kitchen living inside door": "door_inside"}
    assert model.warnings == []
