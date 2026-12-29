import ifcopenshell.api.aggregate
import ifcopenshell.api.boundary
import ifcopenshell.api.geometry
import ifcopenshell.api.material
import ifcopenshell.api.root
import ifcopenshell.api.structural
import ifcopenshell.api.type
import numpy as np
from .baseclass import HullClass
from .geometry import (
    map_to_2d,
    map_to_2d_simple,
    matrix_align,
    inset_path,
    polygon_area_3d,
)
from .ifc import (
    add_face_topology_epsets,
    add_gravity_load,
    create_extruded_area_solid,
    create_face_surface,
    create_tessellation_from_mesh,
    assign_storey_byindex,
    get_type_object,
    get_thickness,
    assign_layer_style,
    get_context_by_name,
    get_finish_weight,
    get_layers_weight,
    get_structural_layer,
    get_site_altitude,
    is_load_bearing,
)

try:
    from topologist.helpers import string_to_coor, el
except ImportError:
    from ..topologist.helpers import string_to_coor, el

api = ifcopenshell.api

# Imposed loads in kN/m², EN 1991-1-1 with the UK National Annex, for a floor
# by the usage of the room above, and for a roof without access (category H)
IMPOSED_LOADS = {
    "bedroom": 1.5,
    "circulation": 1.5,
    "kitchen": 1.5,
    "living": 1.5,
    "stair": 1.5,
    "toilet": 1.5,
    "utility": 1.5,
    "outside": 2.5,
    "retail": 4.0,
    "sahn": 5.0,
    "roof": 0.6,
    "flat": 0.6,
}
ROOF_CONDITIONS = ("roof", "flat")


# Snow zone of the UK National Annex to EN 1991-1-3, figure NA.1, for the
# ground snow load at the altitude of the Site, see ground_snow_load()
SNOW_ZONE = 3


def pitch_factor(normal):
    """One for a roof up to 30°, less to nothing at 60°, as EN 1991-1-1 table
    6.10 (UK NA) and the snow shape coefficient of EN 1991-1-3 table 5.2"""
    pitch = np.degrees(np.arccos(min(1.0, abs(normal[2]))))
    return min(1.0, max(0.0, (60.0 - pitch) / 30.0))


def imposed_load(condition, normal, value=None):
    """Downward imposed load per true area of a Face in kN/m², from a load on
    plan, of the style or the default of the condition. A roof load is less on
    a pitch over 30°, and none over 60°"""
    if value is None:
        value = IMPOSED_LOADS.get(condition, 0.0)
        if condition in ROOF_CONDITIONS:
            value *= pitch_factor(normal)
    return value * abs(normal[2])


def ground_snow_load(altitude, zone=SNOW_ZONE):
    """Characteristic snow load on the ground in kN/m², UK National Annex to
    EN 1991-1-3, at an altitude in metres"""
    return max(0.0, 0.15 + (0.1 * zone + 0.05) + (altitude - 100.0) / 525.0)


def snow_load(condition, normal, altitude=0.0, value=None):
    """Downward snow load per true area of a Face in kN/m², from a load on
    plan, of the style or, on a roof, the shape coefficient 0.8 reduced over
    30° pitch times the ground snow load. No drifts, exposure or heat loss"""
    if value is None:
        value = 0.0
        if condition in ROOF_CONDITIONS:
            value = 0.8 * pitch_factor(normal) * ground_snow_load(altitude)
    return value * abs(normal[2])


def gravity_loads(condition, normal, altitude=0.0, imposed=None, snow=None):
    """Downward loads per true area of a Face in kN/m² by load case, imposed
    load on a roof is a case of its own as it isn't combined with snow"""
    name = "Imposed load"
    if condition in ROOF_CONDITIONS:
        name = "Roof imposed load"
    return {
        name: imposed_load(condition, normal, imposed),
        "Snow load": snow_load(condition, normal, altitude, snow),
    }


