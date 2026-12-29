"""Eaves that go up towards the corners of a roof, and ridges towards the ends"""

import collections

import numpy as np
import pytest

from molior.eaves import (
    Lift,
    eaves_of_outline,
    join_eaves,
    ridge_sections,
    ridge_solid,
)
from molior.geometry import map_to_2d

# the front and the east end of a hipped roof
FRONT = [[0.0, 0.0, 3.0], [10.0, 0.0, 3.0], [7.0, 3.0, 5.0], [3.0, 3.0, 5.0]]
END = [[10.0, 0.0, 3.0], [10.0, 6.0, 3.0], [7.0, 3.0, 5.0]]
HIP = [True, None, None, None]


def lift_of(vertices, eaves, rise=0.2, curve=3.0):
    a, b, c = [np.array(vertex) for vertex in vertices[:3]]
    normal = np.cross(b - a, c - a)
    nodes, matrix, _ = map_to_2d(vertices, normal / np.linalg.norm(normal))
    return Lift(eaves, vertices, matrix, rise, curve), nodes, matrix


def height_on_plan(lift, x, y, vertices):
    """Lift of the point on the Face that is at x, y"""
    a, b, c = [np.array(vertex) for vertex in vertices[:3]]
    normal = np.cross(b - a, c - a)
    z = a[2] - ((x - a[0]) * normal[0] + (y - a[1]) * normal[1]) / normal[2]
    return lift.height((lift.inverse @ [x, y, z, 1.0])[0:2])


def assert_closed(vertices, faces):
    edges = collections.Counter(
        edge for face in faces for edge in zip(face, face[1:] + face[:1])
    )
    assert set(edges.values()) == {1}
    assert all((b, a) in edges for a, b in edges)
    # and the right way out
    volume = 0.0
    for face in faces:
        a, *rest = [np.array(vertices[index]) for index in face]
        for b, c in zip(rest, rest[1:]):
            volume += float(np.dot(a, np.cross(b, c))) / 6
    assert volume > 0.0
    return volume


def test_corners():
    (eave,) = eaves_of_outline(FRONT, HIP)
    assert eave.rises == [True, True]
    assert list(eave.outwards) == [0.0, -1.0]
    # either way round
    (eave,) = eaves_of_outline(FRONT[::-1], [None, None, True, None])
    assert eave.rises == [True, True]
    assert list(eave.outwards) == [0.0, -1.0]
    gable = [[0.0, 0.0, 3.0], [10.0, 0.0, 3.0], [10.0, 3.0, 5.0], [0.0, 3.0, 5.0]]
    # a verge at one end, and the building next door at the other
    (eave,) = eaves_of_outline(gable, [True, True, None, False])
    assert eave.rises == [False, True]
    # a valley at the end
    valley = [[0.0, 0.0, 3.0], [7.0, 0.0, 3.0], [10.0, 3.0, 5.0], [0.0, 3.0, 5.0]]
    (eave,) = eaves_of_outline(valley, [True, None, None, True])
    assert eave.rises == [True, False]


def test_eaves_in_a_line_are_one():
    left = [[0.0, 0.0, 3.0], [4.0, 0.0, 3.0], [4.0, 3.0, 5.0], [0.0, 3.0, 5.0]]
    right = [[4.0, 0.0, 3.0], [9.0, 0.0, 3.0], [9.0, 3.0, 5.0], [4.0, 3.0, 5.0]]
    eaves = eaves_of_outline(right, [True, True, None, None])
    eaves += eaves_of_outline(left, [True, None, None, True])
    (eave,) = join_eaves(eaves)
    assert eave.length == pytest.approx(9.0)
    assert eave.rises == [True, True]
    # an eave around a corner is another one
    eaves = eaves_of_outline(FRONT, HIP) + eaves_of_outline(END, [True, None, None])
    assert len(join_eaves(eaves)) == 2


