"""The library of the 'sheffield' style, see share/sheffield/README.md

Codes such as O3 are elements of the Sheffield form language.
"""

start("Homemaker sheffield")

BRICK = {"young": 5.0e9, "poisson": 0.2, "density": 1900}
STONE = {"young": 15.0e9, "poisson": 0.25, "density": 2300}
WOOD = {"young": 11.0e9, "poisson": 0.3, "density": 420}

red_brick = Material("Sheffield red brick", (0.60, 0.27, 0.19), **BRICK)
common_brick = Material("Sheffield common brick", (0.66, 0.40, 0.30), **BRICK)
rubbed_brick = Material("Sheffield rubbed brick", (0.74, 0.34, 0.21))
mortar = Material("Sheffield lime mortar", (0.80, 0.76, 0.68))
gritstone = Material("Sheffield gritstone", (0.68, 0.62, 0.49), **STONE)
ashlar = Material("Sheffield ashlar", (0.80, 0.75, 0.61), **STONE)
terracotta = Material("Sheffield terracotta", (0.72, 0.45, 0.30), density=1900)
flags = Material("Sheffield York stone flags", (0.64, 0.60, 0.51), density=2300)
setts = Material("Sheffield sandstone setts", (0.52, 0.49, 0.43), density=2300)
slate = Material("Welsh slate", (0.33, 0.37, 0.44), density=2700)
lead = Material("Sheffield lead", (0.55, 0.57, 0.60), density=11300)
plaster = Material("Sheffield lime plaster", (0.92, 0.89, 0.82), density=1200)
wool = Material("Sheffield insulation", (0.85, 0.80, 0.55), density=50)
boards = Material("Sheffield floorboards", (0.66, 0.47, 0.29), density=450)
oak = Material("Sheffield oak", (0.50, 0.36, 0.22), **WOOD)
white = Material("Sheffield white paint", (0.93, 0.92, 0.87), density=450)
green = Material("Sheffield green paint", (0.13, 0.27, 0.20), density=450)
iron = Material("Sheffield cast iron", (0.13, 0.13, 0.14), density=7200)
glass = Material("Sheffield glass", (0.35, 0.45, 0.50), transparency=0.3, density=2500)

# joinery

REVEAL = 0.1
FRAME = 0.05


def bars(x0, z0, x1, z1, columns, rows, y, material, size=0.02):
    """Glazing bars and a sheet of glass"""
    items = [solid(rectangle(x0, z0, x1, z1), y + 0.012, 0.006, glass)]
    for i in range(1, columns):
        x = x0 + (x1 - x0) * i / columns
        outline = rectangle(x - size / 2, z0, x + size / 2, z1)
        items.append(solid(outline, y, 0.03, material))
    for i in range(1, rows):
        z = z0 + (z1 - z0) * i / rows
        outline = rectangle(x0, z - size / 2, x1, z + size / 2)
        items.append(solid(outline, y, 0.03, material))
    return items


def light(x0, z0, x1, z1, columns, rows, y, material, stile=0.045):
    """A glazed sash or casement"""
    inner = (x0 + stile, z0 + stile, x1 - stile, z1 - stile)
    items = [solid(rectangle(x0, z0, x1, z1), y, 0.035, material, [rectangle(*inner)])]
    return items + bars(*inner, columns, rows, y + 0.003, material)


def frame(outline, hole, material=white):
    return solid(outline, REVEAL, 0.1, material, [hole])


def cill(width, material=gritstone):
    """Projecting stone sill (O5)"""
    return solid(rectangle(-0.1, -0.15, width + 0.1, 0.0), -0.05, 0.2, material)


def step(width):
    return solid(rectangle(-0.1, -0.12, width + 0.1, 0.0), -0.2, 0.4, gritstone)


# heads, these are above the opening, see 'above' in families.yml


