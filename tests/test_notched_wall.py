"""A porch that is lower than the wall it stands against, and narrower, leaves a notch in
the bottom of the wall"""

import math
import os

import pytest
from topologic_core import CellComplex, Face, Vertex

from molior import Molior

SHARE = os.path.join(os.path.dirname(__file__), "..", "share")


def outline(points, stylename="default", angle=0.0):
    c, s = math.cos(angle), math.sin(angle)
    face = Face.ByVertices(
        [
            Vertex.ByCoordinates(float(x * c - y * s), float(x * s + y * c), float(z))
            for x, y, z in points
        ]
    )
    face.Set("stylename", stylename)
    return face


def box(x0, y0, x1, y1, z0, z1, **kwargs):
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    outlines = [[(x, y, z) for x, y in corners] for z in (z0, z1)]
    for i in range(4):
        a, b = corners[i - 1], corners[i]
        outlines.append([(*a, z0), (*b, z0), (*b, z1), (*a, z1)])
    return [outline(points, **kwargs) for points in outlines]


def widget(x, y, z, usage, angle=0.0):
    c, s = math.cos(angle), math.sin(angle)
    vertex = Vertex.ByCoordinates(x * c - y * s, x * s + y * c, z)
    vertex.Set("usage", usage)
    return vertex


def house(x0, x1, angle=0.0):
    """A room 9.0 x 6.0 x 3.0 with a porch 2.5 high from x0 to x1"""
    faces = box(0, 0, 9, 6, 0, 3, angle=angle) + box(x0, -2, x1, 0, 0, 2.5, angle=angle)
    widgets = [
        widget(4, 3, 1, "living", angle),
        widget((x0 + x1) / 2, -1, 1, "outside", angle),
    ]
    molior_object = Molior.from_faces_and_widgets(
        faces=faces, widgets=widgets, share_dir=SHARE
    )
    molior_object.execute()
    return molior_object


def wall_area(molior_object):
    total = 0.0
    for wall in molior_object.walls:
        if wall.condition == "external":
            for index in range(len(wall.chain.edges())):
                total += wall.length_segment(index) * wall.height
    return total


def usages(cellcomplex):
    cells = []
    cellcomplex.Cells(None, cells)
    return sorted(cell.Usage() for cell in cells)


@pytest.mark.parametrize("angle", [0.0, 0.5])
@pytest.mark.parametrize("x0, x1", [(3, 6), (0, 3), (6, 9), (0, 9)])
def test_porch_against_a_wall(x0, x1, angle):
    molior_object = house(x0, x1, angle)
    assert usages(molior_object.cellcomplex) == ["living", "outside"]
    assert molior_object.file.by_type("IfcDoor")
    assert molior_object.file.by_type("IfcWindow")
    # no part of the outside of the room is without a wall
    assert wall_area(molior_object) == pytest.approx(30 * 3.0, abs=0.01)


def test_regenerated_from_ifc():
    molior_object = house(3, 6)
    building = molior_object.file.by_type("IfcBuilding")[0]
    cellcomplex = Molior.get_cellcomplex_from_ifc(building)
    assert usages(cellcomplex) == ["living", "outside"]
    before, after = [], []
    molior_object.cellcomplex.Faces(None, before)
    cellcomplex.Faces(None, after)
    assert len(before) == len(after)


def test_two_porches():
    faces = box(0, 0, 9, 6, 0, 3)
    faces += box(1, -2, 3, 0, 0, 2.5) + box(6, -2, 8, 0, 0, 2.2)
    cellcomplex = CellComplex.ByFacesDivided(faces)
    faces_ptr, front = [], []
    cellcomplex.Faces(None, faces_ptr)
    for face in faces_ptr:
        if face.IsVertical() and abs(face.Centroid().Y()) < 0.001:
            front.append(face)
            assert face.NotchEdges() == []
    # three to the ground, two behind porches, and two over them
    assert len(front) == 7


def test_porch_with_a_gable():
    """What is over a gabled porch has no level edge at the bottom"""
    front = [(3, -2, 0), (6, -2, 0), (6, -2, 2), (4.5, -2, 2.5), (3, -2, 2)]
    back = [(x, 0, z) for x, _, z in front]
    faces = box(0, 0, 9, 6, 0, 3) + [outline(front), outline(back)]
    for i in range(5):
        faces.append(outline([front[i - 1], front[i], back[i], back[i - 1]]))
    cellcomplex = CellComplex.ByFacesDivided(faces)
    cellcomplex.AllocateCells(
        [widget(4, 3, 1, "living"), widget(4.5, -1, 1, "outside")]
    )
    assert usages(cellcomplex) == ["living", "outside"]


def test_other_walls_are_not_divided():
    # the ends of this wall lean out
    points = [(0, 0, 0), (4, 0, 0), (5, 0, 3), (-1, 0, 3)]
    assert outline(points).NotchEdges() == []
    # a gable, and a step in the top of a wall
    points = [(0, 0, 0), (4, 0, 0), (4, 0, 3), (2, 0, 5), (0, 0, 3)]
    assert outline(points).NotchEdges() == []
    points = [(0, 0, 0), (4, 0, 0), (4, 0, 3), (2, 0, 3), (2, 0, 2), (0, 0, 2)]
    assert outline(points).NotchEdges() == []
