#!/usr/bin/python3
"""Build and draw the same few buildings in any style, to compare styles

  python3 authoring/examples.py STYLE OUTPUT_DIR [BUILDING..] [--share DIR]

The cottages of the 'briartown' style are only built if they are named, for example:

  python3 authoring/examples.py briartown-grant OUTPUT_DIR grant

The front of a building is the 'STYLE-street' style if there is one, party walls are
'STYLE-blank' or 'blank', a workshop is 'STYLE-works' or the style itself. Writes an
IFC file and pictures for each building, and reports anything that is missing.
"""

import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from molior import Molior  # noqa: E402
from molior.rooms import document_to_faces_and_widgets  # noqa: E402
from molior.style import Style  # noqa: E402


class Styles:
    def __init__(self, name, share_dir):
        known = Style({"share_dir": share_dir}).data
        self.main = name
        self.street = name + "-street" if name + "-street" in known else name
        # a sub-style may share the party wall of the style it is in
        self.blank = "blank"
        for parent in reversed([name] + known[name]["ancestors"]):
            if parent + "-blank" in known:
                self.blank = parent + "-blank"
        self.stack = name + "-stack" if name + "-stack" in known else name
        self.works = name + "-works" if name + "-works" in known else name


def room(x0, y0, x1, y1, z, usage, style, height=3.0, **walls):
    """A box, 'walls' are the styles of the 'south', 'east', 'north' or 'west'"""
    return {
        "vertices": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
        "elevation": z,
        "height": height,
        "usage": usage,
        "stylename": style,
        "face_styles": ["", ""]
        + [walls.get(side, "") for side in ("south", "east", "north", "west")],
    }


def gable_roof(x0, y0, x1, y1, z, style, rise=None, gables=None):
    """Two slopes with a ridge along x, 'gables' is the style of the ends"""
    middle = (y0 + y1) / 2
    top = z + (rise or (y1 - y0) * 0.35)
    gables = gables or style
    faces = [
        ([[x0, y0, z], [x1, y0, z], [x1, middle, top], [x0, middle, top]], style),
        ([[x1, y1, z], [x0, y1, z], [x0, middle, top], [x1, middle, top]], style),
        ([[x1, y0, z], [x1, y1, z], [x1, middle, top]], gables),
        ([[x0, y1, z], [x0, y0, z], [x0, middle, top]], gables),
    ]
    return [{"vertices": vertices, "stylename": name} for vertices, name in faces]


def hip_and_gable_roof(x0, y0, x1, y1, z, style, inset=1.5, pitch=0.6):
    """A ridge along x, hipped at the ends with a small gable above each hip"""
    middle = (y0 + y1) / 2
    top = z + (middle - y0) * pitch
    level = z + inset * pitch
    west, east = x0 + inset, x1 - inset
    south, north = y0 + inset, y1 - inset
    outlines = [
        [[x0, y0, z], [x1, y0, z], [east, south, level], [east, middle, top]]
        + [[west, middle, top], [west, south, level]],
        [[x1, y1, z], [x0, y1, z], [west, north, level], [west, middle, top]]
        + [[east, middle, top], [east, north, level]],
        [[x0, y1, z], [x0, y0, z], [west, south, level], [west, north, level]],
        [[x1, y0, z], [x1, y1, z], [east, north, level], [east, south, level]],
        [[west, north, level], [west, south, level], [west, middle, top]],
        [[east, south, level], [east, north, level], [east, middle, top]],
    ]
    return [{"vertices": vertices, "stylename": style} for vertices in outlines]


def terrace(s):
    """A house between two others, three storeys of different heights"""
    rooms = []
    z = 0.0
    for height, front, back in (
        (3.4, "living", "kitchen"),
        (3.2, "living", "bedroom"),
        (2.8, "bedroom", "bedroom"),
    ):
        front_wall = {"south": s.street}
        rooms += [
            room(0, 0, 2.2, 9, z, "stair", s.main, height, west=s.blank, **front_wall),
            room(2.2, 0, 6.5, 5, z, front, s.main, height, east=s.blank, **front_wall),
            room(2.2, 5, 6.5, 9, z, back, s.main, height, east=s.blank),
        ]
        z += height
    return rooms, gable_roof(0, 0, 6.5, 9, z, s.main, gables=s.blank)


