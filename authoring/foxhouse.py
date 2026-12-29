"""The library of the 'foxhouse' style, see share/foxhouse/README.md

The stonework of the windows was modelled by hand, it is in foxhouse-windows.ifc. It is
copied from there with the lower lights made shorter, for walls that aren't as high.
"""

import os

from shapely import box

start("Homemaker foxhouse")

STONE = {"young": 15.0e9, "poisson": 0.25, "density": 2300}
WOOD = {"young": 11.0e9, "poisson": 0.3, "density": 700}

gritstone = Material("Foxhouse coursed gritstone", (0.55, 0.49, 0.38), **STONE)
ashlar = Material("Foxhouse gritstone ashlar", (0.68, 0.61, 0.47), **STONE)
stone_slate = Material("Foxhouse stone slate", (0.42, 0.38, 0.32), density=2400)
flags = Material("Foxhouse stone flags", (0.60, 0.55, 0.46), density=2300)
setts = Material("Foxhouse gritstone setts", (0.48, 0.45, 0.39), density=2300)
lead = Material("Foxhouse lead", (0.40, 0.42, 0.44), density=11300)
plaster = Material("Foxhouse lime plaster", (0.92, 0.89, 0.82), density=1200)
wool = Material("Foxhouse insulation", (0.85, 0.80, 0.55), density=50)
boards = Material("Foxhouse floorboards", (0.60, 0.43, 0.27), density=450)
oak = Material("Foxhouse oak", (0.42, 0.31, 0.20), **WOOD)
white = Material("Foxhouse white paint", (0.90, 0.88, 0.80), density=450)
iron = Material("Foxhouse cast iron", (0.13, 0.13, 0.14), density=7200)
glass = Material("Foxhouse glass", (0.35, 0.45, 0.50), transparency=0.3, density=2500)

# the outside face of a wall is this far outside the line that was drawn
OUT = 0.36
REVEAL = 0.2


# windows


def faceset(points, faces, material, closed=True):
    """'faces' are lists of indexes to 'points', starting from zero"""
    item = model.createIfcPolygonalFaceSet(
        model.createIfcCartesianPointList3D(points),
        closed,
        [model.createIfcIndexedPolygonalFace([i + 1 for i in face]) for face in faces],
    )
    api.style.assign_item_style(model, item=item, style=material.style)
    return item


def sheets(outlines, y0, y1, material):
    """Anti-clockwise outlines seen from both sides, without any edges. There are a lot
    of these in a leaded window, so they need to be simple"""
    points, faces = [], []
    for outline in outlines:
        count, first = len(outline), len(points)
        for y in (y0, y1):
            points += [(round(x, 4), y, round(z, 4)) for x, z in outline]
        faces.append([first + i for i in range(count)])
        faces.append([first + count + i for i in reversed(range(count))])
    return faceset(points, faces, material, closed=False)


def cames(x0, z0, x1, z1, pane=(0.2075, 0.29), size=0.012):
    """Strips of lead between diamond panes"""
    light = box(x0, z0, x1, z1)
    a, b = pane
    middle = (x0 + x1) / 2
    result = []
    length = math.hypot(a, b)
    for side in (-1, 1):
        # half the width of a strip, along the bottom of the light
        half = size / 2 * length / b
        count = math.ceil(((x1 - x0) + (z1 - z0) * a / b) / a) + 1
        for i in range(-count, count + 1):
            x = middle + (i + 0.5) * a
            end = x + side * (z1 - z0) * a / b
            strip = Polygon(
                [(x - half, z0), (x + half, z0), (end + half, z1), (end - half, z1)]
            ).intersection(light)
            if strip.area > 0.0001:
                outline = list(strip.exterior.coords)[:-1]
                if not strip.exterior.is_ccw:
                    outline.reverse()
                result.append(outline)
    return result


# the lights between the frames of the hand made windows, the first is at the left
LIGHT = (0.145, 0.56)
PITCH = 0.6
LOWER = (0.12, 1.09)
UPPER = (1.275, 1.84)

source = ifcopenshell.open(os.path.join(HERE, "foxhouse-windows.ifc"))


