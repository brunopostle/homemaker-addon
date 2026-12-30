"""Doors in interior walls have to fit under a sloping ceiling."""

import os
import sys

import ifcopenshell.util.element
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from molior import Molior
from molior.ifc import get_placement
from molior.rooms import document_to_faces_and_widgets


def build_lean_to(height_start, height_end, depth=6.0):
    """Two rooms either side of an interior wall at x=4, its top slopes in y"""
    z0, z1 = height_start, height_end
    vertices = [[[4, 0, 0], [4, depth, 0], [4, depth, z1], [4, 0, z0]]]
    for x0, x1 in ((0, 4), (4, 8)):
        vertices += [
            [[x0, 0, 0], [x1, 0, 0], [x1, depth, 0], [x0, depth, 0]],
            [[x0, 0, z0], [x1, 0, z0], [x1, depth, z1], [x0, depth, z1]],
            [[x0, 0, 0], [x1, 0, 0], [x1, 0, z0], [x0, 0, z0]],
            [[x0, depth, 0], [x1, depth, 0], [x1, depth, z1], [x0, depth, z1]],
        ]
    vertices += [[[x, 0, 0], [x, depth, 0], [x, depth, z1], [x, 0, z0]] for x in (0, 8)]
    faces, widgets = document_to_faces_and_widgets(
        {"faces": [{"vertices": item, "stylename": "default"} for item in vertices]}
    )
    molior_object = Molior.from_faces_and_widgets(faces=faces, widgets=widgets)
    molior_object.execute()
    return molior_object


def lean_to(height_start, height_end, depth=6.0):
    molior_object = build_lean_to(height_start, height_end, depth)
    return [door_extent(door) for door in molior_object.file.by_type("IfcDoor")]


def door_extent(door):
    """Distance along the wall of each side of a door, and height of the top"""
    placement = get_placement(door.ObjectPlacement)
    y, z = placement[1][3], placement[2][3]
    near, far = sorted([y, y + placement[1][0] * door.OverallWidth])
    return near, far, z + door.OverallHeight


@pytest.mark.parametrize(
    "height_start,height_end", [(1.0, 3.0), (1.9, 3.0), (3.0, 1.0)]
)
def test_door_fits_under_slope(height_start, height_end):
    doors = lean_to(height_start, height_end)
    assert len(doors) == 1
    near, far, top = doors[0]
    assert far - near == pytest.approx(0.8)
    slope = (height_end - height_start) / 6.0
    # as far below the ceiling as under a flat one, 'ceiling' in share/traces.yml
    assert top + 0.2 <= height_start + slope * near + 0.001
    assert top + 0.2 <= height_start + slope * far + 0.001


def test_door_stays_where_it_fits():
    doors = lean_to(3.0, 1.0)
    assert doors[0][0] == pytest.approx(0.5)


def test_door_moves_no_further_than_it_needs():
    doors = lean_to(1.9, 3.0)
    # the roofline is 0.2m above the top of the door 2.29m along the wall
    assert 2.29 - 0.001 <= doors[0][0] <= 2.4


def test_door_that_is_only_clear_of_the_roofline_is_kept():
    # nowhere is it 0.2m below the ceiling, but this is the only way in
    doors = lean_to(1.9, 2.4)
    assert len(doors) == 1
    near, far, top = doors[0]
    lowest = 1.9 + 0.5 * near / 6.0
    assert top <= lowest + 0.001
    assert top + 0.2 > lowest


def test_windows_are_clear_of_a_sloping_ceiling():
    # the exterior walls at each side are the same shape as the interior wall
    molior_object = build_lean_to(1.5, 4.5)
    checked = 0
    for window in molior_object.file.by_type("IfcWindow"):
        placement = get_placement(window.ObjectPlacement)
        if abs(placement[1][0]) < 0.5:
            # in a wall with a level top
            continue
        y, z = placement[1][3], placement[2][3]
        lowest = min(y, y + placement[1][0] * window.OverallWidth)
        ceiling = 1.5 + 0.5 * lowest
        assert z + window.OverallHeight + 0.35 <= ceiling + 0.001
        checked += 1
    assert checked


