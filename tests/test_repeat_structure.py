"""Columns placed by a Repeat with an offset, and beams extruded with an xshift,
have their structural members on the trace itself, as walls and slabs do, not
at the offset of the elements, so that the members joined to them meet them at
a point."""

import os
import shutil
import sys

from topologic_core import Face, Vertex

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from molior import Molior

TRACES = """---
column:
  class: Repeat
  ifc: IfcColumn
  family: column
  ceiling: 0.0
  condition: external
  offset: -0.2
  inset: 0.0
  spacing: 2.0
lintel:
  class: Extrusion
  ifc: IfcBeam
  typename: external beam
  condition: external
  xshift: 0.15
"""


def box(stylename):
    """A single room, 4m square and 3m high"""
    corners = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]]
    faces = []
    for z in (0.0, 3.0):
        faces.append([[*corner, z] for corner in corners])
    for index in range(4):
        a = corners[index]
        b = corners[(index + 1) % 4]
        faces.append([[*a, 0.0], [*b, 0.0], [*b, 3.0], [*a, 3.0]])
    result = []
    for vertices in faces:
        face = Face.ByVertices([Vertex.ByCoordinates(*vertex) for vertex in vertices])
        face.Set("stylename", stylename)
        result.append(face)
    return result


def build(tmp_path):
    share_dir = tmp_path / "share"
    shutil.copytree(os.path.join(ROOT, "share"), share_dir)
    (share_dir / "colonnade").mkdir()
    (share_dir / "colonnade" / "traces.yml").write_text(TRACES)
    molior_object = Molior.from_faces_and_widgets(
        faces=box("colonnade"), widgets=[], share_dir=str(share_dir)
    )
    molior_object.execute()
    return molior_object.file


def ends(member):
    edge = member.Representation.Representations[0].Items[0]
    return [
        tuple(round(coordinate, 3) for coordinate in vertex.VertexGeometry.Coordinates)
        for vertex in (edge.EdgeStart, edge.EdgeEnd)
    ]


def on_member(point, member):
    """Whether a point lies on a curve member, or on the face of a surface member"""
    if member.is_a("IfcStructuralCurveMember"):
        a, b = ends(member)
        ab = [b[i] - a[i] for i in range(3)]
        ap = [point[i] - a[i] for i in range(3)]
        cross = [
            ab[1] * ap[2] - ab[2] * ap[1],
            ab[2] * ap[0] - ab[0] * ap[2],
            ab[0] * ap[1] - ab[1] * ap[0],
        ]
        along = sum(ab[i] * ap[i] for i in range(3))
        return (
            max(abs(c) for c in cross) < 1e-3
            and -1e-3 <= along <= sum(c * c for c in ab) + 1e-3
        )
    bound = member.Representation.Representations[0].Items[0].Bounds[0].Bound
    corners = [
        oriented.EdgeElement.EdgeStart.VertexGeometry.Coordinates
        for oriented in bound.EdgeList
    ]
    lows = [min(c[i] for c in corners) - 1e-3 for i in range(3)]
    highs = [max(c[i] for c in corners) + 1e-3 for i in range(3)]
    return all(lows[i] <= point[i] <= highs[i] for i in range(3))


def members_of(ifc, ifc_class):
    return [
        member
        for member in ifc.by_type("IfcStructuralCurveMember")
        if any(
            related.is_a(ifc_class)
            for referenced_by in member.ReferencedBy
            for related in referenced_by.RelatedObjects
        )
    ]


def on_a_side(x, y):
    """On a side of the box, not off it"""
    return (x in (0.0, 4.0) or y in (0.0, 4.0)) and all(
        -1e-3 <= c <= 4.001 for c in (x, y)
    )


def test_beam_members_are_on_the_trace(tmp_path):
    ifc = build(tmp_path)
    beams = ifc.by_type("IfcBeam")
    assert beams
    members = members_of(ifc, "IfcBeam")
    assert len(members) == len(beams)
    for member in members:
        for x, y, z in ends(member):
            assert on_a_side(x, y), (x, y)
            assert z == 3.0


def test_column_members_are_on_the_trace(tmp_path):
    ifc = build(tmp_path)
    columns = ifc.by_type("IfcColumn")
    assert columns
    members = members_of(ifc, "IfcColumn")
    assert len(members) == len(columns)

    plan = set()
    for member in members:
        base, head = sorted(ends(member), key=lambda coors: coors[2])
        assert base[0:2] == head[0:2]
        x, y = base[0:2]
        assert on_a_side(x, y), (x, y)
        plan.add((x, y))
    # the corners stay corners
    assert {(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)} <= plan

    # every member joined to a column's connection reaches it
    for member in members:
        for rel in member.ConnectedBy:
            connection = rel.RelatedStructuralConnection
            if not connection.is_a("IfcStructuralPointConnection"):
                continue
            point = connection.Representation.Representations[0].Items[0]
            point = point.VertexGeometry.Coordinates
            for other in connection.ConnectsStructuralMembers:
                assert on_member(point, other.RelatingStructuralMember), (
                    other.RelatingStructuralMember.Name,
                    point,
                )


def test_items_are_in_the_models_shared_placement(tmp_path):
    ifc = build(tmp_path)
    (model,) = ifc.by_type("IfcStructuralAnalysisModel")
    assert model.SharedPlacement is not None
    items = [
        item
        for rel in model.IsGroupedBy
        for item in rel.RelatedObjects
        if item.is_a("IfcStructuralItem")
    ]
    assert items
    assert all(item.ObjectPlacement == model.SharedPlacement for item in items)
