"""Helpers for drawing the Types of a style library

author.py runs this followed by the script of a style in one IfcSession, so there
is a 'model', an empty IFC4 file, 'HERE', the path of this folder, and the style script
can use everything here.

Coordinates of windows and doors: x along the wall from 0 to the width of the
opening, y=0 at the outside face and +y inwards, z=0 at the cill. Outlines are lists
of (x, z). A 'Profile' gives the shape of the hole, without one it is a rectangle.

Coordinates of mouldings: x outwards from the trace, the outside face is usually at
0.25, y up from the top or bottom of the wall.
"""

import math
import uuid

import ifcopenshell
import ifcopenshell.guid
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.material
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.style
import ifcopenshell.api.unit
from ifcopenshell.util.shape_builder import ShapeBuilder
from shapely import Polygon

api = ifcopenshell.api
types = []


def start(name):
    """Project, units, contexts and an empty library"""
    global project, library, body, profile_context, build
    project = api.root.create_entity(model, ifc_class="IfcProject", name=name)
    api.unit.assign_unit(model, length={"is_metric": True, "raw": "METERS"})
    context = api.context.add_context(model, context_type="Model")
    body = api.context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=context,
    )
    profile_context = api.context.add_context(
        model,
        context_type="Model",
        context_identifier="Profile",
        target_view="ELEVATION_VIEW",
        parent=context,
    )
    library = api.root.create_entity(
        model, ifc_class="IfcProjectLibrary", name=name + " library"
    )
    api.project.assign_declaration(
        model, definitions=[library], relating_context=project
    )
    build = ShapeBuilder(model)


def finish(name):
    """Declare the Types, and give everything a GlobalId that is always the same"""
    api.project.assign_declaration(model, definitions=types, relating_context=library)
    count = {}
    for entity in model.by_type("IfcRoot"):
        key = f"{entity.is_a()}/{entity.Name}"
        count[key] = count.get(key, 0) + 1
        seed = (
            f"https://github.com/brunopostle/homemaker-addon/{name}/{key}/{count[key]}"
        )
        entity.GlobalId = ifcopenshell.guid.compress(
            uuid.uuid5(uuid.NAMESPACE_URL, seed).hex
        )


class Material:
    """An IfcMaterial and its surface style. A 'young' modulus in Pa is for materials
    that carry load, 'density' is in kg/m3"""

    def __init__(self, name, rgb, transparency=0.0, young=None, poisson=0.2, density=0):
        self.entity = api.material.add_material(model, name=name)
        self.style = api.style.add_style(model, name=name)
        api.style.add_surface_style(
            model,
            style=self.style,
            ifc_class="IfcSurfaceStyleShading",
            attributes={
                "SurfaceColour": {
                    "Name": None,
                    "Red": rgb[0],
                    "Green": rgb[1],
                    "Blue": rgb[2],
                },
                "Transparency": transparency,
            },
        )
        api.style.assign_material_style(
            model, material=self.entity, style=self.style, context=body
        )
        if density:
            self.pset("Pset_MaterialCommon", {"MassDensity": float(density)})
        if young:
            self.pset(
                "Pset_MaterialMechanical",
                {"YoungModulus": young, "PoissonRatio": poisson},
            )

    def pset(self, name, properties):
        pset = api.pset.add_pset(model, product=self.entity, name=name)
        api.pset.edit_pset(model, pset=pset, properties=properties)


# outlines


