import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.type

from .baseclass import TraceClass
from .geometry import add_2d, matrix_align, scale_2d, transform
from .ifc import (
    assign_storey_byindex,
    create_extruded_area_solid,
    get_context_by_name,
    get_type_object,
)

api = ifcopenshell.api


class Quoin(TraceClass):
    """Long and short stones up the outside corner of a building, the path is the
    corner and the walls either side"""

    def __init__(self, args=None):
        args = args or {}
        super().__init__(args)
        self.ifc = "IfcCovering"
        self.closed = False
        # nominal height of a stone, there is always an even number in a storey
        self.course = 0.3
        self.joint = 0.008
        self.long = 0.45
        self.short = 0.25
        # how far they stand out from the wall
        self.projection = 0.02
        for arg in args:
            self.__dict__[arg] = args[arg]

    def is_matched(self):
        """Does the wall around the corner have quoins too? a party wall doesn't"""
        node = self.chain.edges()[1][0]
        stylename = self.chain.graph[node][1]["face"].Get("stylename") or "default"
        return any(
            rule.get("class") == "Quoin" and rule.get("condition") == self.condition
            for rule in self.style_object.get(stylename)["traces"].values()
        )

    def outline(self, before, after):
        """Plan of a stone that extends this far along each wall"""
        inner = self.corner_offset(1, -self.offset)
        outer = self.corner_offset(1, self.projection - self.offset)
        a = add_2d(inner, scale_2d(-before, self.direction_segment(0)))
        b = add_2d(inner, scale_2d(after, self.direction_segment(1)))
        out_a = scale_2d(self.projection, self.normal_segment(0))
        out_b = scale_2d(self.projection, self.normal_segment(1))
        return [inner, a, add_2d(a, out_a), outer, add_2d(b, out_b), b]

    def execute(self):
        """Generate some ifc"""
        if not self.is_matched():
            return
        element = api.root.create_entity(self.file, ifc_class=self.ifc, name=self.name)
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
        matrix = matrix_align(
            [*self.corner_coor(1), self.elevation],
            [*self.corner_coor(2), self.elevation],
        )
        # placements are rigid, so the inverse is the transpose
        inverse = matrix.copy()
        inverse[:3, :3] = matrix[:3, :3].T
        inverse[:3, 3] = -matrix[:3, :3].T @ matrix[:3, 3]

        count = max(2, 2 * round(self.height / self.course / 2))
        pitch = self.height / count
        items = []
        for index in range(count):
            sizes = [self.long, self.short]
            if index % 2:
                sizes.reverse()
            points = [
                transform(inverse, [*point, self.elevation])[0:2]
                for point in self.outline(*sizes)
            ]
            item = create_extruded_area_solid(self.file, points, pitch - self.joint)
            item.Position.Location.Coordinates = (0.0, 0.0, index * pitch)
            items.append(item)

        body_context = get_context_by_name(self.file, context_identifier="Body")
        api.geometry.assign_representation(
            self.file,
            product=element,
            representation=self.file.createIfcShapeRepresentation(
                body_context, body_context.ContextIdentifier, "SweptSolid", items
            ),
        )
        api.geometry.edit_object_placement(self.file, product=element, matrix=matrix)
        assign_storey_byindex(self.file, element, self.building, self.level)
