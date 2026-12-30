"""Domain-specific extensions to IfcOpenShell

A collection of code for commonly used IFC related tasks

"""

from typing import Dict, List, Union, Optional, Any
import weakref
import numpy as np
import ifcopenshell
import ifcopenshell.entity_instance
import ifcopenshell.geom
import ifcopenshell.guid
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.group
import ifcopenshell.api.material
import ifcopenshell.api.owner
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.structural
import ifcopenshell.api.style
import ifcopenshell.api.unit
import ifcopenshell.util.element
import ifcopenshell.util.placement
import ifcopenshell.util.shape
import ifcopenshell.util.system
from ..geometry import (
    polygon_area_3d,
    matrix_align,
    add_2d,
    subtract_2d,
    x_product_3d,
    subtract_3d,
    normalise_3d,
)

api = ifcopenshell.api

# IfcOpenShell replaced get_local_placement() with get_placement() in October
# 2026, both give the fully composed matrix in file units. Released wheels on
# PyPI still only have the old one.
get_placement = getattr(
    ifcopenshell.util.placement,
    "get_placement",
    getattr(ifcopenshell.util.placement, "get_local_placement", None),
)

# Registry to keep library files alive as long as the project file exists
# Maps project IFC files to lists of library IFC files they depend on
_library_file_registry: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _register_library_file(
    project_file: ifcopenshell.file, library_file: ifcopenshell.file
) -> None:
    """Register a library file to keep it alive as long as the project file exists.

    This prevents library files from being garbage collected while their entities
    are still referenced by the project file, which would cause segmentation faults.

    Args:
        project_file: The IFC project file that depends on the library.
        library_file: The IFC library file to keep alive.
    """
    if project_file not in _library_file_registry:
        _library_file_registry[project_file] = []
    if library_file not in _library_file_registry[project_file]:
        _library_file_registry[project_file].append(library_file)


def init(name: str = "Homemaker Project") -> ifcopenshell.file:
    """Creates and sets up an IFC 'file' object with basic project structure.

    Args:
        name: The name to give to the IFC project.

    Returns:
        The initialized IFC file with project, person, organization, and units.
    """
    file = api.project.create_file()
    api.owner.add_person(file)
    api.owner.add_organisation(file)

    api.root.create_entity(
        file,
        ifc_class="IfcProject",
        name=name,
    )

    length_unit = api.unit.add_si_unit(file, unit_type="LENGTHUNIT")
    force_unit = api.unit.add_si_unit(file, unit_type="FORCEUNIT", prefix="KILO")
    # stiffness is in Pa and density in kg/m3, as held by share/*/library.ifc
    pressure_unit = api.unit.add_si_unit(file, unit_type="PRESSUREUNIT")
    mass_unit = api.unit.add_si_unit(file, unit_type="MASSUNIT", prefix="KILO")
    unit_assignment = api.unit.assign_unit(file)
    unit_assignment.Units = [
        length_unit,
        api.unit.add_si_unit(file, unit_type="AREAUNIT"),
        api.unit.add_si_unit(file, unit_type="VOLUMEUNIT"),
        api.unit.add_si_unit(file, unit_type="PLANEANGLEUNIT"),
        force_unit,
        api.unit.add_derived_unit(
            file, "LINEARMOMENTUNIT", None, {force_unit: 1, length_unit: 1}
        ),
        api.unit.add_derived_unit(
            file, "LINEARFORCEUNIT", None, {force_unit: 1, length_unit: -1}
        ),
        api.unit.add_derived_unit(
            file, "PLANARFORCEUNIT", None, {force_unit: 1, length_unit: -2}
        ),
        pressure_unit,
        api.unit.add_derived_unit(
            file, "MODULUSOFELASTICITYUNIT", None, {pressure_unit: 1}
        ),
        mass_unit,
        api.unit.add_derived_unit(
            file, "MASSDENSITYUNIT", None, {mass_unit: 1, length_unit: -3}
        ),
    ]

    create_default_contexts(file)

    return file


def create_default_contexts(self: ifcopenshell.file) -> None:
    """Creates a standard set of representation contexts for the IFC model.

    This function establishes a comprehensive set of geometric representation contexts
    for different views and purposes within the IFC model.

    Args:
        self: The IFC file where contexts should be created.
    """
    get_context_by_name(
        self,
        context_identifier="Body",
        parent_context_identifier="Model",
        target_view="MODEL_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Box",
        parent_context_identifier="Model",
        target_view="MODEL_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Clearance",
        parent_context_identifier="Model",
        target_view="MODEL_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Surface",
        parent_context_identifier="Model",
        target_view="SKETCH_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Reference",
        parent_context_identifier="Model",
        target_view="GRAPH_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="FootPrint",
        parent_context_identifier="Model",
        target_view="PLAN_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Reference",
        parent_context_identifier="Model",
        target_view="SKETCH_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Annotation",
        parent_context_identifier="Plan",
        target_view="PLAN_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Annotation",
        parent_context_identifier="Plan",
        target_view="SECTION_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Annotation",
        parent_context_identifier="Plan",
        target_view="ELEVATION_VIEW",
    )
    get_context_by_name(
        self,
        context_identifier="Axis",
        parent_context_identifier="Plan",
        target_view="GRAPH_VIEW",
    )


def create_storeys(
    self: ifcopenshell.file,
    parent: ifcopenshell.entity_instance,
    elevations: Dict[float, int],
) -> None:
    """Add Storey Spatial Elements to a Building.

    Args:
        self: The IFC file.
        parent: The parent building element to which storeys will be added.
        elevations: A dictionary mapping elevation heights (float) to storey numbers (int).
            For example: {0.0: 0, 3.5: 1, 7.0: 2} for ground, first, and second floors.
    """
    if elevations == {}:
        elevations[0.0] = 0
    for elevation in sorted(elevations):
        for storey in self.by_type("IfcBuildingStorey"):
            if (
                storey.Name == str(elevations[elevation])
                and storey.Decomposes
                and storey.Decomposes[0].RelatingObject == parent
            ):
                continue
        mystorey = api.root.create_entity(
            self,
            ifc_class="IfcBuildingStorey",
            name=str(elevations[elevation]),
        )
        api.attribute.edit_attributes(
            self,
            product=mystorey,
            attributes={
                "Elevation": elevation,
                "Description": "Storey " + mystorey.Name,
                "LongName": "Storey " + mystorey.Name,
                "CompositionType": "ELEMENT",
            },
        )
        api.aggregate.assign_object(self, products=[mystorey], relating_object=parent)
        api.geometry.edit_object_placement(
            self,
            product=mystorey,
            matrix=matrix_align([0.0, 0.0, elevation], [1.0, 0.0, 0.0]),
        )


