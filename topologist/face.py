"""Overloads domain-specific methods onto topologic_core.Face"""

from functools import lru_cache
import math
import topologic_core
from topologic_core import Vertex, Edge, Face, Cluster, FaceUtility, CellUtility
from .helpers import el
from . import ugraph


def ByVertices(vertices):
    """Create a Face from an ordered set of Vertices"""
    edges_ptr = []
    for i in range(len(vertices) - 1):
        v1 = vertices[i]
        v2 = vertices[i + 1]
        e1 = Edge.ByStartVertexEndVertex(v1, v2)
        edges_ptr.append(e1)
    # connect the last vertex to the first one
    v1 = vertices[len(vertices) - 1]
    v2 = vertices[0]
    e1 = Edge.ByStartVertexEndVertex(v1, v2)
    edges_ptr.append(e1)
    return Face.ByEdges(edges_ptr)


setattr(topologic_core.Face, "ByVertices", ByVertices)


def InternalVertex(self):
    """A Vertex inside this Face, found cheaply

    FaceUtility.InternalVertex() falls back on sampling the face at up to
    2047 x 2047 points, each tested with a boolean slice, when the centre of
    mass fails its IsInside() test. On a sliver a millimetre or so wide every
    sample fails, so it runs for hours, holding gigabytes, and then returns
    None. The middle of the largest triangle is inside any planar face."""
    vertex = self.CenterOfMass()
    if FaceUtility.IsInside(self, vertex, 0.0001):
        return vertex
    triangles = []
    FaceUtility.Triangulate(self, 0.01, triangles)
    if not triangles:
        return vertex
    return max(triangles, key=FaceUtility.Area).CenterOfMass()


setattr(topologic_core.Face, "InternalVertex", InternalVertex)


@lru_cache(maxsize=256)
def CellsOrdered(self, host_topology):
    """Front Cell and back Cell, can be [None, None]"""
    centroid = self.InternalVertex().Coordinates()
    normal = self.Normal()
    vertex_front = Vertex.ByCoordinates(
        centroid[0] + (normal[0] / 10),
        centroid[1] + (normal[1] / 10),
        centroid[2] + (normal[2] / 10),
    )
    vertex_back = Vertex.ByCoordinates(
        centroid[0] - (normal[0] / 10),
        centroid[1] - (normal[1] / 10),
        centroid[2] - (normal[2] / 10),
    )

    results = [None, None]
    if host_topology:
        cells_ptr = self.Cells_Cached(host_topology)
        for cell in cells_ptr:
            if CellUtility.Contains(cell, vertex_front, 0.001) == 0:
                results[0] = cell
            elif CellUtility.Contains(cell, vertex_back, 0.001) == 0:
                results[1] = cell
    return results


def VerticesPerimeter(self, vertices_ptr):
    """List of Vertices tracing the outer perimeter of this Face"""
    return self.ExternalBoundary().Vertices(None, vertices_ptr)


def BadNormal(self, cellcomplex):
    """Faces on outside of CellComplex are orientated correctly, but 'outside'
    Faces inside the CellComplex have random orientation. Tags with 'badnormal'
    if the Face doesn't face 'out'"""
    if not self.IsWorld(cellcomplex):
        cells = self.CellsOrdered(cellcomplex)
        if cells[0] is None or cells[1] is None:
            self.Set("badnormal", True)
            return True
        if cells[1].IsOutside() and not cells[0].IsOutside():
            self.Set("badnormal", True)
            return True
    return False


def IsVertical(self):
    """Is this Face vertical?"""
    normal_stl = FaceUtility.NormalAtParameters(self, 0.5, 0.5)
    if abs(normal_stl[2]) < 0.0001:
        return True
    return False


def IsHorizontal(self):
    """Is this Face horizontal?"""
    normal_stl = FaceUtility.NormalAtParameters(self, 0.5, 0.5)
    if abs(normal_stl[2]) > 0.9999:
        return True
    return False


def IsUpward(self):
    """Does the normal of this Face point up?"""
    normal = self.Normal()
    if normal[2] > 0.0:
        return True
    return False


