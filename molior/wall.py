import ifcopenshell.api.boundary
import ifcopenshell.api.geometry
import ifcopenshell.api.structural
import ifcopenshell.api.type
import ifcopenshell.api.feature
import ifcopenshell.geom
import numpy as np
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from topologic_core import Vertex, Edge, Face, FaceUtility
from .baseclass import TraceClass
from .geometry import (
    polygon_area_3d,
    arch_outline,
    bay_count,
    matrix_align,
    add_2d,
    scale_2d,
    distance_2d,
    subtract_2d,
    subtract_3d,
    add_3d,
    transform,
    map_to_2d_simple,
)
from .ifc import (
    add_face_topology_epsets,
    create_extruded_area_solid,
    clip_solid,
    create_face_surface,
    assign_layer_style,
    assign_storey_byindex,
    get_type_object,
    get_context_by_name,
    get_finish_weight,
    get_layers_weight,
    get_structural_layer,
    get_thickness,
    is_load_bearing,
    create_closed_profile_from_points,
)

try:
    from topologist.helpers import el
except ImportError:
    from ..topologist.helpers import el

api = ifcopenshell.api


def door_cell(back_cell, front_cell):
    """The Cell a door opens into, and belongs to: the inside one, or the more
    private one, with the greater 'separation'"""
    if front_cell is None or front_cell.IsOutside():
        return back_cell
    if back_cell is None or back_cell.IsOutside():
        return front_cell
    front = front_cell.Get("separation")
    back = back_cell.Get("separation")
    if front is not None and back is not None and float(front) > float(back):
        return front_cell
    return back_cell


def is_covered(cell, cellcomplex):
    """Is there a room above any part of this Cell? a roof space isn't a room"""
    cells_ptr = []
    cell.CellsAbove(cellcomplex, cells_ptr)
    return any(not other.IsOutside() and other.Usage() != "void" for other in cells_ptr)


# rooms that have rules in openings.yml, any other is the same as 'living'
ROOMS = {
    "bedroom": "bedroom",
    "circulation": "circulation",
    "kitchen": "kitchen",
    "stair": "circulation",
    "toilet": "toilet",
    "utility": "kitchen",
}


def inside_door(type_a, type_b):
    """Opening rule for a door between two rooms. The most private room decides, so
    there isn't an open arch to a bedroom, and circulation only has its own rule when
    it is on both sides"""
    if {type_a, type_b} == {"kitchen", "living"}:
        return "kitchen living inside door"
    rooms = [ROOMS.get(usage, "living") for usage in (type_a, type_b)]
    for room in ("toilet", "bedroom", "kitchen", "living"):
        if room in rooms:
            return f"{room} inside door"
    return "circulation inside door"


