"""The CellComplex stashed in a building can be retrieved from the building."""

import os
import sys

import ifcopenshell

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from molior import Molior
from molior.ifc import get_parent_building
from molior.rooms import document_to_faces_and_widgets


def build():
    """Two rooms 4m square side by side"""
    rooms = [
        {
            "vertices": [[x, 0], [x + 4, 0], [x + 4, 4], [x, 4]],
            "elevation": 0,
            "height": 3,
            "usage": usage,
        }
        for x, usage in [(0, "living"), (4, "kitchen")]
    ]
    faces, widgets = document_to_faces_and_widgets({"rooms": rooms})
    molior_object = Molior.from_faces_and_widgets(faces=faces, widgets=widgets)
    molior_object.execute()
    return molior_object


def test_building_is_its_own_parent():
    molior_object = build()
    building = molior_object.file.by_type("IfcBuilding")[0]
    assert get_parent_building(building) == building
    space = molior_object.file.by_type("IfcSpace")[0]
    assert get_parent_building(space) == building
    site = molior_object.file.by_type("IfcSite")[0]
    assert get_parent_building(site) is None


def test_cellcomplex_from_building_or_space():
    molior_object = build()
    building = molior_object.file.by_type("IfcBuilding")[0]
    space = molior_object.file.by_type("IfcSpace")[0]
    for entity in (building, space):
        cellcomplex = Molior.get_cellcomplex_from_ifc(entity)
        assert cellcomplex is not None
        cells_ptr = []
        cellcomplex.Cells(None, cells_ptr)
        assert sorted(cell.Usage() for cell in cells_ptr) == ["kitchen", "living"]


def face_styles(cellcomplex):
    """The style of every Face by its centroid"""
    faces_ptr = []
    cellcomplex.Faces(None, faces_ptr)
    return {
        tuple(round(x, 3) for x in face.Centroid().Coordinates()): face.Get("stylename")
        for face in faces_ptr
    }


def test_styles_from_building(tmp_path):
    """Faces keep their styles, or a building made again is in the default style"""
    faces, widgets = document_to_faces_and_widgets(
        {
            "rooms": [
                {
                    "vertices": [[0, 0], [4, 0], [4, 4], [0, 4]],
                    "elevation": 0,
                    "height": 3,
                    "usage": "living",
                }
            ]
        }
    )
    for index, face in enumerate(faces):
        face.Set("stylename", "jeonju-blank" if index == 0 else "jeonju")
    first = Molior.from_faces_and_widgets(faces=faces, widgets=widgets)
    first.execute()
    path = str(tmp_path / "building.ifc")
    first.file.write(path)

    # the file has to outlive its entities
    ifc_file = ifcopenshell.open(path)
    building = ifc_file.by_type("IfcBuilding")[0]
    cellcomplex = Molior.get_cellcomplex_from_ifc(building)
    styles = face_styles(cellcomplex)
    assert sorted(set(styles.values())) == ["jeonju", "jeonju-blank"]
    assert styles == face_styles(first.cellcomplex)

    again = Molior.from_cellcomplex(cellcomplex=cellcomplex)
    again.execute()
    names = [
        sorted(item.Name or "" for item in model.file.by_type("IfcElementType"))
        for model in (first, again)
    ]
    assert names[0] == names[1]


def test_nonplanar_style_builds():
    """The add-on gives this style to triangles of a face that isn't flat"""
    faces, widgets = document_to_faces_and_widgets(
        {
            "rooms": [
                {
                    "vertices": [[0, 0], [4, 0], [4, 4], [0, 4]],
                    "elevation": 0,
                    "height": 3,
                    "usage": "living",
                }
            ]
        }
    )
    for face in faces:
        face.Set("stylename", "nonplanar")
    molior_object = Molior.from_faces_and_widgets(faces=faces, widgets=widgets)
    molior_object.execute()
    assert molior_object.file.by_type("IfcWall")
