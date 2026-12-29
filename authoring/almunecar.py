"""The library of the 'almunecar' style, see share/almunecar/README.md

Codes such as O4 are elements of the Almuñécar form language. Walls are 0.41m thick,
so the outside face is at 0.33 rather than 0.25.
"""

start("Homemaker almunecar")

OUT = 0.33

lime = Material("Almunecar limewash", (0.95, 0.94, 0.90), density=1600)
almagra = Material("Almunecar almagra limewash", (0.62, 0.22, 0.15), density=1600)
masonry = Material(
    "Almunecar stone and brick masonry",
    (0.70, 0.60, 0.48),
    young=2.0e9,
    poisson=0.2,
    density=2000,
)
brick = Material(
    "Almunecar brick", (0.72, 0.42, 0.30), young=3.0e9, poisson=0.2, density=1800
)
plaster = Material("Almunecar gypsum plaster", (0.95, 0.93, 0.88), density=1200)
wool = Material("Almunecar insulation", (0.85, 0.80, 0.55), density=50)
teja = Material("Almunecar teja arabe", (0.74, 0.43, 0.29), density=1900)
lime_floor = Material("Almunecar lime floor", (0.82, 0.76, 0.66), density=1800)
signinum = Material("Almunecar opus signinum", (0.70, 0.42, 0.34), density=1800)
pebbles = Material("Almunecar pebble paving", (0.60, 0.58, 0.54), density=2200)
stone = Material("Almunecar limestone", (0.80, 0.75, 0.65), density=2400)
timber = Material(
    "Almunecar timber", (0.45, 0.29, 0.17), young=11.0e9, poisson=0.3, density=500
)
iron = Material("Almunecar wrought iron", (0.10, 0.10, 0.11), density=7800)
glass = Material("Almunecar glass", (0.35, 0.45, 0.50), transparency=0.3, density=2500)

REVEAL = 0.2
FRAME = 0.05


def ring(width, height, size, y0, depth, material):
    """O3 a moulded surround, on both sides and over the top"""
    outline = [
        (-size, 0.0),
        (0.0, 0.0),
        (0.0, height),
        (width, height),
        (width, 0.0),
        (width + size, 0.0),
        (width + size, height + size),
        (-size, height + size),
    ]
    return solid(outline, y0, depth, material)


def light(x0, z0, x1, z1, columns, rows, y, stile=0.05):
    """A glazed casement"""
    inner = (x0 + stile, z0 + stile, x1 - stile, z1 - stile)
    items = [solid(rectangle(x0, z0, x1, z1), y, 0.04, timber, [rectangle(*inner)])]
    items.append(solid(rectangle(*inner), y + 0.017, 0.006, glass))
    for i in range(1, columns):
        x = inner[0] + (inner[2] - inner[0]) * i / columns
        bar = rectangle(x - 0.01, inner[1], x + 0.01, inner[3])
        items.append(solid(bar, y + 0.005, 0.03, timber))
    for i in range(1, rows):
        z = inner[1] + (inner[3] - inner[1]) * i / rows
        bar = rectangle(inner[0], z - 0.01, inner[2], z + 0.01)
        items.append(solid(bar, y + 0.005, 0.03, timber))
    return items


def casements(width, height, leaves):
    """A frame filled with casements"""
    hole = rectangle(FRAME, FRAME, width - FRAME, height - FRAME)
    items = [solid(rectangle(0.0, 0.0, width, height), REVEAL, 0.07, timber, [hole])]
    pitch = (width - 2 * FRAME) / leaves
    rows = max(2, round(height / 0.45))
    for i in range(leaves):
        x0 = FRAME + i * pitch
        items += light(x0, FRAME, x0 + pitch, height - FRAME, 1, rows, REVEAL + 0.015)
    return items


def cill(width):
    return solid(rectangle(-0.08, -0.07, width + 0.08, 0.0), -0.06, 0.28, brick)


def lintel(width, height):
    """O1 a timber lintel, bearing on each jamb"""
    outline = rectangle(-0.15, height, width + 0.15, height + 0.14)
    return solid(outline, -0.004, 0.2, timber)


