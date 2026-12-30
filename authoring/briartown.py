"""The library of the 'briartown' style and its sub-styles, see share/briartown/README.md

Sizes are from the plans of the four Briartown Cottages, in inches there. A wall is a
frame of 2x4 studs, the line that was drawn is near the middle of the studs and the
outside face is at 0.07.
"""

start("Homemaker briartown")

OUT = 0.07
INCH = 0.0254
WALL = 0.123

WOOD = {"young": 11.0e9, "poisson": 0.3, "density": 420}

lumber = Material("Briartown lumber", (0.80, 0.66, 0.45), **WOOD)
cypress = Material("Briartown cypress", (0.66, 0.48, 0.30), **WOOD)
# studs at 16 inch centres and the insulation between them, as if they were one material
studs = Material(
    "Briartown studs and insulation",
    (0.88, 0.78, 0.55),
    young=1.0e9,
    poisson=0.3,
    density=50,
)
sheathing = Material("Briartown sheathing", (0.74, 0.60, 0.40), density=600)
gypsum = Material("Briartown gypsum board", (0.93, 0.92, 0.89), density=750)
wool = Material("Briartown insulation", (0.92, 0.80, 0.62), density=12)
trim = Material("Briartown white trim", (0.95, 0.95, 0.92), density=750)
# lumber in a box of trim, this carries load
boxed = Material("Briartown boxed lumber", (0.95, 0.95, 0.92), **WOOD)
shingle = Material("Briartown asphalt shingle", (0.27, 0.28, 0.30), density=1400)
concrete = Material(
    "Briartown concrete", (0.72, 0.71, 0.68), young=30.0e9, poisson=0.2, density=2400
)
stucco = Material("Briartown stucco on block", (0.76, 0.74, 0.69), density=1900)
deck = Material("Briartown porch deck", (0.60, 0.52, 0.42), density=550)
oak = Material("Briartown oak floor", (0.68, 0.50, 0.31), density=700)
tile = Material("Briartown floor tile", (0.80, 0.80, 0.77), density=2000)
metal = Material("Briartown flashing", (0.55, 0.57, 0.58), density=7800)
iron = Material("Briartown hardware", (0.14, 0.14, 0.15), density=7800)
glass = Material("Briartown glass", (0.38, 0.47, 0.52), transparency=0.4, density=2500)

# the plans don't give colours for the siding and doors
SIDING = {
    "briartown": Material("Briartown siding", (0.87, 0.86, 0.80), density=1300),
    "boomerang": Material("Boomerang siding", (0.90, 0.89, 0.85), density=1300),
    "raleigh": Material("Raleigh siding", (0.62, 0.70, 0.74), density=1300),
    "berkeley": Material("Berkeley siding", (0.60, 0.62, 0.50), density=1300),
    "grant": Material("Grant siding", (0.86, 0.80, 0.63), density=1300),
}
PAINT = {
    "briartown": Material("Briartown door paint", (0.22, 0.32, 0.38), density=600),
    "boomerang": Material("Boomerang door paint", (0.24, 0.33, 0.30), density=600),
    "raleigh": Material("Raleigh door paint", (0.55, 0.18, 0.15), density=600),
    "berkeley": Material("Berkeley door paint", (0.30, 0.33, 0.20), density=600),
    "grant": Material("Grant door paint", (0.35, 0.22, 0.17), density=600),
}

# walls


def psets(kind, **properties):
    return {f"Pset_{kind}Common": properties}


for name, siding in SIDING.items():
    prefix = "" if name == "briartown" else name + " "
    layers = [(siding, 0.008), (sheathing, 0.012), (studs, 0.09), (gypsum, 0.013)]
    outside = psets("Wall", IsExternal=True, LoadBearing=True)
    add_layered("IfcWallType", prefix + "exterior", layers, "SOLIDWALL", outside)
    # a triangle at the end of a roof, nothing inside it
    add_layered("IfcWallType", prefix + "gable", layers[0:3], "SOLIDWALL", outside)
