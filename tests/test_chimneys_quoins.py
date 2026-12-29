"""Chimney stacks on gables, quoins at corners, and alternating windows"""

import os
import sys

import ifcopenshell.geom
import ifcopenshell.validate
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from examples import gable_roof, room  # noqa: E402
from molior import Molior  # noqa: E402
from molior.ifc import get_placement  # noqa: E402
from molior.rooms import document_to_faces_and_widgets  # noqa: E402

SHARE = os.path.join(ROOT, "share")


def build(rooms, faces=()):
    faces, widgets = document_to_faces_and_widgets(
        {"rooms": rooms, "faces": list(faces)}
    )
    model = Molior.from_faces_and_widgets(
        faces=faces, widgets=widgets, name="test", share_dir=SHARE
    )
    model.execute()
    return model


def boxes(model, ifc_class, name=None):
    """Lowest and highest coordinates of each element"""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    result = []
    for element in model.file.by_type(ifc_class):
        if name and element.Name != name:
            continue
        shape = ifcopenshell.geom.create_shape(settings, element)
        points = np.array(shape.geometry.verts).reshape(-1, 3)
        result.append((points.min(axis=0), points.max(axis=0)))
    return sorted(result, key=lambda box: [round(v, 3) for v in box[0]])


def house(style, width=6.0, **walls):
    """One room, 8m long, with a gable at each end"""
    rooms = [room(0, 0, 8, width, 0, "living", style, **walls)]
    gables = walls.get("east", style)
    return rooms, gable_roof(0, 0, 8, width, 3.0, style, gables=gables)


# (style, distance to the outside of the wall)
STYLES = [("sheffield", 0.25), ("foxhouse", 0.36)]


@pytest.mark.parametrize("style, out", STYLES)
def test_stack_on_each_gable(style, out):
    model = build(*house(style))
    west, east = boxes(model, "IfcChimney")
    apex = 3.0 + 6.0 * 0.35
    for low, high in (west, east):
        # in the middle of the gable, and through the roof
        assert (low[1] + high[1]) / 2 == pytest.approx(3.0, abs=0.001)
        assert low[2] < apex - 0.5 and high[2] > apex + 1.0
    # on the wall, only the oversailing courses are outside of it
    assert west[0][0] == pytest.approx(-out, abs=0.04)
    assert east[1][0] == pytest.approx(8.0 + out, abs=0.04)
    for chimney in model.file.by_type("IfcChimney"):
        assert chimney.IsTypedBy[0].RelatingType.RepresentationMaps
        assert chimney.ContainedInStructure
    assert examples.missing_types(model.file) == []


def test_no_stack_on_a_small_gable():
    assert not build(*house("sheffield", width=3.0)).file.by_type("IfcChimney")


def test_no_stack_on_a_lean_to():
    faces = [
        [[0, 0, 3], [8, 0, 3], [8, 6, 5], [0, 6, 5]],
        [[8, 6, 3], [0, 6, 3], [0, 6, 5], [8, 6, 5]],
        [[8, 0, 3], [8, 6, 3], [8, 6, 5]],
        [[0, 6, 3], [0, 0, 3], [0, 6, 5]],
    ]
    model = build(
        [room(0, 0, 8, 6, 0, "living", "sheffield")],
        [{"vertices": face, "stylename": "sheffield"} for face in faces],
    )
    assert not model.file.by_type("IfcChimney")


def test_one_stack_on_a_gable_in_two_pieces():
    """There are two stacks, though each gable has a wall under the ridge"""
    rooms, faces = house("sheffield")
    faces = faces[:2]
    top = 3.0 + 6.0 * 0.35
    for x, flip in ((8, False), (0, True)):
        for y in (0, 6):
            face = [[x, y, 3], [x, 3, 3], [x, 3, top]]
            if (y == 6) != flip:
                face.reverse()
            faces.append({"vertices": face, "stylename": "sheffield"})
    faces.append(
        {
            "vertices": [[0, 3, 3], [8, 3, 3], [8, 3, top], [0, 3, top]],
            "stylename": "sheffield",
        }
    )
    assert len(build(rooms, faces).file.by_type("IfcChimney")) == 2


