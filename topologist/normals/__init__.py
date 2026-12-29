import numpy as np
from ..helpers import el


class Normals:
    """Normals are unit vectors indicating the local vertex orientation.
    Here they are used to tell walls and extrusions how to mitre properly."""

    def __init__(self):
        self.normals = {"bottom": {}, "top": {}}
        self.blocked = {}

    def vertex_string(self, vertex):
        """Vertices are identified by location, either a list or a Topologic Vertex"""
        if vertex.__class__ == [].__class__:
            return str(vertex[0]) + "__" + str(vertex[1]) + "__" + str(el(vertex[2]))
        return str(vertex.X()) + "__" + str(vertex.Y()) + "__" + str(el(vertex.Z()))

    def block(self, label, vertex):
        """There is nothing to mitre with at this location, whatever else is added"""
        self.blocked.setdefault(label, set()).add(self.vertex_string(vertex))

    def add_vector(self, label, vertex, vector):
        """Add a 3D vector to the location defined by a Topologic Vertex"""
        if label not in self.normals:
            self.normals[label] = {}

        vertex_str = self.vertex_string(vertex)

        if vertex_str in self.normals[label]:
            self.normals[label][vertex_str] = np.add(
                self.normals[label][vertex_str], vector
            )
        else:
            self.normals[label][vertex_str] = vector

    def process(self):
        """add_vector() increments the magnitude, normalise to 1.0. Normals of rooms
        touching at a corner can cancel out, these corners have no direction"""
        for label in self.normals:
            for vertex_str in self.blocked.get(label, ()):
                self.normals[label].pop(vertex_str, None)
            for vertex_str in list(self.normals[label]):
                magnitude = np.linalg.norm(self.normals[label][vertex_str])
                if magnitude < 0.000001:
                    del self.normals[label][vertex_str]
                else:
                    self.normals[label][vertex_str] /= magnitude