layers = [(gypsum, 0.013), (studs, 0.09), (gypsum, 0.013)]
inside = psets("Wall", IsExternal=False, LoadBearing=True)
add_layered("IfcWallType", "interior", layers, "SOLIDWALL", inside)
add_layered("IfcWallType", "partition-panel", layers, "SOLIDWALL", inside)
loose = psets("Wall", IsExternal=True, LoadBearing=False)
add_layered("IfcWallType", "briartown fence", [(cypress, 0.04)], "SOLIDWALL", loose)

# siding. y of the profile is outwards from the line of the wall. A lap board is wider at
# the bottom, which is towards negative x as these are drawn left to right

for name, siding in SIDING.items():
    half = INCH
    batten = rectangle(-half, OUT, half, OUT + 0.019)
    add_moulding("IfcCoveringType", name + " batten", siding, batten)
    for reveal in (6, 7):
        half = reveal * INCH / 2
        lap = [(-half, OUT), (half, OUT), (half, OUT + 0.006), (-half, OUT + 0.018)]
        add_moulding("IfcCoveringType", f"{name} lap {reveal}", siding, lap)
add_type("IfcCoveringType", "briartown corner board", trim)

# roofs, the deck is on top of 2x6 rafters that are notched over the wall

RAFTER = 0.06
DECK = RAFTER + 0.03
loose = psets("Roof", IsExternal=True, LoadBearing=False)
layers = [(sheathing, 0.02), (shingle, 0.01)]
add_layered("IfcRoofType", "pitched-roof", layers, "FREEFORM", loose)
layers = [(gypsum, 0.013), (wool, 0.14), (sheathing, 0.02), (metal, 0.005)]
add_layered("IfcRoofType", "flat-roof", layers, "FLAT_ROOF", loose)


def crest(slope, half=0.15, thick=0.012):
    """A strip of shingles bent over a ridge, 'slope' is the rise for each metre"""
    apex = DECK * math.hypot(1.0, slope)
    edge = apex - half * slope
    return [
        (-half, edge),
        (0.0, apex),
        (half, edge),
        (half, edge + thick),
        (0.0, apex + thick),
        (-half, edge + thick),
    ]


for name, slope in (("low", 0.5), ("medium", 0.75), ("steep", 1.0)):
    add_moulding("IfcCoveringType", f"briartown ridge {name}", shingle, crest(slope))
add_moulding("IfcCoveringType", "briartown hip", shingle, crest(0.33, 0.13))
valley = [(-0.2, 0.145), (0.0, 0.085), (0.2, 0.145), (0.2, 0.15), (0.0, 0.09)]
add_moulding("IfcCoveringType", "briartown valley", metal, valley + [(-0.2, 0.15)])

# the edges of a roof. y of an eaves moulding is up from where the roof plane is at this
# edge, and y of a rake is square to the slope

add_moulding(
    "IfcCoveringType",
    "briartown eaves trim",
    trim,
    [(0.0, 0.0), (0.019, 0.0), (0.019, 0.085), (0.0, 0.085)],
)
# a closed soffit goes back to the wall 0.3 away, which is a foot
add_moulding(
    "IfcCoveringType",
    "briartown boxed eaves",
    trim,
    [
        (-0.25, -0.1),
        (0.019, -0.1),
        (0.019, 0.085),
        (0.0, 0.085),
        (0.0, -0.085),
        (-0.25, -0.085),
    ],
)
add_moulding(
    "IfcCoveringType",
    "briartown rake",
    trim,
    [(-0.02, -0.08), (0.019, -0.08), (0.019, DECK), (-0.02, DECK)],
)
add_moulding(
    "IfcCoveringType",
    "briartown boxed rake",
    trim,
    [
        (-0.23, -0.1),
        (0.019, -0.1),
        (0.019, DECK),
        (0.0, DECK),
        (0.0, -0.085),
        (-0.23, -0.085),
    ],
)
# against the wall under the roof, and at the edge of a flat roof
add_moulding(
    "IfcCoveringType",
    "briartown frieze",
    trim,
    rectangle(OUT, -0.18, OUT + 0.025, -0.01),
)
add_moulding(
    "IfcCoveringType",
    "briartown flat fascia",
    trim,
    [(OUT, -0.2), (OUT + 0.025, -0.2), (OUT + 0.025, 0.2), (OUT - 0.05, 0.2)]
    + [(OUT - 0.05, 0.18), (OUT, 0.18)],
)

