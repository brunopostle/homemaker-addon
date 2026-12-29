# 'almunecar' style

Whitewashed houses of the old town of Almuñécar, on the coast of Granada. Thick walls
of stone and brick are limewashed over a red *zócalo*, with small barred windows to the
street and larger, shuttered ones to a patio. Roofs are curved tile, or a flat *azotea*
with a parapet.

- `almunecar` is for the building as a whole, including walls around a patio. A patio,
  porch or gallery is an `outside` Cell, its open sides are a row of arches. Upstairs
  there is a wall below the arches, so nobody falls out.
  A patio is open to the sky if there are rooms or walls on every side.
  For arches between a gallery and a patio make the patio a `sahn`, two `outside`
  Cells side by side are one patio.
- `almunecar-street` is for walls on the street: small windows with a *reja*. The front
  door goes in one of these walls. A patio that meets the street has a gate.
- `almunecar-blank` is for party walls.

A `sahn` Cell works like an `outside` one. For a house where the way between rooms is
through the courtyard see the `courtyard` style, this isn't a replacement for it.

The library is drawn by `authoring/almunecar.py`, edit this rather than the IFC file.

## Schedule

Codes are those of the form language, see Sources.

| Element | Drawn by |
|---|---|
| G3 zócalo | `zocalo` trace, `almunecar_zocalo`, stops at doors and arches |
| G4 pebble paving | `outside-floor`, `sahn-floor`, without a pattern |
| W2 mixed stone and brick, W9 limewash | `exterior`, `wall-panel` and `patio wall`, 0.41m thick |
| W5 brick | window cills, eaves and interior walls |
| W8 gallery of round arches | `arcade` trace, `almunecar arcade` and `almunecar loggia` families |
| F1 lime and opus signinum floors | floor finishes, signinum in kitchens and toilets |
| R2 curved tile | `pitched-roof`, `eaves_tiles` |
| R3 azotea | `flat-roof`, with `parapet` and `coping` |
| R4 stepped eaves | `eaves_corona` in bare brick, there is no gutter |
| O1 timber lintel | part of `almunecar_shutters_*` and `almunecar_patio_door_*` |
| O2 round arch, O3 surround | `almunecar_door_arch_*`, `almunecar_gate_*`, `almunecar_shop_*`, `almunecar_reja_*` |
| O4 reja | part of `almunecar_reja_*`, plain bars |
| O5 timber doors and shutters | all windows and doors, a *postigo* in the front door |
| T1 patio | an `outside` Cell |

A shop isn't in the form language. It has glazed doors in an arch, as street walls
aren't to be fully glazed. Nor are stairs, these are a guess: brick treads on limewashed
masonry, with iron balusters and a timber handrail.

Not expressed yet:

| Element | Why |
|---|---|
| G1 vaulted substructures, G5 raised ground floor with steps | the ground is flat |
| W7, S9 alternating wide and narrow arches | openings in a wall are all the same width |
| W8 pilasters | nothing is drawn on the piers of an arcade |
| W10 painted architecture | belongs to another colour register |
| F2 timber beam floors | floors are the concrete slabs of the default style |
| CL1 scuppers | nothing places them along a parapet |

The other elements are churches, towers, waterworks and sugar mills rather than houses.

The colours are register CR1, *Cal de Almuñécar*: white walls, red ochre zócalo, natural
timber and fired clay. Ornament follows OP6, crafts of the coast. Crosses and niches with
images are still in religious use, so there are none here.

Strength and stiffness of materials are assumed values for analysis, not measurements.
Almuñécar is in an earthquake zone, walls like these need engineering that isn't done
here. Sizes of windows and doors were chosen to suit storeys of 2.8m to 3.5m, not
surveyed from buildings.

## Sources

The form language is `almunecar-form-language.md` of the MuNa project. Some of it rests
on search results that weren't read in full, it says which. The elements used here cite:

- Puerta Torralbo, calle Derrumbadero 10, *Anuario Arqueológico de Andalucía* 2014
  (walls of mixed stone and brick 0.50m thick, timber lintel)
- Sánchez Marcos, calle San Miguel 10, *Anuario Arqueológico de Andalucía* 2019 (floors)
- Sorroche Cuerva, 2002, on the popular churches and hermitages of Granada (limewash,
  tile roofs, eaves, arches, grilles, joinery)
- Núñez Guerrero et al., "Zócalos pintados andalusíes en Málaga", *Mainake* 40, 2022
- Pérez-Malumbres and Núñez, *Almoraima* 56, 2022 (façades and patios of Tarifa)