def AxisOuter(self):
    """2D bottom edge of a vertical Face as a pair of Vertices. Anti-clockwise for external walls"""
    edges_ptr = []
    self.EdgesBottom(edges_ptr)
    if len(edges_ptr) > 0:
        unordered = ugraph.graph()
        for edge in edges_ptr:
            start_coor = edge.StartVertex().CoorAsString()
            end_coor = edge.EndVertex().CoorAsString()
            unordered.add_edge(
                {
                    start_coor: [
                        end_coor,
                        {
                            "start_vertex": edge.StartVertex(),
                            "end_vertex": edge.EndVertex(),
                        },
                    ]
                }
            )
        ordered = unordered.find_chains()[0]
        ordered_edges = ordered.edges()
        first_edge = ordered_edges[0][0]
        last_edge = ordered_edges[-1][0]
        if self.Get("badnormal"):
            return [
                ordered.graph[first_edge][1]["end_vertex"],
                ordered.graph[last_edge][1]["start_vertex"],
            ]
        else:
            return [
                ordered.graph[first_edge][1]["start_vertex"],
                ordered.graph[last_edge][1]["end_vertex"],
            ]


# FIXME doesn't appear to be in use
def AxisOuterTop(self):
    """2D top edge of a vertical Face as a pair of Vertices. Anti-clockwise for external walls"""
    edges_ptr = []
    self.EdgesTop(edges_ptr)
    if len(edges_ptr) > 0:
        unordered = ugraph.graph()
        for edge in edges_ptr:
            start_coor = edge.StartVertex().CoorAsString()
            end_coor = edge.EndVertex().CoorAsString()
            unordered.add_edge(
                {
                    start_coor: [
                        end_coor,
                        {
                            "start_vertex": edge.StartVertex(),
                            "end_vertex": edge.EndVertex(),
                        },
                    ]
                }
            )
        ordered = unordered.find_chains()[0]
        ordered_edges = ordered.edges()
        first_edge = ordered_edges[0][0]
        last_edge = ordered_edges[-1][0]
        if self.Get("badnormal"):
            return [
                ordered.graph[last_edge][1]["start_vertex"],
                ordered.graph[first_edge][1]["end_vertex"],
            ]
        else:
            return [
                ordered.graph[last_edge][1]["end_vertex"],
                ordered.graph[first_edge][1]["start_vertex"],
            ]


@lru_cache(maxsize=256)
def IsInternal(self, host_topology):
    """Is this Face between two inside Cells?"""
    cells_ptr = self.Cells_Cached(host_topology)
    if len(cells_ptr) == 2:
        for cell in cells_ptr:
            if cell.IsOutside():
                return False
        return True
    return False


@lru_cache(maxsize=256)
def IsExternal(self, host_topology):
    """Is this Face between an inside Cell and outside Cell (or world)?"""
    cells_ptr = self.Cells_Cached(host_topology)
    if len(cells_ptr) == 2:
        if cells_ptr[0].IsOutside() and not cells_ptr[1].IsOutside():
            return True
        if cells_ptr[1].IsOutside() and not cells_ptr[0].IsOutside():
            return True
    elif len(cells_ptr) == 1:
        if not cells_ptr[0].IsOutside():
            return True
    return False


@lru_cache(maxsize=256)
def IsWorld(self, host_topology):
    """Is this Face on the outside of the mesh? i.e. does it adjoin one Cell, or
    none as in a Topology without Cells?"""
    cells_ptr = self.Cells_Cached(host_topology)
    if len(cells_ptr) < 2:
        return True
    return False


def IsOpen(self, host_topology):
    """Is this Face on the outside of the mesh and adjoining an 'outside' Cell? or
    between a gallery and a yard, as found by CellComplex.TagYards()"""
    if self.Get("arcade") == "True":
        return True
    cells_ptr = self.Cells_Cached(host_topology)
    if len(cells_ptr) == 1:
        for cell in cells_ptr:
            if cell.IsOutside():
                return True
    return False


def IsWalled(self):
    """Would there be a wall here if this Face IsOpen()? rather than columns, as found
    by CellComplex.TagYards()"""
    return self.Get("walled") == "True"


def IsClear(self, host_topology):
    """Is there nothing here? as both sides are 'outside' and it isn't an arcade"""
    cells_ptr = self.Cells_Cached(host_topology)
    return (
        len(cells_ptr) == 2
        and all(cell.IsOutside() for cell in cells_ptr)
        and not self.IsOpen(host_topology)
    )


def WallsAbove(self, host_topology):
    """The vertical Faces standing on the top of this one, if anything is drawn there"""
    edges_ptr = []
    self.EdgesTop(edges_ptr)
    result = []
    for edge in edges_ptr:
        for face in edge.Faces_Cached(host_topology):
            if (
                face.IsVertical()
                and not face.IsSame(self)
                and not face.IsClear(host_topology)
                and face.AxisOuter()
            ):
                result.append(face)
    return result


