# 'foxhouse' style

Gritstone and stone slate, after the Fox House Inn at Longshaw, on the moors west of
Sheffield. It is a mid 17th century house that was remodelled in the mid 19th, with
cross mullioned windows under hood moulds.

- `foxhouse` is for the building as a whole.
- `foxhouse-street` is for walls on the road: the front door goes in one of these, and
  there is a cart entrance where an `outside` or `sahn` Cell meets the road.
- `foxhouse-blank` is for party walls.
- `foxhouse-stack` is for a wall with a chimney stack in it, inside or outside.

The library is drawn by `authoring/foxhouse.py`, edit this rather than the IFC file. The
stonework of the windows was modelled by hand, it is in `authoring/foxhouse-windows.ifc`
and the script cuts down the lower lights to get windows that aren't as high.

## Schedule

| Element | From | Drawn by |
|---|---|---|
| Coursed squared stone | listing | `exterior` and `wall-panel` walls, 0.44m thick |
| Ashlar dressings | listing | windows, doors, mouldings and copings |
| Plinth | listing | `plinth` trace, `foxhouse_plinth`, stops at doors |
| String courses | photograph | `string course` trace, `foxhouse_string`, at upper floors |
| Stone slate roof | photograph | `pitched-roof`, `eaves_tiles` |
| Cross mullioned windows of 3, 4 and 5 lights | listing | `mullioned window` family, 1 to 4 lights |
| Leaded diamond panes | photograph | part of `foxhouse_window_*` |
| Parapet of the bay window | listing | `parapet` and `coping`, around any flat roof |
| Quoins | listing | `quoins` trace, `foxhouse_quoin`, not on party walls |
| Gable stacks, with diagonal shafts | listing | `gable chimney` hull, `foxhouse_chimney` |
| Stacks on the ridge and side wall | listing | `foxhouse_chimney_ridge` and `foxhouse_chimney_side`, walls in `foxhouse-stack` |
| Coped gables with kneelers | listing | `gable coping` trace, `foxhouse_gable_coping` and `foxhouse_kneeler`, not on party walls |
| Plank door | listing | `foxhouse door` and `foxhouse double door` families |

These are guesses, neither source shows them: long and short stones and a hood mould
around the doors (as the windows have), the arch of the cart entrance (the listing only
says that the coach house has two carriage openings), the gutter, oak posts and beams for
porches, the moulding of the kneelers, the shafts of the ridge and
side wall stacks, stone ridges and hips, lead valleys, oak stairs with square balusters, setts, flags, floorboards and plaster.

Not expressed yet:

| Element | Why |
|---|---|
| Finials on the gables | there would be a stack in the same place on most of them |
| Two storey bay window, gabled porch | draw them as rooms |
| Mullioned windows without a transom | the hand made windows all have one |

A shop has the same plank door as a house. Strength and stiffness of materials are typical
values for analysis, not measurements. Sizes other than those of the windows were chosen
to suit storeys of 2.7m to 3.3m, not surveyed from the building.

## Sources

- Historic England, list entry
  [1270474](https://historicengland.org.uk/listing/the-list/list-entry/1270474), *Fox House
  Inn and adjoining cottage, service buildings and stables*, Grade II, as published by
  [British Listed Buildings](https://britishlistedbuildings.co.uk/101270474-fox-house-inn-and-adjoining-cottage-service-buildings-and-stables-dore-and-totley-ward).
  It doesn't mention the roof covering.
- *The Fox House Inn*, photograph
  [1088912](https://www.geograph.org.uk/photo/1088912) from geograph.org.uk
