# Occupied floors and public space

## Video observations

- IrieGenie's interior has two low, pale furnishing runs on either side of a timber aisle, a horizontal window and tall planted accents. The selected item is a smooth quartz slab. Later, an aquarium occupies one wall beside a clear central floor. [Interior at 10:39](https://www.youtube.com/watch?v=ddmryRv26gs&t=639s) · [Aquarium and walking space at 17:45](https://www.youtube.com/watch?v=ddmryRv26gs&t=1065s)
- HALNY's entrance stair joins the sidewalk beside parallel planting beds. The swimming pool and its deck sit to the side of that path. [Entrance and pool at 12:55](https://www.youtube.com/watch?v=2tbQSKgae-0&t=775s)
- Alpine1 shows a stepped curb transition, followed by a top view of four striped crossings linking the raised corners of an intersection. The video uses the Cubed resource pack. [Curb at 03:06](https://www.youtube.com/watch?v=phM29DtsBqE&t=186s) · [Intersection at 04:13](https://www.youtube.com/watch?v=phM29DtsBqE&t=253s)
- TSMC extends the paved roof terrace as a narrow path along a rectangular lawn. At the finished parapet, a low timber edge separates the tall flowering border from the grass. [Roof path at 58:44](https://www.youtube.com/watch?v=4sGzWDL_A0o&t=3524s) · [Planting edge at 1:01:40](https://www.youtube.com/watch?v=4sGzWDL_A0o&t=3700s)
- In simkoong tutorial's finished museum, horizontal light strips sit in the ceiling recesses above freestanding display walls. The open floor beside a long group of pictures gives visitors room to step back, with the stair visible from the gallery. [Ceiling lights at 5:57:20](https://www.youtube.com/watch?v=LmZKAdiDpzQ&t=21440s) · [Exhibit and stair at 6:01:26](https://www.youtube.com/watch?v=LmZKAdiDpzQ&t=21686s)

The following construction guidance translates these spatial relationships into vanilla blocks. Aisle widths, basin states and the upper-void lighting threshold are engineering choices for this kit.

## Furnish from the walking route

Draw the path from sidewalk to lobby, stair, upper landing, room and terrace on bare slabs. For a small building try a two-block main aisle, with two full cells of headroom under the lowest slab or fitting. Cut a stair opening large enough for the ascending player's head, including the last tread. Give each landing a supported step onto a clear floor. Check both directions after placing guards and furniture.

For a double-height lobby, `build_modern_staircase_atrium` provides two return flights and a mezzanine. Trace the route from its south entry, north up the lower flight, across the shared landing, and south up the return. Preserve the upper connection when attaching the lobby to a host.

In an open-plan living floor, put kitchen and storage against a service wall, dining beside the kitchen and low seating at the window. Change floor finish or turn a sofa to mark a room boundary while retaining the view from the entrance. In an office, group desks by the window and place the stair, toilets and storage in an opaque core. Carry a shared aisle past the desks to the stair. Inspect the view through the glazed corner at eye height to catch blank floor plates and tall cabinets that block the window.

## Light the room and the upper void

Choose visible fixtures for the tasks below them. Recess lamps into a corridor soffit, light the stair at its landings, and give a double-height lobby a pendant or concealed light shelf. Check each space after dark, including the upper wall and gallery under the roof. Fixtures at ground level can leave that upper volume visibly dark.

Supply sparse upper lighting in either of two cases. A build with **more than 10,000 placed blocks** needs a pass inside its designated atrium or lobby if it has a substantial upper void. An individual atrium or lobby containing **more than 10,000 air cells** also qualifies, even in a lightweight shell. For the second test, count empty cells inside that specific room, excluding floors, mezzanines, fittings and outdoor air.

Place Creative light blocks only in free cells in the upper part of the designated volume. Give each light an integer level from 12 to 15, for example `minecraft:light[level=13]`. Check the darkest soffit and gallery, then adjust locally. Verify the result at night in a Minecraft client with the target lighting settings. The schematic preview shows geometry and materials.

After pasting a museum into a larger district, call `light_upper_void(canvas, lower, upper)` from `modern_kit` on the assembled canvas. Supply the inclusive minimum and maximum `(x, y, z)` corners of the room interior in host coordinates. The helper applies the thresholds to the assembled build and adds lights to empty upper cells within those bounds. Use a separate box for each room or stepped ceiling so every selected cell lies under the roof.

## Streets, thresholds and plazas

Lay down the street section first. For a compact block, test a three-block sidewalk with two clear walking cells and a separate strip for trees, benches or poles. Carry the sightline from the crossing across the walk to the lobby door. Step the curb down at the crossing, keep trees out of that line, and change the paving direction to mark the forecourt. Place service access on a side frontage when the site allows. Vary neighboring setbacks around a common street and sidewalk level.

Orient the plaza toward an occupied edge such as a café, gallery or lobby. Leave a clear diagonal between its busiest entrances. Place seating and trees along the edges of that route, then stand at each approach to check the canopy and the hero entrance remain visible. At a raised plaza or podium, join the public walk to the building threshold with a stair and an actual landing. A pedestrian route drawn on a plan still needs continuous support and headroom in section.

`build_modern_street_segment` runs along X with a flush crossing at local Y=0. The public axis of `build_modern_plaza_fountain` runs along Z at local Y=2. To meet at grade, set the plaza origin two blocks lower than the street origin, or plan two risers between their surfaces. Keep the sunken seating court clear when embedding it.

## Reflecting pools and planted roofs

Set the pool floor, water surface, coping and adjacent path elevations together. For a shallow reflecting basin, seal the bottom and perimeter, then fill the wet cells with source water (`minecraft:water[level=0]`). Keep the adjacent dry walking surface above the water. Test corner containment and transitions at steps, channel ends and any opening for a bridge. Align the long edge with the facade or entry axis so its open surface frames the building from the approach.

Set out the roof stair and its exit before planting. Give the door a clear landing and connect it to a dry walking strip. Put soil and low planting behind a parapet or in a raised planter with a visible edge. Put taller trees in deeper beds over the core or near columns, preserving seating and canopy clearance. Give a gutter or scupper a readable outlet along a low roof edge when drainage is visible. Keep water in its lined channel. Inspect the roof from above and then walk the threshold, terrace and parapet at eye level.

Use the north entry of `build_infinity_pool_terrace` to join a dry floor at local Y=4. Keep the space below the south glass lip open on a slope. The promenade in `build_rooftop_garden_deck` has its floor at Y=1 and exits at both ends along Z. Align the building's roof stair with one of those ends. The kit adds a pergola above a side bench. Its metal posts carry timber beams and spaced slab rafters that stop short of the walking route. [Builder dimensions and orientation](../scripts/modern_kit.py)