# FIXME doesn't appear to be in use
def FaceAbove(self, host_topology):
    """Is there a vertical Face attached above to a horizontal top Edge? Returns None or a single Face"""
    edges_ptr = []
    self.EdgesTop(edges_ptr)
    for edge in edges_ptr:
        faces_ptr = edge.Faces_Cached(host_topology)
        for face in faces_ptr:
            if face.IsVertical() and not face.IsSame(self):
                return face
    return None


def FacesBelow(self, host_topology):
    """Returns a list of Faces attached below to a horizontal bottom Edge?"""
    edges_ptr = []
    self.EdgesBottom(edges_ptr)
    result = []
    for edge in edges_ptr:
        faces_below = edge.FacesBelow(host_topology)
        if faces_below:
            result.extend(faces_below)
    return result


def CellsBelow(self, host_topology):
    """Returns a list of Cells attached below to a horizontal bottom Edge?"""
    edges_ptr = []
    self.EdgesBottom(edges_ptr)
    result = []
    for edge in edges_ptr:
        cells_below = edge.CellsBelow(host_topology)
        if cells_below:
            result.extend(cells_below)
    return result


def CellAbove(self, host_topology):
    """Is this Face a floor for a Cell above? return it"""
    if not self.IsVertical():
        cells = self.Cells_Cached(host_topology)
        if len(cells) == 2:
            if cells[0].Centroid().Z() > cells[1].Centroid().Z():
                return cells[0]
            return cells[1]
        elif len(cells) == 1 and cells[0].Centroid().Z() > self.Centroid().Z():
            return cells[0]
    return None


def CellBelow(self, host_topology):
    """Is this Face a ceiling for a Cell below? return it"""
    if not self.IsVertical():
        cells = self.Cells_Cached(host_topology)
        if len(cells) == 2:
            if cells[0].Centroid().Z() < cells[1].Centroid().Z():
                return cells[0]
            return cells[1]
        elif len(cells) == 1 and cells[0].Centroid().Z() < self.Centroid().Z():
            return cells[0]
    return None


# FIXME doesn't appear to be in use
def HorizontalFacesSideways(self, host_topology):
    """Which horizontal faces are attached to the bottom Edges of this Face?"""
    edges_ptr = []
    self.EdgesBottom(edges_ptr)
    result_faces_ptr = []
    for edge in edges_ptr:
        faces_ptr = edge.Faces_Cached(host_topology)
        for face in faces_ptr:
            if face.IsHorizontal() and not face.IsSame(self):
                result_faces_ptr.append(face)
    return result_faces_ptr


def Normal(self):
    """A normal for this Face as a three element list, but flipped if this Face is tagged with 'badnormal'"""
    normal_stl = FaceUtility.NormalAtParameters(self, 0.5, 0.5)
    if self.Get("badnormal"):
        return [-normal_stl[0], -normal_stl[1], -normal_stl[2]]
    else:
        return [normal_stl[0], normal_stl[1], normal_stl[2]]


def Plane(self):
    """Return A, B, C, D plane parameters"""
    vertices = []
    self.Vertices(None, vertices)
    point = vertices[0].Coordinates()
    A, B, C = self.Normal()
    D = 0 - (A * point[0] + B * point[1] + C * point[2])
    return [A, B, C, D]


def IsCoplanar(self, face, k=0.01):
    """Check if face is coplanar"""
    plane = self.Plane()
    other = face.Plane()
    if (
        abs(plane[0] - other[0]) < k
        and abs(plane[1] - other[1]) < k
        and abs(plane[2] - other[2]) < k
        and abs(plane[3] - other[3]) < k
    ):
        return True
    if (
        abs(plane[0] + other[0]) < k
        and abs(plane[1] + other[1]) < k
        and abs(plane[2] + other[2]) < k
        and abs(plane[3] + other[3]) < k
    ):
        return True
    return False


def IsYardTop(self, host_topology):
    """Is there nothing here as this is the top of a yard? or part way up"""
    if not self.IsHorizontal():
        return False
    below = self.CellBelow(host_topology)
    if below is None or not below.IsYard():
        return False
    above = self.CellAbove(host_topology)
    return above is None or above.IsOutside()


