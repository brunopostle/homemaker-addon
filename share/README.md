# 'default' style

This is the default style used if no style is specified.

IFC Types, Materials and Profiles are in the `library.ifc` file.  The `.yml`
files contain rules for implementing the style.

Subfolders represent further styles, each style inherits and extends from its
parent, so all styles inherit some aspects of this default style.

A style can have variants for individual walls, named after the style as a style
name can only be used once: `courtyard-street` is a wall on the street and
`courtyard-blank` is a party wall. Apply them to just these faces, the rest of the
building uses `courtyard`.

## Openings

`openings.yml` has a rule for the windows and doors of each kind of room, the
rooms are `kitchen` (also used for utility rooms), `living` (and anything not
listed here), `circulation` (and stairs), `bedroom` and `toilet`:

- `<room> outside window` and `<room> outside door`. There is only a door if there
  is an `outside` Cell with a floor. A toilet never has one.
- `<room> sahn window` and `<room> sahn door` face a `sahn` Cell. These are
  optional, without them the `outside` rule is used.
- `house entrance` is the front door of ground floor circulation, `house entrance
  covered` when there is a room above the doorstep, and `house entrance single
  storey` when there is no room above the hall. `retail entrance` is a shopfront.
- `<room> inside door` is a door between two rooms. The most private room decides
  which: `toilet`, then `bedroom`, `kitchen` and `living`. `circulation inside door`
  is only used with circulation on both sides.
- `kitchen living inside door` is between a kitchen and a living room, this can be
  wider.

Where they go:

- `cill` is the height of the bottom of the opening above the floor. The tallest size
  of the family that fits is used.
- `head`, if given, is the distance from the top of the wall to the top of the opening,
  so windows of different heights line up. `cill` is then the lowest the bottom can be.
- `alternate`, if given, is the name of another rule that is used for every second window
  in a wall, such as a shorter one. Its family needs a size with the same width.
- `front: true` in the `house entrance` rule is for a style that is only used at the
  front of a building: the entrance goes in one of these walls.
- `house entrance gate` is used in the ground floor walls of `outside` and `sahn`
  Cells, but only if the style draws a Wall with openings for the `open` condition, see
  `sheffield/sheffield-street/traces.yml`.

- `arcade` and `arcade upstairs` are used in the same walls, for a row of arches around
  a patio or gallery. These come before the gate, unless it is a `front` wall. The
  `type` is `opening`: a hole in the wall with no window or door in it. It has no Type
  in the library, a size with a `rise` has a round or segmental head. Without a `cill`
  people can walk through it.

In `families.yml` each size can also have:

- `above`: height of a lintel, arch or pediment that is drawn as part of the window or
  door. It is kept below any `trim`, the top of the wall and the roof line.
- `beside`: width of a door surround, a plinth stops here.

In `traces.yml`:

- `trim` of a Wall is the depth of the eaves or cornice below the top of the wall, the
  openings and what is `above` them are kept clear of it.
- `break_at_doors: true` leaves a gap in an Extrusion, such as a plinth, at each door.

## Chimneys and quoins

These are only drawn if a style has a rule for them, the default style doesn't.

- `class: Chimney` in `hulls.yml` puts a stack on each gable at least `min_width` wide,
  4m if this isn't given. Use the `external-panel` condition for a gable that is a
  separate triangle, and `external` for one that is part of the wall below. The origin of
  the Type is the top of the gable, on the outside face of the wall.
  - `place: wall` puts one above each wall instead. This is where the ridge crosses over
    the wall, otherwise near the middle. The origin of the Type is the top of the roof
    here, or the eaves for an outside wall. A gable is left to the rules above.
    `width` is the space it needs, so it isn't over a window or door if there is room.
    Use the `internal` condition with an `offset` of 0, and a Type that is centred on
    y=0, or `external`.
  - `place: floor` puts one in the middle of each floor, use the `sahn` condition for a
    stack in a yard. The origin is on the ground.

  A style with these rules is meant for the few walls that have a stack, see
  `sheffield/sheffield-stack`.
- `class: Quoin` with `condition: corner` in `traces.yml` draws stones up each outside
  corner, `long` and `short` in turn, about `course` high and standing out by
  `projection`. Only where the style of the wall around the corner has a rule too, so
  disable it with `condition: noop` in the style of a party wall.

## Edges of a roof

