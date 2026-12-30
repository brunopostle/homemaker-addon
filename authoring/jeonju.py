"""The library of the 'jeonju' style, see share/jeonju/README.md

Codes such as W1 are elements of the Jeonju form language. Everything is centred on the
line that was drawn: posts are 0.21m square and the walls between them 0.14m thick, so
the outside face of a wall is at 0.07 and the posts stand out from it on both sides.
"""

from shapely import unary_union

start("Homemaker jeonju")

OUT = 0.07
GROUND = -0.6

pine = Material(
    "Jeonju pine", (0.60, 0.41, 0.24), young=11.0e9, poisson=0.3, density=500
)
boards = Material("Jeonju pine boards", (0.66, 0.47, 0.28), density=500)
lime = Material("Jeonju lime plaster", (0.93, 0.91, 0.85), density=1600)
earth = Material("Jeonju earth on laths", (0.66, 0.52, 0.36), density=1500)
paper = Material("Jeonju hanji", (0.95, 0.92, 0.83), density=300)
jangpan = Material("Jeonju oiled paper", (0.85, 0.72, 0.42), density=900)
tile = Material("Jeonju giwa", (0.24, 0.25, 0.27), density=1900)
brick = Material("Jeonju red brick", (0.62, 0.27, 0.19), density=1800)
granite = Material(
    "Jeonju granite", (0.70, 0.69, 0.66), young=30.0e9, poisson=0.2, density=2600
)
rubble = Material("Jeonju fieldstone", (0.55, 0.52, 0.47), density=2300)
sand = Material("Jeonju yard sand", (0.78, 0.70, 0.55), density=1700)
paving = Material("Jeonju floor tile", (0.45, 0.42, 0.39), density=2000)
tin = Material("Jeonju sheet metal", (0.50, 0.54, 0.56), density=7800)
iron = Material("Jeonju iron", (0.12, 0.12, 0.13), density=7800)
glass = Material("Jeonju glass", (0.40, 0.50, 0.54), transparency=0.4, density=2500)


def across(outline, x0, length, material):
    """Extrude an outline of (y, z) along the wall from x0"""
    item = build.extrude(
        build.profile(build.polyline([tuple(p) for p in outline], closed=True)),
        length,
        position=(x0, 0.0, 0.0),
        position_x_axis=(0.0, 1.0, 0.0),
        position_z_axis=(1.0, 0.0, 0.0),
    )
    api.style.assign_item_style(model, item=item, style=material.style)
    return item


def add_member(ifc_class, name, material, size, load_bearing=True, kind=None):
    """A straight timber, 'size' is a diameter, or a width and depth. These profiles
    can be analysed, an outline can't"""
    pset = "Pset_" + ifc_class[3:-4] + "Common"
    entity = add_type(
        ifc_class,
        name,
        predefined_type=kind,
        psets={pset: {"LoadBearing": load_bearing}},
    )
    if isinstance(size, tuple):
        profile = model.createIfcRectangleProfileDef("AREA", name, None, *size)
    else:
        profile = model.createIfcCircleProfileDef("AREA", name, None, size / 2)
    profile_set = api.material.add_material_set(
        model, name=name, set_type="IfcMaterialProfileSet"
    )
    api.material.add_profile(
        model, profile_set=profile_set, material=material.entity, profile=profile
    )
    api.material.assign_material(
        model, products=[entity], type="IfcMaterialProfileSet", material=profile_set
    )
    return entity


# F8 square posts, with F6 capital blocks under the beam, which is 0.36 to 0.12 below
# the top of the wall. The post stops 0.1 below the top

POST = 0.21


def square(size):
    return rectangle(-size / 2, -size / 2, size / 2, size / 2)


