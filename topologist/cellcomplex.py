"""Overloads domain-specific methods onto topologic_core.CellComplex"""

import topologic_core
from topologic_core import CellComplex, CellUtility, Cluster, Graph
from .helpers import el
from . import traces
from . import hulls
from . import normals
from . import ugraph


def ByFacesDivided(faces, tolerance=0.0001):
    """A CellComplex, the same as ByFaces(), but a wall with a notch in the bottom of it
    is divided at the sides of the notch, so each part has one bottom edge"""
    cellcomplex = CellComplex.ByFaces(faces, tolerance)
    faces_ptr = []
    cellcomplex.Faces(None, faces_ptr)
    divided = []
    for face in faces_ptr:
        edges = face.NotchEdges() if face.IsVertical() else []
        if not edges:
            divided.append(face)
            continue
        parts = []
        face.Slice(Cluster.ByTopologies(edges)).Faces(None, parts)
        divided.extend(parts)
    if len(divided) == len(faces_ptr):
        return cellcomplex
    return CellComplex.ByFaces(divided, tolerance)


def IndexTopology(self):
    """Index all cells and faces starting at zero"""
    cells_ptr = []
    self.Cells(None, cells_ptr)
    index = 0
    for cell in cells_ptr:
        cell.Set("index", str(index))
        cell.Set("class", "Cell")
        index += 1

    faces_ptr = []
    self.Faces(None, faces_ptr)
    index = 0
    for face in faces_ptr:
        face.Set("index", str(index))
        face.Set("class", "Face")
        index += 1


def AllocateCells(self, widgets):
    """Set Cell types using a list of widgets, or default to 'living' ('void' when no Perimeter).
    A widget is any topology (typically a Vertex) with 'usage' tagged"""
    cells_ptr = []
    self.Cells(None, cells_ptr)
    for cell in cells_ptr:
        cell.Set("usage", "living")
        # a usable space has vertical faces on all sides
        if not cell.Perimeter(self).is_simple_cycle():
            cell.Set("usage", "void")
            continue
        for widget in widgets:
            if CellUtility.Contains(cell, widget, 0.001) == 0:
                usage = widget.Get("usage").lower()
                # circulation that is part of a stair shaft is a stair
                if usage == "circulation_stair":
                    usage = "stair"
                cell.Set("usage", usage)
                break

    # tag faces between inside and outside spaces that face inwards
    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        face.BadNormal(self)


def TagYards(self, is_enclosing, is_front, is_walled):
    """Find 'outside' Cells that are open to the sky. This is a yard or patio if it
    has a wall or a room on every side. Any other has columns or arches in the open
    sides, so it is a porch or gallery and they carry a roof. So is one beside a
    'sahn', but two 'outside' Cells side by side are one yard.

    Then tag the Faces between a gallery and a yard, see Face.IsOpen(). A
    carriageway, with a gate to the street, isn't a gallery and stays clear.

    'is_enclosing' is a function that is given a stylename, and says if this style
    draws a solid wall on the open side of an 'outside' Cell. 'is_front' says if this
    is a style for walls on the street. 'is_walled' says if it draws any wall there,
    solid or with arches, and not just columns, see Face.IsWalled()"""
    cells_ptr = []
    self.Cells(None, cells_ptr)
    for cell in cells_ptr:
        if not cell.IsOutside():
            continue
        yard = True
        gateway = False
        faces_ptr = []
        cell.Faces(None, faces_ptr)
        for face in faces_ptr:
            if not face.IsVertical():
                continue
            stylename = face.Get("stylename")
            if face.IsWorld(self):
                if not is_enclosing(stylename):
                    yard = False
                elif is_front(stylename):
                    gateway = True
            elif not is_enclosing(stylename) and any(
                other.Usage() == "sahn" and not other.IsSame(cell)
                for other in face.Cells_Cached(self)
            ):
                # a gallery beside a courtyard
                yard = False
        cell.Set("yard", yard)
        cell.Set("gateway", gateway)

    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        cells = face.Cells_Cached(self)
        arcade = (
            face.IsVertical()
            and len(cells) == 2
            and all(cell.IsOutside() for cell in cells)
            and cells[0].IsYard() != cells[1].IsYard()
            and not any(
                cell.Get("gateway") == "True" and not cell.IsYard() for cell in cells
            )
        )
        face.Set("arcade", arcade)
        face.Set("walled", is_walled(face.Get("stylename")))
        if arcade:
            # these can point either way, turn them to face the yard
            front_cell, back_cell = face.CellsOrdered(self)
            if (front_cell is not None and not front_cell.IsYard()) or (
                back_cell is not None and back_cell.IsYard()
            ):
                face.Set("badnormal", "" if face.Get("badnormal") else True)