def wedge_lintel(width, top):
    """O5 incised stone lintel with a keystone"""
    height, splay, key = 0.22, 0.1, 0.09
    middle = width / 2
    items = [
        solid(
            [
                (0.0, top),
                (width, top),
                (width + splay, top + height),
                (-splay, top + height),
            ],
            -0.006,
            0.11,
            ashlar,
        )
    ]
    for side in (-1, 1):
        lower = [(middle + side * key, top), (middle + side * width / 2, top)]
        upper = [
            (middle + side * (key + 0.02), top + height),
            (middle + side * (width / 2 + splay), top + height),
        ]
        items += voussoirs(lower, upper, 3, -0.014, 0.01, ashlar, joint=0.008)
    outline = [
        (middle - key + 0.004, top),
        (middle + key - 0.004, top),
        (middle + key + 0.016, top + height + 0.03),
        (middle - key - 0.016, top + height + 0.03),
    ]
    return items + [solid(outline, -0.035, 0.14, ashlar)]


def gauged_arch(width, top):
    """O7 flat arch of rubbed brick"""
    height, splay = 0.225, 0.09
    lower = [(0.0, top), (width, top)]
    upper = [(-splay, top + height), (width + splay, top + height)]
    items = [solid(lower + upper[::-1], -0.003, 0.11, mortar)]
    count = 2 * round(width / 0.15) + 1
    return items + voussoirs(lower, upper, count, -0.008, 0.01, rubbed_brick)


def segmental_arch(width, top, rise, material=red_brick, ring=0.225, size=0.08, y=0.0):
    """O7 arch following a segmental head"""
    lower = arc(width, top, rise)
    # the ring has the same centre
    radius = (width * width / 4 + rise * rise) / (2 * rise)
    centre = (width / 2, top - radius)
    upper = [
        tuple(centre[k] + (p[k] - centre[k]) * (radius + ring) / radius for k in (0, 1))
        for p in lower
    ]
    items = [solid(lower + upper[::-1], y - 0.003, 0.11, mortar)]
    count = 2 * round(width / size / 2) + 1
    return items + voussoirs(lower, upper, count, y - 0.01, 0.012, material, 0.006)


# O3 sashes, six over six


def sash(name, width, height, head):
    inner = (FRAME, FRAME, width - FRAME, height - FRAME)
    items = [frame(rectangle(0.0, 0.0, width, height), rectangle(*inner))]
    middle = height / 2
    rows = 2 if height > 1.3 else 1
    items += light(
        inner[0], middle - 0.02, inner[2], inner[3], 3, rows, REVEAL + 0.015, white
    )
    items += light(
        inner[0], inner[1], inner[2], middle + 0.02, 3, rows, REVEAL + 0.055, white
    )
    items += [cill(width)] + head(width, height)
    add_opening_type("IfcWindowType", name, white, items)


for height in (2.4, 2.1, 1.8, 1.5, 1.2, 0.9):
    for width in (0.95, 0.7):
        size = f"{int(width * 1000)}x{int(height * 1000)}"
        sash("sheffield_sash_lintel_" + size, width, height, wedge_lintel)
        sash("sheffield_sash_brick_" + size, width, height, gauged_arch)

# O4 workshop casements, with M1 iron corner straps


def straps(x0, z0, x1, z1, y, length=0.13, size=0.025):
    items = []
    for x, dx in ((x0, 1), (x1, -1)):
        for z, dz in ((z0, 1), (z1, -1)):
            ends = sorted((x + dx * 0.008, x + dx * length))
            sides = sorted((z + dz * 0.01, z + dz * (0.01 + size)))
            outline = rectangle(ends[0], sides[0], ends[1], sides[1])
            items.append(solid(outline, y - 0.004, 0.006, iron))
            ends = sorted((z + dz * 0.01, z + dz * length))
            sides = sorted((x + dx * 0.008, x + dx * (0.008 + size)))
            outline = rectangle(sides[0], ends[0], sides[1], ends[1])
            items.append(solid(outline, y - 0.004, 0.006, iron))
    return items