# frame


def add_timber(ifc_class, name, material, width, depth, kind=None):
    """A straight timber, a rectangle can be analysed but an outline can't"""
    entity = add_type(
        ifc_class,
        name,
        predefined_type=kind,
        psets=psets(ifc_class[3:-4], LoadBearing=True),
    )
    profile = model.createIfcRectangleProfileDef("AREA", name, None, width, depth)
    profile_set = api.material.add_material_set(
        model, name=name, set_type="IfcMaterialProfileSet"
    )
    api.material.add_profile(
        model, profile_set=profile_set, material=material.entity, profile=profile
    )
    api.material.assign_material(
        model, products=[entity], type="IfcMaterialProfileSet", material=profile_set
    )


add_timber("IfcMemberType", "briartown rafter", lumber, 0.038, 0.14, "RAFTER")
add_timber("IfcMemberType", "briartown hip rafter", lumber, 0.038, 0.184, "RAFTER")
add_timber("IfcMemberType", "briartown joist", lumber, 0.038, 0.235, "MEMBER")
add_timber("IfcMemberType", "briartown ceiling joist", lumber, 0.038, 0.14, "MEMBER")
add_timber("IfcBeamType", "briartown ridge board", lumber, 0.038, 0.184)
add_timber("IfcBeamType", "external beam", cypress, 0.14, 0.235)
add_timber("IfcBeamType", "briartown boxed beam", boxed, 0.22, 0.26)

# floors, and ceilings of gypsum board

floor = psets("Slab", LoadBearing=False)
slab = psets("Slab", LoadBearing=True)
add_layered("IfcSlabType", "briartown subfloor", [(sheathing, 0.02)], "FLOOR", floor)
add_layered("IfcSlabType", "briartown decking", [(deck, 0.038)], "FLOOR", floor)
add_layered("IfcSlabType", "briartown slab", [(concrete, 0.1)], "BASESLAB", slab)
layers = [(sheathing, 0.02), (lumber, 0.2)]
add_layered("IfcSlabType", "stair-floor", layers, "FLOOR", slab)
for name in ("bedroom", "living", "circulation", "stair", "retail", "kitchen"):
    add_layered("IfcCoveringType", name + "-floor", [(oak, 0.018)], "FLOORING")
add_layered("IfcCoveringType", "toilet-floor", [(tile, 0.018)], "FLOORING")
loose = psets("Covering", LoadBearing=False)
add_layered("IfcCoveringType", "briartown ceiling", [(gypsum, 0.013)], "CEILING", loose)
add_layered("IfcCoveringType", "ceiling-soffit", [(trim, 0.013)], "CEILING", loose)

# foundations: a footing and a wall of blocks around a crawl space, with a board over the
# ends of the joists. The ground is about 0.6 below the floor

GROUND = -0.6
add_moulding(
    "IfcFootingType",
    "ground beam",
    concrete,
    rectangle(-0.3, GROUND - 0.6, 0.3, GROUND - 0.3),
)
add_moulding(
    "IfcFootingType",
    "internal ground beam",
    concrete,
    rectangle(-0.2, GROUND - 0.6, 0.2, GROUND - 0.3),
)
block = rectangle(OUT - 0.21, GROUND - 0.3, OUT - 0.01, -0.02)
add_moulding("IfcWallType", "briartown stem wall", stucco, block)
block = rectangle(-0.1, GROUND - 0.3, 0.1, -0.26)
add_moulding("IfcWallType", "briartown pier wall", stucco, block)
board = [(OUT, -0.255), (OUT + 0.025, -0.255), (OUT + 0.025, -0.015)]
board += [(OUT + 0.045, -0.015), (OUT + 0.045, -0.002), (OUT, 0.01)]
add_moulding("IfcCoveringType", "briartown skirt", trim, board)
board = [(OUT, -0.08), (OUT + 0.022, -0.08), (OUT + 0.022, 0.0), (OUT, 0.005)]
add_moulding("IfcCoveringType", "briartown low skirt", trim, board)

# posts


def square(size):
    return rectangle(-size / 2, -size / 2, size / 2, size / 2)