def Adjacency(self):
    """Returns a Topologic adjacency Graph that has nodes for Cells, and nodes for Faces that connect them"""
    # a graph where each cell and face between them has a vertex
    return Graph.ByTopology(self, False, True, False, False, False, False, 0.0001)


def outside_corners(walls):
    """Pairs of 'external' walls, in order, that meet at an outside corner. They have to
    be the same height, and nothing else can be attached here"""
    starts, ends = {}, {}
    for wall in walls:
        starts.setdefault(wall["start_vertex"].CoorAsString(), []).append(wall)
        ends.setdefault(wall["end_vertex"].CoorAsString(), []).append(wall)
    result = []
    for node, before in ends.items():
        after = starts.get(node, [])
        if len(before) != 1 or len(after) != 1:
            continue
        a, b = before[0]["face"].Normal(), after[0]["face"].Normal()
        # walls go anti-clockwise around a building, so this turns left
        if a[0] * b[1] - a[1] * b[0] < 0.1:
            continue
        if abs(before[0]["face"].Height() - after[0]["face"].Height()) > 0.001:
            continue
        result.append((before[0], after[0]))
    return result


def ridges(self, faces_ptr):
    """Level ridges, as the Edge and the roof Faces either side"""
    edges = {}
    for face in faces_ptr:
        if face.IsVertical() or face.IsHorizontal():
            continue
        if not (face.IsWorld(self) and face.IsUpward()):
            continue
        edges_ptr = []
        face.Edges(None, edges_ptr)
        for edge in edges_ptr:
            if edge.IsHorizontal() and edge.Centroid().Z() > face.Centroid().Z():
                key = tuple(round(value, 3) for value in edge.Centroid().Coordinates())
                edges.setdefault(key, []).append((edge, face))
    for pair in edges.values():
        if len(pair) == 2:
            yield pair[0][0], pair[0][1], pair[1][1]


def slope_beside(face, start, end):
    """Which side of a line, 1.0 for the left or -1.0 for the right, a Face is on plan,
    and how much it goes up for each metre away from there. The line is one of its edges
    """
    length = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5
    left = [(start[1] - end[1]) / length, (end[0] - start[0]) / length]
    vertices_ptr = []
    face.VerticesPerimeter(vertices_ptr)
    outline = [vertex.Coordinates() for vertex in vertices_ptr]
    x, y = [(start[i] + end[i]) / 2 + 0.001 * left[i] for i in (0, 1)]
    is_left = False
    for a, b in zip(outline, outline[1:] + outline[:1]):
        if (a[1] > y) != (b[1] > y):
            if x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                is_left = not is_left
    side = 1.0 if is_left else -1.0
    normal = face.Normal()
    rise = -side * (normal[0] * left[0] + normal[1] * left[1]) / normal[2]
    return side, rise


def roof_edges(self, faces_ptr):
    """Edges of a roof that aren't eaves or a level ridge, as the label, start Vertex, end
    Vertex, roof Face and the wall below. A 'hip' or 'valley' goes up from the lowest
    end, a valley can be level. A 'verge' is a sloping edge over an outside wall and has
    the outside on the right, the same as the wall"""
    edges = {}
    for face in faces_ptr:
        if face.IsVertical() or face.IsHorizontal():
            continue
        if not (face.IsWorld(self) and face.IsUpward()):
            continue
        edges_ptr = []
        face.Edges(None, edges_ptr)
        for edge in edges_ptr:
            key = tuple(round(value, 3) for value in edge.Centroid().Coordinates())
            edges.setdefault(key, []).append((edge, face))

    def position(vertex):
        x, y, z = [round(value, 3) for value in vertex.Coordinates()]
        return z, x, y

    for pair in edges.values():
        edge, face = pair[0]
        ends = sorted([edge.StartVertex(), edge.EndVertex()], key=position)
        start, end = [vertex.Coordinates() for vertex in ends]
        side, rise = slope_beside(face, start, end)
        if len(pair) == 2:
            other_side, other_rise = slope_beside(pair[1][1], start, end)
            if side == other_side:
                continue
            if edge.IsHorizontal():
                # not where a roof gets steeper
                if min(rise, other_rise) > 0.001:
                    yield "valley", *ends, face, None
            elif rise + other_rise < -0.001:
                yield "hip", *ends, face, None
            elif rise + other_rise > 0.001:
                yield "valley", *ends, face, None
        elif not edge.IsHorizontal():
            wall = face.WallBelowEdge(edge, self)
            if wall is not None:
                if side < 0.0:
                    ends.reverse()
                yield "verge", *ends, face, wall


