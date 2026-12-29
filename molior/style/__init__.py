"""A folder tree of inheritable style definitions and resources

A 'style' is defined by a collection of YAML configuration files and other file
resources in a folder.  This module provides methods for accessing this data.

Alternative styles are accessed by a stylename, each represented by a subfolder
that inherits data and resources from all parent folders.  For example, a style
named 'thin' may be found in a folder named ${share_dir}/rustic/wood/thin; any
query for 'thin' data not found in this folder will be sought in
${share_dir}/rustic/wood; failing that it will be sought in
${share_dir}/rustic, and finally in ${share_dir} itself.

Note that styles are accessed by their short stylename _not_ the path, this
allows inheritance to be defined entirely by rearrangement of the configuration
data.  This also means that there may only be one folder called 'thin' in the
folder tree, all others will be ignored.

"""

import os
import re
import yaml
import copy
import json
import inspect
import ifcopenshell

# the same thing but several times faster, PyYAML may be built without it
SafeLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class Style:
    """Inheritable style definitions and resources"""

    def __init__(self, args=None):
        """Read all the data in ${share_dir} and sub-folders, collect names of
        non-YAML files. Default location is a folder called 'share' installed with this
        module, or pass an absolute path in the 'share_dir' parameter to indicate a
        different collection of styles."""
        if args is None:
            args = {}
        self.share_dir = "share"
        self.data = {"default": {"ancestors": [], "traces": {}, "hulls": {}}}
        self.files = {}
        self.libraries = {}
        for arg in args:
            self.__dict__[arg] = args[arg]

        if not os.path.isabs(self.share_dir):
            path_caller = inspect.stack()[1].filename
            # called by the homemaker add-on
            if re.match("__init__.py$", path_caller):
                self.share_dir = os.path.abspath(
                    os.path.join(os.path.dirname(path_caller), self.share_dir)
                )
            # called by test script
            else:
                self.share_dir = os.path.abspath(
                    os.path.join(os.path.dirname(path_caller), "..", self.share_dir)
                )
        self.share_dir = os.path.normpath(self.share_dir)
        # share_dir should now be an absolute path
        # slurp all the yaml data under share_dir
        for root, dirs, files in os.walk(self.share_dir):
            for name in files:
                prefix, ext = os.path.splitext(name)
                relpath = os.path.relpath(root, self.share_dir)
                ancestors = list(reversed(relpath.split(os.sep)))
                if not relpath == ".":
                    ancestors.append("default")
                stylename = ancestors.pop(0)
                if stylename == ".":
                    stylename = "default"

                if stylename not in self.data:
                    self.data[stylename] = {}
                if stylename not in self.files:
                    self.files[stylename] = {}
                if stylename not in self.libraries:
                    self.libraries[stylename] = {}
                if ext == ".yml":
                    fh = open(os.path.join(root, name), "rb")
                    data = yaml.load(fh.read(), Loader=SafeLoader)
                    fh.close()

                    self.data[stylename][prefix] = data
                    self.data[stylename]["ancestors"] = ancestors
                elif ext == ".json":
                    with open(os.path.join(root, name)) as fh:
                        data = json.load(fh)

                    self.data[stylename][prefix] = data
                    self.data[stylename]["ancestors"] = ancestors
                elif ext == ".ifc":
                    self.libraries[stylename][prefix] = {
                        "path": os.path.join(root, name),
                        "file": None,
                    }
                else:
                    self.files[stylename][name] = os.path.join(root, name)

    def get(self, stylename):
        """retrieves a flattened style definition with ancestors filling in the gaps"""
        if stylename not in self.data:
            return self.get("default")
        mydata = copy.deepcopy(self.data[stylename])
        if len(mydata["ancestors"]) == 0:
            return mydata
        ancestor = self.get(mydata["ancestors"][0])
        for key in ancestor:
            if not key == "ancestors":
                if key in mydata:
                    ancestor[key].update(mydata[key])
        return ancestor

    def has_openings(self, stylename):
        """Do outside walls in this style have windows and doors? a party wall
        doesn't"""
        return any(
            trace.get("condition") == "external"
            and "do_populate_exterior_openings" in trace
            for trace in self.get(stylename or "default")["traces"].values()
        )

    def is_party_wall(self, stylename):
        """Is an outside wall in this style shared with the building next door?"""
        return any(
            trace.get("condition") == "external" and trace.get("party_wall")
            for trace in self.get(stylename or "default")["traces"].values()
        )

    def is_front(self, stylename):
        """Are walls in this style the front of the building? The entrance goes
        here rather than in other outside walls, if the 'house entrance' rule has
        'front: true'"""
        rule = self.get(stylename or "default")["openings"].get("house entrance", {})
        return bool(rule.get("front")) and self.has_openings(stylename)

    def open_walls(self, stylename):
        """Traces that draw a wall in the open side of an 'outside' Cell"""
        return [
            trace
            for trace in self.get(stylename or "default")["traces"].values()
            if trace.get("condition") == "open"
            and trace.get("class") == "Wall"
            and trace.get("ifc") != "IfcVirtualElement"
        ]

    def is_walled(self, stylename):
        """Is there a wall in the open side of an 'outside' Cell? it may have arches"""
        return bool(self.open_walls(stylename))

    def is_enclosing(self, stylename):
        """Is there a solid wall in the open side of an 'outside' Cell? as with a party
        wall, or a wall on the street, rather than columns or arches"""
        return any(
            trace.get("party_wall") or self.is_front(stylename)
            for trace in self.open_walls(stylename)
        )

    def get_from_library(self, stylename, ifc_class, name):
        """retrieves from Project Libraries in stylename folder or ancestors as necessary"""
        if stylename not in self.libraries:
            return self.get_from_library("default", ifc_class, name)

        # look in all IFC files in this folder
        for prefix in self.libraries[stylename]:
            library = self.libraries[stylename][prefix]
            # load and cache ifc libraries if not loaded
            if library["file"] is None:
                library["file"] = ifcopenshell.open(library["path"])
            for item in library["file"].by_type(ifc_class):
                if item.Name == name:
                    return (stylename, library["file"], item)

        if len(self.data[stylename]["ancestors"]) == 0:
            return (None, None, None)

        # try ancestor
        return self.get_from_library(
            self.data[stylename]["ancestors"][0], ifc_class, name
        )