def window(lights, height):
    """Cross mullioned window, the lower lights are cut down from 1.985m"""
    cut = 1.985 - height
    (original,) = [
        item
        for item in source.by_type("IfcWindowType")
        if item.Name == f"MULLION{lights}"
    ]
    (shape,) = [
        item.MappedRepresentation
        for item in original.RepresentationMaps
        if item.MappedRepresentation.RepresentationIdentifier == "Body"
    ]
    items = []
    for item, material in zip(shape.Items, (ashlar, white)):
        used = sorted({i for face in item.Faces for i in face.CoordIndex})
        lookup = {i: new for new, i in enumerate(used)}
        points = []
        for i in used:
            x, y, z = item.Coordinates.CoordList[i - 1]
            if z > LOWER[1] - 0.001:
                z -= cut
            points.append((round(x, 4), round(y, 4), round(z, 4)))
        faces = [[lookup[i] for i in face.CoordIndex] for face in item.Faces]
        items.append(faceset(points, faces, material))
    panes, lattice = [], []
    for i in range(lights):
        x0, x1 = [x + i * PITCH for x in LIGHT]
        for z0, z1 in ((LOWER[0], LOWER[1] - cut), (UPPER[0] - cut, UPPER[1] - cut)):
            panes.append(rectangle(x0, z0, x1, z1))
            lattice += cames(x0, z0, x1, z1)
    items.append(sheets(panes, 0.218, 0.222, glass))
    items.append(sheets(lattice, 0.213, 0.227, lead))
    entity = add_type(
        "IfcWindowType", f"foxhouse_window_{lights}x{int(height * 1000)}", ashlar
    )
    api.geometry.assign_representation(
        model,
        product=entity,
        representation=model.createIfcShapeRepresentation(
            body, "Body", "Tessellation", items
        ),
    )


for height in (1.985, 1.685, 1.385):
    for lights in (4, 3, 2, 1):
        window(lights, height)

# doors


def step(width):
    outline = rectangle(-0.15, -0.14, width + 0.15, 0.0)
    return solid(outline, -0.25, REVEAL + 0.35, ashlar)


def jambs(width, top, long=0.42, short=0.25, y=-0.015):
    """Long and short stones either side of an opening"""
    items = []
    count = max(3, round(top / 0.32))
    for i in range(count):
        z0, z1 = i * top / count, (i + 1) * top / count - 0.006
        size = short if i % 2 else long
        for x0, x1 in ((-size, 0.0), (width, width + size)):
            items.append(solid(rectangle(x0, z0, x1, z1), y, REVEAL - y, ashlar))
    return items


def hood(width, height):
    """A lintel, and a hood mould like those of the windows"""
    items = [
        solid(rectangle(-0.2, height, width + 0.2, height + 0.2), -0.015, 0.215, ashlar)
    ]
    x0, x1, z = -0.26, width + 0.26, height + 0.27
    outline = [
        (x0, height - 0.1),
        (x0 + 0.05, height - 0.1),
        (x0 + 0.05, z - 0.06),
        (x1 - 0.05, z - 0.06),
        (x1 - 0.05, height - 0.1),
        (x1, height - 0.1),
        (x1, z),
        (x0, z),
    ]
    return items + [solid(outline, -0.07, 0.17, ashlar)]


def plank_leaf(x0, x1, top, y=REVEAL + 0.03):
    """Oak planks with iron strap hinges and studs"""
    count = max(4, round((x1 - x0) / 0.17))
    pitch = (x1 - x0) / count
    items = [solid(rectangle(x0, 0.01, x1, top), y + 0.012, 0.035, oak)]
    for i in range(count):
        a = x0 + i * pitch
        outline = rectangle(a + 0.004, 0.01, a + pitch - 0.004, top)
        items.append(solid(outline, y, 0.02, oak))
    for z in (0.3, top - 0.4):
        strap = rectangle(x0, z, x0 + (x1 - x0) * 0.85, z + 0.05)
        items.append(solid(strap, y - 0.006, 0.01, iron))
    ring = rectangle(x1 - 0.11, 1.0, x1 - 0.05, 1.08)
    return items + [solid(ring, y - 0.025, 0.03, iron)]


def door(name, width, height, leaves=1):
    frame = 0.07
    outline = doorway(
        rectangle(0.0, 0.0, width, height), frame, width - frame, height - frame
    )
    items = [step(width), solid(outline, REVEAL, 0.12, oak)]
    pitch = (width - 2 * frame) / leaves
    for i in range(leaves):
        x0 = frame + i * pitch
        items += plank_leaf(x0 + 0.003, x0 + pitch - 0.003, height - frame - 0.003)
    items += jambs(width, height) + hood(width, height)
    add_opening_type("IfcDoorType", name, oak, items)


door("foxhouse_door_plank", 1.0, 2.1)
door("foxhouse_door_plank_double", 1.5, 2.1, leaves=2)


