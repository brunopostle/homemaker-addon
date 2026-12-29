import math
from math import sqrt, pi, atan, cos, sin, hypot
import numpy as np
import shapely
from ifcopenshell.util.placement import a2p


# FIXME doesn't seem to be in use
def matrix_transform(theta, coor):
    """A transform matrix from a rotation in the XY plane and an XYZ shift"""
    return np.array(
        [
            [cos(theta), 0 - sin(theta), 0.0, coor[0]],
            [sin(theta), cos(theta), 0.0, coor[1]],
            [0.0, 0.0, 1.0, coor[2]],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def matrix_align(A, B):
    """A transform matrix that moves to A and 2D rotates to align the X axis to B"""
    v = normalise_2d(subtract_2d(B, A))
    return np.array(
        [
            [v[0], 0 - v[1], 0.0, A[0]],
            [v[1], v[0], 0.0, A[1]],
            [0.0, 0.0, 1.0, A[2]],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def transform(matrix, A):
    """Transform a 2d or 3d vector using a 4x4 matrix"""
    if len(A) == 3:
        vertex = np.array([[*A, 1.0]]).T
        result = matrix @ vertex
        return result.T.tolist()[0][:3]
    elif len(A) == 2:
        vertex = np.array([[*A, 0.0, 1.0]]).T
        result = matrix @ vertex
        return result.T.tolist()[0][:2]


def map_to_2d(vertices, normal_vector):
    """Transform 3d nodes and their normal to 2d nodes, a return matrix and a vertical vector"""
    # First node should have lowest Z
    elevation_local = None
    for vertex_id in range(len(vertices)):
        if elevation_local is None or vertices[vertex_id][2] < elevation_local:
            elevation_local = vertices[vertex_id][2]
            id_lowest = vertex_id
    vertices = [
        vertices[index - len(vertices) + id_lowest] for index in range(len(vertices))
    ]

    # coordinates need to be vertical in 4 high matrix
    nodes_3d = np.array([[*vertex, 1.0] for vertex in vertices]).T

    # normal has to be a 1x4 matrix
    normal = [[normal_vector[0]], [normal_vector[1]], [normal_vector[2]], [1.0]]

    # rotate around z axis
    if normal_vector[2] > 0.99999:
        normal_z = [0.0, -1.0]
    else:
        normal_z = normalise_2d([normal[0][0], normal[1][0]])
    z_rot_mat = np.array(
        [
            [0 - normal_z[1], 0 - normal_z[0], 0.0, 0.0],
            [normal_z[0], 0 - normal_z[1], 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )
    z_rot_inv = np.linalg.inv(z_rot_mat)

    # rotate around x axis
    normal_x = z_rot_inv @ normal
    x_rot_mat = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, normal_x[2][0], normal_x[1][0], 0.0],
            [0.0, 0 - normal_x[1][0], normal_x[2][0], 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )
    x_rot_inv = np.linalg.inv(x_rot_mat)

    # combined rotation and rotation
    zx_rot_inv = x_rot_inv @ z_rot_inv

    # face rotated to horizontal, but not necessarily z=0
    nodes_2d_tmp = zx_rot_inv @ nodes_3d

    # shift to origin
    origin_matrix = np.array(
        [
            [1.0, 0.0, 0.0, 0 - nodes_2d_tmp[0][0]],
            [0.0, 1.0, 0.0, 0 - nodes_2d_tmp[1][0]],
            [0.0, 0.0, 1.0, 0 - nodes_2d_tmp[2][0]],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )

    # combined rotation, rotation and shift
    combined_inv = origin_matrix @ zx_rot_inv
    combined = np.linalg.inv(combined_inv)

    # outline of roof shifted and rotated to z=0 plane
    nodes_2d = [
        [float(node[0]), float(node[1])]
        for node in np.transpose(combined_inv @ nodes_3d)
    ]

    return nodes_2d, combined, [normal_x[0][0], normal_x[1][0], normal_x[2][0]]


def map_to_2d_simple(vertices, normal):
    """Transform 3d nodes and their normal to 2d nodes and a return matrix"""
    vertices = list(vertices)
    if dot_product_3d(normal, normal_by_perimeter(vertices)) < 0.0:
        vertices.reverse()
    xvector = normalise_3d(subtract_3d(vertices[1], vertices[0]))
    matrix = a2p(vertices[0], normal, xvector)
    inverse = np.linalg.inv(matrix)
    nodes_2d = [transform(inverse, node3d)[0:2] for node3d in vertices]
    return nodes_2d, matrix


def normal_by_perimeter(vertices):
    """assuming set of vertices represent a planar face, calculate normal"""
    for index in range(len(vertices)):
        vector_a = normalise_3d(subtract_3d(vertices[index - 1], vertices[index - 2]))
        vector_b = normalise_3d(subtract_3d(vertices[index], vertices[index - 1]))
        if dot_product_3d(vector_a, vector_b) < 0.99:
            return x_product_3d(vector_a, vector_b)


def inset_path(vertices, inset=0.0):
    """insets an anticlockwise path"""
    if inset:
        polygon = shapely.Polygon(vertices)
        return list(polygon.buffer(-inset, join_style="mitre").exterior.coords)[:-1]
    return vertices


def offset_edges(points, distances):
    """Move each edge of a 2D polygon outwards by its own distance, the first edge is
    from the first point to the second"""
    area = sum(
        a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])
    )
    sign = 1.0 if area > 0.0 else -1.0
    lines = []
    for index, distance in enumerate(distances):
        a, b = points[index], points[(index + 1) % len(points)]
        direction = normalise_2d(subtract_2d(b, a))
        shift = [sign * distance * direction[1], -sign * distance * direction[0]]
        lines.append((add_2d(a, shift), add_2d(b, shift), direction))
    result = []
    for index in range(len(points)):
        before, after = lines[index - 1], lines[index]
        cross = before[2][0] * after[2][1] - before[2][1] * after[2][0]
        if abs(cross) > 0.0001:
            # where the moved edges cross
            gap = subtract_2d(after[0], before[0])
            along = (gap[0] * after[2][1] - gap[1] * after[2][0]) / cross
            result.append(add_2d(before[0], scale_2d(along, before[2])))
            continue
        result.append(before[1])
        if distance_2d(before[1], after[0]) > 0.0001:
            result.append(after[0])
    return result


def bay_count(length, size):
    """How many equal bays are nearest to this size"""
    if size <= 0.0:
        return 1
    return max(1, int(length / size + 0.5))


def add_2d(A, B):
    result = np.array(A[:2]) + np.array(B[:2])
    return result.tolist()


def angle_2d(A, B):
    if A[0] == B[0] and A[1] <= B[1]:
        return pi / 2
    if A[0] == B[0] and A[1] > B[1]:
        return pi / -2
    radians = atan((B[1] - A[1]) / (B[0] - A[0]))
    if B[0] < A[0]:
        radians += pi
    return radians


def distance_2d(A, B):
    return float(np.linalg.norm(np.array(A[:2]) - np.array(B[:2])))


def arch_outline(width, height, rise=0.0, segments=16):
    """2D outline of an opening with a round or segmental head, 'rise' is the height
    of the curve, half the width is a semicircle"""
    outline = [[0.0, 0.0], [width, 0.0]]
    if rise <= 0.0:
        return outline + [[width, height], [0.0, height]]
    rise = min(rise, width / 2)
    radius = (width * width / 4 + rise * rise) / (2 * rise)
    angle = math.asin(min(1.0, width / 2 / radius))
    for i in range(segments + 1):
        a = angle * (1.0 - 2.0 * i / segments)
        outline.append(
            [
                width / 2 + radius * math.sin(a),
                height - radius + radius * math.cos(a),
            ]
        )
    return outline


def line_intersection(line_0, line_1):
    if line_0["a"] == line_1["a"]:
        return None
    x = (line_1["b"] - line_0["b"]) / (line_0["a"] - line_1["a"])
    # an almost vertical line has a huge gradient, the other is more accurate
    flatter = min(line_0, line_1, key=lambda line: abs(line["a"]))
    y = (flatter["a"] * x) + flatter["b"]
    return [x, y]


def normalise_2d(A):
    A = np.array(A[:2])
    length = np.linalg.norm(A)
    result = np.array([1.0, 0.0]) if length == 0.0 else A / length
    return result.tolist()


def points_2line(A, B):
    vector = subtract_2d(B, A)
    if vector[0] == 0.0:
        vector[0] = 0.00000000001
    a = vector[1] / vector[0]
    b = A[1] - (A[0] * a)
    return {"a": a, "b": b}


def scale_2d(A, B):
    if isinstance(A, list):
        result = np.array(A[:2]) * B
    else:
        result = np.array(B[:2]) * A
    return result.tolist()


def subtract_2d(A, B):
    result = np.array(A[:2]) - np.array(B[:2])
    return result.tolist()


def x_product_3d(A, B):
    result = np.cross(np.array(A), np.array(B))
    return normalise_3d(result.tolist())


def dot_product_3d(A, B):
    return float(np.dot(np.array(A), np.array(B)))


def normalise_3d(A):
    A = np.array(A)
    magnitude = np.linalg.norm(A)
    result = np.array([1.0, 0.0, 0.0]) if magnitude == 0.0 else A / magnitude
    return result.tolist()


def magnitude_3d(A):
    return float(np.linalg.norm(np.array(A)))


def scale_3d(A, B):
    if isinstance(A, list):
        result = np.array(A) * B
    else:
        result = np.array(B) * A
    return result.tolist()


def subtract_3d(A, B):
    result = np.array(A) - np.array(B)
    return result.tolist()


def add_3d(A, B):
    result = np.array(A) + np.array(B)
    return result.tolist()


def distance_3d(A, B):
    return float(np.linalg.norm(np.array(A) - np.array(B)))


def polygon_area_3d(vertices):
    """Area of a flat polygon in any direction"""
    total = np.zeros(3)
    for index, vertex in enumerate(vertices):
        total += np.cross(vertices[index - 1], vertex)
    return float(np.linalg.norm(total)) / 2


def point_on_segment(point, start, end, tolerance=0.001):
    """Does this 3D point lie on this line segment, including the ends?"""
    vector = subtract_3d(end, start)
    length = magnitude_3d(vector)
    if length < tolerance:
        return distance_3d(point, start) < tolerance
    along = dot_product_3d(subtract_3d(point, start), vector) / length
    along = max(0.0, min(length, along))
    nearest = add_3d(start, scale_3d(vector, along / length))
    return distance_3d(point, nearest) < tolerance


def line_crossing_2d(start, end, edge_start, edge_end, tolerance=0.001):
    """Point in plan where the line through start and end crosses an edge, None if
    they are parallel or it misses the edge"""
    vector = subtract_2d(end[0:2], start[0:2])
    edge = subtract_2d(edge_end[0:2], edge_start[0:2])
    offset = subtract_2d(edge_start[0:2], start[0:2])
    length = hypot(*edge)
    denominator = vector[0] * edge[1] - vector[1] * edge[0]
    if abs(denominator) < 1e-6 * length * hypot(*vector):
        return None
    along = (offset[0] * vector[1] - offset[1] * vector[0]) / denominator
    if not -tolerance < along * length < length + tolerance:
        return None
    return add_2d(edge_start[0:2], scale_2d(along, edge))


def overlap_2d(start, end, edge_start, edge_end):
    """Length in plan of the part of an edge that is beside a line segment, zero or
    less if the segment is beyond the edge"""
    direction = normalise_2d(subtract_2d(edge_end[0:2], edge_start[0:2]))
    length = distance_2d(edge_start[0:2], edge_end[0:2])
    along = []
    for point in (start, end):
        offset = subtract_2d(point[0:2], edge_start[0:2])
        along.append(offset[0] * direction[0] + offset[1] * direction[1])
    return min(max(along), length) - max(min(along), 0.0)


def distance_to_line_2d(point, start, end):
    """Distance in plan from a point to the line through start and end"""
    direction = normalise_2d(subtract_2d(end[0:2], start[0:2]))
    offset = subtract_2d(point[0:2], start[0:2])
    return abs(offset[0] * direction[1] - offset[1] * direction[0])