def taper(bottom, top, z0, height, material):
    """A square shaft that is narrower at the top"""

    def profile(size):
        return model.createIfcRectangleProfileDef("AREA", None, None, size, size)

    item = model.createIfcExtrudedAreaSolidTapered(
        profile(bottom),
        model.createIfcAxis2Placement3D(
            model.createIfcCartesianPoint((0.0, 0.0, z0)), None, None
        ),
        model.createIfcDirection((0.0, 0.0, 1.0)),
        height,
        profile(top),
    )
    api.style.assign_item_style(model, item=item, style=material.style)
    return item


def add_solids(entity, items):
    api.geometry.assign_representation(
        model,
        product=entity,
        representation=model.createIfcShapeRepresentation(
            body, "Body", "SolidModel", items
        ),
    )


def plain_post(height):
    """Square cypress"""
    return [upright(square(0.14), 0.0, height, cypress)]


def newel_post(height):
    """Painted, with a board around the top and bottom"""
    return [
        upright(square(0.14), 0.0, height, trim),
        upright(square(0.18), 0.0, 0.14, trim),
        upright(square(0.18), height - 0.09, 0.09, trim),
    ]


def pedestal_post(height):
    """A tapered shaft on a pedestal"""
    base = min(0.95, height * 0.4)
    return [
        upright(square(0.38), 0.0, base, trim),
        upright(square(0.43), base, 0.05, trim),
        taper(0.31, 0.24, base + 0.05, height - base - 0.1, trim),
        upright(square(0.30), height - 0.05, 0.05, trim),
    ]


SPRING = 0.8


def arcaded_post(height):
    """A slightly tapered shaft, with a capital where the brackets start"""
    capital = height - SPRING
    items = [
        upright(square(0.33), 0.0, 0.05, trim),
        taper(0.28, 0.235, 0.05, capital - 0.15, trim),
        upright(square(0.29), capital - 0.1, 0.05, cypress),
        upright(square(0.34), capital - 0.05, 0.05, cypress),
        upright(square(0.2), capital, SPRING, trim),
    ]
    # small drops under the capital
    for x in (-0.09, 0.0, 0.09):
        for a, b in ((x, -0.13), (x, 0.13), (-0.13, x), (0.13, x)):
            drop = rectangle(a - 0.012, b - 0.012, a + 0.012, b + 0.012)
            items.append(upright(drop, capital - 0.18, 0.08, cypress))
    return items


def mirrored(outline, side):
    points = [(side * x, z) for x, z in outline]
    return points if side > 0 else points[::-1]


def brace(height, side):
    """A straight diagonal from a post to the beam"""
    outline = [(0.07, height - 0.75), (0.75, height), (0.62, height)]
    outline.append((0.07, height - 0.6))
    return [solid(mirrored(outline, side), -0.045, 0.09, cypress)]


def arch_bracket(height, side):
    """Half of a pointed arch: a quarter of an ellipse, then nearly straight"""
    spring, reach, bend = height - SPRING, 0.8, 0.4
    curve = []
    for i in range(9):
        angle = math.pi / 2 * i / 8
        x = 0.1 + bend * (1.0 - math.cos(angle))
        curve.append((x, spring + 0.5 * math.sin(angle)))
    tip = height - 0.12
    outline = [(0.1, height)] + curve + [(reach, tip), (reach, height)]
    # a moulding along the edge of the arch
    lower = curve + [(reach, tip)]
    upper = [(x - 0.03, z + 0.04) for x, z in lower]
    return [
        solid(mirrored(outline[::-1], side), -0.06, 0.12, trim),
        solid(mirrored(lower + upper[::-1], side), -0.075, 0.15, cypress),
    ]


for size in range(18, 41):
    height = size / 10
    for name, make, material in (
        ("post", plain_post, cypress),
        ("newel_post", newel_post, trim),
        ("pedestal_post", pedestal_post, trim),
        ("arcaded_post", arcaded_post, trim),
    ):
        properties = psets("Column", IsExternal=True, LoadBearing=True)
        # the lumber inside is what carries the load
        entity = add_type(
            "IfcColumnType", f"briartown_{name}_{size * 100}", lumber, psets=properties
        )
        add_solids(entity, make(height))
    for name, make in (("brace", brace), ("arch", arch_bracket)):
        for side, label in ((1, "right"), (-1, "left")):
            entity = add_type(
                "IfcMemberType",
                f"briartown_{name}_{label}_{size * 100}",
                cypress,
                psets=psets("Member", LoadBearing=False),
            )
            add_solids(entity, make(height, side))

