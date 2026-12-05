# Modern massing and facade construction

## Video observations

- Revxte extends a white horizontal plate beyond a grassy slope. The upper glazing sits back from the edge while the hillside remains visible below. From above, two offset roof levels and groups of parallel dark strips break up the white planes. [Hillside section at 02:53](https://www.youtube.com/watch?v=uV2YfPGs9-Y&t=173s) · [Roof at 04:38](https://www.youtube.com/watch?v=uV2YfPGs9-Y&t=278s)
- HALNY's apartment has dark projecting perimeter bands around pale decks and soffits. Slender dark piers stand behind the bands, and pink or magenta bays repeat vertically beside recessed balconies. A yellow accent marks the ground-floor entrance. [HALNY, apartment exterior at 13:06](https://www.youtube.com/watch?v=2tbQSKgae-0&t=786s)
- TheYellowVillager lays a blue transparent skin in front of a visible gray column. A wider view shows pale horizontal bands crossing the continuous vertical divisions up the shaft. [Column and skin at 07:00](https://www.youtube.com/watch?v=w41-_o9eym4&t=420s) · [Tower grid at 16:11](https://www.youtube.com/watch?v=w41-_o9eym4&t=971s)
- In simkoong tutorial's art museum, white uprights repeat along a covered walk, with full-height glazing behind them. The horizon stays visible between the uprights. From the upper gallery, an opening in the floor reveals the lower colonnade. [Museum walkway at 1:20:00](https://www.youtube.com/watch?v=LmZKAdiDpzQ&t=4800s) · [Gallery opening at 2:24:00](https://www.youtube.com/watch?v=LmZKAdiDpzQ&t=8640s)

The dimensions, block placements and budgeting examples below are design translations for this kit. Measurements are in Minecraft blocks.

## Set the section before multiplying the floor

Begin with the view from the public approach. A villa can read as two offset bars around a terrace, with a recessed glazed link marking the door. An office tower can read as a broad public base, a repeating occupied shaft and a recessed plant floor. Choose one relationship that will still be visible from across the street. Mark the street, lobby, occupied floors, terrace and roof levels on a section. Allow enough height for the deepest beam, light fitting and stair landing.

Try a five-block structural bay and a five-block floor-to-floor height for a small office mock-up. Two columns five blocks apart leave four clear cells between them. Put a desk and aisle behind the window. If the mullion lands in the middle of the entry or the beam cuts the stair headroom, fix the mock-up before repeating it. Preserve the bay spacing into the corner or end the grid against an opaque stair or service wall.

For a museum pavilion, test the view through the colonnade while walking under the roof. Leave enough depth between its column line and glazing for the covered approach to continue past the door. Cut the gallery opening before furnishing. Look across it from the upper landing to check the lower exhibit and next stair remain visible.

## Spend the block budget where it shows

Count occupied blocks with `len(canvas.blocks)`. Estimate a deck as length × width × thickness. For a 40 × 30 podium at height 8, filling the box costs 9,600 blocks. A one-block top deck and seven one-block perimeter rings use 2,152 blocks (1,200 + 7 × 136). Add visible supports, stair landings and basin floors to this estimate. A visible undercroft needs a finished soffit and columns. Buried voids can stay empty.

Build the hero from its approach to its highest occupied level. Include one finished corner, a window bay, the entrance canopy, a representative interior and the roof edge for the first review. Finish its other bays and rooms before filling in the secondary buildings. Keep a copy of each module on its local origin. Rotate it, check the transformed bounds, then paste it at its surveyed floor height. Recheck doors where two occupied modules meet.

For a housing block, align the south-facing entry of `build_modern_villa` or the separate shop and residential entrances of `build_modern_apartment_block` with the public approach. For a civic complex, `build_curtain_wall_tower` has an east-facing skybridge connection at local floor Y=12. The default `build_modern_pavilion` has its gallery landing on the west at Y=12. Align the open ends of `build_modern_skybridge` along X and raise its local Y=0 deck to the common floor. Check the pavilion landing again if its height or depth changes. [Builder dimensions and orientation](../scripts/modern_kit.py)

## Give a curtain wall a readable cross-section

Choose the outer face of the slab band as depth zero. In a north-facing test bay at `z=0`, run the band across the floor edge at `z=0`, place piers or mullions there, and set the window run one block inward at `z=1`. Return each jamb from the frame to the glass. At the corner, meet a return pier or carry the recessed glazing around both elevations. This produces a shadow line on a bright slab even with plain glass.

Keep vertical mullions continuous across vision panels. Mask slab edges with a spandrel or an opaque band at each occupied floor. A double-height room can omit its internal intermediate floor and show a taller pane behind the same grid. At an entrance, deepen one bay for a covered landing, interrupt the sill at ground level and leave the opening clear. A canopy needs a wall return, columns or a visible connection to the floor plate.

Inspect a corner from an oblique street view, a perpendicular slice and inside the room. The slice must show separate frame and glass planes. The street view should reveal the window return, floor bands and canopy thickness. From the room check that a projecting band or opaque spandrel leaves a standing player's view out. Resolve pane connections and directional stair or slab states at the assembled corner.

## Let the palette follow the building

Choose the dominant structural block, the glass and a contrasting reveal before choosing accents. Use a consistent slab edge from the public approach round the corner. Spend warmer wood at sheltered entrances, soffits or occupied rooms. Reserve a more saturated finish for an identifiable element such as the stair or lobby wall.

Try `minimalist_white` for pale planes, `nordic_timber` for timber framing, `glass_skyscraper` for a dark mullion grid, `brutalist_warm` for a heavy concrete skin, or `biophilic_green` for a planted terrace. In a custom JSON document, `roles` holds weighted material mixes for the editor and `fittings` maps each builder slot to a single block state. A direct override such as `palette={"trim": "minecraft:black_concrete"}` keeps the other fittings at their defaults.