`traces.yml` has a condition for each kind of edge, apart from the eaves which are
`top-backward-up`:

- `ridge` is a level ridge, use an `Extrusion`.
- `hip` is a sloping edge that sticks out, and `valley` one where water collects. A
  valley can be level. These have the style of the roof.
- `verge` is a sloping edge over an outside wall. Both sides of a gable are one path. This
  has the style of the wall, so disable it with `condition: noop` for a party wall.

`class: Slope` draws a Type with a Profile Set along the last three. x of the Profile is
level, outwards over a gable, and y is square to the slope from the Face that was drawn,
so remember the thickness of the roof. The ends are upright, and mitred at the top of a
gable. It can have:

- `overhang`: how far the bottom goes past the line of the walls, on plan and square to the
  wall. The same as the `overhang` of a roof, if it has one.
- `verge`: moves it outwards to the edge of a roof that goes past a gable.
- `rise` and `curve`: the same as those of the roof, see Timber frames. The Profile has to
  have straight sides.
- `foot_typename`: a Type to put at the bottom of each slope, such as a kneeler. The origin
  is the corner of the eaves, x goes outwards from the eaves and z up. It isn't
  mirrored, so has to be the same on both sides of y=0, and `foot_shift` is how far that
  is outwards from the gable. The class is `foot_ifc`, usually `IfcCovering`.

There is nothing at a verge where the wall carries on up, or for a roof that isn't part of
a CellComplex. A `Slope` has no structural member and isn't in the dead load.

## Stairs

The finish of a stair is three Types. A style can have its own with the same names, or
name others in the `class: Stair` rule in `traces.yml`:

- `flight_typename`, usually `stair-flight`, an `IfcStairFlightType` with a Layer Set. The
  first layer is the treads, the last one is the risers and the underside.
- `landing_typename`, usually `stair-landing`, an `IfcSlabType` with a Layer Set, top first.
- `railing_typename`, usually `stair-railing`, an `IfcRailingType` with a Profile Set. The
  first profile is the handrail and the second is a baluster.

The rule can also have:

- `nosing`: how far a tread stands out from the riser below it, 0 if this isn't given.
- `spacing`: the widest space between the centres of balusters. Without it there is one
  for each tread.
- `handrail`: height of the handrail, 0.9m.
- `rail_width`: about the width of the handrail profile, 0.05m.

A stair has the style of the floor it stands on.

## Yards, porches and galleries

- A `sahn` Cell is a courtyard, it is always open to the sky.
- An `outside` Cell is a yard or patio, and also open to the sky, if every side has a
  room or a solid wall: a party wall such as `blank`, or a `front` wall with a gate.
- An `outside` Cell with columns or arches in any side is a porch or gallery, and has a
  roof. So does one beside a `sahn`. To leave out the roof make it a `sahn`.
- Between a gallery and a yard there are columns or arches, as in any other open side.
  Two galleries, or two yards, are open to each other. So are a yard and a carriageway
  that has a gate to the street.
- Rooms have doors to the upper storey of a gallery, but only windows to the air above a
  yard.

- A wall over the gap between two of these, such as the yard end of a carriageway, stands
  on a beam. This is the `covered` condition in `traces.yml`, in the style of the wall.

## Joists on walls

- `level_only: true` in a `Grillage` leaves it out of Faces that slope, for ceiling joists.
- A joist between two walls has nothing in the structural model to stop it spinning about
  its own axis, and a model like this can't be solved. One end of each gets a support called
  `Twist restraint` that holds this rotation only, as floor boards and blocking do.

## Hip and valley rafters

A `Slope` with a load bearing `IfcMember` or `IfcBeam` Type on the `hip` or `valley` condition
has a structural member, and rafters that end on it are joined to it. Without this there is
nothing in the structural model to hold up the top of these rafters. `yshift` moves the
Profile square to the slope, to put it under the deck of the roof.

## Siding, eaves and brackets

These are for light timber frame buildings, see `briartown`.

- `clear` in a `Grillage` cuts the lines at windows and doors, and is how far they stop from
  the edge of the opening. Half the width of a board is about right, casings cover the ends.
  Use the `external` condition for siding on a wall, and `external-panel` for a gable.
- `overhang` in an `Extrusion` with the `top-backward-up` condition puts it at the edge of a
  roof that goes this far past the wall, for a fascia or gutter. y of the Profile is up from
  the Face of the roof at this edge, whatever the pitch. `verge` carries it on past a gable.
