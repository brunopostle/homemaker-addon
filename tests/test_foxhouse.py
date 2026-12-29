"""The 'foxhouse' style, gritstone and mullioned windows"""

import os
import sys

import ifcopenshell
import ifcopenshell.util.element
import ifcopenshell.validate
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.ifc import get_placement  # noqa: E402
from molior.style import Style  # noqa: E402

SHARE = os.path.join(ROOT, "share")
STYLES = ["foxhouse", "foxhouse-street", "foxhouse-blank"]


@pytest.fixture(scope="module", params=["gabled", "courtyard", "porch", "shop"])
def model(request):
    result = examples.build(request.param, "foxhouse")
    result.building_name = request.param
    return result


def placed(model):
    """Each opening with its wall, rule and size"""
    for wall in model.walls:
        for openings in wall.openings:
            for opening in openings:
                db = wall.get_family(opening["family"])
                yield wall, opening, db, db["list"][opening["size"]]


def materials(element):
    return {
        material.Name for material in ifcopenshell.util.element.get_materials(element)
    }


def test_nothing_is_missing(model):
    assert examples.missing_types(model.file) == []
    assert model.warnings == []


def test_valid(model):
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model.file, logger)
    assert logger.statements == []


def test_walls_are_gritstone(model):
    walls = [wall for wall in model.file.by_type("IfcWall") if wall.Name == "exterior"]
    assert walls
    for wall in walls:
        assert "Foxhouse coursed gritstone" in materials(wall)
    assert not any("brick" in item.Name for item in model.file.by_type("IfcMaterial"))


def test_openings_fit_under_the_eaves(model):
    windows = 0
    for wall, opening, db, size in placed(model):
        if not size["typename"].startswith("foxhouse"):
            continue
        windows += db["type"] == "window"
        top = opening["up"] + size["height"]
        assert top + size["above"] <= wall.height - wall.trim + 1e-6
        if db["type"] == "window":
            assert top == pytest.approx(wall.height - 0.45)
    assert windows > 1


def test_string_course_is_at_the_foot_of_an_upper_wall(model):
    strings = [
        round(float(get_placement(item.ObjectPlacement)[2][3]), 3)
        for item in model.file.by_type("IfcCovering")
        if item.Name == "string course"
    ]
    upper = {wall.elevation for wall in model.walls if wall.elevation > 0.0}
    # or at the foot of a gable, this isn't a Wall
    upper.add(max(wall.elevation + wall.height for wall in model.walls))
    assert strings
    assert set(strings) <= {round(elevation, 3) for elevation in upper}


def test_cart_entrance():
    model = examples.build("courtyard", "foxhouse")
    assert [
        size["typename"]
        for _, opening, _, size in placed(model)
        if opening["family"] == "house entrance gate"
    ] == ["foxhouse_cart_entrance_2100x2650"]


@pytest.mark.parametrize("stylename", STYLES)
def test_library_has_every_type(stylename):
    style = Style({"share_dir": SHARE})
    data = style.get(stylename)
    for rule in data["openings"].values():
        ifc_class = {"door": "IfcDoorType", "window": "IfcWindowType"}[rule["type"]]
        for size in data["families"][rule["family"]]:
            found = style.get_from_library(stylename, ifc_class, size["typename"])
            assert found and found[2], size["typename"]


def test_windows_are_cut_down_from_the_hand_made_ones():
    """Shorter lower lights, the mouldings and the upper lights are the same"""

    def stone(ifc_file, name):
        (window,) = [
            item for item in ifc_file.by_type("IfcWindowType") if item.Name == name
        ]
        (body,) = [
            item.MappedRepresentation
            for item in window.RepresentationMaps
            if item.MappedRepresentation.RepresentationIdentifier == "Body"
        ]
        item = body.Items[0]
        used = {i for face in item.Faces for i in face.CoordIndex}
        return len(item.Faces), [
            item.Coordinates.CoordList[i - 1] for i in sorted(used)
        ]

    library = ifcopenshell.open(os.path.join(SHARE, "foxhouse", "library.ifc"))
    original = ifcopenshell.open(
        os.path.join(ROOT, "authoring", "foxhouse-windows.ifc")
    )
    for lights in (1, 2, 3, 4):
        faces, points = stone(original, f"MULLION{lights}")
        for height in (1985, 1685, 1385):
            faces_new, points_new = stone(library, f"foxhouse_window_{lights}x{height}")
            assert faces_new == faces
            cut = 1.985 - height / 1000
            for a, b in zip(points, points_new, strict=True):
                expected = a[2] - cut if a[2] > 1.0 else a[2]
                assert b == pytest.approx((a[0], a[1], expected), abs=0.0001)
