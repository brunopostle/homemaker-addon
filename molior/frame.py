"""Beams across a building from post to post, with short posts on them under the purlins"""

import numpy as np
import ifcopenshell.api.aggregate
import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.type
import ifcopenshell.util.element

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from .extrusion import Extrusion
from .geometry import bay_count, matrix_align
from .grillage import Grillage
from .ifc import (
    assign_storey_byindex,
    get_context_by_name,
    get_type_object,
    is_load_bearing,
)

try:
    from topologist.helpers import string_to_coor
except ImportError:
    from ..topologist.helpers import string_to_coor

api = ifcopenshell.api

# a beam can be this far out of line, and a wall this far along it
TOLERANCE = 0.02
MAX_ALONG_WALL = 0.1


class RoofPlane:
    """A sloping side of a roof, seen in plan"""

    def __init__(self, vertices, normal):
        self.polygon = Polygon([vertex[0:2] for vertex in vertices])
        self.origin = np.array(vertices[0])
        self.normal = np.array(normal)
        levels = [vertex[2] for vertex in vertices]
        self.low, self.high = min(levels), max(levels)
        run = float(np.hypot(*self.normal[0:2]))
        # which way it slopes, and how far that is from bottom to top
        self.direction = self.normal[0:2] / run
        self.length = (self.high - self.low) / run

    def height(self, point):
        offset = np.array(point[0:2]) - self.origin[0:2]
        return float(self.origin[2] - self.normal[0:2] @ offset / self.normal[2])

    def purlin_levels(self, spacing):
        """Heights of the lines of a Grillage with 'bays', and an 'angle' of 0.0"""
        bays = bay_count(self.length, spacing)
        rise = (self.high - self.low) / bays
        return [self.low + index * rise for index in range(1, bays)]


def roof_profile(start, end, planes):
    """The parts of each RoofPlane over a line in plan, as (plane, start, end) where the
    ends are 3D points"""
    line = LineString([start, end])
    result = []
    for plane in planes:
        crossing = line.intersection(plane.polygon)
        for piece in getattr(crossing, "geoms", [crossing]):
            if piece.geom_type != "LineString" or piece.length < TOLERANCE:
                continue
            a, b = piece.coords[0], piece.coords[-1]
            result.append((plane, [*a, plane.height(a)], [*b, plane.height(b)]))
    return result


def level_length(profile):
    """How much of a roof_profile() doesn't slope"""
    return sum(
        float(np.hypot(b[0] - a[0], b[1] - a[1]))
        for plane, a, b in profile
        if abs(b[2] - a[2]) < TOLERANCE
    )


def find_beams(posts, outlines, planes):
    """Pairs of posts with a clear line between them, that is up and down the slope of
    the roof. 'outlines' are the ceilings of rooms, there is already a beam on a wall"""
    ceiling = unary_union([outline.buffer(0.001) for outline in outlines])
    ceiling = ceiling.buffer(TOLERANCE)
    walls = unary_union([outline.exterior for outline in outlines]).buffer(TOLERANCE)
    directions = []
    for plane in planes:
        if not any(abs(plane.direction @ other) > 0.999 for other in directions):
            directions.append(plane.direction)

    candidates = []
    for direction in directions:
        across = np.array([-direction[1], direction[0]])
        # the posts in each line across the building, in order
        ordered = sorted(posts, key=lambda post: float(across @ np.array(post)))
        rows = []
        for post in ordered:
            offset = float(across @ np.array(post))
            if not rows or offset - rows[-1][0] > TOLERANCE:
                rows.append((offset, []))
            rows[-1][1].append(post)
        for offset, row in rows:
            row.sort(key=lambda post: float(direction @ np.array(post)))
            for start, end in zip(row, row[1:]):
                line = LineString([start, end])
                if not ceiling.covers(line):
                    continue
                # crossing a wall is fine
                crossing = line.intersection(walls)
                pieces = getattr(crossing, "geoms", [crossing])
                if any(piece.length > MAX_ALONG_WALL for piece in pieces):
                    continue
                level = level_length(roof_profile(start, end, planes)) / line.length
                # this is along the ridge
                if level > 0.5:
                    continue
                candidates.append((round(level, 3), round(line.length, 3), start, end))

    # under a hipped roof there can be posts opposite each other both ways
    beams = []
    for level, length, start, end in sorted(candidates):
        line = LineString([start, end])
        if not any(line.crosses(LineString(beam)) for beam in beams):
            beams.append((start, end))
    return beams