class Shell(HullClass):
    """A pitched roof or soffit"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcRoof"
        self.party_wall = False
        # None to take them from the Type, see get_structural_layer()
        self.structural_material = None
        self.structural_thickness = None
        # holes for the openings of a Wall on the same Face, see Molior
        self.opening_holes = None
        # kN/m² on plan, None for the default of the condition, see
        # imposed_load() and snow_load()
        self.imposed_load = None
        self.snow_load = None
        for arg in args:
            self.__dict__[arg] = args[arg]

    def execute(self):
        """Generate some ifc"""
        reference_context = get_context_by_name(
            self.file, context_identifier="Reference", target_view="GRAPH_VIEW"
        )
        body_context = get_context_by_name(self.file, context_identifier="Body")

        inclines = []
        uniform_pitch = False
        faces = [face for face in self.hull.faces if self.is_wanted(face[1]["face"])]
        if not faces:
            return
        aggregate = api.root.create_entity(
            self.file,
            ifc_class="IfcElementAssembly",
            name=self.name,
        )
        api.geometry.edit_object_placement(
            self.file,
            product=aggregate,
        )

        for face in faces:
            normal = face[1]["face"].Normal()
            inclines.append(normal[2])
        if len(inclines) > 1 and abs(max(inclines) - min(inclines)) < 0.01:
            uniform_pitch = True

        elevation = None
        for face in faces:
            vertices = [[*string_to_coor(node_str)] for node_str in face[0]]
            normal = face[1]["face"].Normal()
            for vertex in vertices:
                if elevation is None or vertex[2] < elevation:
                    elevation = el(vertex[2])

            # skip if this is within a stair core
            if (
                face[1]["face"].IsHorizontal()
                and face[1]["back_cell"]
                and face[1]["back_cell"].Usage() == "stair"
                and face[1]["front_cell"]
                and face[1]["front_cell"].Usage() == "stair"
            ):
                self.ifc = "IfcVirtualElement"

            element = api.root.create_entity(
                self.file,
                ifc_class=self.ifc,
                name=self.name,
            )
            api.aggregate.assign_object(
                self.file,
                products=[element],
                relating_object=aggregate,
            )
            add_face_topology_epsets(
                self.file,
                element,
                face[1]["face"],
                face[1]["back_cell"],
                face[1]["front_cell"],
            )

            # generate space boundar(y|ies)
            for mycell in face[1]["back_cell"], face[1]["front_cell"]:
                if mycell:
                    boundary = api.root.create_entity(
                        self.file,
                        ifc_class="IfcRelSpaceBoundary2ndLevel",
                    )

                    if mycell == face[1]["front_cell"]:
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
                    if element.is_a("IfcVirtualElement"):
                        boundary.PhysicalOrVirtualBoundary = "VIRTUAL"
                    else:
                        boundary.PhysicalOrVirtualBoundary = "PHYSICAL"
                    if self.party_wall:
                        boundary.InternalOrExternalBoundary = "EXTERNAL_FIRE"
                    elif face[1]["face"].IsHorizontal() and not face[1][
                        "face"
                    ].CellBelow(self.cellcomplex):
                        boundary.InternalOrExternalBoundary = "EXTERNAL_EARTH"
                    elif face[1]["face"].IsInternal(self.cellcomplex):
                        boundary.InternalOrExternalBoundary = "INTERNAL"
                    else:
                        boundary.InternalOrExternalBoundary = "EXTERNAL"
                    boundary.RelatedBuildingElement = element

                    cell_index = mycell.Get("index")
                    if cell_index is not None:
                        # can't assign psets to an IfcRelationship, use Description instead
                        boundary.Description = "CellIndex " + str(cell_index)
                    face_index = face[1]["face"].Get("index")
                    if face_index is not None:
                        boundary.Name = "FaceIndex " + face_index

            if element.is_a("IfcVirtualElement"):
                continue
            if not self.do_representation:
                continue

            # type (IfcVirtualElementType isn't valid)

            product_type = get_type_object(
                self.file,
                self.style_object,
                ifc_type=self.ifc + "Type",
                stylename=self.style,
                name=self.typename,
            )
            api.type.assign_type(
                self.file,
                related_objects=[element],
                relating_type=product_type,
            )

            structural_surface = None
            # no analysis model, as for the infill of a Grillage
            if self.structural_analysis_model is not None and is_load_bearing(
                product_type
            ):
                material, thickness = get_structural_layer(
                    self.file,
                    product_type,
                    self.style_object,
                    stylename=self.style,
                    material=self.structural_material,
                    thickness=self.structural_thickness,
                )
                holes = []
                if self.opening_holes is not None:
                    holes = self.opening_holes(face[1]["face"], vertices, thickness)
                face_surface = create_face_surface(self.file, vertices, normal, holes)
                # generate structural surfaces
                structural_surface = api.root.create_entity(
                    self.file,
                    ifc_class="IfcStructuralSurfaceMember",
                    name=self.style + "/" + self.name,
                    predefined_type="SHELL",
                )
                add_face_topology_epsets(
                    self.file,
                    structural_surface,
                    face[1]["face"],
                    face[1]["back_cell"],
                    face[1]["front_cell"],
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

                api.structural.assign_product(
                    self.file,
                    relating_product=structural_surface,
                    related_object=element,
                )
                for name, load in gravity_loads(
                    getattr(self, "condition", None),
                    normal,
                    get_site_altitude(self.structural_analysis_model),
                    self.imposed_load,
                    self.snow_load,
                ).items():
                    add_gravity_load(
                        self.file,
                        self.structural_analysis_model,
                        structural_surface,
                        load,
                        name,
                    )

            thickness = get_thickness(self.file, product_type)
            inner = thickness + self.offset

            nodes_2d, matrix, normal_x = map_to_2d(vertices, normal)
            lift = self.get_lift(vertices, matrix)
            nodes_2d = self.oversail(face[1]["face"], nodes_2d, matrix)

            # create a representation
            if normal[2] < -0.999:
                extrude_height = thickness
                extrude_direction = [0.0, 0.0, -1.0]
                # drawn from the bottom up, a floor is under the Face whichever way
                # this points, but a soffit hangs from it
                bottom = inner
                if getattr(self, "condition", None) == "soffit":
                    bottom = -self.offset
                matrix = matrix @ matrix_align([0.0, 0.0, bottom], [1.0, 0.0, 0.0])
            elif float(normal_x[2]) < 0.001 or not uniform_pitch:
                extrude_height = thickness
                extrude_direction = [0.0, 0.0, 1.0]
                matrix = matrix @ matrix_align([0.0, 0.0, -inner], [1.0, 0.0, 0.0])
            else:
                extrude_height = thickness / float(normal_x[2])
                extrude_direction = [
                    0.0,
                    0 - float(normal_x[1]),
                    float(normal_x[2]),
                ]
                matrix = matrix @ matrix_align(
                    [
                        0.0,
                        inner * float(normal_x[1]),
                        0.0 - (inner * float(normal_x[2])),
                    ],
                    [1.0, inner * float(normal_x[1]), 0.0],
                )

            points = inset_path(nodes_2d, inset=self.inset)
            if len(points) < 3:
                continue
            self.add_weight(
                face[1]["face"], vertices, points, product_type, structural_surface
            )

            slab = None
            if lift is not None:
                slab = lift.slab(
                    points, [extrude_height * value for value in extrude_direction]
                )
            if slab is not None:
                # the eaves are curved
                representation_type = "Tessellation"
                solid = create_tessellation_from_mesh(self.file, *slab)
            else:
                # TODO use geometry.add_slab_representation
                representation_type = "SweptSolid"
                solid = create_extruded_area_solid(
                    self.file,
                    points,
                    extrude_height,
                    direction=extrude_direction,
                )
            # the layers of a roof start inside, others start with what is seen
            assign_layer_style(
                self.file, solid, product_type, -1 if element.is_a("IfcRoof") else 0
            )
            shape = self.file.createIfcShapeRepresentation(
                body_context,
                body_context.ContextIdentifier,
                representation_type,
                [solid],
            )
            api.geometry.assign_representation(
                self.file,
                product=element,
                representation=shape,
            )
            api.geometry.edit_object_placement(
                self.file,
                product=element,
                matrix=matrix,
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

    def add_weight(self, face, vertices, points, product_type, structural_surface):
        """Tell the analysis what this weighs, all of the outline that is drawn less any
        openings, but not what is the weight of a structural member already"""
        if self.finishes is None:
            return
        area = polygon_area_3d([[*point[0:2], 0.0] for point in points])
        outline_area = area
        if self.opening_holes is not None:
            area -= sum(
                polygon_area_3d(hole)
                for hole in self.opening_holes(face, vertices, 0.0)
            )
        area = max(0.0, area)
        layers = get_layers_weight(product_type)
        if structural_surface is None:
            self.finishes.add_weight(face.Get("index"), area * layers)
            return
        rest = get_finish_weight(
            product_type, self.structural_material, self.structural_thickness
        )
        # the member stops at the edge of the Face, but a roof carries on to the eaves
        oversail = max(0.0, outline_area - polygon_area_3d(vertices))
        self.finishes.add_weight(
            face.Get("index"),
            area * rest + oversail * (layers - rest),
            structural_surface,
            area * layers,
        )
