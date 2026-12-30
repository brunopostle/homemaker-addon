"""The 'jeonju' style, and what a timber frame needs: posts in bays with the openings
between them, eaves that oversail the walls, and floors of joists"""

from functools import lru_cache
import os
import sys

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import ifcopenshell.util.shape
import ifcopenshell.validate
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior import Molior  # noqa: E402
from molior.geometry import (  # noqa: E402
    bay_count,
    offset_edges,
    overlap_2d,
    point_on_segment,
)
from molior.ifc import get_placement  # noqa: E402
from molior.rooms import document_to_faces_and_widgets  # noqa: E402
from molior.style import Style  # noqa: E402

STYLES = ["jeonju", "jeonju-street", "jeonju-blank", "jeonju-lime"]
HALF_POST = 0.105


@lru_cache(maxsize=None)
def build(building, stylename="jeonju"):
    """These take a while, so tests that only look at a model share it"""
    return examples.build(building, stylename)


@pytest.fixture(scope="module", params=["hanok", "courtyard", "gallery"])
def model(request):
    return build(request.param)


def position(element):
    return [float(row[3]) for row in get_placement(element.ObjectPlacement)[:3]]


def named(model, ifc_class, *names):
    return [item for item in model.file.by_type(ifc_class) if item.Name in names]


def bounds(elements):
    """Lowest and highest x, y and z"""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    points = []
    for element in elements:
        shape = ifcopenshell.geom.create_shape(settings, element)
        points.extend(ifcopenshell.util.shape.get_vertices(shape.geometry).tolist())
    return [min(axis) for axis in zip(*points)], [max(axis) for axis in zip(*points)]


def test_nothing_is_missing(model):
    assert examples.missing_types(model.file) == []
    assert model.warnings == []


def test_valid(model):
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model.file, logger)
    assert [statement["message"] for statement in logger.statements] == []


def test_one_post_in_each_place(model):
    places = [
        tuple(round(value, 2) for value in position(post))
        for post in model.file.by_type("IfcColumn")
    ]
    assert len(places) > 10
    assert len(places) == len(set(places))


def test_every_post_on_the_ground_has_a_stone(model):
    def places(ifc_class, *without):
        items = [
            tuple(round(value, 2) for value in position(item)[:2])
            for item in model.file.by_type(ifc_class)
            if position(item)[2] < 0.1 and item.Name not in without
        ]
        assert len(items) == len(set(items))
        return set(items)

    # a yard wall has stones and no posts
    assert places("IfcFooting", "yard wall stone") <= places("IfcColumn")
    assert places("IfcColumn") <= places("IfcFooting")


def test_openings_are_clear_of_posts(model):
    posts = [position(post) for post in model.file.by_type("IfcColumn")]
    checked = 0
    for wall in model.walls:
        for index, openings in enumerate(wall.openings):
            origin = wall.corner_coor(index)
            direction = wall.direction_segment(index)
            for opening in openings:
                size = wall.get_family(opening["family"])["list"][opening["size"]]
                for x, y, z in posts:
                    if abs(z - wall.elevation) > 0.01:
                        continue
                    dx, dy = x - origin[0], y - origin[1]
                    if abs(dx * direction[1] - dy * direction[0]) > 0.01:
                        continue
                    along = dx * direction[0] + dy * direction[1]
                    checked += 1
                    assert (
                        along + HALF_POST <= opening["along"] + 1e-6
                        or along - HALF_POST >= opening["along"] + size["width"] - 1e-6
                    ), (wall.style, opening, along)
    assert checked


def test_walls_are_not_structure(model):
    """X-1, the frame carries the building and the walls are infill"""
    assert not any(
        "exterior" in item.Name or "interior" in item.Name
        for item in model.file.by_type("IfcStructuralSurfaceMember")
    )
    names = {item.Name for item in model.file.by_type("IfcStructuralCurveMember")}
    assert {"jeonju/post", "jeonju/beam", "jeonju/rafter", "jeonju/joist"} <= names