# a porch railing, y is up from the floor

add_moulding(
    "IfcRailingType",
    "briartown top rail",
    trim,
    [(-0.045, 0.87), (-0.02, 0.83), (0.02, 0.83), (0.045, 0.87), (0.045, 0.89)]
    + [(0.0, 0.905), (-0.045, 0.89)],
)
rail = rectangle(-0.03, 0.09, 0.03, 0.135)
add_moulding("IfcRailingType", "briartown bottom rail", trim, rail)
entity = add_type(
    "IfcMemberType",
    "briartown_baluster",
    trim,
    psets=psets("Member", LoadBearing=False),
)
baluster = rectangle(-0.025, -0.0125, 0.025, 0.0125)
add_solids(entity, [upright(baluster, 0.13, 0.71, trim)])

add_stair(
    "stair",
    (oak, 0.03),
    (trim, 0.12),
    oak,
    HANDRAIL,
    trim,
    rectangle(-0.016, -0.016, 0.016, 0.016),
)

# windows and doors

FRAME = 0.035
STILE = 0.045
FACE = -0.045
MULLION = 0.09


def pane(x0, z0, x1, z1, columns, rows, y, material=trim, stile=STILE):
    """A glazed sash with bars"""
    a0, b0, a1, b1 = x0 + stile, z0 + stile, x1 - stile, z1 - stile
    items = [
        solid(
            rectangle(x0, z0, x1, z1), y, 0.032, material, [rectangle(a0, b0, a1, b1)]
        ),
        solid(rectangle(a0, b0, a1, b1), y + 0.013, 0.006, glass),
    ]
    for i in range(1, columns):
        x = a0 + (a1 - a0) * i / columns
        items.append(
            solid(rectangle(x - 0.009, b0, x + 0.009, b1), y + 0.003, 0.026, material)
        )
    for i in range(1, rows):
        z = b0 + (b1 - b0) * i / rows
        items.append(
            solid(rectangle(a0, z - 0.009, a1, z + 0.009), y + 0.003, 0.026, material)
        )
    return items


def flat_head(width, top, casing, height):
    """A board with a cap"""
    left, right = -casing - 0.012, width + casing + 0.012
    board = rectangle(-casing, top, width + casing, top + height)
    cap = rectangle(left - 0.012, top + height, right + 0.012, top + height + 0.02)
    return [
        solid(board, FACE - 0.005, 0.05, trim),
        solid(cap, FACE - 0.035, 0.08, trim),
    ]


def pointed_head(width, top, casing):
    """A board cut to a low point, with a raking cap and a disc. This is simpler than the
    scrolls in the plans"""
    left, right, middle = -casing, width + casing, width / 2
    low, high = top + 0.12, top + 0.25
    board = [(left, top), (right, top), (right, low), (middle, high), (left, low)]
    reach = 0.035
    cap = [
        (left - reach, low - 0.01),
        (middle, high),
        (right + reach, low - 0.01),
        (right + reach, low + 0.02),
        (middle, high + 0.035),
        (left - reach, low + 0.02),
    ]
    disc = polygon(middle, top + 0.12, 0.045, 16)
    return [
        solid(board, FACE - 0.005, 0.05, trim),
        solid(cap, FACE - 0.04, 0.085, cypress),
        solid(disc, FACE - 0.018, 0.02, cypress),
    ]


def casings(width, z0, z1, casing):
    """Boards on each side, outside and in"""
    items = []
    for x0, x1 in ((-casing, 0.0), (width, width + casing)):
        items.append(solid(rectangle(x0, z0, x1, z1), FACE, -FACE, trim))
    for x0, x1 in ((-0.09, 0.0), (width, width + 0.09)):
        items.append(solid(rectangle(x0, z0, x1, z1), WALL, 0.019, trim))
    board = rectangle(-0.09, z1, width + 0.09, z1 + 0.14)
    return items + [solid(board, WALL, 0.019, trim)]