def casement(name, width, height, lights, rise):
    outline = arched(width, height, rise)
    spring = height - rise
    top = spring - 0.03
    # the frame is solid above the lights
    hole = rectangle(FRAME, FRAME, width - FRAME, top)
    items = [frame(outline, hole)]
    pitch = (width - FRAME) / lights
    y = REVEAL + 0.02
    for i in range(lights):
        x0 = FRAME + i * pitch
        x1 = x0 + pitch - FRAME
        if i > 0:
            mullion = rectangle(x0 - FRAME, FRAME, x0, top)
            items.append(solid(mullion, REVEAL, 0.1, white))
        rows = max(2, round((top - FRAME) / 0.32))
        items += light(x0, FRAME, x1, top, 2, rows, y, white, stile=0.04)
        items += straps(x0, FRAME, x1, top, y)
    items += [cill(width)] + segmental_arch(width, height, rise)
    add_opening_type("IfcWindowType", name, white, items, hole=outline)


for height in (2.1, 1.8, 1.5, 1.2, 0.9):
    for width, lights in ((1.6, 3), (1.1, 2)):
        size = f"{int(width * 1000)}x{int(height * 1000)}"
        casement("sheffield_casement_" + size, width, height, lights, 0.1 * width)

# doors, y is where the outside of the leaf is


def panelled_leaf(x0, x1, top, material, y=REVEAL + 0.03):
    """Six panels"""
    width = x1 - x0
    stile, middle = 0.1, x0 + width / 2
    holes = []
    for z0, z1 in ((0.2, 0.72), (0.9, top - 0.52), (top - 0.42, top - 0.1)):
        for a, b in ((x0 + stile, middle - 0.045), (middle + 0.045, x1 - stile)):
            holes.append(rectangle(a, z0, b, z1))
    items = [solid(rectangle(x0, 0.01, x1, top), y, 0.045, material, holes)]
    items.append(
        solid(
            rectangle(x0 + 0.05, 0.05, x1 - 0.05, top - 0.05),
            y + 0.015,
            0.015,
            material,
        )
    )
    knob = rectangle(x1 - 0.07, 1.0, x1 - 0.03, 1.04)
    return items + [solid(knob, y - 0.04, 0.05, iron)]


def plank_leaf(x0, x1, top, material, y=REVEAL + 0.03):
    """O10 planks, with iron strap hinges"""
    count = max(4, round((x1 - x0) / 0.15))
    pitch = (x1 - x0) / count
    items = [solid(rectangle(x0, 0.01, x1, top), y + 0.012, 0.03, material)]
    for i in range(count):
        a = x0 + i * pitch
        outline = rectangle(a + 0.004, 0.01, a + pitch - 0.004, top)
        items.append(solid(outline, y, 0.02, material))
    for z in (0.3, top - 0.35):
        strap = rectangle(x0, z, x0 + (x1 - x0) * 0.8, z + 0.05)
        items.append(solid(strap, y - 0.006, 0.01, iron))
    return items


def door_frame(width, height, top):
    """Frame, and a light over the door if there is room"""
    outline = rectangle(0.0, 0.0, width, height)
    outline = doorway(outline, FRAME, width - FRAME, height - FRAME)
    items = [solid(outline, REVEAL, 0.1, white)]
    if height - top > 0.2:
        outline = rectangle(FRAME, top, width - FRAME, top + 0.06)
        items.append(solid(outline, REVEAL, 0.1, white))
        columns = max(3, round(width / 0.25))
        y = REVEAL + 0.03
        items += bars(
            FRAME, top + 0.06, width - FRAME, height - FRAME, columns, 1, y, white
        )
    return items