def test_members_reach_their_connections(model):
    """beams end to end in one wall are each connected to what is on them, and not to
    a rafter on the next one, the analyser refuses this"""

    def ends(member):
        edge = member.Representation.Representations[0].Items[0]
        return [
            vertex.VertexGeometry.Coordinates
            for vertex in (edge.EdgeStart, edge.EdgeEnd)
        ]

    beams_with_rafters = set()
    for relation in model.file.by_type("IfcRelConnectsStructuralMember"):
        member = relation.RelatingStructuralMember
        connection = relation.RelatedStructuralConnection
        if not member.is_a("IfcStructuralCurveMember"):
            continue
        # a joist that stops at the face of a beam
        if relation.is_a("IfcRelConnectsWithEccentricity"):
            continue
        start, end = ends(member)
        if connection.is_a("IfcStructuralPointConnection"):
            vertex = connection.Representation.Representations[0].Items[0]
            point = vertex.VertexGeometry.Coordinates
            assert point_on_segment(point, start, end, tolerance=0.02), member.Name
            is_level = abs(start[2] - end[2]) < 0.001
            if is_level and connection.Name == "Column base connection":
                beams_with_rafters.add(member)
        else:
            assert overlap_2d(start, end, *ends(connection)) > 0.01, member.Name
    assert beams_with_rafters


def test_overlap_2d():
    edge = [2.0, 1.0, 3.0], [6.0, 1.0, 3.0]
    assert overlap_2d([0.0, 1.0], [10.0, 1.0], *edge) == pytest.approx(4.0)
    # either way round, and part of the edge
    assert overlap_2d([5.0, 1.0], [0.0, 1.0], *edge) == pytest.approx(3.0)
    # end to end, and further along
    assert overlap_2d([6.0, 1.0], [9.0, 1.0], *edge) == pytest.approx(0.0)
    assert overlap_2d([8.0, 1.0], [9.0, 1.0], *edge) < 0.0


def test_eaves_are_deep_enough():
    """CR-2, at least 0.9m on every side, with the rafters under them"""
    model = build("hanok")
    for name in ("pitched-roof", "rafter"):
        ifc_class = "IfcRoof" if name == "pitched-roof" else "IfcMember"
        low, high = bounds(named(model, ifc_class, name))
        assert low[0] <= -0.9 and low[1] <= -0.9
        assert high[0] >= 10.8 + 0.9 and high[1] >= 6.4 + 0.9
    # nothing sticks out of the top
    posts = bounds(model.file.by_type("IfcColumn"))[1][2]
    assert posts < bounds(named(model, "IfcCovering", "ridge tiles"))[1][2]
    # there is no room for a post at the corners of the small gables
    assert not [
        post
        for post in model.file.by_type("IfcColumn")
        if position(post)[2] > 3.0 and abs(position(post)[1] - 3.2) > 1.0
    ]


def heights(element, where):
    """Lowest and highest points of an element in part of the plan"""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    shape = ifcopenshell.geom.create_shape(settings, element)
    vertices = ifcopenshell.util.shape.get_vertices(shape.geometry).tolist()
    result = [z for x, y, z in vertices if where(x, y)]
    return min(result), max(result)


def test_eaves_go_up_at_the_corners():
    model = build("hanok")
    roofs = named(model, "IfcRoof", "pitched-roof")
    ends = []
    for roof in roofs:
        low, high = bounds([roof])
        # the corner at the front on the left, where two sides of the roof meet
        if low[0] < -0.9 and low[1] < -0.9:
            ends.append(heights(roof, lambda x, y: x < -0.95 and y < -0.95))
    assert len(ends) == 2
    assert ends[0] == pytest.approx(ends[1], abs=0.001)
    (front,) = [roof for roof in roofs if bounds([roof])[1][1] < 3.5]
    # the lowest part of the eaves is in the middle
    middle = heights(front, lambda x, y: 4.0 < x < 7.0 and y < -0.95)
    assert ends[0][0] - middle[0] > 0.3
    # rafters stay under the tiles
    rafters = [
        rafter
        for rafter in named(model, "IfcMember", "rafter")
        if bounds([rafter])[0][1] < -0.9
    ]
    tips = [heights(rafter, lambda x, y: y < -0.9)[0] for rafter in rafters]
    assert max(tips) - min(tips) > 0.2


def test_ridge_goes_up_at_gables():
    (tiles,) = named(build("hanok"), "IfcCovering", "ridge tiles")
    middle = heights(tiles, lambda x, y: 4.0 < x < 7.0)
    end = heights(tiles, lambda x, y: x < 1.0)
    assert end[1] - middle[1] == pytest.approx(0.2, abs=0.01)
    assert end[0] == pytest.approx(middle[0], abs=0.001)
    # but not at a party wall
    for tiles in named(build("courtyard"), "IfcCovering", "ridge tiles"):
        assert (
            tiles.Representation.Representations[0]
            .Items[0]
            .is_a("IfcExtrudedAreaSolid")
        )


