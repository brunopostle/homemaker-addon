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
- `class: Quoin` with `condition: corner` in `traces.yml` draws stones up each outside
  corner, `long` and `short` in turn, about `course` high and standing out by
  `projection`. Only where the style of the wall around the corner has a rule too, so
  disable it with `condition: noop` in the style of a party wall.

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

## New styles

The scripts in `authoring/` draw the library of a style, see `authoring/README.md`.
