"""Overloads domain-specific methods onto topologic_core.Cell"""

import re

import topologic_core
from topologic_core import Edge, Face, FaceUtility, CellUtility, Vertex
from topologic_core import CellContainmentState
from .helpers import el
from . import ugraph


def FacesTop(self, result_faces_ptr):
    """List of horizontal Faces at the highest level of this Cell"""
    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        if (
            face.Elevation() == el(self.Elevation() + self.Height())
            and face.Height() == 0.0
        ):
            result_faces_ptr.append(face)


def FacesBottom(self, result_faces_ptr):
    """List of horizontal Faces at the lowest level of this Cell"""
    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        if face.Elevation() == self.Elevation() and face.Height() == 0.0:
            result_faces_ptr.append(face)


def FacesVerticalExternal(self, cellcomplex, result_faces_ptr):
    """List of vertical external Faces"""
    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in faces_ptr:
        if face.IsVertical() and face.IsExternal(cellcomplex):
            result_faces_ptr.append(face)


def CellsAbove(self, topology, result_cells_ptr):
    """Cells (excluding self) connected to horizontal Faces at the top of this Cell"""
    top_faces_ptr = []
    self.FacesTop(top_faces_ptr)
    for face in top_faces_ptr:
        cells_ptr = []
        FaceUtility.AdjacentCells(face, topology, cells_ptr)
        for cell in cells_ptr:
            if not cell.IsSame(self):
                result_cells_ptr.append(cell)


def CellsBelow(self, topology, result_cells_ptr):
    """Cells (excluding self) connected to horizontal Faces at the bottom of this cell"""
    bottom_faces_ptr = []
    self.FacesBottom(bottom_faces_ptr)
    for face in bottom_faces_ptr:
        cells_ptr = []
        FaceUtility.AdjacentCells(face, topology, cells_ptr)
        for cell in cells_ptr:
            if not cell.IsSame(self):
                result_cells_ptr.append(cell)


def Usage(self):
    """What kind of room or space is this (Type() is taken by Topologic)"""
    usage = self.Get("usage")
    if usage:
        return usage
    return "living"


def IsOutside(self):
    """Is this Cell outside? i.e. usage is 'outside' or 'sahn'"""
    usage = self.Usage()
    if usage == "outdoor" or usage == "outside" or usage == "sahn":
        return True
    return False


def IsYard(self):
    """Is this Cell open to the sky? A 'sahn' always is, an 'outside' Cell is if
    TagYards() found that it is enclosed, otherwise it is a porch or gallery"""
    if not self.IsOutside():
        return False
    return self.Usage() == "sahn" or self.Get("yard") == "True"


def IsAir(self, topology):
    """Is this the upper part of a yard? it has no floor"""
    if not self.IsOutside():
        return False
    cells_ptr = []
    self.CellsBelow(topology, cells_ptr)
    return any(cell.IsYard() for cell in cells_ptr)


def IsSupported(self, topology):
    """Is there something to stand on? False if any part of this Cell is above an
    outside Cell, as the upper part of a courtyard is just air"""
    cells_ptr = []
    self.CellsBelow(topology, cells_ptr)
    return not any(cell.IsOutside() for cell in cells_ptr)


def PlanArea(self):
    """Surface area of horizontal Faces at the bottom of this Cell"""
    result = 0.0
    faces_ptr = []
    self.FacesBottom(faces_ptr)
    for face in faces_ptr:
        result += FaceUtility.Area(face)
    return result


def Volume(self):
    """Volume of this cell, no allowance is made for wall thickness"""
    return CellUtility.Volume(self)


def ExternalWallArea(self, cellcomplex):
    """Surface area of external vertical Faces"""
    result = 0.0
    faces_ptr = []
    self.FacesVerticalExternal(cellcomplex, faces_ptr)
    for face in faces_ptr:
        # FIXME 'blank' stylename shouldn't be magic like this
        if re.search("(^|-)blank$", face.Get("stylename") or ""):
            continue
        result += FaceUtility.Area(face)
    return result


def Crinkliness(self, cellcomplex):
    """ExternalWallArea() / PlanArea()"""
    plan_area = self.PlanArea()
    if plan_area == 0.0:
        return 0.0
    return self.ExternalWallArea(cellcomplex) / plan_area


def Perimeter(self, host_topology):
    """2D outline of Cell vertical walls, closed, anti-clockwise. Result is a ugraph
    graph, empty if there isn't one. A doughnut shaped Cell has holes too, see
    Perimeters()"""
    perimeters = self.Perimeters(host_topology)
    if perimeters:
        return perimeters[0]
    return ugraph.graph()


