from math import ceil, hypot

import numpy as np
import ifcopenshell.api.aggregate
import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.structural
import ifcopenshell.api.type

from .baseclass import TraceClass
from .eaves import STEP, Lift, sweep_solid
from .ifc import (
    add_face_topology_epsets,
    assign_storey_byindex,
    assign_structural_profile,
    create_tessellation_from_mesh,
    get_context_by_name,
    get_profile_points,
    get_type_object,
    is_load_bearing,
)

api = ifcopenshell.api

UP = np.array([0.0, 0.0, 1.0])


class Slope(TraceClass):
    """A profile along a sloping edge of a roof: the 'hip', 'valley' and 'verge' traces.
    x of the profile is level, outwards over a gable, and y is square to the slope. A
    load bearing IfcMember or IfcBeam, as a hip rafter is, has a structural member too
    """

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcCovering"
        # how far the bottom goes past the line of the wall below the eaves, on plan. The
        # same as the 'overhang' of a roof
        self.overhang = 0.0
        # how far a roof goes past a gable, this is at the edge of it
        self.verge = 0.0
        # distance to move the profile square to the slope
        self.yshift = 0.0
        self.structural_analysis_model = None
        # collects structural members, see connect_structure()
        self.sloping_members = None
        # None to take them from the Type, see assign_structural_profile()
        self.structural_material = None
        self.structural_profile = None
        # the same as those of the roof, see eaves.py
        self.rise = 0.0
        self.curve = 3.0
        # something at the bottom of each slope, such as a kneeler
        self.foot_ifc = "IfcCovering"
        self.foot_typename = None
        # distance outwards from the trace to the middle of it
        self.foot_shift = 0.0
        for arg in args:
            self.__dict__[arg] = args[arg]

    def eaves_at(self, face, vertex):
        """Outward directions, on plan, of the eaves that a roof Face has at a Vertex.
        False for an edge that the roof doesn't go past, as it is the building next door
        """
        if not self.__dict__.get("cellcomplex"):
            return []
        edges_ptr = []
        face.Edges(None, edges_ptr)
        result = []
        for edge in edges_ptr:
            if not edge.IsHorizontal():
                continue
            if not any(
                np.allclose(end.Coordinates(), vertex.Coordinates(), atol=0.001)
                for end in (edge.StartVertex(), edge.EndVertex())
            ):
                continue
            over_wall = self.is_over_wall(face, edge)
            if over_wall is None:
                continue
            normal = face.Normal()
            size = hypot(normal[0], normal[1])
            result.append(
                over_wall and np.array([normal[0] / size, normal[1] / size, 0.0])
            )
        return result

    def faces_beside(self, segment):
        """Roof Faces that meet at this part of the path, there is one at a verge"""
        faces = [segment["face"]]
        if self.condition == "verge" or not self.__dict__.get("cellcomplex"):
            return faces
        ends = [segment["start_vertex"], segment["end_vertex"]]
        middle = np.mean([vertex.Coordinates() for vertex in ends], axis=0)
        for face in ends[0].Faces_Cached(self.cellcomplex):
            if face.IsSame(faces[0]) or face.IsVertical() or face.IsHorizontal():
                continue
            if not face.IsWorld(self.cellcomplex):
                continue
            edges_ptr = []
            face.Edges(None, edges_ptr)
            if self.edge_at(edges_ptr, middle.tolist()) is not None:
                faces.append(face)
        return faces

    def foot(self, segment, end, outwards):
        """How far the bottom of a slope goes past the end of the path, on plan. None if
        it isn't at the eaves. 'outwards' is the direction on plan"""
        directions = []
        for face in self.faces_beside(segment):
            directions += self.eaves_at(face, segment[end])
        if not directions or any(item is False for item in directions):
            return None
        # a hip goes out at an angle to the eaves
        facing = min(float(outwards @ direction) for direction in directions)
        if facing < 0.1:
            return None
        return self.overhang / facing

    def lift(self, face):
        """Function for the distance that a point on plan goes up with the eaves"""
        if not self.rise or not self.__dict__.get("cellcomplex"):
            return None
        faces_ptr = []
        self.cellcomplex.Faces(None, faces_ptr)
        outlines = []
        for item in faces_ptr:
            if item.IsVertical() or item.IsHorizontal():
                continue
            if not (item.IsWorld(self.cellcomplex) and item.IsUpward()):
                continue
            if item.Get("stylename") != face.Get("stylename"):
                continue
            outlines.append((self.outline(item), item))
        lift = Lift(
            self.eaves_of_faces(outlines),
            self.outline(face),
            np.eye(4),
            self.rise,
            self.curve,
        )
        return lift.height if lift.eaves else None

    def outline(self, face):
        vertices_ptr = []
        face.VerticesPerimeter(vertices_ptr)
        return [vertex.Coordinates() for vertex in vertices_ptr]

    def execute(self):
        """Generate some ifc"""
        type_product = get_type_object(
            self.file,
            self.style_object,
            ifc_type=self.ifc + "Type",
            stylename=self.style,
            name=self.typename,
        )
        profile = self.get_profile(type_product)
        segments = [self.chain.graph[edge[0]][1] for edge in self.chain.edges()]
        points = [np.array(segments[0]["start_vertex"].Coordinates())]
        points += [np.array(item["end_vertex"].Coordinates()) for item in segments]
        vectors = [b - a for a, b in zip(points, points[1:])]
        directions = [vector / np.linalg.norm(vector) for vector in vectors]

        elements = []
        for index, segment in enumerate(segments):
            along = directions[index]
            level = np.array([along[0], along[1], 0.0])
            level /= np.linalg.norm(level)
            right = np.cross(level, UP)
            start, end = [
                points[index + i] + self.verge * right * (self.condition == "verge")
                for i in (0, 1)
            ]

            # each end is cut by a plane, a point on it and a normal that points away.
            # This is upright, or a mitre where the next part starts
            planes = [[start, -level], [end, level]]
            if index > 0:
                planes[0][1] = -(directions[index - 1] + along)
            if index < len(segments) - 1:
                planes[1][1] = along + directions[index + 1]
            feet = []
            for plane, name, is_foot in (
                (planes[0], "start_vertex", index == 0 and along[2] > 0.001),
                (
                    planes[1],
                    "end_vertex",
                    index == len(segments) - 1 and along[2] < -0.001,
                ),
            ):
                outwards = plane[1] / np.linalg.norm(plane[1])
                distance = self.foot(segment, name, outwards) if is_foot else None
                if distance is None:
                    continue
                feet.append((segment[name], outwards))
                plane[0] = plane[0] + along * distance / float(along @ outwards)

            element = self.create_part(
                type_product, profile, along, right, planes, segment
            )
            elements.append(element)
            if (
                self.structural_analysis_model is not None
                and (element.is_a("IfcMember") or element.is_a("IfcBeam"))
                and is_load_bearing(type_product)
            ):
                self.add_curve_member(element, type_product, segment, right, along)
            if self.foot_typename:
                for vertex, outwards in feet:
                    elements.append(self.create_foot(vertex, right, outwards))

        top_object = elements[0]
        if len(elements) > 1:
            top_object = api.root.create_entity(
                self.file, ifc_class="IfcElementAssembly", name=self.name
            )
            api.geometry.edit_object_placement(self.file, product=top_object)
            api.aggregate.assign_object(
                self.file, products=elements, relating_object=top_object
            )
        if self.parent_aggregate is not None:
            api.aggregate.assign_object(
                self.file,
                products=[top_object],
                relating_object=self.parent_aggregate,
            )
        else:
            assign_storey_byindex(self.file, top_object, self.building, self.level)
        return top_object

    def add_curve_member(self, element, type_product, segment, right, along):
        """A Structural Curve Member on the edge of the roof. This stops at the wall, there
        is nothing for the end of an overhang to connect to"""
        member = api.root.create_entity(
            self.file,
            ifc_class="IfcStructuralCurveMember",
            name=self.style + "/" + self.name,
            predefined_type="RIGID_JOINED_MEMBER",
        )
        api.structural.assign_product(
            self.file, relating_product=member, related_object=element
        )
        add_face_topology_epsets(
            self.file,
            member,
            segment["face"],
            segment["back_cell"],
            segment["front_cell"],
        )
        upwards = np.cross(right, along)
        member.Axis = self.file.createIfcDirection([float(x) for x in upwards])
        api.structural.assign_structural_analysis_model(
            self.file,
            products=[member],
            structural_analysis_model=self.structural_analysis_model,
        )
        ends = [
            self.file.createIfcVertexPoint(
                self.file.createIfcCartesianPoint(segment[name].Coordinates())
            )
            for name in ("start_vertex", "end_vertex")
        ]
        api.geometry.assign_representation(
            self.file,
            product=member,
            representation=api.geometry.add_topology_representation(
                self.file,
                context=get_context_by_name(
                    self.file, context_identifier="Reference", target_view="GRAPH_VIEW"
                ),
                item=self.file.createIfcEdge(*ends),
            ),
        )
        assign_structural_profile(
            self.file,
            member,
            type_product,
            self.style_object,
            stylename=self.style,
            profile=self.structural_profile,
            material=self.structural_material,
        )
        if self.sloping_members is not None:
            self.sloping_members.append(member)
        return member

    def get_profile(self, type_product):
        """The Profile of a Type"""
        for association in type_product.HasAssociations:
            if association.is_a("IfcRelAssociatesMaterial"):
                material = association.RelatingMaterial
                if material.is_a("IfcMaterialProfileSet"):
                    return material.MaterialProfiles[0].Profile
        raise ValueError(
            f"style '{self.style}' has no {self.ifc}Type"
            f" '{self.typename}' with a Profile Set"
        )

    def create_part(self, type_product, profile, along, right, planes, segment):
        """An element along one straight edge"""
        element = api.root.create_entity(self.file, ifc_class=self.ifc, name=self.name)
        api.type.assign_type(
            self.file, related_objects=[element], relating_type=type_product
        )
        upwards = np.cross(right, along)
        # the same as in an Extrusion this starts at the end of the path, and goes back
        origin = planes[1][0]
        matrix = np.eye(4)
        matrix[0:3, 0], matrix[0:3, 1] = right, upwards
        matrix[0:3, 2], matrix[0:3, 3] = -along, origin + self.yshift * upwards
        length = float(np.linalg.norm(planes[1][0] - planes[0][0]))

        solid = self.bent_solid(profile, along, right, upwards, planes, segment)
        if solid is not None:
            representation = self.file.createIfcShapeRepresentation(
                self.body_context(),
                self.body_context().ContextIdentifier,
                "Tessellation",
                [solid],
            )
        else:
            # past the end, then cut
            reach = 1.0
            inverse = np.linalg.inv(matrix)
            clippings = []
            for point, normal in planes:
                normal = normal / np.linalg.norm(normal)
                plane = np.eye(4)
                plane[0:3, 0] = right
                plane[0:3, 1] = np.cross(normal, right)
                plane[0:3, 2] = normal
                plane[0:3, 3] = point
                clippings.append(
                    {
                        "type": "IfcBooleanClippingResult",
                        "operand_type": "IfcHalfSpaceSolid",
                        "matrix": (inverse @ plane).tolist(),
                    }
                )
            representation = api.geometry.add_profile_representation(
                self.file,
                context=self.body_context(),
                profile=profile,
                depth=length + 2 * reach,
                clippings=clippings,
            )
            solid = representation.Items[0]
            while solid.is_a("IfcBooleanResult"):
                solid = solid.FirstOperand
            solid.Position.Location = self.file.createIfcCartesianPoint(
                (0.0, 0.0, -reach)
            )
        api.geometry.assign_representation(
            self.file, product=element, representation=representation
        )
        api.geometry.assign_representation(
            self.file,
            product=element,
            representation=api.geometry.add_axis_representation(
                self.file,
                context=get_context_by_name(self.file, context_identifier="Axis"),
                axis=[[0.0, 0.0, 0.0], [0.0, 0.0, length]],
            ),
        )
        api.geometry.edit_object_placement(self.file, product=element, matrix=matrix)
        return element

    def body_context(self):
        return get_context_by_name(self.file, context_identifier="Body")

    def bent_solid(self, profile, along, right, upwards, planes, segment):
        """A solid that follows the eaves up, None if these are straight"""
        height = self.lift(segment["face"])
        if height is None:
            return None
        start, end = planes[0][0], planes[1][0]
        steps = max(1, ceil(np.linalg.norm(end - start) / STEP))
        places = [start + (end - start) * index / steps for index in range(steps + 1)]
        # with a place where the line crosses the wall and starts to go up
        for vertex, place in ((segment["start_vertex"], 0), (segment["end_vertex"], 1)):
            offset = float((np.array(vertex.Coordinates()) - start) @ along)
            if 0.01 < offset < np.linalg.norm(end - start) - 0.01:
                places.append(start + along * offset)
        places.sort(key=lambda place: float(place @ along))
        heights = [height(place[0:2]) for place in places]
        if max(heights) < 0.0001:
            return None

        axes = np.array([right, upwards, -along])
        origin = end + self.yshift * upwards

        def section(place, raised, normal):
            def position(point):
                offset = point[0] * right + (point[1] + self.yshift) * upwards
                # along the slope as far as the plane
                offset = offset - along * float(offset @ normal) / float(along @ normal)
                return axes @ (place + offset + raised * UP - origin)

            return position

        normals = [planes[0][1], *[along] * (len(places) - 2), planes[1][1]]
        sections = [section(*item) for item in zip(places, heights, normals)]
        return create_tessellation_from_mesh(
            self.file, *sweep_solid(get_profile_points(profile), sections[::-1])
        )

    def create_foot(self, vertex, right, outwards):
        """Something at the bottom of a slope. The origin is level with the end of the
        slope, with x outwards from there and z up. This isn't mirrored, so it has to be
        the same on both sides of y=0"""
        element = api.root.create_entity(
            self.file, ifc_class=self.foot_ifc, name=self.name
        )
        api.type.assign_type(
            self.file,
            related_objects=[element],
            relating_type=get_type_object(
                self.file,
                self.style_object,
                ifc_type=self.foot_ifc + "Type",
                stylename=self.style,
                name=self.foot_typename,
            ),
        )
        matrix = np.eye(4)
        matrix[0:3, 0] = outwards
        matrix[0:3, 1] = np.cross(UP, outwards)
        matrix[0:3, 3] = np.array(vertex.Coordinates()) + self.foot_shift * right
        api.geometry.edit_object_placement(self.file, product=element, matrix=matrix)
        return element