for size in range(6, 51):
    height = size / 10
    items = [upright(square(POST), 0.0, height, pine)]
    if height > 1.7:
        items.append(upright(square(0.25), height - 0.34, 0.03, pine))
        items.append(upright(square(0.30), height - 0.31, 0.05, pine))
    entity = add_type(
        "IfcColumnType",
        f"jeonju_post_{size * 100}",
        pine,
        psets={"Pset_ColumnCommon": {"LoadBearing": True}},
    )
    add_body(entity, items)

# G5 dressed base stones

entity = add_type("IfcFootingType", "jeonju_juchu", granite, "PAD_FOOTING")
add_body(
    entity,
    [
        upright(square(0.46), 0.0, 0.12, granite),
        upright(square(0.36), 0.12, 0.28, granite),
    ],
)

# F6 small bracket blocks

entity = add_type(
    "IfcMemberType",
    "jeonju_soro",
    pine,
    psets={"Pset_MemberCommon": {"LoadBearing": False}},
)
add_body(
    entity,
    [
        upright(square(0.09), 0.0, 0.03, pine),
        upright(square(0.13), 0.03, 0.05, pine),
    ],
)

# F2 the frame

add_member("IfcBeamType", "jeonju beam", pine, (0.18, 0.24))
add_member("IfcBeamType", "external beam", pine, (0.18, 0.24))
add_member("IfcBeamType", "jeonju main beam", pine, (0.21, 0.36))
add_member("IfcMemberType", "jeonju short post", pine, (0.18, 0.18), kind="POST")
add_member("IfcBeamType", "jeonju ground sill", pine, (0.15, 0.12))
add_member("IfcBeamType", "jeonju ridge purlin", pine, 0.21)
add_member("IfcMemberType", "jeonju purlin", pine, 0.18, kind="PURLIN")
add_member("IfcMemberType", "jeonju rafter", pine, 0.12, kind="RAFTER")
add_member("IfcBeamType", "jeonju gable beam", pine, (0.18, 0.24))
# chunyeo, at a corner of the eaves
add_member("IfcMemberType", "jeonju hip rafter", pine, (0.18, 0.24), kind="RAFTER")
add_member("IfcMemberType", "jeonju joist", pine, (0.10, 0.18), kind="MEMBER")
add_member("IfcMemberType", "jeonju rail", pine, (0.17, 0.10), False)
add_member("IfcMemberType", "jeonju sill", pine, (0.17, 0.12), False)

# walls, W1 earth infill with W2 lime finish, and R9 gables

for name, outside, external in (
    ("exterior", lime, True),
    ("jeonju lime gable", lime, True),
    ("interior", lime, False),
    ("partition-panel", lime, False),
):
    layers = [(outside, 0.02), (earth, 0.10), (lime, 0.02)]
    psets = {"Pset_WallCommon": {"IsExternal": external, "LoadBearing": False}}
    add_layered("IfcWallType", name, layers, "SOLIDWALL", psets)
psets = {"Pset_WallCommon": {"IsExternal": True, "LoadBearing": False}}
layers = [(brick, 0.09), (earth, 0.05)]
add_layered("IfcWallType", "jeonju brick gable", layers, "SOLIDWALL", psets)
add_layered("IfcWallType", "jeonju yard wall", [(brick, 0.2)], "SOLIDWALL", psets)

# R4 the tile roof on an earth bed, inside first. The rafters are under it, the cover
# tiles are on top

psets = {"Pset_RoofCommon": {"IsExternal": True, "LoadBearing": False}}
layers = [(boards, 0.03), (earth, 0.12), (tile, 0.06)]
add_layered("IfcRoofType", "pitched-roof", layers, "FREEFORM", psets)
layers = [(boards, 0.03), (tin, 0.01)]
add_layered("IfcRoofType", "flat-roof", layers, "FLAT_ROOF", psets)


def half_round(radius, base, n=8):
    points = [
        (radius * math.cos(math.pi * i / n), radius * math.sin(math.pi * i / n))
        for i in range(n + 1)
    ]
    return [(radius, base)] + points + [(-radius, base)]


