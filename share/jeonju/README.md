# 'jeonju' style

Timber-framed houses of Jeonju in Korea: posts on stones, a tiled roof with deep eaves on
round rafters, and walls of limewashed earth between the posts. The frame carries the
building, the walls are only infill.

- `jeonju` is for the building as a whole. Rooms have wide lattice windows and doors. A
  porch is an `outside` Cell, with a boarded floor. A yard is a `sahn` Cell, or an
  `outside` Cell with walls all around.
- `jeonju-street` is for walls on the street: brick facing below, small high windows, and
  the front door. A yard that meets the street has a low brick wall and a gate with its
  own roof.
- `jeonju-blank` is for a wall on the boundary with the plot next door. It has no openings
  and the roof stops at the line.
- `jeonju-lime` has lime plaster gables rather than brick. Use it instead of `jeonju` for
  the whole building.

Drawing a building:

- There is a main beam wherever two posts are opposite each other across the building, so
  draw the rooms at the front and back to the same bays. A room one bay wide has none, as
  the beams along its walls are the frame.
- Everything is centred on the lines that are drawn. Posts are as near as possible to 2.6m
  apart in outside walls, so rooms with sides of 2.4m to 3m, or multiples, work best.
- Draw a roof to the line of the walls, the eaves are added: 1.0m, and 0.9m at a gable.
  They come down as they go out, so a pitch of 25° to 35° is best. With a steeper one the
  eaves hide the windows.
- Eaves go up towards the corners, by about 0.35m, and the ridge by 0.2m at a gable. Only
  the part outside the walls is curved, the roof inside is as drawn.
- For a hip-and-gable roof, *paljak*, draw hips with a small vertical gable above each, as
  the `hanok` in `authoring/examples.py`.
- The ground is 0.6m below the floor, except in a yard that is part of the model. This is
  drawn level with the floor.
- A storey lower than 2.4m has no outside doors, the smallest is 1.8m under a rail.

The library is drawn by `authoring/jeonju.py`, edit this rather than the IFC file.

## How the frame is drawn

| Part | Rule |
|---|---|
| posts | `Repeat` along walls and open sides, `bays` divides each wall equally |
| stones | `Repeat` along the foot of the walls, `under: post` |
| openings | `bay` of the `exterior` Wall puts them between the posts |
| beams, rails and sills | `Extrusion` along each wall |
| main beams and short posts | `Frame` across the ceiling, from post to post |
| bracket blocks | `Repeat` under the eaves |
| rafters, purlins, cover tiles | `Grillage` of the `roof` hull, with an `overhang` |
| joists | `Grillage` of each floor, `angle: short` |

See `share/README.md` for these.

## Schedule

Codes are those of the form language, see Sources.

| Element | Drawn by |
|---|---|
| G2 dressed stone base | `gidan` trace |
| G5 base stones | `base stone`, `jeonju_juchu` |
| G8 step stone | part of the outside doors |
| F1 bays | `post` and `column` traces, 2.6m |
| F4 member sizes | posts 210mm, rafters 120mm. Main beams are 360mm deep, the most that is recorded, and those along the walls 240mm |
| F2 five-purlin frame | `main beam` and `purlins`. A purlin half way up each slope, or two if it is longer than about 4.5m |
| F6 round purlins, capital and bracket blocks | `purlin`, `ridge purlin`, top of `jeonju_post_*`, `soro` |
| F8 square posts | `jeonju_post_*` |
| W1 earth infill, W2 lime finish | `exterior` and `interior`, 0.14m thick |
| W3 masonry-faced lower wall | `hwabangbyeok` in `jeonju-street` |
| W4 infill under the sill | `gomagi` |
| R1, R2, R3 roof forms | whatever is drawn |
| R4 tile roof | `pitched-roof`, `cover tiles`, `ridge tiles`, `hip tiles`, `verge tiles`, `verge board` |
| R6 single eaves | `rafters`, `rise` curves them |
| *chunyeo* at the corners of the eaves, not in the register | `hip rafter`, `valley rafter` |
| Beam at the foot of a paljak gable, not in the register | `gable beam` |
| R9 gables | brick, or lime in `jeonju-lime`, with a post in the middle |
| O1 *ttisal* lattice, O7 paper | `jeonju_ttisal_*`, `jeonju_inside_*` |
| O3 octagonal light panel | `jeonju_bulbalgi_*`, doors to living rooms |
| O5 glazed doors | `jeonju_bunhap_*`, living rooms and shops |
| O6 board doors | `jeonju_panmun_*`, `jeonju_front_*`, `jeonju_gate_*` |
| T1 gate with a raised roof | `jeonju_gate_*` |
| T4 porch with a boarded floor | an `outside` Cell |
| I1 heated floor | `jeonju ondol`, on the ground only |
| I2 boarded floor | `jeonju boards` on joists: halls, porches and upstairs. Plain boards |
| I5 papered ceiling | `ceiling-vault` |
| Y1 yard | `jeonju madang` |
| Y4 brick boundary wall | `yard wall`, 1.85m and a tiled cap, on stones `yard wall stone` |