def test_roof_stops_at_a_party_wall():
    model = build("courtyard")
    roof = named(model, "IfcRoof", "pitched-roof")
    roof += named(model, "IfcCovering", "ridge tiles", "cover tile")
    low, high = bounds(roof)
    assert low[0] > -0.1 and high[0] < 11.5
    # but the eaves are over the street
    assert low[1] <= -0.9
    # one gate, in a wall lower than the storey
    assert [
        opening["family"]
        for wall in model.walls
        if wall.condition == "open"
        for openings in wall.openings
        for opening in openings
    ] == ["house entrance gate"]
    walls = named(model, "IfcWall", "yard wall")
    assert walls and bounds(walls)[1][2] < 2.1


def test_floors():
    """I1 and I2, heated floors on the ground and boards on joists upstairs"""
    model = build("gallery")

    def levels(ifc_class, typename):
        return {
            round(bounds([item])[1][2])
            for item in model.file.by_type(ifc_class)
            if getattr(ifcopenshell.util.element.get_type(item), "Name", "") == typename
        }

    assert levels("IfcSlab", "jeonju ondol") == {0}
    assert levels("IfcSlab", "jeonju tiled floor") == {0}
    # the gallery has boards on the ground too, and the joists of a flat roof are at 6
    assert levels("IfcSlab", "jeonju boards") == {0, 3}
    assert levels("IfcMember", "jeonju joist") == {0, 3, 6}


def test_gables():
    def gables(stylename):
        model = build("porch", stylename)
        return {
            ifcopenshell.util.element.get_type(wall).Name
            for wall in model.file.by_type("IfcWall")
            if position(wall)[2] > 2.9
        }

    assert "jeonju brick gable" in gables("jeonju")
    lime = gables("jeonju-lime")
    assert "jeonju lime gable" in lime and "jeonju brick gable" not in lime


@pytest.mark.parametrize("stylename", STYLES)
def test_library_has_every_type(stylename):
    style = Style({"share_dir": os.path.join(ROOT, "share")})
    data = style.get(stylename)
    for rule in data["openings"].values():
        ifc_class = {"door": "IfcDoorType", "window": "IfcWindowType"}[rule["type"]]
        for size in data["families"][rule["family"]]:
            found = style.get_from_library(stylename, ifc_class, size["typename"])
            assert found and found[2], size["typename"]
    for rule in data["traces"].values():
        if rule.get("class") != "Repeat":
            continue
        for size in data["families"][rule["family"]]:
            found = style.get_from_library(
                stylename, rule["ifc"] + "Type", size["typename"]
            )
            assert found and found[2], size["typename"]


def test_short_wall():
    """There is no room for a row of brackets between the insets at each end"""
    rooms = [
        examples.room(0, 0, 0.5, 4, 0, "toilet", "jeonju", 2.7),
        examples.room(0.5, 0, 4, 4, 0, "living", "jeonju-lime", 2.7),
    ]
    roof = examples.gable_roof(0, 0, 0.5, 4, 2.7, "jeonju")
    roof += examples.gable_roof(0.5, 0, 4, 4, 2.7, "jeonju-lime")
    faces, widgets = document_to_faces_and_widgets({"rooms": rooms, "faces": roof})
    model = Molior.from_faces_and_widgets(
        faces=faces,
        widgets=widgets,
        name="narrow",
        share_dir=os.path.join(ROOT, "share"),
    )
    model.execute()
    assert model.file.by_type("IfcColumn")


def test_bay_count():
    assert [bay_count(length, 2.6) for length in (0.5, 3.8, 4.0, 6.4, 6.6)] == [
        1,
        1,
        2,
        2,
        3,
    ]
    assert bay_count(5.0, 0.0) == 1