def get_context_by_name(
    self: ifcopenshell.file,
    parent_context_identifier: Optional[str] = None,
    context_identifier: Optional[str] = None,
    target_view: Optional[str] = None,
) -> ifcopenshell.entity_instance:
    """Retrieve or create a Representation Context in the IFC model.

    This function locates an existing context or creates a new one based on the
    provided parameters.

    Args:
        self: The IFC file where the context should be found or created.
        parent_context_identifier: The identifier of the parent context (e.g., "Model" or "Plan").
        context_identifier: The identifier of the context to retrieve or create (e.g., "Body", "Axis").
        target_view: The target view for the context (e.g., "MODEL_VIEW", "PLAN_VIEW").

    Returns:
        The retrieved or newly created context entity.
    """
    mycontext = get_context(
        self,
        parent_context_identifier,
        subcontext=context_identifier,
        target_view=target_view,
    )
    if mycontext:
        return mycontext
    if context_identifier in ["Model", "Plan", "NotDefined"]:
        mycontext = get_context(self, context_identifier)
        if mycontext:
            return mycontext
        return api.context.add_context(self, context_type=context_identifier)
    parent_context = get_context_by_name(
        self, context_identifier=parent_context_identifier
    )
    return api.context.add_context(
        self,
        context_identifier=context_identifier,
        context_type=parent_context.ContextType,
        parent=parent_context,
        target_view=target_view,
    )


# pasted from ifcopenshell.util.representation due to blender dependency
def get_context(
    ifc_file: ifcopenshell.file,
    context: Optional[str] = None,
    subcontext: Optional[str] = None,
    target_view: Optional[str] = None,
) -> Optional[ifcopenshell.entity_instance]:
    """Retrieve a geometric representation context from the IFC file.

    Args:
        ifc_file: The IFC file to search in.
        context: The top-level context type (e.g., "Model", "Plan").
        subcontext: The subcontext identifier (e.g., "Body", "Axis").
        target_view: The target view (e.g., "MODEL_VIEW", "PLAN_VIEW").

    Returns:
        The matching context entity, or None if not found.
    """
    if subcontext or target_view:
        elements = ifc_file.by_type("IfcGeometricRepresentationSubContext")
    else:
        elements = ifc_file.by_type(
            "IfcGeometricRepresentationContext", include_subtypes=False
        )
    for element in elements:
        if context and element.ContextType != context:
            continue
        if subcontext and getattr(element, "ContextIdentifier") != subcontext:
            continue
        if target_view and getattr(element, "TargetView") != target_view:
            continue
        return element
    return None


def compound_angle(degrees: float) -> List[int]:
    """An IfcCompoundPlaneAngleMeasure of decimal degrees.

    Degrees, minutes, seconds and microseconds, all with the same sign.
    Rounded to the microsecond before splitting, so a part can't be 60 seconds
    or a million microseconds."""
    sign = -1 if degrees < 0 else 1
    microseconds = round(abs(degrees) * 3600000000)
    seconds, microseconds = divmod(microseconds, 1000000)
    minutes, seconds = divmod(seconds, 60)
    degrees, minutes = divmod(minutes, 60)
    return [sign * part for part in (degrees, minutes, seconds, microseconds)]


def get_site_by_name(
    self: ifcopenshell.file,
    parent: ifcopenshell.entity_instance,
    name: str,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    elevation: Optional[float] = None,
) -> ifcopenshell.entity_instance:
    """Add a Site to a Project, or retrieve if already there.

    Args:
        self: The IFC file.
        parent: The parent project to which the site belongs.
        name: The name of the site to find or create.
        latitude: Decimal degrees, north is positive.
        longitude: Decimal degrees, east is positive.
        elevation: Metres above sea level.

    A location that is given replaces the location of an existing site. A new
    site with no location given is in Sheffield.

    Returns:
        The existing or newly created site entity.
    """
    for site in self.by_type("IfcSite"):
        if (
            site.Name == name
            and site.Decomposes
            and site.Decomposes[0].RelatingObject == parent
        ):
            break
    else:
        site = api.root.create_entity(self, ifc_class="IfcSite", name=name)
        api.aggregate.assign_object(self, products=[site], relating_object=parent)
        if latitude is None and longitude is None and elevation is None:
            latitude, longitude, elevation = 53 + 23 / 60, -(1 + 28 / 60), 75.0
    attributes = {}
    if latitude is not None:
        attributes["RefLatitude"] = compound_angle(latitude)
    if longitude is not None:
        attributes["RefLongitude"] = compound_angle(longitude)
    if elevation is not None:
        attributes["RefElevation"] = float(elevation)
    if attributes:
        api.attribute.edit_attributes(self, product=site, attributes=attributes)
    return site


def get_building_by_name(
    self: ifcopenshell.file, parent: ifcopenshell.entity_instance, name: str
) -> ifcopenshell.entity_instance:
    """Add a Building to a Site, or retrieve if already there.

    Args:
        self: The IFC file.
        parent: The parent site to which the building belongs.
        name: The name of the building to find or create.

    Returns:
        The existing or newly created building entity.
    """
    for building in self.by_type("IfcBuilding"):
        if (
            building.Name == name
            and building.Decomposes
            and building.Decomposes[0].RelatingObject == parent
        ):
            return building
    building = api.root.create_entity(self, ifc_class="IfcBuilding", name=name)
    api.geometry.edit_object_placement(
        self,
        product=building,
    )
    api.aggregate.assign_object(self, products=[building], relating_object=parent)
    return building


# m/s², to turn mass into weight
GRAVITY = 9.81

# EN 1990 equation 6.10 with the UK National Annex, and the characteristic
# combination. Imposed load on a roof isn't combined with snow (EN 1991-1-1
# 3.3.2), floors accompany snow with psi0 0.7
LOAD_COMBINATIONS = {
    "ULS": {"Dead load": 1.35, "Imposed load": 1.5, "Roof imposed load": 1.5},
    "ULS snow": {"Dead load": 1.35, "Imposed load": 1.05, "Snow load": 1.5},
    "SLS": {"Dead load": 1.0, "Imposed load": 1.0, "Roof imposed load": 1.0},
    "SLS snow": {"Dead load": 1.0, "Imposed load": 0.7, "Snow load": 1.0},
}


