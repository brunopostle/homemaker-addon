Usage
=====

Quickstart
~~~~~~~~~~

The Homemaker add-on puts two new functions in the Blender *Object* menu:
*Topologise* and *Homemaker*.

To see the add-on in action, select the default Blender scene cube and run
*Object > Homemaker*.  After a couple of seconds, the cube has been replaced by
a Bonsai IFC project with a single building.  This building is tiny, it
consists of one room two metres wide, with a two metre floor to ceiling height
- this is because the default Blender cube is two metres across.  Note that the
base of the cube has been turned into an IFC Floor, there is an IFC Footing
around the perimeter of the base, the vertical faces have become IFC Walls with
IFC Window openings, etc..  This is a complete IFC model that can be further
edited in Native IFC software such as Bonsai BIM, saved as an IFC file and
transferred to other IFC capable software.

Press *Ctrl-Z* to undo, this returns the original cube, scale it a bit to a
more reasonable size for a room, ie. scale of 1.5 will make the cube three metres
across and three metres high.  Run Homemaker again and as expected the building
is bigger, this time with taller walls and windows.

What happened?
~~~~~~~~~~~~~~

What is happening here is that the *Topologic* library is used to identify all
the enclosed cells in the mesh, in this case there is only one, everything that
doesn't enclose a cell is discarded, and the resulting geometry is a *Topologic
CellComplex*.  This *CellComplex* is then analysed by Homemaker, generating an
IFC model with building elements defined by the default *style*.  Other
*styles* are available, and these can be created, modified and copied to
produce exactly the building you need.

This *CellComplex* is interesting in its own right, so there is an *Object >
Topologise* function that, instead of creating an IFC model, discovers the
*CellComplex* in the mesh and gives you this as a new mesh.  Running
*Topologise* on a cube will just give you a new identical cube, but it becomes
useful for discovering *CellComplexes* inside more complex meshes where faces
overlap but don't connect at vertices.

Designing your building
~~~~~~~~~~~~~~~~~~~~~~~

Homemaker assumes that floors are horizontal and walls are vertical, anything
else is 'roof', 'vault', or 'soffit' depending on if there are rooms below or
above.  A room has a floor and walls all the way around the perimeter, so an
attic room can have sloping ceilings, but they need to meet vertical walls.
Any space that doesn't have a horizontal floor connected to vertical walls will
be assigned a space usage of 'void'.  Floor-to-floor heights can be whatever
you like, and floors don't have to run through the building, so you can have
double height spaces, split-level etc..

By default Homemaker assumes that all rooms are 'living' rooms, so they get
windows and internal connecting doors.  There are several space types: living,
kitchen, circulation, stair, toilet, bedroom, utility, retail, sahn and
outside.  These primarily control which door and window configuration gets
used: retail on the ground floor can get a series of shop fronts, no doors are
created between kitchens and toilets, and so on.  There are two special space
types: 'outside' and 'sahn'.  An 'outside' Cell is a yard or patio — open to
the sky if every side has a room or a solid wall.  'Sahn' is an outside space
type treated as internal circulation, such as a private courtyard in a riad.

By default every space in your model has a 'living' usage, so you get windows,
doors between rooms, but no external doors.  You can manually assign usages by
placing new Blender objects (such as a new cube) in each of the spaces: give
the new object the name 'retail' (or 'retail.001' etc..) and the space becomes
a room with this type when you run the *Homemaker* function.  If you forget to
name, or mis-spell this placeholder you will get a very small cube-shaped
building inside your main building :).  Running the *Topologise* function on a
mesh will generate these widgets/placeholders for you as a floating vertex,
just rename them to whatever room type you need, select everything and run
*Homemaker*.

Pitched roofs
~~~~~~~~~~~~~

Draw sloping faces above the rooms to get a pitched roof.  Homemaker analyses
the geometry to identify ridges, hips, valleys, verges and eaves, then
generates the appropriate building elements: rafters, purlins, ridge tiles,
hip tiles, valley and verge trims, eaves with gutters and barge boards.

Attic rooms are supported: draw vertical walls meeting the sloping ceiling faces
above the floor below.

Building Styles
~~~~~~~~~~~~~~~

You assign styles by assigning Blender materials to faces in the Blender
object.  Styles control wall thickness, openings, windows, doors, structural
members, decoration, repeating items, and nested repeating items (like
railings with intermediate posts).  The styles shipped with the add-on are:

- **default** — brick walls, flat roof
- **blank** — no openings, for party walls
- **simple** — rendered walls, pitched roof
- **fancy** — dressed stone
- **foxhouse** — gritstone, stone-slate roof, leaded lights
- **sheffield** — red brick, sash windows and workshop casements
- **halifax** — stone, Yorkshire sliding sashes (with *rustic* and *tuscan* substyles)
- **almunecar** — limewashed Andalusian masonry, rejas and arcades
- **jeonju** — Korean hanok timber frame with curved eaves
- **courtyard** — courtyard house (with *street* and *blank* wall variants)
- **cinema** — large-span concrete frame
- **framing** — exposed timber frame
- **plate** — steel plates for structural mesh analysis
- **nonplanar** — triangulated arbitrary geometry

Editing and creating styles is documented in :doc:`user reference <reference>`,
and in ``share/README.md``.  You can figure out a lot from looking at existing
styles in the ``share`` folder.

Workflow
~~~~~~~~

The simplest workflow is to run *Homemaker* on your mesh to get an IFC model,
decide to change something, *Ctrl-Z* to undo to go back to the mesh, make some
changes to the geometry or styles, and run *Homemaker* again - repeat until you
are happy with your design.

This works fine, but it doesn't help you design multiple buildings in the same
scene or work on the design at a later date.  So *Homemaker* stashes the
*CellComplex* mesh in the IFC Building to be retrieved at any time: select any
part of your building (a wall or window etc...), run *Topologise* and the
building will go back to the original mesh, then make some changes to the
geometry or material styles, and run *Homemaker* again.

*Homemaker* takes the Name of the building from the name of the mesh, this
means that if you want multiple buildings you need to give them different
names.  If you create a building called 'Cube', and then try to create another
building called 'Cube', the new elements will be added to the existing 'Cube'
building - Potentially very useful, but not necessarily what you want.

Another feature is that if you run *Homemaker* on a generated building, it will
be regenerated from the stashed *CellComplex* (so any changes you may have made
in Bonsai will be lost).  This allows you to make changes to style definitions
or library assets and see how they affect a building design.

Yet another workflow is that if *Homemaker* can't find a *CellComplex* in the
mesh, eg. if you give it a mesh with one or two faces, isolated building
elements such as walls or floors will be generated.  Use this in a mixed
workflow to add elements incrementally to existing IFC models.

Web editor
~~~~~~~~~~

Homemaker also runs as a standalone web application — no Blender required.
Draw rooms on a plan in the browser, assign styles and usages, and the IFC
model regenerates automatically in the background.

See ``web/README.md`` for how to run it locally or deploy it as a service.

Command-line tool
~~~~~~~~~~~~~~~~~

A rooms document saved by the web editor can be converted to IFC from the
command line::

    rooms2ifc.py rooms.json building.ifc

This requires no server and no browser.  The ``rooms.json`` format is documented
in ``web/README.md``.