def doorcase(width, height, pediment):
    """OP1 Classical doorcase in ashlar"""
    items = []
    for x in (-0.2, width + 0.02):
        items.append(solid(rectangle(x, 0.0, x + 0.18, height), -0.06, 0.1, ashlar))
        base = rectangle(x - 0.015, 0.0, x + 0.195, 0.22)
        items.append(solid(base, -0.08, 0.1, ashlar))
        cap = rectangle(x - 0.015, height - 0.06, x + 0.195, height)
        items.append(solid(cap, -0.08, 0.1, ashlar))
    left, right = -0.2, width + 0.2
    items.append(
        solid(rectangle(left, height, right, height + 0.17), -0.065, 0.11, ashlar)
    )
    cornice = rectangle(left - 0.06, height + 0.17, right + 0.06, height + 0.23)
    items.append(solid(cornice, -0.14, 0.18, ashlar))
    if pediment:
        base, apex = height + 0.23, height + 0.51
        middle = width / 2
        outer = [(left - 0.06, base), (right + 0.06, base), (middle, apex)]
        inner = [
            (left + 0.16, base + 0.03),
            (right - 0.16, base + 0.03),
            (middle, apex - 0.07),
        ]
        items.append(solid(outer, -0.14, 0.18, ashlar, [inner]))
        items.append(solid(inner, -0.07, 0.11, ashlar))
    return items


def door(name, width, height, leaf, material, surround, leaves=1):
    top = 2.02 if height < 2.3 else 2.0
    items = [step(width)] + door_frame(width, height, top)
    pitch = (width - 2 * FRAME) / leaves
    for i in range(leaves):
        x0 = FRAME + i * pitch
        items += leaf(x0 + 0.003, x0 + pitch - 0.003, top, material)
    add_opening_type("IfcDoorType", name, material, items + surround)


W = 0.95
for height, pediment in ((2.55, True), (2.4, False), (2.1, True), (2.1, False)):
    name = f"sheffield_door_case_{int(height * 1000)}" + ("_pediment" * pediment)
    door(name, W, height, panelled_leaf, green, doorcase(W, height, pediment))
for height in (2.4, 2.1):
    size = int(height * 1000)
    name = f"sheffield_door_lintel_{size}"
    door(name, W, height, panelled_leaf, green, wedge_lintel(W, height))
    name = f"sheffield_door_plank_{size}"
    door(name, W, height, plank_leaf, green, gauged_arch(W, height))
    name = f"sheffield_door_plank_double_{size}"
    door(name, 1.5, height, plank_leaf, green, gauged_arch(1.5, height), leaves=2)

# O9 carriage archway, open, the narrow one is a gennel


def archway(name, width, height):
    rise = width / 2 if width < 1.5 else 0.55
    outline = arched(width, height, rise)
    spring = height - rise
    items = segmental_arch(width, height, rise, ashlar, ring=0.3, size=0.3, y=-0.02)
    middle = width / 2
    key = [
        (middle - 0.09, height - 0.02),
        (middle + 0.09, height - 0.02),
        (middle + 0.13, height + 0.33),
        (middle - 0.13, height + 0.33),
    ]
    items.append(solid(key, -0.07, 0.17, ashlar))
    # quoins, long and short
    count = round(spring / 0.3)
    for i in range(count):
        z0, z1 = i * spring / count, (i + 1) * spring / count - 0.008
        size = 0.4 if i % 2 else 0.25
        for x0, x1 in ((-size, 0.0), (width, width + size)):
            items.append(solid(rectangle(x0, z0, x1, z1), -0.03, 0.13, ashlar))
    items.append(solid(rectangle(0.0, -0.1, width, 0.0), 0.0, 0.33, setts))
    add_opening_type("IfcDoorType", name, ashlar, items, hole=outline)


for height in (2.65, 2.3):
    for width in (2.7, 2.1, 1.2):
        size = f"{int(width * 1000)}x{int(height * 1000)}"
        archway("sheffield_archway_" + size, width, height)

# O12 shop window, multi-paned, with a door in the middle


