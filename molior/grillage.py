import collections

import numpy as np
import ifcopenshell.api.attribute
import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.structural

from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import nearest_points
from topologic_core import Face, Vertex
from .baseclass import HullClass
from .finishes import Finishes
from .geometry import (
    bay_count,
    map_to_2d,
    add_2d,
    scale_2d,
    subtract_3d,
    inset_path,
)
from .ifc import (
    add_gravity_load,
    get_site_altitude,
    add_face_topology_epsets,
    assign_storey_byindex,
    assign_structural_profile,
    get_context_by_name,
    get_line_weight,
    get_type_object,
    is_load_bearing,
)
from .extrusion import Extrusion
from .repeat import Repeat
from .shell import Shell, gravity_loads

try:
    from topologist import hulls
    from topologist.helpers import string_to_coor, el
except ImportError:
    from ..topologist import hulls
    from ..topologist.helpers import string_to_coor, el

api = ifcopenshell.api


def transform_structural_members(members, matrix):
    """Move Structural Curve Members drawn in the coordinates of a Face to where it is"""
    for member in members:
        edge = member.Representation.Representations[0].Items[0]
        for vertex in (edge.EdgeStart, edge.EdgeEnd):
            point = vertex.VertexGeometry
            point.Coordinates = [
                float(value) for value in (matrix @ [*point.Coordinates, 1.0])[0:3]
            ]
        member.Axis.DirectionRatios = [
            float(value) for value in matrix[0:3, 0:3] @ member.Axis.DirectionRatios
        ]


def cross_2d(a, b):
    return a[0] * b[1] - a[1] * b[0]


def crop_line(line, outline):
    """The part of a 2D LineString in an outline, or along the edge of it as a rafter on
    a gable is. It ends exactly on the outline"""
    polygon = Polygon([node[0:2] for node in outline])
    # rounding puts some of a line that is on the edge outside
    cropped = line.intersection(polygon.buffer(1e-6, join_style="mitre"))
    pieces = [
        LineString(
            [nearest_points(polygon, Point(piece.coords[end]))[0] for end in (0, -1)]
        )
        for piece in getattr(cropped, "geoms", [cropped])
        if piece.geom_type == "LineString" and piece.length > 0.01
    ]
    return MultiLineString(pieces)


def cut_line(line, holes):
    """Pieces of a 2D LineString outside some Polygons"""
    for hole in holes:
        line = line.difference(hole)
    return [
        piece
        for piece in getattr(line, "geoms", [line])
        if piece.geom_type == "LineString" and piece.length > 0.01
    ]


def opening_edges(holes, pieces):
    """Edges of 2D Polygons where pieces of cut lines end, as heads and sills,
    each extended along itself to the nearest pieces beyond its ends"""
    edges = []
    for hole in holes:
        coords = hole.exterior.coords
        for a, b in zip(coords[:-1], coords[1:]):
            a, b = np.array(a), np.array(b)
            vector = b - a
            if np.linalg.norm(vector) < 0.01:
                continue
            ending = False
            before, after = 0.0, 1.0
            for piece in pieces:
                p, q = np.array(piece.coords[0]), np.array(piece.coords[-1])
                along = q - p
                denominator = cross_2d(vector, along)
                if abs(denominator) < 1e-9 * np.linalg.norm(along):
                    continue
                # position on the edge, and on the piece, of the crossing
                t = cross_2d(p - a, along) / denominator
                u = cross_2d(p - a, vector) / denominator
                if not -1e-6 < u < 1.0 + 1e-6:
                    continue
                if -1e-6 < t < 1.0 + 1e-6:
                    if u < 1e-6 or u > 1.0 - 1e-6:
                        ending = True
                elif t < 0.0:
                    before = t if before == 0.0 else max(before, t)
                else:
                    after = t if after == 1.0 else min(after, t)
            if ending:
                edges.append([a + before * vector, a + after * vector])
    return [
        [[float(x) for x in start], [float(x) for x in end]] for start, end in edges
    ]