def get_structural_analysis_model_by_name(
    self: ifcopenshell.file, spatial_element: ifcopenshell.entity_instance, name: str
) -> ifcopenshell.entity_instance:
    """Add a structural model to a building, or retrieve if already there.

    Args:
        self: The IFC file.
        spatial_element: The building or other spatial element the structural model services.
        name: The name for the structural model.

    Returns:
        The existing or newly created structural analysis model entity.
    """
    for model in self.by_type("IfcStructuralAnalysisModel"):
        if (
            model.Name == "Structure/" + name
            and model.ServicesBuildings
            and spatial_element in model.ServicesBuildings[0].RelatedBuildings
        ):
            return model
    model = api.structural.add_structural_analysis_model(self)
    model.Name = "Structure/" + name
    api.structural.assign_to_building(
        self,
        structural_analysis_model=model,
        building=spatial_element,
    )
    # the weight of the structure, acting downwards
    dead_load = api.root.create_entity(
        self,
        ifc_class="IfcStructuralLoadCase",
        name="Dead load",
        predefined_type="LOAD_CASE",
    )
    api.attribute.edit_attributes(
        self,
        product=dead_load,
        attributes={
            "ActionSource": "DEAD_LOAD_G",
            "ActionType": "PERMANENT_G",
            "SelfWeightCoefficients": [0.0, 0.0, -1.0],
        },
    )
    # the use of floors, of roofs, and snow on roofs, see add_gravity_load()
    load_cases = {"Dead load": dead_load}
    for name, source in (
        ("Imposed load", "LIVE_LOAD_Q"),
        ("Roof imposed load", "LIVE_LOAD_Q"),
        ("Snow load", "SNOW_S"),
    ):
        load_case = api.root.create_entity(
            self,
            ifc_class="IfcStructuralLoadCase",
            name=name,
            predefined_type="LOAD_CASE",
        )
        api.attribute.edit_attributes(
            self,
            product=load_case,
            attributes={"ActionSource": source, "ActionType": "VARIABLE_Q"},
        )
        load_cases[name] = load_case
    groups = list(load_cases.values())
    for name, factors in LOAD_COMBINATIONS.items():
        combination = api.root.create_entity(
            self,
            ifc_class="IfcStructuralLoadGroup",
            name=name,
            predefined_type="LOAD_COMBINATION",
        )
        api.attribute.edit_attributes(
            self,
            product=combination,
            attributes={"ActionSource": "NOTDEFINED", "ActionType": "NOTDEFINED"},
        )
        for load_case, factor in factors.items():
            self.createIfcRelAssignsToGroupByFactor(
                ifcopenshell.guid.new(),
                RelatedObjects=[load_cases[load_case]],
                RelatingGroup=combination,
                Factor=factor,
            )
        groups.append(combination)
    model.LoadedBy = groups
    return model


def connect_curve_member(
    self: ifcopenshell.file,
    member: ifcopenshell.entity_instance,
    connection: ifcopenshell.entity_instance,
) -> ifcopenshell.entity_instance:
    """Relate a structural curve member to a point connection.

    A member that stops short of the connection is related to it with an
    eccentricity, otherwise the gap looks like a mistake. Both are expected to be
    in the same placement.

    Args:
        self: The IFC file.
        member: An IfcStructuralCurveMember with a straight Edge.
        connection: An IfcStructuralPointConnection.

    Returns:
        The IfcRelConnectsStructuralMember, or IfcRelConnectsWithEccentricity.
    """
    for relation in connection.ConnectsStructuralMembers:
        if relation.RelatingStructuralMember == member:
            return relation
    edge = member.Representation.Representations[0].Items[0]
    start = np.array(edge.EdgeStart.VertexGeometry.Coordinates)
    end = np.array(edge.EdgeEnd.VertexGeometry.Coordinates)
    vertex = connection.Representation.Representations[0].Items[0]
    joint = np.array(vertex.VertexGeometry.Coordinates)
    length = np.linalg.norm(end - start)
    x_axis = (end - start) / length
    along = (joint - start) @ x_axis
    # nearest point on the member
    distance = min(max(along, 0.0), length)
    offset = start + distance * x_axis - joint
    if np.linalg.norm(offset) < 0.001:
        return api.structural.add_structural_member_connection(
            self,
            relating_structural_member=member,
            related_structural_connection=connection,
        )
    # local axes of the member, the origin is its start
    z_axis = np.array(member.Axis.DirectionRatios)
    z_axis = z_axis - (z_axis @ x_axis) * x_axis
    z_axis = z_axis / np.linalg.norm(z_axis)
    y_axis = np.cross(z_axis, x_axis)
    relation = api.root.create_entity(self, ifc_class="IfcRelConnectsWithEccentricity")
    relation.RelatingStructuralMember = member
    relation.RelatedStructuralConnection = connection
    relation.ConnectionConstraint = self.createIfcConnectionPointEccentricity(
        self.createIfcVertexPoint(
            self.createIfcCartesianPoint([float(distance), 0.0, 0.0])
        ),
        self.createIfcVertexPoint(
            self.createIfcCartesianPoint([float(value) for value in joint])
        ),
        *[float(offset @ axis) for axis in (x_axis, y_axis, z_axis)],
    )
    return relation


def add_gravity_load(
    self: ifcopenshell.file,
    model: ifcopenshell.entity_instance,
    structural_member: ifcopenshell.entity_instance,
    value: float,
    name: str = "Imposed load",
) -> Optional[ifcopenshell.entity_instance]:
    """Load a Structural Member downwards in a load case of the model.

    Args:
        self: The IFC file.
        model: The structural analysis model with the load case.
        structural_member: The surface or curve member to load, or a curve
            connection, for whatever is along it.
        value: The load in kN/m² of a surface, or kN/m of a curve, nothing is
            added if zero.
        name: The load case, 'Dead load' for what isn't part of a member,
            'Imposed load', 'Roof imposed load' or 'Snow load'.

    Returns:
        The new Structural Planar or Curve Action, or None.
    """
    if value <= 0.0:
        return None
    (load_case,) = [group for group in model.LoadedBy or [] if group.Name == name]
    if structural_member.is_a("IfcStructuralCurveMember") or structural_member.is_a(
        "IfcStructuralCurveConnection"
    ):
        applied_load = api.structural.add_structural_load(
            self, name=name, ifc_class="IfcStructuralLoadLinearForce"
        )
        applied_load.LinearForceZ = -float(value)
        ifc_class = "IfcStructuralCurveAction"
    else:
        applied_load = api.structural.add_structural_load(
            self, name=name, ifc_class="IfcStructuralLoadPlanarForce"
        )
        applied_load.PlanarForceZ = -float(value)
        ifc_class = "IfcStructuralPlanarAction"
    action = api.structural.add_structural_activity(
        self,
        applied_load=applied_load,
        structural_member=structural_member,
        ifc_class=ifc_class,
    )
    action.Name = name
    api.group.assign_group(self, products=[action], group=load_case)
    return action


def get_site_altitude(model: ifcopenshell.entity_instance) -> float:
    """Metres above sea level of the Site of the Building a structural model
    services, zero if it isn't known"""
    for rel in model.ServicesBuildings or []:
        for building in rel.RelatedBuildings:
            for decomposes in building.Decomposes or []:
                site = decomposes.RelatingObject
                if site.is_a("IfcSite") and site.RefElevation is not None:
                    return float(site.RefElevation)
    return 0.0