def rectangle(x0, z0, x1, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def arc(width, top, rise, x0=0.0, n=12):
    """Points of a segmental arch from left to right, 'top' is the crown"""
    radius = (width * width / 4 + rise * rise) / (2 * rise)
    angle = math.asin(min(1.0, width / 2 / radius))
    if rise > width / 2:
        angle = math.pi - angle
    return [
        (
            x0 + width / 2 + radius * math.sin(angle * (2.0 * i / n - 1.0)),
            top - radius + radius * math.cos(angle * (2.0 * i / n - 1.0)),
        )
        for i in range(n + 1)
    ]


def arched(width, height, rise, x0=0.0, z0=0.0):
    """Outline of an opening with a segmental head"""
    head = arc(width, z0 + height, rise, x0)
    return [(x0, z0), (x0 + width, z0)] + head[::-1]


def doorway(outline, x0, x1, top):
    """Outline of a door frame, open at the bottom. The outline of the opening starts
    with the two corners on the ground, from left to right"""
    left, right = outline[0], outline[1]
    return [left, (x0, 0.0), (x0, top), (x1, top), (x1, 0.0), right] + outline[2:]


def solid(outline, y0, depth, material, holes=()):
    """Extrude an outline inwards from y0. Holes have to be clear of the outline, if
    they touch then some viewers fill them in, see doorway()"""
    for hole in holes:
        if not Polygon(outline).contains_properly(Polygon(hole)):
            raise ValueError(f"Hole touches the outline: {hole}")

    def curve(points):
        return build.polyline([tuple(point) for point in points], closed=True)

    item = build.extrude(
        build.profile(curve(outline), inner_curves=[curve(hole) for hole in holes]),
        depth,
        position=(0.0, y0 + depth, 0.0),
        position_x_axis=(1.0, 0.0, 0.0),
        position_z_axis=(0.0, -1.0, 0.0),
        extrusion_vector=(0.0, 0.0, 1.0),
    )
    api.style.assign_item_style(model, item=item, style=material.style)
    return item


def upright(outline, z0, height, material, hole=None):
    """Extrude a plan upwards from z0"""

    def curve(points):
        return build.polyline([tuple(point) for point in points], closed=True)

    item = build.extrude(
        build.profile(curve(outline), inner_curves=[curve(hole)] if hole else []),
        height,
        position=(0.0, 0.0, z0),
    )
    api.style.assign_item_style(model, item=item, style=material.style)
    return item


def polygon(x, y, radius, sides, turn=0.0):
    """A regular polygon, 'turn' is in parts of a side"""
    return [
        (
            x + radius * math.cos(2 * math.pi * (i + turn) / sides),
            y + radius * math.sin(2 * math.pi * (i + turn) / sides),
        )
        for i in range(sides)
    ]


def between(points, t):
    """A point part way along some equally spaced points"""
    position = max(0.0, min(1.0, t)) * (len(points) - 1)
    i = min(int(position), len(points) - 2)
    a, b = points[i], points[i + 1]
    return tuple(a[k] + (b[k] - a[k]) * (position - i) for k in (0, 1))


def voussoirs(lower, upper, count, y0, depth, material, joint=0.004):
    """Blocks of an arch between two lists of points, with a joint between them"""
    length = math.dist(lower[0], lower[-1])
    gap = joint / 2 / length
    items = []
    for i in range(count):
        t0, t1 = i / count + gap, (i + 1) / count - gap
        items.append(
            solid(
                [
                    between(lower, t0),
                    between(lower, t1),
                    between(upper, t1),
                    between(upper, t0),
                ],
                y0,
                depth,
                material,
            )
        )
    return items


# Types


def add_type(ifc_class, name, material=None, predefined_type=None, psets=None):
    entity = api.root.create_entity(
        model, ifc_class=ifc_class, name=name, predefined_type=predefined_type
    )
    if material is not None:
        api.material.assign_material(model, products=[entity], material=material.entity)
    for pset_name, properties in (psets or {}).items():
        pset = api.pset.add_pset(model, product=entity, name=pset_name)
        api.pset.edit_pset(model, pset=pset, properties=properties)
    types.append(entity)
    return entity


def add_body(entity, items):
    api.geometry.assign_representation(
        model,
        product=entity,
        representation=model.createIfcShapeRepresentation(
            body, "Body", "SweptSolid", items
        ),
    )


def add_opening_type(ifc_class, name, material, items, hole=None):
    """A window or door, 'hole' is an outline if it isn't a rectangle"""
    entity = add_type(ifc_class, name, material)
    add_body(entity, items)
    if hole:
        curve = build.polyline([(x, 0.0, z) for x, z in hole], closed=True)
        api.geometry.assign_representation(
            model,
            product=entity,
            representation=model.createIfcShapeRepresentation(
                profile_context, "Profile", "Curve3D", [curve]
            ),
        )
    return entity


def add_moulding(ifc_class, name, material, points, psets=None):
    """A Type with a Profile Set, for an Extrusion"""
    entity = add_type(ifc_class, name, psets=psets)
    profile = build.profile(
        build.polyline([tuple(point) for point in points], closed=True), name=name
    )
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


def add_railing(name, rail, rail_points, baluster, baluster_points):
    """The handrail and balusters of a stair. Outlines are around the middle of the
    handrail, y up, and around the middle of a baluster, x along the handrail"""
    entity = add_type("IfcRailingType", name, predefined_type="HANDRAIL")
    profile_set = api.material.add_material_set(
        model, name=name, set_type="IfcMaterialProfileSet"
    )
    for part, material, points in (
        ("handrail", rail, rail_points),
        ("baluster", baluster, baluster_points),
    ):
        curve = build.polyline([tuple(point) for point in points], closed=True)
        api.material.add_profile(
            model,
            profile_set=profile_set,
            material=material.entity,
            profile=build.profile(curve, name=f"{name} {part}"),
        )
    api.material.assign_material(
        model, products=[entity], type="IfcMaterialProfileSet", material=profile_set
    )
    return entity


def add_stair(prefix, tread, body, rail, rail_points, baluster, baluster_points):
    """The flight, landing and railing Types of a stair, 'tread' and 'body' are pairs
    of a material and a thickness"""
    layers = [tread, body]
    add_layered("IfcStairFlightType", prefix + "-flight", layers, "WINDER")
    add_layered("IfcSlabType", prefix + "-landing", layers, "LANDING")
    add_railing(prefix + "-railing", rail, rail_points, baluster, baluster_points)


# a rounded handrail, and one that is a flat bar
HANDRAIL = [(-0.03, -0.02), (0.03, -0.02), (0.03, 0.005), (0.018, 0.022)]
HANDRAIL += [(-0.018, 0.022), (-0.03, 0.005)]
FLAT_RAIL = rectangle(-0.022, -0.006, 0.022, 0.006)


def add_layered(ifc_class, name, layers, predefined_type=None, psets=None):
    """A Type with a Layer Set. Layers of a wall start outside, those of a floor
    start at the top, those of a roof start inside"""
    entity = add_type(ifc_class, name, predefined_type=predefined_type, psets=psets)
    layer_set = api.material.add_material_set(
        model, name=name, set_type="IfcMaterialLayerSet"
    )
    for material, thickness in layers:
        layer = api.material.add_layer(
            model, layer_set=layer_set, material=material.entity
        )
        api.material.edit_layer(
            model, layer=layer, attributes={"LayerThickness": thickness}
        )
    api.material.assign_material(
        model, products=[entity], type="IfcMaterialLayerSet", material=layer_set
    )
    return entity
