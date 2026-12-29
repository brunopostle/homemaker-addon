"""The 'almunecar' style, and the arcades that it depends on"""

import os
import sys

import ifcopenshell.util.element
import ifcopenshell.validate
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from molior.geometry import arch_outline  # noqa: E402
from molior.style import Style  # noqa: E402

STYLES = ["almunecar", "almunecar-street", "almunecar-blank"]


@pytest.fixture(scope="module", params=list(examples.BUILDINGS))
def model(request):
    result = examples.build(request.param, "almunecar")
    result.building_name = request.param
    return result


def placed(model):
    """Each opening with its wall, Face and size"""
    for wall in model.walls:
        for id_segment, segment in enumerate(wall.chain.edges()):
            face = wall.chain.graph[segment[0]][1]["face"]
            for opening in wall.openings[id_segment]:
                size = wall.get_family(opening["family"])["list"][opening["size"]]
                yield wall, face, opening, size


def test_nothing_is_missing(model):
    assert examples.missing_types(model.file) == []


def test_openings_fit(model):
    for wall, _, opening, size in placed(model):
        if wall.condition == "internal":
            continue
        top = opening["up"] + size["height"]
        assert top <= wall.height - wall.ceiling + 1e-6
        assert top + size["above"] <= wall.height - wall.trim + 1e-6


def test_small_openings_to_the_street(model):
    """CL5, windows on the street are small and barred, no others are"""
    for _, face, _, size in placed(model):
        if "_reja_" in size["typename"]:
            assert face.Get("stylename") == "almunecar-street"
            assert size["width"] * size["height"] < 1.0
        if "_shutters_" in size["typename"]:
            assert face.Get("stylename") == "almunecar"


def test_shutters_do_not_overlap(model):
    for wall in model.walls:
        for openings in wall.openings:
            last = None
            for opening in sorted(openings, key=lambda item: item["along"]):
                size = wall.get_family(opening["family"])["list"][opening["size"]]
                if "_shutters_" not in size["typename"]:
                    last = None
                    continue
                shutter = size["width"] / 2 + 0.02
                if last is not None:
                    assert opening["along"] - shutter >= last - 1e-6
                last = opening["along"] + size["width"] + shutter


def test_valid(model):
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model.file, logger)
    assert [statement["message"] for statement in logger.statements] == []


def test_arcade():
    model = examples.build("gallery", "almunecar")
    arches = [item for item in placed(model) if item[2]["family"].startswith("arcade")]
    down = [item for item in arches if item[0].level == 0]
    up = [item for item in arches if item[0].level == 1]
    assert len(down) > 3 and len(up) > 3
    # walk through these, but don't fall out of those
    assert all(wall.is_way_through(opening) for wall, _, opening, _ in down)
    assert not any(wall.is_way_through(opening) for wall, _, opening, _ in up)
    assert all(opening["up"] >= 0.9 for _, _, opening, _ in up)

    holes = [
        element
        for element in model.file.by_type("IfcOpeningElement")
        if element.Name.startswith("arcade")
    ]
    assert len(holes) == len(arches)
    for hole in holes:
        assert not hole.HasFillings
        assert hole.VoidsElements[0].RelatingBuildingElement.is_a("IfcWall")
        assert hole.ProvidesBoundaries
        for boundary in hole.ProvidesBoundaries:
            assert boundary.PhysicalOrVirtualBoundary == "VIRTUAL"
            assert boundary.RelatingSpace


def test_gate_from_the_street():
    model = examples.build("courtyard", "almunecar")
    assert [
        (face.Get("stylename"), opening["family"])
        for wall, face, opening, _ in placed(model)
        if wall.condition == "open"
    ] == [("almunecar-street", "house entrance gate")]
    # rooms around the yard have doors to it
    names = {opening["family"] for _, _, opening, _ in placed(model)}
    assert "kitchen sahn door" in names


def test_arch_outline():
    outline = arch_outline(2.0, 3.0, 1.0)
    assert outline[:2] == [[0.0, 0.0], [2.0, 0.0]]
    assert outline[2] == pytest.approx([2.0, 2.0])
    assert outline[-1] == pytest.approx([0.0, 2.0])
    assert max(point[1] for point in outline) == pytest.approx(3.0)
    # a segmental arch is flatter than a semicircle
    assert arch_outline(2.0, 3.0, 0.4)[2] == pytest.approx([2.0, 2.6])
    assert arch_outline(2.0, 3.0)[2:] == [[2.0, 3.0], [0.0, 3.0]]


@pytest.mark.parametrize("stylename", STYLES)
def test_library_has_every_type(stylename):
    style = Style({"share_dir": os.path.join(ROOT, "share")})
    data = style.get(stylename)
    for rule in data["openings"].values():
        if rule["type"] == "opening":
            continue
        ifc_class = {"door": "IfcDoorType", "window": "IfcWindowType"}[rule["type"]]
        for size in data["families"][rule["family"]]:
            found = style.get_from_library(stylename, ifc_class, size["typename"])
            assert found and found[2], size["typename"]


def test_eaves_are_bare_brick():
    """The walls are limewashed, but not the stepped courses under the tiles"""
    library = ifcopenshell.open(os.path.join(ROOT, "share/almunecar/library.ifc"))
    (eaves,) = [
        item
        for item in library.by_type("IfcCoveringType")
        if item.Name == "eaves_corona"
    ]
    (profile,) = ifcopenshell.util.element.get_material(eaves).MaterialProfiles
    assert profile.Material.Name == "Almunecar brick"