def get_library_by_name(
    self: ifcopenshell.file, library_name: str
) -> ifcopenshell.entity_instance:
    """Retrieve a Project Library by name, creating it if necessary.

    Args:
        self: The IFC file.
        library_name: The name of the library to find or create.

    Returns:
        The existing or newly created project library entity.
    """
    for library in self.by_type("IfcProjectLibrary"):
        if library.Name == library_name:
            return library
    library = api.root.create_entity(
        self, ifc_class="IfcProjectLibrary", name=library_name
    )
    api.project.assign_declaration(
        self,
        definitions=[library],
        relating_context=self.by_type("IfcProject")[0],
    )
    return library


def get_material_by_name(
    self: ifcopenshell.file,
    style_object: Any,
    stylename: str = "default",
    name: str = "Error",
) -> ifcopenshell.entity_instance:
    """Retrieve an IfcMaterial by name, creating it if necessary.

    Args:
        self: The IFC file.
        style_object: The style manager object that provides library access.
        stylename: The name of the style collection to search in.
        name: The name of the material to find or create.

    Returns:
        The existing or newly created material entity.
    """
    materials = {}
    for material in self.by_type("IfcMaterial"):
        materials[material.Name] = material
    if name in materials:
        mymaterial = materials[name]
    else:
        (found_stylename, library_file, element) = style_object.get_from_library(
            stylename, "IfcMaterial", name
        )
        if element:
            # Register library file to prevent garbage collection
            _register_library_file(self, library_file)
            # add to current project from library file
            mymaterial = api.project.append_asset(
                self, library=library_file, element=element
            )
        else:
            # we need to create a new material
            mymaterial = api.material.add_material(self, name=name)
    return mymaterial


def assign_structural_profile(
    self: ifcopenshell.file,
    structural_member: ifcopenshell.entity_instance,
    type_product: Optional[ifcopenshell.entity_instance],
    style_object: Any,
    stylename: str = "default",
    profile: Optional[list] = None,
    material: Optional[str] = None,
    default_profile: Optional[list] = None,
) -> None:
    """Give a Structural Curve Member a Profile Set like its Element's.

    The Profile is the one given, as ["IfcRectangleProfileDef", {attributes}],
    or else the Type's if it is parametric, as a profile drawn around the
    shape of a moulding isn't one an analysis can use, or else the default.

    The Material is the one named, or else the Type's if it has a
    YoungModulus to analyse with, or else Concrete.

    Args:
        self: The IFC file.
        structural_member: The IfcStructuralCurveMember.
        type_product: The Type of the Element, or None.
        style_object: The style manager object that provides library access.
        stylename: The style to look for a named Material in.
        profile: A profile definition from a style, or None.
        material: The name of a Material from a style, or None.
        default_profile: A profile definition, a 0.2 square if None.
    """
    if default_profile is None:
        default_profile = [
            "IfcRectangleProfileDef",
            {"ProfileType": "AREA", "XDim": 0.2, "YDim": 0.2},
        ]
    type_profile = None
    type_material = None
    if type_product is not None:
        for association in type_product.HasAssociations:
            if not association.is_a("IfcRelAssociatesMaterial"):
                continue
            relating = association.RelatingMaterial
            if relating.is_a("IfcMaterialProfileSet") and relating.MaterialProfiles:
                type_profile = relating.MaterialProfiles[0].Profile
                type_material = relating.MaterialProfiles[0].Material
            elif relating.is_a("IfcMaterial"):
                type_material = relating

    if profile is not None:
        ifc_profile = self.create_entity(profile[0], **profile[1])
    elif type_profile is not None and type_profile.is_a("IfcParameterizedProfileDef"):
        ifc_profile = type_profile
    else:
        ifc_profile = self.create_entity(default_profile[0], **default_profile[1])

    if material is not None:
        ifc_material = get_material_by_name(
            self, style_object, name=material, stylename=stylename
        )
    elif type_material is not None and ifcopenshell.util.element.get_psets(
        type_material
    ).get("Pset_MaterialMechanical", {}).get("YoungModulus"):
        ifc_material = type_material
    else:
        ifc_material = get_material_by_name(
            self, style_object, name="Concrete", stylename=stylename
        )

    rel = api.material.assign_material(
        self, products=[structural_member], type="IfcMaterialProfileSet"
    )
    material_profile = api.material.add_profile(
        self, profile_set=rel.RelatingMaterial, material=ifc_material
    )
    api.material.assign_profile(
        self, material_profile=material_profile, profile=ifc_profile
    )


def is_load_bearing(type_product: Optional[ifcopenshell.entity_instance]) -> bool:
    """Whether an Element of this Type gets a structural member.

    Only a Pset_*Common LoadBearing that is FALSE says no, so a Type without
    the property, or no Type at all, is load bearing.

    Args:
        type_product: The Type of the Element, or None.

    Returns:
        False if the Type says it is not load bearing, else True.
    """
    if type_product is None:
        return True
    for name, pset in ifcopenshell.util.element.get_psets(type_product).items():
        if name.endswith("Common") and pset.get("LoadBearing") is False:
            return False
    return True


def get_material_layers(
    type_product: Optional[ifcopenshell.entity_instance],
) -> List[ifcopenshell.entity_instance]:
    """The Material Layers of a Type, none if it hasn't got a Layer Set"""
    if type_product is None:
        return []
    layer_set = ifcopenshell.util.element.get_material(type_product)
    if layer_set is None or not layer_set.is_a("IfcMaterialLayerSet"):
        return []
    return list(layer_set.MaterialLayers)


def get_stiff_layer(
    type_product: Optional[ifcopenshell.entity_instance],
) -> Optional[ifcopenshell.entity_instance]:
    """The thickest Material Layer of a Type with a YoungModulus, or None"""
    layer = None
    for material_layer in get_material_layers(type_product):
        if material_layer.Material is None or not (
            ifcopenshell.util.element.get_psets(material_layer.Material)
            .get("Pset_MaterialMechanical", {})
            .get("YoungModulus")
        ):
            continue
        if layer is None or material_layer.LayerThickness > layer.LayerThickness:
            layer = material_layer
    return layer


def get_material_weight(material: Optional[ifcopenshell.entity_instance]) -> float:
    """The weight of a Material in kN/m³, zero if it has no MassDensity"""
    if material is None:
        return 0.0
    density = (
        ifcopenshell.util.element.get_psets(material)
        .get("Pset_MaterialCommon", {})
        .get("MassDensity")
    )
    return float(density or 0.0) * GRAVITY / 1000.0