def IsBelowEdge(self, edge):
    """Is this vertical Face below one of its Edges? The centre can be higher than an
    Edge that is part of the way up a gable"""
    middle = edge.Centroid()
    if edge.IsHorizontal():
        return self.Centroid().Z() <= middle.Z()
    direction = edge.NormalisedVector()
    vertices_ptr = []
    self.VerticesPerimeter(vertices_ptr)
    outline = [
        (
            (vertex.X() - middle.X()) * direction[0]
            + (vertex.Y() - middle.Y()) * direction[1],
            vertex.Z() - middle.Z(),
        )
        for vertex in vertices_ptr
    ]
    # count the sides under a point that is just below the Edge
    below = 0
    for a, b in zip(outline, outline[1:] + outline[:1]):
        if (a[0] > 0.0) != (b[0] > 0.0):
            if a[1] - a[0] * (b[1] - a[1]) / (b[0] - a[0]) < -0.001:
                below += 1
    return below % 2 == 1


def WallBelowEdge(self, edge, host_topology):
    """The outside wall, or open side, that this Edge of a roof can oversail. None at a
    ridge, hip or valley, or where the roof stops against a higher wall"""
    result = None
    for face in edge.Faces_Cached(host_topology):
        if face.IsSame(self) or face.IsYardTop(host_topology):
            continue
        outside = face.IsExternal(host_topology) or face.IsOpen(host_topology)
        if not face.IsVertical():
            if face.IsWorld(host_topology):
                return None
        elif outside and not face.IsBelowEdge(edge):
            return None
        elif outside:
            result = face
    return result


def FloorKind(self, host_topology):
    """What sort of floor is this? 'yard' if it is open to the sky, 'upper' if there is
    a room or something else below, or 'ground'"""
    above = self.CellAbove(host_topology)
    if above is not None and above.IsYard():
        return "yard"
    if self.CellBelow(host_topology) is not None:
        return "upper"
    return "ground"


def TopLevelConditions(self, host_topology):
    """Assuming this is a vertical external wall, how do the top edges continue?
    The open top of a yard isn't a Face as far as this is concerned"""
    result = []
    edges_ptr = []
    self.EdgesTop(edges_ptr)
    for edge in edges_ptr:
        faces_world = edge.FacesWorld(host_topology)
        faces_ptr = [face for face in faces_world if not face.IsYardTop(host_topology)]
        if not self.IsWorld(host_topology) and len(faces_ptr) == len(faces_world):
            # this wall faces a porch, the roof continues over it
            continue
        for (
            face
        ) in faces_ptr:  # there should only be one external face (not including self)
            if face.IsSame(self):
                continue
            # top face tilts backward (roof) if normal faces up, forward (soffit) if faces down
            normal = face.Normal()
            condition = "top"
            if abs(normal[2]) < 0.0001 and face.IsOpen(host_topology):
                result.append([edge, "top-open"])
                continue
            if abs(normal[2]) < 0.0001:
                condition += "-vertical"
            elif normal[2] > 0.0:
                condition += "-backward"
            else:
                condition += "-forward"
            # top face can be above or below top edge
            if abs(normal[2]) > 0.9999:
                condition += "-level"
            elif face.Centroid().Z() > edge.Centroid().Z():
                condition += "-up"
            else:
                condition += "-down"
            result.append([edge, condition])
    return result


def BottomLevelConditions(self, host_topology):
    """Assuming this is a vertical external wall, how do the bottom edges continue?
    Result is a list of [Edge, condition] pairs"""
    result = []
    edges_ptr = []
    self.EdgesBottom(edges_ptr)
    for edge in edges_ptr:
        faces_ptr = edge.FacesWorld(host_topology)
        for (
            face
        ) in faces_ptr:  # there should only be one external face (not including self)
            if face.IsSame(self):
                continue
            # bottom face tilts forward (roof) if normal faces up, backward (soffit) if faces down
            normal = face.Normal()
            condition = "bottom"
            if abs(normal[2]) < 0.0001 and face.IsOpen(host_topology):
                result.append([edge, "bottom-open"])
                continue
            if abs(normal[2]) < 0.0001:
                condition += "-vertical"
            elif normal[2] > 0.0:
                condition += "-forward"
            else:
                condition += "-backward"
            # bottom face can be above or below bottom edge
            if abs(normal[2]) > 0.9999:
                condition += "-level"
            elif face.Centroid().Z() > edge.Centroid().Z():
                condition += "-up"
            else:
                condition += "-down"
            result.append([edge, condition])
    return result