def shutter(x0, x1, z1, y):
    """O5 a boarded leaf, open and flat against the wall"""
    items = [solid(rectangle(x0, 0.0, x1, z1), y + 0.012, 0.02, timber)]
    count = max(3, round((x1 - x0) / 0.12))
    pitch = (x1 - x0) / count
    for i in range(count):
        a = x0 + i * pitch
        board = rectangle(a + 0.003, 0.0, a + pitch - 0.003, z1)
        items.append(solid(board, y + 0.004, 0.01, timber))
    for z in (0.12, z1 - 0.2):
        items.append(solid(rectangle(x0, z, x1, z + 0.08), y - 0.01, 0.016, timber))
    return items


def reja(width, height):
    """O4 a plain wrought iron grille standing in front of the opening, no crosses"""
    left, right, bottom, top = -0.05, width + 0.05, -0.02, height + 0.05
    y, size = -0.1, 0.014
    count = round((right - left) / 0.115)
    items = []
    for i in range(count + 1):
        x = left + (right - left) * i / count
        bar = rectangle(x - size / 2, bottom, x + size / 2, top)
        items.append(solid(bar, y, size, iron))
    rails = max(2, round(height / 0.4))
    for i in range(rails + 1):
        z = bottom + 0.04 + (top - bottom - 0.08) * i / rails
        flat = rectangle(left, z - 0.012, right, z + 0.012)
        items.append(solid(flat, y - 0.004, size + 0.008, iron))
        # fixed to the wall at each end
        if i in (0, rails):
            for x in (left, right):
                stay = rectangle(x - size / 2, z - 0.012, x + size / 2, z + 0.012)
                items.append(solid(stay, y, 0.12, iron))
    return items


# windows, small with a reja to the street, larger with shutters to the patio

for height in (1.2, 1.0, 0.8, 0.6):
    for width in (0.75, 0.55):
        items = casements(width, height, 2 if width > 0.6 else 1)
        items += [cill(width), ring(width, height, 0.1, -0.025, 0.05, lime)]
        items += reja(width, height)
        name = f"almunecar_reja_{int(width * 1000)}x{int(height * 1000)}"
        add_opening_type("IfcWindowType", name, timber, items)

for height in (1.65, 1.5, 1.35, 1.2, 0.9, 0.6):
    for width in (1.1, 0.7):
        leaf = width / 2
        items = casements(width, height, 2 if width > 0.8 else 1)
        items += [cill(width), lintel(width, height)]
        items += shutter(-leaf - 0.02, -0.02, height, -0.05)
        items += shutter(width + 0.02, width + leaf + 0.02, height, -0.05)
        name = f"almunecar_shutters_{int(width * 1000)}x{int(height * 1000)}"
        add_opening_type("IfcWindowType", name, timber, items)

# doors


def step(width):
    return solid(rectangle(-0.12, -0.15, width + 0.12, 0.0), -0.3, 0.6, stone)


def patio_door(name, width, height, leaves):
    """Half glazed leaves"""
    outline = rectangle(0.0, 0.0, width, height)
    outline = doorway(outline, FRAME, width - FRAME, height - FRAME)
    items = [solid(outline, REVEAL, 0.08, timber)]
    items += [step(width), lintel(width, height)]
    pitch = (width - 2 * FRAME) / leaves
    y = REVEAL + 0.02
    for i in range(leaves):
        x0 = FRAME + i * pitch + 0.002
        x1 = x0 + pitch - 0.004
        items.append(solid(rectangle(x0, 0.01, x1, 0.75), y, 0.045, timber))
        panel = rectangle(x0 + 0.08, 0.12, x1 - 0.08, 0.65)
        items.append(solid(panel, y - 0.012, 0.02, timber))
        items += light(x0, 0.75, x1, height - FRAME, 1, 3, y, stile=0.07)
    add_opening_type("IfcDoorType", name, timber, items)


