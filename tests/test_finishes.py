"""The weight of what isn't structure is part of the dead load."""

import collections
import os
import sys

import ifcopenshell
import ifcopenshell.util.element
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
import molior.finishes  # noqa: E402
from molior import Molior  # noqa: E402
from molior.finishes import Finishes  # noqa: E402
from molior.geometry import polygon_area_3d  # noqa: E402
from molior.ifc import (  # noqa: E402
    get_finish_weight,
    get_layers_weight,
    get_line_weight,
)
from molior.rooms import document_to_faces_and_widgets  # noqa: E402

G = 9.81 / 1000
SHARE = os.path.join(ROOT, "share")


def library_type(style, ifc_class, name):
    library = ifcopenshell.open(os.path.join(SHARE, style, "library.ifc"))
    (found,) = [item for item in library.by_type(ifc_class) if item.Name == name]
    return library, found


def build(style):
    """One room, 4m by 3m and 2.7m high, with a gabled roof"""
    rooms = [examples.room(0, 0, 4, 3, 0, "living", style, 2.7)]
    faces, widgets = document_to_faces_and_widgets(
        {"rooms": rooms, "faces": examples.gable_roof(0, 0, 4, 3, 2.7, style)}
    )
    model = Molior.from_faces_and_widgets(
        faces=faces, widgets=widgets, name=style, share_dir=SHARE
    )
    model.execute()
    return model


@pytest.fixture(scope="module")
def default():
    return build("default")


@pytest.fixture(scope="module")
def jeonju():
    return build("jeonju")


def bound_area(bound):
    return polygon_area_3d(
        [
            edge.EdgeElement.EdgeStart.VertexGeometry.Coordinates
            for edge in bound.Bound.EdgeList
        ]
    )


def dead_loads(ifc):
    """Total weight in kN put on the structural members of each name"""
    total = collections.Counter()
    for action in ifc.by_type("IfcStructuralActivity"):
        (group,) = [rel.RelatingGroup for rel in action.HasAssignments]
        if group.Name != "Dead load":
            continue
        (rel,) = action.AssignedToStructuralItem
        member, load = rel.RelatingElement, action.AppliedLoad
        assert action.GlobalOrLocal == "GLOBAL_COORDS"
        item = member.Representation.Representations[0].Items[0]
        if item.is_a("IfcEdge"):
            start, end = [
                np.array(vertex.VertexGeometry.Coordinates)
                for vertex in (item.EdgeStart, item.EdgeEnd)
            ]
            force, size = load.LinearForceZ, np.linalg.norm(end - start)
        else:
            outer, *holes = item.Bounds
            size = bound_area(outer) - sum(bound_area(hole) for hole in holes)
            force = load.PlanarForceZ
        assert force < 0.0
        total[member.Name] -= force * size
    return total


def test_weight_of_layers():
    # 20mm of screed on a concrete slab
    library, slab = library_type("", "IfcSlabType", "living-floor")
    assert get_layers_weight(slab) == pytest.approx(0.2 * 2800 * G)
    assert get_finish_weight(slab) == pytest.approx(0.02 * 2800 * G)
    # masonry plastered on both sides
    library, wall = library_type("", "IfcWallType", "interior")
    assert get_finish_weight(wall) == pytest.approx(0.06 * 800 * G)
    assert get_finish_weight(None) == get_layers_weight(None) == 0.0


def test_member_that_is_a_guess_stands_in_for_everything():
    library, roof = library_type("", "IfcRoofType", "pitched-roof")
    assert get_layers_weight(roof) > 0.0
    assert get_finish_weight(roof) == 0.0
    # but if the style says what is under the roof then it carries it
    assert get_finish_weight(roof, "Concrete") == get_layers_weight(roof)
    assert get_finish_weight(roof, None, 0.1) == get_layers_weight(roof)


def test_weight_of_a_line():
    library, member = library_type("jeonju", "IfcMemberType", "jeonju joist")
    profile = ifcopenshell.util.element.get_material(member).MaterialProfiles[0]
    density = ifcopenshell.util.element.get_psets(profile.Material)[
        "Pset_MaterialCommon"
    ]["MassDensity"]
    area = profile.Profile.XDim * profile.Profile.YDim
    assert get_line_weight(member) == pytest.approx(area * density * G)
    assert get_line_weight(None) == 0.0


