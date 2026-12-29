"""Which rule of openings.yml is used for the windows and doors of each wall"""

import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from molior import Molior  # noqa: E402
from molior.ifc import get_placement  # noqa: E402
from molior.rooms import rooms_to_faces_and_widgets  # noqa: E402
from molior.style import Style  # noqa: E402

SHARE = os.path.join(ROOT, "share")


def room(x0, x1, usage, elevation=0.0, y0=0.0, y1=5.0, **args):
    return {
        "vertices": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
        "elevation": elevation,
        "height": 3.0,
        "usage": usage,
        **args,
    }


def build(rooms):
    faces, widgets = rooms_to_faces_and_widgets(rooms)
    molior_object = Molior.from_faces_and_widgets(
        faces=faces, widgets=widgets, share_dir=SHARE
    )
    molior_object.execute()
    return molior_object


def families(molior_object, usage, other=None, elevation=0.0):
    """Rules used by exterior walls between these rooms, other is None for the
    walls at the edge of the model"""
    result = set()
    for wall in molior_object.walls:
        if wall.elevation != elevation or wall.condition != "external":
            continue
        for id_segment, segment in enumerate(wall.chain.edges()):
            edge = wall.chain.graph[segment[0]][1]
            front = edge["front_cell"]
            if edge["back_cell"].Usage() != usage:
                continue
            if (front.Usage() if front is not None else None) != other:
                continue
            result.update(o["family"] for o in wall.openings[id_segment])
    return result


def typenames(molior_object):
    products = molior_object.file.by_type("IfcWindow")
    products += molior_object.file.by_type("IfcDoor")
    return {product.IsTypedBy[0].RelatingType.Name for product in products}


@pytest.mark.parametrize("usage", ["kitchen", "living", "bedroom", "toilet"])
def test_sahn_rules(usage):
    model = build([room(0, 5, usage), room(5, 10, "sahn")])
    assert families(model, usage, "sahn") == {
        f"{usage} sahn window",
        f"{usage} sahn door",
    }
    assert families(model, usage) == {f"{usage} outside window"}


def test_outside_rules():
    model = build([room(0, 5, "bedroom"), room(5, 10, "outside")])
    assert families(model, "bedroom", "outside") == {
        "bedroom outside window",
        "bedroom outside door",
    }
    model = build([room(0, 5, "toilet"), room(5, 10, "outside")])
    assert families(model, "toilet", "outside") == {"toilet outside window"}


def test_upstairs_door_needs_a_floor():
    ground = [room(0, 5, "living"), room(5, 10, "living")]
    terrace = [room(0, 5, "living", 3.0), room(5, 10, "outside", 3.0)]
    model = build(ground + terrace)
    assert "living outside door" in families(model, "living", "outside", 3.0)

    # with columns in the open sides this is a two storey gallery
    ground[1]["usage"] = "outside"
    model = build(ground + terrace)
    assert "living outside door" in families(model, "living", "outside", 3.0)
    assert "living outside door" in families(model, "living", "outside")

    ground[1]["usage"] = "sahn"
    model = build(ground + terrace)
    assert families(model, "living", "outside", 3.0) == {"living outside window"}
    assert "living sahn door" in families(model, "living", "sahn")


def test_air_above_a_courtyard_is_not_an_unreachable_room():
    rooms = []
    for elevation in (0.0, 3.0):
        rooms.append(room(0, 4, "stair", elevation))
        rooms.append(room(4, 9, "living", elevation))
        rooms.append(room(9, 14, "sahn", elevation))
    model = build(rooms)
    assert not [text for text in model.warnings if "sahn" in text]
    assert model.shortest_path_table


def test_entrances():
    hall = room(0, 5, "circulation")
    single = "house entrance single storey"
    assert single in families(build([hall, room(5, 10, "living")]), "circulation")

    upstairs = room(0, 5, "bedroom", 3.0)
    model = build([hall, room(5, 10, "living"), upstairs])
    assert "house entrance" in families(model, "circulation")
    assert single not in families(model, "circulation")


