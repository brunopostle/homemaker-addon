#!/usr/bin/python3
"""Draw the library.ifc of a style, e.g. 'python3 authoring/author.py sheffield'

Runs common.py and <style>.py in an ifcmcp session. The result only depends on these
scripts, so change them and run this again rather than editing the library. *.ifc is
in .gitignore, a new library needs 'git add -f'.
"""

import os
import sys

from ifcmcp.core import IfcSession

HERE = os.path.dirname(os.path.abspath(__file__))


def author(name, path):
    session = IfcSession(allow_execute=True)
    session.ifc_new("IFC4")
    code = f"HERE = {HERE!r}\n"
    for script in ("common", name):
        with open(os.path.join(HERE, script + ".py")) as handle:
            code += handle.read() + "\n"
    result = session.ifc_execute(code)
    if not result["ok"]:
        raise SystemExit(result["error"])
    print(session.ifc_validate())
    session.ifc_save(path)
    # nothing in the header that changes from one run to the next
    with open(path) as handle:
        lines = handle.readlines()
    with open(path, "w") as handle:
        for line in lines:
            if line.startswith("FILE_NAME("):
                line = f"FILE_NAME('{name}/library.ifc','2026-01-01T00:00:00',(''),(''),'IfcOpenShell','homemaker','');\n"
            handle.write(line)
    print(path, os.path.getsize(path) // 1024, "KiB")


if __name__ == "__main__":
    style = sys.argv[1]
    author(style, os.path.join(HERE, "..", "share", style, "library.ifc"))
