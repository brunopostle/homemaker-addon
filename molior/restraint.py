"""Tidy the joints of structural members, so that a model can be solved"""

import ifcopenshell.api.structural
import numpy as np

api = ifcopenshell.api


def member_line(member):
    """Start and end of a Structural Curve Member"""
    edge = member.Representation.Representations[0].Items[0]
    return [
        np.array(vertex.VertexGeometry.Coordinates)
        for vertex in (edge.EdgeStart, edge.EdgeEnd)
    ]


def direction(start, end):
    return (end - start) / np.linalg.norm(end - start)


def surface_plane(member):
    """Corners and normal of a Structural Surface Member"""
    surface = member.Representation.Representations[0].Items[0]
    corners = np.array(
        [
            vertex.EdgeStart.VertexGeometry.Coordinates
            for vertex in [
                edge.EdgeElement for edge in surface.Bounds[0].Bound.EdgeList
            ]
        ]
    )
    normal = np.array(surface.FaceSurface.Position.Axis.DirectionRatios)
    return corners, normal / np.linalg.norm(normal)


def lies_in(line, surface):
    """A member in the plane of a surface is attached to it along its length"""
    corners, normal = surface
    middle = (line[0] + line[1]) / 2
    return (
        all(abs((point - corners[0]) @ normal) < 0.02 for point in line)
        and (middle > corners.min(axis=0) - 0.02).all()
        and (middle < corners.max(axis=0) + 0.02).all()
    )


def join_near_ends(members, tolerance=0.002):
    """Move the ends of Structural Curve Members that are very nearly in the same place to
    exactly the same place. Rafters on each side of a hip are cropped by their own Face,
    so can be a micron apart, and a purlin can be just beside a stud. An analysis makes a
    member with no length out of this, and stops"""
    places = {}
    for member in members:
        edge = member.Representation.Representations[0].Items[0]
        if np.linalg.norm(np.subtract(*member_line(member))) < 10 * tolerance:
            continue
        for vertex in (edge.EdgeStart, edge.EdgeEnd):
            point = vertex.VertexGeometry
            coordinates = tuple(point.Coordinates)
            cell = tuple(int(np.floor(value / tolerance)) for value in coordinates)
            near = [
                place
                for offset in np.ndindex(3, 3, 3)
                for place in places.get(
                    tuple(a + b - 1 for a, b in zip(cell, offset)), []
                )
                if np.linalg.norm(np.subtract(place, coordinates)) < tolerance
            ]
            if not near:
                places.setdefault(cell, []).append(coordinates)
            elif coordinates not in near:
                point.Coordinates = near[0]


def hold_spinning_members(file, curve_members, surface_members):
    """A joist between two walls has nothing to stop it turning about its own axis, as
    a surface has no stiffness against turning about its normal. A model with a member
    like this can't be solved. Floor boards and blocking do this in a building, so give
    one end a support that holds this rotation and nothing else. A straight run of
    members only needs one. Returns the Point Connections"""
    lines = {member.id(): member_line(member) for member in curve_members}
    surfaces = {member.id(): surface_plane(member) for member in surface_members}
    runs = {member.id(): {member.id()} for member in curve_members}
    points = {}
    held = set()

    for member in curve_members:
        key = member.id()
        axis = direction(*lines[key])
        points[key] = []
        if any(lies_in(lines[key], surface) for surface in surfaces.values()):
            held.add(key)
        for relation in member.ConnectedBy:
            connection = relation.RelatedStructuralConnection
            if not connection.is_a("IfcStructuralPointConnection"):
                # it is attached to something along its length
                held.add(key)
                continue
            points[key].append(connection)
            if connection.AppliedCondition:
                held.add(key)
            for other in connection.ConnectsStructuralMembers:
                other = other.RelatingStructuralMember.id()
                if other == key:
                    continue
                if other in surfaces:
                    if abs(surfaces[other][1] @ axis) < 0.999:
                        held.add(key)
                elif other not in lines:
                    continue
                elif abs(direction(*lines[other]) @ axis) < 0.999:
                    held.add(key)
                elif runs[other] is not runs[key]:
                    runs[key] |= runs[other]
                    for item in runs[other]:
                        runs[item] = runs[key]

    results = []
    done = set()
    for member in curve_members:
        run = runs[member.id()]
        if id(run) in done or run & held or not points[member.id()]:
            continue
        done.add(id(run))
        connection = points[member.id()][0]
        api.structural.add_structural_boundary_condition(
            file, name="Twist restraint", connection=connection
        )
        api.structural.edit_structural_boundary_condition(
            file,
            condition=connection.AppliedCondition,
            attributes={
                name: {"type": "IfcBoolean", "value": name == "RotationalStiffnessX"}
                for name in (
                    "TranslationalStiffnessX",
                    "TranslationalStiffnessY",
                    "TranslationalStiffnessZ",
                    "RotationalStiffnessX",
                    "RotationalStiffnessY",
                    "RotationalStiffnessZ",
                )
            },
        )
        # x of the condition is along the member
        axis = direction(*lines[member.id()])
        across = np.cross([0.0, 0.0, 1.0], axis)
        if np.linalg.norm(across) < 0.01:
            across = np.array([1.0, 0.0, 0.0])
        connection.ConditionCoordinateSystem = file.createIfcAxis2Placement3D(
            file.createIfcCartesianPoint([0.0, 0.0, 0.0]),
            file.createIfcDirection([float(x) for x in np.cross(axis, across)]),
            file.createIfcDirection([float(x) for x in axis]),
        )
        results.append(connection)
    return results
