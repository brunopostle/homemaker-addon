# 'briartown' style

Small timber-framed cottages, after the four Briartown Cottages in Bentonville, Arkansas.
Walls are 2x4 studs with fibre cement siding and white trim, roofs are asphalt shingles on
rafters, and floors are boards on joists over a crawl space.

- `briartown` is what they have in common, with board and batten siding and plain sashes. It
  can be used as it is.
- `briartown-boomerang`: board and batten, a deep eaves with open rafters, cypress posts with
  braces, windows in twos and threes, and a pair of glazed doors to the porch.
- `briartown-raleigh`: lap siding, a closed eaves, wide casings, two over two sashes, and a
  light over the front door.
- `briartown-raleigh-rail` is for the sides of a Raleigh porch or gallery that have a
  railing. Leave the side with the steps as `briartown-raleigh`.
- `briartown-berkeley`: a Craftsman bungalow with wide lap siding, open rafters, and tapered
  posts on pedestals. The ground floor is a concrete slab.
- `briartown-grant`: Carpenter Gothic with board and batten, pointed heads over windows and
  doors, and an arched porch.
- `briartown-blank` is a party wall for any of these. The cottages are all detached, so it
  isn't from the plans.

Drawing a building:

- The line that is drawn is near the middle of the studs. The outside face is 0.07m from it.
- Draw a roof to the line of the walls, the eaves are added: 0.6m for Boomerang, 0.4m for
  Berkeley, and 0.3m for Raleigh and Grant. The pitches in the plans are about 9 in 12 for
  Boomerang and Raleigh, 6 in 12 for Berkeley, and 12 in 12 for Grant with 18 in 12 over
  the porch. Shingles on a ridge are bent to suit these.
- A porch is an `outside` Cell. If it is lower than the house then divide the wall behind it
  at each side of the porch, or the room will have no doors. See `split_front()` in
  `authoring/examples.py`.
- Storeys of 3.0m and more have windows 1.8m high, with heads in line with a door of 2.4m.
- The ground is 0.6m below the floor. Steps aren't drawn.

`python3 authoring/examples.py briartown-grant OUTPUT_DIR grant` builds a simplified Grant
cottage, and the same for the others.

The library is drawn by `authoring/briartown.py`, edit this rather than the IFC file.

## Schedule

| Element in the plans | Drawn by |
|---|---|
| 2x4 studs at 16", sheathing and gypsum board | layers of the `exterior` and `interior` Types |
| Fibre cement panel with 3/4" x 2" battens at 16" | `siding` Grillage, `batten` |
| Fibre cement lap siding, 6" or 7" showing | `siding` Grillage, `lap board` |
| 5 1/2" corner trim | `corner board`, a `Quoin` |
| 2x6 rafters at 24", exposed at the eaves | `rafters` Grillage |
| Shingles on plywood | `pitched-roof`, `ridge shingles`, `hip shingles` |
| 3/4" eaves trim, and Raleigh's closed soffit | `eaves trim`, `rake` |
| Frieze board | `frieze` |
| 2x10 joists at 16", crawl space | `joists` Grillage of each floor |
| Block foundation wall with stucco, 24" x 12" footing | `stem wall`, `ground beam` |
| Trim over the rim joist | `skirt` |
| Boomerang 6x6 cypress post, 4x4 braces, 6x10 beam | `briartown_post_*`, `briartown_brace_*`, `external beam` |
| Raleigh railing, 4" between balusters | `briartown-raleigh-rail` |
| Berkeley tapered post on a pedestal | `briartown_pedestal_post_*` |
| Grant tapered column, capital and pointed arch | `briartown_arcaded_post_*`, `briartown_arch_*` |
| Double hung sashes, singly or side by side | `*_sash_*` Types |
| Window casing, cap and cypress sill | part of each window and door Type |

These aren't from the plans: all of the colours, a flat roof, a deck upstairs, a shopfront,
the stair railing, inside doors, the sizes of Raleigh's porch posts and Boomerang's front
door, and strength and stiffness of materials, which are typical values.

Different from the plans:

| Element | Why |
|---|---|
| Raleigh porch canopy on brackets from the wall | a porch roof has posts, there is no rule for a canopy |
| Berkeley posts | 2.2m apart rather than the same spacing as the plans, to leave room for a door |
| Grant window and door heads | a plain point and a disc, rather than the scrolls in the plans |
| 2x8 rafters and floor trusses | 2x6 rafters and joists are used throughout |
| Windows in gables | a roof space has no openings |
| Raleigh's bay window, the benches and kitchens | not drawn |

Studs and insulation are one layer, with the stiffness of the studs shared across the wall.
The structural model is for looking at how loads are carried, it isn't a design.

## Sources

*Berkeley Cottage*, *Boomerang Cottage*, *Grant Cottage* and *Raleigh Cottage*, construction
drawings dated 8 July 2020, for the Community Development Corporation of Bentonville / Bella
Vista, with a grant from the Walton Family Foundation. The drawings name Flintlock Ltd Co
and Courtyard Building & Block LLC as the authors.

- [Backyard cottages open doors to affordable, quality homes](https://www.waltonfamilyfoundation.org/stories/home-region/backyard-cottages-open-doors-to-affordable-quality-homes-in-northwest-arkansas),
  Walton Family Foundation, says that anyone can use and adapt the plans.
- [Open Source Briartown cottages construction plans](https://community.osarch.org/discussion/comment/11475),
  OSArch.

The plans were offered as 'open source', but have no licence and the sheets have a copyright
notice. Nothing is copied from them here: the Types were drawn from their dimensions
and notes, and the plans themselves aren't in this repository.