def get_layers_weight(
    type_product: Optional[ifcopenshell.entity_instance],
) -> float:
    """The weight of all the Layers of a Type in kN/m²"""
    return sum(
        layer.LayerThickness * get_material_weight(layer.Material)
        for layer in get_material_layers(type_product)
    )


def get_finish_weight(
    type_product: Optional[ifcopenshell.entity_instance],
    material: Optional[str] = None,
    thickness: Optional[float] = None,
) -> float:
    """The weight in kN/m² of a Type that its Structural Surface Member leaves out.

    That is the Layers other than the one that get_structural_layer() uses. With
    no such Layer, the member is what the style says it is, under all of the
    Layers. If the style doesn't say, the member is only a stand-in for the whole
    of the element, so nothing is left out.

    Args:
        type_product: The Type of the Element, or None.
        material: The name of a Material from a style, or None.
        thickness: A thickness from a style, or None.

    Returns:
        The weight in kN/m².
    """
    layer = get_stiff_layer(type_product)
    if layer is None and material is None and thickness is None:
        return 0.0
    weight = get_layers_weight(type_product)
    if layer is not None:
        weight -= layer.LayerThickness * get_material_weight(layer.Material)
    return max(0.0, weight)


def get_line_weight(
    type_product: Optional[ifcopenshell.entity_instance],
) -> float:
    """The weight in kN/m of a linear Element, from the Profiles of its Type"""
    if type_product is None:
        return 0.0
    profile_set = ifcopenshell.util.element.get_material(type_product)
    if profile_set is None or not profile_set.is_a("IfcMaterialProfileSet"):
        return 0.0
    weight = 0.0
    for material_profile in profile_set.MaterialProfiles:
        density = get_material_weight(material_profile.Material)
        if density and material_profile.Profile is not None:
            shape = ifcopenshell.geom.create_shape(
                ifcopenshell.geom.settings(), material_profile.Profile
            )
            area = float(ifcopenshell.util.shape.get_area(shape))
            # a rectangle comes as an outline, with no triangles to measure
            if not len(shape.faces):
                area = polygon_area_3d(ifcopenshell.util.shape.get_vertices(shape))
            weight += density * area
    return weight


def get_structural_layer(
    self: ifcopenshell.file,
    type_product: Optional[ifcopenshell.entity_instance],
    style_object: Any,
    stylename: str = "default",
    material: Optional[str] = None,
    thickness: Optional[float] = None,
    default_material: str = "Concrete",
) -> tuple:
    """The Material and Thickness of a Structural Surface Member for an Element.

    The Material is the one named, or else that of the thickest Layer of the
    Type with a YoungModulus to analyse with, or else the default. The
    Thickness is the one given, or else that Layer's, or else 0.2.

    Args:
        self: The IFC file.
        type_product: The Type of the Element, or None.
        style_object: The style manager object that provides library access.
        stylename: The style to look for a named Material in.
        material: The name of a Material from a style, or None.
        thickness: A thickness from a style, or None.
        default_material: The name of a Material to use otherwise.

    Returns:
        The IfcMaterial and the thickness.
    """
    layer = get_stiff_layer(type_product)

    if material is not None:
        ifc_material = get_material_by_name(
            self, style_object, name=material, stylename=stylename
        )
    elif layer is not None:
        ifc_material = layer.Material
    else:
        ifc_material = get_material_by_name(
            self, style_object, name=default_material, stylename=stylename
        )

    if thickness is None:
        thickness = layer.LayerThickness if layer is not None else 0.2
    return ifc_material, thickness


def get_parent_building(
    entity: ifcopenshell.entity_instance,
) -> Optional[ifcopenshell.entity_instance]:
    """Retrieve whatever Building contains this entity, or None.

    This function traverses the IFC relationship hierarchy to find the building
    that contains the given entity, a Building is its own.

    Args:
        entity: The IFC entity to find the containing building for.

    Returns:
        The parent building entity, or None if not found.
    """
    if entity.is_a("IfcBuilding"):
        return entity
    if entity.is_a("IfcElement"):
        parents = entity.ContainedInStructure
        decomposes = entity.Decomposes
        if not parents:
            if not decomposes:
                return None
            parent = decomposes[0].RelatingObject
        else:
            parent = parents[0].RelatingStructure
    elif entity.is_a("IfcSpatialElement") or entity.is_a("IfcSpatialStructureElement"):
        decomposes = entity.Decomposes
        if not decomposes:
            return None
        parent = decomposes[0].RelatingObject
    elif entity.is_a("IfcStructuralItem"):
        assignments = entity.HasAssignments
        if not assignments:
            return None
        parent = assignments[0].RelatingGroup
    elif entity.is_a("IfcSystem"):
        services = entity.ServicesBuildings
        if not services:
            return None
        parent = services[0].RelatedBuildings[0]
    else:
        return None
    return get_parent_building(parent)


def get_thickness(
    self: ifcopenshell.file, product: ifcopenshell.entity_instance
) -> float:
    """Gets total thickness for extruded products and types.

    For products with associated material layer sets, calculates the
    total thickness by summing the thicknesses of all layers.

    Args:
        self: The IFC file.
        product: The product to calculate thickness for.

    Returns:
        The total thickness as a float.
    """
    thickness = 0.0
    for association in product.HasAssociations:
        if association.is_a("IfcRelAssociatesMaterial"):
            relating_material = association.RelatingMaterial
            if relating_material.is_a("IfcMaterialLayerSet"):
                for material_layer in relating_material.MaterialLayers:
                    thickness += material_layer.LayerThickness
    return thickness


def create_closed_profile_from_points(
    self: ifcopenshell.file, points: List[List[float]]
) -> ifcopenshell.entity_instance:
    """Creates a closed 2D profile from list of 2D points.

    Args:
        self: The IFC file.
        points: A list of 2D points as [x, y] coordinates that define the profile outline.
            The first and last points should match to create a closed loop.

    Returns:
        An IfcArbitraryClosedProfileDef entity.
    """
    # a closed polyline has first and last points coincident
    if not points[len(points) - 1] == points[0]:
        points.append(points[0])

    return self.createIfcArbitraryClosedProfileDef(
        "AREA",
        None,
        self.createIfcPolyline(
            [self.createIfcCartesianPoint(point) for point in points]
        ),
    )


