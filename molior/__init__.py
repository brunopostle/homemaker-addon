"""Molior builds 3D models from topologist 'traces' and 'hulls'

Which traces and hulls are used, and how they are used, are defined by files in
the 'share' folder and subfolders.  Access to these style
definitions is handled by the .style module.

Molior uses IfcOpenShell to generate IFC models of buildings, with
some extra helper methods defined in the .ifc module.  Different
building parts need to be constructed differently, so walls, floors,
extrusions etc. are each handled by dedicated modules.

Molior is largely derived from the Perl 'Molior' module, but has been
rewritten in python in order to interface with Topologic and
IfcOpenShell.

"""

import logging
import re
import numpy as np
import ifcopenshell.util
from topologic_core import CellComplex, Vertex, Edge, Face, Topology
from .chimney import Chimney
from .extrusion import Extrusion
from .finishes import Finishes
from .frame import Frame
from .floor import Floor
from .shell import Shell
from .slope import Slope
from .space import Space
from .stair import Stair, door_targets
from .wall import Wall, door_cell
from .quoin import Quoin
from .repeat import Repeat
from .restraint import hold_spinning_members, join_near_ends
from .grillage import Grillage

from .style import Style
from .geometry import (
    add_2d,
    scale_2d,
    subtract_3d,
    x_product_3d,
    dot_product_3d,
    normalise_3d,
    scale_3d,
    matrix_align,
    point_on_segment,
    distance_3d,
    distance_to_line_2d,
    line_crossing_2d,
    overlap_2d,
)
from .ifc import (
    init,
    get_site_by_name,
    get_building_by_name,
    get_structural_analysis_model_by_name,
    create_default_contexts,
    create_storeys,
    add_cell_topology_epsets,
    assign_space_byindex,
    assign_storey_byindex,
    connect_curve_member,
    get_context_by_name,
    get_parent_building,
    get_placement,
    create_tessellation_from_mesh,
    create_tessellations_from_mesh_split,
    remove_structural_activity,
)


def surface_member_axes(member):
    """The local x, y and z of a structural surface member, in its placement's axes

    They are those of the IfcPlane of its IfcFaceSurface (create_face_surface):
    z the normal, x its RefDirection made square to it.
    """
    position = member.Representation.Representations[0].Items[0].FaceSurface.Position
    z_axis = normalise_3d(position.Axis.DirectionRatios)
    x_axis = position.RefDirection.DirectionRatios
    x_axis = normalise_3d(
        subtract_3d(x_axis, scale_3d(z_axis, dot_product_3d(x_axis, z_axis)))
    )
    return x_axis, x_product_3d(z_axis, x_axis), z_axis


def in_axes(axes, vector):
    """A direction given in global axes, given in the axes of a member"""
    return [dot_product_3d(axis, vector) for axis in axes]


try:
    from topologist import ushell
    from topologist import ugraph
    from topologist.helpers import string_to_coor
except ImportError:
    from ..topologist import ushell
    from ..topologist import ugraph
    from ..topologist.helpers import string_to_coor

api = ifcopenshell.api

# a member that stops further than this from an edge isn't connected to it, metres
MAX_JOINT_GAP = 0.5


def stashed_stylename(item):
    """The style of Faces stored by stash_topology(), this is the name of the
    surface style, IfcOpenShell doesn't name the IfcStyledItem"""
    for styled_item in item.StyledByItem:
        for style in styled_item.Styles:
            if style.Name:
                return style.Name
        if styled_item.Name:
            return styled_item.Name
    return "default"


