"""The 'sheffield' style, and the placement of openings that it depends on"""

import os
import sys


import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.baseclass import TraceClass  # noqa: E402
from molior.ifc import get_placement  # noqa: E402
from molior.style import Style  # noqa: E402

SHARE = os.path.join(ROOT, "share")
STYLES = ["sheffield", "sheffield-street", "sheffield-works", "sheffield-blank"]


@pytest.fixture(scope="module", params=list(examples.BUILDINGS))
def model(request):
    result = examples.build(request.param, "sheffield")
    result.building_name = request.param
    return result


def placed(model):
    """Each opening with its wall and family"""
    for wall in model.walls:
        for id_segment, openings in enumerate(wall.openings):
            for opening in openings:
                db = wall.get_family(opening["family"])
                yield wall, id_segment, opening, db, db["list"][opening["size"]]


def typenames(model, ifc_class):
    return {
        element.IsTypedBy[0].RelatingType.Name
        for element in model.file.by_type(ifc_class)
    }


def test_nothing_is_missing(model):
    assert examples.missing_types(model.file) == []


def test_openings_fit(model):
    count = 0
    for wall, _, opening, db, size in placed(model):
        if not size["typename"].startswith("sheffield"):
            continue
        count += 1
        top = opening["up"] + size["height"]
        assert top <= wall.height - wall.ceiling + 1e-6
        assert top + size.get("above", 0.0) <= wall.height - wall.trim + 1e-6
    assert count > 4


def test_heads_are_aligned(model):
    for wall, _, opening, db, size in placed(model):
        if db["type"] == "window" and size["typename"].startswith("sheffield"):
            top = opening["up"] + size["height"]
            assert top == pytest.approx(wall.height - 0.6)


def test_windows_are_drawn_where_they_were_placed(model):
    placement = get_placement
    heights = sorted(
        round(float(placement(window.ObjectPlacement)[2][3]), 3)
        for window in model.file.by_type("IfcWindow")
    )
    expected = sorted(
        round(wall.elevation + opening["up"], 3)
        for wall, _, opening, db, _ in placed(model)
        if db["type"] == "window"
    )
    assert heights == expected


def test_plinth_stops_at_doors(model):
    doors = sum(
        1
        for wall, _, _, db, _ in placed(model)
        if db["type"] == "door" and wall.condition != "internal" and wall.level == 0
    )
    gaps = [
        opening
        for opening in model.file.by_type("IfcOpeningElement")
        if opening.VoidsElements[0].RelatingBuildingElement.is_a("IfcCovering")
    ]
    assert gaps
    assert len(gaps) <= doors


def test_walls_have_the_colour_of_brick(model):
    walls = [wall for wall in model.file.by_type("IfcWall") if wall.Name == "exterior"]
    assert walls
    for wall in walls:
        body = [
            item
            for item in wall.Representation.Representations
            if item.RepresentationIdentifier == "Body"
        ][0]
        names = {
            style.Name
            for item in model.file.traverse(body)
            for styled in getattr(item, "StyledByItem", None) or ()
            for style in styled.Styles
        }
        assert names & {"Sheffield red brick", "Sheffield common brick"}


def test_front_door_is_on_the_street(model):
    if model.building_name in ("porch", "hanok"):
        pytest.skip("not on a street")
    doors = [
        wall.chain.graph[wall.chain.edges()[i][0]][1]["face"]
        for wall, i, opening, _, _ in placed(model)
        if opening["family"].startswith("house entrance")
        and not opening["family"].endswith("gate")
    ]
    assert [face.Get("stylename") for face in doors] == ["sheffield-street"]


def test_archway():
    model = examples.build("courtyard", "sheffield")
    assert [
        size["typename"]
        for _, _, opening, _, size in placed(model)
        if opening["family"] == "house entrance gate"
    ] == ["sheffield_archway_2700x2650"]


def test_open_walls_of_other_styles_have_no_gate():
    model = examples.build("courtyard", "default")
    assert all(o["family"] != "house entrance gate" for _, _, o, _, _ in placed(model))


@pytest.mark.parametrize("stylename", STYLES)
def test_library_has_every_type(stylename):
    style = Style({"share_dir": SHARE})
    data = style.get(stylename)
    for rule in data["openings"].values():
        ifc_class = {"door": "IfcDoorType", "window": "IfcWindowType"}[rule["type"]]
        for size in data["families"][rule["family"]]:
            if size["typename"].startswith("sheffield"):
                found = style.get_from_library(stylename, ifc_class, size["typename"])
                assert found and found[2], size["typename"]


def test_corner_of_an_almost_vertical_wall():
    """Coordinates with a rounding error, this corner was a metre away"""
    x = 7.3999999999999995
    trace = TraceClass(
        {
            "closed": True,
            "path": [[x, 4.0], [7.4, 7.0], [5.0, 7.0], [5.0, 0.0], [x, 0.0]],
        }
    )
    assert trace.corner_offset(1, -0.08) == pytest.approx([7.32, 6.92])