def courtyard(s):
    """A house on the street, with a carriageway to a yard and workshops"""
    rooms = []
    for z in (0.0, 3.2):
        ground = z == 0.0
        front = {"south": s.street}
        rooms += [
            room(0, 0, 5, 5, z, "living", s.main, 3.2, west=s.blank, **front),
            room(5, 0, 7.4, 5, z, "stair", s.main, 3.2, **front),
            room(
                7.4,
                0,
                11.4,
                5,
                z,
                "outside" if ground else "bedroom",
                s.main,
                3.2,
                east=s.blank,
                **front,
            ),
            room(
                0,
                5,
                4.5,
                14,
                z,
                "kitchen" if ground else "living",
                s.works,
                3.2,
                west=s.blank,
                north=s.blank,
            ),
        ]
    rooms.append(
        room(4.5, 5, 11.4, 14, 0, "sahn", s.main, 3.2, east=s.blank, north=s.blank)
    )
    faces = gable_roof(0, 0, 11.4, 5, 6.4, s.main, gables=s.blank)
    return rooms, faces


def gabled(s):
    """A detached house, two storeys"""
    rooms = []
    for z in (0.0, 3.0):
        ground = z == 0.0
        front = {"south": s.street}
        rooms += [
            room(0, 0, 5, 7, z, "living" if ground else "bedroom", s.main, **front),
            room(5, 0, 7.4, 7, z, "stair", s.main, **front),
            room(7.4, 0, 12, 4, z, "living" if ground else "bedroom", s.main, **front),
            room(7.4, 4, 12, 7, z, "kitchen" if ground else "toilet", s.main),
        ]
    return rooms, gable_roof(0, 0, 12, 7, 6.0, s.main)


def porch(s):
    """A single storey house with a porch"""
    rooms = [
        room(0, 0, 5, 6, 0, "living", s.main),
        room(5, 2, 8, 6, 0, "circulation", s.main),
        room(5, 0, 8, 2, 0, "outside", s.main),
        room(8, 0, 12, 6, 0, "bedroom", s.main),
    ]
    return rooms, gable_roof(0, 0, 12, 6, 3.0, s.main)


def gallery(s):
    """A house with a two storey gallery along the back"""
    rooms = []
    for z in (0.0, 3.0):
        ground = z == 0.0
        front = {"south": s.street}
        rooms += [
            room(0, 0, 5, 5, z, "kitchen" if ground else "bedroom", s.main, **front),
            room(5, 0, 7.4, 5, z, "stair", s.main, **front),
            room(7.4, 0, 12, 5, z, "living" if ground else "bedroom", s.main, **front),
            room(0, 5, 12, 7.5, z, "outside", s.main),
        ]
    return rooms, gable_roof(0, 0, 12, 5, 6.0, s.main)


def patio(s):
    """Rooms around a patio, with a two storey gallery on one side of it"""
    rooms = []
    for z in (0.0, 3.0):
        ground = z == 0.0
        front = {"south": s.street}
        rooms += [
            room(0, 0, 8, 5, z, "living" if ground else "bedroom", s.main, **front),
            room(8, 0, 10.4, 5, z, "stair", s.main, **front),
            room(0, 5, 10.4, 7, z, "outside", s.main, west=s.blank, east=s.blank),
        ]
    walls = {"north": s.blank, "east": s.blank}
    rooms += [
        room(0, 7, 4, 13, 0, "kitchen", s.main, west=s.blank, north=s.blank),
        room(4, 7, 10.4, 13, 0, "sahn", s.main, **walls),
    ]
    return rooms, gable_roof(0, 0, 10.4, 5, 6.0, s.main)


def shop(s):
    """A shop with a workshop above"""
    rooms = [
        room(0, 0, 7, 8, 0, "retail", s.main, 3.3, south=s.street),
        room(7, 0, 9.4, 8, 0, "stair", s.main, 3.3, south=s.street),
        room(0, 0, 7, 8, 3.3, "living", s.works, 3.0),
        room(7, 0, 9.4, 8, 3.3, "stair", s.works, 3.0),
    ]
    return rooms, gable_roof(0, 0, 9.4, 8, 6.3, s.main)