def test_door_is_removed_when_it_fits_nowhere():
    # tall enough for the door at its highest point, but too steep for its width
    assert lean_to(1.0, 2.4, depth=2.0) == []


def test_removed_door_is_removed_from_circulation():
    molior_object = build_lean_to(1.0, 2.4, depth=2.0)
    assert not molior_object.file.by_type("IfcDoor")
    # the two rooms have no other way in, so there are no distances between them
    assert not molior_object.circulation.IsConnected()
    assert molior_object.shortest_path_table == {}
    spaces = molior_object.file.by_type("IfcSpace")
    assert len(spaces) == 2
    for space in spaces:
        psets = ifcopenshell.util.element.get_psets(space)
        assert psets["EPset_Pattern"].get("Separation") is None


def test_removed_door_is_reported():
    molior_object = build_lean_to(1.0, 2.4, depth=2.0)
    # neither room is the larger part of the building, so both are reported
    assert molior_object.circulation.Components() == [["0"], ["1"]]
    assert len(molior_object.warnings) == 2
    for message in molior_object.warnings:
        assert message.startswith("No door connects living/")


def test_door_that_fits_stays_in_circulation():
    molior_object = build_lean_to(3.0, 3.0, depth=6.0)
    assert len(molior_object.file.by_type("IfcDoor")) == 1
    assert molior_object.circulation.IsConnected()
    assert len(molior_object.circulation.Components()) == 1
    assert molior_object.warnings == []
    assert molior_object.shortest_path_table
    for space in molior_object.file.by_type("IfcSpace"):
        psets = ifcopenshell.util.element.get_psets(space)
        assert psets["EPset_Pattern"]["Separation"] > 0.0


def build_bathroom(depth):
    """A bathroom off the corridor, its wall to the corridor is 'depth' long, and
    a bedroom on the other side of it"""
    rooms = [
        ["circulation", [[0, 0], [4, 0], [4, 8], [0, 8]]],
        ["bedroom", [[4, 0], [8, 0], [8, 4], [4, 4]]],
        ["toilet", [[4, 4], [8, 4], [8, 4 + depth], [4, 4 + depth]]],
    ]
    faces, widgets = document_to_faces_and_widgets(
        {
            "rooms": [
                {"elevation": 0.0, "height": 3.0, "usage": usage, "vertices": vertices}
                for usage, vertices in rooms
            ]
        }
    )
    molior_object = Molior.from_faces_and_widgets(faces=faces, widgets=widgets)
    molior_object.execute()
    return molior_object


def door_walls(molior_object):
    """Usages either side of each wall with a door in the circulation Graph"""
    cc = molior_object.cellcomplex
    return sorted(
        sorted(cell.Usage() for cell in face.Cells_Cached(cc))
        for face in molior_object.circulation.Faces(cc)
        if face.IsVertical()
    )


def test_door_that_doesnt_fit_goes_in_another_wall():
    # the corridor wall is too short for a door, the bedroom wall isn't
    molior_object = build_bathroom(1.05)
    assert door_walls(molior_object) == [
        ["bedroom", "circulation"],
        ["bedroom", "toilet"],
    ]
    assert molior_object.warnings == []
    doors = molior_object.file.by_type("IfcDoor")
    assert len(doors) == 3
    # the door is in the wall between bedroom and bathroom
    assert [door_extent(door)[0] for door in doors].count(
        pytest.approx(4.0, abs=0.1)
    ) == 1
    # the Graph changed, so distances are calculated again, through the bedroom
    assert molior_object.circulation.IsConnected()
    usages = {
        cell.Usage(): cell.Get("index")
        for cell in molior_object.circulation.Cells(molior_object.cellcomplex)
    }
    table = molior_object.shortest_path_table
    corridor, bedroom, toilet = (
        usages[usage] for usage in ("circulation", "bedroom", "toilet")
    )
    assert table[corridor][toilet] == pytest.approx(
        table[corridor][bedroom] + table[bedroom][toilet]
    )


def test_door_that_fits_isnt_moved():
    molior_object = build_bathroom(1.2)
    assert door_walls(molior_object) == [
        ["bedroom", "circulation"],
        ["circulation", "toilet"],
    ]
    assert len(molior_object.file.by_type("IfcDoor")) == 3