class Frame(Grillage):
    """The beams of a timber frame at the level of a ceiling, that carry the roof"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcBeam"
        self.typename = "beam"
        self.yshift = 0.0
        # short posts between a beam and the roof
        self.post_ifc = "IfcMember"
        self.post_typename = None
        # these stop this far below the roof
        self.ceiling = 0.0
        # only between things with this 'unique' name, see Repeat
        self.under = "post"
        self.placed = {}
        # shared by the whole building, Molior.connect_structure() joins these
        self.frame_members = []
        # name of the Grillage that draws the purlins, it needs 'bays'
        self.purlins = None
        self.structural_material = None
        self.structural_profile = None
        for arg in args:
            self.__dict__[arg] = args[arg]

    def execute(self):
        """Generate some ifc"""
        if not self.__dict__.get("cellcomplex"):
            return
        # rooms with the same ceiling level, whatever their floor is
        ceilings = {}
        for item in self.hull.faces:
            nodes, face = item[0], item[1]["face"]
            if not (face.IsHorizontal() and self.is_wanted(face)):
                continue
            above = face.CellAbove(self.cellcomplex)
            below = face.CellBelow(self.cellcomplex)
            if above is None or below is None:
                continue
            vertices = [string_to_coor(node) for node in nodes]
            level = round(vertices[0][2], 3)
            outlines, floors, voids = ceilings.setdefault(level, ([], set(), {}))
            outlines.append(Polygon([vertex[0:2] for vertex in vertices]))
            floors.add(round(below.Elevation(), 2))
            voids[above.Get("index")] = above

        spacing = None
        if self.purlins:
            rule = self.style_object.get(self.style)["hulls"][self.purlins]
            spacing = rule["spacing"]

        for elevation, (outlines, floors, voids) in ceilings.items():
            planes = self.roof_planes(voids.values())
            ceiling = unary_union(outlines).buffer(TOLERANCE)
            posts = [
                tuple(place)
                for (name, x, y, floor), place in self.placed.items()
                if name == self.under
                and floor in floors
                and ceiling.covers(Point(place))
            ]
            # there can be one on each storey
            posts = sorted(set(posts))
            for start, end in find_beams(posts, outlines, planes):
                self.add_beam(start, end, elevation, max(floors), planes, spacing)

    def roof_planes(self, cells):
        """The sloping top of some roof spaces"""
        planes = []
        for cell in cells:
            faces_ptr = []
            cell.Faces(None, faces_ptr)
            for face in faces_ptr:
                if face.IsVertical() or face.IsHorizontal():
                    continue
                vertices_ptr = []
                face.VerticesPerimeter(vertices_ptr)
                planes.append(
                    RoofPlane(
                        [vertex.Coordinates() for vertex in vertices_ptr],
                        face.Normal(),
                    )
                )
        return planes

    def add_beam(self, start, end, elevation, floor, planes, spacing):
        """One beam and what stands on it"""
        aggregate = api.root.create_entity(
            self.file, ifc_class="IfcElementAssembly", name=self.name
        )
        api.geometry.edit_object_placement(self.file, product=aggregate)
        levels = [key for key in self.elevations if key <= floor + 0.01]
        level = self.elevations[max(levels)] if levels else 0
        assign_storey_byindex(self.file, aggregate, self.building, level)

        beam = Extrusion(
            {
                "cellcomplex": self.cellcomplex,
                "condition": "noop",
                "closed": False,
                "path": [list(start), list(end)],
                "file": self.file,
                "name": self.name,
                "elevation": elevation,
                "yshift": self.yshift,
                "normals": self.normals,
                "normal_set": self.normal_set,
                "parent_aggregate": aggregate,
                "style": self.style,
                "building": self.building,
                "level": level,
                "style_families": self.style_families,
                "style_object": self.style_object,
                "ifc": self.ifc,
                "typename": self.typename,
                "structural_material": self.structural_material,
                "structural_profile": self.structural_profile,
            }
        )
        element = beam.execute()
        self.add_member(beam, element, [*start, elevation], [*end, elevation])
        if self.post_typename:
            for point in self.post_places(start, end, planes, spacing):
                if point[2] - self.ceiling - elevation > TOLERANCE:
                    self.add_post(aggregate, point, elevation, beam)

    def post_places(self, start, end, planes, spacing):
        """Where a beam is under a ridge or a purlin, as 3D points on the roof"""
        profile = roof_profile(start, end, planes)
        if not profile:
            return []
        points = []
        top = max(point[2] for plane, *ends in profile for point in ends)
        for plane, a, b in profile:
            points += [point for point in (a, b) if top - point[2] < 0.001]
            rise = b[2] - a[2]
            if spacing is None or abs(rise) < TOLERANCE:
                continue
            for height in plane.purlin_levels(spacing):
                along = (height - a[2]) / rise
                if 0.0 <= along <= 1.0:
                    points.append([p + along * (q - p) for p, q in zip(a, b)])
        result = []
        for point in points:
            place = Point(point[0:2])
            # not over a post, or twice at the ridge
            others = [start, end, *result]
            if all(place.distance(Point(other[0:2])) > 0.1 for other in others):
                result.append([float(value) for value in point])
        return result

    def add_post(self, aggregate, point, elevation, beam):
        """A short post from the top of a beam"""
        type_product = get_type_object(
            self.file,
            self.style_object,
            ifc_type=self.post_ifc + "Type",
            stylename=self.style,
            name=self.post_typename,
        )
        profile_set = ifcopenshell.util.element.get_material(type_product)
        element = api.root.create_entity(
            self.file, ifc_class=self.post_ifc, name=self.name + " post"
        )
        api.type.assign_type(
            self.file, related_objects=[element], relating_type=type_product
        )
        api.aggregate.assign_object(
            self.file, products=[element], relating_object=aggregate
        )
        height = point[2] - self.ceiling - elevation
        api.geometry.assign_representation(
            self.file,
            product=element,
            representation=api.geometry.add_profile_representation(
                self.file,
                context=get_context_by_name(self.file, context_identifier="Body"),
                profile=profile_set.MaterialProfiles[0].Profile,
                depth=height,
            ),
        )
        api.geometry.assign_representation(
            self.file,
            product=element,
            representation=api.geometry.add_axis_representation(
                self.file,
                context=get_context_by_name(self.file, context_identifier="Axis"),
                axis=[[0.0, 0.0, 0.0], [0.0, 0.0, height]],
            ),
        )
        # square to the beam
        along = np.array(beam.path[1]) - np.array(beam.path[0])
        base = [*point[0:2], elevation]
        api.geometry.edit_object_placement(
            self.file,
            product=element,
            matrix=matrix_align(base, [*(np.array(base[0:2]) + along), elevation]),
        )
        post = Extrusion(
            {
                "name": self.name + " post",
                "style": self.style,
                "ifc": self.post_ifc,
                "typename": self.post_typename,
            }
        )
        along = along / np.linalg.norm(along)
        self.add_member(post, element, base, point, [*along.tolist(), 0.0])

    def add_member(self, part, element, start, end, axis=(0.0, 0.0, 1.0)):
        """This isn't on a Face, so it is connected to whatever it touches"""
        if self.structural_analysis_model is None or not is_load_bearing(
            get_type_object(
                self.file,
                self.style_object,
                ifc_type=part.ifc + "Type",
                stylename=part.style,
                name=part.typename,
            )
        ):
            return
        self.frame_members.append(
            self.add_curve_member(part, element, None, start, end, axis)
        )
