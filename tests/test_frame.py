"""Beams across a building from post to post, that carry the ridge and purlins"""

import os
import sys

import ifcopenshell.util.element
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.frame import RoofPlane, find_beams, roof_profile  # noqa: E402
from molior.geometry import point_on_segment  # noqa: E402
from shapely.geometry import box  # noqa: E402


def gable(x1, y1, rise):
    """Two sides of a roof with the ridge along x"""
    middle = y1 / 2
    planes = []
    for y, side in ((0.0, -1.0), (y1, 1.0)):
        normal = np.array([0.0, side * rise, middle])
        planes.append(
            RoofPlane(
                [[0, y, 3], [x1, y, 3], [x1, middle, 3 + rise], [0, middle, 3 + rise]],
                normal / np.linalg.norm(normal),
            )
        )
    return planes


def test_roof_plane():
    front, back = gable(8.0, 6.0, 4.0)
    assert front.height([1.0, 1.5]) == pytest.approx(5.0)
    assert back.height([1.0, 4.5]) == pytest.approx(5.0)
    # the slope is 5m long
    assert front.purlin_levels(1.8) == pytest.approx([3 + 4 / 3, 3 + 8 / 3])
    assert front.purlin_levels(2.5) == pytest.approx([5.0])
    assert front.purlin_levels(5.0) == []
    profile = roof_profile([2.0, 0.0], [2.0, 6.0], [front, back])
    assert max(end[2] for plane, *ends in profile for end in ends) == pytest.approx(7.0)


def beams(posts, rooms, planes):
    return sorted(
        sorted([start, end])
        for start, end in find_beams(posts, [box(*room) for room in rooms], planes)
    )


def test_beams_are_between_opposite_posts():
    planes = gable(8.0, 6.0, 2.0)
    corners = [(0.0, 0.0), (8.0, 0.0), (0.0, 6.0), (8.0, 6.0)]
    middle = [(4.0, 0.0), (4.0, 6.0)]
    # not along the walls at each end, or the ridge
    ends = [(0.0, 3.0), (8.0, 3.0)]
    room = [(0, 0, 8, 6)]
    assert beams(corners + ends + middle, room, planes) == [middle]
    # none without a post at the other side
    assert beams(corners + [(4.0, 0.0), (5.0, 6.0)], room, planes) == []
    # a wall across the way is no trouble, unless it has a post
    rooms = [(0, 0, 8, 2), (0, 2, 8, 6)]
    assert beams(corners + middle, rooms, planes) == [middle]
    assert beams(corners + middle + [(4.0, 2.0)], rooms, planes) == [
        [(4.0, 0.0), (4.0, 2.0)],
        [(4.0, 2.0), (4.0, 6.0)],
    ]
    # there is a beam on a wall already
    rooms = [(0, 0, 4, 6), (4, 0, 8, 6)]
    assert beams(corners + middle, rooms, planes) == []


def test_beams_do_not_cross():
    """A square roof with four equal sides, and posts opposite each other both ways"""
    planes = []
    for x, y in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        centre = np.array([3.0, 3.0])
        side = np.array([x, y], dtype=float)
        along = np.array([-y, x], dtype=float)
        normal = np.array([x, y, 1.0]) / np.sqrt(2)
        a, b = centre + 3 * (side - along), centre + 3 * (side + along)
        planes.append(RoofPlane([[*a, 3.0], [*b, 3.0], [*centre, 6.0]], normal))
    posts = [(3.0, 0.0), (3.0, 6.0), (0.0, 3.0), (6.0, 3.0)]
    assert len(beams(posts, [(0, 0, 6, 6)], planes)) == 1


@pytest.fixture(scope="module")
def model():
    return examples.build("porch", "jeonju")


def ends(member):
    edge = member.Representation.Representations[0].Items[0]
    return [
        list(vertex.VertexGeometry.Coordinates)
        for vertex in (edge.EdgeStart, edge.EdgeEnd)
    ]


def members(model, name):
    return [
        member
        for member in model.file.by_type("IfcStructuralCurveMember")
        if member.Name == "jeonju/" + name
    ]


def test_five_purlin_frame(model):
    frames = members(model, "main beam")
    assert sorted(ends(beam)[0][0] for beam in frames) == pytest.approx([2.5, 10.0])
    posts = [
        [round(value, 3) for value in max(ends(post), key=lambda end: end[2])]
        for post in members(model, "main beam post")
    ]
    assert sorted(posts) == [
        [x, y, z]
        for x in (2.5, 10.0)
        for y, z in ((1.5, 4.05), (3.0, 5.1), (4.5, 4.05))
    ]
    # each has something drawn for it
    assert len([e for e in model.file.by_type("IfcBeam") if e.Name == "main beam"]) == 2
    drawn = [e for e in model.file.by_type("IfcMember") if e.Name == "main beam post"]
    assert len(drawn) == 6
    for element in drawn:
        element_type = ifcopenshell.util.element.get_type(element)
        assert element_type.Name == "jeonju short post"
        storey = ifcopenshell.util.element.get_container(element)
        assert storey.is_a("IfcBuildingStorey")


def test_frame_is_connected(model):
    """Every end is joined to something else, and the short posts to a purlin or ridge"""

    def joined(member, point):
        names = set()
        for relation in member.ConnectedBy:
            connection = relation.RelatedStructuralConnection
            if not connection.is_a("IfcStructuralPointConnection"):
                continue
            vertex = connection.Representation.Representations[0].Items[0]
            if point_on_segment(vertex.VertexGeometry.Coordinates, point, point):
                names |= {
                    other.RelatingStructuralMember.Name
                    for other in connection.ConnectsStructuralMembers
                }
        return names - {member.Name}

    for beam in members(model, "main beam"):
        for end in ends(beam):
            assert {"jeonju/post", "jeonju/beam"} <= joined(beam, end)
    for post in members(model, "main beam post"):
        bottom, top = sorted(ends(post), key=lambda end: end[2])
        assert "jeonju/main beam" in joined(post, bottom)
        assert joined(post, top) & {"jeonju/purlin", "jeonju/ridge purlin"}
        # the axis can't be along the member
        assert post.Axis.DirectionRatios[2] == 0.0


def test_rafters_on_a_gable_are_whole(model):
    """These are on the edge of the roof, where part of one was lost to rounding"""
    rafters = members(model, "rafter")
    for x in (0.0, 12.0):
        on_gable = [
            ends(rafter) for rafter in rafters if abs(ends(rafter)[0][0] - x) < 0.01
        ]
        assert len(on_gable) == 2
        for rafter in on_gable:
            assert sorted(end[2] for end in rafter) == pytest.approx(
                [3.0, 5.1], abs=1e-4
            )