def create_extruded_area_solid(
    self: ifcopenshell.file,
    points: List[List[float]],
    height: float,
    direction: List[float] = [0.0, 0.0, 1.0],
    holes: Optional[List[List[List[float]]]] = None,
) -> ifcopenshell.entity_instance:
    """A simple vertically extruded profile.

    Args:
        self: The IFC file.
        points: A list of 2D points defining the profile to extrude.
        height: The extrusion height.
        direction: The direction vector for extrusion (default: upward in Z-axis).
        holes: Lists of 2D points, each a hole in the profile.

    Returns:
        An IfcExtrudedAreaSolid entity.
    """
    profile = create_closed_profile_from_points(self, points)
    if holes:
        profile = self.createIfcArbitraryProfileDefWithVoids(
            "AREA",
            None,
            profile.OuterCurve,
            [
                create_closed_profile_from_points(self, hole).OuterCurve
                for hole in holes
            ],
        )
    return self.createIfcExtrudedAreaSolid(
        profile,
        self.createIfcAxis2Placement3D(
            self.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None
        ),
        self.createIfcDirection(direction),
        height,
    )


def create_extruded_area_solid2(
    self: ifcopenshell.file,
    material_profile: ifcopenshell.entity_instance,
    start: List[float],
    direction: List[float],
    length: float,
) -> ifcopenshell.entity_instance:
    """Create an extruded solid from a material profile, with specific orientation.

    Args:
        self: The IFC file.
        material_profile: The material profile containing the profile to extrude.
        start: The starting point [x, y, z] for the extrusion.
        direction: The direction vector for the extrusion axis.
        length: The length of extrusion.

    Returns:
        An IfcExtrudedAreaSolid entity.
    """
    return self.createIfcExtrudedAreaSolid(
        material_profile.Profile,
        self.createIfcAxis2Placement3D(
            self.createIfcCartesianPoint(start),
            self.createIfcDirection(subtract_3d([0.0, 0.0, 0.0], direction)),
            self.createIfcDirection([direction[1], -direction[0], direction[2]]),
        ),
        self.createIfcDirection([0.0, 0.0, -1.0]),
        length,
    )


def create_face_surface(
    self: ifcopenshell.file,
    polygon: List[List[float]],
    normal: List[float],
    holes: Optional[List[List[List[float]]]] = None,
) -> ifcopenshell.entity_instance:
    """Create a single-face shape.

    Args:
        self: The IFC file.
        polygon: A list of 3D points defining the vertices of the face.
        normal: The normal vector of the face.
        holes: Lists of 3D points defining the vertices of openings in the face.

    Returns:
        An IfcFaceSurface entity.
    """
    surface = self.createIfcPlane(
        self.createIfcAxis2Placement3D(
            self.createIfcCartesianPoint(polygon[0]),
            self.createIfcDirection(normal),
            self.createIfcDirection(normalise_3d(subtract_3d(polygon[1], polygon[0]))),
        )
    )

    def edge_loop(points):
        vertices = [
            self.createIfcVertexPoint(self.createIfcCartesianPoint(point))
            for point in points
        ]
        return self.createIfcEdgeLoop(
            [
                self.createIfcOrientedEdge(None, None, edge, True)
                for edge in [
                    self.createIfcEdge(vertices[i - 1], vertices[i])
                    for i in range(len(points))
                ]
            ]
        )

    bounds = [self.createIfcFaceOuterBound(edge_loop(polygon), True)]
    for hole in holes or []:
        bounds.append(self.createIfcFaceBound(edge_loop(hole), True))
    return self.createIfcFaceSurface(bounds, surface, True)


def get_profile_points(profile: ifcopenshell.entity_instance) -> List[List[float]]:
    """Corners of a Profile that has straight sides.

    Args:
        profile: An IfcArbitraryClosedProfileDef or IfcRectangleProfileDef.

    Returns:
        A list of 2D points, the first isn't repeated at the end.
    """
    if profile.is_a() == "IfcRectangleProfileDef" and profile.Position is None:
        x, y = profile.XDim / 2, profile.YDim / 2
        return [[-x, -y], [x, -y], [x, y], [-x, y]]
    curve = getattr(profile, "OuterCurve", None)
    points = []
    if curve is not None and curve.is_a("IfcPolyline"):
        points = [point.Coordinates for point in curve.Points]
    elif curve is not None and curve.is_a("IfcIndexedPolyCurve"):
        points = curve.Points.CoordList
        segments = curve.Segments or []
        if any(segment.is_a("IfcArcIndex") for segment in segments):
            points = []
        elif segments:
            points = [points[index - 1] for segment in segments for index in segment[0]]
    result = []
    for point in points:
        point = [float(value) for value in point[0:2]]
        if point not in result:
            result.append(point)
    if len(result) < 3:
        raise ValueError(f"Profile '{profile.ProfileName}' doesn't have straight sides")
    return result


def create_tessellation_from_mesh(
    self: ifcopenshell.file, vertices: List[List[float]], faces: List[List[int]]
) -> ifcopenshell.entity_instance:
    """Create a Tessellation from vertex coordinates and faces.

    Args:
        self: The IFC file.
        vertices: A list of 3D points defining the vertices of the mesh.
        faces: A list of lists of vertex indices defining the faces of the mesh.

    Returns:
        An IfcPolygonalFaceSet entity.
    """
    pointlist = self.createIfcCartesianPointList3D(vertices)
    indexedfaces = [
        self.createIfcIndexedPolygonalFace([index + 1 for index in face])
        for face in faces
    ]
    return self.createIfcPolygonalFaceSet(pointlist, True, indexedfaces, None)


def create_tessellations_from_mesh_split(
    self: ifcopenshell.file,
    vertices: List[List[float]],
    faces: Dict[str, List[List[int]]],
) -> List[ifcopenshell.entity_instance]:
    """Create a Tessellation from vertex coordinates and split faces.

    Args:
        self: The IFC file.
        vertices: A list of 3D points defining the vertices of the mesh.
        faces: A dictionary mapping style names to lists of face vertex indices.

    Returns:
        A list of IfcPolygonalFaceSet entities with associated styles.
    """
    pointlist = self.createIfcCartesianPointList3D(vertices)
    tessellations = []
    index = 0
    for stylename in faces:
        indexedfaces = [
            self.createIfcIndexedPolygonalFace([index + 1 for index in face])
            for face in faces[stylename]
        ]
        tessellation = self.createIfcPolygonalFaceSet(
            pointlist, False, indexedfaces, None
        )
        tessellations.append(tessellation)
        style = api.style.add_style(self, name=stylename)
        fac = (index % 5) / 5
        api.style.add_surface_style(
            self,
            style=style,
            ifc_class="IfcSurfaceStyleShading",
            attributes={
                "SurfaceColour": {
                    "Name": stylename,
                    "Red": fac,
                    "Green": 1.0 - fac,
                    "Blue": 0.0,
                },
                "Transparency": 0.8,
            },
        )
        api.style.assign_item_style(self, item=tessellation, style=style)
        index += 1
    return tessellations


