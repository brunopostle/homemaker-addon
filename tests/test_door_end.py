"""Interior doors stay at the same end of a wall whatever the direction of the wall"""

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from molior import Molior
from molior.rooms import document_to_faces_and_widgets

LIVING = [[0, 0], [6, 0], [6, 4], [0, 4]]
CIRCULATION = [[6, 0], [11, 0], [11, 4], [6, 4]]
BEDROOM = [[0, 4], [5, 4], [5, 9], [0, 9]]
KITCHEN = [[5, 4], [11, 4], [11, 9], [5, 9]]
ROOMS = [
    (LIVING, "living"),
    (CIRCULATION, "circulation"),
    (BEDROOM, "bedroom"),
    (KITCHEN, "kitchen"),
]
ANOTHER = ([[0, -4], [6, -4], [6, 0], [0, 0]], "bedroom")


def interior_doors(rooms):
    """Sorted centres of interior doors"""
    faces, widgets = document_to_faces_and_widgets(
        {
            "rooms": [
                {"vertices": vertices, "elevation": 0, "height": 3, "usage": usage}
                for vertices, usage in rooms
            ]
        }
    )
    molior_object = Molior.from_faces_and_widgets(faces=faces, widgets=widgets)
    molior_object.execute()
    doors = []
    for wall in molior_object.walls:
        if wall.name != "interior":
            continue
        for id_segment, openings in enumerate(wall.openings):
            for id_opening in range(len(openings)):
                start, end = wall.opening_coor(id_segment, id_opening)
                doors.append(
                    (
                        round((start[0] + end[0]) / 2, 3),
                        round((start[1] + end[1]) / 2, 3),
                    )
                )
    return sorted(doors)


@pytest.mark.parametrize(
    "rooms",
    [
        ROOMS,
        ROOMS[::-1],
        [(vertices[::-1], usage) for vertices, usage in ROOMS],
        [(vertices[2:] + vertices[:2], usage) for vertices, usage in ROOMS],
        [ANOTHER] + ROOMS,
    ],
    ids=["as drawn", "reordered", "clockwise", "another corner first", "another room"],
)
def test_interior_doors_stay_put(rooms):
    # south end of the wall at x=6, west end of the wall at y=4
    assert interior_doors(rooms) == [(6.0, 0.9), (6.9, 4.0)]