def heading(cottage, width, height):
    casing, head = CASING[cottage]
    if head is None:
        return pointed_head(width, height, casing)
    return flat_head(width, height, casing, head)


# width of the boards beside an opening, and height of the one over it
CASING = {
    "briartown": (0.09, 0.14),
    "boomerang": (0.09, 0.14),
    "raleigh": (0.14, 0.184),
    "berkeley": (0.14, 0.184),
    "grant": (0.09, None),
}
# panes in the upper and lower sash
PANES = {
    "briartown": ((1, 1), (1, 1)),
    "boomerang": ((2, 2), (1, 1)),
    "raleigh": ((2, 1), (2, 1)),
    "berkeley": ((4, 1), (1, 1)),
    "grant": ((3, 1), (1, 1)),
}


def window(cottage, width, height, lights):
    """Sashes, one or more side by side"""
    casing = CASING[cottage][0]
    upper, lower = PANES[cottage]
    pitch = (width + MULLION) / lights
    holes = []
    items = []
    middle = height / 2
    for i in range(lights):
        x0 = i * pitch + FRAME
        x1 = i * pitch + pitch - MULLION - FRAME
        holes.append(rectangle(x0, FRAME, x1, height - FRAME))
        items += pane(x0, middle - 0.02, x1, height - FRAME, *upper, 0.02)
        items += pane(x0, FRAME, x1, middle + 0.02, *lower, 0.055)
        if i:
            board = rectangle(i * pitch - MULLION, 0.0, i * pitch, height)
            items.append(solid(board, FACE, -FACE, trim))
    outline = rectangle(0.0, 0.0, width, height)
    items.append(solid(outline, 0.0, 0.1, trim, holes))
    cill = rectangle(-casing - 0.012, -0.038, width + casing + 0.012, 0.0)
    items.append(solid(cill, -0.07, 0.07, cypress))
    stool = rectangle(-0.1, -0.02, width + 0.1, 0.0)
    items.append(solid(stool, WALL, 0.05, trim))
    items += casings(width, 0.0, height, casing) + heading(cottage, width, height)
    name = f"{cottage}_sash_{round(width * 1000)}x{round(height * 1000)}"
    add_opening_type("IfcWindowType", name, trim, items)


SIZES = {
    "briartown": ((0.6, 1), (0.9, 1), (1.8, 2)),
    "boomerang": ((0.6, 1), (0.85, 1), (1.75, 2), (2.35, 3)),
    "raleigh": ((0.6, 1), (0.9, 1)),
    "berkeley": ((0.6, 1), (0.9, 1), (1.9, 2)),
    "grant": ((0.6, 1), (0.9, 1)),
}
for cottage in SIZES:
    for height in (1.8, 1.5, 1.2, 0.9):
        for width, lights in SIZES[cottage]:
            window(cottage, width, height, lights)


def leaf(x0, x1, top, material, glazing, y=0.03):
    """A door leaf. 'glazing' is the height where the glass starts, and panes, or None"""
    items = []
    stile = 0.11
    if glazing:
        sill, columns, rows = glazing
        items += pane(x0, sill, x1, top, columns, rows, y + 0.004, material, stile)
    else:
        sill = top
    if sill > 0.05:
        middle = (x0 + x1) / 2
        rows = [(0.2, sill - 0.05)] if glazing else [(0.2, 0.85), (1.0, sill - 0.12)]
        holes = [
            rectangle(a, z0, b, z1)
            for z0, z1 in rows
            for a, b in ((x0 + stile, middle - 0.04), (middle + 0.04, x1 - stile))
        ]
        items.append(
            solid(rectangle(x0, 0.01, x1, sill), y, 0.04, material, holes),
        )
        back = rectangle(x0 + 0.05, 0.05, x1 - 0.05, sill - 0.02)
        items.append(solid(back, y + 0.013, 0.014, material))
    for a, b in ((y - 0.045, 0.045), (y + 0.04, 0.045)):
        knob = polygon(x1 - 0.06, 0.95, 0.027, 10)
        items.append(solid(knob, a, b, iron))
    return items


