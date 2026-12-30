"""Tests for the structural members of the lines of a Grillage."""

import collections
import json
import os
import shutil
import subprocess
import sys

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# a timber frame room with a gabled roof, and one with a flat roof
DOCUMENT = {
    "rooms": [
        {
            "vertices": [[0, 0], [5, 0], [5, 4], [0, 4]],
            "elevation": 0.0,
            "height": 3.0,
            "stylename": "framing",
            "usage": "living",
        },
        {
            "vertices": [[5, 0], [8, 0], [8, 4], [5, 4]],
            "elevation": 0.0,
            "height": 3.0,
            "stylename": "framing",
            "usage": "kitchen",
        },
    ],
    "faces": [
        {"vertices": [[0, 0, 3], [5, 0, 3], [5, 2, 4.5], [0, 2, 4.5]]},
        {"vertices": [[5, 4, 3], [0, 4, 3], [0, 2, 4.5], [5, 2, 4.5]]},
        {"vertices": [[5, 0, 3], [5, 4, 3], [5, 2, 4.5]]},
        {"vertices": [[0, 4, 3], [0, 0, 3], [0, 2, 4.5]]},
    ],
}
for face in DOCUMENT["faces"]:
    face["stylename"] = "framing"


@pytest.fixture(scope="module")
def framing(tmp_path_factory):
    path = tmp_path_factory.mktemp("framing")
    (path / "framing.json").write_text(json.dumps(DOCUMENT))
    subprocess.run(
        [
            sys.executable,
            os.path.join(ROOT, "rooms2ifc.py"),
            path / "framing.json",
            path / "framing.ifc",
        ],
        check=True,
        capture_output=True,
    )
    return path / "framing.ifc"


@pytest.fixture(scope="module")
def ifc(framing):
    return ifcopenshell.open(framing)


def ends(member):
    edge = member.Representation.Representations[0].Items[0]
    return [
        np.array(vertex.VertexGeometry.Coordinates)
        for vertex in (edge.EdgeStart, edge.EdgeEnd)
    ]


def element(member):
    (rel,) = member.ReferencedBy
    (element,) = rel.RelatedObjects
    return element


def test_grillage_lines_have_curve_members(ifc):
    members = collections.Counter(
        member.Name for member in ifc.by_type("IfcStructuralCurveMember")
    )
    for name in ("stud-external", "joist", "purlin", "nogging-flat-roof"):
        assert members["framing/" + name], name
    # every structural line is drawn as a member, or as pieces either side of
    # an opening, which don't overlap
    for item in ifc.by_type("IfcMember"):
        members = [
            rel.RelatingProduct
            for rel in item.HasAssignments
            if rel.is_a("IfcRelAssignsToProduct")
        ]
        assert members
        heights = sorted(
            sorted(point[2] for point in ends(member)) for member in members
        )
        for below, above in zip(heights[:-1], heights[1:]):
            assert below[1] < above[0] + 1e-6


def test_curve_members_have_the_section_of_their_type(ifc):
    for member in ifc.by_type("IfcStructuralCurveMember"):
        material_profile = ifcopenshell.util.element.get_material(member)
        material_profile = material_profile.MaterialProfiles[0]
        if member.Name == "framing/stud-external":
            assert material_profile.Profile.ProfileName == "CLS 2x6"
            assert material_profile.Material.Name == "C24 Wood"
        if member.Name == "framing/purlin":
            assert material_profile.Profile.is_a("IfcIShapeProfileDef")
            assert material_profile.Material.Name == "Hot Rolled Steel"


def test_curve_members_are_where_their_elements_are(ifc):
    """Members of a grillage within a grillage are moved twice, as their elements are"""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    checked = collections.Counter()
    for member in ifc.by_type("IfcStructuralCurveMember"):
        if not member.ReferencedBy:
            # heads and sills of openings
            continue
        shape = ifcopenshell.geom.create_shape(settings, element(member))
        vertices = np.array(shape.geometry.verts).reshape(-1, 3)
        low, high = vertices.min(axis=0) - 0.15, vertices.max(axis=0) + 0.15
        start, end = ends(member)
        for point in (start, end, (start + end) / 2):
            assert (point >= low).all() and (point <= high).all(), member.Name
        checked[member.Name] += 1
    assert checked["framing/nogging-flat-roof"]