def Perimeters(self, host_topology):
    """2D outlines of Cell vertical walls, closed, as a list of ugraph graphs. The
    outer perimeter is first and anti-clockwise, any holes of a doughnut shaped
    Cell follow, clockwise, so the Cell is on the same side of every edge"""
    elevation = self.Elevation()
    faces_ptr = []
    self.FacesVertical(faces_ptr)
    edges_ptr = []
    lookup = {}
    for face in faces_ptr:
        if face.Elevation() == elevation:
            edge = face.AxisOuter()
            if edge:
                edges_ptr.append(Edge.ByStartVertexEndVertex(edge[0], edge[1]))
                # process of creating a wire loses all references to original cellcomplex, stash
                lookup[edge[0].CoorAsString() + " " + edge[1].CoorAsString()] = [
                    edge[0],
                    edge[1],
                    face,
                ]
                lookup[edge[1].CoorAsString() + " " + edge[0].CoorAsString()] = [
                    edge[1],
                    edge[0],
                    face,
                ]

    # edges are in no particular order or direction, sort them into loops
    loops = {}
    for edge in edges_ptr:
        keys = [edge.StartVertex().CoorAsString(), edge.EndVertex().CoorAsString()]
        joined = [loop for loop in loops.values() if loop["nodes"] & set(keys)]
        loop = {"nodes": set(keys), "edges": [edge]}
        for other in joined:
            loop["nodes"] |= other["nodes"]
            loop["edges"] += other["edges"]
            del loops[id(other)]
        loops[id(loop)] = loop

    floors = []
    for loop in loops.values():
        if len(loop["edges"]) < 3:
            return []
        try:
            floors.append(Face.ByEdges(loop["edges"]))
        except RuntimeError:
            return []
    floors.sort(key=FaceUtility.Area, reverse=True)

    results = []
    for floor in floors:
        normal = floor.Normal()
        vertices_ptr = []
        floor.VerticesPerimeter(vertices_ptr)

        clockwise = False
        if normal[2] < 0.0:
            clockwise = True
        # holes go the other way
        if results:
            clockwise = not clockwise
        graph = ugraph.graph()
        for i in range(len(vertices_ptr)):
            if clockwise:
                start = vertices_ptr[i]
                end = vertices_ptr[i - 1]
            else:
                start = vertices_ptr[i - 1]
                end = vertices_ptr[i]
            start_coor = start.CoorAsString()
            end_coor = end.CoorAsString()
            refs = lookup[start_coor + " " + end_coor]

            outer_cell = None
            face = refs[2]
            cells_ptr = face.Cells_Cached(host_topology)
            for cell in cells_ptr:
                if not cell.IsSame(self):
                    outer_cell = cell
            graph.add_edge(
                {
                    start_coor: [
                        end_coor,
                        {
                            "start_vertex": refs[0],
                            "end_vertex": refs[1],
                            "face": refs[2],
                            "back_cell": self,
                            "front_cell": outer_cell,
                        },
                    ]
                }
            )
        results.append(graph.find_paths()[0])
    return results


def InternalVertex(self):
    """A Vertex inside this Cell, found cheaply

    When the centre of mass is outside, CellUtility.InternalVertex() starts
    from FaceUtility.InternalVertex() on the first Face, which can take hours
    on a sliver, see Face.InternalVertex(). Step in from the middle of the
    largest Face instead."""
    vertex = self.CenterOfMass()
    if CellUtility.Contains(self, vertex, 0.001) == CellContainmentState.INSIDE:
        return vertex
    faces_ptr = []
    self.Faces(None, faces_ptr)
    for face in sorted(faces_ptr, key=FaceUtility.Area, reverse=True):
        point = face.InternalVertex().Coordinates()
        normal = face.Normal()
        for distance in (0.05, -0.05, 0.01, -0.01):
            candidate = Vertex.ByCoordinates(
                *[point[i] + distance * normal[i] for i in range(3)]
            )
            if (
                CellUtility.Contains(self, candidate, 0.001)
                == CellContainmentState.INSIDE
            ):
                return candidate
    return vertex


setattr(topologic_core.Cell, "InternalVertex", InternalVertex)
setattr(topologic_core.Cell, "FacesTop", FacesTop)
setattr(topologic_core.Cell, "FacesBottom", FacesBottom)
setattr(topologic_core.Cell, "FacesVerticalExternal", FacesVerticalExternal)
setattr(topologic_core.Cell, "CellsAbove", CellsAbove)
setattr(topologic_core.Cell, "CellsBelow", CellsBelow)
setattr(topologic_core.Cell, "Usage", Usage)
setattr(topologic_core.Cell, "IsOutside", IsOutside)
setattr(topologic_core.Cell, "IsYard", IsYard)
setattr(topologic_core.Cell, "IsAir", IsAir)
setattr(topologic_core.Cell, "IsSupported", IsSupported)
setattr(topologic_core.Cell, "PlanArea", PlanArea)
setattr(topologic_core.Cell, "Volume", Volume)
setattr(topologic_core.Cell, "ExternalWallArea", ExternalWallArea)
setattr(topologic_core.Cell, "Crinkliness", Crinkliness)
setattr(topologic_core.Cell, "Perimeter", Perimeter)
setattr(topologic_core.Cell, "Perimeters", Perimeters)
