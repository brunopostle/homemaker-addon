from math import hypot, pi

from shapely.geometry import LineString, Polygon

from .geometry import (
    add_2d,
    angle_2d,
    distance_2d,
    normalise_2d,
    normalise_3d,
    offset_edges,
    points_2line,
    scale_2d,
    subtract_2d,
    subtract_3d,
    line_intersection,
    transform,
    x_product_3d,
)
from .eaves import Lift, eaves_of_outline, join_eaves
from .ifc import add_pset

try:
    from topologist.helpers import string_to_coor
except ImportError:
    from ..topologist.helpers import string_to_coor


class BaseClass:
    """A generic building object"""

    def __init__(self, args=None):
        args = args or {}
        self.do_representation = True
        self.elevation = 0.0
        self.extension = 0.0
        self.guid = "my building"
        self.height = 0.0
        self.inner = 0.08
        self.inset = 0.0
        self.level = 0
        self.name = "base-class"
        self.offset = -0.25
        self.parent_aggregate = None
        self.plot = "my plot"
        self.psets = {}
        self.style = "default"
        self.file = None
        # where to put the weight of what isn't structure, see Finishes
        self.finishes = None
        self.ifc = "IfcBuildingElementProxy"
        self.typename = "my type"
        for arg in args:
            self.__dict__[arg] = args[arg]

    def edge_at(self, edges_ptr, middle):
        """The Edge with this centre, if there is one"""
        for edge in edges_ptr:
            offset = subtract_3d(edge.Centroid().Coordinates(), middle)
            if max(abs(value) for value in offset) < 0.001:
                return edge
        return None

    def is_over_wall(self, face, edge):
        """Is there a wall under this Edge of a roof that the roof goes past? False if it
        belongs to the building next door, None if there isn't a wall"""
        wall = face.WallBelowEdge(edge, self.cellcomplex)
        if wall is None:
            return None
        return not self.style_object.is_party_wall(wall.Get("stylename"))

    def eaves_of_faces(self, faces):
        """The level eaves of some roof Faces, these are pairs of an outline and a Face"""
        eaves = []
        for outline, face in faces:
            edges_ptr = []
            face.Edges(None, edges_ptr)
            walls = []
            for start, end in zip(outline, outline[1:] + outline[:1]):
                middle = [(a + b) / 2 for a, b in zip(start, end)]
                edge = self.edge_at(edges_ptr, middle)
                walls.append(None if edge is None else self.is_over_wall(face, edge))
            eaves.extend(eaves_of_outline(outline, walls))
        return join_eaves(eaves)

    def add_psets(self, product):
        """self.psets is a dictionary of Psets, add them to an Ifc product"""
        for name, properties in self.psets.items():
            add_pset(self.file, product, name, properties)


class HullClass(BaseClass):
    """A building object that covers some Faces"""

    def __init__(self, args=None):
        # distance that a roof oversails the walls below, on plan. The 'verge' is over
        # a gable, the same if this isn't given
        self.overhang = 0.0
        self.verge = None
        # height that the eaves go up at a corner, for each metre past the wall, and
        # the distance from the corner that this starts, see eaves.py
        self.rise = 0.0
        self.curve = 3.0
        self.eaves = None
        # floors to draw, some of 'ground', 'upper' and 'yard'. None for all of them
        self.where = None
        super().__init__(args)

    def is_wanted(self, face):
        """Does the rule apply to this Face? see Face.FloorKind()"""
        if self.where is None or not self.__dict__.get("cellcomplex"):
            return True
        where = [self.where] if isinstance(self.where, str) else self.where
        return face.FloorKind(self.cellcomplex) in where

    def oversail(self, face, nodes_2d, matrix):
        """Extend the outline of a roof Face past the walls below it, but not over the
        building next door. 'matrix' puts the outline in place"""
        verge = self.overhang if self.verge is None else self.verge
        if not (self.overhang or verge) or not self.__dict__.get("cellcomplex"):
            return nodes_2d
        edges_ptr = []
        face.Edges(None, edges_ptr)
        nodes = [transform(matrix, [*node[0:2], 0.0]) for node in nodes_2d]
        distances = []
        for index, start in enumerate(nodes):
            end = nodes[(index + 1) % len(nodes)]
            middle = [(a + b) / 2 for a, b in zip(start, end)]
            distance = 0.0
            edge = self.edge_at(edges_ptr, middle)
            if edge is not None and self.is_over_wall(face, edge):
                distance = self.overhang if edge.IsHorizontal() else verge
                # these are distances on plan, the outline is on the slope
                along = normalise_3d(subtract_3d(end, start))
                normal = [matrix[i][2] for i in range(3)]
                outwards = x_product_3d(along, normal)
                distance /= max(0.1, hypot(outwards[0], outwards[1]))
            distances.append(distance)
        return offset_edges([list(node[0:2]) for node in nodes_2d], distances)

    def get_lift(self, vertices, matrix):
        """How the eaves of a Face go up towards the corners, None if they don't.
        'matrix' puts the 2D outline of the Face in place"""
        if not self.rise or not self.__dict__.get("cellcomplex"):
            return None
        if self.eaves is None:
            self.eaves = self.eaves_of_faces(
                [
                    ([string_to_coor(node) for node in item[0]], item[1]["face"])
                    for item in self.hull.faces
                ]
            )
        lift = Lift(self.eaves, vertices, matrix, self.rise, self.curve)
        return lift if lift.eaves else None