def shopfront(name, width, height=2.5):
    post, fascia = 0.16, 2.08
    middle = width / 2
    door_left, door_right = middle - 0.5, middle + 0.5
    items = [step(width)]
    # pilasters stand on stone blocks, wood doesn't touch the ground
    for x in (0.0, width - post):
        items.append(solid(rectangle(x, 0.2, x + post, height), -0.03, 0.2, green))
        items.append(
            solid(
                rectangle(x - 0.01, 0.0, x + post + 0.01, 0.2), -0.04, 0.22, gritstone
            )
        )
    items.append(solid(rectangle(post, fascia, width - post, height), 0.0, 0.15, green))
    cornice = rectangle(-0.06, height - 0.07, width + 0.06, height)
    items.append(solid(cornice, -0.15, 0.2, green))
    for x0, x1 in ((post, door_left), (door_right, width - post)):
        items.append(solid(rectangle(x0, 0.0, x1, 0.2), 0.02, 0.15, gritstone))
        items.append(solid(rectangle(x0, 0.2, x1, 0.55), 0.03, 0.1, green))
        items.append(solid(rectangle(x0, 0.55, x1, 0.6), -0.01, 0.15, green))
        columns = max(2, round((x1 - x0) / 0.33))
        items += light(x0, 0.6, x1, fascia, columns, 4, 0.05, green)
    for x in (door_left, door_right - FRAME):
        items.append(solid(rectangle(x, 0.0, x + FRAME, fascia), 0.03, 0.1, green))
    x0, x1 = door_left + FRAME, door_right - FRAME
    items.append(solid(rectangle(x0, 0.01, x1, 0.8), 0.06, 0.04, green))
    items += light(x0, 0.8, x1, fascia, 3, 3, 0.06, green, stile=0.08)
    add_opening_type("IfcDoorType", name, green, items)


for width in (5.0, 3.98, 2.96):
    shopfront(f"sheffield_shopfront_{int(width * 1000)}", width)

# walls, W6 red brick and W7 common brick


def wall_psets(external, bearing=True):
    return {"Pset_WallCommon": {"IsExternal": external, "LoadBearing": bearing}}


for name, brick in (("exterior", red_brick), ("works exterior", common_brick)):
    layers = [(brick, 0.3), (plaster, 0.03)]
    add_layered("IfcWallType", name, layers, "SOLIDWALL", wall_psets(True))
add_layered(
    "IfcWallType",
    "wall-panel",
    [(red_brick, 0.3), (plaster, 0.03)],
    "SOLIDWALL",
    wall_psets(True),
)
add_layered(
    "IfcWallType",
    "yard wall",
    [(red_brick, 0.33)],
    "SOLIDWALL",
    wall_psets(True),
)
add_layered(
    "IfcWallType",
    "interior",
    [(plaster, 0.025), (red_brick, 0.11), (plaster, 0.025)],
    "SOLIDWALL",
    wall_psets(False),
)

# roofs, R2 Welsh slate. N1 has no flat roofs, but part of a building can have one

for name, covering, thickness, kind in (
    ("pitched-roof", slate, 0.05, "FREEFORM"),
    ("flat-roof", lead, 0.03, "FLAT_ROOF"),
):
    depth = {"pitched-roof": 0.1, "flat-roof": 0.2}[name]
    add_layered(
        "IfcRoofType",
        name,
        [(plaster, 0.03), (wool, depth), (covering, thickness)],
        kind,
        {"Pset_RoofCommon": {"IsExternal": True, "LoadBearing": True}},
    )

# floor finishes, boards upstairs and in living rooms, G4 flags and G3 setts

for name, floor, thickness in (
    ("bedroom-floor", boards, 0.02),
    ("living-floor", boards, 0.02),
    ("circulation-floor", flags, 0.02),
    ("kitchen-floor", flags, 0.02),
    ("retail-floor", boards, 0.02),
    ("stair-floor", flags, 0.02),
    ("toilet-floor", flags, 0.02),
    ("outside-floor", setts, 0.02),
    ("sahn-floor", flags, 0.02),
):
    add_layered("IfcCoveringType", name, [(floor, thickness)], "FLOORING")

# stairs, painted softwood with stick balusters in a house, stone and iron in a works

add_stair(
    "stair",
    (boards, 0.03),
    (white, 0.17),
    oak,
    HANDRAIL,
    white,
    rectangle(-0.011, -0.011, 0.011, 0.011),
)
add_stair(
    "works stair",
    (flags, 0.05),
    (gritstone, 0.15),
    iron,
    FLAT_RAIL,
    iron,
    polygon(0.0, 0.0, 0.009, 8, 0.5),
)

# mouldings