def test_axis_is_across_the_face(ifc):
    for member in ifc.by_type("IfcStructuralCurveMember"):
        start, end = ends(member)
        axis = np.array(member.Axis.DirectionRatios)
        assert abs(np.dot(axis, end - start)) < 1e-6
        if member.Name == "framing/stud-external":
            # studs are in walls, so the face normal is horizontal
            assert abs(axis[2]) < 1e-6


def test_no_structural_surfaces_for_grillages_or_their_infill(ifc):
    names = {member.Name for member in ifc.by_type("IfcStructuralSurfaceMember")}
    assert not [name for name in names if "studs" in name or "joists" in name]
    assert "framing/batten-insulation" not in names


def test_one_structural_surface_per_face(ifc):
    faces = collections.Counter(
        ifcopenshell.util.element.get_psets(member)["EPset_Topology"]["FaceIndex"]
        for member in ifc.by_type("IfcStructuralSurfaceMember")
    )
    assert faces
    assert max(faces.values()) == 1


def test_surfaces_only_for_load_bearing_types(ifc):
    """'exterior-empty' walls only hold windows, the sheathing braces the studs"""
    names = collections.Counter(
        member.Name for member in ifc.by_type("IfcStructuralSurfaceMember")
    )
    assert "framing/exterior-empty" not in names
    assert names["framing/ply-sheathing"]
    for member in ifc.by_type("IfcStructuralSurfaceMember"):
        material = ifcopenshell.util.element.get_material(member)
        if member.Name == "framing/ply-sheathing":
            assert (material.Name, round(member.Thickness, 3)) == ("Plywood", 0.025)
            # plywood is much less stiff in shear than E / 2(1 + nu)
            values = ifcopenshell.util.element.get_psets(material)[
                "Pset_MaterialMechanical"
            ]
            assert values["ShearModulus"] == 5e8
        if member.Name == "framing/living-floor":
            # the Concrete layer of the inherited 'living-floor' slab
            assert (material.Name, round(member.Thickness, 3)) == ("Concrete", 0.18)


def test_sheathing_has_holes_for_openings(ifc):
    """sheathing on 'exterior-empty' walls is cut by their windows and doors"""
    holes = collections.Counter()
    for member in ifc.by_type("IfcStructuralSurfaceMember"):
        face = member.Representation.Representations[0].Items[0]
        holes[member.Name] += len(face.Bounds) - 1
    assert holes["framing/ply-sheathing"]
    assert sum(holes.values()) == len(ifc.by_type("IfcWindow")) + len(
        ifc.by_type("IfcDoor")
    )


def test_studs_stop_at_openings(ifc):
    """studs are cut by windows, a head and sill carry them across"""
    openings = []
    for item in ifc.by_type("IfcWindow") + ifc.by_type("IfcDoor"):
        shape = ifcopenshell.geom.create_shape(settings(), item)
        vertices = np.array(shape.geometry.verts).reshape(-1, 3)
        openings.append((vertices.min(axis=0), vertices.max(axis=0)))
    assert openings
    studs = [
        member
        for member in ifc.by_type("IfcStructuralCurveMember")
        if member.Name == "framing/stud-external"
    ]
    for member in studs:
        start, end = ends(member)
        for low, high in openings:
            middle = (start + end) / 2
            # no stud runs through the middle of an opening
            if (middle[0:2] >= low[0:2] - 0.01).all() and (
                middle[0:2] <= high[0:2] + 0.01
            ).all():
                assert (
                    not min(start[2], end[2])
                    < (low[2] + high[2]) / 2
                    < max(start[2], end[2])
                )
    heads = [member for member in studs if not member.ReferencedBy]
    # a head and a sill for each window, this house has only an inside door
    assert len(heads) == 2 * len(ifc.by_type("IfcWindow"))
    stud_ends = [
        point for member in studs if member.ReferencedBy for point in ends(member)
    ]
    for head in heads:
        start, end = ends(head)
        assert abs(start[2] - end[2]) < 1e-6
        # cut studs end on it, and its ends are on studs that carry on past it
        assert any(
            np.linalg.norm(np.cross(end - start, point - start)) < 1e-6
            and np.dot(point - start, end - start) > 0.0
            for point in stud_ends
        )


def settings():
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    return settings


