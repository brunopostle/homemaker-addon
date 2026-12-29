"""Courtyards and yards are open to the sky, porches and galleries have a roof"""

import os
import sys

import ifcopenshell.geom
import ifcopenshell.util.shape
import pytest
from topologic_core import Face, Vertex

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from molior import Molior  # noqa: E402
from molior.rooms import rooms_to_faces_and_widgets  # noqa: E402

SHARE = os.path.join(ROOT, "share")
BLANK = {side: "blank" for side in ("south", "east", "north")}


def room(x0, x1, usage, z=0.0, style="default", height=3.0, y0=0.0, y1=6.0, **sides):
    return {
        "vertices": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
        "elevation": z,
        "height": height,
        "usage": usage,
        "stylename": style,
        "face_styles": ["", ""]
        + [sides.get(side, "") for side in ("south", "east", "north", "west")],
    }


def build(rooms):
    faces, widgets = rooms_to_faces_and_widgets(rooms)
    model = Molior.from_faces_and_widgets(faces=faces, widgets=widgets, share_dir=SHARE)
    model.execute()
    return model


def boxes(model, ifc_class, name=None):
    """Lowest and highest corner of each element"""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    result = []
    for element in model.file.by_type(ifc_class):
        if name and element.Name != name:
            continue
        shape = ifcopenshell.geom.create_shape(settings, element)
        verts = ifcopenshell.util.shape.get_vertices(shape.geometry)
        result.append((verts.min(axis=0), verts.max(axis=0)))
    return result


def roofed(model, x, y=3.0):
    return any(
        low[0] < x < high[0] and low[1] < y < high[1]
        for low, high in boxes(model, "IfcRoof")
    )


def test_sahn_is_open():
    model = build([room(0, 5, "living"), room(5, 10, "sahn")])
    assert roofed(model, 2)
    assert not roofed(model, 7)


def test_yard_with_walls_is_open():
    model = build([room(0, 5, "living"), room(5, 10, "outside", **BLANK)])
    assert roofed(model, 2)
    assert not roofed(model, 7)


def test_yard_between_rooms_is_open():
    walls = {"south": "blank", "north": "blank"}
    rooms = [room(0, 5, "living"), room(5, 10, "outside", **walls)]
    assert not roofed(build(rooms + [room(10, 14, "living")]), 7)


def test_yard_with_a_gate_is_open():
    walls = {**BLANK, "south": "sheffield-street"}
    model = build([room(0, 5, "living"), room(5, 10, "outside", **walls)])
    assert not roofed(model, 7)


def test_porch_has_a_roof():
    model = build([room(0, 5, "living"), room(5, 10, "outside")])
    assert roofed(model, 7)
    assert model.file.by_type("IfcColumn")


def test_gallery_beside_a_sahn_has_a_roof():
    walls = {"south": "blank", "north": "blank"}
    rooms = [room(0, 5, "living"), room(5, 7, "outside", **walls)]
    model = build(rooms + [room(7, 12, "sahn")])
    assert roofed(model, 6)
    assert not roofed(model, 10)


@pytest.mark.parametrize("usage", ["sahn", "outside"])
def test_wall_facing_a_yard_has_a_parapet(usage):
    model = build([room(0, 5, "living"), room(5, 10, usage, **BLANK)])
    parapets = boxes(model, "IfcWall", "parapet")
    # one on each side of the room, including the one facing the yard
    assert len(parapets) == 4
    assert any(low[0] > 4.5 and high[0] < 5.5 for low, high in parapets)
    # and none around the yard
    assert all(high[0] < 5.5 for _, high in parapets)


def test_tall_yard_has_no_floor_in_the_middle():
    rooms = []
    for z in (0.0, 3.0):
        rooms += [room(0, 5, "living", z), room(5, 10, "outside", z, **BLANK)]
    model = build(rooms)
    assert not roofed(model, 7)
    slabs = boxes(model, "IfcSlab") + [
        box for box in boxes(model, "IfcCovering") if box[1][2] - box[0][2] < 0.1
    ]
    assert not [low for low, high in slabs if low[0] < 7 < high[0] and 1 < low[2] < 5]