for height in (2.3, 2.1):
    size = int(height * 1000)
    patio_door(f"almunecar_patio_door_1300x{size}", 1.3, height, 2)
    patio_door(f"almunecar_patio_door_850x{size}", 0.85, height, 1)


def on_arch(head, x):
    """Height of an arch at x"""
    for a, b in zip(head, head[1:]):
        if a[0] <= x <= b[0]:
            return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
    return min(head[0][1], head[-1][1])


def arched_leaves(width, height, rise, y):
    """O5 two boarded leaves filling an arch, studded, with a postigo in one"""
    head = arc(width, height, rise, n=24)
    items = [solid(arched(width, height, rise), y + 0.02, 0.04, timber)]
    count = 2 * round(width / 0.32)
    pitch = width / count
    for i in range(count):
        a, b = i * pitch + 0.004, (i + 1) * pitch - 0.004
        if i == count / 2:
            a += 0.006
        board = [(a, 0.01), (b, 0.01), (b, on_arch(head, b)), (a, on_arch(head, a))]
        items.append(solid(board, y, 0.025, timber))
    for z in (0.35, 1.0, 1.75):
        if z > height - rise:
            continue
        for i in range(count):
            x = (i + 0.5) * pitch
            stud = rectangle(x - 0.015, z - 0.015, x + 0.015, z + 0.015)
            items.append(solid(stud, y - 0.015, 0.02, iron))
    middle = width / 2
    postigo = rectangle(middle + 0.12, 1.25, middle + 0.12 + width * 0.2, 1.6)
    items.append(solid(postigo, y - 0.012, 0.02, timber))
    return items


def arch_surround(width, height, rise, size=0.14):
    """O2 and O3, a raised band around an arch"""
    outer = arched(width + 2 * size, height + size, rise + size * 0.8, x0=-size)
    inner = arched(width, height, rise)
    # one outline as both start at the ground
    outline = [outer[0]] + outer[2:][::-1] + [outer[1]]
    outline += [inner[1]] + inner[2:] + [inner[0]]
    return solid(outline, -0.03, 0.05, lime)


for height in (2.5, 2.3, 2.1):
    rise = {2.5: 0.6, 2.3: 0.4, 2.1: 0.25}[height]
    items = [step(1.2)] + arched_leaves(1.2, height, rise, REVEAL)
    items.append(arch_surround(1.2, height, rise))
    name = f"almunecar_door_arch_{int(height * 1000)}"
    hole = arched(1.2, height, rise)
    add_opening_type("IfcDoorType", name, timber, items, hole=hole)

# a gate from the street to a patio

for height in (2.6, 2.3):
    for width in (2.6, 1.9):
        items = arched_leaves(width, height, 0.5, REVEAL)
        items.append(arch_surround(width, height, 0.5))
        items.append(solid(rectangle(0, -0.1, width, 0), 0.0, 0.41, stone))
        name = f"almunecar_gate_{int(width * 1000)}x{int(height * 1000)}"
        hole = arched(width, height, 0.5)
        add_opening_type("IfcDoorType", name, timber, items, hole=hole)

# a shop, glazed doors set back in an arch rather than a glazed front

for width in (2.6, 1.9):
    height, rise = 2.5, 0.4
    spring = height - rise
    leaves = 4 if width > 2 else 2
    hole = arched(width, height, rise)
    outline = doorway(hole, FRAME, width - FRAME, spring - FRAME)
    items = [step(width), arch_surround(width, height, rise)]
    items.append(solid(outline, REVEAL, 0.08, timber))
    pitch = (width - 2 * FRAME) / leaves
    for i in range(leaves):
        x0 = FRAME + i * pitch + 0.002
        x1 = x0 + pitch - 0.004
        y = REVEAL + 0.02
        items.append(solid(rectangle(x0, 0.01, x1, 0.6), y, 0.045, timber))
        items += light(x0, 0.6, x1, spring - FRAME, 1, 3, y, stile=0.06)
    name = f"almunecar_shop_{int(width * 1000)}"
    add_opening_type("IfcDoorType", name, timber, items, hole=hole)

