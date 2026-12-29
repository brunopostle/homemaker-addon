"""Chimney stacks on a ridge, in a side wall and in a yard"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_chimneys_quoins import boxes, build  # noqa: E402
import examples  # noqa: E402
from examples import gable_roof, room  # noqa: E402

RIDGE = 3.0 + 6.0 * 0.35


def two_rooms(style, roof=True, inside="", **walls):
    """A cross wall at x=6, a ridge at y=3"""
    rooms = [
        room(0, 0, 6, 6, 0, "living", style, east=inside or style, **walls),
        room(6, 0, 10, 6, 0, "kitchen", style, west=inside or style),
    ]
    return rooms, gable_roof(0, 0, 10, 6, 3.0, style) if roof else []


def middle(box, axis):
    return (box[0][axis] + box[1][axis]) / 2


@pytest.mark.parametrize("style", ["sheffield", "foxhouse"])
def test_stack_on_the_ridge(style):
    model = build(*two_rooms(style, inside=style + "-stack"))
    (box,) = boxes(model, "IfcChimney", "ridge chimney")
    assert middle(box, 0) == pytest.approx(6.0, abs=0.001)
    assert middle(box, 1) == pytest.approx(3.0, abs=0.001)
    assert box[0][2] < RIDGE - 0.5 and box[1][2] > RIDGE + 1.0
    # and the gables still have theirs
    assert len(model.file.by_type("IfcChimney")) == 3
    assert examples.missing_types(model.file) == []


def test_one_stack_for_two_storeys_and_a_wall_in_two_parts():
    stack = "sheffield-stack"
    rooms = []
    for z in (0.0, 3.0):
        rooms += [
            room(0, 0, 6, 2, z, "kitchen", "sheffield", east=stack),
            room(0, 2, 6, 6, z, "living", "sheffield", east=stack),
            room(6, 0, 10, 6, z, "living", "sheffield", west=stack),
        ]
    model = build(rooms, gable_roof(0, 0, 10, 6, 6.0, "sheffield"))
    (box,) = boxes(model, "IfcChimney", "ridge chimney")
    assert middle(box, 1) == pytest.approx(3.0, abs=0.001)


def test_wall_along_the_ridge():
    stack = "sheffield-stack"
    rooms = [
        room(0, 0, 10, 3, 0, "living", "sheffield", north=stack),
        room(0, 3, 10, 6, 0, "kitchen", "sheffield", south=stack),
    ]
    model = build(rooms, gable_roof(0, 0, 10, 6, 3.0, "sheffield"))
    (box,) = boxes(model, "IfcChimney", "ridge chimney")
    assert middle(box, 1) == pytest.approx(3.0, abs=0.001)
    assert box[1][2] > RIDGE + 1.0
    # wide along the wall
    assert box[1][0] - box[0][0] > box[1][1] - box[0][1]


@pytest.mark.parametrize("style, out", [("sheffield", 0.25), ("foxhouse", 0.36)])
def test_stack_in_a_side_wall(style, out):
    model = build(*two_rooms(style, south=style + "-stack"))
    (box,) = boxes(model, "IfcChimney", "side wall chimney")
    assert box[0][1] == pytest.approx(-out, abs=0.04)
    assert box[0][2] == pytest.approx(2.8, abs=0.001)
    assert box[1][2] > RIDGE + 0.5
    # not over a window
    windows = [window for window in boxes(model, "IfcWindow") if window[1][1] < 0.1]
    assert windows
    half = {"sheffield": 0.45, "foxhouse": 0.5}[style]
    for low, high in windows:
        if low[0] < 6.0:
            at = middle(box, 0)
            glass = (high[0] - low[0]) / 2
            # the ends of a lintel can go under it
            assert abs(at - (low[0] + high[0]) / 2) > half + glass - 0.35


def test_flat_roof():
    model = build(*two_rooms("sheffield", roof=False, inside="sheffield-stack"))
    (box,) = boxes(model, "IfcChimney")
    assert box[1][2] > 4.0
    assert [middle(box, 0), middle(box, 1)] == pytest.approx([6.0, 3.0], abs=0.001)


def test_gable_in_the_stack_style_has_one_stack():
    model = build(*two_rooms("sheffield", west="sheffield-stack"))
    assert len(model.file.by_type("IfcChimney")) == 2
    assert not boxes(model, "IfcChimney", "side wall chimney")


def test_stack_in_a_yard():
    walls = {side: "sheffield-blank" for side in ("north", "east", "west")}
    yard = room(0, 6, 8, 12, 0, "sahn", "sheffield", **walls)
    yard["face_styles"][0] = "sheffield-stack"
    model = build([room(0, 0, 8, 6, 0, "living", "sheffield"), yard])
    (box,) = boxes(model, "IfcChimney")
    assert [middle(box, 0), middle(box, 1)] == pytest.approx([4.0, 9.0], abs=0.001)
    assert box[0][2] < 0.0 and box[1][2] > 10.0


def test_clear_position():
    from molior.chimney import Chimney

    chimney = Chimney({"width": 1.0})
    assert chimney.clear_position(0.0, 6.0, []) == 3.0
    assert chimney.clear_position(0.0, 6.0, [[2.0, 3.2]]) == pytest.approx(3.7)
    # nowhere to go
    assert chimney.clear_position(0.0, 6.0, [[0.5, 5.5]]) == 3.0
