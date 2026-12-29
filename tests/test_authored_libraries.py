"""Profiles in the libraries drawn by the scripts in authoring/"""

import os

import ifcopenshell
import pytest
from shapely import Polygon

SHARE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "share"))


def polygon(curve):
    if curve.is_a("IfcIndexedPolyCurve"):
        return Polygon(curve.Points.CoordList)
    return Polygon([point.Coordinates for point in curve.Points])


@pytest.mark.parametrize("style", ["sheffield", "almunecar", "foxhouse", "jeonju"])
def test_holes_do_not_touch_the_outline(style):
    """Some viewers fill in a hole that does, an open door frame looks solid"""
    library = ifcopenshell.open(os.path.join(SHARE, style, "library.ifc"))
    profiles = library.by_type("IfcArbitraryClosedProfileDef")
    assert profiles
    for profile in profiles:
        outline = polygon(profile.OuterCurve)
        assert outline.is_valid, profile
        for curve in getattr(profile, "InnerCurves", None) or []:
            assert outline.contains_properly(polygon(curve)), profile
