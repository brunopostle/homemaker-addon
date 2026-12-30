"""Joists between two walls are held so that they can't spin about their own axes"""

import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest
from topologic_core import Face, Vertex

from molior import Molior
from molior.restraint import direction, member_line

SHARE = os.path.join(os.path.dirname(__file__), "..", "share")


def storey(z, stylename):
    corners = [(0, 0), (5, 0), (5, 4), (0, 4)]
    outlines = [[(x, y, level) for x, y in corners] for level in (z, z + 3)]
    for i in range(4):
        a, b = corners[i - 1], corners[i]
        outlines.append([(*a, z), (*b, z), (*b, z + 3), (*a, z + 3)])
    faces = []
    for points in outlines:
        face = Face.ByVertices(
            [Vertex.ByCoordinates(*map(float, point)) for point in points]
        )
        face.Set("stylename", stylename)
        faces.append(face)
    return faces


def build(stylename):
    widgets = []
    for z, usage in ((1.0, "living"), (4.0, "bedroom")):
        widget = Vertex.ByCoordinates(2.0, 2.0, z)
        widget.Set("usage", usage)
        widgets.append(widget)
    molior_object = Molior.from_faces_and_widgets(
        faces=storey(0, stylename) + storey(3, stylename),
        widgets=widgets,
        share_dir=SHARE,
    )
    molior_object.execute()
    return molior_object.file


@pytest.fixture(scope="module")
def house():
    return build("briartown")


def restraints(ifc_file):
    return [
        connection
        for connection in ifc_file.by_type("IfcStructuralPointConnection")
        if connection.AppliedCondition
        and connection.AppliedCondition.Name == "Twist restraint"
    ]


def test_joists_between_walls_are_held_once(house):
    held = {}
    for connection in restraints(house):
        for relation in connection.ConnectsStructuralMembers:
            member = relation.RelatingStructuralMember
            if member.is_a("IfcStructuralCurveMember"):
                held[member.id()] = held.get(member.id(), 0) + 1
    assert held
    assert set(held.values()) == {1}
    # joists of the ground floor cross a ground beam, which holds them
    for member in house.by_type("IfcStructuralCurveMember"):
        if "joist" in member.Name:
            assert (member.id() in held) == (member_line(member)[0][2] > 1.0)


def test_only_the_twist_is_held(house):
    for connection in restraints(house):
        condition = connection.AppliedCondition
        values = [
            getattr(condition, f"{kind}Stiffness{axis}").wrappedValue
            for kind in ("Translational", "Rotational")
            for axis in "XYZ"
        ]
        assert values == [False, False, False, True, False, False]
        axis = connection.ConditionCoordinateSystem.RefDirection.DirectionRatios
        member = [
            relation.RelatingStructuralMember
            for relation in connection.ConnectsStructuralMembers
            if relation.RelatingStructuralMember.is_a("IfcStructuralCurveMember")
        ][0]
        assert abs(np.dot(axis, direction(*member_line(member)))) == pytest.approx(1.0)


def test_joists_on_a_stud_are_already_held():
    ifc_file = build("framing")
    held = {connection.id() for connection in restraints(ifc_file)}
    seen = set()
    for joist in ifc_file.by_type("IfcStructuralCurveMember"):
        if "joist" not in joist.Name:
            continue
        connections = [item.RelatedStructuralConnection for item in joist.ConnectedBy]
        on_stud = any(
            "stud" in item.RelatingStructuralMember.Name
            for connection in connections
            for item in connection.ConnectsStructuralMembers
        )
        assert on_stud != any(connection.id() in held for connection in connections)
        seen.add(on_stud)
    assert seen == {True, False}


def test_reactions_balance_the_loads(house, tmp_path):
    pytest.importorskip("ifc_structural_mechanics")
    if not shutil.which("ccx"):
        pytest.skip("CalculiX is not installed")
    house.write(str(tmp_path / "house.ifc"))
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from ifc_structural_mechanics.cli import cli; cli()",
            "analyze",
            str(tmp_path / "house.ifc"),
            "--output",
            str(tmp_path / "output"),
            "--mesh-size",
            "0.5",
            "--no-report",
        ],
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    assert "Status: success" in result.stdout, output
    # reactions that don't balance, and a mechanism
    assert "W-RES-001" not in output
    assert "W-CHK-002" not in output
    results = json.loads((tmp_path / "output" / "results.json").read_text())
    assert results["global_reactions"]
