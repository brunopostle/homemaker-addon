"""Rafters that end at a hip or valley are carried by a member along it"""

import os
import sys

import ifcopenshell.geom
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.restraint import member_line  # noqa: E402


@pytest.fixture(scope="module", params=["berkeley", "grant"])
def model(request):
    result = examples.build(request.param, "briartown-" + request.param)
    result.cottage = request.param
    return result


def members(model, word):
    return [
        member
        for member in model.file.by_type("IfcStructuralCurveMember")
        if member.Name.endswith("/" + word)
    ]


def joined_at(member, point):
    """Names of what a member is connected to at a point"""
    names = set()
    for relation in member.ConnectedBy:
        connection = relation.RelatedStructuralConnection
        item = connection.Representation.Representations[0].Items[0]
        if not item.is_a("IfcVertexPoint"):
            continue
        if np.allclose(item.VertexGeometry.Coordinates, point, atol=0.002):
            names |= {
                other.RelatingStructuralMember.Name.split("/")[1]
                for other in connection.ConnectsStructuralMembers
                if other.RelatingStructuralMember != member
            }
    return names


def world_points(element):
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    shape = ifcopenshell.geom.create_shape(settings, element)
    return np.array(shape.geometry.verts).reshape(-1, 3)


def test_there_is_one_for_each_edge(model):
    hips, valleys = members(model, "hip rafter"), members(model, "valley rafter")
    assert (len(hips), len(valleys)) == {"berkeley": (4, 0), "grant": (0, 2)}[
        model.cottage
    ]
    # these are drawn too
    for member in hips + valleys:
        (relation,) = [
            item for item in member.ReferencedBy if item.is_a("IfcRelAssignsToProduct")
        ]
        assert relation.RelatedObjects[0].is_a("IfcMember")


def test_every_rafter_is_held_at_both_ends(model):
    rafters = members(model, "rafter")
    assert rafters
    for rafter in rafters:
        for point in member_line(rafter):
            assert joined_at(rafter, point), (rafter.Name, point)


def test_hip_stands_on_the_wall_and_meets_the_ridge(model):
    for member in members(model, "hip rafter") + members(model, "valley rafter"):
        bottom, top = sorted(member_line(member), key=lambda point: point[2])
        # a valley can start on a partition
        assert joined_at(member, bottom) & {"exterior", "interior"}
        assert joined_at(member, top) & {"ridge board"}


def test_shingles_have_no_structural_member(model):
    for name in ("hip shingles", "valley flashing"):
        assert members(model, name) == []


def test_hip_rafter_is_under_the_deck(model):
    """The top corners are below the roof on both sides, which starts 0.06 up"""
    for member in members(model, "hip rafter"):
        relation = [
            item for item in member.ReferencedBy if item.is_a("IfcRelAssignsToProduct")
        ][0]
        element = relation.RelatedObjects[0]
        # each roof falls away from the hip at 1 in 2, measured square to its eaves
        for x, y, z in world_points(element):
            outside = max(-x, x - 6.1, -y, y - 8.6)
            roof = 3.1 - 0.5 * outside + 0.06 * 1.25**0.5
            assert z < roof + 0.002