def test_columns_between_a_gallery_and_a_sahn():
    walls = {"south": "blank", "north": "blank"}
    rooms = [room(0, 5, "living"), room(5, 7, "outside", **walls)]
    model = build(rooms + [room(7, 12, "sahn", **BLANK)])
    columns = boxes(model, "IfcColumn")
    assert columns
    assert all(6.5 < low[0] and high[0] < 7.5 for low, high in columns)
    assert len(boxes(model, "IfcBeam", "external beam")) == 1
    # they stand on something, and the gallery roof has a parapet above them
    footings = boxes(model, "IfcFooting", "internal ground beam")
    assert any(low[0] < 7 < high[0] for low, high in footings)
    parapets = boxes(model, "IfcWall", "parapet")
    assert any(6.5 < low[0] and high[0] < 7.5 for low, high in parapets)


@pytest.mark.parametrize("swap", [False, True])
def test_arches_face_the_patio(swap):
    """Whichever way round it is, the outside of the arcade is in the patio"""
    walls = {"south": "almunecar-blank", "north": "almunecar-blank"}
    style = {"style": "almunecar"}
    end = "west" if swap else "east"
    gallery, sahn = (5, 7), (7, 12)
    living = (0, 5)
    if swap:
        living, gallery, sahn = (7, 12), (5, 7), (0, 5)
    model = build(
        [
            room(*living, "living", **style),
            room(*gallery, "outside", **style, **walls),
            room(*sahn, "sahn", **style, **walls, **{end: "almunecar-blank"}),
        ]
    )
    x = 5 if swap else 7
    arcades = [
        box
        for box in boxes(model, "IfcWall", "arcade")
        if box[1][0] - box[0][0] < 0.5 and abs(box[0][0] + box[1][0] - 2 * x) < 0.5
    ]
    assert len(arcades) == 1
    low, high = arcades[0]
    if swap:
        assert low[0] == pytest.approx(x - 0.33)
    else:
        assert high[0] == pytest.approx(x + 0.33)
    arches = [
        opening
        for opening in model.file.by_type("IfcOpeningElement")
        if opening.Name == "arcade"
    ]
    assert len(arches) > 1


def test_carriageway_is_clear():
    walls = {"south": "sheffield-street", "east": "sheffield-blank"}
    model = build(
        [
            room(0, 4, "outside", west="sheffield-blank", style="sheffield", **walls),
            room(0, 4, "bedroom", 3.0, style="sheffield"),
            room(0, 4, "sahn", y0=6.0, y1=12.0, style="sheffield"),
        ]
    )
    # the other sides of the sahn have columns, but not this one
    assert not [
        low
        for low, high in boxes(model, "IfcColumn")
        if 5.5 < low[1] < 6.5 and 0.5 < low[0] < 3.5
    ]


def outside_doors(model, z):
    """Middle of each door in an outside wall, on the storey at this elevation"""
    return [
        (low + high) / 2
        for low, high in boxes(model, "IfcDoor")
        if z < (low[2] + high[2]) / 2 < z + 3.0
    ]


def two_storeys(usage, **sides):
    rooms = []
    for z in (0.0, 3.0):
        rooms += [
            room(0, 5, "living", z, y1=3.0),
            room(0, 5, "stair", z, y0=3.0),
            room(5, 8, usage, z, **sides),
        ]
    return build(rooms)


def test_rooms_have_doors_to_an_upstairs_gallery():
    model = two_storeys("outside")
    doors = [door for door in outside_doors(model, 3.0) if abs(door[0] - 5) < 0.5]
    # one from the living room, and one from the stair
    assert sorted(door[1] > 3.0 for door in doors) == [False, True]
    assert model.warnings == []


@pytest.mark.parametrize("usage", ["sahn", "outside"])
def test_no_doors_to_the_air_above_a_yard(usage):
    model = two_storeys(usage, **BLANK)
    assert [door for door in outside_doors(model, 0.0) if abs(door[0] - 5) < 0.5]
    assert not [door for door in outside_doors(model, 3.0) if abs(door[0] - 5) < 0.5]
    assert model.warnings == []


def test_balcony_only_reached_from_bedrooms():
    """This door is in the circulation Graph, or everything else is disconnected"""
    rooms = [room(0, 3, "stair"), room(3, 8, "living")]
    rooms += [
        room(0, 3, "stair", 3.0),
        room(3, 8, "bedroom", 3.0, y1=3.0),
        room(3, 8, "bedroom", 3.0, y0=3.0),
        room(8, 11, "outside", 0.0),
        room(8, 11, "outside", 3.0),
    ]
    model = build(rooms)
    assert model.warnings == []
    assert model.shortest_path_table
    # both have a door but only one is a way through
    doors = [door for door in outside_doors(model, 3.0) if abs(door[0] - 8) < 0.5]
    assert len(doors) == 2
    balcony_faces = [
        face
        for face in model.circulation.Faces(model.cellcomplex)
        if sorted(cell.Usage() for cell in face.Cells_Cached(model.cellcomplex))
        == ["bedroom", "outside"]
    ]
    assert len(balcony_faces) == 1