class TraceClass(BaseClass):
    """A building object that follows a path"""

    def segment_face(self, index):
        """The Face that a segment of the path is part of, if there is one"""
        chain = self.__dict__.get("chain")
        if chain is None:
            return None
        return chain.graph[chain.edges()[index][0]][1]["face"]

    def is_level(self, index):
        """Is the top of the wall level here? rather than a gable"""
        face = self.segment_face(index)
        if face is None:
            return True
        edges_ptr = []
        face.EdgesCrop(edges_ptr)
        return not edges_ptr

    def is_built_over(self, index):
        """Is there a wall standing on top of this side of an outside Cell?"""
        face = self.segment_face(index)
        return (
            face is not None
            and bool(self.__dict__.get("cellcomplex"))
            and bool(face.WallsAbove(self.cellcomplex))
        )

    def is_unsupported(self, index):
        """Is there no wall below this side of a wall? as for one that stands on a roof"""
        face = self.segment_face(index)
        if face is None or not self.__dict__.get("cellcomplex"):
            return False
        edges_ptr = []
        face.EdgesBottom(edges_ptr)
        return not any(
            other.IsVertical() and not other.IsSame(face) and other.IsBelowEdge(edge)
            for edge in edges_ptr
            for other in edge.Faces_Cached(self.cellcomplex)
        )

    def height_at(self, index, point):
        """Height of the wall at a point on the path, less than the height of the trace
        if it is under a sloping roof"""
        face = self.segment_face(index)
        if face is None or self.is_level(index):
            return self.height
        vertices_ptr = []
        face.VerticesPerimeter(vertices_ptr)
        origin, direction = self.corner_coor(index), self.direction_segment(index)

        def along(coor):
            offset = subtract_2d(coor, origin)
            return offset[0] * direction[0] + offset[1] * direction[1]

        outline = Polygon(
            [
                (along(vertex.Coordinates()), vertex.Coordinates()[2])
                for vertex in vertices_ptr
            ]
        )
        # just inside, or a post at the end misses it
        x = min(max(along(point), 0.001), self.length_segment(index) - 0.001)
        bounds = outline.bounds
        line = LineString([(x, bounds[1] - 1.0), (x, bounds[3] + 1.0)])
        crossing = outline.intersection(line)
        if crossing.is_empty:
            return self.height
        return min(self.height, crossing.bounds[3] - self.elevation)

    def segments(self):
        """Number of segments in the path taking account for being closed or not"""
        segments = len(self.path)
        if not self.closed:
            segments -= 1
        return segments

    def length_segment(self, index):
        """Distance between vertices of this segment"""
        return distance_2d(self.corner_coor(index), self.corner_coor(index + 1))

    def angle_segment(self, index):
        """Angle of segment, degrees anticlockwise from 'east'"""
        return angle_2d(self.corner_coor(index), self.corner_coor(index + 1)) * 180 / pi

    def direction_segment(self, index):
        """Normalised 2D direction vector of segment"""
        return normalise_2d(
            subtract_2d(self.corner_coor(index + 1), self.corner_coor(index))
        )

    def normal_segment(self, index):
        """2D normal right-hand side"""
        vector = self.direction_segment(index)
        return [vector[1], 0 - vector[0]]

    def structural_level(self, face, level):
        """Elevations of traces are rounded, but the surfaces and rafters that a
        structural member is joined to are exactly on the Face. This is the elevation
        of a corner of the Face if there is one here"""
        vertices_ptr = []
        face.VerticesPerimeter(vertices_ptr)
        nearest = min(
            (vertex.Z() for vertex in vertices_ptr), key=lambda z: abs(z - level)
        )
        return nearest if abs(nearest - level) < 0.001 else level

    def corner_coor(self, index):
        """2D coordinates of a corner"""
        while index >= len(self.path):
            index -= len(self.path)
        while index < 0:
            index += len(self.path)
        return self.path[index]

    def clipping_plane(self, index):
        """A plane defined by x, y & z directions and a point on the plane"""
        mitre = normalise_2d(
            add_2d(self.normal_segment(index), self.normal_segment(index - 1))
        )
        coor = self.corner_coor(index)
        return [
            [mitre[0], 0.0, mitre[1], coor[0]],
            [mitre[1], 0.0, -mitre[0], coor[1]],
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]

    def mitre_set(self, index):
        """Which normals say how to mitre this end of an open path? None if it is square.
        An arcade between a gallery and a yard ends against the side of another wall,
        so an 'open' wall is only mitred if it is on the outside of the mesh"""
        if self.condition == "external":
            return self.normal_set
        chain = self.__dict__.get("chain")
        if (
            self.condition != "open"
            or chain is None
            or not self.__dict__.get("cellcomplex")
        ):
            return None
        node = list(chain.graph)[0 if index == 0 else -1]
        if chain.graph[node][1]["face"].IsWorld(self.cellcomplex):
            return "open-" + self.normal_set
        return None

    def corner_offset(self, index, distance):
        """2D coordinates of a corner offset by an arbitrary distance"""
        offset_a = scale_2d(distance, self.normal_segment(index - 1))
        offset_b = scale_2d(distance, self.normal_segment(index))

        # line equations of offset edges
        line_a = points_2line(
            add_2d(self.corner_coor(index - 1), offset_a),
            add_2d(self.corner_coor(index), offset_a),
        )
        line_b = points_2line(
            add_2d(self.corner_coor(index), offset_b),
            add_2d(self.corner_coor(index + 1), offset_b),
        )

        # deal with ends of open paths
        if not self.closed and index in (len(self.path) - 1, 0):
            coor = self.corner_coor(index)
            string = str(coor[0]) + "__" + str(coor[1]) + "__" + str(self.elevation)
            normal_set = self.mitre_set(index)
            if normal_set in self.normals:
                normal_map = self.normals[normal_set]
                if string in normal_map:
                    # we have a stashed normal for this corner
                    line_mitre = points_2line(coor, add_2d(coor, normal_map[string]))
                    if index == len(self.path) - 1:
                        return line_intersection(line_a, line_mitre)
                    if index == 0:
                        return line_intersection(line_b, line_mitre)

            if index == len(self.path) - 1:
                return add_2d(self.corner_coor(index), offset_a)
            if index == 0:
                return add_2d(self.corner_coor(index), offset_b)

        # deal with non-end corners
        if abs(distance_2d([0.0, 0.0], subtract_2d(offset_a, offset_b))) < 0.0000000001:
            return add_2d(self.corner_coor(index), offset_a)

        return line_intersection(line_a, line_b)

    def corner_in(self, index):
        """offset inside corner"""
        return self.corner_offset(index, -self.inner)

    def corner_out(self, index):
        """offset outside corner"""
        return self.corner_offset(index, -self.offset)

    def extension_start(self):
        """extend the start of an open path"""
        extension = self.extension
        if self.length_segment(0) + extension < 0:
            extension = -self.length_segment(0)
        return scale_2d(self.direction_segment(0), -extension)

    def extension_end(self):
        """extend the end of an open path"""
        extension = self.extension
        if self.length_segment(0) + extension < 0:
            extension = -self.length_segment(0)
        return scale_2d(self.direction_segment(-2), extension)