def clip_solid(
    self: ifcopenshell.file,
    solid: ifcopenshell.entity_instance,
    start: List[float],
    end: List[float],
    element: Optional[ifcopenshell.entity_instance] = None,
) -> ifcopenshell.entity_instance:
    """Clip a wall using a half-space solid.

    Args:
        self: The IFC file.
        solid: The solid to be clipped.
        start: The start point of the clipping plane.
        end: The end point of the clipping plane.
        element: If provided, registers the clipping in the element's
            BBIM_Boolean pset so Bonsai preserves it on regeneration.

    Returns:
        An IfcBooleanClippingResult entity.
    """
    vector = subtract_3d(end, start)
    perp_plan = normalise_3d([0 - vector[1], vector[0], 0.0])
    normal = x_product_3d(vector, perp_plan)
    boundary_points = [
        add_2d(start[0:2], perp_plan[0:2]),
        add_2d(end[0:2], perp_plan[0:2]),
        subtract_2d(end[0:2], perp_plan[0:2]),
        subtract_2d(start[0:2], perp_plan[0:2]),
    ]
    return api.geometry.clip_solid_bounded(
        self,
        item=solid,
        location=start,
        normal=normal,
        boundary_points=boundary_points,
        element=element,
    )


def add_pset(
    self: ifcopenshell.file,
    product: ifcopenshell.entity_instance,
    name: str,
    properties: Dict[str, Any],
) -> None:
    """Helper method to add an Ifc PropertySet.

    Args:
        self: The IFC file.
        product: The product to add the property set to.
        name: The name of the property set.
        properties: A dictionary of property names and values.
    """
    pset = api.pset.add_pset(self, product=product, name=name)
    api.pset.edit_pset(
        self,
        pset=pset,
        properties=properties,
    )


def add_face_topology_epsets(
    self: ifcopenshell.file,
    entity: ifcopenshell.entity_instance,
    face: Optional[Any],
    back_cell: Optional[Any],
    front_cell: Optional[Any],
) -> None:
    """Add topology-related property sets to a face-based entity.

    Args:
        self: The IFC file.
        entity: The entity to add properties to.
        face: The topological face, which may have properties like index and style.
        back_cell: The cell behind the face.
        front_cell: The cell in front of the face.
    """
    if face:
        face_index = face.Get("index")
        if face_index is not None:
            add_pset(self, entity, "EPset_Topology", {"FaceIndex": str(face_index)})
        face_stylename = face.Get("stylename")
        if face_stylename is not None:
            add_pset(self, entity, "EPset_Topology", {"StyleName": str(face_stylename)})
    if front_cell:
        front_cell_index = front_cell.Get("index")
        if front_cell_index is not None:
            add_pset(
                self,
                entity,
                "EPset_Topology",
                {"FrontCellIndex": str(front_cell_index)},
            )
    if back_cell:
        back_cell_index = back_cell.Get("index")
        if back_cell_index is not None:
            add_pset(
                self,
                entity,
                "EPset_Topology",
                {"BackCellIndex": str(back_cell_index)},
            )


def add_cell_topology_epsets(
    self: ifcopenshell.file, entity: ifcopenshell.entity_instance, cell: Optional[Any]
) -> None:
    """Add topology-related property sets to a cell-based entity.

    Args:
        self: The IFC file.
        entity: The entity to add properties to.
        cell: The topological cell, which may have properties like index and usage.
    """
    if cell:
        cell_index = cell.Get("index")
        if cell_index is not None:
            add_pset(self, entity, "EPset_Topology", {"CellIndex": cell_index})
        cell_usage = cell.Get("usage")
        if cell_usage is not None:
            add_pset(self, entity, "EPset_Topology", {"Usage": cell_usage})


def assign_storey_byindex(
    self: ifcopenshell.file,
    entity: ifcopenshell.entity_instance,
    building: ifcopenshell.entity_instance,
    index: Union[int, str],
) -> ifcopenshell.entity_instance:
    """Assign object to a storey by index.

    Args:
        self: The IFC file.
        entity: The entity to assign to a storey.
        building: The building containing the storeys.
        index: The index or name of the storey to assign to.

    Returns:
        The storey that the entity was assigned to.
    """
    storeys = {}
    for storey in self.by_type("IfcBuildingStorey"):
        if get_parent_building(storey) == building:
            storeys[storey.Name] = storey
    if entity.is_a("IfcSpatialElement"):
        api.aggregate.assign_object(
            self,
            products=[entity],
            relating_object=storeys[str(index)],
        )
    else:
        api.spatial.assign_container(
            self,
            products=[entity],
            relating_structure=storeys[str(index)],
        )
    return storeys[str(index)]


def assign_space_byindex(
    self: ifcopenshell.file,
    entity: ifcopenshell.entity_instance,
    building: ifcopenshell.entity_instance,
    index: Union[int, str],
) -> None:
    """Assign object to a Space by index.

    Args:
        self: The IFC file.
        entity: The entity to assign to a space.
        building: The building containing the spaces.
        index: The index of the space to assign to, matching the CellIndex in EPset_Topology.
    """
    spaces = {}
    for space in self.by_type("IfcSpace"):
        if get_parent_building(space) == building:
            pset_topology = ifcopenshell.util.element.get_psets(space).get(
                "EPset_Topology"
            )
            if pset_topology:
                spaces[pset_topology["CellIndex"]] = space
    if str(index) not in spaces:
        return
    if entity.is_a("IfcSpatialElement"):
        api.aggregate.assign_object(
            self,
            products=[entity],
            relating_object=spaces[str(index)],
        )
    else:
        api.spatial.assign_container(
            self,
            products=[entity],
            relating_structure=spaces[str(index)],
        )


def assign_layer_style(
    self: ifcopenshell.file,
    item: ifcopenshell.entity_instance,
    type_product: ifcopenshell.entity_instance,
    outermost: int = 0,
) -> None:
    """Give a representation item the surface style of a layer of its Type.

    Viewers and the IfcOpenShell geometry kernel find no colour for an Element
    with several material layers, unless the item has a style of its own.

    Args:
        self: The IFC file.
        item: The solid that represents the Element.
        type_product: A Type with a Material Layer Set, otherwise nothing is done.
        outermost: Index of the layer that is seen.
    """
    layer_set = ifcopenshell.util.element.get_material(type_product)
    if layer_set is None or not layer_set.is_a("IfcMaterialLayerSet"):
        return
    assign_material_style(self, item, layer_set.MaterialLayers[outermost].Material)


def assign_material_style(
    self: ifcopenshell.file,
    item: ifcopenshell.entity_instance,
    material: Optional[ifcopenshell.entity_instance],
) -> None:
    """Give a representation item the surface style of a material, if it has one.

    Args:
        self: The IFC file.
        item: A solid.
        material: An IfcMaterial, nothing is done if this is None.
    """
    if material is None:
        return
    for definition in material.HasRepresentation:
        for representation in definition.Representations:
            for styled_item in representation.Items:
                if styled_item.is_a("IfcStyledItem") and styled_item.Styles:
                    self.createIfcStyledItem(item, styled_item.Styles, None)
                    return


