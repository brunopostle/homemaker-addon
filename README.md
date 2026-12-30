# Homemaker add-on

*Design buildings the pointy-clicky way*

## About

[Homemaker](https://github.com/brunopostle/homemaker-addon) automates the
tedious work of designing buildings.  Indicate with simple geometry where you
want walls, floors and roofs, and the software figures out what building
elements are needed.  The result is an industry-standard IFC (BIM) model,
suitable for taking a project towards construction.

![A blender mesh where walls and floors are drawn as simple faces](docs/example-mesh.png)<br>
*A blender mesh where walls and floors are drawn as simple faces*

![An IFC model generated from these simple faces](docs/example-ifc.png)<br>
*An IFC model generated from these simple faces with a single click*

![A Korean timber-framed house with a curved tiled roof](docs/example-jeonju.png)<br>
*A Korean timber-framed house generated with the `jeonju` style*

The software is a general Python library for turning 3D geometry and style
definitions into IFC building models.  It is provided as a Blender add-on, a
standalone web application, and a command-line tool.

## Features

**Geometry analysis**
- Accepts any geometry where faces overlap enough to enclose rooms; walls must
  be vertical and floors horizontal, that is the only assumption.
- Analyses the topology of the input to identify rooms (cells), determine
  which walls are external or internal, find corners, open edges, and classify
  roof geometry as ridge, hip, valley or verge.
- Pitched roofs are supported: draw sloping faces above the rooms and
  Homemaker generates rafters, purlins, ridge tiles, hip tiles, valley and
  verge trims, eaves and barge boards.

**Building elements**
- **Walls** — with windows and doors sized and positioned according to room
  type and style rules.
- **Floors** and ceilings with structural joists.
- **Pitched roofs** — hips, valleys, verges, ridges, eaves with gutters and
  barge boards; curved eaves and ridges (Jeonju style).
- **Chimney stacks** — on a ridge, in a side wall, or in a yard.
- **Quoins** — dressed stone corners on external walls.
- **Stairs** — winding around the perimeter of a stair cell.
- **Timber frames** — posts, main beams and purlins.
- **Extrusions, grillage and repeat elements** — for colonnades, arcades and
  pattern elements.
- **Structural model** — IFC Structural Model data with connections for
  analysis.
- **Space boundaries** — 2nd Level Space Boundaries for thermal analysis.

**Style system**
- Inheritable style definitions in YAML, stored in `share/`.  Substyles
  extend a parent, so only the differences need stating.
- Per-face style assignment: a party wall can carry `blank` while the rest of
  a room keeps its main style.
- Opening rules control window and door types by room usage, wall orientation
  and storey.  Alternate windows, arcades, gates and entrance doors are
  supported.

**Built-in styles**

| Style | Character |
|---|---|
| `default` | Brick walls, flat roof |
| `blank` | No openings, used for party walls |
| `simple` | Render, pitched roof |
| `fancy` | Dressed stone |
| `foxhouse` | Gritstone, stone-slate roof, leaded lights |
| `sheffield` | Red brick, sash windows, workshop casements |
| `halifax` | Stone with Yorkshire sliding sashes |
| `almunecar` | Limewashed Andalusian masonry, rejas, arcades |
| `jeonju` | Korean hanok timber frame, curved eaves |
| `briartown` | small American timber-framed cottages, with four sub-styles: `briartown-berkeley`, `briartown-boomerang`, `briartown-grant` and `briartown-raleigh` |
| `courtyard` | Courtyard house variants (street, blank) |
| `cinema` | Large-span concrete frame |
| `framing` | Exposed timber frame |
| `plate` | Steel plates, for structural mesh analysis |
| `nonplanar` | Triangulated arbitrary geometry |

**Standard compliance**

Fully compliant IFC4 output via IfcOpenShell.  Models open in Bonsai BIM,
FreeCAD, Revit, Archicad and other BIM platforms.

## Platforms

### Blender add-on

The classic interface.  Draw overlapping faces in Blender, assign materials
to choose styles, place widget objects to name room usages, then click
*Homemaker* to generate and open the IFC model in Bonsai BIM.

### Web application

A standalone browser-based room editor with live IFC preview.  Draw
quadrilateral rooms on a plan, set styles and usages, and the IFC model
regenerates automatically in the background.  No Blender required.

```bash
# Docker (recommended):
docker build -f web/Dockerfile -t homemaker-web .
docker run -p 8000:8000 homemaker-web
# Open http://localhost:8000

# Local development:
pip install -e .
pip install -r web/requirements.txt
cd web && uvicorn server:app --reload --port 8000
```

See [web/README.md](web/README.md) for the full HTTP API, deployment guide
(systemd + nginx), and editor controls.

### Command-line tool

Convert a saved rooms document to IFC without a server or browser:

```bash
rooms2ifc.py rooms.json building.ifc
```

`rooms.json` is the file saved by the web editor.  It can also be written by
hand or generated by another tool; see [web/README.md](web/README.md) for the
document format.

## Documentation

[Homemaker reference and API documentation](https://homemaker-addon.readthedocs.io)

The [GitHub wiki](https://github.com/brunopostle/homemaker-addon/wiki) has
HOWTO documentation.

## Installation

Download an installer for your system from the
[GitHub Releases page](https://github.com/brunopostle/homemaker-addon/releases).
Installers contain everything needed to run the add-on on a Blender/Bonsai BIM
installation.

### Manual installation

Dependencies:

- [topologic_core](https://github.com/wassimj/Topologic) — Python bindings to
  TopologicCore (C++, requires OpenCASCADE).
- [Bonsai BIM](https://bonsaibim.org/) — Blender add-on (Blender interface only).
- [IfcOpenShell](https://ifcopenshell.org/) — IFC read/write.
- [pyyaml](https://pyyaml.org/), [numpy](https://numpy.org/),
  [shapely](https://shapely.readthedocs.io/) — Python libraries.

The web application additionally needs
[FastAPI](https://fastapi.tiangolo.com/) and
[uvicorn](https://www.uvicorn.org/); see `web/requirements.txt`.

## Roadmap

- **Pattern Languages.**  The original
  [Homemaker evolutionary design tool](https://bitbucket.org/brunopostle/urb/wiki/Home)
  showed that Pattern Languages form a complete theory of architecture.  The
  high-level topological model in this library is well suited for pattern
  assessment; implementing patterns as continuous design feedback is a priority.

- **More platforms.**  The web application shows the library is not tied to
  Blender.  FreeCAD is an obvious next target.  The only dependency preventing
  the entire pipeline from running in the browser is `topologic_core`; a WASM
  build would allow fully offline use.

- **Costing, carbon and life-cycle analysis.**  IFC can carry detailed
  quantities, costs and scheduling; the library should make this easy.

- **Extended style system.**  The inheritable YAML style system is a solid
  foundation; more pattern-aware rules, parametric opening layouts and
  environmental guidance are natural next steps.

- **Put architecture back in people's hands.**

## About

This software stands on the shoulders of Topologic, Bonsai BIM and
IfcOpenShell.

The homemaker-addon is a Python port of the Homemaker
[Topologise Blender add-on](https://bitbucket.org/brunopostle/urb/src/master/blender/topologise.py).

Copyright 2022-26, Bruno Postle <bruno@postle.net>  
License: GPL-3-or-later  
3D/2D asset and style files bundled with this software are additionally licensed CC0-1.0
