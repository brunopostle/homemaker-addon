import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.type
from shapely.geometry import LineString, Point, Polygon

from .baseclass import BaseClass
from .geometry import distance_2d, matrix_align, normalise_2d, subtract_2d
from .ifc import assign_storey_byindex, get_type_object

try:
    from topologist.cellcomplex import ridges
    from topologist.helpers import el, string_to_coor
except ImportError:
    from ..topologist.cellcomplex import ridges
    from ..topologist.helpers import el, string_to_coor

api = ifcopenshell.api


def outline_2d(face):
    """The outline of a Face on plan"""
    vertices_ptr = []
    face.VerticesPerimeter(vertices_ptr)
    return Polygon([vertex.Coordinates()[0:2] for vertex in vertices_ptr])


def height_above(roof, coor):
    """Height of the highest part of a roof at a 2D point, None if there isn't any.
    'roof' is a list of Faces and their outlines"""
    heights = []
    for face, outline in roof:
        if outline.distance(Point(coor[0:2])) < 0.01:
            a, b, c, d = face.Plane()
            heights.append(-(a * coor[0] + b * coor[1] + d) / c)
    return max(heights, default=None)


class Chimney(BaseClass):
    """A chimney stack at the top of each gable in a hull, or for each wall or floor"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcChimney"
        # a gable has to be this wide to have a stack, a dormer or porch doesn't
        self.min_width = 4.0
        # 'gable', or 'wall' for a stack through the roof above each wall, or 'floor' for
        # one that stands in the middle of each floor
        self.place = "gable"
        # width of the stack, one in a side wall is kept clear of windows and doors
        self.width = 0.0
        # there is only one in the same place, this is shared by the whole building
        self.placed = {}
        for arg in args:
            self.__dict__[arg] = args[arg]

    def gables(self):
        """The apex, outward direction and lowest point of each gable. This may be in
        pieces, if there is a wall under the ridge"""
        planes = {}
        for face in self.hull.faces:
            normal = face[1]["face"].Normal()
            if abs(normal[2]) > 0.001:
                continue
            vertices = [string_to_coor(node) for node in face[0]]
            distance = sum(normal[i] * vertices[0][i] for i in (0, 1))
            key = tuple(round(value, 2) + 0.0 for value in (*normal[0:2], distance))
            planes.setdefault(key, [normal, []])[1].extend(vertices)

        result = []
        for normal, vertices in planes.values():
            # left to right as seen from outside
            along = [-normal[1], normal[0]]
            top = max(vertex[2] for vertex in vertices)
            peaks = [vertex for vertex in vertices if vertex[2] > top - 0.001]

            def position(vertex):
                return vertex[0] * along[0] + vertex[1] * along[1]

            positions = [position(vertex) for vertex in vertices]
            peak = position(peaks[0])
            if (
                max(position(vertex) for vertex in peaks) - peak > 0.001
                or peak - min(position(vertex) for vertex in peaks) > 0.001
            ):
                # the top is level
                continue
            left, right = peak - min(positions), max(positions) - peak
            # the high side of a lean-to isn't a gable
            if left + right < self.min_width or min(left, right) < self.min_width / 4:
                continue
            result.append((peaks[0], normal, min(vertex[2] for vertex in vertices)))
        return result

    def walls(self):
        """The same for a stack above each wall. This is on the ridge if it crosses the
        wall, otherwise it is near the middle"""
        if not self.__dict__.get("cellcomplex"):
            return []
        faces_ptr = []
        self.cellcomplex.Faces(None, faces_ptr)
        roof = [
            (face, outline_2d(face))
            for face in faces_ptr
            if face.IsWorld(self.cellcomplex)
            and face.IsUpward()
            and not face.IsVertical()
            and not face.IsYardTop(self.cellcomplex)
        ]
        ridge_lines = [
            LineString([vertex.Coordinates() for vertex in (start, end)])
            for start, end in (
                (edge.StartVertex(), edge.EndVertex())
                for edge, _, _ in ridges(self.cellcomplex, faces_ptr)
            )
        ]

        planes = {}
        for item in self.hull.faces:
            face = item[1]["face"]
            normal = face.Normal()
            if abs(normal[2]) > 0.001:
                continue
            # parts of an internal wall can face either way
            if face.IsInternal(self.cellcomplex) and (
                normal[0] < -0.001 or (abs(normal[0]) < 0.001 and normal[1] < 0.0)
            ):
                normal = [-value for value in normal]
            vertices = [string_to_coor(node) for node in item[0]]
            distance = sum(normal[i] * vertices[0][i] for i in (0, 1))
            key = tuple(round(value, 2) + 0.0 for value in (*normal[0:2], distance))
            planes.setdefault(key, [normal, []])[1].append((face, vertices))

        result = []
        for normal, parts in planes.values():
            along = [-normal[1], normal[0]]
            origin = parts[0][1][0]

            def position(coor):
                return sum(along[i] * (coor[i] - origin[i]) for i in (0, 1))

            def point(distance):
                return [origin[i] + along[i] * distance for i in (0, 1)]

            vertices = [vertex for _, outline in parts for vertex in outline]
            positions = [position(vertex) for vertex in vertices]
            left, right = min(positions), max(positions)
            middle = (left + right) / 2

            crossings = []
            wall = LineString([point(left), point(right)])
            for line in ridge_lines:
                nearest = wall.intersection(line.buffer(0.001))
                # a wall that follows the ridge isn't crossed by it
                if nearest.is_empty or nearest.length > 0.1:
                    continue
                top = line.coords[0][2]
                centre = nearest.centroid.coords[0]
                height = height_above(roof, centre)
                if height is not None and top > height - 0.01:
                    crossings.append((-top, abs(position(centre) - middle), centre))
            if crossings:
                if not parts[0][0].IsInternal(self.cellcomplex):
                    # this is a gable, which has its own rule
                    continue
                distance = position(min(crossings)[2])
            else:
                distance = self.clear_position(
                    left,
                    right,
                    [
                        sorted(position(coor) for coor in gap)
                        for face, _ in parts
                        for gap in self.trim_gaps(face, every=True)
                    ],
                )
            place = point(distance)
            height = height_above(roof, place)
            if height is None:
                continue
            result.append(
                ([*place, height], normal, min(vertex[2] for vertex in vertices))
            )
        return result

    def clear_position(self, left, right, gaps):
        """The nearest place to the middle of a wall where a stack isn't over a window or
        door, the middle if there isn't one. 'gaps' are the two sides of each opening"""
        middle = (left + right) / 2
        half = self.width / 2
        places = [middle]
        for start, end in gaps:
            places += [start - half, end + half]
        for place in sorted(places, key=lambda place: abs(place - middle)):
            if place - half < left - 0.001 or place + half > right + 0.001:
                continue
            if all(
                place + half < start + 0.001 or place - half > end - 0.001
                for start, end in gaps
            ):
                return place
        return middle

    def floors(self):
        """The same for a stack that stands in the middle of each floor, it is square to
        the longest side"""
        result = []
        for item in self.hull.faces:
            if not item[1]["face"].IsHorizontal():
                continue
            vertices = [string_to_coor(node) for node in item[0]]
            outline = Polygon([vertex[0:2] for vertex in vertices])
            centre = outline.centroid
            if not outline.contains(centre):
                centre = outline.representative_point()
            start, end = max(
                zip(vertices, vertices[1:] + vertices[:1]),
                key=lambda side: round(distance_2d(side[0], side[1]), 3),
            )
            along = normalise_2d(subtract_2d(end, start))
            bottom = vertices[0][2]
            result.append(
                ([centre.x, centre.y, bottom], [along[1], -along[0], 0.0], bottom)
            )
        return result

    def trim_gaps(self, face, every=False):
        """Openings in the Wall on a Face, replaced by Molior.trim_gaps()"""
        return []

    def execute(self):
        """Generate some ifc"""
        places = {"gable": self.gables, "wall": self.walls, "floor": self.floors}
        for apex, normal, bottom in places[self.place]():
            key = ("chimney", *(round(value, 2) + 0.0 for value in apex[0:2]))
            if key in self.placed:
                continue
            self.placed[key] = apex[0:2]
            element = api.root.create_entity(
                self.file, ifc_class=self.ifc, name=self.name
            )
            api.type.assign_type(
                self.file,
                related_objects=[element],
                relating_type=get_type_object(
                    self.file,
                    self.style_object,
                    ifc_type=self.ifc + "Type",
                    stylename=self.style,
                    name=self.typename,
                ),
            )
            # the origin is on the outside face of the wall, the same as a window
            origin = [
                apex[0] - self.offset * normal[0],
                apex[1] - self.offset * normal[1],
                apex[2],
            ]
            api.geometry.edit_object_placement(
                self.file,
                product=element,
                matrix=matrix_align(
                    origin, [origin[0] - normal[1], origin[1] + normal[0], apex[2]]
                ),
            )
            assign_storey_byindex(
                self.file, element, self.building, self.elevations.get(el(bottom), 0)
            )
