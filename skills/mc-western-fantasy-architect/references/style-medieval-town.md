# Timber-framed halls and inns

| Part | Construction cue |
| --- | --- |
| Jetty | Recess the porch between the long hall and its return. Place the masonry stack beside the door. Carry pale upper panels on dark posts and brackets, with separate posts below a side platform. [Shell](https://www.youtube.com/watch?v=sK2TL4NM7aI&t=802s) · [Brackets](https://www.youtube.com/watch?v=sK2TL4NM7aI&t=2086s) · [Entry](https://www.youtube.com/watch?v=sK2TL4NM7aI&t=3048s) |
| Valley | Pair courses around the inside corner. Continue the higher slope beyond the shorter ridge and sight down the open diagonal. [Gables](https://www.youtube.com/watch?v=sK2TL4NM7aI&t=1190s) · [Roof](https://www.youtube.com/watch?v=sK2TL4NM7aI&t=1283s) |
| Rooms | Bring partitions to outer posts so each guest room has a window. Leave the stair landing free to turn. Fit low cabinets under sills and tall storage in solid bays. [Plan](https://www.youtube.com/watch?v=qAz4RvYptHw&t=1669s) · [Passage](https://www.youtube.com/watch?v=qAz4RvYptHw&t=2268s) · [Bed bay](https://www.youtube.com/watch?v=qAz4RvYptHw&t=2717s) · [Storage](https://www.youtube.com/watch?v=qAz4RvYptHw&t=4471s) |

## Cottage and half-timber house

Set `build_timber_wall` on the inset of `build_plinth` and share end posts. A five-block bay leaves three recessed infill cells. Vary windows, rails and solid panels under the fascia.

`build_pitched_roof` takes the wall footprint. Its overhang is one block and its fascia sits at Y=−1. Choose an `a_frame`, `curved` or `steep_gothic` gable. Place `build_capped_flue(height)` off the ridge with three cells across its upright cap shutters. For a single-cell ridge, clear the crest at `rise+1` and seat `build_ridge_crest(length)` at `rise`. Rotate roof and rail together. [Four-sided roofs](style-arcane-elven.md#forest-lookout)

## Civic hall

The Dappled hall pairs a broad hall and narrower end wing under parallel ridges. Reserve the turret and service strip. Two window rows show between the continuous pumpkin bed and planted gables.

`build_turf_roof(width, depth, rise, hip="north")` has its eave at Y=0, ridge along Z and timber verge one cell outside. Hip either end, both or neither. Use `plants=()` for bare turf, `None` for planting gaps and lower halves for two-cell plants.
