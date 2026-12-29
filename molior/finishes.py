"""The weight of building elements that aren't structure

The dead load of a structural analysis is the weight of the structural members.
Everything else that has to be held up: plaster, screed, tiles, the infill of a frame,
or the part of a roof outside the walls, is collected here as the building is drawn, and
is then put on whatever structural members carry it.
"""

from .ifc import add_gravity_load


class Finishes:
    """Weights in kN by the index of the Face they are on, and what could carry them"""

    def __init__(self):
        self.weights = []
        self.lines = {}
        self.surfaces = {}

    def add_weight(self, index, weight, member=None, removed=None):
        """Something on a Face. If it has a Structural Surface Member of its own then
        'weight' is what the member leaves out, and 'removed' is the weight of all of
        it, for when the member isn't used"""
        # a member that isn't used is deleted, so only keep its id
        member_id = None if member is None else member.id()
        self.weights.append((index, weight, member_id, removed))

    def add_lines(self, index, members, is_carried=False):
        """Structural Curve Members across a Face, with their lengths. 'is_carried' if
        they are held up by, or only hold up, others on this Face that are loaded"""
        if members:
            self.lines.setdefault(index, []).append((is_carried, members))

    def add_surface(self, member, area):
        """The area of a Structural Surface Member, without the holes"""
        self.surfaces[member.id()] = area

    def total(self):
        """All the weight that is here, for something that is part of something else"""
        return sum(weight for index, weight, member, removed in self.weights)

    def assign(self, file, model, surface_lookup, edge_lookup, is_grounded):
        """Load the structural model. Weight goes to the first of these there is:

        the Structural Surface Member of the element itself
        the lines of a Grillage on the same Face
        another Structural Surface Member on the same Face
        the edges that the Face stands on, or all of its edges if it isn't a wall
        the lines of a Grillage that meets those edges, as a gable stands on rafters

        'surface_lookup' is Structural Surface Members by Face index, 'edge_lookup' is
        lists of (length, is_bearing, members, indexes of other Faces) for each edge by
        Face index, and 'is_grounded' says if a Face is on the ground. Returns the weight for each Face
        that has nothing to carry it"""
        loads = {}
        unsupported = {}

        def add_load(member, load):
            total = loads.get(member.id(), (member, 0.0))[1]
            loads[member.id()] = (member, total + load)

        def add_lines_load(indexes, weight):
            """Share a weight by the length of the lines on some Faces"""
            lines = [item for index in indexes for item in self.lines.get(index, [])]
            lines = [item for item in lines if not item[0]] or lines
            lines = [line for item in lines for line in item[1]]
            total = sum(length for line, length in lines)
            for line, length in lines:
                add_load(line, weight / total)
            return bool(lines)

        for index, weight, member_id, removed in self.weights:
            surface = surface_lookup.get(index)
            if member_id is not None and (surface is None or surface.id() != member_id):
                weight, member_id = removed, None
            if weight <= 0.0:
                continue
            if member_id is None and add_lines_load([index], weight):
                continue
            if surface is not None and self.surfaces.get(surface.id()):
                add_load(surface, weight / self.surfaces[surface.id()])
                continue
            if is_grounded(index):
                continue
            bearing = [edge for edge in edge_lookup.get(index, []) if edge[1]]
            edges = [(edge[0], edge[2]) for edge in bearing if edge[2]]
            length = sum(edge[0] for edge in edges)
            if not length:
                others = {other for edge in bearing for other in edge[3]}
                if not add_lines_load(sorted(others), weight):
                    unsupported[index] = unsupported.get(index, 0.0) + weight
                continue
            for edge_length, members in edges:
                for carrier in members:
                    add_load(carrier, weight / length / len(members))

        for member, load in loads.values():
            add_gravity_load(file, model, member, load, "Dead load")
        return unsupported