add_moulding("IfcCoveringType", "jeonju cover tile", tile, half_round(0.07, -0.03))
ridge = [(-0.15, 0.1), (0.15, 0.1), (0.13, 0.42)]
ridge += [(0.08 * math.cos(a), 0.42 + 0.08 * math.sin(a)) for a in (0.5, 1.2, 1.9, 2.6)]
add_moulding("IfcCoveringType", "jeonju ridge tiles", tile, ridge + [(-0.13, 0.42)])
# lower ones on the hips and near the edge of a gable, and a board under this edge
slope = [(-0.11, 0.1), (0.11, 0.1), (0.1, 0.34)]
slope += [(0.07 * math.cos(a), 0.34 + 0.07 * math.sin(a)) for a in (0.5, 1.2, 1.9, 2.6)]
add_moulding("IfcCoveringType", "jeonju hip tiles", tile, slope + [(-0.1, 0.34)])
board = rectangle(-0.02, -0.2, 0.02, 0.17)
add_moulding("IfcCoveringType", "jeonju verge board", pine, board)

# floors, I1 on the ground is massive and I2 is boards on joists

ground = {"Pset_SlabCommon": {"IsExternal": False, "LoadBearing": True}}
layers = [(jangpan, 0.01), (earth, 0.09), (granite, 0.15)]
add_layered("IfcSlabType", "jeonju ondol", layers, "BASESLAB", ground)
layers = [(paving, 0.03), (granite, 0.15)]
add_layered("IfcSlabType", "jeonju tiled floor", layers, "BASESLAB", ground)
loose = {"Pset_SlabCommon": {"LoadBearing": False}}
add_layered("IfcSlabType", "jeonju boards", [(boards, 0.03)], "FLOOR", loose)
add_layered("IfcSlabType", "jeonju madang", [(sand, 0.1)], "BASESLAB", loose)
layers = [(boards, 0.03), (pine, 0.15)]
psets = {"Pset_SlabCommon": {"LoadBearing": True}}
add_layered("IfcSlabType", "stair-floor", layers, "FLOOR", psets)
for name, floor in (
    ("bedroom-floor", jangpan),
    ("living-floor", jangpan),
    ("circulation-floor", boards),
    ("stair-floor", boards),
    ("retail-floor", paving),
    ("kitchen-floor", paving),
    ("toilet-floor", paving),
):
    add_layered("IfcCoveringType", name, [(floor, 0.01)], "FLOORING")

# I5 a flat papered ceiling below the rafters

loose = {"Pset_CoveringCommon": {"LoadBearing": False}}
layers = [(paper, 0.005), (boards, 0.015)]
add_layered("IfcCoveringType", "ceiling-vault", layers, "CEILING", loose)
add_layered("IfcCoveringType", "ceiling-soffit", [(boards, 0.02)], "CEILING", loose)

# G2 the raised base and W4 infill under the sill. The ground is 0.6 below the floor

add_moulding(
    "IfcCoveringType",
    "jeonju gidan",
    granite,
    [(-0.1, GROUND), (0.75, GROUND), (0.75, -0.25), (-0.1, -0.25)],
)
add_moulding(
    "IfcCoveringType",
    "jeonju gidan narrow",
    granite,
    [(-0.1, GROUND), (0.25, GROUND), (0.25, -0.25), (-0.1, -0.25)],
)
add_moulding(
    "IfcCoveringType",
    "jeonju gomagi",
    rubble,
    [(-OUT, -0.25), (OUT, -0.25), (OUT, -0.12), (-OUT, -0.12)],
)
add_moulding(
    "IfcCoveringType",
    "jeonju gomagi deep",
    rubble,
    [(-OUT, GROUND), (OUT, GROUND), (OUT, -0.12), (-OUT, -0.12)],
)

# W3 brick facing of the lower part of a street wall

