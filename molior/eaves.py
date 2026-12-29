"""Eaves that rise towards the corners of a roof.

The Faces of a roof are flat, so everything within the walls stays where it was drawn.
Past the line of the walls each point moves straight up, in proportion to its distance
from the wall, more towards a corner. This only depends on where the walls are, so the
tiles, the rafters under them, and the roof around the corner still meet."""

from math import ceil, hypot

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

# distance between points on a curve
STEP = 0.25


def curve_factor(distance, curve):
    """One at the start of a curve, less to nothing at the end of it, and more than one
    before the start"""
    return max(0.0, 1.0 - distance / curve) ** 2


class Eave:
    """A level edge of a roof, over a wall. This goes anti-clockwise on plan, so the
    outside is on the right. 'rises' says if the start and end are at a corner"""

    def __init__(self, start, end, rises):
        self.start = np.array(start, dtype=float)
        self.end = np.array(end, dtype=float)
        self.rises = list(rises)
        vector = self.end - self.start
        self.length = float(np.linalg.norm(vector))
        self.direction = vector / self.length
        self.outwards = np.array([self.direction[1], -self.direction[0]])

    def position(self, point):
        """Distances of a point along the eave, and out from it, on plan"""
        offset = np.array(point[0:2]) - self.start[0:2]
        return (
            float(offset @ self.direction[0:2]),
            float(offset @ self.outwards),
        )

    def continues(self, other):
        """Is the other one the next part of the same line?"""
        return (
            float(np.linalg.norm(self.end - other.start)) < 0.001
            and float(self.direction @ other.direction) > 0.9999
        )


def join_eaves(eaves):
    """A line of several eaves is one, so there are no corners part of the way along"""
    eaves = list(eaves)
    index = 0
    while index < len(eaves):
        for other in eaves:
            if other is not eaves[index] and eaves[index].continues(other):
                eaves[index] = Eave(
                    eaves[index].start,
                    other.end,
                    [eaves[index].rises[0], other.rises[1]],
                )
                eaves.remove(other)
                index = 0
                break
        else:
            index += 1
    return eaves