def test_height():
    lift, _, _ = lift_of(FRONT, eaves_of_outline(FRONT, HIP))

    def height(x, y):
        return height_on_plan(lift, x, y, FRONT)

    # nothing moves inside the walls, or in the middle
    assert height(1.0, 0.5) == 0.0
    assert height(0.0, 0.0) == 0.0
    assert height(5.0, -1.0) == 0.0
    assert height(0.0, -1.0) == pytest.approx(0.2)
    assert height(0.0, -0.5) == pytest.approx(0.1)
    # more towards the corner, the same at each end
    heights = [height(x, -1.0) for x in (2.0, 1.0, 0.0, -1.0)]
    assert heights == sorted(heights) and heights[0] > 0.0
    assert height(10.5, -1.0) == pytest.approx(height(-0.5, -1.0))


def test_both_sides_of_a_hip_meet():
    eaves = eaves_of_outline(FRONT, HIP) + eaves_of_outline(END, [True, None, None])
    front, _, _ = lift_of(FRONT, eaves)
    end, _, _ = lift_of(END, eaves)
    for out in (0.3, 0.6, 1.0):
        height = height_on_plan(front, 10.0 + out, -out, FRONT)
        assert height > 0.0
        assert height_on_plan(end, 10.0 + out, -out, END) == pytest.approx(height)


def test_slab_is_closed():
    lift, nodes, _ = lift_of(FRONT, eaves_of_outline(FRONT, HIP))
    outline = [[-1.0, -1.2], [11.0, -1.2], *[node[0:2] for node in nodes[2:]]]
    area = 0.5 * abs(
        sum(
            a[0] * b[1] - b[0] * a[1]
            for a, b in zip(outline, outline[1:] + outline[:1])
        )
    )
    vertices, faces = lift.slab(outline, [0.0, 0.0, 0.2])
    assert assert_closed(vertices, faces) == pytest.approx(area * 0.2, rel=0.03)
    # no eaves, so there is nothing to curve
    assert lift.slab([node[0:2] for node in nodes], [0.0, 0.0, 0.2]) is None


def test_bends():
    lift, nodes, _ = lift_of(FRONT, eaves_of_outline(FRONT, HIP))
    # a rafter bends at the wall
    bends = lift.bends([1.0, -1.0], [1.0, 1.0])
    assert [distance for distance, _ in bends] == pytest.approx([0.0, 1.0, 2.0])
    assert np.linalg.norm(bends[0][1]) > 0.05
    assert np.linalg.norm(bends[1][1]) == pytest.approx(0.0)
    assert lift.bends([5.0, -1.0], [5.0, 1.0]) is None


def test_ridge():
    sections = ridge_sections(0.0, 10.0, [True, False], 0.3, 3.0)
    assert sections[0] == (0.0, pytest.approx(0.3))
    assert sections[-1] == (10.0, 0.0)
    extras = [extra for _, extra in sections]
    assert extras == sorted(extras, reverse=True)
    # a short one goes up from the middle
    sections = ridge_sections(0.0, 2.0, [True, True], 0.3, 3.0)
    assert min(sections, key=lambda section: section[1]) == (1.0, 0.0)


def test_ridge_solid():
    profile = [[-0.1, 0.0], [0.1, 0.0], [0.1, 0.4], [-0.1, 0.4]]
    sections = ridge_sections(0.0, 10.0, [True, False], 0.2, 3.0)
    for outline in (profile, profile[::-1]):
        # square at the start and mitred at the end
        ends = [lambda point: 0.0, lambda point: 10.0 + point[0]]
        vertices, faces = ridge_solid(outline, ends, sections)
        assert assert_closed(vertices, faces) > 10.0 * 0.2 * 0.4
        assert min(vertex[1] for vertex in vertices) == 0.0
        assert max(vertex[1] for vertex in vertices) == pytest.approx(0.6)
        assert max(vertex[2] for vertex in vertices) == pytest.approx(10.1)