add_moulding(
    "IfcCoveringType",
    "jeonju hwabangbyeok",
    brick,
    [(OUT, -0.25), (0.2, -0.25), (0.2, 1.1), (OUT, 1.16)],
)

# a tiled cap for a yard wall, the origin is the top of the wall

add_moulding(
    "IfcCoveringType",
    "jeonju wall cap",
    tile,
    [(-0.24, 0.0), (0.24, 0.0), (0.24, 0.04), (0.06, 0.16), (0.06, 0.22)]
    + [(-0.06, 0.22), (-0.06, 0.16), (-0.24, 0.04)],
)

# stairs

add_stair(
    "stair",
    (boards, 0.04),
    (pine, 0.12),
    pine,
    HANDRAIL,
    pine,
    rectangle(-0.015, -0.015, 0.015, 0.015),
)

# doors and windows

FRAME = 0.05
STILE = 0.045
Y = 0.045


def lattice(outline, bars, y=Y + 0.008, depth=0.014):
    """Bars across an opening as one solid, 'bars' are rectangles. The edge is let into
    the frame around it"""
    inside = Polygon(outline)
    gaps = inside.difference(unary_union([Polygon(rectangle(*bar)) for bar in bars]))
    holes = [
        list(gap.exterior.coords)[:-1]
        for gap in getattr(gaps, "geoms", [gaps])
        if gap.area > 0.00001
    ]
    edge = inside.buffer(0.01, join_style="mitre")
    return solid(list(edge.exterior.coords)[:-1], y, depth, pine, holes)


def ttisal(x0, z0, x1, z1):
    """O1 close vertical bars with bands of horizontal ones, and O7 paper behind"""
    inner = (x0 + STILE, z0 + STILE, x1 - STILE, z1 - STILE)
    items = [solid(rectangle(x0, z0, x1, z1), Y, 0.035, pine, [rectangle(*inner)])]
    items.append(solid(rectangle(*inner), Y + 0.022, 0.004, paper))
    width, height = inner[2] - inner[0], inner[3] - inner[1]
    count = max(3, round(width / 0.075))
    bars = []
    for i in range(1, count):
        x = inner[0] + width * i / count
        bars.append((x - 0.006, inner[1], x + 0.006, inner[3]))
    pitch = width / count * 0.8
    bands = [(inner[1], 1, 3), (inner[3], -1, 3)]
    if height > 0.8:
        bands.append(((inner[1] + inner[3]) / 2 - 2 * pitch, 1, 5))
    for start_z, step, rows in bands:
        for i in range(rows):
            offset = i if rows == 5 else i + 1
            z = start_z + step * offset * pitch
            bars.append((inner[0], z - 0.006, inner[2], z + 0.006))
    items.append(lattice(rectangle(*inner), bars))
    return items


def boarded(x0, z0, x1, z1, studs=()):
    """O6 a leaf of vertical boards, studs are heights of rows of nails"""
    items = [solid(rectangle(x0, z0, x1, z1), Y + 0.015, 0.02, pine)]
    count = max(2, round((x1 - x0) / 0.15))
    pitch = (x1 - x0) / count
    for i in range(count):
        a = x0 + i * pitch
        board = rectangle(a + 0.003, z0, a + pitch - 0.003, z1)
        items.append(solid(board, Y, 0.02, pine))
        for z in studs:
            x = a + pitch / 2
            nail = rectangle(x - 0.018, z - 0.018, x + 0.018, z + 0.018)
            items.append(solid(nail, Y - 0.014, 0.016, iron))
    return items


def panel(x0, z0, x1, z1):
    """A framed board under a lattice"""
    inner = rectangle(x0 + STILE, z0 + STILE, x1 - STILE, z1 - STILE)
    return [
        solid(rectangle(x0, z0, x1, z1), Y, 0.035, pine, [inner]),
        solid(inner, Y + 0.012, 0.012, boards),
    ]