add_moulding(
    "IfcCoveringType",
    "sheffield_plinth",
    gritstone,
    [(0.25, 0.0), (0.3, 0.0), (0.3, 0.3), (0.25, 0.35)],
)
# a corbelled brick eaves with an iron gutter on it
add_moulding(
    "IfcCoveringType",
    "eaves_corona",
    red_brick,
    [
        (0.25, -0.2),
        (0.29, -0.2),
        (0.29, -0.125),
        (0.33, -0.125),
        (0.33, -0.05),
        (0.37, -0.05),
        (0.37, 0.0),
        (0.25, 0.0),
    ],
)
add_moulding(
    "IfcPipeSegmentType",
    "eaves_gutter",
    iron,
    [
        (0.37, -0.09),
        (0.46, -0.09),
        (0.49, -0.06),
        (0.49, 0.01),
        (0.475, 0.01),
        (0.475, -0.05),
        (0.45, -0.075),
        (0.385, -0.075),
        (0.385, 0.01),
        (0.37, 0.01),
    ],
)
add_moulding(
    "IfcCoveringType", "eaves_tiles", slate, [(0.25, 0.0), (0.0, 0.0), (0.0, 0.104)]
)
add_moulding(
    "IfcWallType",
    "parapet",
    red_brick,
    [
        (0.25, 0.0),
        (0.25, 0.795),
        (0.03, 0.795),
        (0.03, 0.02),
        (-0.08, 0.02),
        (-0.08, 0.0),
    ],
)
add_moulding(
    "IfcCoveringType",
    "coping",
    ashlar,
    [(0.3, 0.795), (0.3, 0.86), (0.14, 0.9), (-0.02, 0.86), (-0.02, 0.795)],
)
add_moulding(
    "IfcCoveringType",
    "crown",
    ashlar,
    [(0.25, -0.12), (0.28, -0.12), (0.32, -0.05), (0.32, 0.0), (0.25, 0.0)],
)

# R2 slates carried over a brick gable, clay ridge and hip tiles, and lead valleys

add_moulding(
    "IfcCoveringType",
    "sheffield_verge",
    slate,
    [(0.29, 0.02), (0.29, 0.12), (-0.02, 0.12), (-0.02, 0.0), (0.25, 0.0)],
)
crest = [(-0.15, 0.04), (0.15, 0.04), (0.15, 0.08), (0.03, 0.18), (-0.03, 0.18)]
add_moulding("IfcCoveringType", "sheffield_ridge", terracotta, crest + [(-0.15, 0.08)])
gutter = [(-0.16, 0.205), (0.0, 0.125), (0.16, 0.205), (0.16, 0.22), (0.0, 0.14)]
add_moulding("IfcCoveringType", "sheffield_valley", lead, gutter + [(-0.16, 0.22)])

# T5 oak posts on stone pads, and a beam, for galleries and porches

add_moulding(
    "IfcBeamType",
    "external beam",
    oak,
    [(-0.1, 0.0), (-0.1, -0.3), (0.1, -0.3), (0.1, 0.0)],
)


def post(name, height):
    entity = add_type(
        "IfcColumnType",
        name,
        oak,
        "COLUMN",
        {"Pset_ColumnCommon": {"IsExternal": True, "LoadBearing": True}},
    )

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
        [
            block(0.28, 0.0, 0.2, gritstone),
            block(0.15, 0.2, height, oak),
            block(0.2, height - 0.12, height, oak),
        ],
    )


for size in range(210, 350, 10):
    post(f"column_{size}", size / 100)

# R6 stacks, on a gable. The origin is the top of the gable on the outside face of the
# wall. The tall one is held by iron straps, as at Russell Works. A side wall stack starts
# at the eaves so it is taller, one on a ridge is centred on the wall below


