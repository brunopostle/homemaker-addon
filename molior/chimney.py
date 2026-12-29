import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.type

from .baseclass import BaseClass
from .geometry import matrix_align
from .ifc import assign_storey_byindex, get_type_object

try:
    from topologist.helpers import el, string_to_coor
except ImportError:
    from ..topologist.helpers import el, string_to_coor

api = ifcopenshell.api


class Chimney(BaseClass):
    """A chimney stack at the top of each gable in a hull"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcChimney"
        # a gable has to be this wide to have a stack, a dormer or porch doesn't
        self.min_width = 4.0
        for arg in args:
            self.__dict__[arg] = args[arg]

    def gables(self):
        """The apex, outward direction and lowest point of each gable. This may be in
        pieces, if there is a wall under the ridge"""
        planes = {}
        for face in self.hull.faces:
            normal = face[1]["face"].Normal()
            if abs(normal[2]) > 0.001:
                continue
            vertices = [string_to_coor(node) for node in face[0]]
            distance = sum(normal[i] * vertices[0][i] for i in (0, 1))
            key = tuple(round(value, 2) + 0.0 for value in (*normal[0:2], distance))
            planes.setdefault(key, [normal, []])[1].extend(vertices)

        result = []
        for normal, vertices in planes.values():
            # left to right as seen from outside
            along = [-normal[1], normal[0]]
            top = max(vertex[2] for vertex in vertices)
            peaks = [vertex for vertex in vertices if vertex[2] > top - 0.001]

            def position(vertex):
                return vertex[0] * along[0] + vertex[1] * along[1]

            positions = [position(vertex) for vertex in vertices]
            peak = position(peaks[0])
            if (
                max(position(vertex) for vertex in peaks) - peak > 0.001
                or peak - min(position(vertex) for vertex in peaks) > 0.001
            ):
                # the top is level
                continue
            left, right = peak - min(positions), max(positions) - peak
            # the high side of a lean-to isn't a gable
            if left + right < self.min_width or min(left, right) < self.min_width / 4:
                continue
            result.append((peaks[0], normal, min(vertex[2] for vertex in vertices)))
        return result

    def execute(self):
        """Generate some ifc"""
        for apex, normal, bottom in self.gables():
            element = api.root.create_entity(
                self.file, ifc_class=self.ifc, name=self.name
            )
            api.type.assign_type(
                self.file,
                related_objects=[element],
                relating_type=get_type_object(
                    self.file,
                    self.style_object,
                    ifc_type=self.ifc + "Type",
                    stylename=self.style,
                    name=self.typename,
                ),
            )
            # the origin is on the outside face of the wall, the same as a window
            origin = [
                apex[0] - self.offset * normal[0],
                apex[1] - self.offset * normal[1],
                apex[2],
            ]
            api.geometry.edit_object_placement(
                self.file,
                product=element,
                matrix=matrix_align(
                    origin, [origin[0] - normal[1], origin[1] + normal[0], apex[2]]
                ),
            )
            assign_storey_byindex(
                self.file, element, self.building, self.elevations.get(el(bottom), 0)
            )
