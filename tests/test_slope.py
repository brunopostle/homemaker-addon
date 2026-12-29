"""Hips, valleys and verges, and what is drawn along them"""

import functools
import math
import os
import sys

import ifcopenshell.geom
import ifcopenshell.util.element
import ifcopenshell.util.shape
import ifcopenshell.validate
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "authoring"))

import examples  # noqa: E402
from examples import gable_roof, room  # noqa: E402
from molior import Molior  # noqa: E402
from molior.eaves import sweep_solid  # noqa: E402
from molior.rooms import document_to_faces_and_widgets  # noqa: E402

SHARE = os.path.join(ROOT, "share")


def prepare(rooms, outlines, style):
    faces = [
        face if isinstance(face, dict) else {"vertices": face, "stylename": style}
        for face in outlines
    ]
    faces, widgets = document_to_faces_and_widgets({"rooms": rooms, "faces": faces})
    return Molior.from_faces_and_widgets(
        faces=faces, widgets=widgets, name="test", share_dir=SHARE
    )


def hipped(style):
    """10m by 6m, all four sides slope at the same pitch"""
    return prepare(
        [room(0, 0, 10, 6, 0, "living", style)],
        [
            [[0, 0, 3], [10, 0, 3], [7, 3, 5], [3, 3, 5]],
            [[10, 6, 3], [0, 6, 3], [3, 3, 5], [7, 3, 5]],
            [[0, 6, 3], [0, 0, 3], [3, 3, 5]],
            [[10, 0, 3], [10, 6, 3], [7, 3, 5]],
        ],
        style,
    )


def ell(style):
    """Two wings with gables to the east and north, a hip and a valley at the corner"""
    return prepare(
        [
            room(0, 0, 6, 6, 0, "living", style),
            room(6, 0, 12, 6, 0, "living", style),
            room(0, 6, 6, 12, 0, "living", style),
        ],
        [
            [[0, 0, 3], [6, 0, 3], [12, 0, 3], [12, 3, 5], [3, 3, 5]],
            [[12, 6, 3], [6, 6, 3], [3, 3, 5], [12, 3, 5]],
            [[6, 6, 3], [6, 12, 3], [3, 12, 5], [3, 3, 5]],
            [[0, 12, 3], [0, 6, 3], [0, 0, 3], [3, 3, 5], [3, 12, 5]],
            [[12, 0, 3], [12, 6, 3], [12, 3, 5]],
            [[6, 12, 3], [0, 12, 3], [3, 12, 5]],
        ],
        style,
    )


def gabled(style, **walls):
    """8m by 6m with a ridge along the middle"""
    gables = walls.get("east", style)
    roof = gable_roof(0, 0, 8, 6, 3.0, style, gables=gables)
    return prepare([room(0, 0, 8, 6, 0, "living", style, **walls)], roof, style)


@functools.lru_cache(maxsize=None)
def built(function, style):
    """A model that has been executed, only once for each style"""
    model = function(style)
    model.execute()
    return model


def paths(model, condition):
    """Points along each trace, with the style"""
    result = []
    for heights in model.traces.get(condition, {}).values():
        for stylenames in heights.values():
            for stylename, chains in stylenames.items():
                for chain in chains:
                    points = [
                        tuple(
                            round(value, 3)
                            for value in data["start_vertex"].Coordinates()
                        )
                        for _, data in chain.graph.values()
                    ]
                    last = list(chain.graph.values())[-1][1]["end_vertex"]
                    points.append(
                        tuple(round(value, 3) for value in last.Coordinates())
                    )
                    result.append((points, stylename))
    return sorted(result)


def named(model, name):
    """Elements with a shape that a rule has drawn"""
    return [
        element
        for element in model.file.by_type("IfcCovering")
        if element.Name == name and element.Representation
    ]


def of_type(model, typename):
    return [
        element
        for element in model.file.by_type("IfcCovering")
        if element.IsTypedBy and element.IsTypedBy[0].RelatingType.Name == typename
    ]


