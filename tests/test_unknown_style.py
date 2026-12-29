"""A stylename that isn't in the share folder is reported"""

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from molior import Molior
from molior.rooms import document_to_faces_and_widgets


def build(stylenames, lite=False):
    """A room with these styles on its first Faces, 'lite' leaves out a Face"""
    room = {
        "vertices": [[0, 0], [4, 0], [4, 4], [0, 4]],
        "elevation": 0,
        "height": 3,
        "usage": "living",
    }
    faces, widgets = document_to_faces_and_widgets({"rooms": [room]})
    if lite:
        faces = faces[:-1]
    for face, stylename in zip(faces, stylenames):
        face.Set("stylename", stylename)
    model = Molior.from_faces_and_widgets(faces=faces, widgets=widgets, name="House")
    model.execute()
    return model


@pytest.mark.parametrize("lite", [False, True])
def test_unknown_style_is_reported_once(lite):
    model = build(["bungalow"] * 3 + ["None", "jeonju"], lite)
    assert bool(model.cellcomplex) is not lite
    assert model.file.by_type("IfcWall")
    messages = [text for text in model.warnings if text.startswith("Style ")]
    assert messages == [
        "Style '"
        + name
        + "' not found, using 'default' for these parts of building 'House'"
        for name in ("None", "bungalow")
    ]


def test_known_styles_are_not_reported():
    # Blender adds a number to the name of a copied material, this is ignored
    model = build(["jeonju.001", "jeonju-blank", "nonplanar", "default"])
    assert not [text for text in model.warnings if text.startswith("Style ")]