def EdgesTop(self, result_edges_ptr):
    """A list of horizontal edges at the highest level of this face"""
    edges_ptr = []
    self.Edges(None, edges_ptr)
    level = el(self.Elevation() + self.Height())
    for edge in edges_ptr:
        vertex_start = edge.StartVertex()
        vertex_end = edge.EndVertex()
        if el(vertex_start.Z()) == level and el(vertex_end.Z()) == level:
            result_edges_ptr.append(edge)


def EdgesBottom(self, result_edges_ptr):
    """A list of horizontal edges at the lowest level of this face"""
    edges_ptr = []
    self.Edges(None, edges_ptr)
    level = self.Elevation()
    for edge in edges_ptr:
        vertex_start = edge.StartVertex()
        vertex_end = edge.EndVertex()
        if el(vertex_start.Z()) == level and el(vertex_end.Z()) == level:
            result_edges_ptr.append(edge)


def NotchEdges(self):
    """Vertical Edges to divide this wall at each side of a notch in the bottom of it,
    such as is left where a lower porch stands against a wall. Without this there are
    several bottom edges, or part of the wall has no bottom edge"""
    edges_ptr = []
    self.EdgesBottom(edges_ptr)
    if not edges_ptr:
        return []

    # distances along the wall
    origin = edges_ptr[0].StartVertex().Coordinates()
    end = edges_ptr[0].EndVertex().Coordinates()
    length = math.hypot(end[0] - origin[0], end[1] - origin[1])
    vector = [(end[0] - origin[0]) / length, (end[1] - origin[1]) / length]

    def along(vertex):
        return (vertex.X() - origin[0]) * vector[0] + (vertex.Y() - origin[1]) * vector[
            1
        ]

    vertices_ptr = []
    self.Vertices(None, vertices_ptr)
    distances = [along(vertex) for vertex in vertices_ptr]

    # parts of the bottom, joined where they touch
    parts = []
    for part in sorted(
        sorted([along(edge.StartVertex()), along(edge.EndVertex())])
        for edge in edges_ptr
    ):
        if parts and part[0] - parts[-1][1] < 0.001:
            parts[-1][1] = max(parts[-1][1], part[1])
        else:
            parts.append(part)

    bottom = self.Elevation()
    all_edges_ptr = []
    self.Edges(None, all_edges_ptr)
    upright = [
        along(edge.StartVertex())
        for edge in all_edges_ptr
        if edge.IsVertical()
        and bottom in (el(edge.StartVertex().Z()), el(edge.EndVertex().Z()))
    ]

    places = [part[1] for part in parts[:-1]] + [part[0] for part in parts[1:]]
    # a notch at the end of a wall has an upright side, a wall that leans out doesn't
    for place in (parts[0][0], parts[-1][1]):
        if min(distances) + 0.001 < place < max(distances) - 0.001 and any(
            abs(place - other) < 0.001 for other in upright
        ):
            places.append(place)

    top = max(vertex.Z() for vertex in vertices_ptr)
    bottom = min(vertex.Z() for vertex in vertices_ptr)
    return [
        Edge.ByStartVertexEndVertex(
            *[
                Vertex.ByCoordinates(
                    origin[0] + place * vector[0], origin[1] + place * vector[1], z
                )
                for z in (bottom, top)
            ]
        )
        for place in places
    ]


def EdgesCrop(self, result_edges_ptr):
    """Which edges are not vertical or top/bottom?"""
    edges_ptr = []
    self.ExternalBoundary().Edges(None, edges_ptr)
    bottom = self.Elevation()
    top = el(self.Elevation() + self.Height())
    for edge in edges_ptr:
        vertex_start = edge.StartVertex()
        vertex_end = edge.EndVertex()
        if el(vertex_start.Z()) == top and el(vertex_end.Z()) == top:
            continue
        elif el(vertex_start.Z()) == bottom and el(vertex_end.Z()) == bottom:
            continue
        elif edge.IsVertical():
            continue
        result_edges_ptr.append(edge)