def test_walls_in_different_styles_meet_at_a_corner():
    """An archway beside a party wall, there is no notch in the corner"""
    walls = {**BLANK, "south": "sheffield-street"}
    model = build([room(0, 5, "living"), room(5, 10, "outside", **walls)])
    (low, high), *others = boxes(model, "IfcWall", "yard wall")
    assert not others
    assert (low[1], high[0]) == pytest.approx((-0.25, 10.25))
    # it is square where it carries on from the wall of the house
    assert low[0] == pytest.approx(5.0)
    party = boxes(model, "IfcWall", "openwall")
    assert min(low[1] for low, high in party) == pytest.approx(-0.25)


def test_wall_beside_columns_has_a_square_end():
    """There is no other wall to meet at the corner of a porch"""
    model = build([room(0, 5, "living"), room(5, 10, "outside", east="blank")])
    assert model.file.by_type("IfcColumn")
    (low, high), *others = boxes(model, "IfcWall", "openwall")
    assert not others
    assert (low[1], high[1]) == pytest.approx((0.0, 6.0))


def test_porch_ceiling_is_under_the_roof():
    """A soffit hangs down into the porch, it isn't in the roof space"""
    rooms = [
        room(0, 5, "living"),
        room(5, 8, "outside", y1=2.0),
        room(5, 8, "circulation", y0=2.0),
    ]
    faces, widgets = rooms_to_faces_and_widgets(rooms)
    faces += [
        Face.ByVertices([Vertex.ByCoordinates(*vertex) for vertex in vertices])
        for vertices in (
            [[0, 0, 3], [8, 0, 3], [8, 3, 5], [0, 3, 5]],
            [[8, 6, 3], [0, 6, 3], [0, 3, 5], [8, 3, 5]],
            [[8, 0, 3], [8, 6, 3], [8, 3, 5]],
            [[0, 6, 3], [0, 0, 3], [0, 3, 5]],
        )
    ]
    model = Molior.from_faces_and_widgets(faces=faces, widgets=widgets, share_dir=SHARE)
    model.execute()
    ((low, high),) = boxes(model, "IfcCovering", "ceiling-soffit")
    assert (low[0], high[0]) == pytest.approx((5.0, 8.0))
    assert (low[2], high[2]) == pytest.approx((2.75, 3.02), abs=0.001)
    # clear of the doors
    assert all(door[1][2] < low[2] for door in boxes(model, "IfcDoor"))


def carriageway(rooms_above, style="default"):
    """A way through under a building, from the south to a yard"""
    rooms = [
        room(0, 5, "living", style=style),
        room(5, 9, "outside", style=style, south="sheffield-street", east="blank"),
        room(0, 9, "sahn", y0=6.0, y1=12.0, style=style),
        room(0, 5, "living", 3.0, style=style),
    ]
    rooms += [room(x0, x1, "bedroom", 3.0, style=style) for x0, x1 in rooms_above]
    return build(rooms)


@pytest.mark.parametrize("rooms_above", [[(5, 9)], [(5, 7), (7, 9)]])
def test_beam_at_the_yard_end_of_a_carriageway(rooms_above):
    beams = boxes(carriageway(rooms_above), "IfcBeam", "covered beam")
    assert beams
    # all of the way across, under the wall
    assert min(low[0] for low, high in beams) == pytest.approx(5.0)
    assert max(high[0] for low, high in beams) == pytest.approx(9.0)
    for low, high in beams:
        assert high[2] == pytest.approx(3.0)
        assert low[1] < 6.0 and high[1] > 6.24


def test_no_beam_if_there_is_no_wall_above():
    assert not boxes(carriageway([]), "IfcBeam", "covered beam")


@pytest.mark.parametrize("style", ["sheffield", "almunecar", "foxhouse"])
def test_beam_is_as_thick_as_the_wall(style):
    model = carriageway([(5, 9)], style)
    ((low, high),) = boxes(model, "IfcBeam", "covered beam")
    walls = [
        wall
        for wall in boxes(model, "IfcWall", "exterior")
        if wall[0][2] > 2.9 and wall[0][0] > 4.0 and wall[0][1] > 5.0
    ]
    ((low_wall, high_wall),) = walls
    assert (low[1], high[1]) == pytest.approx((low_wall[1], high_wall[1]), abs=0.001)
    assert high[2] == pytest.approx(low_wall[2])
