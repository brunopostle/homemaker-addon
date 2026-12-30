import numpy as np
import ifcopenshell.api.feature
import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.structural
from ifcopenshell.util.placement import a2p

from .baseclass import TraceClass
from .eaves import ridge_sections, ridge_solid
from .geometry import (
    normalise_3d,
    subtract_3d,
    magnitude_3d,
    distance_2d,
    matrix_align,
)
from .ifc import (
    add_face_topology_epsets,
    assign_structural_profile,
    create_extruded_area_solid,
    create_tessellation_from_mesh,
    get_profile_points,
    is_load_bearing,
    assign_storey_byindex,
    get_context_by_name,
    get_type_object,
)

api = ifcopenshell.api


class Extrusion(TraceClass):
    """A profile following a horizontal 2D path"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcBuildingElementProxy"
        self.extension = 0.0
        self.xshift = 0.0
        self.yshift = 0.0
        self.ref_direction = None
        # a plinth has a gap at each door, see Molior.trim_gaps()
        self.break_at_doors = False
        self.trim_gaps = None
        # leave out the top of a gable, where the height is that of the apex
        self.level_only = False
        # only in the side of a porch or carriageway that has a wall above
        self.built_over = False
        # only below a wall that has no wall under it, as it stands on a roof
        self.unsupported = False
        # how far a ridge carries on over a gable, but not over a hip or a party wall
        self.verge = 0.0
        # puts a fascia or gutter at the edge of a roof that goes this far past the wall, on
        # plan. It is lower than the top of the wall, depending on the pitch
        self.overhang = 0.0
        # how much higher a ridge is at a gable or hip, and the distance from there that
        # it starts to go up
        self.rise = 0.0
        self.curve = 3.0
        # pairs of distance and vector where a rafter bends, see Lift.bends()
        self.bends = None
        # None to take them from the Type, see assign_structural_profile()
        self.structural_material = None
        self.structural_profile = None
        self.path = []
        for arg in args:
            self.__dict__[arg] = args[arg]

    def execute(self):
        """Generate some ifc"""

        # contexts

        reference_context = get_context_by_name(
            self.file, context_identifier="Reference", target_view="GRAPH_VIEW"
        )
        axis_context = get_context_by_name(self.file, context_identifier="Axis")
        body_context = get_context_by_name(self.file, context_identifier="Body")

        # type

        type_product = get_type_object(
            self.file,
            self.style_object,
            ifc_type=self.ifc + "Type",
            stylename=self.style,
            name=self.typename,
        )

        # loop through segments

        first_element = None
        previous_element = None
        segments = self.segments()
        wanted = [
            not (self.level_only and not self.is_level(index))
            and not (self.built_over and not self.is_built_over(index))
            and not (self.unsupported and not self.is_unsupported(index))
            for index in range(segments)
        ]
        if not any(wanted):
            return None

        # aggregate all segments in the path

        if segments > 1:
            path_aggregate = api.root.create_entity(
                self.file,
                ifc_class="IfcElementAssembly",
                name=self.name,
            )
            api.geometry.edit_object_placement(
                self.file,
                product=path_aggregate,
            )

        for id_segment in range(segments):
            if not wanted[id_segment]:
                previous_element = None
                continue

            # create an element

            linear_element = api.root.create_entity(
                self.file,
                ifc_class=self.ifc,
                name=self.name,
            )
            api.type.assign_type(
                self.file,
                related_objects=[linear_element],
                relating_type=type_product,
            )
            if segments > 1:
                api.aggregate.assign_object(
                    self.file,
                    products=[linear_element],
                    relating_object=path_aggregate,
                )

            # axis and matrix stuff

            xshift = self.xshift + self.overhang
            level = self.elevation + self.height - self.eaves_drop(id_segment)
            start_world = [*self.corner_offset(id_segment, xshift), level]
            end_world = [*self.corner_offset(id_segment + 1, xshift), level]
            vector = subtract_3d(end_world, start_world)
            direction = normalise_3d(vector)
            length = magnitude_3d(vector)

            start_extension = 0.0
            end_extension = 0.0
            if self.closed or id_segment > 0:
                start_extension += 1.0
            if self.closed or id_segment < segments - 1:
                end_extension += 1.0
            if not self.closed and id_segment == 0:
                start_extension += self.extension
            if not self.closed and id_segment == segments - 1:
                end_extension += self.extension
            if self.verge and not self.closed:
                if id_segment == 0 and self.is_over_gable(0):
                    start_extension += self.verge
                if id_segment == segments - 1 and self.is_over_gable(segments):
                    end_extension += self.verge

            to_x_axis = [
                [0.0, 0.0, -1.0, length + end_extension],
                [-1.0, 0.0, 0.0, 0.0],
                [0.0, 1.0, 0.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ]
            placement = a2p(start_world, [0.0, 0.0, 1.0], direction)
            matrix = placement @ to_x_axis
            inverse = np.linalg.inv(matrix)

            # clip ends

            clippings = []

            clipping_matrix_start = self.clipping_plane(id_segment)
            clipping_matrix_end = self.clipping_plane(id_segment + 1)
            clipping_matrix_end[0][2] = -clipping_matrix_end[0][2]
            clipping_matrix_end[1][2] = -clipping_matrix_end[1][2]

            if self.closed or id_segment > 0:
                clippings.append(
                    {
                        "type": "IfcBooleanClippingResult",
                        "operand_type": "IfcHalfSpaceSolid",
                        "matrix": (inverse @ clipping_matrix_start).tolist(),
                    }
                )
            if self.closed or id_segment < segments - 1:
                clippings.append(
                    {
                        "type": "IfcBooleanClippingResult",
                        "operand_type": "IfcHalfSpaceSolid",
                        "matrix": (inverse @ clipping_matrix_end).tolist(),
                    }
                )

            # connect ends

            if previous_element:
                api.geometry.connect_path(
                    self.file,
                    relating_element=linear_element,
                    related_element=previous_element,
                    relating_connection="ATEND",
                    related_connection="ATSTART",
                    description="MITRE",
                )
            elif id_segment == 0:
                first_element = linear_element

            previous_element = linear_element

            if self.closed and id_segment == segments - 1 and first_element:
                api.geometry.connect_path(
                    self.file,
                    relating_element=first_element,
                    related_element=linear_element,
                    relating_connection="ATEND",
                    related_connection="ATSTART",
                    description="MITRE",
                )

            # representations

            material_profiles = []
            profile_set = None
            for association in type_product.HasAssociations:
                if association.is_a(
                    "IfcRelAssociatesMaterial"
                ) and association.RelatingMaterial.is_a("IfcMaterialProfileSet"):
                    profile_set = association.RelatingMaterial
                    material_profiles = association.RelatingMaterial.MaterialProfiles
            if not material_profiles:
                raise ValueError(
                    f"style '{self.style}' has no {self.ifc}Type"
                    f" '{self.typename}' with a Profile Set"
                )

            rises = [False, False]
            if self.rise and not self.closed:
                rises = [
                    id_segment == 0 and self.is_free_end(0),
                    id_segment == segments - 1 and self.is_free_end(segments),
                ]
            if any(rises):
                shape_representation = self.curved_representation(
                    body_context,
                    material_profiles[0].Profile,
                    length + start_extension + end_extension,
                    rises,
                    [
                        (
                            inverse @ clipping_matrix_start
                            if self.closed or id_segment > 0
                            else None
                        ),
                        (
                            inverse @ clipping_matrix_end
                            if self.closed or id_segment < segments - 1
                            else None
                        ),
                    ],
                )
            elif self.bends:
                shape_representation = self.bent_representation(
                    body_context,
                    material_profiles[0].Profile,
                    length + end_extension,
                    np.array(to_x_axis)[0:3, 0:3].T,
                )
            else:
                shape_representation = api.geometry.add_profile_representation(
                    self.file,
                    context=body_context,
                    profile=material_profiles[0].Profile,
                    depth=length + start_extension + end_extension,
                    clippings=clippings,
                )

            # rotate extrusion profile on axis

            if self.ref_direction and not self.bends:
                shape_representation.Items[0].Position.RefDirection = (
                    self.file.createIfcDirection(self.ref_direction)
                )

            api.geometry.assign_representation(
                self.file,
                product=linear_element,
                representation=shape_representation,
            )

            axis_representation = api.geometry.add_axis_representation(
                self.file,
                context=axis_context,
                axis=[[0.0, 0.0, 0.0], [0.0, 0.0, length]],
            )
            api.geometry.assign_representation(
                self.file,
                product=linear_element,
                representation=axis_representation,
            )

            # location

            shift_matrix = [
                [1.0, 0.0, 0.0, 0.0],
                [0.0, 1.0, 0.0, self.yshift],
                [0.0, 0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ]

            api.geometry.edit_object_placement(
                self.file,
                product=linear_element,
                matrix=matrix @ shift_matrix,
            )

            # doors interrupt a plinth

            if self.break_at_doors and self.trim_gaps is not None:
                node = self.chain.edges()[id_segment][0]
                for start, end in self.trim_gaps(self.chain.graph[node][1]["face"]):
                    self.cut_gap(linear_element, start, end)

            # structural stuff

            if (
                (
                    linear_element.is_a("IfcBeam")
                    or linear_element.is_a("IfcFooting")
                    or linear_element.is_a("IfcMember")
                )
                and hasattr(self, "chain")
                and is_load_bearing(type_product)
            ):
                # generate structural edges
                structural_member = api.root.create_entity(
                    self.file,
                    ifc_class="IfcStructuralCurveMember",
                    name=self.style + "/" + self.name,
                    predefined_type="RIGID_JOINED_MEMBER",
                )
                api.structural.assign_product(
                    self.file,
                    relating_product=structural_member,
                    related_object=linear_element,
                )

                segment = self.chain.edges()[id_segment]
                face = self.chain.graph[segment[0]][1]["face"]
                back_cell = self.chain.graph[segment[0]][1]["back_cell"]
                front_cell = self.chain.graph[segment[0]][1]["front_cell"]
                structural_level = self.structural_level(
                    face, self.elevation + self.height
                )
                add_face_topology_epsets(
                    self.file, structural_member, face, back_cell, front_cell
                )
                structural_member.Axis = self.file.createIfcDirection([0.0, 0.0, 1.0])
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
                        # on the trace, as walls and slabs are, whatever the
                        # xshift of the element
                        item=self.file.createIfcEdge(
                            self.file.createIfcVertexPoint(
                                self.file.createIfcCartesianPoint(
                                    [
                                        *self.corner_coor(id_segment),
                                        structural_level,
                                    ]
                                )
                            ),
                            self.file.createIfcVertexPoint(
                                self.file.createIfcCartesianPoint(
                                    [
                                        *self.corner_coor(id_segment + 1),
                                        structural_level,
                                    ]
                                )
                            ),
                        ),
                    ),
                )
                assign_structural_profile(
                    self.file,
                    structural_member,
                    type_product,
                    self.style_object,
                    stylename=self.style,
                    profile=self.structural_profile,
                    material=self.structural_material,
                    default_profile=[
                        "IfcRectangleProfileDef",
                        {"ProfileType": "AREA", "XDim": 0.2, "YDim": 0.3},
                    ],
                )

        # segments done

        if segments > 1:
            top_object = path_aggregate
        else:
            top_object = linear_element
        if self.parent_aggregate is not None:
            api.aggregate.assign_object(
                self.file,
                products=[top_object],
                relating_object=self.parent_aggregate,
            )
        else:
            assign_storey_byindex(self.file, top_object, self.building, self.level)

        return top_object

    def bent_representation(self, context, profile, length, rotation):
        """The same profile, in a piece for each part of a line that bends. The pieces
        have parallel ends so there isn't a gap between them"""
        items = []
        for before, after in zip(self.bends, self.bends[1:]):
            # an extrusion starts at the end of the path
            base = np.array([0.0, 0.0, length - after[0]]) + rotation @ after[1]
            top = np.array([0.0, 0.0, length - before[0]]) + rotation @ before[1]
            x_axis = np.array([*(self.ref_direction or [1.0, 0.0]), 0.0])
            y_axis = np.cross([0.0, 0.0, 1.0], x_axis)
            vector = top - base
            depth = float(np.linalg.norm(vector))
            direction = [
                float(vector @ x_axis) / depth,
                float(vector @ y_axis) / depth,
                float(vector[2]) / depth,
            ]
            items.append(
                self.file.createIfcExtrudedAreaSolid(
                    profile,
                    self.file.createIfcAxis2Placement3D(
                        self.file.createIfcCartesianPoint(base.tolist()),
                        self.file.createIfcDirection([0.0, 0.0, 1.0]),
                        self.file.createIfcDirection(x_axis.tolist()),
                    ),
                    self.file.createIfcDirection(direction),
                    depth,
                )
            )
        return self.file.createIfcShapeRepresentation(
            context, context.ContextIdentifier, "SweptSolid", items
        )

    def curved_representation(self, context, profile, depth, rises, planes):
        """A ridge that is higher towards the ends. 'rises' says which of the start and
        end go up, and 'planes' cut each of them, or None for a square end"""

        def cut(plane, distance):
            """How far along the extrusion a point on the profile is"""
            if plane is None:
                return lambda point: distance
            origin, normal = plane[0:3, 3], plane[0:3, 2]
            return lambda point: float(
                (normal @ origin - normal[0:2] @ np.array(point)) / normal[2]
            )

        # an extrusion starts at the end of the path
        ends = [cut(planes[1], 0.0), cut(planes[0], depth)]
        bottom, top = [end([0.0, 0.0]) for end in ends]
        curve = self.curve
        if planes[0] is not None or planes[1] is not None:
            # stop before the mitre
            curve = min(curve, (top - bottom) * 0.8)
        sections = ridge_sections(bottom, top, rises[::-1], self.rise, curve)
        solid = create_tessellation_from_mesh(
            self.file, *ridge_solid(get_profile_points(profile), ends, sections)
        )
        return self.file.createIfcShapeRepresentation(
            context, context.ContextIdentifier, "Tessellation", [solid]
        )

    def is_free_end(self, index):
        """Is this end of a ridge over a gable or the top of a hip? rather than against
        the building next door, or where it meets another ridge"""
        if not self.__dict__.get("cellcomplex"):
            return False
        if self.is_over_gable(index):
            return True
        node = self.chain.edges()[0 if index == 0 else -1][0]
        data = self.chain.graph[node][1]
        vertex = data["start_vertex"] if index == 0 else data["end_vertex"]
        faces_ptr, edges_ptr = [], []
        vertex.Faces(self.cellcomplex, faces_ptr)
        vertex.Edges(self.cellcomplex, edges_ptr)
        return (
            not any(
                face.IsVertical() and face.IsExternal(self.cellcomplex)
                for face in faces_ptr
            )
            and len([edge for edge in edges_ptr if edge.IsHorizontal()]) == 1
        )

    def eaves_drop(self, index):
        """How far the edge of a roof is below the top of the wall under it"""
        face = self.segment_face(index)
        if not self.overhang or face is None or not self.__dict__.get("cellcomplex"):
            return 0.0
        edges_ptr = []
        face.EdgesTop(edges_ptr)
        for edge in edges_ptr:
            for roof in edge.Faces_Cached(self.cellcomplex):
                if roof.IsVertical() or roof.IsHorizontal():
                    continue
                if roof.IsWorld(self.cellcomplex):
                    normal = roof.Normal()
                    slope = np.hypot(normal[0], normal[1]) / abs(normal[2])
                    return self.overhang * float(slope)
        return 0.0

    def is_over_gable(self, index):
        """Is this end of a ridge at the top of an outside wall? one that isn't shared
        with the building next door"""
        if not self.__dict__.get("cellcomplex"):
            return False
        node = self.chain.edges()[0 if index == 0 else -1][0]
        data = self.chain.graph[node][1]
        vertex = data["start_vertex"] if index == 0 else data["end_vertex"]
        faces_ptr = []
        vertex.Faces(self.cellcomplex, faces_ptr)
        return any(
            face.IsVertical()
            and face.IsExternal(self.cellcomplex)
            and face.Centroid().Z() < vertex.Z()
            and not self.style_object.is_party_wall(face.Get("stylename"))
            for face in faces_ptr
        )

    def cut_gap(self, element, start, end, depth=1.0, height=4.0):
        """Cut the element from bottom to top between two 2D points on the trace"""
        body_context = get_context_by_name(self.file, context_identifier="Body")
        width = distance_2d(start, end)
        opening = api.root.create_entity(
            self.file,
            ifc_class="IfcOpeningElement",
            name=self.name,
            predefined_type="OPENING",
        )
        api.geometry.assign_representation(
            self.file,
            product=opening,
            representation=self.file.createIfcShapeRepresentation(
                body_context,
                body_context.ContextIdentifier,
                "SweptSolid",
                [
                    create_extruded_area_solid(
                        self.file,
                        [[0.0, -depth], [width, -depth], [width, depth], [0.0, depth]],
                        height,
                    )
                ],
            ),
        )
        api.geometry.edit_object_placement(
            self.file,
            product=opening,
            matrix=matrix_align(
                [*start, self.elevation + self.height - height / 2], [*end, 0.0]
            ),
        )
        api.feature.add_feature(self.file, feature=opening, element=element)
