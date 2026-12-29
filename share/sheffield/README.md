# 'sheffield' style

Red brick with stone dressings: the 18th and 19th century houses and small metal-trade
workshops of central Sheffield. Walls are red brick on a gritstone plinth, roofs are
Welsh slate, houses have sashes and workshops have rows of small-paned casements.

- `sheffield` is for the building as a whole. Sashes with gauged brick arches, and
  plank doors.
- `sheffield-street` is for walls on the street: incised stone lintels, a Classical
  doorcase, and a carriage archway where an `outside` or `sahn` Cell meets the street.
  The front door goes in one of these walls.
- `sheffield-works` is for workshop walls: common brick with wide casements close
  together, under segmental arches.
- `sheffield-foundry` is a workshop with round-headed windows, alternately taller and
  shorter, and tall stacks held by iron straps.
- `sheffield-blank` is for party walls.
- `sheffield-stack` is for a wall with a chimney stack in it, or the floor of a `sahn`
  Cell with a tall stack standing in the middle.

The library is drawn by `authoring/sheffield.py`, edit this rather than the IFC file.

## Schedule

Codes are those of the form language, see Sources.

| Element | Drawn by |
|---|---|
| G1 stone plinth | `plinth` trace, `sheffield_plinth`, stops at doors |
| G2 stone pads | foot of the `column_*` Types |
| G3 setts | `outside-floor`, and under the archway |
| G4 flags | `sahn-floor`, and kitchen, circulation, stair and toilet floors |
| W5 ashlar | lintels, doorcase, archway and copings |
| W6 red brick, stone dressings | `exterior` and `wall-panel` walls |
| W7 common brick | `works exterior` wall of `sheffield-works` |
| R2 Welsh slate, gabled or hipped | `pitched-roof`, `eaves_tiles`, `verge slates`, `ridge tiles`, `hip tiles`, `valley gutter` |
| O3 sashes | `sheffield sash lintel` and `sheffield sash brick` families |
| O4 workshop casements | `sheffield casement` family |
| O5 wedge lintel and sill | part of `sheffield_sash_lintel_*`, `sheffield_door_lintel_*` |
| O7 brick arches | part of `sheffield_sash_brick_*`, `sheffield_casement_*` |
| O9 carriage archway, T3 gennel | `sheffield archway` family, `house entrance gate` rule |
| O10 plank door | `sheffield plank door` families |
| O12 shop window | `sheffield shopfront` family |
| T5 timber gallery | `column_*` and `external beam` |
| R6 gable stacks | `gable chimney` hull, `sheffield_chimney` |
| R6 tall stack with iron straps | `sheffield_chimney_workshop`, in `sheffield-foundry` |
| R6 side wall stacks | `sheffield_chimney_side`, outside walls in `sheffield-stack` |
| R6 stack in a yard | `sheffield_chimney_yard`, yard floor in `sheffield-stack` |
| O8 round-headed windows, alternately taller and shorter | `sheffield-foundry` |
| T8 covered carriageway | an `outside` Cell with rooms over it |
| M1 iron corner straps | part of `sheffield_casement_*` |

Corners are plain brick, the form language only has large quoins on stone houses (OP2). Gables are plain for the same reason: kneelers and
copings (R3) are for stone gables, see `foxhouse`.

These don't come from the form language, they are needed to finish a building: brick
eaves with an iron gutter, a parapet and lead for flat roofs (which it rules out for a
whole building), plaster inside and floorboards. Stairs are a guess too: painted softwood
with stick balusters and an oak handrail in houses, stone with iron railings in
`sheffield-works`. So are the clay ridge and hip tiles and lead valleys, a stack
on the ridge over an inside wall in `sheffield-stack`, and the size of the yard stack.

Not expressed yet:

| Element | Why |
|---|---|
| W6 stone jambs | windows have a stone lintel and cill, but brick sides |
| Joisted floors | floors are the concrete slabs of the default style |

The colours are register CR2, red brick, and ornament follows OP1, Georgian workshop
restraint, on the street, and OP5, works and melting shop, for workshops. Street brick
is unpainted, and there are no string courses.

Strength and stiffness of materials are typical values for analysis, not measurements.
Sizes were chosen to suit storeys of 2.7m to 3.5m, not surveyed from buildings.

## Sources

The form language was researched for the Harbor House project, `sheffield.md`, and lists
these sources among others:

- Sheffield City Council, *Cultural Industries Quarter Conservation Area Appraisal*
- Sheffield City Council, *Northumberland Road Conservation Area Appraisal*
- Portland Works, *The history of integrated works buildings*
- British Listed Buildings: 48-50 Garden Street, Russell Works, Shepherd Wheel,
  Williams Brothers crucible workshop
- Sheffield Area Geology Trust, *Building stones*
- Historic England, *Building Stones of England: West and South Yorkshire*