class Grillage(HullClass):
    """planar feature consisting of repeated linear elements"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.spacing = 0.45
        self.angle = 90.0
        # 'spacing' is the nearest size of bay, the lines are an equal distance apart and
        # from the edges, rather than starting from the lowest corner
        self.bays = False
        self.do_levelling = False
        # leave out Faces that slope, for ceiling joists
        self.level_only = False
        self.ifc = "IfcElementAssembly"
        self.traces = []
        self.hulls = []
        self.Extrusion = Extrusion
        self.Repeat = Repeat
        self.Shell = Shell
        self.Grillage = Grillage
        self.opening_holes = None
        # stop this far from windows and doors, as siding does. None to carry on over them
        self.clear = None
        # kN/m² on plan, None for the default of the condition, see
        # imposed_load() and snow_load()
        self.imposed_load = None
        self.snow_load = None
        for arg in args:
            self.__dict__[arg] = args[arg]

    def execute(self):
        """Generate some ifc"""

        myconfig = self.style_object.get(self.style)
        self.structural_members = []
        faces = [
            face
            for face in self.hull.faces
            if self.is_wanted(face[1]["face"])
            and (face[1]["face"].IsHorizontal() or not self.level_only)
        ]
        if not faces:
            return

        aggregate = api.root.create_entity(
            self.file,
            ifc_class=self.ifc,
            name=self.name,
        )
        api.geometry.edit_object_placement(
            self.file,
            product=aggregate,
        )

        elevation = None
        for face in faces:
            # grillages are mapped from above
            if face[1]["face"].IsUpward() or face[1]["face"].IsVertical():
                normal = face[1]["face"].Normal()
            else:
                normal = subtract_3d([0.0, 0.0, 0.0], face[1]["face"].Normal())

            vertices = [[*string_to_coor(node_str)] for node_str in face[0]]

            # need this for boundaries
            nodes_2d, matrix, normal_x = map_to_2d(vertices, normal)

            # levelling
            ref_direction = None
            if self.do_levelling:
                ref_direction = [float(normal_x[2]), -float(normal_x[1])]

            for vertex in vertices:
                if elevation is None or vertex[2] < elevation:
                    elevation = el(vertex[2])

            face_aggregate = api.root.create_entity(
                self.file,
                ifc_class=self.ifc,
                name=self.name,
            )
            api.aggregate.assign_object(
                self.file,
                products=[face_aggregate],
                relating_object=aggregate,
            )
            add_face_topology_epsets(
                self.file,
                face_aggregate,
                face[1]["face"],
                face[1]["back_cell"],
                face[1]["front_cell"],
            )
            api.geometry.edit_object_placement(
                self.file,
                product=face_aggregate,
            )

            if face_aggregate.is_a("IfcVirtualElement"):
                continue
            if not self.do_representation:
                continue

            # structural members made for this face, in the coordinates of the face
            face_members = []

            # generate repeating grillage elements

            # roof timbers carry on past the wall to the eaves
            outline = self.oversail(face[1]["face"], nodes_2d, matrix)
            lift = self.get_lift(vertices, matrix)
            points = inset_path(outline, inset=self.inset)
            if len(points) < 3:
                continue

            # create a Topologic Face for slicing
            topologic_face = Face.ByVertices(
                [Vertex.ByCoordinates(*node, 0.0) for node in points]
            )
            angle = np.deg2rad(self.slice_angle(points))
            spacing, origin = self.spacing, [0.0, 0.0]
            if self.bays:
                spacing, origin = self.bay_lines(points, angle)
            cropped_faces, cropped_edges = topologic_face.ParallelSlice(
                spacing, angle, origin
            )

            # what is drawn on this Face that isn't in the structural model
            finishes = Finishes()

            # recursively process cropped faces

            if self.hulls:
                cropped_hulls = hulls.Hulls()
                for cropped_face in cropped_faces:
                    cropped_hulls.add_face(
                        self.name,
                        self.style,
                        face=cropped_face,
                        front_cell=None,
                        back_cell=None,
                    )
                cropped_hulls.process()
                myhull = cropped_hulls.hulls[self.name][self.style]

                for condition in self.hulls:
                    for name in myconfig["hulls"]:
                        if name == condition:
                            config = myconfig["hulls"][name]
                            vals = {
                                "cellcomplex": self.cellcomplex,
                                "elevations": self.elevations,
                                "file": self.file,
                                "building": self.building,
                                # the infill between the lines isn't structure
                                "structural_analysis_model": (
                                    self.structural_analysis_model
                                    if config["class"] == "Grillage"
                                    else None
                                ),
                                "finishes": finishes,
                                "name": name,
                                "normals": self.normals,
                                "normal_set": self.normal_set,
                                "parent_aggregate": face_aggregate,
                                "style": self.style,
                                "hull": myhull[0],
                                "style_families": self.style_families,
                                "style_object": self.style_object,
                            }
                            vals.update(config)
                            part = getattr(self, config["class"])(vals)
                            part.execute()
                            if config["class"] == "Grillage":
                                face_members.extend(part.structural_members)

            # windows and doors of a Wall on this Face, in the coordinates of the face
            holes = []
            if self.opening_holes is not None and self.structural_analysis_model:
                inverse = np.linalg.inv(matrix)
                holes = [
                    Polygon([(inverse @ [*point, 1.0])[0:2] for point in hole])
                    for hole in self.opening_holes(face[1]["face"], vertices, 0.0)
                ]
            # the infill is cut by openings too
            weight = finishes.total()
            if holes:
                outline_area = Polygon(points).area
                weight *= (
                    max(0.0, outline_area - sum(hole.area for hole in holes))
                    / outline_area
                )
            cut_parts = {}
            cut_pieces = collections.defaultdict(list)
            # structural members of the lines, with their lengths
            line_members = []
            line_types = {}
            line_weights = {}

            # multiple linear elements on this Face

            for start, end in self.drawn_lines(cropped_edges, face, vertices, matrix):
                vector = subtract_3d(end, start)
                length = float(np.linalg.norm(vector))
                direction = [value / length for value in vector]

                # draw from left to right, bottom to top

                if (abs(direction[0]) < 0.00001 and direction[1] < 0.0) or direction[
                    0
                ] < 0.0:
                    start, end = end, start
                    direction = [-direction[0], -direction[1], -direction[2]]

                bends = None
                if lift is not None:
                    bends = lift.bends(start, end)

                # edges are drawn with traces

                for condition in self.traces:
                    for name in myconfig["traces"]:
                        if name == condition:
                            config = myconfig["traces"][name]
                            vals = {
                                "cellcomplex": self.cellcomplex,
                                "closed": False,
                                "path": [
                                    list(start[0:2]),
                                    add_2d(
                                        start,
                                        scale_2d(
                                            direction,
                                            length,
                                        ),
                                    ),
                                ],
                                "ref_direction": ref_direction,
                                "bends": bends,
                                "file": self.file,
                                "name": name,
                                "elevation": self.elevation,
                                "normals": self.normals,
                                "normal_set": self.normal_set,
                                "parent_aggregate": face_aggregate,
                                "style": self.style,
                                "building": self.building,
                                "structural_analysis_model": self.structural_analysis_model,
                                "level": self.level,
                                "style_families": self.style_families,
                                "style_object": self.style_object,
                            }
                            vals.update(config)
                            part = getattr(self, config["class"])(vals)
                            element = part.execute()
                            if name not in line_types:
                                line_types[name] = get_type_object(
                                    self.file,
                                    self.style_object,
                                    ifc_type=part.ifc + "Type",
                                    stylename=part.style,
                                    name=part.typename,
                                )
                                line_weights[name] = get_line_weight(line_types[name])
                            # as far as the eaves, less what is a structural member
                            weight += length * line_weights[name]
                            if (
                                self.structural_analysis_model is not None
                                and (
                                    element.is_a("IfcMember") or element.is_a("IfcBeam")
                                )
                                and is_load_bearing(line_types[name])
                            ):
                                line = LineString(
                                    [
                                        start[0:2],
                                        add_2d(start, scale_2d(direction, length)),
                                    ]
                                )
                                cut_parts[name] = part
                                # an analysis stops at the wall, there is nothing for
                                # the end of an overhang to connect to
                                if outline is not nodes_2d or self.inset < 0.0:
                                    line = crop_line(line, nodes_2d)
                                weight -= line.length * line_weights[name]
                                for piece in cut_line(line, holes):
                                    cut_pieces[name].append(piece)
                                    member = self.add_curve_member(
                                        part,
                                        element,
                                        face,
                                        [*piece.coords[0], 0.0],
                                        [*piece.coords[-1], 0.0],
                                    )
                                    face_members.append(member)
                                    line_members.append((member, piece.length))

            # heads and sills of openings carry the studs cut by them
            for name, part in cut_parts.items():
                for start, end in opening_edges(holes, cut_pieces[name]):
                    face_members.append(
                        self.add_curve_member(
                            part, None, face, [*start, 0.0], [*end, 0.0]
                        )
                    )

            if self.finishes is not None:
                index = face[1]["face"].Get("index")
                self.finishes.add_weight(index, weight)
                self.finishes.add_lines(
                    index, line_members, is_carried=self.imposed_load == 0.0
                )

            # loads on the Face are shared by the length of its lines
            length = sum(piece_length for member, piece_length in line_members)
            for name, load in gravity_loads(
                getattr(self, "condition", None),
                normal,
                get_site_altitude(self.structural_analysis_model),
                self.imposed_load,
                self.snow_load,
            ).items():
                if load > 0.0 and length > 0.0:
                    load *= Polygon(nodes_2d).area / length
                    for member, piece_length in line_members:
                        add_gravity_load(
                            self.file,
                            self.structural_analysis_model,
                            member,
                            load,
                            name,
                        )

            # members of this face, and of grillages within it, move with it
            transform_structural_members(face_members, matrix)
            self.structural_members.extend(face_members)

            api.geometry.edit_object_placement(
                self.file,
                product=face_aggregate,
                matrix=matrix,
                should_transform_children=True,
            )

        level = 0
        if elevation in self.elevations:
            level = self.elevations[elevation]
        if self.parent_aggregate is not None:
            api.aggregate.assign_object(
                self.file,
                products=[aggregate],
                relating_object=self.parent_aggregate,
            )
        else:
            assign_storey_byindex(self.file, aggregate, self.building, level)

    def drawn_lines(self, edges, face, vertices, matrix):
        """Ends of each line, in the coordinates of the face, cut at windows and doors if
        'clear' is given"""
        lines = [
            (edge.StartVertex().Coordinates(), edge.EndVertex().Coordinates())
            for edge in edges
        ]
        if self.clear is None or self.opening_holes is None:
            return lines
        inverse = np.linalg.inv(matrix)
        holes = [
            Polygon([(inverse @ [*point, 1.0])[0:2] for point in hole]).buffer(
                self.clear, join_style="mitre"
            )
            for hole in self.opening_holes(face[1]["face"], vertices, 0.0)
        ]
        return [
            ([*piece.coords[0], 0.0], [*piece.coords[-1], 0.0])
            for start, end in lines
            for piece in cut_line(LineString([start[0:2], end[0:2]]), holes)
        ]

    def slice_angle(self, points):
        """Direction of the lines in degrees, 'short' is across the narrowest way as
        with floor joists"""
        if self.angle != "short":
            return self.angle
        coords = list(Polygon(points).minimum_rotated_rectangle.exterior.coords)
        a, b, c = [np.array(coord[0:2]) for coord in coords[0:3]]
        vector = b - a if np.linalg.norm(b - a) < np.linalg.norm(c - b) else c - b
        return float(np.degrees(np.arctan2(vector[1], vector[0])))

    def bay_lines(self, points, angle):
        """Distance between lines that divide an outline equally, and a point on one"""
        across = np.array([-np.sin(angle), np.cos(angle)])
        offsets = [float(across @ np.array(point[0:2])) for point in points]
        low, high = min(offsets), max(offsets)
        spacing = (high - low) / bay_count(high - low, self.spacing)
        return spacing, (across * low).tolist()

    def add_curve_member(self, part, element, face, start, end, axis=(0.0, 0.0, 1.0)):
        """A Structural Curve Member for a linear Element drawn by a trace, from
        start to end in the coordinates of the face, with the face normal as Axis,
        or with no Element for the head or sill of an opening, or no face if it
        isn't on one"""
        reference_context = get_context_by_name(
            self.file, context_identifier="Reference", target_view="GRAPH_VIEW"
        )
        structural_member = api.root.create_entity(
            self.file,
            ifc_class="IfcStructuralCurveMember",
            name=part.style + "/" + part.name,
            predefined_type="RIGID_JOINED_MEMBER",
        )
        if element is not None:
            api.structural.assign_product(
                self.file,
                relating_product=structural_member,
                related_object=element,
            )
        if face is not None:
            add_face_topology_epsets(
                self.file,
                structural_member,
                face[1]["face"],
                face[1]["back_cell"],
                face[1]["front_cell"],
            )
        structural_member.Axis = self.file.createIfcDirection(list(axis))
        api.structural.assign_structural_analysis_model(
            self.file,
            products=[structural_member],
            structural_analysis_model=self.structural_analysis_model,
        )
        api.geometry.assign_representation(
            self.file,
            product=structural_member,
            representation=api.geometry.add_topology_representation(
                self.file,
                context=reference_context,
                item=self.file.createIfcEdge(
                    self.file.createIfcVertexPoint(
                        self.file.createIfcCartesianPoint(start)
                    ),
                    self.file.createIfcVertexPoint(
                        self.file.createIfcCartesianPoint(end)
                    ),
                ),
            ),
        )
        assign_structural_profile(
            self.file,
            structural_member,
            get_type_object(
                self.file,
                self.style_object,
                ifc_type=part.ifc + "Type",
                stylename=part.style,
                name=part.typename,
            ),
            self.style_object,
            stylename=part.style,
            profile=part.structural_profile,
            material=part.structural_material,
            default_profile=[
                "IfcRectangleProfileDef",
                {"ProfileType": "AREA", "XDim": 0.2, "YDim": 0.3},
            ],
        )
        return structural_member
