"""The 'briartown' style and its sub-styles, and the rules that they depend on"""

import os
import sys

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.ifc import get_placement  # noqa: E402
from molior.style import Style  # noqa: E402

SHARE = os.path.join(ROOT, "share")
STYLES = ["briartown"] + ["briartown-" + name for name in examples.COTTAGES]
OVERHANG = {"berkeley": 0.4, "boomerang": 0.6, "grant": 0.3, "raleigh": 0.3}
PITCH = {"berkeley": 0.5, "boomerang": 0.75, "raleigh": 0.75}


@pytest.fixture(scope="module", params=list(examples.COTTAGES))
def model(request):
    result = examples.build(request.param, "briartown-" + request.param)
    result.cottage = request.param
    return result


def named(model, ifc_class, name):
    return [item for item in model.file.by_type(ifc_class) if item.Name == name]


def typename(element):
    return element.IsTypedBy[0].RelatingType.Name


def test_nothing_is_missing(model):
    assert examples.missing_types(model.file) == []
    assert model.warnings == []


def test_porch_has_a_door(model):
    kinds = [
        wall.get_family(opening["family"])["type"]
        for wall in model.walls
        for index, openings in enumerate(wall.openings)
        for opening in openings
        if wall.condition == "external"
        and wall.chain.graph[wall.chain.edges()[index][0]][1]["front_cell"] is not None
    ]
    assert "door" in kinds


def test_windows_are_those_of_the_cottage(model):
    windows = model.file.by_type("IfcWindow")
    assert windows
    assert all(typename(item).startswith(model.cottage + "_sash") for item in windows)


def test_siding_stops_at_openings(model):
    """The middle of a board is never in front of a window or door"""
    boards = named(model, "IfcCovering", "batten")
    boards += named(model, "IfcCovering", "lap board")
    assert boards
    middles = []
    for board in boards:
        matrix = get_placement(board.ObjectPlacement)
        depth = [
            item
            for item in model.file.traverse(board.Representation)
            if item.is_a("IfcExtrudedAreaSolid")
        ][0].Depth
        # drawn backwards from the end, see to_x_axis in Extrusion
        middles.append((matrix @ [0.0, 0.0, depth / 2, 1.0])[0:3])
    checked = 0
    for wall in model.walls:
        if wall.condition != "external":
            continue
        for index, openings in enumerate(wall.openings):
            start = np.array(wall.corner_coor(index))
            along = np.array(wall.direction_segment(index))
            normal = np.array(wall.normal_segment(index))
            for opening in openings:
                size = wall.get_family(opening["family"])["list"][opening["size"]]
                low = wall.elevation + opening["up"]
                checked += 1
                for x, y, z in middles:
                    offset = np.array([x, y]) - start
                    if abs(offset @ normal) > 0.2:
                        continue
                    across = offset @ along - opening["along"]
                    assert not (
                        0.0 < across < size["width"] and low < z < low + size["height"]
                    )
    assert checked


def test_eaves_trim_is_at_the_edge_of_the_roof(model):
    if model.cottage not in PITCH:
        pytest.skip("two pitches")
    top = {"berkeley": 3.1, "boomerang": 6.3, "raleigh": 6.0}[model.cottage]
    heights = {
        round(float(get_placement(item.ObjectPlacement)[2][3]), 3)
        for item in named(model, "IfcCovering", "eaves trim")
    }
    drop = (OVERHANG[model.cottage] - 0.019) * PITCH[model.cottage]
    assert any(height == pytest.approx(top - drop, abs=0.002) for height in heights)
    assert top not in heights


def test_brackets_are_in_pairs():
    for cottage, kind in (("boomerang", "brace"), ("grant", "arch")):
        model = examples.build(cottage, "briartown-" + cottage)
        counts = [
            len(named(model, "IfcMember", f"{kind} {side}"))
            for side in ("left", "right")
        ]
        # one bay in each of three sides
        assert counts == [3, 3]


def test_rafters_are_only_connected_to_what_they_stand_on(model):
    """A rafter was connected to every wall under the same eaves"""
    checked = 0
    for connection in model.file.by_type("IfcStructuralPointConnection"):
        vertex = connection.Representation.Representations[0].Items[0]
        point = np.array(vertex.VertexGeometry.Coordinates)
        for relation in connection.ConnectsStructuralMembers:
            member = relation.RelatingStructuralMember
            if not member.is_a("IfcStructuralSurfaceMember"):
                continue
            face = member.Representation.Representations[0].Items[0]
            corners = np.array(
                [
                    item.Coordinates
                    for item in model.file.traverse(face.Bounds[0])
                    if item.is_a("IfcCartesianPoint")
                ]
            )
            assert (point > corners.min(axis=0) - 0.02).all()
            assert (point < corners.max(axis=0) + 0.02).all()
            checked += 1
    assert checked


def test_members_are_exactly_on_their_connections(model):
    """A ridge that isn't at a whole millimetre had a beam up to 0.5mm below it"""
    checked = 0
    for member in model.file.by_type("IfcStructuralCurveMember"):
        edge = member.Representation.Representations[0].Items[0]
        start, end = [
            np.array(vertex.VertexGeometry.Coordinates)
            for vertex in (edge.EdgeStart, edge.EdgeEnd)
        ]
        if abs(start[2] - end[2]) > 0.001 or "ridge board" not in member.Name:
            continue
        for relation in member.ConnectedBy:
            connection = relation.RelatedStructuralConnection
            item = connection.Representation.Representations[0].Items[0]
            if item.is_a("IfcVertexPoint"):
                height = item.VertexGeometry.Coordinates[2]
                assert height == pytest.approx(start[2], abs=1e-6)
                checked += 1
    # there is no point in this test if every ridge is at a whole millimetre
    if model.cottage in ("boomerang", "raleigh"):
        assert checked
        assert abs(start_of_ridge(model) * 1000 % 1 - 0.5) < 0.01


def start_of_ridge(model):
    return max(
        member.Representation.Representations[0]
        .Items[0]
        .EdgeStart.VertexGeometry.Coordinates[2]
        for member in model.file.by_type("IfcStructuralCurveMember")
        if "ridge board" in member.Name
    )


@pytest.mark.parametrize("stylename", STYLES)
def test_library_has_every_type(stylename):
    style = Style({"share_dir": SHARE})
    data = style.get(stylename)
    for rule in data["openings"].values():
        if "gate" in rule["family"]:
            continue
        ifc_class = {"door": "IfcDoorType", "window": "IfcWindowType"}[rule["type"]]
        for size in data["families"][rule["family"]]:
            found = style.get_from_library(stylename, ifc_class, size["typename"])
            assert found[0] == "briartown", size["typename"]


def test_party_wall_is_shared():
    style = Style({"share_dir": SHARE})
    assert examples.Styles("briartown-grant", SHARE).blank == "briartown-blank"
    assert examples.Styles("plate", SHARE).blank == "blank"
    assert style.is_party_wall("briartown-blank")