def shape(element):
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    geometry = ifcopenshell.geom.create_shape(settings, element).geometry
    return (
        ifcopenshell.util.shape.get_vertices(geometry),
        ifcopenshell.util.shape.get_volume(geometry),
    )


# the traces


def test_hips():
    model = hipped("default")
    assert [points for points, _ in paths(model, "hip")] == [
        [(0, 0, 3), (3, 3, 5)],
        [(0, 6, 3), (3, 3, 5)],
        [(10, 0, 3), (7, 3, 5)],
        [(10, 6, 3), (7, 3, 5)],
    ]
    assert not paths(model, "valley") and not paths(model, "verge")


def test_hip_and_valley():
    model = ell("default")
    assert [points for points, _ in paths(model, "hip")] == [[(0, 0, 3), (3, 3, 5)]]
    assert [points for points, _ in paths(model, "valley")] == [[(6, 6, 3), (3, 3, 5)]]
    # each gable is one path, with the outside on the right
    assert [points for points, _ in paths(model, "verge")] == [
        [(6, 12, 3), (3, 12, 5), (0, 12, 3)],
        [(12, 0, 3), (12, 3, 5), (12, 6, 3)],
    ]


def test_verge_has_the_style_of_the_wall():
    model = gabled("foxhouse", east="foxhouse-blank")
    assert {style for _, style in paths(model, "verge")} == {"foxhouse-blank"}


def test_level_valley():
    """Two roofs side by side, there isn't a verge or hip in between"""
    rooms = [
        room(0, 0, 8, 4, 0, "living", "default"),
        room(0, 4, 8, 8, 0, "living", "default"),
    ]
    roof = gable_roof(0, 0, 8, 4, 3.0, "default")
    roof += gable_roof(0, 4, 8, 8, 3.0, "default")
    model = prepare(rooms, roof, "default")
    assert [points for points, _ in paths(model, "valley")] == [[(0, 4, 3), (8, 4, 3)]]
    assert not paths(model, "hip")
    # both gables of each side are one path
    assert [len(points) for points, _ in paths(model, "verge")] == [5, 5]


def test_no_valley_where_a_roof_gets_steeper():
    outlines = [
        [[0, 0, 3], [8, 0, 3], [8, 1, 3.3], [0, 1, 3.3]],
        [[0, 1, 3.3], [8, 1, 3.3], [8, 3, 5], [0, 3, 5]],
        [[8, 6, 3], [0, 6, 3], [0, 3, 5], [8, 3, 5]],
        [[8, 0, 3], [8, 6, 3], [8, 3, 5], [8, 1, 3.3]],
        [[0, 6, 3], [0, 0, 3], [0, 1, 3.3], [0, 3, 5]],
    ]
    model = prepare([room(0, 0, 8, 6, 0, "living", "default")], outlines, "default")
    assert not paths(model, "valley") and not paths(model, "hip")
    assert [len(points) for points, _ in paths(model, "verge")] == [4, 4]


# what is drawn


def test_coping_and_kneelers():
    model = built(gabled, "foxhouse")
    assert examples.missing_types(model.file) == []
    copings = of_type(model, "foxhouse_gable_coping")
    assert len(copings) == 4
    total = 0.0
    for coping in copings:
        vertices, volume = shape(coping)
        total += volume
        # 0.42 from the line of the wall to the outside, and as far past the eaves
        across = [abs(x - 4.0) - 4.0 for x in vertices[:, 0]]
        assert max(across) == pytest.approx(0.42) and min(across) > -0.121
        assert max(abs(y - 3.0) for y in vertices[:, 1]) == pytest.approx(3.42)
        # mitred at the top, neither goes past the middle
        assert min(abs(y - 3.0) for y in vertices[:, 1]) == pytest.approx(0, abs=0.001)
        assert len({y > 3.0 for y in vertices[:, 1] if abs(y - 3.0) > 0.001}) == 1
    # all the cuts are upright, so this is the area by the length on the slope
    area = 0.54 * 0.2 + (0.54 + 0.42) / 2 * 0.06
    slope = math.hypot(1.0, 0.7)
    assert total == pytest.approx(4 * area * 3.42 * slope, rel=0.01)

    kneelers = of_type(model, "foxhouse_kneeler")
    assert len(kneelers) == 4
    for kneeler in kneelers:
        vertices, _ = shape(kneeler)
        low, high = vertices.min(axis=0), vertices.max(axis=0)
        # around the outside corner, below the coping
        assert max(abs(low[0] - 4.0), abs(high[0] - 4.0)) == pytest.approx(4.38)
        assert max(abs(low[1] - 3.0), abs(high[1] - 3.0)) == pytest.approx(3.57)
        assert high[2] == pytest.approx(3.03)


