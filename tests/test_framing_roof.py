"""Rafters and purlins of a pitched roof in the 'framing' style are held up"""

import os
import sys

import ifcopenshell
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.restraint import join_near_ends, member_line  # noqa: E402


@pytest.fixture(scope="module")
def hanok():
    """Hips, with a small gable above each"""
    return examples.build("hanok", "framing").file


def named(ifc_file, name):
    return [
        member
        for member in ifc_file.by_type("IfcStructuralCurveMember")
        if member.Name == "framing/" + name
    ]


def joints(member):
    """Points where a member is connected to something else"""
    result = []
    for relation in member.ConnectedBy:
        connection = relation.RelatedStructuralConnection
        item = connection.Representation.Representations[0].Items[0]
        if (
            item.is_a("IfcVertexPoint")
            and len(connection.ConnectsStructuralMembers) > 1
        ):
            result.append(np.array(item.VertexGeometry.Coordinates))
    return result


def test_rafters_are_joined_at_both_ends(hanok):
    rafters = [
        member
        for member in named(hanok, "joist")
        if abs(np.subtract(*member_line(member))[2]) > 0.1
    ]
    assert len(rafters) > 40
    for rafter in rafters:
        for end in member_line(rafter):
            assert any(np.allclose(end, point, atol=0.002) for point in joints(rafter))


def test_members_stop_at_the_wall(hanok):
    """These are drawn past the wall, but there is nothing out there to join them to"""
    for name in ("joist", "purlin"):
        for member in named(hanok, name):
            for x, y, _ in member_line(member):
                assert -0.001 < x < 10.801 and -0.001 < y < 6.401


def test_hips_and_small_gables_have_members(hanok):
    assert len(named(hanok, "hip rafter")) == 4
    assert len(named(hanok, "gable beam")) == 2


def test_no_purlin_along_the_top_of_a_wall(hanok):
    """The analyser refuses two members joined along a line"""
    for connection in hanok.by_type("IfcStructuralCurveConnection"):
        members = [
            relation.RelatingStructuralMember
            for relation in connection.ConnectsStructuralMembers
        ]
        curves = [item for item in members if item.is_a("IfcStructuralCurveMember")]
        assert len(curves) < 2, [item.Name for item in curves]


def add_member(ifc_file, start, end):
    vertices = [
        ifc_file.createIfcVertexPoint(ifc_file.createIfcCartesianPoint(point))
        for point in (start, end)
    ]
    representation = ifc_file.createIfcTopologyRepresentation(
        None, "Reference", "Edge", [ifc_file.createIfcEdge(*vertices)]
    )
    return ifc_file.createIfcStructuralCurveMember(
        ifcopenshell.guid.new(),
        Representation=ifc_file.createIfcProductDefinitionShape(
            None, None, [representation]
        ),
    )


def test_near_ends_are_joined():
    ifc_file = ifcopenshell.file(schema="IFC4")
    members = [
        add_member(ifc_file, (0.0, 2.95, 0.0), (0.0, 2.95, 2.0)),
        # 0.8mm away, across the edge of a cell, and one that is just too far
        add_member(ifc_file, (0.0, 2.9492, 2.0), (5.0, 2.9492, 2.0)),
        add_member(ifc_file, (-0.0001, 2.95, 2.0), (-5.0, 2.95, 2.0)),
        add_member(ifc_file, (0.0, 2.947, 2.0), (0.0, 0.0, 2.0)),
        # too short to have its ends moved together
        add_member(ifc_file, (9.0, 9.0, 0.0), (9.001, 9.0, 0.0)),
    ]
    join_near_ends(members)
    ends = [[point.tolist() for point in member_line(item)] for item in members]
    assert ends[0] == [[0.0, 2.95, 0.0], [0.0, 2.95, 2.0]]
    assert ends[1] == [[0.0, 2.95, 2.0], [5.0, 2.9492, 2.0]]
    assert ends[2] == [[0.0, 2.95, 2.0], [-5.0, 2.95, 2.0]]
    assert ends[3] == [[0.0, 2.947, 2.0], [0.0, 0.0, 2.0]]
    assert ends[4] == [[9.0, 9.0, 0.0], [9.001, 9.0, 0.0]]