class Wall(TraceClass):
    """A vertical wall, internal or external"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ceiling = 0.35
        # depth of eaves etc. below the top of the wall, that lintels keep clear of
        self.trim = 0.0
        # Type of the wall around a roof space, None if it is the same as other walls
        self.gable_typename = None
        # width of the bays of a timber frame, see fit_bays(), and half that of a post
        self.bay = 0.0
        self.post = 0.0
        self.ifc = "IfcWall"
        self.party_wall = False
        # None to take them from the Type, see get_structural_layer()
        self.structural_material = None
        self.structural_thickness = None
        self.openings = []
        self.path = []
        # where doors ought to go, keyed by Face index, see molior.stair
        self.door_targets = {}
        # Molior may place the openings of every wall before building any
        self.openings_planned = False
        for arg in args:
            self.__dict__[arg] = args[arg]

    def execute(self):
        """Generate some ifc"""

        #  contexts

        body_context = get_context_by_name(self.file, context_identifier="Body")
        axis_context = get_context_by_name(
            self.file, context_identifier="Axis", parent_context_identifier="Plan"
        )
        clearance_context = get_context_by_name(
            self.file, context_identifier="Clearance"
        )

        if not self.openings_planned:
            self.init_openings()

        # traces have one or more segments, aggregate them
        aggregate = api.root.create_entity(
            self.file,
            ifc_class="IfcElementAssembly",
            name=self.name,
        )
        api.geometry.edit_object_placement(
            self.file,
            product=aggregate,
            matrix=matrix_align(
                [*self.corner_coor(0), self.elevation],
                [*self.corner_coor(1), self.elevation],
            ),
        )
        assign_storey_byindex(self.file, aggregate, self.building, self.level)

        previous_wall = None
        segments = self.segments()
        for id_segment in range(segments):
            mywall = api.root.create_entity(
                self.file,
                ifc_class=self.ifc,
                name=self.name,
            )

            api.aggregate.assign_object(
                self.file,
                products=[mywall],
                relating_object=aggregate,
            )

            segment = self.chain.edges()[id_segment]
            face = self.chain.graph[segment[0]][1]["face"]
            vertices_ptr = []
            self.chain.graph[segment[0]][1]["face"].VerticesPerimeter(vertices_ptr)
            vertices = [vertex.Coordinates() for vertex in vertices_ptr]
            normal = self.chain.graph[segment[0]][1]["face"].Normal()

            # generate space boundaries
            boundaries = []
            cells_ordered = face.CellsOrdered(self.cellcomplex)
            for cell in cells_ordered:
                if cell is None:
                    boundaries.append(None)
                    continue
                boundary = api.root.create_entity(
                    self.file,
                    ifc_class="IfcRelSpaceBoundary2ndLevel",
                )
                if self.party_wall:
                    boundary.InternalOrExternalBoundary = "EXTERNAL_FIRE"
                elif face.IsInternal(self.cellcomplex):
                    boundary.InternalOrExternalBoundary = "INTERNAL"
                else:
                    boundary.InternalOrExternalBoundary = "EXTERNAL"
                if mywall.is_a("IfcVirtualElement"):
                    boundary.PhysicalOrVirtualBoundary = "VIRTUAL"
                else:
                    boundary.PhysicalOrVirtualBoundary = "PHYSICAL"

                boundary.RelatedBuildingElement = mywall
                if cell == cells_ordered[0]:
                    # the face points to this cell
                    nodes_2d, matrix = map_to_2d_simple(
                        reversed(vertices), [-v for v in normal]
                    )
                else:
                    nodes_2d, matrix = map_to_2d_simple(vertices, normal)

                api.boundary.assign_connection_geometry(
                    self.file,
                    rel_space_boundary=boundary,
                    outer_boundary=nodes_2d,
                    location=matrix[:, 3][0:3].tolist(),
                    axis=matrix[:, 2][0:3].tolist(),
                    ref_direction=matrix[:, 0][0:3].tolist(),
                )
                cell_index = cell.Get("index")
                if cell_index is not None:
                    # can't assign psets to an IfcRelationship, use Description instead
                    boundary.Description = "CellIndex " + str(cell_index)
                face_index = face.Get("index")
                if face_index is not None:
                    boundary.Name = "FaceIndex " + face_index
                boundaries.append(boundary)

            # representation

            if mywall.is_a("IfcVirtualElement"):
                continue
            if not self.do_representation:
                continue

            # type (IfcVirtualElementType isn't valid)

            typename = self.typename
            if self.gable_typename and any(
                cell is not None and cell.Usage() == "void" for cell in cells_ordered
            ):
                typename = self.gable_typename
            product_type = get_type_object(
                self.file,
                self.style_object,
                ifc_type=self.ifc + "Type",
                stylename=self.style,
                name=typename,
            )
            api.type.assign_type(
                self.file,
                related_objects=[mywall],
                relating_type=product_type,
            )

            thickness = get_thickness(self.file, product_type)
            self.inner = thickness + self.offset

            type_material = ifcopenshell.util.element.get_material(product_type)
            if type_material:
                for inverse in self.file.get_inverse(type_material):
                    if inverse.is_a("IfcMaterialLayerSetUsage"):
                        inverse.OffsetFromReferenceLine = self.offset

            # mapping from normalised X-axis to this rotated axis
            matrix_forward = matrix_align(
                [*self.corner_coor(id_segment), 0.0],
                [*self.corner_coor(id_segment + 1), 0.0],
            )
            matrix_reverse = np.linalg.inv(matrix_forward)

            # outside face start and end coordinates
            v_out_a = self.corner_out(id_segment)
            v_out_b = self.corner_out(id_segment + 1)
            # inside face start and end coordinates
            v_in_a = self.corner_in(id_segment)
            v_in_b = self.corner_in(id_segment + 1)

            # wall is a plan shape extruded vertically
            # FIXME solid is created and clipped even if it doesn't get used because it has no thickness
            solid = create_extruded_area_solid(
                self.file,
                [
                    transform(matrix_reverse, vertex)
                    for vertex in [v_in_a, v_out_a, v_out_b, v_in_b]
                ],
                self.height,
            )

            # Rel Connects Path Elements
            if previous_wall is None:
                first_wall = mywall
            else:
                api.geometry.connect_path(
                    self.file,
                    relating_element=mywall,
                    related_element=previous_wall,
                    relating_connection="ATSTART",
                    related_connection="ATEND",
                    description="MITRE",
                )
            if self.closed and id_segment == len(self.path) - 1:
                api.geometry.connect_path(
                    self.file,
                    relating_element=mywall,
                    related_element=first_wall,
                    relating_connection="ATEND",
                    related_connection="ATSTART",
                    description="MITRE",
                )
            previous_wall = mywall

            # axis is a straight line
            axis_points = [
                transform(matrix_reverse, self.corner_coor(id_segment)),
                transform(matrix_reverse, self.corner_coor(id_segment + 1)),
            ]

            back_cell = self.chain.graph[segment[0]][1]["back_cell"]
            front_cell = self.chain.graph[segment[0]][1]["front_cell"]
            add_face_topology_epsets(self.file, mywall, face, back_cell, front_cell)

            # structure
            structural_surface = None
            if is_load_bearing(product_type):
                structural_surface = self.add_structural_surface(
                    mywall,
                    product_type,
                    id_segment,
                    vertices,
                    normal,
                    face,
                    back_cell,
                    front_cell,
                )
            if self.finishes is not None:
                area = polygon_area_3d(vertices) - sum(
                    polygon_area_3d(hole)
                    for hole in self.structural_holes(id_segment, vertices, 0.0)
                )
                layers = area * get_layers_weight(product_type)
                if structural_surface is None:
                    self.finishes.add_weight(face.Get("index"), layers)
                else:
                    rest = get_finish_weight(
                        product_type,
                        self.structural_material,
                        self.structural_thickness,
                    )
                    self.finishes.add_weight(
                        face.Get("index"), area * rest, structural_surface, layers
                    )

            # clip the top of the wall if face isn't rectangular
            edges_ptr = []
            face.EdgesCrop(edges_ptr)
            for edge in edges_ptr:
                start_coor = transform(matrix_reverse, edge.StartVertex().Coordinates())
                end_coor = transform(matrix_reverse, edge.EndVertex().Coordinates())
                solid = clip_solid(
                    self.file,
                    solid,
                    subtract_3d(
                        start_coor,
                        [0.0, 0.0, self.elevation],
                    ),
                    subtract_3d(end_coor, [0.0, 0.0, self.elevation]),
                    mywall,
                )
                # clip beyond the end of the wall if necessary
                if (
                    el(start_coor[2]) < el(self.elevation + self.height)
                    and distance_2d(
                        start_coor[0:2],
                        transform(matrix_reverse, self.corner_coor(id_segment + 1)),
                    )
                    < 0.001
                ):
                    solid = clip_solid(
                        self.file,
                        solid,
                        subtract_3d(
                            start_coor,
                            [0.0, 0.0, self.elevation],
                        ),
                        subtract_3d(
                            add_3d(start_coor, [1.0, 0.0, 0.0]),
                            [0.0, 0.0, self.elevation],
                        ),
                        mywall,
                    )
                elif (
                    el(start_coor[2]) < el(self.elevation + self.height)
                    and distance_2d(
                        start_coor[0:2],
                        transform(matrix_reverse, self.corner_coor(id_segment)),
                    )
                    < 0.001
                ):
                    solid = clip_solid(
                        self.file,
                        solid,
                        subtract_3d(
                            start_coor,
                            [0.0, 0.0, self.elevation],
                        ),
                        subtract_3d(
                            add_3d(start_coor, [-1.0, 0.0, 0.0]),
                            [0.0, 0.0, self.elevation],
                        ),
                        mywall,
                    )
                # clip beyond the start of the wall if necessary
                if (
                    el(end_coor[2]) < el(self.elevation + self.height)
                    and distance_2d(
                        end_coor[0:2],
                        transform(matrix_reverse, self.corner_coor(id_segment)),
                    )
                    < 0.001
                ):
                    solid = clip_solid(
                        self.file,
                        solid,
                        subtract_3d(
                            end_coor,
                            [0.0, 0.0, self.elevation],
                        ),
                        subtract_3d(
                            subtract_3d(end_coor, [1.0, 0.0, 0.0]),
                            [0.0, 0.0, self.elevation],
                        ),
                        mywall,
                    )
                elif (
                    el(end_coor[2]) < el(self.elevation + self.height)
                    and distance_2d(
                        end_coor[0:2],
                        transform(matrix_reverse, self.corner_coor(id_segment + 1)),
                    )
                    < 0.001
                ):
                    solid = clip_solid(
                        self.file,
                        solid,
                        subtract_3d(
                            end_coor,
                            [0.0, 0.0, self.elevation],
                        ),
                        subtract_3d(
                            subtract_3d(end_coor, [-1.0, 0.0, 0.0]),
                            [0.0, 0.0, self.elevation],
                        ),
                        mywall,
                    )

            wall_thickness = max(thickness, 0.0)
            if len(edges_ptr) == 0:
                representationtype = "SweptSolid"
            else:
                representationtype = "Clipping"

            if thickness > 0:
                assign_layer_style(self.file, solid, product_type)
                shape = self.file.createIfcShapeRepresentation(
                    body_context,
                    body_context.ContextIdentifier,
                    representationtype,
                    [solid],
                )
                api.geometry.assign_representation(
                    self.file,
                    product=mywall,
                    representation=shape,
                )

                api.geometry.assign_representation(
                    self.file,
                    product=mywall,
                    representation=api.geometry.add_axis_representation(
                        self.file, context=axis_context, axis=axis_points
                    ),
                )
            else:
                # thickness is used for opening geometry
                thickness = 1.0
            api.geometry.edit_object_placement(
                self.file,
                product=mywall,
                matrix=matrix_forward
                @ matrix_align([0.0, 0.0, self.elevation], [1.0, 0.0, 0.0]),
            )

            segment = self.openings[id_segment]
            for id_opening in range(len(self.openings[id_segment])):
                db = self.get_family(segment[id_opening]["family"])
                opening = db["list"][segment[id_opening]["size"]]
                typename = opening["typename"]

                left, right = self.opening_coor(id_segment, id_opening)
                opening_offset = scale_2d(-self.offset, self.normal_segment(id_segment))
                left_2d = add_2d(left[0:2], opening_offset)
                right_2d = add_2d(right[0:2], opening_offset)

                if not db["filled"]:
                    self.add_opening_boundaries(
                        self.cut_arch(
                            mywall,
                            segment[id_opening]["family"],
                            opening,
                            [left_2d, right_2d],
                            self.elevation + segment[id_opening]["up"],
                            wall_thickness,
                        ),
                        [left, right],
                        self.elevation + segment[id_opening]["up"],
                        opening["height"],
                        normal,
                        cells_ordered,
                        boundaries,
                    )
                    continue

                if db["type"] == "window":
                    ifc_class = "IfcWindow"
                else:
                    ifc_class = "IfcDoor"
                entity = api.root.create_entity(
                    self.file,
                    ifc_class=ifc_class,
                    name=segment[id_opening]["family"],
                )
                add_face_topology_epsets(self.file, entity, face, back_cell, front_cell)
                # window/door width and height attributes can't be set in Type
                api.attribute.edit_attributes(
                    self.file,
                    product=entity,
                    attributes={
                        "OverallHeight": opening["height"],
                        "OverallWidth": opening["width"],
                    },
                )
                # place the entity in space, a door opens to the left, i.e. into
                # the back Cell, turn it round to open into the front Cell
                if (
                    db["type"] == "door"
                    and front_cell is not None
                    and door_cell(back_cell, front_cell) is front_cell
                ):
                    start_2d = add_2d(
                        right_2d,
                        scale_2d(-wall_thickness, self.normal_segment(id_segment)),
                    )
                    end_2d = add_2d(start_2d, subtract_2d(left_2d, right_2d))
                else:
                    start_2d, end_2d = left_2d, right_2d
                api.geometry.edit_object_placement(
                    self.file,
                    product=entity,
                    matrix=matrix_align(
                        [
                            start_2d[0],
                            start_2d[1],
                            self.elevation + segment[id_opening]["up"],
                        ],
                        [end_2d[0], end_2d[1], 0.0],
                    ),
                )
                # assign the entity to a storey
                assign_storey_byindex(self.file, entity, self.building, self.level)

                element_type = get_type_object(
                    self.file,
                    self.style_object,
                    ifc_type=ifc_class + "Type",
                    stylename=self.style,
                    name=typename,
                )
                api.type.assign_type(
                    self.file,
                    related_objects=[entity],
                    relating_type=element_type,
                )

                # create an Opening to cut the wall

                myrepresentation = None

                # look for a Clearance representation in the Type

                for representation_map in element_type.RepresentationMaps:
                    if (
                        representation_map.MappedRepresentation.RepresentationIdentifier
                        == "Clearance"
                    ):
                        myrepresentation = self.file.createIfcShapeRepresentation(
                            body_context,
                            body_context.ContextIdentifier,
                            representation_map.MappedRepresentation.RepresentationType,
                            representation_map.MappedRepresentation.Items,
                        )

                if not myrepresentation:
                    # look for a Profile representation in the Type

                    swept_solid = None
                    profile = ifcopenshell.util.representation.get_representation(
                        element_type, "Model", "Profile", "ELEVATION_VIEW"
                    )

                    # create a SweptSolid from this Profile

                    if profile:
                        settings = ifcopenshell.geom.settings()
                        settings.set(
                            "dimensionality",
                            ifcopenshell.ifcopenshell_wrapper.CURVES_SURFACES_AND_SOLIDS,
                        )
                        shape = ifcopenshell.geom.create_shape(settings, profile)
                        verts = shape.verts
                        edges = shape.edges
                        grouped_verts = [
                            [verts[i], verts[i + 1], verts[i + 2]]
                            for i in range(0, len(verts), 3)
                        ]
                        grouped_edges = [
                            [edges[i], edges[i + 1]] for i in range(0, len(edges), 2)
                        ]

                        edges_ptr = []
                        for edge in grouped_edges:
                            edges_ptr.append(
                                Edge.ByStartVertexEndVertex(
                                    Vertex.ByCoordinates(*grouped_verts[edge[0]]),
                                    Vertex.ByCoordinates(*grouped_verts[edge[1]]),
                                )
                            )
                        try:
                            myvertices = []
                            Face.ByEdges(edges_ptr).VerticesPerimeter(myvertices)
                            points = [vertex.Coordinates() for vertex in myvertices]
                            myprofile = create_closed_profile_from_points(
                                self.file, [[p[0], p[2]] for p in points]
                            )
                            swept_solid = self.file.createIfcExtrudedAreaSolid(
                                myprofile,
                                self.file.createIfcAxis2Placement3D(
                                    self.file.createIfcCartesianPoint(
                                        (0.0, -0.02, 0.0)
                                    ),
                                    self.file.createIfcDirection((0.0, -1.0, 0.0)),
                                    self.file.createIfcDirection((1.0, 0.0, 0.0)),
                                ),
                                self.file.createIfcDirection((0.0, 0.0, -1.0)),
                                thickness + 0.04,
                            )
                        except RuntimeError:
                            continue

                    if not swept_solid:
                        # create a SweptSolid from the window/door dimensions

                        inner = thickness + 0.02
                        outer = -0.02
                        swept_solid = create_extruded_area_solid(
                            self.file,
                            [
                                [0.0, outer],
                                [opening["width"], outer],
                                [opening["width"], inner],
                                [0.0, inner],
                            ],
                            opening["height"],
                        )

                    # use SweptSolid Representation

                    myrepresentation = self.file.createIfcShapeRepresentation(
                        body_context,
                        body_context.ContextIdentifier,
                        "SweptSolid",
                        [swept_solid],
                    )

                    # stuff this SweptSolid into the Type for use next time

                    clearance_representation = self.file.createIfcShapeRepresentation(
                        clearance_context,
                        clearance_context.ContextIdentifier,
                        "SweptSolid",
                        [swept_solid],
                    )
                    api.geometry.assign_representation(
                        self.file,
                        product=element_type,
                        representation=clearance_representation,
                    )

                myopening = api.root.create_entity(
                    self.file,
                    ifc_class="IfcOpeningElement",
                    name=element_type.Name,
                    predefined_type="OPENING",
                )
                api.geometry.assign_representation(
                    self.file,
                    product=myopening,
                    representation=myrepresentation,
                )

                # place the opening where the wall is

                api.geometry.edit_object_placement(
                    self.file,
                    product=myopening,
                    matrix=matrix_align(
                        [
                            left_2d[0],
                            left_2d[1],
                            self.elevation + segment[id_opening]["up"],
                        ],
                        [right_2d[0], right_2d[1], 0.0],
                    ),
                )
                # use the opening to cut the wall, no need to assign a storey
                api.feature.add_feature(self.file, feature=myopening, element=mywall)
                # associate the opening with our window
                api.feature.add_filling(self.file, opening=myopening, element=entity)

                self.add_opening_boundaries(
                    entity,
                    [left, right],
                    self.elevation + segment[id_opening]["up"],
                    opening["height"],
                    normal,
                    cells_ordered,
                    boundaries,
                )

    def cut_arch(self, mywall, name, size, sides, cill, thickness):
        """An opening with nothing in it, the top is an arch if the size has a 'rise'.
        Returns the IfcOpeningElement"""
        body_context = get_context_by_name(self.file, context_identifier="Body")
        # drawn on the wall and extruded inwards
        solid = self.file.createIfcExtrudedAreaSolid(
            create_closed_profile_from_points(
                self.file,
                arch_outline(size["width"], size["height"], size.get("rise", 0.0)),
            ),
            self.file.createIfcAxis2Placement3D(
                self.file.createIfcCartesianPoint((0.0, -0.02, 0.0)),
                self.file.createIfcDirection((0.0, -1.0, 0.0)),
                self.file.createIfcDirection((1.0, 0.0, 0.0)),
            ),
            self.file.createIfcDirection((0.0, 0.0, -1.0)),
            thickness + 0.04,
        )
        opening = api.root.create_entity(
            self.file,
            ifc_class="IfcOpeningElement",
            name=name,
            predefined_type="OPENING",
        )
        api.geometry.assign_representation(
            self.file,
            product=opening,
            representation=self.file.createIfcShapeRepresentation(
                body_context, body_context.ContextIdentifier, "SweptSolid", [solid]
            ),
        )
        api.geometry.edit_object_placement(
            self.file,
            product=opening,
            matrix=matrix_align([*sides[0], cill], [*sides[1], 0.0]),
        )
        api.feature.add_feature(self.file, feature=opening, element=mywall)
        return opening

    def add_opening_boundaries(
        self, entity, sides, cill, height, normal, cells_ordered, boundaries
    ):
        """Openings are also space boundaries, 'boundaries' are those of the wall"""
        left, right = sides
        soffit = cill + height
        vertices = [
            [*left[0:2], cill],
            [*right[0:2], cill],
            [*right[0:2], soffit],
            [*left[0:2], soffit],
        ]
        cell_id = 0
        for cell in cells_ordered:
            parent_boundary = boundaries[cell_id]
            cell_id += 1
            if cell is None:
                continue
            boundary = api.root.create_entity(
                self.file,
                ifc_class="IfcRelSpaceBoundary2ndLevel",
            )
            boundary.PhysicalOrVirtualBoundary = (
                "VIRTUAL" if entity.is_a("IfcOpeningElement") else "PHYSICAL"
            )
            boundary.InternalOrExternalBoundary = (
                parent_boundary.InternalOrExternalBoundary
            )
            boundary.RelatedBuildingElement = entity
            if cell == cells_ordered[0]:
                # the face points to this cell
                nodes_2d, matrix = map_to_2d_simple(
                    reversed(vertices), [-v for v in normal]
                )
            else:
                nodes_2d, matrix = map_to_2d_simple(vertices, normal)

            api.boundary.assign_connection_geometry(
                self.file,
                rel_space_boundary=boundary,
                outer_boundary=nodes_2d,
                location=matrix[:, 3][0:3].tolist(),
                axis=matrix[:, 2][0:3].tolist(),
                ref_direction=matrix[:, 0][0:3].tolist(),
            )
            boundary.Description = parent_boundary.Description
            boundary.Name = parent_boundary.Name
            boundary.ParentBoundary = parent_boundary

    def init_openings(self):
        """We need an array for openings the same size as wall segments array"""
        if not len(self.openings) == self.segments():
            self.openings = []
            for _ in range(self.segments()):
                self.openings.append([])

        # part may be a wall, add some openings
        if "do_populate_exterior_openings" in self.__dict__:
            edges = self.chain.edges()
            for id_segment in range(len(self.openings)):
                edge = self.chain.graph[edges[id_segment][0]]
                back_cell = edge[1].get("back_cell")
                front_cell = edge[1].get("front_cell")
                interior_type = "living"
                if back_cell is not None:
                    interior_type = back_cell.Usage()
                exterior_type = "outside"
                access = 0
                if front_cell is not None:
                    if front_cell.Usage() == "sahn":
                        exterior_type = "sahn"
                    if front_cell.IsOutside() and front_cell.IsSupported(
                        self.cellcomplex
                    ):
                        access = 1
                target = self.door_target(edge[1].get("face"))
                self.populate_exterior_openings(
                    id_segment,
                    interior_type,
                    access,
                    exterior_type=exterior_type,
                    entrance=self.entrance(back_cell, front_cell, target),
                )
                self.fix_heights(id_segment)
                self.fix_segment(id_segment)
                self.steer_door(id_segment, target)
                self.fit_bays(id_segment)
                self.alternate_windows(id_segment)
                self.fix_gable(id_segment)
                self.close_doorless_face(id_segment, edge[1].get("face"))
        elif "do_populate_interior_openings" in self.__dict__:
            edge = self.chain.graph[self.chain.edges()[0][0]]
            face = edge[1]["face"]
            vertex = face.GraphVertex(self.circulation)
            if vertex is not None:
                self.fit_interior_door()
                self.close_doorless_face(0, face)
        self.openings_planned = True

    def fit_interior_door(self):
        """Put a door in an interior wall where it fits, is there one?"""
        edge = self.chain.graph[self.chain.edges()[0][0]]
        face = edge[1]["face"]
        if edge[1]["back_cell"] is None or edge[1]["front_cell"] is None:
            return False
        self.populate_interior_openings(
            0, edge[1]["back_cell"].Usage(), edge[1]["front_cell"].Usage(), 0
        )
        self.fix_heights(0)
        self.fix_segment(0)
        self.settle_door(0)
        self.steer_door(0, self.door_target(face))
        self.slide_door(0)
        self.fix_gable(0)
        for opening in self.openings[0]:
            if self.get_family(opening["family"])["type"] == "door":
                return True
        return False

    def settle_door(self, id_segment):
        """Put an interior door at the west end of the wall, or the south end if
        it runs north-south. The direction of an interior wall is arbitrary, it can
        change when some other room is added, and the door shouldn't move"""
        direction = self.direction_segment(id_segment)
        if direction[0] > 0.001 or (abs(direction[0]) <= 0.001 and direction[1] > 0.0):
            return
        length = self.length_segment(id_segment)
        for opening in self.openings[id_segment]:
            db = self.get_family(opening["family"])
            width = db["list"][opening["size"]]["width"]
            opening["along"] = length - opening["along"] - width

    def is_way_through(self, opening):
        """Can somebody walk through this opening? a door, or an arch with no cill"""
        db = self.get_family(opening["family"])
        if db["filled"]:
            return db["type"] == "door"
        return opening.get("up", db["cill"]) < 0.1

    def close_doorless_face(self, id_segment, face):
        """Nobody can walk through a Face with no door, not even if the circulation
        Graph was expecting one that didn't fit"""
        if not self.circulation or face is None:
            return
        for opening in self.openings[id_segment]:
            if self.is_way_through(opening):
                return
        vertex = face.GraphVertex(self.circulation)
        if vertex is not None:
            self.circulation.RemoveVertices([vertex])

    def add_structural_surface(
        self,
        mywall,
        product_type,
        id_segment,
        vertices,
        normal,
        face,
        back_cell,
        front_cell,
    ):
        """A Structural Surface Member for a wall segment, with holes for openings"""
        reference_context = get_context_by_name(
            self.file, context_identifier="Reference", target_view="GRAPH_VIEW"
        )
        material, thickness = get_structural_layer(
            self.file,
            product_type,
            self.style_object,
            stylename=self.style,
            material=self.structural_material,
            thickness=self.structural_thickness,
            default_material="Masonry",
        )
        holes = self.structural_holes(id_segment, vertices, thickness)
        face_surface = create_face_surface(self.file, vertices, normal, holes)
        structural_surface = api.root.create_entity(
            self.file,
            ifc_class="IfcStructuralSurfaceMember",
            name=self.style + "/" + self.name,
            predefined_type="SHELL",
        )
        api.structural.assign_product(
            self.file, relating_product=structural_surface, related_object=mywall
        )
        add_face_topology_epsets(
            self.file, structural_surface, face, back_cell, front_cell
        )
        structural_surface.Thickness = thickness
        api.structural.assign_structural_analysis_model(
            self.file,
            products=[structural_surface],
            structural_analysis_model=self.structural_analysis_model,
        )
        api.geometry.assign_representation(
            self.file,
            product=structural_surface,
            representation=api.geometry.add_topology_representation(
                self.file,
                context=reference_context,
                item=face_surface,
            ),
        )
        api.material.assign_material(
            self.file, products=[structural_surface], material=material
        )
        if self.finishes is not None:
            self.finishes.add_surface(
                structural_surface,
                polygon_area_3d(vertices)
                - sum(polygon_area_3d(hole) for hole in holes),
            )
        return structural_surface

    def structural_holes(self, id_segment, vertices, thickness):
        """Loops for windows and doors in the structural face of a wall segment"""
        if not self.openings[id_segment]:
            return []

        # the face in 2D, as distance along the segment and elevation
        origin = self.path[id_segment]
        direction = self.direction_segment(id_segment)
        outline = Polygon(
            [
                (
                    (vertex[0] - origin[0]) * direction[0]
                    + (vertex[1] - origin[1]) * direction[1],
                    vertex[2],
                )
                for vertex in vertices
            ]
        )
        # openings stop short of the edge of the face, so it stays connected along
        # all its edges, this leaves a strip of structure under a door
        inset = outline.buffer(-thickness, join_style="mitre")

        cuts = []
        for opening in self.openings[id_segment]:
            db = self.get_family(opening["family"])
            size = db["list"][opening["size"]]
            cill = self.elevation + opening["up"]
            cuts.append(
                box(
                    opening["along"],
                    cill,
                    opening["along"] + size["width"],
                    cill + size["height"],
                ).intersection(inset)
            )
        holes = unary_union(cuts)
        # inner bounds wind the other way to the outer bound
        sign = -1.0 if outline.exterior.is_ccw else 1.0
        return [
            [
                [*add_2d(origin, scale_2d(along, direction)), elevation]
                for along, elevation in orient(hole, sign).exterior.coords[:-1]
            ]
            for hole in getattr(holes, "geoms", [holes])
            if hole.geom_type == "Polygon" and not hole.is_empty
        ]

    def opening_coor(self, id_segment, id_opening):
        """rectangle coordinates of an opening on the axis"""
        opening = self.openings[id_segment][id_opening]
        db = self.get_family(opening["family"])
        width = db["list"][opening["size"]]["width"]
        height = db["list"][opening["size"]]["height"]
        up = opening["up"]
        along = opening["along"]
        segment_direction = self.direction_segment(id_segment)

        bottom = self.elevation + up
        top = bottom + height

        A = add_2d(self.path[id_segment], scale_2d(along, segment_direction))
        B = add_2d(self.path[id_segment], scale_2d(along + width, segment_direction))

        return [A[0], A[1], bottom], [B[0], B[1], top]

    def populate_exterior_openings(
        self,
        id_segment,
        interior_type,
        access,
        exterior_type="outside",
        entrance="house entrance",
    ):
        """Add initial windows and doors to a segment. 'exterior_type' is 'outside'
        or 'sahn', 'access' is 1 if there is somewhere to walk to, 'entrance' is the
        opening rule for a front door, or None"""
        if interior_type == "void":
            return
        if interior_type in ("outside", "outdoor", "sahn"):
            # a wall around a yard or carriageway, or an arcade
            front = self.style_openings.get("house entrance", {}).get("front")
            name = "arcade" if self.level == 0 else "arcade upstairs"
            if name not in self.style_openings or (front and self.level == 0):
                name = "house entrance gate"
                if self.level != 0:
                    return
            self.openings[id_segment].append({"family": name, "along": 0.5, "size": 0})
            return
        room = ROOMS.get(interior_type, "living")
        names = [f"{room} {exterior_type} window"]
        # only one door is kept, the first
        if self.level == 0 and exterior_type != "sahn":
            if interior_type == "retail":
                names.append("retail entrance")
            if room == "circulation" and entrance:
                names.append(entrance)
        if access == 1 and (room != "toilet" or exterior_type == "sahn"):
            names.append(f"{room} {exterior_type} door")
        for name in names:
            self.openings[id_segment].append({"family": name, "along": 0.5, "size": 0})

    def entrance(self, back_cell, front_cell, target):
        """Name of the opening rule for a front door in a ground floor circulation
        wall, None if it isn't to have one"""
        if target is False:
            return None
        if back_cell is None or not self.cellcomplex:
            return "house entrance"
        if front_cell is not None and self.has_street_entrance(back_cell):
            # this is the back door
            return None
        if not is_covered(back_cell, self.cellcomplex):
            return "house entrance single storey"
        if front_cell is not None and is_covered(front_cell, self.cellcomplex):
            return "house entrance covered"
        return "house entrance"

    def has_street_entrance(self, cell, length=1.8):
        """Can this Cell have an entrance in a wall at the edge of the model?"""
        graph = cell.Perimeter(self.cellcomplex).graph
        for node in graph:
            edge = graph[node][1]
            if edge["front_cell"] is not None:
                continue
            if self.door_target(edge["face"]) is False:
                continue
            start = edge["start_vertex"].Coordinates()[0:2]
            end = edge["end_vertex"].Coordinates()[0:2]
            if distance_2d(start, end) < length:
                continue
            # a party wall has no openings
            if self.style_object.has_openings(edge["face"].Get("stylename")):
                return True
        return False

    def door_target(self, face):
        """Has a place been chosen for a door in this Face? returns a 2D point,
        False if the Face isn't to have an entrance, None if nobody cares"""
        if face is None or not self.door_targets:
            return None
        index = face.Get("index")
        if index not in self.door_targets:
            return None
        target = self.door_targets[index]
        if target is None:
            return False
        return target

    def steer_door(self, id_segment, target):
        """Move a door as close as possible to a 2D point"""
        openings = self.openings[id_segment]
        if not target or not openings:
            return
        doors = [
            opening
            for opening in openings
            if self.get_family(opening["family"])["type"] == "door"
        ]
        if not doors:
            return
        door = doors[0]
        db = self.get_family(door["family"])
        width = db["list"][door["size"]]["width"]
        end = db["list"][door["size"]]["end"]
        length = self.length_segment(id_segment)
        border = self.border(id_segment)
        offset = subtract_2d(target, self.corner_coor(id_segment))
        direction = self.direction_segment(id_segment)
        centre = offset[0] * direction[0] + offset[1] * direction[1]

        # windows are spread along whatever is left, the door goes at one end
        others = [opening for opening in openings if opening is not door]
        if centre < length / 2:
            self.openings[id_segment] = [door] + others
        else:
            self.openings[id_segment] = others + [door]
        self.align_openings(id_segment)
        along = centre - width / 2
        along = min(along, length - border[1] - end - width)
        along = max(along, border[0] + end)
        door["along"] = along
        if centre < length / 2:
            self.fix_overlaps(id_segment)
            self.fix_overrun(id_segment)
        else:
            # windows make way for the door
            after = door
            for opening in reversed(others):
                size = self.get_family(opening["family"])["list"][opening["size"]]
                size_after = self.get_family(after["family"])["list"][after["size"]]
                side = max(size["side"], size_after["side"])
                limit = after["along"] - side - size["width"]
                if opening["along"] > limit:
                    opening["along"] = limit
                after = opening
            self.fix_underrun(id_segment)

    def fit_bays(self, id_segment):
        """Keep openings clear of the posts of a timber frame. A door moves into the
        nearest bay, and there is a window in the middle of each of the others"""
        openings = self.openings[id_segment]
        length = self.length_segment(id_segment)
        if not self.bay or not openings:
            return
        count = bay_count(length, self.bay)
        if count == 1:
            return
        width = length / count
        result = {}

        def widest(opening, index):
            """Largest size of the same height that fits in a bay, and its margin"""
            sizes = self.get_family(opening["family"])["list"]
            height = sizes[opening["size"]]["height"]
            choices = [
                (size["width"], id_size)
                for id_size, size in enumerate(sizes)
                if size["height"] == height
                and size["width"] + 2 * (self.post + size["end"]) <= width + 1e-6
            ]
            if not choices:
                return None
            size = max(choices)
            return {**opening, "size": size[1]}, size[0], sizes[size[1]]["end"]

        for opening in openings:
            db = self.get_family(opening["family"])
            if db["type"] != "door":
                continue
            centre = opening["along"] + db["list"][opening["size"]]["width"] / 2
            index = min(count - 1, max(0, int(centre / width)))
            found = widest(opening, index)
            if found is None:
                # leave it, somebody has to get in
                return
            placed, size, end = found
            margin = self.post + end + size / 2
            centre = min(centre, (index + 1) * width - margin)
            placed["along"] = max(centre, index * width + margin) - size / 2
            result[index] = placed
        for opening in openings:
            if self.get_family(opening["family"])["type"] != "window":
                continue
            for index in range(count):
                found = widest(opening, index)
                if index in result or found is None:
                    continue
                placed, size, _ = found
                placed["along"] = (index + 0.5) * width - size / 2
                result[index] = placed
            break
        self.openings[id_segment] = [result[index] for index in sorted(result)]

    def populate_interior_openings(self, id_segment, type_a, type_b, access):
        """Add an initial door to an interior segment"""
        self.openings[id_segment].append(
            {"family": inside_door(type_a, type_b), "along": 0.5, "size": 0}
        )

    def get_family(self, usage):
        """Retrieve an family definition via the style, a style that has no rule for
        a sahn uses the rule for outside"""
        if usage not in self.style_openings:
            usage = usage.replace(" sahn ", " outside ")
        if usage in self.style_openings:
            family = self.style_openings[usage]
            if family["family"] in self.style_families:
                # a row of plain openings is spaced like windows
                filled = family["type"] != "opening"
                return {
                    "list": self.style_families[family["family"]],
                    "type": family["type"] if filled else "window",
                    "filled": filled,
                    "cill": family["cill"],
                    "head": family.get("head"),
                    "alternate": family.get("alternate"),
                }
        return {
            "list": [
                {
                    "typename": "error",
                    "height": 1.0,
                    "width": 1.0,
                    "side": 0.1,
                    "end": 0.0,
                },
                {
                    "typename": "error",
                    "height": 2.0,
                    "width": 1.0,
                    "side": 0.1,
                    "end": 0.0,
                },
                {
                    "typename": "error",
                    "height": 2.0,
                    "width": 2.0,
                    "side": 0.1,
                    "end": 0.0,
                },
                {
                    "typename": "error",
                    "height": 1.0,
                    "width": 2.0,
                    "side": 0.1,
                    "end": 0.0,
                },
            ],
            "type": "window",
            "filled": True,
            "cill": 1.0,
            "material": "Error",
        }

    def head_limit(self, size):
        """Highest the top of an opening can be above the floor. It is lower than
        the ceiling, and leaves room for anything 'above' it, a lintel or an arch
        that is part of the window, below the trim at the top of the wall"""
        return min(
            self.height - self.ceiling,
            self.height - self.trim - size.get("above", 0.0),
        )

    def fix_heights(self, id_segment):
        """Top of openings need to be lower than ceiling soffit. They are placed by
        'cill', or if the opening rule has a 'head' the tops are all this far below
        the top of the wall, and 'cill' is the lowest that the bottom can be"""
        openings_new = []

        for opening in self.openings[id_segment]:
            db = self.get_family(opening["family"])
            mylist = db["list"]
            cill = db["cill"]
            width_original = mylist[opening["size"]]["width"]

            def fits(size, up):
                return up + size["height"] <= self.head_limit(size) + 1e-6

            def place(size):
                if db.get("head") is None:
                    return cill
                top = min(self.height - db["head"], self.head_limit(size))
                return top - size["height"]

            # find the tallest height that fits, or shortest that doesn't fit
            sizes = [size for size in mylist if size["width"] == width_original]
            sizes.sort(key=lambda size: size["height"], reverse=True)
            for size in sizes:
                best = size
                up = place(size)
                if fits(size, up) and up > cill - 1e-6:
                    break

            # figure out which opening this is
            for index in range(len(mylist)):
                if mylist[index]["height"] == best["height"]:
                    opening["size"] = index
            size = mylist[opening["size"]]
            opening["up"] = place(size)

            # lower if we can if the top don't fit
            while not fits(size, opening["up"]) and opening["up"] >= 0.15:
                opening["up"] -= 0.15

            # put it in wall segment if top fits
            if fits(size, opening["up"]) and opening["up"] > -0.1:
                openings_new.append(opening)

        self.openings[id_segment] = openings_new

    def alternate_windows(self, id_segment):
        """The rule for a window can have an 'alternate', another rule that is used for
        every second one. There has to be a size with the same width that fits"""
        windows = [
            opening
            for opening in self.openings[id_segment]
            if self.get_family(opening["family"])["type"] == "window"
        ]
        windows.sort(key=lambda opening: opening["along"])
        for opening in windows[1::2]:
            db = self.get_family(opening["family"])
            name = db.get("alternate")
            if name not in self.style_openings:
                continue
            width = db["list"][opening["size"]]["width"]
            other = self.get_family(name)
            sizes = sorted(
                (
                    (size["height"], index)
                    for index, size in enumerate(other["list"])
                    if abs(size["width"] - width) < 0.001
                ),
                reverse=True,
            )
            for height, index in sizes:
                limit = self.head_limit(other["list"][index])
                up = other["cill"]
                if other.get("head") is not None:
                    up = min(self.height - other["head"], limit) - height
                if up > other["cill"] - 1e-6 and up + height <= limit + 1e-6:
                    opening.update({"family": name, "size": index, "up": up})
                    break

    def fix_overlaps(self, id_segment):
        """openings don't want to overlap with each other"""
        openings = self.openings[id_segment]

        for id_opening in range(len(openings) - 1):
            # this opening has a width and side space
            opening = openings[id_opening]
            db = self.get_family(opening["family"])
            width = db["list"][opening["size"]]["width"]
            side = db["list"][opening["size"]]["side"]

            # how much side space does the next opening need
            opening_next = openings[id_opening + 1]
            db_next = self.get_family(opening_next["family"])
            side_next = db_next["list"][opening_next["size"]]["side"]

            # minimum allowable space between this opening and the next
            border = side
            if side_next > border:
                border = side_next

            # next opening needs to be at least this far along
            along_ok = opening["along"] + width + border
            if along_ok <= openings[id_opening + 1]["along"]:
                continue
            openings[id_opening + 1]["along"] = along_ok

    def fix_overrun(self, id_segment):
        """openings can't go past the end of the segment"""
        openings = self.openings[id_segment]

        # this is the furthest an opening can go
        length = self.length_segment(id_segment) - self.border(id_segment)[1]

        db_last = self.get_family(openings[-1]["family"])
        width_last = db_last["list"][openings[-1]["size"]]["width"]
        end_last = db_last["list"][openings[-1]["size"]]["end"]

        overrun = openings[-1]["along"] + width_last + end_last - length
        if overrun <= 0.0:
            return

        # slide all the openings back by amount of overrun
        for id_opening in range(len(openings)):
            openings[id_opening]["along"] -= overrun

    def fix_underrun(self, id_segment):
        """openings can't start before beginning of segment"""
        openings = self.openings[id_segment]

        db_first = self.get_family(openings[0]["family"])
        end_first = db_first["list"][openings[0]["size"]]["end"]

        underrun = self.border(id_segment)[0] + end_first - openings[0]["along"]
        if underrun <= 0.0:
            return

        # fix underrun by sliding all but last opening forward by no more than amount of underrun
        # or until spaced by border
        for id_opening in reversed(range(len(openings) - 1)):
            # this opening has a width and side space
            opening = openings[id_opening]
            db = self.get_family(opening["family"])
            width = db["list"][opening["size"]]["width"]
            side = db["list"][opening["size"]]["side"]

            # how much side space does the next opening need
            opening_next = openings[id_opening + 1]
            db_next = self.get_family(opening_next["family"])
            side_next = db_next["list"][opening_next["size"]]["side"]

            # minimum allowable space between this opening and the next
            border = side
            if side_next > border:
                border = side_next

            # this opening needs to be at least this far along
            along_ok = openings[id_opening + 1]["along"] - border - width
            if opening["along"] >= along_ok:
                continue

            slide = along_ok - opening["along"]
            if slide > underrun:
                slide = underrun
            opening["along"] += slide

    def border(self, id_segment):
        """set border distances if inside corners"""
        # walls are drawn anti-clockwise around the building,
        # the distance 'along' is from left-to-right as looking from outside
        border_left = 0.0
        border_right = 0.0

        # first segment in an open chain
        if not self.closed and id_segment == 0:
            border_left = self.inner
        else:
            angle_left = self.angle_segment(id_segment) - self.angle_segment(
                id_segment - 1
            )
            if angle_left < 0.0:
                angle_left += 360.0
            border_left = self.inner
            if angle_left > 135.0 and angle_left < 315.0:
                border_left = -self.offset

        # last segment in an open chain
        if not self.closed and id_segment == len(self.path) - 2:
            border_right = self.inner
        else:
            segment_right = id_segment + 1
            if segment_right == len(self.path):
                segment_right = 0
            angle_right = self.angle_segment(segment_right) - self.angle_segment(
                id_segment
            )
            if angle_right < 0.0:
                angle_right += 360.0
            border_right = self.inner
            if angle_right > 135.0 and angle_right < 315.0:
                border_right = -self.offset

        return (border_left, border_right)

    def length_openings(self, id_segment):
        """minimum wall length the currently defined openings require"""
        openings = self.openings[id_segment]
        if len(openings) == 0:
            return 0.0

        db_first = self.get_family(openings[0]["family"])
        end_first = db_first["list"][openings[0]["size"]]["end"]
        db_last = self.get_family(openings[-1]["family"])
        end_last = db_last["list"][openings[-1]["size"]]["end"]

        # start with end spacing
        length_openings = end_first + end_last
        # add width of all the openings
        for id_opening in range(len(openings)):
            db = self.get_family(openings[id_opening]["family"])
            width = db["list"][openings[id_opening]["size"]]["width"]
            length_openings += width

        # add wall between openings
        for id_opening in range(len(openings) - 1):
            if not len(openings) > 1:
                continue
            db = self.get_family(openings[id_opening]["family"])
            side = db["list"][openings[id_opening]["size"]]["side"]

            db_next = self.get_family(openings[id_opening + 1]["family"])
            side_next = db_next["list"][openings[id_opening + 1]["size"]]["side"]

            if side_next > side:
                side = side_next
            length_openings += side

        return length_openings

    def fix_segment(self, id_segment):
        openings = self.openings[id_segment]
        if len(openings) == 0:
            return

        # this is the space we can use to fit windows and doors
        length = (
            self.length_segment(id_segment)
            - self.border(id_segment)[0]
            - self.border(id_segment)[1]
        )

        # reduce multiple windows to one, multiple doors to one
        found_door = False
        found_window = False
        new_openings = []
        for opening in openings:
            db = self.get_family(opening["family"])
            if db["type"] == "door" and not found_door:
                new_openings.append(opening)
                found_door = True

            if db["type"] == "window" and not found_window:
                # set any window to narrowest of this height
                mylist = db["list"]
                height_original = mylist[opening["size"]]["height"]

                widths = {}
                for index in range(len(mylist)):
                    widths[index] = mylist[index]["width"]
                widest_dict = {
                    key: value
                    for key, value in sorted(widths.items(), key=lambda item: item[1])
                }
                widest = list(widest_dict.keys())
                widest.reverse()

                for size in widest:
                    if not mylist[size]["height"] == height_original:
                        continue
                    opening["size"] = size
                new_openings.append(opening)
                found_window = True

        self.openings[id_segment] = new_openings
        openings = new_openings

        # find a door, fit the widest of this height
        for opening in openings:
            db = self.get_family(opening["family"])
            if db["type"] == "door":
                mylist = db["list"]
                height_original = mylist[opening["size"]]["height"]

                widths = {}
                for index in range(len(mylist)):
                    widths[index] = mylist[index]["width"]
                widest_dict = {
                    key: value
                    for key, value in sorted(widths.items(), key=lambda item: item[1])
                }
                widest = list(widest_dict.keys())
                widest.reverse()

                for size in widest:
                    if not mylist[size]["height"] == height_original:
                        continue
                    opening["size"] = size

                    # this fits the widest door for the wall ignoring any window
                    end = mylist[size]["end"]
                    width = mylist[size]["width"]
                    if end + width + end < length:
                        break

        # find a window, fit the widest of this height
        for opening in openings:
            db = self.get_family(opening["family"])
            if db["type"] == "window":
                mylist = db["list"]
                height_original = mylist[opening["size"]]["height"]

                widths = {}
                for index in range(len(mylist)):
                    widths[index] = mylist[index]["width"]
                widest_dict = {
                    key: value
                    for key, value in sorted(widths.items(), key=lambda item: item[1])
                }
                widest = list(widest_dict.keys())
                widest.reverse()

                for size in widest:
                    if not mylist[size]["height"] == height_original:
                        continue
                    opening["size"] = size

                    if self.length_openings(id_segment) < length:
                        break

                # duplicate window if possible until filled
                self.openings[id_segment] = openings
                if length < 0.0:
                    break

                self.openings[id_segment][1:1] = [opening.copy(), opening.copy()]

                if self.length_openings(id_segment) > length:
                    self.openings[id_segment][1:2] = []

                if self.length_openings(id_segment) > length:
                    self.openings[id_segment][1:2] = []

        length_openings = self.length_openings(id_segment)

        if length_openings > length:
            if len(self.openings[id_segment]) == 1:
                self.openings[id_segment] = []
                return

            db_last = self.get_family(openings[-1]["family"])

            if db_last["type"] == "door":
                self.openings[id_segment].pop(0)
            else:
                self.openings[id_segment].pop()

            self.fix_segment(id_segment)
            return

        self.align_openings(id_segment)
        self.fix_overlaps(id_segment)
        self.fix_overrun(id_segment)
        self.fix_underrun(id_segment)
        return

    def align_openings(self, id_segment):
        """equally space openings along the wall"""
        if self.name == "interior":
            return
        openings = self.openings[id_segment]
        if len(openings) == 0:
            return
        length = self.length_segment(id_segment)
        module = length / len(openings)

        along = module / 2
        for id_opening in range(len(openings)):
            db = self.get_family(openings[id_opening]["family"])
            width = db["list"][openings[id_opening]["size"]]["width"]
            openings[id_opening]["along"] = along - (width / 2)
            along += module
        return

    def under_roofline(self, id_segment, id_opening, face, clear=True):
        """Are both top corners of an opening inside the face? If 'clear' they also have
        to be lower than the ceiling soffit, as in head_limit()"""
        coors = self.opening_coor(id_segment, id_opening)
        opening = self.openings[id_segment][id_opening]
        size = self.get_family(opening["family"])["list"][opening["size"]]
        allowance = size.get("above", 0.0)
        if clear:
            allowance = max(allowance, self.ceiling)
        top = coors[1][2] + allowance
        left_top = Vertex.ByCoordinates(*coors[0][0:2], top)
        right_top = Vertex.ByCoordinates(*coors[1][0:2], top)
        return FaceUtility.IsInside(face, left_top, 0.001) and FaceUtility.IsInside(
            face, right_top, 0.001
        )

    def slide_door(self, id_segment, step=0.1):
        """Move an interior door the shortest distance that gets it under the
        ceiling, or use a smaller one. If none are clear of the ceiling then one that
        touches the roofline will do, removing it is a last resort as it may be the
        only way in"""
        openings = self.openings[id_segment]
        if len(openings) == 0:
            return
        segment = self.chain.edges()[id_segment]
        face = self.chain.graph[segment[0]][1]["face"]

        edges_ptr = []
        face.EdgesCrop(edges_ptr)
        if edges_ptr == [] or self.under_roofline(id_segment, 0, face):
            return

        door = openings[0]
        mylist = self.get_family(door["family"])["list"]
        original = dict(door)
        border = self.border(id_segment)
        length = self.length_segment(id_segment) - border[1]
        # a door that isn't as wide, or as tall, is better than none
        width, height = [mylist[door["size"]][key] for key in ("width", "height")]
        sizes = [
            index
            for index, size in enumerate(mylist)
            if size["width"] <= width and size["height"] <= height
        ]
        sizes.sort(
            key=lambda index: (-mylist[index]["width"], -mylist[index]["height"])
        )
        for clear in (True, False):
            for index in sizes:
                size = mylist[index]
                door["size"] = index
                # keep the middle of the door in the same place
                middle = original["along"] + (width - size["width"]) / 2
                first = border[0] + size["end"]
                last = length - size["end"] - size["width"]
                positions = [last]
                while positions[-1] - step > first:
                    positions.append(positions[-1] - step)
                positions.append(first)
                for along in sorted(positions, key=lambda along: abs(along - middle)):
                    door["along"] = along
                    if self.under_roofline(id_segment, 0, face, clear):
                        return
        door.update(original)

    def fix_gable(self, id_segment):
        """Shorten or delete openings that aren't clear of a sloping ceiling. A door that
        only fits if it touches the roofline is kept, it may be the only way in"""
        openings = self.openings[id_segment]
        if len(openings) == 0:
            return
        segment = self.chain.edges()[id_segment]
        face = self.chain.graph[segment[0]][1]["face"]

        edges_ptr = []
        face.EdgesCrop(edges_ptr)
        if edges_ptr == []:
            # top of face is horizontal
            return

        bad_openings = []
        for id_opening, opening in enumerate(openings):
            db = self.get_family(opening["family"])
            mylist = db["list"]
            original = mylist[opening["size"]]
            # this size, then any that are shorter, tallest first
            sizes = [
                index
                for index, size in enumerate(mylist)
                if size["width"] == original["width"]
                and size["height"] < original["height"]
            ]
            sizes.sort(key=lambda index: mylist[index]["height"], reverse=True)
            sizes.insert(0, opening["size"])

            def fit(clear):
                for index in sizes:
                    opening["size"] = index
                    if self.under_roofline(id_segment, id_opening, face, clear):
                        return True
                return False

            if not fit(True) and not (db["type"] == "door" and fit(False)):
                bad_openings.append(id_opening)
        bad_openings.reverse()
        for id_opening in bad_openings:
            self.openings[id_segment].pop(id_opening)