def test_opening_edges_of_a_door():
    """a door at the foot of the face has a head but no sill"""
    from shapely.geometry import LineString, Polygon
    from molior.grillage import cut_line, opening_edges

    holes = [Polygon([(1.0, 0.0), (1.8, 0.0), (1.8, 2.1), (1.0, 2.1)])]
    pieces = []
    for x in (0.45, 0.9, 1.35, 2.25):
        pieces.extend(cut_line(LineString([(x, 0.0), (x, 3.0)]), holes))
    assert len(pieces) == 4
    assert opening_edges(holes, pieces) == [[[2.25, 2.1], [0.9, 2.1]]]
    # a window narrower than the spacing of the studs cuts none
    assert (
        opening_edges([Polygon([(1.4, 1), (1.7, 1), (1.7, 2), (1.4, 2)])], pieces) == []
    )


def test_imposed_load_on_joists(ifc):
    """roofs without access, 0.6 kN/m² on plan, and snow, both reduced for a
    36.9° pitch, are carried by the joists, the purlins are loaded by the
    joists crossing them"""
    total = collections.Counter()
    for action in ifc.by_type("IfcStructuralCurveAction"):
        (rel,) = action.AssignedToStructuralItem
        member = rel.RelatingElement
        (group,) = [rel.RelatingGroup for rel in action.HasAssignments]
        assert action.Name == group.Name
        load = action.AppliedLoad
        assert load.is_a("IfcStructuralLoadLinearForce")
        assert not load.LinearForceX and not load.LinearForceY
        # finishes, see test_finishes.py
        if group.Name == "Dead load":
            continue
        start, end = ends(member)
        length = np.linalg.norm(end - start)
        total[(member.Name, group.Name)] -= load.LinearForceZ * length
    assert set(total) == {
        ("framing/joist", "Roof imposed load"),
        ("framing/joist", "Snow load"),
    }
    pitched = (60.0 - np.degrees(np.arctan(1.5 / 2.0))) / 30.0
    assert total[("framing/joist", "Roof imposed load")] == pytest.approx(
        0.6 * (5 * 4 * pitched + 3 * 4)
    )
    # zone 3 at 75 m, the default Site
    snow = 0.8 * (0.15 + 0.35 - 25.0 / 525.0)
    assert total[("framing/joist", "Snow load")] == pytest.approx(
        snow * (5 * 4 * pitched + 3 * 4)
    )


def test_joists_are_connected_to_the_walls_they_bear_on(ifc):
    """joists of the flat roof stop short of the walls at each end, the walls they
    are parallel to don't carry them"""
    gaps = {"IfcRelConnectsStructuralMember": 0, "IfcRelConnectsWithEccentricity": 0}
    for joist in ifc.by_type("IfcStructuralCurveMember"):
        if joist.Name != "framing/joist" or abs(ends(joist)[0][2] - 3.0) > 0.001:
            continue
        start, end = ends(joist)
        if abs(start[2] - end[2]) > 0.001:
            continue
        joints = {}
        for relation in joist.ConnectedBy:
            connection = relation.RelatedStructuralConnection
            vertex = connection.Representation.Representations[0].Items[0]
            point = np.array(vertex.VertexGeometry.Coordinates)
            joints[round(point[1], 3)] = relation
            assert point[0] == pytest.approx(start[0], abs=0.001)
            assert point[2] == pytest.approx(3.0)
            # the stated offset goes from the connection to the end of the joist
            nearest = min((start, end), key=lambda end: np.linalg.norm(end - point))
            constraint = relation.ConnectionConstraint
            direction = (end - start) / np.linalg.norm(end - start)
            along = constraint.PointOnRelatingElement.VertexGeometry.Coordinates[0]
            assert start + along * direction == pytest.approx(nearest)
            offset = point + constraint.EccentricityInX * direction
            assert offset == pytest.approx(nearest)
            assert constraint.EccentricityInY == pytest.approx(0.0)
            assert constraint.EccentricityInZ == pytest.approx(0.0)
            gaps[relation.is_a()] += 1
        assert sorted(joints) == pytest.approx([0.0, 4.0])
    assert gaps["IfcRelConnectsWithEccentricity"] >= 16
    assert not gaps["IfcRelConnectsStructuralMember"]


def test_framing_can_be_analysed(framing, tmp_path):
    pytest.importorskip("ifc_structural_mechanics")
    if not shutil.which("ccx"):
        pytest.skip("CalculiX is not installed")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from ifc_structural_mechanics.cli import cli; cli()",
            "analyze",
            str(framing),
            "--output",
            str(tmp_path / "output"),
            "--mesh-size",
            "0.5",
        ],
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    assert "Status: success" in result.stdout, output
    # reactions that don't balance, and a mechanism
    assert "W-RES-001" not in output
    assert "W-CHK-002" not in output