- `corner_start: true` in a `Repeat` draws the first one on each side after a corner as well.
  A post there is already drawn, but brackets on the two sides face different ways. Use it
  with `not_end` and `not_corner` for pairs of brackets, see `brace right` and `brace left`
  in `share/briartown/briartown-boomerang/traces.yml`.
- A `Quoin` with the same `long` and `short`, and no `joint`, is a corner board.

## Timber frames

These are for a style where posts carry the building, see `jeonju`.

In a `Repeat`:

- `bays: true` makes `spacing` the nearest size of bay rather than the smallest.
- `unique` is a name. Things with the same name are only drawn once in each place, such as
  a post where several walls meet. Set `not_start` and `not_end` to `false` as well.
- `under` is the `unique` name of something else, this is only drawn where there is one.
- `under_roof: true` is for posts in a gable, each stops at the roof.

In a `Wall`:

- `bay` is the same as the `spacing` of the posts and `post` is half their width. A door
  moves into the nearest bay, and there is a window in the middle of each of the others.
- `gable_typename` is the Type of the wall around a roof space.

In an `Extrusion`:

- `level_only: true` leaves it out of a wall with a sloping top.
- `verge` is how far a ridge carries on over a gable.
- `rise` is how much higher a ridge is at a gable or the top of a hip, and `curve` is how
  far from there it starts to go up. The bottom stays level. The Profile has to have
  straight sides.

`built_over: true` in a `Repeat` or `Extrusion` is for the `open` condition, it is only
drawn where there is a wall above. `unsupported: true` in an `Extrusion` is for the
`bottom-*` conditions, it is only drawn where there is no wall below, such as for a beam
at the foot of a small gable that stands on a roof.

In a `Shell` or `Grillage`:

- `overhang` is how far a roof goes past the walls below, measured on plan. `verge` is the
  same over a gable. There is none at a party wall.
- `rise` makes the eaves go up towards the corners of the roof. It is the height at the
  corner of the walls for each metre of `overhang`, and `curve` is how far along from the
  corner it starts. It is less than the slope of the roof, or water won't run off. Tiles
  and rafters have to have the same values. A roof doesn't move inside the walls, or go up
  at a valley or party wall.
- `where` is a list of the floors to draw: `ground`, `upper` for one with something below
  it, or `yard`.
- `angle: short` in a `Grillage` is across the narrowest way, as for floor joists.
- `bays: true` in a `Grillage` makes `spacing` the nearest size of bay. The lines are an
  equal distance apart, and the same from the edges, where there isn't one.

`class: Frame` in `hulls.yml`, with `condition: vault`, draws a beam across the building
between each pair of posts that are opposite each other, up and down the slope of the
roof. It carries on over the walls of rooms, but there isn't one along a wall as that has
its own, or where there is no post at the other side. It has:

- `ifc` and `typename`, the Type of the beam, and `yshift` as in an `Extrusion`.
- `under`: the `unique` name of the posts, `post` if this isn't given.
- `purlins`: the name of the `Grillage` that draws the purlins, with `angle: 0.0` and
  `bays: true`.
- `post_typename`: a Type for short posts on the beam, under the ridge and each purlin.
  The class is `post_ifc`, usually `IfcMember`, and `ceiling` is how far below the roof
  they stop.

## Weight

The dead load of the structural model is the weight of its members, plus the weight of the
walls, roofs, floors, ceilings and coverings that aren't structure, from the thickness and
`MassDensity` of the Layers or Profiles of their Types. A material with no `MassDensity`
weighs nothing. The weight goes to the first of these there is:

- the element's own structural surface, for the Layers that aren't the structural one
- the lines of a Grillage on the same Face, but not one with `imposed_load: 0.0` if there is
  another, as that is how a style says that purlins only carry the rafters
- another structural surface on the same Face
- the beam, slab or wall under the bottom edge of a wall, or around the edges of a ceiling
- the rafters under the bottom edge, for a gable that stands on a roof

A load bearing Type with no material that has a stiffness, and no `structural_material` or
`structural_thickness` in the style, is analysed as 0.2m of concrete (masonry for a wall).
That stands in for the whole of the element, so its Layers aren't added. Windows, doors,
mouldings, chimneys, quoins and stairs aren't included.

## New styles

The scripts in `authoring/` draw the library of a style, see `authoring/README.md`.