def get_type_object(
    self: ifcopenshell.file,
    style_object: Any,
    ifc_type: str = "IfcBuildingElementProxyType",
    stylename: str = "default",
    name: str = "error",
) -> ifcopenshell.entity_instance:
    """Fetch a Type Object locally, or from an external IFC library.

    Args:
        self: The IFC file.
        style_object: The style manager object that provides library access.
        ifc_type: The IFC class type to create or retrieve.
        stylename: The name of the style collection to search in.
        name: The name of the type object to find or create.

    Returns:
        The existing or newly created type object entity.
    """
    # a Type inherited from an ancestor style belongs in the ancestor's library,
    # every style that inherits it then shares one Type
    (found_stylename, library_file, element) = style_object.get_from_library(
        stylename, ifc_type, name
    )
    # let's see if there is an existing Type Product defined in the relevant library
    library = get_library_by_name(self, found_stylename or stylename)
    for declares in library.Declares:
        for definition in declares.RelatedDefinitions:
            if definition.is_a(ifc_type) and definition.Name == name:
                return definition
    # otherwise, load from IFC library file
    if element:
        # Register library file to prevent garbage collection
        _register_library_file(self, library_file)
        # add to current project from library file
        definition = api.project.append_asset(
            self, library=library_file, element=element
        )
    else:
        definition = api.root.create_entity(
            self,
            ifc_class=ifc_type,
            name=name,
        )
    # add to internal library
    api.project.assign_declaration(
        self,
        definitions=[definition],
        relating_context=library,
    )
    return definition


def delete_ifc_product(
    self: ifcopenshell.file, product: Optional[ifcopenshell.entity_instance]
) -> None:
    """Recursively delete a product and its children.

    This function traverses the relationships of the product to find and delete
    all related objects, ensuring clean removal without orphaned references.

    Args:
        self: The IFC file.
        product: The product to delete, or None (in which case no action is taken).
    """
    if not product:
        return
    if getattr(product, "IsDecomposedBy", None):
        for child in product.IsDecomposedBy:
            for child_object in child.RelatedObjects:
                delete_ifc_product(self, child_object)
    if getattr(product, "IsGroupedBy", None):
        for child in product.IsGroupedBy:
            for child_object in child.RelatedObjects:
                delete_ifc_product(self, child_object)
    if getattr(product, "Nests", None):
        for child in product.Nests:
            for child_product in child.RelatedObjects:
                delete_ifc_product(self, child_product)
    if product.is_a("IfcStructuralAnalysisModel"):
        for load_group in product.LoadedBy or []:
            for rel in load_group.IsGroupedBy:
                for action in rel.RelatedObjects:
                    if action.is_a("IfcStructuralActivity"):
                        remove_structural_activity(self, action)
        for load_group in product.LoadedBy or []:
            api.root.remove_product(self, product=load_group)
    if product.is_a("IfcSpatialElement"):
        for child in product.ContainsElements:
            for child_product in child.RelatedElements:
                delete_ifc_product(self, child_product)
    if getattr(product, "FillsVoids", None):
        api.feature.remove_filling(self, element=product)
    if product.is_a("IfcOpeningElement"):
        if product.HasFillings:
            for rel in product.HasFillings:
                api.feature.remove_filling(self, element=rel.RelatedBuildingElement)
        else:
            if product.VoidsElements:
                api.feature.remove_filling(self, element=product)
    else:
        if getattr(product, "HasOpenings", None):
            for rel in product.HasOpenings:
                api.feature.remove_filling(self, element=rel.RelatedOpeningElement)
        for port in ifcopenshell.util.system.get_ports(product):
            api.root.remove_product(self, product=port)
    api.root.remove_product(self, product=product)


def remove_structural_activity(
    self: ifcopenshell.file, activity: ifcopenshell.entity_instance
) -> None:
    """Delete a Structural Action or Reaction, with the load it applies"""
    applied_load = activity.AppliedLoad
    for rel in activity.AssignedToStructuralItem or []:
        self.remove(rel)
    api.root.remove_product(self, product=activity)
    if applied_load is not None and not self.get_total_inverses(applied_load):
        self.remove(applied_load)


def purge_unused(self: ifcopenshell.file) -> None:
    """Delete unused entities from the IFC file.

    This function identifies and removes various types of unused entities
    that might remain in the model after other operations, such as property sets
    without references, placements without objects, etc.

    Args:
        self: The IFC file to clean up.
    """
    todo = True
    while todo:
        todo = False
        for pset in self.by_type("IfcPropertySet"):
            if (
                not pset.DefinesType
                and not pset.IsDefinedBy
                and not pset.DefinesOccurrence
            ):
                delete_ifc_product(self, pset)
                todo = True
        for rep in self.by_type("IfcMaterialDefinitionRepresentation"):
            if not rep.RepresentedMaterial:
                api.root.remove_product(self, product=rep)
                todo = True
        for ext in self.by_type("IfcExtendedProperties"):
            if not ext.Properties:
                api.root.remove_product(self, product=ext)
                todo = True
        for placement in self.by_type("IfcLocalPlacement"):
            if not placement.PlacesObject and not placement.ReferencedByPlacements:
                rel = placement.RelativePlacement
                self.remove(rel.Location)
                self.remove(rel.RefDirection)
                if getattr(rel, "Axis", None):
                    self.remove(rel.Axis)
                self.remove(rel)
                self.remove(placement)
                todo = True
        for entity in self.by_type("IfcConnectionGeometry"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcBoundaryCondition"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcPresentationItem"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcPresentationStyle"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcProfileDef"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcRepresentation"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcGeometricRepresentationItem"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True
        for entity in self.by_type("IfcMaterialDefinition"):
            if not self.get_inverse(entity):
                self.remove(entity)
                todo = True

        # these are clearing up invalid results of root.remove_product
        for rel in self.by_type("IfcRelConnectsStructuralMember"):
            if not rel.RelatingStructuralMember:
                self.remove(rel)
                todo = True
        for rel in self.by_type("IfcRelAssignsToProduct"):
            if not rel.RelatingProduct and not self.get_inverse(rel):
                self.remove(rel)
                todo = True
        for rel in self.by_type("IfcRelServicesBuildings"):
            if not rel.RelatingSystem:
                self.remove(rel)
                todo = True
        for rel in self.by_type("IfcRelAssignsToGroup"):
            if not rel.RelatingGroup:
                self.remove(rel)
                todo = True
        for rel in self.by_type("IfcRelDeclares"):
            if not rel.RelatedDefinitions and not self.get_inverse(rel):
                self.remove(rel)
                todo = True