def glazed(x0, z0, x1, z1):
    """O5 small panes in a timber frame"""
    inner = (x0 + STILE, z0 + STILE, x1 - STILE, z1 - STILE)
    items = [solid(rectangle(x0, z0, x1, z1), Y, 0.035, pine, [rectangle(*inner)])]
    items.append(solid(rectangle(*inner), Y + 0.015, 0.004, glass))
    middle = (inner[0] + inner[2]) / 2
    bars = [(middle - 0.008, inner[1], middle + 0.008, inner[3])]
    rows = max(2, round((inner[3] - inner[1]) / 0.32))
    for i in range(1, rows):
        z = inner[1] + (inner[3] - inner[1]) * i / rows
        bars.append((inner[0], z - 0.008, inner[2], z + 0.008))
    items.append(lattice(rectangle(*inner), bars))
    return items


def bulbalgi(x0, z0, x1, z1):
    """O3 a papered leaf with an octagonal light panel of square lattice"""
    middle, centre = (x0 + x1) / 2, z0 + (z1 - z0) * 0.58
    radius = min(0.3, (x1 - x0) / 2 - 0.08)
    eight = polygon(middle, centre, radius, 8, 0.5)
    outer = polygon(middle, centre, radius + 0.03, 8, 0.5)
    edge = rectangle(x0 + STILE, z0 + STILE, x1 - STILE, z1 - STILE)
    items = [solid(rectangle(x0, z0, x1, z1), Y, 0.035, pine, [edge])]
    items.append(solid(edge, Y + 0.008, 0.02, paper, [eight]))
    items.append(solid(outer, Y + 0.002, 0.032, pine, [eight]))
    items.append(solid(eight, Y + 0.018, 0.003, paper))
    half = radius * math.cos(math.pi / 8)
    bars = []
    for i in range(1, 6):
        offset = -half + half * i / 3
        x, z = middle + offset, centre + offset
        bars.append((x - 0.005, centre - radius, x + 0.005, centre + radius))
        bars.append((middle - radius, z - 0.005, middle + radius, z + 0.005))
    items.append(lattice(eight, bars))
    return items


def split(width, leaves):
    """Left and right of each leaf"""
    pitch = (width - 2 * FRAME) / leaves
    return [
        (FRAME + i * pitch + 0.002, FRAME + (i + 1) * pitch - 0.002)
        for i in range(leaves)
    ]


def size_name(name, width, height):
    return f"jeonju_{name}_{int(round(width * 1000))}x{int(round(height * 1000))}"


WIDE = ((1.8, 4), (1.2, 2), (0.9, 2), (0.6, 1))

for height in (1.5, 1.2, 0.9, 0.6, 0.45):
    for width, leaves in WIDE:
        hole = rectangle(FRAME, FRAME, width - FRAME, height - FRAME)
        items = [solid(rectangle(0, 0, width, height), -0.01, 0.16, pine, [hole])]
        for x0, x1 in split(width, leaves):
            items += ttisal(x0, FRAME, x1, height - FRAME)
        name = size_name("ttisal", width, height)
        add_opening_type("IfcWindowType", name, pine, items)

DOORS = (2.3, 2.1, 1.9, 1.8)


def door_frame(width, height, y0=-0.01, depth=0.16):
    outline = rectangle(0.0, 0.0, width, height)
    outline = doorway(outline, FRAME, width - FRAME, height - FRAME)
    return solid(outline, y0, depth, pine)


def step_stone(width):
    """G8 on the raised base, in front of the door"""
    return solid(rectangle(-0.05, -0.25, width + 0.05, -0.1), -0.45, 0.42, granite)