class Molior:
    """A Builder, has resources to build"""

    @classmethod
    def from_faces_and_widgets(
        cls,
        file=None,
        faces=[],
        widgets=[],
        name="My Building",
        share_dir="share",
        site=None,
    ):
        """Create a Molior object from lists of Topologic Faces and widgets."""
        """Faces can have a 'style' Dictionary attribute."""
        """Widgets are Topologic Vertices with a 'usage' Dictionary attribute."""
        if not faces:
            raise ValueError("No geometry provided")
        # Generate a Topologic CellComplex
        cellcomplex = CellComplex.ByFacesDivided(faces, 0.0001)

        result = []
        cellcomplex.Faces(None, result)
        if result:
            # Copy styles from Faces to the CellComplex
            cellcomplex.ApplyDictionary(faces)
            # Assign Cell usages from widgets
            cellcomplex.AllocateCells(widgets)
            return cls.from_cellcomplex(
                file=file,
                cellcomplex=cellcomplex,
                name=name,
                share_dir=share_dir,
                site=site,
            )

        # Faces that don't enclose rooms still make building elements, "lite mode"
        topology = Topology.ByFaces(faces, 0.0001)
        # Copy styles from Faces to the Topology
        topology.ApplyDictionary(faces)
        return cls.from_topology(
            file=file, topology=topology, name=name, share_dir=share_dir, site=site
        )

    @classmethod
    def from_cellcomplex(
        cls,
        file=None,
        cellcomplex=None,
        name="My Building",
        share_dir="share",
        site=None,
    ):
        """Create a Molior object from a tagged CellComplex"""
        """Faces in the CellComplex can have a 'style' Dictionary attribute."""
        """Cells in the CellComplex can have a 'usage' Dictionary attribute."""
        # Give every Cell and Face an index number
        cellcomplex.IndexTopology()
        # Find yards first, only a yard has no floor upstairs
        style = Style({"share_dir": share_dir})
        cellcomplex.TagYards(style.is_enclosing, style.is_front, style.is_walled)
        # Generate a circulation Graph
        circulation = cellcomplex.Adjacency()
        circulation.Circulation(cellcomplex)
        spt = circulation.ShortestPathTable()
        circulation.Separation(spt, cellcomplex)

        # Traces are 2D paths that define walls, extrusions and rooms
        # Hulls are 3D shells that define pitched roofs and soffits
        # Collect unique elevations and assign storey numbers
        traces, normals, elevations = cellcomplex.GetTraces()
        hulls = cellcomplex.GetHulls()

        return cls(
            file=file,
            circulation=circulation,
            shortest_path_table=spt,
            traces=traces,
            elevations=elevations,
            name=name,
            hulls=hulls,
            normals=normals,
            cellcomplex=cellcomplex,
            share_dir=share_dir,
            site=site,
        )

    @classmethod
    def from_topology(
        cls,
        file=None,
        topology=None,
        name="My Building",
        share_dir="share",
        site=None,
    ):
        """Create a Molior object from a tagged Topology, this is 'lite mode' for
        faces that don't make a CellComplex: there are building elements and
        connected structure, but no spaces or circulation as there are no Cells"""
        """Faces in the Topology can have a 'style' Dictionary attribute."""
        # Give every Cell and Face an index number
        topology.IndexTopology()
        traces, normals, elevations = topology.GetTraces()
        hulls = topology.GetHulls()

        return cls(
            file=file,
            traces=traces,
            elevations=elevations,
            name=name,
            hulls=hulls,
            normals=normals,
            topology=topology,
            share_dir=share_dir,
            site=site,
        )

    @classmethod
    def get_cellcomplex_from_ifc(cls, entity):
        """Retrieve a CellComplex definition stored by the stash_topology() method"""
        """Supply an IfcBuilding or any element or space within that building"""
        """A Topologic CellComplex or None will be returned"""
        building = get_parent_building(entity)
        if not building:
            return None

        faces_ptr = []
        widgets = []
        for representation in building.Representation.Representations:
            context = representation.ContextOfItems
            if (
                context.is_a("IfcGeometricRepresentationSubContext")
                and context.ContextIdentifier == "Reference"
                and context.ContextType == "Model"
                and context.TargetView == "SKETCH_VIEW"
            ):
                for item in representation.Items:
                    if item.is_a("IfcPolygonalFaceSet"):
                        stylename = stashed_stylename(item)
                        coordinates = item.Coordinates.CoordList
                        vertices = [Vertex.ByCoordinates(*v) for v in coordinates]
                        for face in item.Faces:
                            indices = face.CoordIndex
                            face_ptr = Face.ByVertices(
                                [vertices[v - 1] for v in indices]
                            )
                            face_ptr.Set(
                                "stylename",
                                stylename,
                            )
                            faces_ptr.append(face_ptr)

        for rel in building.ContainsElements:
            for element in rel.RelatedElements:
                if element.is_a("IfcAnnotation") and element.ObjectType == "USAGE":
                    matrix = get_placement(element.ObjectPlacement)
                    vertex = Vertex.ByCoordinates(
                        matrix[0][3], matrix[1][3], matrix[2][3]
                    )
                    vertex.Set(
                        "usage",
                        element.Name,
                    )
                    widgets.append(vertex)

        if not faces_ptr:
            return None

        cellcomplex = CellComplex.ByFacesDivided(faces_ptr, 0.0001)
        cellcomplex.ApplyDictionary(faces_ptr)
        cellcomplex.AllocateCells(widgets)
        cellcomplex.Set("name", building.Name)
        return cellcomplex

    def __init__(self, **args):
        self.file = None
        self.building = None
        self.structural_analysis_model = None
        self.traces = {}
        self.hulls = {}
        self.normals = {}
        self.elevations = {}
        self.name = "Homemaker Building"
        self.circulation = None
        self.shortest_path_table = None
        self.cellcomplex = None
        self.topology = None
        self.share_dir = "share"
        # latitude, longitude and elevation, see get_site_by_name()
        self.site = None
        self.warnings = []
        # Walls built by execute(), Shells on their Faces take their openings
        self.walls = []
        # the weight of everything that isn't a structural member
        self.finishes = Finishes()
        # where there are posts already, see Repeat.unique
        self.placed = {}
        # Structural Curve Members that aren't on a Face, see Frame
        self.frame_members = []
        # Structural Members of hips and valleys, rafters end anywhere along them
        self.sloping_members = []
        for arg in args:
            self.__dict__[arg] = args[arg]
        Molior.style = Style({"share_dir": self.share_dir})

    def init_building(self):
        """Create and relate Site, Building and Storey Spatial Element products, set as current building"""
        if self.file is None:
            self.file = init()
        else:
            create_default_contexts(self.file)
        self.project = self.file.by_type("IfcProject")[0]
        site = get_site_by_name(self.file, self.project, self.name, **(self.site or {}))
        self.building = get_building_by_name(self.file, site, self.name)
        self.structural_analysis_model = get_structural_analysis_model_by_name(
            self.file, self.building, self.name
        )
        create_storeys(self.file, self.building, self.elevations)

    def execute(self):
        """Iterate through 'traces' and 'hulls' and populate an ifc 'file' object"""
        self.init_building()
        self.warn_unknown_styles()
        # doors around stairs want to be where they leave room for the stair
        self.door_targets = {}
        if self.cellcomplex and self.circulation:
            self.door_targets = door_targets(
                self.cellcomplex, self.circulation, self.elevations, Molior.style
            )
        vertices_before = self.circulation_vertices()
        queued = []
        deferred = []
        for condition in self.traces:
            for elevation in self.traces[condition]:
                for height in self.traces[condition][elevation]:
                    for stylename in self.traces[condition][elevation][height]:
                        for chain in self.traces[condition][elevation][height][
                            stylename
                        ]:
                            self.build_trace(
                                stylename=stylename,
                                condition=condition,
                                elevation=elevation,
                                height=height,
                                chain=chain,
                                deferred=deferred,
                                queued=queued,
                            )
        # a door that didn't fit is no longer in the circulation Graph, so place
        # the doors of every wall before building any, there may be another way in
        walls = [part for part in queued if isinstance(part, Wall)]
        self.walls = walls
        components = []
        if self.circulation:
            components = self.circulation.Components()
        for wall in walls:
            wall.init_openings()
        self.refit_doors(walls, components)
        # a stone goes under a post, so the posts have to be there
        queued.sort(key=lambda part: bool(getattr(part, "under", None)))
        for part in queued:
            part.execute()
        # doors removed or moved change the circulation Graph
        if self.circulation_vertices() != vertices_before:
            self.shortest_path_table = self.circulation.ShortestPathTable()
            self.circulation.Separation(self.shortest_path_table, self.cellcomplex)
        self.warn_unreachable_cells()
        # stairs are fitted around doors, and spaces are assessed by how doors
        # connect them, so the doors have to exist first
        for part in deferred:
            if isinstance(part, Space):
                part.shortest_path_table = self.shortest_path_table
            part.execute()
        for condition in self.hulls:
            for stylename in self.hulls[condition]:
                for hull in self.hulls[condition][stylename]:
                    self.build_hull(
                        stylename=stylename,
                        condition=condition,
                        hull=hull,
                    )

        # use the topologic_core model to connect stuff
        if self.cellcomplex:
            self.connect_structure()
            self.connect_spaces()
            self.connect_assemblies()
            self.stash_topology()
            self.anchor_lowest_edges()
            self.hold_spinning_members()
        elif self.topology:
            self.connect_structure()
            self.anchor_lowest_edges()
            self.hold_spinning_members()

    def refit_doors(self, walls, components_before):
        """A room left with no way in, as its door didn't fit, can have a door in
        an interior wall that Circulation() left out for privacy, or as one
        door to circulation is enough. A room that
        never had a way in is left for warn_unreachable_cells() to report"""
        if not self.cellcomplex or not self.circulation:
            return
        before = {}
        for id_component, indexes in enumerate(components_before):
            for index in indexes:
                before[index] = id_component
        candidates = []
        for wall in walls:
            if "do_populate_interior_openings" not in wall.__dict__:
                continue
            face = wall.chain.graph[wall.chain.edges()[0][0]][1]["face"]
            if face.GraphVertex(self.circulation) is not None:
                continue
            cells = face.Cells_Cached(self.cellcomplex)
            if len(cells) != 2 or cells[0].Elevation() != cells[1].Elevation():
                continue
            candidates.append([wall, face, cells])
        adjacency = None
        while candidates:
            components = self.circulation.Components()
            if len(components) < 2:
                return
            component = {}
            for id_component, indexes in enumerate(components):
                for index in indexes:
                    component[index] = id_component
            # join the largest part first, preferably not through a bedroom
            joins = []
            for candidate in candidates:
                indexes = [cell.Get("index") for cell in candidate[2]]
                a, b = [component.get(index) for index in indexes]
                if a is None or b is None or a == b:
                    continue
                if before.get(indexes[0]) != before.get(indexes[1]):
                    continue
                other = candidate[2][[a, b].index(min(a, b))].Usage()
                private = other in ("bedroom", "toilet")
                joins.append([min(a, b), private, candidate])
            joins.sort(key=lambda join: join[0:2])
            for join in joins:
                wall, face, cells = join[2]
                candidates.remove(join[2])
                if wall.fit_interior_door():
                    if adjacency is None:
                        adjacency = self.cellcomplex.Adjacency()
                    vertex = face.GraphVertex(adjacency)
                    self.circulation.AddEdges(
                        [
                            Edge.ByStartVertexEndVertex(
                                vertex, cell.GraphVertex(self.circulation)
                            )
                            for cell in cells
                        ],
                        0.0001,
                    )
                    break
                wall.openings[0] = []
            else:
                return

    def warn_unknown_styles(self):
        """Report names that aren't a style, these are built in the default style"""
        stylenames = set()
        for condition in self.traces.values():
            for elevation in condition.values():
                for height in elevation.values():
                    stylenames.update(height)
        for condition in self.hulls.values():
            stylenames.update(condition)
        for stylename in sorted(stylenames - set(Molior.style.data)):
            self.warn(
                "Style '"
                + stylename
                + "' not found, using 'default' for these parts of building '"
                + self.name
                + "'"
            )

    def warn_unreachable_cells(self):
        """Report rooms that the circulation Graph doesn't connect to the rest of
        the building, there is no door or none fitted"""
        if not self.cellcomplex or not self.circulation:
            return
        components = self.circulation.Components()
        if len(components) < 2:
            return
        # with no single largest part, nowhere is 'the rest of the building'
        if len(components[0]) == len(components[1]):
            unreachable = components
        else:
            unreachable = components[1:]
        cells_ptr = []
        self.cellcomplex.Cells(None, cells_ptr)
        usages = {cell.Get("index"): cell.Usage() for cell in cells_ptr}
        for component in unreachable:
            names = [usages[index] + "/" + str(index) for index in component]
            self.warn(
                "No door connects "
                + ", ".join(names)
                + " to the rest of building '"
                + self.name
                + "'"
            )

    def warn(self, message):
        """Keep a message for the user, the build carries on"""
        logging.getLogger(__name__).warning(message)
        self.warnings.append(message)

    def circulation_vertices(self):
        """What Vertices remain in the circulation Graph, if there is one"""
        if not self.circulation:
            return set()
        vertices_ptr = []
        self.circulation.Vertices(vertices_ptr)
        return {(vertex.Get("class"), vertex.Get("index")) for vertex in vertices_ptr}

    def connect_structure(self):
        """Given Structural Member entities are tagged with Topologic indexes, connect them"""
        reference_context = get_context_by_name(
            self.file, context_identifier="Reference", target_view="GRAPH_VIEW"
        )

        # every item of the analysis model is in its SharedPlacement, as IFC
        # asks, with world coordinates in its topology
        structural_placement = self.structural_analysis_model.SharedPlacement
        if structural_placement is None or not np.allclose(
            get_placement(structural_placement), np.eye(4)
        ):
            structural_placement = self.file.createIfcLocalPlacement(
                None,
                self.file.createIfcAxis2Placement3D(
                    self.file.createIfcCartesianPoint([0.0, 0.0, 0.0]),
                    self.file.createIfcDirection([0.0, 0.0, 1.0]),
                    self.file.createIfcDirection([1.0, 0.0, 0.0]),
                ),
            )
            self.structural_analysis_model.SharedPlacement = structural_placement

        style = api.style.add_style(self.file, name="Structural Surface Member")
        api.style.add_surface_style(
            self.file,
            style=style,
            ifc_class="IfcSurfaceStyleShading",
            attributes={
                "SurfaceColour": {
                    "Name": None,
                    "Red": 0.5,
                    "Green": 0.5,
                    "Blue": 0.0,
                },
                "Transparency": 0.95,
            },
        )

        # lookup tables to connect members to face indices
        surface_lookup = {}
        curve_list = []
        for member in self.file.by_type("IfcStructuralSurfaceMember"):
            if get_parent_building(member) == self.building:
                member.ObjectPlacement = structural_placement
                pset_topology = ifcopenshell.util.element.get_psets(member).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    # a covering over a wall is in the same place as the wall, an
                    # analysis can only use one of them, keep the first
                    if pset_topology["FaceIndex"] in surface_lookup:
                        for rel in member.AssignedStructuralActivity:
                            remove_structural_activity(
                                self.file, rel.RelatedStructuralActivity
                            )
                        api.root.remove_product(self.file, product=member)
                        continue
                    surface_lookup[pset_topology["FaceIndex"]] = member
            self.file.createIfcStyledItem(
                member.Representation.Representations[0].Items[0],
                [style],
                "Structural Surface Member",
            )
        for member in self.file.by_type("IfcStructuralCurveMember"):
            if get_parent_building(member) == self.building:
                member.ObjectPlacement = structural_placement
                pset_topology = ifcopenshell.util.element.get_psets(member).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    curve_list.append([pset_topology["FaceIndex"], member])

        join_near_ends([member for _, member in curve_list] + self.frame_members)

        # iterate all the edges in the topologic_core model
        topology = self.cellcomplex or self.topology
        edges_ptr = []
        topology.Edges(None, edges_ptr)
        point_list = []
        point_lookup = {}
        # edges of each Face and what runs along them, see load_finishes()
        edge_lookup = {}

        def point_connection_at(coordinates, name):
            """Members meeting at a point share a Point Connection"""
            key = tuple(round(coordinate, 3) for coordinate in coordinates)
            point_connection = point_lookup.get(key)
            if point_connection is not None:
                if point_connection.Name != name:
                    point_connection.Name = "Column connection"
                return point_connection
            point_connection = api.root.create_entity(
                self.file,
                ifc_class="IfcStructuralPointConnection",
                name=name,
            )
            point_lookup[key] = point_connection
            point_connection.ObjectPlacement = structural_placement
            api.geometry.assign_representation(
                self.file,
                product=point_connection,
                representation=self.file.createIfcTopologyRepresentation(
                    reference_context,
                    reference_context.ContextIdentifier,
                    "Vertex",
                    [
                        self.file.createIfcVertexPoint(
                            self.file.createIfcCartesianPoint(coordinates)
                        ),
                    ],
                ),
            )
            api.structural.assign_structural_analysis_model(
                self.file,
                products=[point_connection],
                structural_analysis_model=self.structural_analysis_model,
            )
            return point_connection

        for edge in edges_ptr:
            v_start = edge.StartVertex()
            v_end = edge.EndVertex()
            start = v_start.Coordinates()
            end = v_end.Coordinates()

            # create an ifc curve connection for this topologic_core edge
            curve_connection = api.root.create_entity(
                self.file,
                ifc_class="IfcStructuralCurveConnection",
                name="My Connection",
            )
            curve_connection.ObjectPlacement = structural_placement
            api.structural.assign_structural_analysis_model(
                self.file,
                products=[curve_connection],
                structural_analysis_model=self.structural_analysis_model,
            )
            if abs(start[2] - end[2]) < 0.0001:
                curve_connection.Axis = self.file.createIfcDirection([0.0, 0.0, 1.0])
                curve_connection.Name = "Horizontal connection"
            elif abs(start[0] - end[0]) < 0.0001 and abs(start[1] - end[1]) < 0.0001:
                curve_connection.Axis = self.file.createIfcDirection([0.0, 1.0, 0.0])
                curve_connection.Name = "Vertical connection"
            else:
                vec_1 = subtract_3d(end, start)
                vec_2 = [vec_1[1], 0.0 - vec_1[0], 0.0]
                curve_connection.Axis = self.file.createIfcDirection(
                    x_product_3d(vec_1, vec_2)
                )
                curve_connection.Name = "Inclined connection"
            api.geometry.assign_representation(
                self.file,
                product=curve_connection,
                representation=self.file.createIfcTopologyRepresentation(
                    reference_context,
                    reference_context.ContextIdentifier,
                    "Edge",
                    [
                        self.file.createIfcEdge(
                            self.file.createIfcVertexPoint(
                                self.file.createIfcCartesianPoint(start)
                            ),
                            self.file.createIfcVertexPoint(
                                self.file.createIfcCartesianPoint(end)
                            ),
                        )
                    ],
                ),
            )

            # loop though all the faces connected to this edge
            surfaces_along = []
            curves_along = []
            faces_ptr = edge.Faces_Cached(topology)
            for face in faces_ptr:
                index = face.Get("index")
                # connect this surface member to this curve connection
                if index is not None and index in surface_lookup:
                    surface_member = surface_lookup[index]
                    surfaces_along.append(surface_member)
                    api.structural.add_structural_member_connection(
                        self.file,
                        relating_structural_member=surface_member,
                        related_structural_connection=curve_connection,
                    )
                # there is a curve member with this face index
                for item in curve_list:
                    curve_index = item[0]
                    curve_member = item[1]
                    if not curve_index == index:
                        continue
                    # if index in curve_list:
                    if curve_connection.Name == "Horizontal connection":
                        connection_elevation = start[2]
                        curve_edge = curve_member.Representation.Representations[
                            0
                        ].Items[0]
                        start_coors = curve_edge.EdgeStart.VertexGeometry.Coordinates
                        end_coors = curve_edge.EdgeEnd.VertexGeometry.Coordinates

                        at_start = abs(start_coors[2] - connection_elevation) < 0.001
                        at_end = abs(end_coors[2] - connection_elevation) < 0.001
                        # a horizontal member can run along this connection, or
                        # across it, as a joist bears on a wall
                        along = (
                            at_start
                            and at_end
                            and distance_to_line_2d(start_coors, start, end) < 0.01
                            and distance_to_line_2d(end_coors, start, end) < 0.01
                            # not another member further along the same line
                            and overlap_2d(start_coors, end_coors, start, end) > 0.01
                        )

                        # member is horizontal and coincides with this horizontal connection
                        if along:
                            curves_along.append(curve_member)
                            api.structural.add_structural_member_connection(
                                self.file,
                                relating_structural_member=curve_member,
                                related_structural_connection=curve_connection,
                            )
                            # footings can have XYZ fixity, do it
                            is_footing = False
                            for referenced_by in curve_member.ReferencedBy:
                                for related_object in referenced_by.RelatedObjects:
                                    if related_object.is_a("IfcFooting"):
                                        is_footing = True
                            if is_footing:
                                api.structural.add_structural_boundary_condition(
                                    self.file,
                                    name="foundation",
                                    connection=curve_connection,
                                )
                                api.structural.edit_structural_boundary_condition(
                                    self.file,
                                    condition=curve_connection.AppliedCondition,
                                    attributes={
                                        "TranslationalStiffnessByLengthX": {
                                            "type": "IfcBoolean",
                                            "value": True,
                                        },
                                        "TranslationalStiffnessByLengthY": {
                                            "type": "IfcBoolean",
                                            "value": True,
                                        },
                                        "TranslationalStiffnessByLengthZ": {
                                            "type": "IfcBoolean",
                                            "value": True,
                                        },
                                        "RotationalStiffnessByLengthX": {
                                            "type": "IfcBoolean",
                                            "value": False,
                                        },
                                        "RotationalStiffnessByLengthY": {
                                            "type": "IfcBoolean",
                                            "value": False,
                                        },
                                        "RotationalStiffnessByLengthZ": {
                                            "type": "IfcBoolean",
                                            "value": False,
                                        },
                                    },
                                )

                        # one end coincides with this horizontal connection
                        elif at_start or at_end:
                            # a horizontal member across the connection, it can stop
                            # short of it, as a joist hung from the face of a wall
                            if at_start and at_end:
                                crossing = line_crossing_2d(
                                    start_coors, end_coors, start, end
                                )
                                if crossing is None:
                                    continue
                                point_connection_name = "Beam connection"
                                point_coordinates = [*crossing, connection_elevation]
                                if not point_on_segment(
                                    point_coordinates, start_coors, end_coors
                                ) and MAX_JOINT_GAP < min(
                                    distance_3d(point_coordinates, coors)
                                    for coors in (start_coors, end_coors)
                                ):
                                    continue

                            # start point of non-horizontal curve member coincides with this horizontal connection
                            elif at_start:
                                point_connection_name = "Column base connection"
                                point_coordinates = start_coors

                            # end point of non-horizontal curve member coincides with this horizontal connection
                            else:
                                point_connection_name = "Column head connection"
                                point_coordinates = end_coors

                            # the eaves of a roof over several walls is several Edges, a
                            # rafter only stands on one of them
                            if not (at_start and at_end) and not point_on_segment(
                                point_coordinates, start, end, tolerance=0.01
                            ):
                                continue

                            point_connection = point_connection_at(
                                point_coordinates, point_connection_name
                            )
                            connect_curve_member(
                                self.file, curve_member, point_connection
                            )
                            point_list.append([point_connection, curve_connection])

            for face in faces_ptr:
                edge_lookup.setdefault(face.Get("index"), []).append(
                    [face, start, end, curve_connection, curves_along, surfaces_along]
                    + [[other.Get("index") for other in faces_ptr]]
                )

        # attach column point connections to beams/footings/slabs/walls
        for item in point_list:
            connection_point = item[0]
            connection_curve = item[1]
            vertex = connection_point.Representation.Representations[0].Items[0]
            for rel in connection_curve.ConnectsStructuralMembers:
                member = rel.RelatingStructuralMember
                # several members can be on the same Edge, end to end
                if member.is_a("IfcStructuralCurveMember"):
                    curve_edge = member.Representation.Representations[0].Items[0]
                    if not point_on_segment(
                        vertex.VertexGeometry.Coordinates,
                        curve_edge.EdgeStart.VertexGeometry.Coordinates,
                        curve_edge.EdgeEnd.VertexGeometry.Coordinates,
                        tolerance=0.01,
                    ):
                        continue
                api.structural.add_structural_member_connection(
                    self.file,
                    relating_structural_member=member,
                    related_structural_connection=connection_point,
                )

        # a pile or pad footing from a Repeat is a vertical member, pin its base
        for item in curve_list:
            member = item[1]
            if not any(
                related_object.is_a("IfcPile") or related_object.is_a("IfcFooting")
                for referenced_by in member.ReferencedBy
                for related_object in referenced_by.RelatedObjects
            ):
                continue
            curve_edge = member.Representation.Representations[0].Items[0]
            start_coors = curve_edge.EdgeStart.VertexGeometry.Coordinates
            end_coors = curve_edge.EdgeEnd.VertexGeometry.Coordinates
            if abs(start_coors[2] - end_coors[2]) < 0.001:
                continue
            base_coors = min(start_coors, end_coors, key=lambda coors: coors[2])
            point_connection = point_connection_at(base_coors, "Foundation connection")
            api.structural.add_structural_member_connection(
                self.file,
                relating_structural_member=member,
                related_structural_connection=point_connection,
            )
            if point_connection.AppliedCondition:
                continue
            api.structural.add_structural_boundary_condition(
                self.file,
                name="foundation",
                connection=point_connection,
            )
            api.structural.edit_structural_boundary_condition(
                self.file,
                condition=point_connection.AppliedCondition,
                attributes={
                    "TranslationalStiffnessX": {"type": "IfcBoolean", "value": True},
                    "TranslationalStiffnessY": {"type": "IfcBoolean", "value": True},
                    "TranslationalStiffnessZ": {"type": "IfcBoolean", "value": True},
                    "RotationalStiffnessX": {"type": "IfcBoolean", "value": False},
                    "RotationalStiffnessY": {"type": "IfcBoolean", "value": False},
                    "RotationalStiffnessZ": {"type": "IfcBoolean", "value": False},
                },
            )

        # join the ends of horizontal members, and of all those in a Frame, to the
        # members they touch
        frame_ids = {member.id() for member in self.frame_members}
        member_ends = []
        for item in curve_list + [[None, member] for member in self.frame_members]:
            curve_edge = item[1].Representation.Representations[0].Items[0]
            member_ends.append(
                [
                    item[1],
                    curve_edge.EdgeStart.VertexGeometry.Coordinates,
                    curve_edge.EdgeEnd.VertexGeometry.Coordinates,
                ]
            )
        self.connect_sloping_members(member_ends, point_connection_at)
        for member, start_coors, end_coors in member_ends:
            if (
                abs(start_coors[2] - end_coors[2]) > 0.001
                and member.id() not in frame_ids
            ):
                continue
            for coors in (start_coors, end_coors):
                touching = [
                    item[0]
                    for item in member_ends
                    if item[0] != member and point_on_segment(coors, item[1], item[2])
                ]
                if touching:
                    point_connection = point_connection_at(coors, "Beam connection")
                    for touching_member in [member, *touching]:
                        api.structural.add_structural_member_connection(
                            self.file,
                            relating_structural_member=touching_member,
                            related_structural_connection=point_connection,
                        )

        self.load_finishes(surface_lookup, edge_lookup)

        # delete unused curve connections, without Cells a free edge is kept as it
        # is somewhere that the user can add a support
        needed = 2 if self.cellcomplex else 1
        for curve_connection in self.file.by_type("IfcStructuralCurveConnection"):
            if (
                len(curve_connection.ConnectsStructuralMembers) < needed
                and not curve_connection.AssignedStructuralActivity
            ):
                for relation in curve_connection.ConnectsStructuralMembers:
                    api.structural.remove_structural_connection_condition(
                        self.file,
                        relation=relation,
                    )
                api.root.remove_product(self.file, product=curve_connection)

        self.release_masonry()

    def connect_sloping_members(self, member_ends, point_connection_at):
        """Join hip and valley rafters to what they touch at each end, and to the rafters
        and purlins that end anywhere along them"""
        sloping_ids = {member.id() for member in self.sloping_members}
        sloping = [item for item in member_ends if item[0].id() in sloping_ids]
        others = [item for item in member_ends if item[0].id() not in sloping_ids]
        joints = []
        for member, start_coors, end_coors in sloping + others:
            is_sloping = member.id() in sloping_ids
            edge = member.Representation.Representations[0].Items[0]
            for coors, vertex in (
                (start_coors, edge.EdgeStart),
                (end_coors, edge.EdgeEnd),
            ):
                touching = [
                    item[0]
                    for item in (member_ends if is_sloping else sloping)
                    if item[0] != member and point_on_segment(coors, item[1], item[2])
                ]
                if not touching:
                    continue
                # the same place as any other joint here, see join_near_ends()
                for joint in joints:
                    if distance_3d(joint, coors) < 0.001:
                        if not is_sloping:
                            vertex.VertexGeometry.Coordinates = joint
                        coors = joint
                        break
                else:
                    joints.append(coors)
                point_connection = point_connection_at(coors, "Rafter connection")
                for touching_member in [member, *touching]:
                    connect_curve_member(self.file, touching_member, point_connection)

    def load_finishes(self, surface_lookup, edge_lookup):
        """Put the weight of what isn't structure on the structural members"""
        edges = {}
        grounded = set()
        for index, items in edge_lookup.items():
            face = items[0][0]
            lowest = None
            if face.IsVertical():
                lowest = min(min(item[1][2], item[2][2]) for item in items)
            elif (
                self.cellcomplex
                and face.IsHorizontal()
                and not face.CellBelow(self.cellcomplex)
            ):
                grounded.add(index)
            for item in items:
                start, end, curve_connection, curves, surfaces, others = item[1:]
                # a wall stands on its bottom edge, anything else is held all round
                is_bearing = lowest is None or max(start[2], end[2]) - lowest < 0.001
                # without a beam it is on the edge of a slab, or on a wall. The joint
                # takes the load to it
                carriers = curves or ([curve_connection] if surfaces else [])
                edges.setdefault(index, []).append(
                    [distance_3d(start, end), is_bearing, carriers, others]
                )
        unsupported = self.finishes.assign(
            self.file,
            self.structural_analysis_model,
            surface_lookup,
            edges,
            lambda index: index in grounded,
        )
        if unsupported:
            logging.getLogger(__name__).info(
                "Nothing in the structural model carries %.1f kN of finishes on Faces %s",
                sum(unsupported.values()),
                ", ".join(str(index) for index in unsupported),
            )

    def hold_spinning_members(self):
        """Joists between walls need something to stop them turning over"""
        curve_members, surface_members = [
            [
                member
                for member in self.file.by_type(ifc_class)
                if get_parent_building(member) == self.building
            ]
            for ifc_class in ("IfcStructuralCurveMember", "IfcStructuralSurfaceMember")
        ]
        hold_spinning_members(self.file, curve_members, surface_members)

    def anchor_lowest_edges(self):
        """A model with no footings has nothing to say where the ground is, assume
        the lowest edges are fixed to it. These are starting points, supports can
        be edited later: the Anchor condition can be removed from a connection, or
        assigned to any other connection on an edge of the mesh"""
        connections = []
        for rel_group in self.structural_analysis_model.IsGroupedBy:
            for connection in rel_group.RelatedObjects:
                if not connection.is_a("IfcStructuralConnection"):
                    continue
                if connection.AppliedCondition:
                    return
                if not connection.is_a("IfcStructuralCurveConnection"):
                    continue
                edge = connection.Representation.Representations[0].Items[0]
                connections.append(
                    [
                        connection,
                        edge.EdgeStart.VertexGeometry.Coordinates[2],
                        edge.EdgeEnd.VertexGeometry.Coordinates[2],
                    ]
                )
        if not connections:
            return
        lowest = min(min(item[1], item[2]) for item in connections)
        level = [
            item[0] for item in connections if max(item[1], item[2]) - lowest < 0.001
        ]
        # a mesh can stand on a corner, anything from this corner will have to do
        if not level:
            level = [
                item[0]
                for item in connections
                if min(item[1], item[2]) - lowest < 0.001
            ]
        for connection in level:
            api.structural.add_structural_boundary_condition(
                self.file,
                name="Anchor",
                connection=connection,
            )
            api.structural.edit_structural_boundary_condition(
                self.file,
                condition=connection.AppliedCondition,
                attributes={
                    name: {"type": "IfcBoolean", "value": True}
                    for name in (
                        "TranslationalStiffnessByLengthX",
                        "TranslationalStiffnessByLengthY",
                        "TranslationalStiffnessByLengthZ",
                        "RotationalStiffnessByLengthX",
                        "RotationalStiffnessByLengthY",
                        "RotationalStiffnessByLengthZ",
                    )
                },
            )

    def release_masonry(self):
        """Masonry carries no moment into what it bears on or supports, so hinge it"""
        hinge = self.file.createIfcBoundaryEdgeCondition(
            "Masonry hinge",
            *[self.file.createIfcBoolean(True)] * 3,
            self.file.createIfcBoolean(False),
            *[self.file.createIfcBoolean(True)] * 2,
        )
        origin = self.file.createIfcCartesianPoint([0.0, 0.0, 0.0])
        for rel_group in self.structural_analysis_model.IsGroupedBy:
            for connection in rel_group.RelatedObjects:
                if (
                    not connection.is_a("IfcStructuralCurveConnection")
                    or connection.Name == "Vertical connection"
                ):
                    continue
                rels = connection.ConnectsStructuralMembers
                masonry = [
                    rel
                    for rel in rels
                    if rel.RelatingStructuralMember.is_a("IfcStructuralSurfaceMember")
                    and "masonry"
                    in ifcopenshell.util.element.get_material(
                        rel.RelatingStructuralMember
                    ).Name.lower()
                ]
                # a joint within the masonry isn't a hinge
                if len(masonry) == len(rels):
                    continue
                edge = connection.Representation.Representations[0].Items[0]
                # the released rotation, X, is about the line of the joint
                line = subtract_3d(
                    edge.EdgeEnd.VertexGeometry.Coordinates,
                    edge.EdgeStart.VertexGeometry.Coordinates,
                )
                for rel in masonry:
                    # IFC puts ConditionCoordinateSystem relative to the local
                    # coordinate system of the RelatingStructuralMember: the
                    # axes of the plane of the wall's face, not global axes
                    member_axes = surface_member_axes(rel.RelatingStructuralMember)
                    rel.AppliedCondition = hinge
                    rel.ConditionCoordinateSystem = self.file.createIfcAxis2Placement3D(
                        origin,
                        self.file.createIfcDirection(
                            in_axes(member_axes, connection.Axis.DirectionRatios)
                        ),
                        self.file.createIfcDirection(in_axes(member_axes, line)),
                    )

    def connect_spaces(self):
        """Given objects and boundaries are tagged with Topologic indexes, assign them to correct spaces"""
        body_context = get_context_by_name(self.file, context_identifier="Body")

        space_lookup = {}
        for space in self.file.by_type("IfcSpace"):
            if get_parent_building(space) == self.building:
                pset_topology = ifcopenshell.util.element.get_psets(space).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    space_lookup[pset_topology["CellIndex"]] = space

        # create Space elements for Cells that don't already have one
        cells_ptr = []
        self.cellcomplex.Cells(None, cells_ptr)
        for cell in cells_ptr:
            topology_index = cell.Get("index")
            if topology_index is not None and topology_index in space_lookup:
                continue
            else:
                element = api.root.create_entity(
                    self.file,
                    ifc_class="IfcSpace",
                    name="void-space/" + str(topology_index),
                )
                if topology_index is not None:
                    space_lookup[topology_index] = element
                    add_cell_topology_epsets(self.file, element, cell)
                elevation = cell.Elevation()
                level = 0
                if elevation in self.elevations:
                    level = self.elevations[elevation]
                storey = assign_storey_byindex(self.file, element, self.building, level)
                vertices, faces = cell.Mesh()
                # not sure why this is necessary
                vertices_shifted = [
                    [v[0], v[1], v[2] - storey.Elevation] for v in vertices
                ]
                shape = self.file.createIfcShapeRepresentation(
                    body_context,
                    body_context.ContextIdentifier,
                    "Tessellation",
                    [create_tessellation_from_mesh(self.file, vertices_shifted, faces)],
                )
                style = api.style.add_style(self.file, name="Void Space")
                api.style.add_surface_style(
                    self.file,
                    style=style,
                    ifc_class="IfcSurfaceStyleShading",
                    attributes={
                        "SurfaceColour": {
                            "Name": None,
                            "Red": 0.5,
                            "Green": 0.5,
                            "Blue": 0.5,
                        },
                        "Transparency": 0.5,
                    },
                )
                api.style.assign_representation_styles(
                    self.file,
                    shape_representation=shape,
                    styles=[style],
                )
                api.geometry.assign_representation(
                    self.file,
                    product=element,
                    representation=shape,
                )
                api.geometry.edit_object_placement(
                    self.file,
                    product=element,
                    matrix=matrix_align([0.0, 0.0, storey.Elevation], [1.0, 0.0, 0.0]),
                )

        # attach spaces to space boundaries
        for boundary in self.file.by_type("IfcRelSpaceBoundary2ndLevel"):
            element = boundary.RelatedBuildingElement
            if element.is_a("IfcOpeningElement"):
                # an arch isn't in the building itself, the wall is
                element = element.VoidsElements[0].RelatingBuildingElement
            if get_parent_building(element) == self.building:
                if boundary.Description:
                    items = boundary.Description.split()
                    if len(items) == 2 and items[0] == "CellIndex":
                        if items[1] in space_lookup:
                            boundary.RelatingSpace = space_lookup[items[1]]
                            # there ought to be a better way..
                            storey_elevation = boundary.RelatingSpace.Decomposes[
                                0
                            ].RelatingObject.Elevation
                            coor = (
                                boundary.ConnectionGeometry.SurfaceOnRelatingElement.BasisSurface.Position.Location.Coordinates
                            )
                            boundary.ConnectionGeometry.SurfaceOnRelatingElement.BasisSurface.Position.Location.Coordinates = (
                                coor[0],
                                coor[1],
                                coor[2] - storey_elevation,
                            )
                for (
                    element_boundary
                ) in boundary.RelatedBuildingElement.ProvidesBoundaries:
                    if (
                        element_boundary.Name
                        and element_boundary.Name == boundary.Name
                        and element_boundary != boundary
                    ):
                        boundary.CorrespondingBoundary = element_boundary

        # .floor attaches elements directly to Storey, re-attach to relevant Space
        for element in self.file.by_type("IfcBuildingElement"):
            if get_parent_building(element) == self.building:
                pset_topology = ifcopenshell.util.element.get_psets(element).get(
                    "EPset_Topology"
                )
                if pset_topology and "CellIndex" in pset_topology:
                    assign_space_byindex(
                        self.file, element, self.building, pset_topology["CellIndex"]
                    )

        # attach Window elements to relevant Space
        for element in self.file.by_type("IfcWindow"):
            if get_parent_building(element) == self.building:
                pset_topology = ifcopenshell.util.element.get_psets(element).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    assign_space_byindex(
                        self.file,
                        element,
                        self.building,
                        pset_topology["BackCellIndex"],
                    )

        cell_lookup = {}
        cells_ptr = []
        self.cellcomplex.Cells(None, cells_ptr)
        for cell in cells_ptr:
            cell_lookup[cell.Get("index")] = cell

        # attach Door elements to Space
        for element in self.file.by_type("IfcDoor"):
            if get_parent_building(element) == self.building:
                pset_topology = ifcopenshell.util.element.get_psets(element).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    # the Space the door opens into
                    cell = door_cell(
                        cell_lookup[pset_topology["BackCellIndex"]],
                        cell_lookup.get(pset_topology.get("FrontCellIndex")),
                    )
                    assign_space_byindex(
                        self.file, element, self.building, cell.Get("index")
                    )

    def connect_assemblies(self):
        """Assign parents to entities tagged with Topologic indexes"""

        # Collect Wall aggregates (without representations)
        wall_aggregates = {}
        for element in self.file.by_type("IfcWall"):
            if not element.Representation:
                pset_topology = ifcopenshell.util.element.get_psets(element).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    if "FaceIndex" in pset_topology:
                        wall_aggregates[pset_topology["FaceIndex"]] = element

        # Attach Element Assemblies to Wall aggregates
        for element in self.file.by_type("IfcElementAssembly") + self.file.by_type(
            "IfcCovering"
        ):
            if get_parent_building(element) == self.building:
                pset_topology = ifcopenshell.util.element.get_psets(element).get(
                    "EPset_Topology"
                )
                if pset_topology:
                    if (
                        "FaceIndex" in pset_topology
                        and pset_topology["FaceIndex"] in wall_aggregates
                    ):
                        api.aggregate.assign_object(
                            self.file,
                            products=[element],
                            relating_object=wall_aggregates[pset_topology["FaceIndex"]],
                        )

    def stash_topology(self):
        """Represent a Topologic model as IFC geometry"""
        # Cellcomplex stashed as Tessellation representation items
        sketch_context = get_context_by_name(
            self.file,
            parent_context_identifier="Model",
            context_identifier="Reference",
            target_view="SKETCH_VIEW",
        )
        api.geometry.assign_representation(
            self.file,
            product=self.building,
            representation=self.file.createIfcShapeRepresentation(
                sketch_context,
                sketch_context.ContextIdentifier,
                "Tessellation",
                create_tessellations_from_mesh_split(
                    self.file, *self.cellcomplex.MeshSplit()
                ),
            ),
        )
        # A FootPrint representation will have visualisation priority
        footprint_context = get_context_by_name(
            self.file,
            parent_context_identifier="Model",
            context_identifier="FootPrint",
            target_view="PLAN_VIEW",
        )
        paths = self.cellcomplex.FootPrint()
        if paths:
            polycurves = []
            for path in paths:
                vertices = [string_to_coor(vertex) for vertex in path.graph]
                if path.is_simple_cycle():
                    vertices.append(vertices[0])
                point_list = self.file.createIfcCartesianPointList3D(vertices)
                polycurves.append(
                    self.file.createIfcIndexedPolyCurve(point_list, None, False)
                )
            api.geometry.assign_representation(
                self.file,
                product=self.building,
                representation=self.file.createIfcShapeRepresentation(
                    footprint_context,
                    footprint_context.ContextIdentifier,
                    "Curve3D",
                    polycurves,
                ),
            )

        # Create a Virtual Element with a Point Representation for each Cell
        cells = []
        self.cellcomplex.Cells(None, cells)
        for cell in cells:
            vertex = cell.InternalVertex()

            # stash the space usage as an annotation
            annotation = api.root.create_entity(
                self.file,
                ifc_class="IfcAnnotation",
                predefined_type="USAGE",
                name=cell.Get("usage"),
            )
            api.geometry.edit_object_placement(
                self.file,
                product=annotation,
                matrix=matrix_align(vertex.Coordinates(), [1.0, 0.0, 0.0]),
            )
            api.spatial.assign_container(
                self.file,
                products=[annotation],
                relating_structure=self.building,
            )

    def build_trace(
        self,
        stylename="default",
        condition="external",
        elevation=0.0,
        height=2.7,
        chain=ugraph.graph(),
        deferred=None,
        queued=None,
    ):
        """Generates IFC data for a single trace and adds to the current building.
        Spaces and Stairs are added to the 'deferred' list, if there is one, and not
        executed, everything else is added to the 'queued' list, if there is one"""
        results = []
        myconfig = Molior.style.get(stylename)
        level = 0
        # a ridge isn't at the level of any storey, it belongs to the one below
        below = [key for key in self.elevations if key <= elevation]
        if below:
            level = self.elevations[max(below)]
        for name in myconfig["traces"]:
            config = myconfig["traces"][name]
            if "condition" in config and config["condition"] == condition:
                closed = False
                if chain.is_simple_cycle():
                    closed = True
                path = []
                for node in chain.graph:
                    path.append(chain.graph[node][1]["start_vertex"].Coordinates()[0:2])
                if not closed:
                    last_node = list(chain.graph)[-1]
                    path.append(
                        chain.graph[last_node][1]["end_vertex"].Coordinates()[0:2]
                    )
                normal_set = "bottom"
                if re.search("^top-", condition):
                    normal_set = "top"
                vals = {
                    "closed": closed,
                    "path": path,
                    "cellcomplex": self.cellcomplex,
                    "chain": chain,
                    "circulation": self.circulation,
                    "shortest_path_table": self.shortest_path_table,
                    "file": self.file,
                    "building": self.building,
                    "structural_analysis_model": self.structural_analysis_model,
                    "name": name,
                    "elevation": elevation,
                    "height": height,
                    "normals": self.normals,
                    "normal_set": normal_set,
                    "style": stylename,
                    "level": level,
                    "style_openings": myconfig["openings"],
                    "style_families": myconfig["families"],
                    "style_object": Molior.style,
                    "door_targets": getattr(self, "door_targets", {}),
                    "trim_gaps": self.trim_gaps,
                    "finishes": self.finishes,
                    "placed": self.placed,
                    "sloping_members": self.sloping_members,
                }
                vals.update(config)
                modules = {
                    "Extrusion": Extrusion,
                    "Floor": Floor,
                    "Space": Space,
                    "Stair": Stair,
                    "Wall": Wall,
                    "Repeat": Repeat,
                    "Quoin": Quoin,
                    "Slope": Slope,
                }
                part = modules[config["class"]](vals)

                if deferred is not None and isinstance(part, (Space, Stair)):
                    deferred.append(part)
                elif queued is not None:
                    queued.append(part)
                else:
                    part.execute()
                # results are only used by test suite
                results.append(part)
        return results

    def trim_gaps(self, face, every=False):
        """Pairs of 2D points, either side of each door or arch in the Walls on a Face, or
        of 'every' opening"""
        index = face.Get("index")
        gaps = []
        for wall in self.walls:
            for id_segment, segment in enumerate(wall.chain.edges()):
                if wall.chain.graph[segment[0]][1]["face"].Get("index") != index:
                    continue
                for id_opening, opening in enumerate(wall.openings[id_segment]):
                    db = wall.get_family(opening["family"])
                    if not (every or wall.is_way_through(opening)):
                        continue
                    size = db["list"][opening["size"]]
                    # a door surround stands on the ground beside the door
                    beside = size.get("beside", 0.0)
                    direction = wall.direction_segment(id_segment)
                    left, right = wall.opening_coor(id_segment, id_opening)
                    gaps.append(
                        [
                            add_2d(left[0:2], scale_2d(-beside, direction)),
                            add_2d(right[0:2], scale_2d(beside, direction)),
                        ]
                    )
        return gaps

    def opening_holes(self, face, vertices, thickness):
        """Loops for the windows and doors of a Wall in a structural face on the
        same Face, as for sheathing hung on a Wall, see Wall.structural_holes()"""
        index = face.Get("index")
        for wall in self.walls:
            for id_segment, segment in enumerate(wall.chain.edges()):
                if not wall.openings[id_segment]:
                    continue
                if wall.chain.graph[segment[0]][1]["face"].Get("index") == index:
                    return wall.structural_holes(id_segment, vertices, thickness)
        return []

    def build_hull(self, stylename="default", condition="panel", hull=ushell.shell()):
        """Generates IFC data for a single hull and adds to the current building"""
        results = []
        myconfig = Molior.style.get(stylename)
        for name in myconfig["hulls"]:
            config = myconfig["hulls"][name]
            if "condition" in config and config["condition"] == condition:
                vals = {
                    "cellcomplex": self.cellcomplex,
                    "elevations": self.elevations,
                    "file": self.file,
                    "building": self.building,
                    "structural_analysis_model": self.structural_analysis_model,
                    "name": name,
                    "normals": {},
                    "normal_set": "bottom",
                    "style": stylename,
                    "hull": hull,
                    "style_families": myconfig["families"],
                    "style_object": Molior.style,
                    "opening_holes": self.opening_holes,
                    "trim_gaps": self.trim_gaps,
                    "finishes": self.finishes,
                    "placed": self.placed,
                    "frame_members": self.frame_members,
                }
                vals.update(config)
                modules = {
                    "Shell": Shell,
                    "Grillage": Grillage,
                    "Chimney": Chimney,
                    "Frame": Frame,
                }
                part = modules[config["class"]](vals)

                part.execute()
                # results are only used by test suite
                results.append(part)
        return results
