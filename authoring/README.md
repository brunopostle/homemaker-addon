# Authoring a style

A style is a folder in `share/`: rules in `.yml` files, and the IFC Types that they
name in `library.ifc`. These scripts draw the library, so that it can be reviewed and
changed as text. They need `ifcmcp`.

1. Write a schedule: a table of each element of the form language, and the trace,
   hull, opening family or Type that draws it, or that it can't be expressed yet. It
   goes in the README of the style with the sources, see `share/sheffield/README.md`.
2. Draw the Types in `authoring/STYLE.py`, using the helpers in `common.py`.
3. `python3 authoring/author.py STYLE` writes `share/STYLE/library.ifc`. The result
   is always the same for the same scripts, GlobalIds included. A Type's GlobalId
   depends on its class and name. `*.ifc` is in `.gitignore`, so a new library needs
   `git add -f`.
4. Write the rules. The base style has the construction, subfolders have variants for
   individual walls: `STYLE-street`, `STYLE-blank` for party walls, `STYLE-works`,
   `STYLE-stack` for walls with a chimney.
   Style names have to be unique. A Type can replace one of the default style by having
   the same name.
5. `python3 authoring/examples.py STYLE OUTPUT_DIR` builds a terrace, courtyard,
   gabled house, porch, gallery, patio, shop, a house with chimney stacks
   and a hanok, with pictures, and lists missing Types. Run it for `default` too, to compare.

Things to know:

- Something modelled by hand can be copied from an IFC file in this folder, the path is
  `HERE`, see `foxhouse.py`.
- Give materials names that are only used in this style, a material is found by name
  when a Type is copied to a building.
- A Type that isn't in any library is created empty without a warning. The tests and
  `examples.py` look for these.
- Walls thicker than the usual 0.33m need more than a Type: the `offset` of walls and
  hulls, `extension` and `inner` of traces and the mouldings all follow the outside
  face, see `share/almunecar/traces.yml`.
- Extrusions need a Type with a Material Profile Set.
- `add_stair()` draws the three Types of a stair, see `share/README.md`.
- An opening is a rectangle unless the Type has a `Profile` representation.