for height in DOORS:
    top = height - FRAME
    for width, leaves in WIDE[1:3] + ((0.75, 1),):
        items = [door_frame(width, height), step_stone(width)]
        for x0, x1 in split(width, leaves):
            items += panel(x0, 0.01, x1, 0.4)
            items += ttisal(x0, 0.4, x1, top)
        add_opening_type(
            "IfcDoorType", size_name("ttisal_door", width, height), pine, items
        )
    for width, leaves in WIDE[0:3]:
        items = [door_frame(width, height), step_stone(width)]
        for x0, x1 in split(width, leaves):
            items += panel(x0, 0.01, x1, 0.4)
            items += glazed(x0, 0.4, x1, top)
        add_opening_type("IfcDoorType", size_name("bunhap", width, height), pine, items)
    for width, leaves in ((1.2, 2), (0.9, 1)):
        items = [door_frame(width, height), step_stone(width)]
        for x0, x1 in split(width, leaves):
            items += boarded(x0, 0.01, x1, top, (0.35, top - 0.3))
        add_opening_type("IfcDoorType", size_name("panmun", width, height), pine, items)
    # the front door has a step up to the raised base as well
    items = [door_frame(1.2, height), step_stone(1.2)]
    items.append(solid(rectangle(-0.2, GROUND, 1.4, -0.42), -1.03, 0.35, granite))
    for x0, x1 in split(1.2, 2):
        items += boarded(x0, 0.01, x1, top, (0.35, 1.05, top - 0.3))
    add_opening_type("IfcDoorType", size_name("front", 1.2, height), pine, items)
    # inside, these are drawn on a wall of the same thickness
    for width, leaves in ((1.6, 2), (0.8, 1)):
        items = [door_frame(width, height)]
        for x0, x1 in split(width, leaves):
            items += bulbalgi(x0, 0.01, x1, top)
        add_opening_type(
            "IfcDoorType", size_name("bulbalgi", width, height), pine, items
        )
    items = [door_frame(0.8, height)]
    for x0, x1 in split(0.8, 1):
        items += panel(x0, 0.01, x1, 0.4)
        items += ttisal(x0, 0.4, x1, top)
    add_opening_type("IfcDoorType", size_name("inside", 0.8, height), pine, items)

# T1 a gate in a yard wall 1.85 high, it has its own roof higher than the wall

for width in (1.8, 1.2):
    height, thick = 1.8, 0.2
    items = [door_frame(width, height, 0.02, 0.16)]
    for x in (-0.2, width):
        items.append(solid(rectangle(x, -0.1, x + 0.2, 2.2), 0.0, thick, pine))
    items.append(solid(rectangle(-0.4, 2.2, width + 0.4, 2.36), 0.02, 0.16, pine))
    items.append(solid(rectangle(0, height, width, 2.2), 0.09, 0.03, boards))
    items.append(solid(rectangle(-0.2, -0.1, width + 0.2, 0.0), -0.05, 0.3, granite))
    for x0, x1 in split(width, 2):
        items += boarded(x0, 0.01, x1, height - FRAME, (0.3, 0.9, 1.5))
    middle, reach, x0 = thick / 2, 0.6, -0.5
    length = width + 1.0
    for side in (-1, 1):
        eaves = middle + side * reach
        slope = [(eaves, 2.24), (middle, 2.6), (middle, 2.72), (eaves, 2.36)]
        items.append(across(slope, x0, length, tile))
        slope = [(eaves, 2.2), (middle, 2.56), (middle, 2.6), (eaves, 2.24)]
        items.append(across(slope, x0 + 0.03, length - 0.06, boards))
        # cover tiles
        count = round(length / 0.28)
        for i in range(count + 1):
            x = x0 + 0.05 + (length - 0.1) * i / count
            rib = [(eaves, 2.35), (middle, 2.71), (middle, 2.77), (eaves, 2.41)]
            items.append(across(rib, x - 0.05, 0.1, tile))
    top = rectangle(middle - 0.09, 2.6, middle + 0.09, 2.92)
    items.append(across(top, x0 - 0.03, length + 0.06, tile))
    add_opening_type("IfcDoorType", size_name("gate", width, height), pine, items)

finish("jeonju")
result = len(types)