def test_no_coping_over_the_building_next_door():
    model = gabled("foxhouse", east="foxhouse-blank", west="foxhouse")
    model.execute()
    assert not of_type(model, "foxhouse_gable_coping")
    assert not of_type(model, "foxhouse_kneeler")


def test_hips_and_valleys_reach_the_eaves():
    for function, name, count in (
        (hipped, "hip tiles", 4),
        (ell, "hip tiles", 1),
        (ell, "valley gutter", 1),
    ):
        elements = named(built(function, "sheffield"), name)
        assert len(elements) == count
        for element in elements:
            vertices, _ = shape(element)
            axis = [
                representation
                for representation in element.Representation.Representations
                if representation.RepresentationIdentifier == "Axis"
            ][0]
            curve = axis.Items[0]
            length = math.dist(*curve.Points.CoordList)
            # 3m each way, 2m up, and 0.25m past both walls
            assert length == pytest.approx(math.sqrt(3.25**2 * 2 + (2 * 3.25 / 3) ** 2))
            assert vertices[:, 2].min() < 3.0 and vertices[:, 2].max() > 5.0


def test_tiles_follow_the_eaves():
    model = examples.build("hanok", "jeonju")
    hips = named(model, "hip tiles")
    assert len(hips) == 4
    for hip in hips:
        (body,) = [
            item
            for item in hip.Representation.Representations
            if item.RepresentationIdentifier == "Body"
        ]
        assert body.RepresentationType == "Tessellation"
        assert body.Items[0].is_a("IfcPolygonalFaceSet")
        vertices, volume = shape(hip)
        assert volume > 0.0
        # 1m past the walls, where a straight hip would be 0.6m below the eaves and
        # this has gone up by 0.2 * (1 + 1 / 3) ** 2
        end = [
            point
            for point in vertices
            if min(point[0], 10.8 - point[0]) < -0.9
            and min(point[1], 6.4 - point[1]) < -0.9
        ]
        assert end
        lowest = min(point[2] for point in end)
        straight = 2.7 - 0.6 + 0.1 / math.cos(math.atan(0.6 / math.sqrt(2)))
        assert lowest - straight == pytest.approx(0.2 * (4 / 3) ** 2, abs=0.08)


def test_sweep_solid_is_closed():
    square = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
    sections = [
        lambda point, z=z: [point[0], point[1] + z / 10, z] for z in (0.0, 1.0, 3.0)
    ]
    vertices, faces = sweep_solid(square, sections)
    assert len(vertices) == 12
    edges = [edge for face in faces for edge in zip(face, face[1:] + face[:1])]
    assert len(edges) == len(set(edges))
    assert all((b, a) in edges for a, b in edges)
    volume = 0.0
    for face in faces:
        for i in range(1, len(face) - 1):
            a, b, c = [vertices[face[j]] for j in (0, i, i + 1)]
            volume += (
                a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])
            ) / 6
    # the faces point outwards
    assert volume == pytest.approx(3.0)


@pytest.mark.parametrize("style", ["foxhouse", "sheffield", "jeonju"])
def test_valid(style):
    model = built(ell, style)
    assert examples.missing_types(model.file) == []
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model.file, logger)
    assert logger.statements == []