class Lift:
    """How far the eaves of one Face go up, in the 2D coordinates of the Face"""

    def __init__(self, eaves, vertices, matrix, rise, curve):
        self.outline = Polygon([vertex[0:2] for vertex in vertices])
        heights = [vertex[2] for vertex in vertices]
        self.matrix = np.array(matrix)
        self.inverse = np.linalg.inv(self.matrix)
        self.rise = rise
        self.curve = curve
        # those that are an edge of this Face, or have one as part of them
        self.eaves = [
            eave
            for eave in eaves
            if any(eave.rises)
            and min(heights) - 0.001 < eave.start[2] < max(heights) + 0.001
            and self.outline.boundary.intersection(
                LineString([eave.start[0:2], eave.end[0:2]]).buffer(0.001)
            ).length
            > 0.01
        ]
        # straight up
        self.up = self.matrix[0:3, 0:3].T @ np.array([0.0, 0.0, 1.0])

    def to_plan(self, point):
        return (self.matrix @ [point[0], point[1], 0.0, 1.0])[0:2]

    def height(self, point):
        """Distance that a 2D point goes up"""
        place = self.to_plan(point)
        nearest = None
        for eave in self.eaves:
            along, out = eave.position(place)
            if out > 1e-6 and (nearest is None or out < nearest[1]):
                nearest = along, out, eave
        if nearest is None or self.outline.buffer(-1e-6).contains(Point(place)):
            return 0.0
        along, out, eave = nearest
        factors = [
            curve_factor(distance, self.curve)
            for distance, rises in zip((along, eave.length - along), eave.rises)
            if rises
        ]
        return self.rise * out * max(factors)

    def vector(self, point):
        """The same as a vector in the coordinates of the Face"""
        return self.height(point) * self.up

    def bends(self, start, end):
        """Places between two 2D points where a line has to bend, as pairs of distance
        and vector. None if it doesn't go up"""
        start, end = np.array(start[0:2]), np.array(end[0:2])
        length = float(np.linalg.norm(end - start))
        places = {0.0, 1.0}
        for eave in self.eaves:
            along_a, out_a = eave.position(self.to_plan(start))
            along_b, out_b = eave.position(self.to_plan(end))
            if out_a * out_b < 0.0:
                places.add(out_a / (out_a - out_b))
            if abs(along_b - along_a) > 0.01 and max(out_a, out_b) > 0.001:
                steps = ceil(abs(along_b - along_a) / STEP)
                places.update(index / steps for index in range(1, steps))
        result = []
        for place in sorted(places):
            if result and (place * length - result[-1][0]) < 0.001:
                continue
            result.append((place * length, self.vector(start + place * (end - start))))
        if not any(np.linalg.norm(vector) > 0.0001 for _, vector in result):
            return None
        return result

    def cuts(self):
        """2D lines that divide the eaves into strips"""
        lines = []
        for eave in self.eaves:
            start, end = [
                (self.inverse @ [*point, 1.0])[0:2] for point in (eave.start, eave.end)
            ]
            direction = (end - start) / np.linalg.norm(end - start)
            outwards = np.array([direction[1], -direction[0]])
            if (self.matrix[0:2, 0:2] @ outwards) @ eave.outwards < 0.0:
                outwards = -outwards
            # as far as any eaves go
            reach = 5.0
            lines.append(
                LineString([start - reach * direction, end + reach * direction])
            )
            places = set()
            steps = ceil((self.curve + reach) / STEP)
            for index in range(steps + 1):
                distance = self.curve - index * STEP
                if eave.rises[0]:
                    places.add(round(distance, 6))
                if eave.rises[1]:
                    places.add(round(eave.length - distance, 6))
            if all(eave.rises):
                # the middle, where a short one stops going down
                places.add(round(eave.length / 2, 6))
            previous = None
            for place in sorted(places):
                if previous is not None and place - previous < 0.01:
                    continue
                previous = place
                point = start + place * direction
                # these start inside the wall, the ends that aren't needed are dropped
                lines.append(
                    LineString([point - 0.001 * outwards, point + reach * outwards])
                )
        return lines

    def slab(self, points, vector):
        """Vertices and faces of a slab with this 2D outline that follows the eaves,
        'vector' is from the bottom to the top. None if it is flat"""
        outline = Polygon([point[0:2] for point in points])
        pieces = [
            orient(piece)
            for piece in polygonize(unary_union([outline.exterior, *self.cuts()]))
            if outline.contains(piece.representative_point())
        ]
        vertices, faces, indices = [], [], {}

        def index_of(point):
            key = round(point[0], 5), round(point[1], 5)
            if key not in indices:
                indices[key] = len(vertices)
                vertices.append(np.array([*point[0:2], 0.0]) + self.vector(point))
            return indices[key]

        for piece in pieces:
            loop = []
            for point in piece.exterior.coords[:-1]:
                index = index_of(point)
                if index not in loop:
                    loop.append(index)
            if len(loop) < 3:
                continue
            if all(np.linalg.norm(vertices[index][2]) < 1e-5 for index in loop):
                faces.append(loop)
                continue
            # these aren't flat, but they are convex
            middle = index_of(piece.centroid.coords[0])
            faces.extend([a, b, middle] for a, b in zip(loop, loop[1:] + loop[:1]))
        if not any(abs(vertex[2]) > 0.0001 for vertex in vertices):
            return None
        return close_slab(vertices, faces, np.array(vector, dtype=float))


def close_slab(vertices, faces, vector):
    """Add the top and the sides to the faces of the bottom"""
    count = len(vertices)
    edges = {edge for face in faces for edge in zip(face, face[1:] + face[:1])}
    result = [face[::-1] for face in faces]
    result += [[index + count for index in face] for face in faces]
    result += [
        [a, b, b + count, a + count] for a, b in sorted(edges) if (b, a) not in edges
    ]
    vertices = [*vertices, *(vertex + vector for vertex in vertices)]
    return [vertex.tolist() for vertex in vertices], result