def door_frame(width, height, top, material=trim):
    outline = rectangle(0.0, 0.0, width, height)
    outline = doorway(outline, FRAME, width - FRAME, height - FRAME)
    items = [solid(outline, 0.0, WALL, material)]
    if height - top > 0.2:
        rail = rectangle(FRAME, top, width - FRAME, top + 0.05)
        items.append(solid(rail, 0.0, 0.1, trim))
        over = (FRAME, top + 0.05, width - FRAME, height - FRAME)
        items += pane(*over, 1, 1, 0.04, stile=0.03)
    return items


def door(cottage, kind, width, height, leaves, glazing, material, transom=False):
    top = 2.05 if transom else height - FRAME
    items = door_frame(width, height, top)
    pitch = (width - 2 * FRAME) / leaves
    for i in range(leaves):
        x0 = FRAME + i * pitch
        items += leaf(x0 + 0.002, x0 + pitch - 0.002, top - 0.003, material, glazing)
    threshold = rectangle(0.0, -0.02, width, 0.01)
    items.append(solid(threshold, -0.05, WALL + 0.05, cypress))
    items += casings(width, 0.0, height, CASING[cottage][0])
    items += heading(cottage, width, height)
    name = f"{cottage}_{kind}_{round(width * 1000)}x{round(height * 1000)}"
    add_opening_type("IfcDoorType", name, material, items)


for cottage in SIZES:
    paint = PAINT[cottage]
    for height in (2.4, 2.1):
        rows = 5 if height > 2.2 else 4
        # glazed above, with panels below. Raleigh has a light over the door
        tall = cottage == "raleigh" and height > 2.2
        sill = 1.35 if height < 2.2 or tall else 1.5
        door(cottage, "front", 0.95, height, 1, (sill, 1, 1), paint, tall)
        door(cottage, "glazed", 0.9, height, 1, (0.02, 2, rows), trim)
        door(cottage, "glazed", 1.6, height, 2, (0.02, 2, rows), trim)

# a shop has a wide window on each side of a door


def shopfront(width, height=2.4):
    items = [solid(rectangle(-0.09, 0.0, 0.0, height), FACE, -FACE, trim)]
    items.append(solid(rectangle(width, 0.0, width + 0.09, height), FACE, -FACE, trim))
    a, b = width / 2 - 0.5, width / 2 + 0.5
    for x0, x1 in ((0.0, a), (b, width)):
        items.append(solid(rectangle(x0, 0.0, x1, 0.5), 0.0, 0.1, trim))
        columns = max(2, round((x1 - x0) / 0.5))
        items += pane(x0, 0.5, x1, height, columns, 2, 0.03)
    for x0, x1 in ((a, a + FRAME), (b - FRAME, b)):
        items.append(solid(rectangle(x0, 0.0, x1, height), 0.0, 0.1, trim))
    paint = PAINT["briartown"]
    items += leaf(a + FRAME, b - FRAME, height, paint, (0.8, 2, 3))
    items += flat_head(width, height, 0.09, 0.184)
    name = f"briartown_shopfront_{round(width * 1000)}"
    add_opening_type("IfcDoorType", name, trim, items)


for width in (4.8, 3.9, 3.0):
    shopfront(width)

# inside, a cased frame on both sides of a thinner wall


def inside_door(width, height, leaves):
    thick = 0.116
    top = height - FRAME
    outline = rectangle(0.0, 0.0, width, height)
    outline = doorway(outline, FRAME, width - FRAME, top)
    items = [solid(outline, 0.0, thick, trim)]
    for y in (-0.019, thick):
        for x0, x1 in ((-0.09, 0.0), (width, width + 0.09)):
            items.append(solid(rectangle(x0, 0.0, x1, height), y, 0.019, trim))
        board = rectangle(-0.09, height, width + 0.09, height + 0.14)
        items.append(solid(board, y, 0.019, trim))
    pitch = (width - 2 * FRAME) / leaves
    for i in range(leaves):
        x0 = FRAME + i * pitch
        items += leaf(x0 + 0.002, x0 + pitch - 0.002, top - 0.003, trim, None, 0.07)
    name = f"briartown_inside_{round(width * 1000)}x{round(height * 1000)}"
    add_opening_type("IfcDoorType", name, trim, items)


for height in (2.4, 2.1, 2.0):
    inside_door(0.85, height, 1)
    inside_door(1.6, height, 2)

finish("briartown")
result = len(types)
