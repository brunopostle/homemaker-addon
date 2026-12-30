#!/usr/bin/python3

import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from molior.style import Style


def test_style_initialization():
    """Test the Style class initialization and basic properties"""
    mystyle = Style()

    # Check default style
    assert "default" in mystyle.data
    assert len(mystyle.data["default"]["ancestors"]) == 0

    # Check courtyard style
    assert "courtyard" in mystyle.data
    assert len(mystyle.data["courtyard"]["ancestors"]) == 1

    # Check fancy style
    assert "fancy" in mystyle.data

    # Test get method
    fancy = mystyle.get("fancy")
    assert "traces" in fancy

    default = mystyle.get("default")
    mystyle.get("courtyard")  # Ensure this doesn't raise an exception

    # Test fallback to default when style not found
    default2 = mystyle.get("nonsuch")
    assert default == default2


def test_style_types_are_in_libraries():
    """A Type missing from the libraries is created empty, without any warning"""
    mystyle = Style()
    missing = []
    for stylename in mystyle.data:
        config = mystyle.get(stylename)
        for section in ("traces", "hulls"):
            for name, item in config[section].items():
                if "typename" not in item or item.get("condition") == "noop":
                    continue
                ifc_type = item.get("ifc", "IfcBuildingElementProxy") + "Type"
                element = mystyle.get_from_library(
                    stylename, ifc_type, item["typename"]
                )[2]
                if element is None:
                    missing.append([stylename, name, ifc_type, item["typename"]])
        for name, item in config["hulls"].items():
            if item.get("post_typename") and item.get("condition") != "noop":
                found = mystyle.get_from_library(
                    stylename,
                    item.get("post_ifc", "IfcMember") + "Type",
                    item["post_typename"],
                )
                if found[2] is None:
                    missing.append([stylename, name, item["post_typename"]])
        for name, item in config["traces"].items():
            if "class" not in item or item["class"] != "Stair":
                continue
            if item.get("condition") == "noop":
                continue
            for ifc_type, key, typename in (
                ("IfcStairFlightType", "flight_typename", "stair-flight"),
                ("IfcSlabType", "landing_typename", "stair-landing"),
                ("IfcRailingType", "railing_typename", "stair-railing"),
            ):
                typename = item.get(key, typename)
                if mystyle.get_from_library(stylename, ifc_type, typename)[2] is None:
                    missing.append([stylename, name, ifc_type, typename])
    assert missing == []