def ridge_solid(profile, ends, sections):
    """Vertices and faces of a ridge that is higher at the ends. 'profile' is a list of
    2D points, 'ends' are functions for the distance along the ridge of each of these at
    the start and end, and 'sections' are pairs of distance and extra height. The first
    and last are the ends. The bottom of the profile stays where it is"""
    if not Polygon(profile).exterior.is_ccw:
        profile = profile[::-1]
    bottom = min(point[1] for point in profile)
    height = max(point[1] for point in profile) - bottom
    count = len(profile)
    vertices, faces = [], []
    for number, (distance, extra) in enumerate(sections):
        for point in profile:
            along = distance
            if number == 0:
                along = ends[0](point)
            elif number == len(sections) - 1:
                along = ends[1](point)
            stretch = extra * (point[1] - bottom) / height
            vertices.append([point[0], point[1] + stretch, along])
    for number in range(len(sections) - 1):
        first = number * count
        for index in range(count):
            a, b = first + index, first + (index + 1) % count
            # these are twisted if the ends are cut at an angle
            faces.append([a, b, b + count])
            faces.append([a, b + count, a + count])
    faces.append(list(range(count))[::-1])
    faces.append([index + count * (len(sections) - 1) for index in range(count)])
    return vertices, faces


def sweep_solid(profile, sections):
    """Vertices and faces of a solid with straight sides. 'profile' is a list of 2D
    points, and 'sections' are functions that give the 3D position of each of these"""
    if not Polygon(profile).exterior.is_ccw:
        profile = profile[::-1]
    count = len(profile)
    vertices = [
        [float(value) for value in section(point)]
        for section in sections
        for point in profile
    ]
    faces = []
    for number in range(len(sections) - 1):
        first = number * count
        for index in range(count):
            a, b = first + index, first + (index + 1) % count
            # these can be twisted
            faces.append([a, b, b + count])
            faces.append([a, b + count, a + count])
    last = count * (len(sections) - 1)
    faces.append(list(range(count))[::-1])
    faces.append([index + last for index in range(count)])
    return vertices, faces


def ridge_sections(start, end, rises, rise, curve):
    """Distances along a ridge from start to end, each with the extra height there.
    'rises' says which ends go up"""
    curve = min(curve, (end - start) / sum(rises)) if any(rises) else curve
    steps = ceil(curve / STEP)
    places = {start, end}
    for index in range(1, steps + 1):
        if rises[0]:
            places.add(start + curve * index / steps)
        if rises[1]:
            places.add(end - curve * index / steps)
    result = []
    for place in sorted(places):
        if result and place - result[-1][0] < 0.001:
            continue
        factors = [
            curve_factor(distance, curve)
            for distance, is_rising in zip((place - start, end - place), rises)
            if is_rising
        ]
        result.append((place, rise * max(factors, default=0.0)))
    # the last one has to be the end
    if len(result) > 1:
        result[-1] = (end, result[-1][1])
    return result


def eaves_of_outline(vertices, walls):
    """Eaves along the outline of a roof Face. 'walls' says for each edge if there is a
    wall below that the roof goes past, True, one that it stops at, False, or neither,
    None, as at a hip or valley"""
    area = sum(
        a[0] * b[1] - b[0] * a[1] for a, b in zip(vertices, vertices[1:] + vertices[:1])
    )
    if area < 0.0:
        # anti-clockwise from above
        vertices = vertices[::-1]
        walls = walls[::-1][1:] + walls[::-1][:1]
    count = len(vertices)

    def rises(index, corner, outwards):
        """Does the edge next to an eave make a corner there? 'outwards' is the
        direction of the eave beyond the corner"""
        if walls[index] is False:
            return False
        a, b = vertices[index], vertices[(index + 1) % count]
        vector = [b[0] - a[0], b[1] - a[1]]
        length = hypot(*vector)
        if length < 0.001:
            return False
        if walls[index]:
            # over a gable, but not where the wall steps out
            side = [vector[1], -vector[0]]
        else:
            # a hip carries on past the corner, a valley goes the other way
            side = vector if corner == "start" else [-vector[0], -vector[1]]
        return (side[0] * outwards[0] + side[1] * outwards[1]) / length > 0.1

    result = []
    for index in range(count):
        start, end = vertices[index], vertices[(index + 1) % count]
        length = hypot(end[0] - start[0], end[1] - start[1])
        if not walls[index] or length < 0.001 or abs(start[2] - end[2]) > 0.001:
            continue
        direction = [(end[0] - start[0]) / length, (end[1] - start[1]) / length]
        backwards = [-direction[0], -direction[1]]
        result.append(
            Eave(
                start,
                end,
                [
                    rises((index - 1) % count, "start", backwards),
                    rises((index + 1) % count, "end", direction),
                ],
            )
        )
    return result