def stacks(s):
    """A house with a stack on the ridge, one in a side wall and one in the yard"""
    rooms = []
    for z in (0.0, 3.0):
        ground = z == 0.0
        front = {"south": s.street}
        rooms += [
            room(
                0,
                0,
                5,
                6,
                z,
                "living" if ground else "bedroom",
                s.main,
                east=s.stack,
                **front,
            ),
            room(5, 0, 7.4, 6, z, "stair", s.main, west=s.stack, **front),
            room(
                7.4,
                0,
                12,
                6,
                z,
                "kitchen" if ground else "bedroom",
                s.main,
                north=s.stack,
                **front,
            ),
        ]
    walls = {"north": s.blank, "east": s.blank, "west": s.blank}
    yard = room(0, 6, 12, 13, 0, "sahn", s.main, **walls)
    yard["face_styles"][0] = s.stack
    return rooms + [yard], gable_roof(0, 0, 12, 6, 6.0, s.main)


def hanok(s):
    """A single storey house two rooms deep, with a porch in the middle of the front"""
    rooms = [
        room(0, 0, 2.7, 3.6, 0, "bedroom", s.main, 2.7),
        room(0, 3.6, 2.7, 6.4, 0, "toilet", s.main, 2.7),
        room(2.7, 0, 8.1, 1.4, 0, "outside", s.main, 2.7),
        room(2.7, 1.4, 4.8, 6.4, 0, "circulation", s.main, 2.7),
        room(4.8, 1.4, 8.1, 6.4, 0, "living", s.main, 2.7),
        room(8.1, 0, 10.8, 3, 0, "living", s.main, 2.7),
        room(8.1, 3, 10.8, 6.4, 0, "kitchen", s.main, 2.7),
    ]
    return rooms, hip_and_gable_roof(0, 0, 10.8, 6.4, 2.7, s.main)


BUILDINGS = {
    "terrace": terrace,
    "courtyard": courtyard,
    "gabled": gabled,
    "porch": porch,
    "gallery": gallery,
    "patio": patio,
    "shop": shop,
    "stacks": stacks,
    "hanok": hanok,
}


def turned(faces):
    """Swap x and y, for a roof with a ridge along y"""
    return [
        {**face, "vertices": [[y, x, z] for x, y, z in face["vertices"][::-1]]}
        for face in faces
    ]


def lean_to(x0, y0, x1, y1, z, style, rise):
    """One slope up from y0 to a wall at y1"""
    top = z + rise
    outlines = [
        [[x0, y0, z], [x1, y0, z], [x1, y1, top], [x0, y1, top]],
        [[x1, y0, z], [x1, y1, z], [x1, y1, top]],
        [[x0, y1, z], [x0, y0, z], [x0, y1, top]],
    ]
    return [{"vertices": vertices, "stylename": style} for vertices in outlines]


def hipped_roof(x0, y0, x1, y1, z, style, pitch):
    """Four slopes with a ridge along y"""
    half = (x1 - x0) / 2
    middle, top = x0 + half, z + half * pitch
    a, b = [middle, y0 + half, top], [middle, y1 - half, top]
    outlines = [
        [[x0, y0, z], [x1, y0, z], a],
        [[x1, y0, z], [x1, y1, z], b, a],
        [[x1, y1, z], [x0, y1, z], b],
        [[x0, y1, z], [x0, y0, z], a, b],
    ]
    return [{"vertices": vertices, "stylename": style} for vertices in outlines]


# The four Briartown Cottages, simplified, for the styles named after them. The porch is at
# the front


def split_front(item, *places):
    """Divide the front wall of a room at each side of a porch, or what is left of it is a
    Face with two separate bottom edges and there are walls and doors missing"""
    corners = item["vertices"]
    y0 = corners[0][1]
    item["vertices"] = corners[:1] + [[x, y0] for x in places] + corners[1:]
    styles = item["face_styles"]
    item["face_styles"] = styles[:2] + [styles[2]] * len(places) + styles[2:]
    return item


def two_storey_cottage(s, height, upper, pitch, porch_roof, **porch_walls):
    """Boomerang and Raleigh, 16 feet wide with a gable at the front"""
    x1, y1 = 4.9, 8.6
    rooms = []
    for z, storey in ((0.0, height), (height, upper)):
        ground = z == 0.0
        front, back = ("living", "kitchen") if ground else ("bedroom", "bedroom")
        rooms += [
            split_front(room(0, 0, x1, 4.2, z, front, s.main, storey), 0.6, 4.3),
            room(0, 4.2, 2.2, y1, z, "stair", s.main, storey),
            room(2.2, 4.2, x1, y1, z, back, s.main, storey),
        ]
    rooms.append(room(0.6, -1.8, 4.3, 0, 0, "outside", s.main, 2.7, **porch_walls))
    rise = round(x1 / 2 * pitch, 2)
    faces = turned(gable_roof(0, 0, y1, x1, height + upper, s.main, rise=rise))
    return rooms, faces + lean_to(0.6, -1.8, 4.3, 0, 2.7, s.main, porch_roof)