def GetTraces(self):
    """Returns 'traces', 'normals' and 'elevations' dictionaries.
    Traces are 2D ugraph paths that define walls, extrusions and rooms.
    Normals indicate horizontal mitre direction for corners.
    Elevations indicate a 'level' id for each height in the model."""
    mytraces = traces.Traces()
    mynormals = normals.Normals()
    elevations = {}
    external = []

    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        stylename = face.Get("stylename")
        front_cell, back_cell = face.CellsOrdered(self)
        if not stylename:
            stylename = "default"
        if face.IsVertical():
            elevation = face.Elevation()
            height = face.Height()

            axis = face.AxisOuter()
            # 'open' walls are mitred with whatever wall is around the corner
            if face.IsWorld(self):
                for label, edges_method in (
                    ("open-top", face.EdgesTop),
                    ("open-bottom", face.EdgesBottom),
                ):
                    edges_ptr = []
                    edges_method(edges_ptr)
                    for edge in edges_ptr:
                        for vertex in (edge.StartVertex(), edge.EndVertex()):
                            if face.IsOpen(self) and not face.IsWalled():
                                mynormals.block(label, vertex)
                            else:
                                mynormals.add_vector(label, vertex, face.Normal())

            # wall face may be triangular and not have a bottom edge
            if axis:
                if face.IsOpen(self):
                    mytraces.add_axis(
                        "open",
                        elevation,
                        height,
                        stylename,
                        start_vertex=axis[0],
                        end_vertex=axis[1],
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )

                elif face.IsExternal(self):
                    mytraces.add_axis(
                        "external",
                        elevation,
                        height,
                        stylename,
                        start_vertex=axis[0],
                        end_vertex=axis[1],
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
                    external.append(
                        {
                            "start_vertex": axis[0],
                            "end_vertex": axis[1],
                            "face": face,
                            "front_cell": front_cell,
                            "back_cell": back_cell,
                        }
                    )
                    # build normal map
                    normal = face.Normal()
                    edges_ptr = []
                    face.EdgesTop(edges_ptr)
                    for edge in edges_ptr:
                        axis = [edge.EndVertex(), edge.StartVertex()]
                        if face.Get("badnormal"):
                            axis.reverse()
                        mynormals.add_vector("top", axis[0], normal)
                        mynormals.add_vector("top", axis[1], normal)
                    edges_ptr = []
                    face.EdgesBottom(edges_ptr)
                    for edge in edges_ptr:
                        axis = [edge.StartVertex(), edge.EndVertex()]
                        if face.Get("badnormal"):
                            axis.reverse()
                        mynormals.add_vector("bottom", axis[0], normal)
                        mynormals.add_vector("bottom", axis[1], normal)

                elif face.IsInternal(self):
                    mytraces.add_axis_simple(
                        "internal",
                        elevation,
                        height,
                        stylename,
                        start_vertex=axis[0],
                        end_vertex=axis[1],
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )

                # a wall over a gap between two 'outside' Cells, such as the way from a
                # carriageway to a yard, stands on a beam. This faces the same way
                for above in face.WallsAbove(self) if face.IsClear(self) else []:
                    axis_above = above.AxisOuter()
                    mytraces.add_axis(
                        "covered",
                        elevation,
                        height,
                        above.Get("stylename") or "default",
                        start_vertex=axis_above[0],
                        end_vertex=axis_above[1],
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )

                # collect foundation strips, a wall facing an 'outside' Cell isn't on
                # the perimeter of the mesh so it needs one the same as an internal wall
                if face.IsInternal(self) or (
                    (face.IsExternal(self) or face.IsOpen(self))
                    and not face.IsWorld(self)
                ):
                    if not face.FacesBelow(self):
                        axis = face.AxisOuter()
                        label = "internal-beam"
                        if not face.CellsBelow(self):
                            label = "internal-footing"
                        mytraces.add_axis_simple(
                            label,
                            elevation,
                            0.0,
                            stylename,
                            start_vertex=axis[0],
                            end_vertex=axis[1],
                            face=face,
                            front_cell=front_cell,
                            back_cell=back_cell,
                        )
                elevations[elevation] = 0

                # the top of a wall or arcade facing a yard has a parapet or eaves too
                if face.IsWorld(self) or face.IsExternal(self) or face.IsOpen(self):
                    for condition in face.TopLevelConditions(self):
                        edge = condition[0]
                        axis = [edge.EndVertex(), edge.StartVertex()]
                        if face.Get("badnormal"):
                            axis.reverse()
                        label = condition[1]
                        mytraces.add_axis(
                            label,
                            el(elevation + height),
                            0.0,
                            stylename,
                            start_vertex=axis[0],
                            end_vertex=axis[1],
                            face=face,
                            front_cell=front_cell,
                            back_cell=back_cell,
                        )
                        elevations[el(elevation + height)] = 0

                if face.IsWorld(self):
                    for condition in face.BottomLevelConditions(self):
                        edge = condition[0]
                        axis = [edge.StartVertex(), edge.EndVertex()]
                        if face.Get("badnormal"):
                            axis.reverse()
                        label = condition[1]
                        mytraces.add_axis(
                            label,
                            elevation,
                            0.0,
                            stylename,
                            start_vertex=axis[0],
                            end_vertex=axis[1],
                            face=face,
                            front_cell=front_cell,
                            back_cell=back_cell,
                        )

    for edge, face, _ in ridges(self, faces_ptr):
        # the same direction for each part of a ridge, whichever way the roof faces
        axis = sorted(
            [edge.StartVertex(), edge.EndVertex()],
            key=lambda vertex: [round(value, 3) for value in vertex.Coordinates()],
        )
        front_cell, back_cell = face.CellsOrdered(self)
        mytraces.add_axis(
            "ridge",
            el(axis[0].Z()),
            0.0,
            face.Get("stylename") or "default",
            start_vertex=axis[0],
            end_vertex=axis[1],
            face=face,
            front_cell=front_cell,
            back_cell=back_cell,
        )

    # the verges of a gable are one path if they are in the same style, so they can be
    # mitred at the top. The elevation and height don't describe a sloping edge, these
    # are the lowest point and zero
    verges = {}
    for label, start, end, face, wall in roof_edges(self, faces_ptr):
        front_cell, back_cell = face.CellsOrdered(self)
        data = {
            "start_vertex": start,
            "end_vertex": end,
            "face": face,
            "back_cell": back_cell,
            "front_cell": front_cell,
        }
        stylename = (wall or face).Get("stylename") or "default"
        if label == "verge":
            vector = [end.X() - start.X(), end.Y() - start.Y()]
            length = (vector[0] ** 2 + vector[1] ** 2) ** 0.5
            direction = [round(value / length, 2) + 0.0 for value in vector]
            graph = verges.setdefault((stylename, *direction), ugraph.multigraph())
            graph.add_edge({start.CoorAsString(): [end.CoorAsString(), data]})
            continue
        graph = ugraph.graph()
        graph.add_edge({start.CoorAsString(): [end.CoorAsString(), data]})
        mytraces.add_trace(label, el(start.Z()), 0.0, stylename, graph=graph)
    for key, edges in verges.items():
        for graph in edges.find_paths():
            elevation = min(
                data[vertex].Z()
                for _, data in graph.graph.values()
                for vertex in ("start_vertex", "end_vertex")
            )
            mytraces.add_trace("verge", el(elevation), 0.0, key[0], graph=graph)

    for before, after in outside_corners(external):
        face = before["face"]
        graph = ugraph.graph()
        for edge in before, after:
            graph.add_edge(
                {
                    edge["start_vertex"].CoorAsString(): [
                        edge["end_vertex"].CoorAsString(),
                        edge,
                    ]
                }
            )
        mytraces.add_trace(
            "corner",
            face.Elevation(),
            face.Height(),
            face.Get("stylename") or "default",
            graph=graph,
        )

    cells_ptr = []
    self.Cells(None, cells_ptr)
    for cell in cells_ptr:
        perimeter = cell.Perimeter(self)
        if perimeter.is_simple_cycle():
            elevation = cell.Elevation()
            height = cell.Height()
            faces_bottom = []
            cell.FacesBottom(faces_bottom)
            stylename = faces_bottom[0].Get("stylename")
            if not stylename:
                stylename = "default"

            usage = cell.Usage()
            mytraces.add_trace(usage, elevation, height, stylename, graph=perimeter)
            elevations[elevation] = 0

    mytraces.process()
    mynormals.process()
    level = 0
    keys = list(elevations.keys())
    keys.sort()
    for elevation in keys:
        elevations[elevation] = level
        level += 1
    return (mytraces.traces, mynormals.normals, elevations)


def GetHulls(self):
    """Returns a 'hulls' dictionary. Hulls are 3D ushell surfaces that define roofs, soffits etc.."""
    myhulls = hulls.Hulls()

    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        stylename = face.Get("stylename")
        if not stylename:
            stylename = "default"
        front_cell, back_cell = face.CellsOrdered(self)

        if face.IsVertical():
            if face.AxisOuter():
                # these hulls are duplicates of traces with the same names
                if face.IsOpen(self):
                    myhulls.add_face(
                        "open",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
                elif face.IsExternal(self):
                    myhulls.add_face(
                        "external",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
                elif face.IsInternal(self):
                    myhulls.add_face(
                        "internal",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
            else:
                # vertical face has no horizontal bottom edge, add to hull for wall panels
                if face.IsExternal(self):
                    myhulls.add_face(
                        "external-panel",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
                else:
                    myhulls.add_face(
                        "internal-panel",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
        elif face.IsHorizontal():
            cell_above = face.CellAbove(self)
            # nothing is drawn over a yard, or between the storeys of a tall one
            if face.IsYardTop(self):
                continue
            # collect flat roof areas
            if face.IsUpward() and face.IsWorld(self):
                myhulls.add_face(
                    "flat",
                    stylename,
                    face=face,
                    front_cell=front_cell,
                    back_cell=back_cell,
                )
            elif cell_above:
                if cell_above.Usage() == "void":
                    if face.IsExternal(self):
                        myhulls.add_face(
                            "soffit",
                            stylename,
                            face=face,
                            front_cell=front_cell,
                            back_cell=back_cell,
                        )
                    else:
                        myhulls.add_face(
                            "vault",
                            stylename,
                            face=face,
                            front_cell=front_cell,
                            back_cell=back_cell,
                        )
                elif cell_above.Usage() is not None:
                    # these hulls are duplicates of traces with the same names
                    myhulls.add_face(
                        cell_above.Usage(),
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
        else:
            # collect roof, soffit, and vaulted ceiling faces as hulls
            if face.IsExternal(self):
                if face.IsUpward():
                    myhulls.add_face(
                        "roof",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
                else:
                    myhulls.add_face(
                        "soffit",
                        stylename,
                        face=face,
                        front_cell=front_cell,
                        back_cell=back_cell,
                    )
            else:
                myhulls.add_face(
                    "vault",
                    stylename,
                    face=face,
                    front_cell=front_cell,
                    back_cell=back_cell,
                )

    myhulls.process()
    return myhulls.hulls


def FootPrint(self):
    """returns the outline(s) of the cellcomplex at the lowest level"""
    try:
        cell = self.ExternalBoundary()
    except RuntimeError:
        cells_ptr = []
        self.Cells(None, cells_ptr)
        cell = cells_ptr[0]
    return [
        path for perimeter in cell.Perimeters(self) for path in perimeter.find_paths()
    ]


setattr(topologic_core.CellComplex, "ByFacesDivided", staticmethod(ByFacesDivided))
setattr(topologic_core.CellComplex, "IndexTopology", IndexTopology)
setattr(topologic_core.CellComplex, "AllocateCells", AllocateCells)
setattr(topologic_core.CellComplex, "TagYards", TagYards)
setattr(topologic_core.CellComplex, "Adjacency", Adjacency)
setattr(topologic_core.CellComplex, "GetTraces", GetTraces)
setattr(topologic_core.CellComplex, "GetHulls", GetHulls)
setattr(topologic_core.CellComplex, "FootPrint", FootPrint)