Not expressed yet:

| Element | Why |
|---|---|
| F2 upper beam of the frame | the short posts all stand on the main beam. In a real frame the middle ones carry a second beam, with the ridge post on that |
| F3 three-purlin frame, F7, F9, R7 | not needed for an ordinary house |
| R5 thatch | belongs to another colour register |
| R8 metal awning, Y5 drip strip | nothing follows the edge of the eaves |
| R10 decorated eave-end tiles | cover tiles are cut square |
| O2 lift-up doors, O4 inner sliding leaf | doors and windows are drawn shut, with one leaf |
| I4 exposed rafter ceiling | every room under a roof space has a flat ceiling |
| T3 screen wall, T5, T6, I6, Y6, Y8 | no rule to place them |
| OP2 to OP5 patterned gables | gables are plain |

The colours are register CR3, *Jeonju Red Brick*: red brick gables and yard walls, dark
tile, pale panels and bare timber. `jeonju-lime` is nearer to CR1, *Bare Timber and Lime*,
but its street and yard walls are still brick. Ornament is OP1, *Lattice and Paper*.

A second storey, and a flat roof such as that of a gallery, can be drawn but aren't in
keeping: the form language only has two storeys in hybrid houses, and no flat roofs.

Stairs aren't in the form language. These are a guess, as are the sizes of windows, doors,
joists, purlins, hip rafters, gable beams, short posts and stones, and how much the eaves
and ridge curve.

Posts and beams run through the infill rather than being cut out of it, so the volume of a
wall includes them.

## Structure

Posts, beams, joists and rafters are in the structural model, pinned at the base stones.
Hip and valley rafters carry the rafters and purlins that end on them.
Strength and stiffness of materials are assumed values. The dead load includes the weight
of the tiles and earth on the roof and of the infill walls, see 'Weight' in
`share/README.md`. The eaves outside the walls are weight on the rafters inside, so the way
they lever the rafters up isn't there. This is a heavy roof in a region with earthquakes
(C10), which aren't a load here, and joints like these need engineering that isn't done.

## Sources

The form language is `form-language-jeonju.md` of the MuNa project. Much of it rests on
search excerpts and recollection rather than sources read in full, it says which. The
elements used here cite:

- *Encyclopedia of Korean Culture*: Kim Myeong-gwan House, Jeongeup (base, posts, lattice
  doors, octagonal panels, boarded floors, roof), Kim Byeong-sun House, Iksan (gate and
  glazed doors) and Hagindang, Jeonju (tile roof)
- Sim Jae-gyeong, thesis on the architecture of Jeonju Hanok Village, Mokwon University,
  2013, abstract only (round purlins with blocks, glazed porches, earth walls)
- *Journal of the Korean Institute of Rural Architecture* 25(2), 2023, excerpt only (sizes
  of members, brick gables)
- Ministry of Land, Hanok Building Standard, Notice 2015-977, excerpt only (eaves of at
  least 0.9m, yard walls no higher than 2.1m)