def cart_entrance(name, width, height):
    """The way into the yard, open"""
    rise, ring = 0.2 * width, 0.32
    outline = arched(width, height, rise)
    lower = arc(width, height, rise)
    radius = (width * width / 4 + rise * rise) / (2 * rise)
    centre = (width / 2, height - radius)
    upper = [
        tuple(centre[k] + (p[k] - centre[k]) * (radius + ring) / radius for k in (0, 1))
        for p in lower
    ]
    count = 2 * round(width / 0.6) + 1
    items = voussoirs(lower, upper, count, -0.02, 0.3, ashlar, 0.008)
    items += jambs(width, height - rise, long=0.55, short=0.32, y=-0.02)
    items.append(solid(rectangle(0.0, -0.1, width, 0.0), 0.0, 0.44, setts))
    add_opening_type("IfcDoorType", name, ashlar, items, hole=outline)


for height in (2.65, 2.3):
    for width in (2.7, 2.1, 1.2):
        size = f"{int(width * 1000)}x{int(height * 1000)}"
        cart_entrance("foxhouse_cart_entrance_" + size, width, height)

# walls


def wall_psets(external):
    return {"Pset_WallCommon": {"IsExternal": external, "LoadBearing": True}}


for name in ("exterior", "wall-panel"):
    layers = [(gritstone, 0.41), (plaster, 0.03)]
    add_layered("IfcWallType", name, layers, "SOLIDWALL", wall_psets(True))
layers = [(gritstone, 0.44)]
add_layered("IfcWallType", "yard wall", layers, "SOLIDWALL", wall_psets(True))
for name in ("interior", "partition-panel"):
    layers = [(plaster, 0.02), (gritstone, 0.12), (plaster, 0.02)]
    add_layered("IfcWallType", name, layers, "SOLIDWALL", wall_psets(False))

# roofs

for name, covering, thickness, kind in (
    ("pitched-roof", stone_slate, 0.07, "FREEFORM"),
    ("flat-roof", lead, 0.03, "FLAT_ROOF"),
):
    layers = [(plaster, 0.03), (wool, 0.1), (covering, thickness)]
    psets = {"Pset_RoofCommon": {"IsExternal": True, "LoadBearing": True}}
    add_layered("IfcRoofType", name, layers, kind, psets)

# floors

for name, floor in (
    ("bedroom-floor", boards),
    ("living-floor", boards),
    ("circulation-floor", flags),
    ("kitchen-floor", flags),
    ("retail-floor", flags),
    ("stair-floor", flags),
    ("toilet-floor", flags),
    ("outside-floor", setts),
    ("sahn-floor", setts),
):
    add_layered("IfcCoveringType", name, [(floor, 0.02)], "FLOORING")

# stairs, oak with thick square balusters

add_stair(
    "stair",
    (oak, 0.035),
    (oak, 0.165),
    oak,
    HANDRAIL,
    oak,
    rectangle(-0.02, -0.02, 0.02, 0.02),
)

# mouldings

add_moulding(
    "IfcCoveringType",
    "foxhouse_plinth",
    ashlar,
    [(OUT, 0.0), (OUT + 0.06, 0.0), (OUT + 0.06, 0.3), (OUT, 0.36)],
)
add_moulding(
    "IfcCoveringType",
    "foxhouse_string",
    ashlar,
    [(OUT, -0.08), (OUT + 0.03, -0.08), (OUT + 0.07, -0.03), (OUT + 0.07, 0.0)]
    + [(OUT, 0.06)],
)
add_moulding(
    "IfcCoveringType",
    "eaves_corona",
    ashlar,
    [(OUT, -0.12), (OUT + 0.02, -0.12), (OUT + 0.06, -0.06), (OUT + 0.06, 0.0)]
    + [(OUT, 0.0)],
)
add_moulding(
    "IfcPipeSegmentType",
    "eaves_gutter",
    iron,
    [
        (OUT + 0.06, -0.1),
        (OUT + 0.15, -0.1),
        (OUT + 0.18, -0.07),
        (OUT + 0.18, -0.005),
        (OUT + 0.165, -0.005),
        (OUT + 0.165, -0.06),
        (OUT + 0.14, -0.085),
        (OUT + 0.075, -0.085),
        (OUT + 0.075, -0.005),
        (OUT + 0.06, -0.005),
    ],
)
# stone slates overhang the gutter
add_moulding(
    "IfcCoveringType",
    "eaves_tiles",
    stone_slate,
    [(OUT + 0.1, 0.0), (OUT + 0.1, 0.04), (0.0, 0.17), (0.0, 0.0)],
)
add_moulding(
    "IfcWallType",
    "parapet",
    gritstone,
    [
        (OUT, 0.0),
        (OUT, 0.8),
        (0.08, 0.8),
        (0.08, 0.02),
        (-0.08, 0.02),
        (-0.08, 0.0),
    ],
)
add_moulding(
    "IfcCoveringType",
    "coping",
    ashlar,
    [(OUT + 0.06, 0.8), (OUT + 0.06, 0.88), (0.22, 0.94), (0.02, 0.88), (0.02, 0.8)],
)