def test_all_the_weight_is_carried(default, jeonju):
    for model in default, jeonju:
        collected = model.finishes.total()
        assert collected > 0.0
        assert sum(dead_loads(model.file).values()) == pytest.approx(collected)


def test_finishes_on_a_slab(default):
    """screed and carpet, the carpet has no density"""
    loads = dead_loads(default.file)
    assert loads["default/living-floor"] == pytest.approx(4 * 3 * 0.02 * 2800 * G)


def test_infill_stands_on_the_sill(jeonju):
    """none of the walls are structure, they are on the beam at the bottom"""
    file = jeonju.file
    assert not [
        member
        for member in file.by_type("IfcStructuralSurfaceMember")
        if "exterior" in member.Name
    ]
    walls = 2.7 * 14 * (0.04 * 1600 + 0.1 * 1500) * G
    sill = dead_loads(file)["jeonju/ground beam"]
    # less the windows
    assert 0.5 * walls < sill < walls


def test_roof_is_on_the_rafters(jeonju):
    """to the eaves, 1m outside the walls and 0.9m over the gables, and not on the
    purlins that carry the rafters"""
    loads = dead_loads(jeonju.file)
    assert "jeonju/purlin" not in loads
    slope = np.hypot(1.5, 1.05) / 1.5
    roof = (4 + 1.8) * (3 + 2.0) * slope
    layers = (0.03 * 500 + 0.12 * 1500 + 0.06 * 1900) * G
    # and the cover tiles, and the ends of the rafters
    assert roof * layers < loads["jeonju/rafter"] < 1.6 * roof * layers


class Member:
    def __init__(self, number):
        self.number = number

    def id(self):
        return self.number


@pytest.fixture
def assign(monkeypatch):
    """Loads by member id, and the weight that isn't carried"""

    def run(finishes, surfaces=None, edges=None, grounded=()):
        loads = {}
        monkeypatch.setattr(
            molior.finishes,
            "add_gravity_load",
            lambda file, model, member, load, name: loads.update({member.id(): load}),
        )
        unsupported = finishes.assign(
            None, None, surfaces or {}, edges or {}, lambda index: index in grounded
        )
        return loads, unsupported

    return run


def test_carried_by_its_own_surface(assign):
    finishes = Finishes()
    finishes.add_weight("1", 6.0, Member(10), 20.0)
    finishes.add_surface(Member(10), 3.0)
    finishes.add_lines("1", [(Member(11), 2.0)])
    assert assign(finishes, {"1": Member(10)}) == ({10: 2.0}, {})


def test_all_of_an_element_if_its_surface_is_not_used(assign):
    """a covering over a wall is in the same place, only one of them is analysed"""
    finishes = Finishes()
    finishes.add_weight("1", 6.0, Member(10), 20.0)
    finishes.add_surface(Member(12), 4.0)
    assert assign(finishes, {"1": Member(12)}) == ({12: 5.0}, {})


def test_lines_that_are_carried_by_others(assign):
    finishes = Finishes()
    finishes.add_weight("1", 6.0)
    finishes.add_lines("1", [(Member(20), 5.0)], is_carried=True)
    assert assign(finishes) == ({20: 1.2}, {})
    finishes.add_lines("1", [(Member(21), 1.0), (Member(22), 2.0)])
    assert assign(finishes) == ({21: 2.0, 22: 2.0}, {})


def test_edges(assign):
    finishes = Finishes()
    finishes.add_weight("1", 6.0)
    beam, other, top = Member(30), Member(31), Member(32)
    edges = {
        "1": [
            (2.0, True, [beam], ["1"]),
            (1.0, True, [beam, other], ["1"]),
            (3.0, False, [top], ["1"]),
        ]
    }
    loads, unsupported = assign(finishes, edges=edges)
    assert loads == pytest.approx({30: 3.0, 31: 1.0})
    assert not unsupported


def test_gable_on_a_roof_is_on_the_rafters(assign):
    finishes = Finishes()
    finishes.add_weight("1", 6.0)
    edges = {"1": [(2.0, True, [], ["1", "2"])]}
    assert assign(finishes, edges=edges) == ({}, {"1": 6.0})
    finishes.add_lines("2", [(Member(40), 4.0)])
    assert assign(finishes, edges=edges) == ({40: 1.5}, {})


def test_on_the_ground(assign):
    finishes = Finishes()
    finishes.add_weight("1", 6.0)
    assert assign(finishes, grounded=["1"]) == ({}, {})