def test_brick_houses_have_no_quoins():
    model = build(*house("sheffield", south="sheffield-street"))
    assert model.file.by_type("IfcChimney")
    assert not boxes(model, "IfcCovering", "quoins")


def test_default_style_has_neither():
    model = build(*house("default"))
    assert not model.file.by_type("IfcChimney")
    assert not boxes(model, "IfcCovering", "quoins")


def test_quoins_at_each_corner():
    out = 0.36
    model = build(*house("foxhouse"))
    quoins = boxes(model, "IfcCovering", "quoins")
    assert len(quoins) == 4
    face = out + 0.02
    corners = {
        (-face, -face),
        (8 + face, -face),
        (-face, 6 + face),
        (8 + face, 6 + face),
    }
    for low, high in quoins:
        assert low[2] == pytest.approx(0.0) and high[2] == pytest.approx(3.0, abs=0.01)
        assert (high - low)[0:2] == pytest.approx([0.47, 0.47], abs=0.001)
        # one of the corners of the box is the corner of the building
        near = [
            corner
            for corner in corners
            if all(
                min(abs(low[i] - corner[i]), abs(high[i] - corner[i])) < 0.001
                for i in (0, 1)
            )
        ]
        assert len(near) == 1
        corners.remove(near[0])


def test_no_quoins_beside_a_party_wall():
    model = build(*house("foxhouse", east="foxhouse-blank"))
    quoins = boxes(model, "IfcCovering", "quoins")
    assert len(quoins) == 2
    assert all(high[0] < 1.0 for _, high in quoins)


def test_quoins_where_the_street_wall_starts():
    model = build(*house("foxhouse", south="foxhouse-street"))
    assert len(boxes(model, "IfcCovering", "quoins")) == 4


def test_no_quoins_at_an_inside_corner():
    rooms = [
        room(0, 0, 5, 5, 0, "living", "foxhouse"),
        room(5, 0, 10, 5, 0, "living", "foxhouse"),
        room(0, 5, 5, 10, 0, "kitchen", "foxhouse"),
    ]
    quoins = boxes(build(rooms), "IfcCovering", "quoins")
    assert len(quoins) == 5
    assert not any(4.0 < low[0] < 6.0 and 4.0 < low[1] < 6.0 for low, _ in quoins)


def windows(model):
    """Name of the Type, and position, of windows in the south wall"""
    found = []
    for window in model.file.by_type("IfcWindow"):
        placement = get_placement(window.ObjectPlacement)
        if placement[1][3] < 0.0:
            name = window.IsTypedBy[0].RelatingType.Name
            found.append((placement[0][3], placement[2][3], name))
    return sorted(found)


def test_alternating_windows():
    model = build([room(0, 0, 10, 6, 0, "living", "sheffield-foundry", 4.2)])
    found = windows(model)
    assert len(found) == 5
    names = [name for _, _, name in found]
    assert names == [
        "sheffield_round_headed_1100x2200",
        "sheffield_round_headed_1100x1600",
    ] * 2 + ["sheffield_round_headed_1100x2200"]
    # the heads are at two levels
    tops = [round(z + int(name[-4:]) / 1000, 3) for _, z, name in found]
    assert tops == pytest.approx([3.4, 3.1, 3.4, 3.1, 3.4])
    assert examples.missing_types(model.file) == []


def test_windows_are_the_same_without_an_alternate():
    model = build([room(0, 0, 10, 6, 0, "living", "sheffield-works", 4.2)])
    assert len(windows(model)) > 1
    assert len({(z, name) for _, z, name in windows(model)}) == 1


def test_valid():
    rooms, faces = house("sheffield-foundry", south="sheffield")
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(build(rooms, faces).file, logger)
    assert logger.statements == []