def boomerang(s):
    return two_storey_cottage(s, 3.5, 2.8, 0.75, 0.6)


def raleigh(s):
    rail = s.main + "-rail"
    return two_storey_cottage(s, 3.2, 2.8, 0.75, 0.45, south=rail, east=rail)


def berkeley(s):
    rooms = [
        split_front(room(0, 0, 6.1, 4.8, 0, "living", s.main, 3.1), 0.3, 5.8),
        room(0, 4.8, 2.0, 8.6, 0, "toilet", s.main, 3.1),
        room(2.0, 4.8, 3.2, 8.6, 0, "circulation", s.main, 3.1),
        room(3.2, 4.8, 6.1, 8.6, 0, "bedroom", s.main, 3.1),
        room(0.3, -1.8, 5.8, 0, 0, "outside", s.main, 2.65),
    ]
    faces = hipped_roof(0, 0, 6.1, 8.6, 3.1, s.main, 0.5)
    return rooms, faces + lean_to(0.3, -1.8, 5.8, 0, 2.65, s.main, 0.35)


def grant(s):
    x0, x1, z = 3.05, 6.1, 3.1
    rooms = [
        room(0, 0, x0, 4.9, 0, "bedroom", s.main, z),
        room(x0, 0, x1, 2.6, 0, "circulation", s.main, z),
        room(x0, 2.6, x1, 4.9, 0, "kitchen", s.main, z),
        room(x1, 0, 9.15, 4.9, 0, "living", s.main, z),
        room(x0, -1.8, x1, 0, 0, "outside", s.main, z),
    ]
    # the roof of the porch is steeper, and meets the main roof in two valleys
    middle, top = (x0 + x1) / 2, z + 2.2
    outlines = [
        [[x0, 0, z], [x0, -1.8, z], [middle, -1.8, top], [middle, 2.2, top]],
        [[x1, -1.8, z], [x1, 0, z], [middle, 2.2, top], [middle, -1.8, top]],
        [[x0, -1.8, z], [x1, -1.8, z], [middle, -1.8, top]],
    ]
    faces = [{"vertices": vertices, "stylename": s.main} for vertices in outlines]
    return rooms, faces + gable_roof(0, 0, 9.15, 4.9, z, s.main, rise=2.45)


COTTAGES = {
    "berkeley": berkeley,
    "boomerang": boomerang,
    "grant": grant,
    "raleigh": raleigh,
}


def build(building, stylename, share_dir=os.path.join(ROOT, "share")):
    """A Molior object that has been executed"""
    rooms, faces = {**BUILDINGS, **COTTAGES}[building](Styles(stylename, share_dir))
    faces, widgets = document_to_faces_and_widgets({"rooms": rooms, "faces": faces})
    molior_object = Molior.from_faces_and_widgets(
        faces=faces,
        widgets=widgets,
        name=f"{building} {stylename}",
        share_dir=share_dir,
    )
    molior_object.execute()
    return molior_object


def missing_types(ifc_file):
    """Types that aren't in any library are created empty"""
    return sorted(
        f"{element_type.is_a()} {element_type.Name}"
        for element_type in ifc_file.by_type("IfcElementType")
        if element_type.Name == "error"
        or not (element_type.RepresentationMaps or element_type.HasAssociations)
    )


def draw(path, prefix):
    from ifcmcp.core import IfcSession

    session = IfcSession()
    session.ifc_load(path)
    # the 'north' picture is the south front
    for view, name in (("north", "front"), ("iso", "back")):
        with open(f"{prefix}-{name}.png", "wb") as handle:
            # not the spaces or the structural model
            handle.write(
                session.ifc_render("IfcElement, ! IfcOpeningElement", view=view)
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("style")
    parser.add_argument("output")
    parser.add_argument("buildings", nargs="*", default=[])
    parser.add_argument("--share", default=os.path.join(ROOT, "share"))
    options = parser.parse_args()
    os.makedirs(options.output, exist_ok=True)
    for name in options.buildings or BUILDINGS:
        molior_object = build(name, options.style, os.path.abspath(options.share))
        prefix = os.path.join(options.output, f"{options.style}-{name}")
        molior_object.file.write(prefix + ".ifc")
        print(name, "missing:", missing_types(molior_object.file) or "nothing")
        draw(prefix + ".ifc", prefix)