def test_offset_edges():
    square = [[0.0, 0.0], [4.0, 0.0], [4.0, 2.0], [0.0, 2.0]]
    # out at the bottom and on the right
    expected = [[0.0, -1.0], [4.5, -1.0], [4.5, 2.0], [0.0, 2.0]]
    result = offset_edges(square, [1.0, 0.5, 0.0, 0.0])
    assert [pytest.approx(point) for point in expected] == result
    # the other way round
    result = offset_edges(square[::-1], [0.0, 0.5, 1.0, 0.0])
    assert [pytest.approx(point) for point in expected[::-1]] == result
    # half of an edge moves
    split = [[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [4.0, 2.0], [0.0, 2.0]]
    result = offset_edges(split, [1.0, 0.0, 0.0, 0.0, 0.0])
    assert [2.0, -1.0] in result and [2.0, 0.0] in result


@pytest.mark.parametrize("building", ["hanok", "berkeley", "grant"])
def test_rafters_are_held_at_a_hip_or_valley(building):
    """A roof with hips and small gables, one with four hips, and one with valleys"""
    model = build(building)
    assert examples.missing_types(model.file) == []
    count = {"hanok": (4, 0), "berkeley": (4, 0), "grant": (0, 2)}[building]
    drawn = [
        len(named(model, "IfcMember", name)) for name in ("hip rafter", "valley rafter")
    ]
    assert tuple(drawn) == count
    beams = named(model, "IfcBeam", "gable beam")
    assert len(beams) == (2 if building == "hanok" else 0)

    checked = 0
    for rafter in model.file.by_type("IfcStructuralCurveMember"):
        if not rafter.Name.endswith("/rafter"):
            continue
        edge = rafter.Representation.Representations[0].Items[0]
        ends = [
            vertex.VertexGeometry.Coordinates
            for vertex in (edge.EdgeStart, edge.EdgeEnd)
        ]
        top = max(ends, key=lambda point: point[2])
        joints = [
            relation.RelatedStructuralConnection
            for relation in rafter.ConnectedBy
            if relation.RelatedStructuralConnection.is_a("IfcStructuralPointConnection")
        ]
        at_top = [
            joint
            for joint in joints
            if joint.Representation.Representations[0]
            .Items[0]
            .VertexGeometry.Coordinates
            == pytest.approx(top, abs=0.002)
        ]
        assert any(len(joint.ConnectsStructuralMembers) > 1 for joint in at_top), top
        checked += 1
    assert checked


def test_rafters_that_meet_on_a_hip_have_the_same_end():
    """These were a micron apart, and an analysis had a member with no length"""
    points = []
    for member in build("hanok").file.by_type("IfcStructuralCurveMember"):
        edge = member.Representation.Representations[0].Items[0]
        points += [
            vertex.VertexGeometry.Coordinates
            for vertex in (edge.EdgeStart, edge.EdgeEnd)
        ]
    points = sorted({tuple(point) for point in points if point[2] > 2.71})
    for i, point in enumerate(points):
        for other in points[i + 1 :]:
            if other[0] - point[0] > 0.0001:
                break
            gap = max(abs(a - b) for a, b in zip(point, other))
            assert gap < 1e-9 or gap > 0.0001


def test_hip_rafters_follow_the_eaves_up():
    model = build("hanok")
    (front,) = [
        item
        for item in named(model, "IfcRoof", "pitched-roof")
        if bounds([item])[1][1] < 3.5
    ]
    corner = [
        item
        for item in named(model, "IfcMember", "hip rafter")
        if bounds([item])[0][0] < 0.0 and bounds([item])[0][1] < 0.0
    ]
    assert len(corner) == 1

    def outside(x, y):
        return x < -0.6 and y < -0.6

    # it goes nearly as far as the tiles, is under them, and isn't hanging below
    assert bounds(corner)[0][1] < -0.8
    timber, roof = heights(corner[0], outside), heights(front, outside)
    assert timber[1] < roof[1] - 0.15
    assert timber[1] > roof[0] - 0.15


def test_yard_walls_stand_on_stones():
    """There are no posts in these, and there was nothing under the corner of a yard"""
    model = build("courtyard")
    stones = [position(item)[:2] for item in model.file.by_type("IfcFooting")]
    # one at each corner and no more than a bay apart, and none in the same place twice
    for x, y in ((11.4, 14.0), (11.4, 5.0), (4.5, 14.0)):
        found = [item for item in stones if item == pytest.approx([x, y], abs=0.01)]
        assert len(found) == 1
    along = sorted(y for x, y in stones if abs(x - 11.4) < 0.01)
    assert max(b - a for a, b in zip(along, along[1:])) < 3.1

    beams = [
        member
        for member in model.file.by_type("IfcStructuralCurveMember")
        if member.Name.endswith("ground beam")
    ]
    for beam in beams:
        edge = beam.Representation.Representations[0].Items[0]
        for vertex in (edge.EdgeStart, edge.EdgeEnd):
            point = vertex.VertexGeometry.Coordinates
            assert [
                stone for stone in stones if stone == pytest.approx(point[:2], abs=0.01)
            ]