# walls, W2 and W9


def wall_psets(external):
    return {"Pset_WallCommon": {"IsExternal": external, "LoadBearing": True}}


for name in ("exterior", "wall-panel"):
    layers = [(lime, 0.02), (masonry, 0.36), (plaster, 0.03)]
    add_layered("IfcWallType", name, layers, "SOLIDWALL", wall_psets(True))
layers = [(lime, 0.02), (masonry, 0.37), (lime, 0.02)]
add_layered("IfcWallType", "patio wall", layers, "SOLIDWALL", wall_psets(True))
for name in ("interior", "partition-panel"):
    layers = [(plaster, 0.02), (brick, 0.12), (plaster, 0.02)]
    add_layered("IfcWallType", name, layers, "SOLIDWALL", wall_psets(False))

# R2 pitched and R3 flat roofs

for name, covering, thickness, kind in (
    ("pitched-roof", teja, 0.05, "FREEFORM"),
    ("flat-roof", lime, 0.05, "FLAT_ROOF"),
):
    layers = [(plaster, 0.03), (wool, 0.1), (covering, thickness)]
    psets = {"Pset_RoofCommon": {"IsExternal": True, "LoadBearing": True}}
    add_layered("IfcRoofType", name, layers, kind, psets)

# F1 floors, G4 paving

for name, floor in (
    ("bedroom-floor", lime_floor),
    ("living-floor", lime_floor),
    ("circulation-floor", lime_floor),
    ("retail-floor", lime_floor),
    ("stair-floor", lime_floor),
    ("kitchen-floor", signinum),
    ("toilet-floor", signinum),
    ("outside-floor", pebbles),
    ("sahn-floor", pebbles),
):
    add_layered("IfcCoveringType", name, [(floor, 0.02)], "FLOORING")

# stairs, brick treads on limewashed masonry

add_stair(
    "stair",
    (brick, 0.04),
    (lime, 0.16),
    timber,
    HANDRAIL,
    iron,
    rectangle(-0.007, -0.007, 0.007, 0.007),
)

# G3 zocalo

add_moulding(
    "IfcCoveringType",
    "almunecar_zocalo",
    almagra,
    [(OUT, 0.0), (OUT + 0.02, 0.0), (OUT + 0.02, 0.69), (OUT, 0.7)],
)

# R4 alero of stepped courses, throws the rain clear of the wall without a gutter.
# The bricks are left bare, the limewash stops below them

add_moulding(
    "IfcCoveringType",
    "eaves_corona",
    brick,
    [
        (OUT, -0.21),
        (OUT + 0.08, -0.21),
        (OUT + 0.08, -0.14),
        (OUT + 0.16, -0.14),
        (OUT + 0.16, -0.07),
        (OUT + 0.24, -0.07),
        (OUT + 0.24, 0.0),
        (OUT, 0.0),
    ],
)
add_moulding(
    "IfcCoveringType",
    "eaves_tiles",
    teja,
    [(OUT + 0.31, 0.0), (OUT + 0.31, 0.04), (0.0, 0.18), (0.0, 0.0)],
)

# the pretil around an azotea

add_moulding(
    "IfcWallType",
    "parapet",
    lime,
    [
        (OUT, 0.0),
        (OUT, 0.9),
        (0.08, 0.9),
        (0.08, 0.02),
        (-0.08, 0.02),
        (-0.08, 0.0),
    ],
)
add_moulding(
    "IfcCoveringType",
    "coping",
    teja,
    [(OUT + 0.04, 0.9), (OUT + 0.04, 0.93), (0.205, 0.97), (0.04, 0.93), (0.04, 0.9)],
)

# a beam as thick as the wall that stands on it, over the way from a carriageway to a yard

add_moulding(
    "IfcBeamType",
    "bressumer",
    timber,
    [(-0.08, 0.0), (-0.08, -0.32), (OUT, -0.32), (OUT, 0.0)],
)

finish("almunecar")
result = len(types)