# a coped gable. The coping is as wide as the wall, and higher than the roof

add_moulding(
    "IfcCoveringType",
    "foxhouse_gable_coping",
    ashlar,
    [(OUT + 0.06, 0.0), (OUT + 0.06, 0.2), (OUT, 0.26), (-0.06, 0.26), (-0.12, 0.2)]
    + [(-0.12, 0.0)],
)
# a moulded stone that the coping stands on, x is outwards from the eaves. The gutter
# stops against it
add_body(
    add_type("IfcCoveringType", "foxhouse_kneeler", ashlar),
    [
        solid(
            [(-0.12, -0.52), (OUT, -0.52), (OUT + 0.03, -0.46), (OUT + 0.05, -0.38)]
            + [(OUT + 0.11, -0.31), (OUT + 0.19, -0.27), (OUT + 0.21, -0.22)]
            + [(OUT + 0.21, 0.03), (-0.12, 0.03)],
            -0.25,
            0.5,
            ashlar,
        )
    ],
)
crest = [(-0.17, 0.02), (0.17, 0.02), (0.17, 0.08), (0.03, 0.2), (-0.03, 0.2)]
add_moulding("IfcCoveringType", "foxhouse_ridge", ashlar, crest + [(-0.17, 0.08)])
gutter = [(-0.16, 0.205), (0.0, 0.125), (0.16, 0.205), (0.16, 0.22), (0.0, 0.14)]
add_moulding("IfcCoveringType", "foxhouse_valley", lead, gutter + [(-0.16, 0.22)])

# oak posts on stone pads, and a beam, for porches

add_moulding(
    "IfcBeamType",
    "external beam",
    oak,
    [(-0.1, 0.0), (-0.1, -0.3), (0.1, -0.3), (0.1, 0.0)],
)


def post(name, height):
    psets = {"Pset_ColumnCommon": {"IsExternal": True, "LoadBearing": True}}
    entity = add_type("IfcColumnType", name, oak, "COLUMN", psets)

    def block(size, z0, z1, material):
        item = build.extrude(
            build.rectangle(size=(size, size), position=(-size / 2, -size / 2)),
            z1 - z0,
            position=(0.0, 0.0, z0),
        )
        api.style.assign_item_style(model, item=item, style=material.style)
        return item

    add_body(
        entity,
        [block(0.32, 0.0, 0.35, ashlar), block(0.18, 0.35, height, oak)],
    )


for size in range(210, 350, 10):
    post(f"column_{size}", size / 100)

# quoins, these are drawn by the 'quoins' rule

add_type("IfcCoveringType", "foxhouse_quoin", ashlar, "CLADDING")

# a stack on a gable, the shafts are set diagonally. The origin is the top of the gable
# on the outside face of the wall. One on a ridge is centred on the wall below, and one in
# a side wall starts at the eaves so it is taller


def chimney(name, shafts=4, y0=0.03, base=-0.75, rise=0.0):
    y1 = y0 + 0.6
    x1 = 0.24 * shafts + 0.02
    middle = (y0 + y1) / 2
    items = [
        upright(rectangle(-x1, y0, x1, y1), base, rise + 0.4 - base, gritstone),
        upright(
            rectangle(-x1 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05),
            rise + 0.4,
            0.12,
            ashlar,
        ),
    ]
    for i in range(shafts):
        x = round(0.48 * i - 0.24 * (shafts - 1), 3)
        items += [
            upright(
                polygon(x, middle, 0.225, 4),
                rise + 0.52,
                1.3,
                ashlar,
                hole=polygon(x, middle, 0.13, 4),
            ),
            upright(
                polygon(x, middle, 0.27, 4),
                rise + 1.82,
                0.1,
                ashlar,
                hole=polygon(x, middle, 0.13, 4),
            ),
        ]
    add_body(add_type("IfcChimneyType", name, gritstone), items)


chimney("foxhouse_chimney")
chimney("foxhouse_chimney_ridge", y0=-0.3)
chimney("foxhouse_chimney_side", shafts=2, base=-0.2, rise=1.4)

# a beam as thick as the wall that stands on it, over the way from a carriageway to a yard

add_moulding(
    "IfcBeamType",
    "bressumer",
    oak,
    [(-0.08, 0.0), (-0.08, -0.32), (OUT, -0.32), (OUT, 0.0)],
)

finish("foxhouse")
result = len(types)