def chimney(name, width, height, brick, pots=0, straps=0, y0=0.03, base=-0.7):
    y1 = y0 + 0.525
    middle = (y0 + y1) / 2
    x = width / 2
    items = [
        upright(rectangle(-x, y0, x, y1), base, height - base, brick),
        # oversailing courses
        upright(
            rectangle(-x - 0.03, y0 - 0.03, x + 0.03, y1 + 0.03), height, 0.075, brick
        ),
        upright(
            rectangle(-x - 0.06, y0 - 0.06, x + 0.06, y1 + 0.06),
            height + 0.075,
            0.15,
            brick,
        ),
    ]
    top = height + 0.225
    for i in range(pots):
        at = width * ((i + 0.5) / pots - 0.5)
        items.append(
            upright(
                polygon(at, middle, 0.13, 8, 0.5),
                top,
                0.4,
                terracotta,
                hole=polygon(at, middle, 0.095, 8, 0.5),
            )
        )
    for i in range(straps):
        z = height * (0.45 + 0.5 * i / max(1, straps - 1)) - 0.1
        outer = rectangle(-x - 0.012, y0 - 0.012, x + 0.012, y1 + 0.012)
        items.append(upright(outer, z, 0.06, iron))
    add_body(add_type("IfcChimneyType", name, brick), items)


chimney("sheffield_chimney", 1.35, 1.2, red_brick, pots=4)
chimney("sheffield_chimney_workshop", 0.8, 3.6, common_brick, straps=3)
chimney("sheffield_chimney_ridge", 1.35, 1.2, red_brick, pots=4, y0=-0.2625)
chimney("sheffield_chimney_side", 0.9, 2.8, red_brick, pots=2, base=-0.2)

# a stack that stands in a yard, as at Butcher Works, on a wider base. The origin is the
# middle of it at ground level


def yard_chimney(name, brick):
    def square(half):
        return rectangle(-half, -half, half, half)

    items = [
        upright(square(0.7), -0.3, 2.7, brick),
        upright(square(0.74), 2.4, 0.15, ashlar),
        upright(square(0.5), 2.55, 8.45, brick),
        upright(square(0.54), 11.0, 0.15, brick),
        upright(square(0.58), 11.15, 0.3, brick, hole=square(0.3)),
    ]
    for z in (4.5, 6.5, 8.5, 10.5):
        items.append(upright(square(0.512), z, 0.08, iron))
    add_body(add_type("IfcChimneyType", name, brick), items)


yard_chimney("sheffield_chimney_yard", common_brick)

# O8 round-headed windows, alternately taller and shorter, metal bars in a wooden frame


def round_headed(name, width, height):
    outline = arched(width, height, width / 2)
    spring = height - width / 2
    inner = [
        (x, max(z, FRAME))
        for x, z in arched(
            width - 2 * FRAME, height - 2 * FRAME, width / 2 - FRAME, FRAME, FRAME
        )
    ]
    items = [frame(outline, inner), solid(inner, REVEAL + 0.05, 0.006, glass)]
    y, size = REVEAL + 0.04, 0.018
    for i in range(1, 4):
        x = FRAME + (width - 2 * FRAME) * i / 4
        offset = abs(x - width / 2)
        top = spring + math.sqrt((width / 2 - FRAME) ** 2 - offset**2)
        items.append(
            solid(rectangle(x - size / 2, FRAME, x + size / 2, top), y, 0.03, iron)
        )
    rows = max(2, round((spring - FRAME) / 0.32))
    for i in range(1, rows + 1):
        z = FRAME + (spring - FRAME) * i / rows
        bar = rectangle(FRAME, z - size / 2, width - FRAME, z + size / 2)
        items.append(solid(bar, y, 0.03, iron))
    items += [cill(width)] + segmental_arch(width, height, width / 2)
    add_opening_type("IfcWindowType", name, white, items, hole=outline)


for height in (2.2, 1.9, 1.6, 1.3):
    round_headed(f"sheffield_round_headed_1100x{int(height * 1000)}", 1.1, height)

# a beam as thick as the wall that stands on it, over the way from a carriageway to a yard

add_moulding(
    "IfcBeamType",
    "bressumer",
    oak,
    [(-0.08, 0.0), (-0.08, -0.32), (0.25, -0.32), (0.25, 0.0)],
)

finish("sheffield")
result = len(types)