def test_covered_entrance():
    # a hall with rooms on three sides and a porch on the other
    rooms = [
        room(0, 4, "circulation", 0.0, 4, 8),
        room(0, 4, "outside", 0.0, 0, 4),
        room(-4, 0, "living", 0.0, 4, 8),
        room(4, 8, "living", 0.0, 4, 8),
        room(0, 4, "living", 0.0, 8, 12),
        room(0, 4, "bedroom", 3.0, 4, 8),
    ]
    names = families(build(rooms), "circulation", "outside")
    assert "house entrance" in names
    rooms.append(room(0, 4, "bedroom", 3.0, 0, 4))
    names = families(build(rooms), "circulation", "outside")
    assert "house entrance covered" in names


def test_back_door():
    """a hall with an entrance at the edge of the model has a back door"""
    hall = room(0, 4, "circulation")
    model = build([hall, room(4, 8, "outside")])
    assert "circulation outside door" in families(model, "circulation", "outside")

    # not if the walls at the edge are party walls
    hall["face_styles"] = ["", "", "blank", "", "blank", "blank"]
    model = build([hall, room(4, 8, "outside")])
    names = families(model, "circulation", "outside")
    assert "house entrance single storey" in names


@pytest.mark.parametrize("blank", ["blank", "courtyard-blank"])
@pytest.mark.parametrize("usage", ["circulation", "stair"])
@pytest.mark.parametrize("storeys", [1, 2])
def test_entrance_is_not_in_a_party_wall(blank, usage, storeys):
    # the longest wall of this hall is a party wall, so is the back
    rooms = []
    for storey in range(storeys):
        hall = room(0, 2.5, usage, storey * 3.0, 0, 8)
        hall["face_styles"] = ["", "", "", "", blank, blank]
        rooms += [hall, room(2.5, 7, "living", storey * 3.0, 0, 8)]
    model = build(rooms)
    entrances = [
        door
        for door in model.file.by_type("IfcDoor")
        if door.Name.startswith("house entrance")
    ]
    assert len(entrances) == 1
    # in the front wall
    matrix = get_placement(entrances[0].ObjectPlacement)
    assert abs(matrix[0][0]) == pytest.approx(1.0)
    assert matrix[1][3] < 1.0


def test_street_and_party_walls_are_styles():
    # faces are floor, ceiling, south, east, north, west
    house = room(0, 6, "living", stylename="courtyard")
    house["face_styles"] = ["", "", "courtyard-street", "", "courtyard-blank", ""]
    model = build([house, room(6, 12, "sahn", stylename="courtyard")])
    names = typenames(model)
    assert "barred_window" in names
    assert any(name.startswith("shuttered") for name in names)
    assert any(name.startswith("arch-") for name in names)
    assert "error" not in names
    party = [
        wall
        for wall in model.file.by_type("IfcWall")
        if any(
            boundary.InternalOrExternalBoundary == "EXTERNAL_FIRE"
            for boundary in wall.ProvidesBoundaries
        )
    ]
    # the north wall of the house
    assert len(party) >= 1
    assert not any(wall.HasOpenings for wall in party)


def test_every_rule_has_a_family():
    style = Style({"share_dir": SHARE})
    for stylename in style.data:
        config = style.get(stylename)
        for name, rule in config["openings"].items():
            assert rule["family"] in config["families"], (stylename, name)


def test_sahn_rule_falls_back_to_outside():
    model = build(
        [
            room(0, 5, "living", stylename="foxhouse"),
            room(5, 10, "sahn", stylename="foxhouse"),
        ]
    )
    names = {
        window.IsTypedBy[0].RelatingType.Name
        for window in model.file.by_type("IfcWindow")
    }
    assert names and not any(name.startswith("sash") for name in names)