def ParallelSlice(self, inc=0.45, radians=0.0, origin=[0.0, 0.0]):
    """Crop a face with parallel lines. Returns a list of cropped Faces and a list of Edges between them"""
    vertices = []
    self.Vertices(None, vertices)
    minx = min(node.Coordinates()[0] for node in vertices)
    maxx = max(node.Coordinates()[0] for node in vertices)
    miny = min(node.Coordinates()[1] for node in vertices)
    maxy = max(node.Coordinates()[1] for node in vertices)

    # create Topologic Edges for slicing the Face, one line passes through
    # the origin, so the lines don't move when the Face does
    cutting_edges = []
    if abs(math.tan(radians)) > 1.0:
        shift = (maxy - miny) / math.tan(radians)
        incx = inc / abs(math.sin(radians))
        # where the line through the origin crosses miny
        x_origin = origin[0] + (miny - origin[1]) / math.tan(radians)
        x = minx - abs(shift)
        x -= (x - x_origin) % incx
        while x < maxx + abs(shift):
            cutting_edges.append(
                Edge.ByStartVertexEndVertex(
                    Vertex.ByCoordinates(x + incx, miny, 0.0),
                    Vertex.ByCoordinates(x + incx + shift, maxy, 0.0),
                )
            )
            x += incx
    else:
        shift = (maxx - minx) * math.tan(radians)
        incy = inc / abs(math.cos(radians))
        # where the line through the origin crosses minx
        y_origin = origin[1] + (minx - origin[0]) * math.tan(radians)
        y = miny - abs(shift)
        y -= (y - y_origin) % incy
        while y < maxy + abs(shift):
            cutting_edges.append(
                Edge.ByStartVertexEndVertex(
                    Vertex.ByCoordinates(minx, y + incy, 0.0),
                    Vertex.ByCoordinates(maxx, y + incy + shift, 0.0),
                )
            )
            y += incy

    shell = self.Slice(Cluster.ByTopologies(cutting_edges))
    topologic_faces = []
    shell.Faces(None, topologic_faces)
    topologic_edges = []
    shell.Edges(None, topologic_edges)
    cropped_edges = []
    for topologic_edge in topologic_edges:
        myfaces = []
        topologic_edge.Faces(shell, myfaces)
        if len(myfaces) == 2:
            cropped_edges.append(topologic_edge)
    return topologic_faces, cropped_edges


setattr(topologic_core.Face, "CellsOrdered", CellsOrdered)
setattr(topologic_core.Face, "VerticesPerimeter", VerticesPerimeter)
setattr(topologic_core.Face, "BadNormal", BadNormal)
setattr(topologic_core.Face, "IsVertical", IsVertical)
setattr(topologic_core.Face, "IsHorizontal", IsHorizontal)
setattr(topologic_core.Face, "IsUpward", IsUpward)
setattr(topologic_core.Face, "AxisOuter", AxisOuter)
setattr(topologic_core.Face, "AxisOuterTop", AxisOuterTop)
setattr(topologic_core.Face, "IsInternal", IsInternal)
setattr(topologic_core.Face, "IsExternal", IsExternal)
setattr(topologic_core.Face, "IsWorld", IsWorld)
setattr(topologic_core.Face, "IsOpen", IsOpen)
setattr(topologic_core.Face, "IsWalled", IsWalled)
setattr(topologic_core.Face, "IsClear", IsClear)
setattr(topologic_core.Face, "WallsAbove", WallsAbove)
setattr(topologic_core.Face, "FaceAbove", FaceAbove)
setattr(topologic_core.Face, "FacesBelow", FacesBelow)
setattr(topologic_core.Face, "CellsBelow", CellsBelow)
setattr(topologic_core.Face, "CellAbove", CellAbove)
setattr(topologic_core.Face, "IsBelowEdge", IsBelowEdge)
setattr(topologic_core.Face, "WallBelowEdge", WallBelowEdge)
setattr(topologic_core.Face, "FloorKind", FloorKind)
setattr(topologic_core.Face, "CellBelow", CellBelow)
setattr(topologic_core.Face, "HorizontalFacesSideways", HorizontalFacesSideways)
setattr(topologic_core.Face, "Normal", Normal)
setattr(topologic_core.Face, "Plane", Plane)
setattr(topologic_core.Face, "IsCoplanar", IsCoplanar)
setattr(topologic_core.Face, "IsYardTop", IsYardTop)
setattr(topologic_core.Face, "TopLevelConditions", TopLevelConditions)
setattr(topologic_core.Face, "BottomLevelConditions", BottomLevelConditions)
setattr(topologic_core.Face, "EdgesTop", EdgesTop)
setattr(topologic_core.Face, "EdgesBottom", EdgesBottom)
setattr(topologic_core.Face, "NotchEdges", NotchEdges)
setattr(topologic_core.Face, "EdgesCrop", EdgesCrop)
setattr(topologic_core.Face, "ParallelSlice", ParallelSlice)
