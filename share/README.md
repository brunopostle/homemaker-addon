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
- `living inside door` is used for all interior doors, the other `inside` rules
  aren't used yet.
