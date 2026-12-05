# Medieval and fantasy city planning

## Terrain-First planning

Generate and survey the natural site with `mc-western-fantasy-terrain-dlc` / 西幻建筑DLC 地形. Load its `site_manifest.json` through `scripts/terrain_adapter.py`, then check the `hero_site` approach and use the surveyed `roads`, `parcels` and `waterfront_bastion_lines` to place the district. Fit foundations to the grade and sample the seabed before designing wall walks and crossings. [Terrain handoff and placement](terrain-integration.md#stage-3--architecture-adapts-to-surveyed-terrain)

## Eight backwards-compatible abstract blueprints

The legacy `generate_city_plan` layouts give schematic positions for older workflows. The following briefs describe how to build out each plan. Dimensions are in blocks.

### Concentric ring

`concentric_ring` places two paved rings around a central crown. Bend housing rows around the outer ward, put guild courts on the next tier and give the inner keep or cathedral the highest roof. Follow the southern radius inward from the gate, framing the same tower through successive portals. Leave a square at the inner threshold and step neighboring eaves down toward the outer wall. This layout fits a broad hill or basin.

### Tidal pyramid

`tidal_pyramid` builds upward on an asymmetric tidal rock. Set the harbor, storehouses and water gate at the base, put houses along the spiraling flank lane and draw the upper precinct tight around the northern summit abbey. Draw the roof envelope as a triangle in the southern causeway elevation. Keep mudflats, tidewater and the long causeway open so the first roof appears beyond a wide foreground. Give the causeway a dry landing at the gate.

### River peninsula

`river_peninsula` follows a tongue of land enclosed by an oxbow. Place a gate at its western neck, run the market spine between two working banks and anchor the eastern prow with a keep or civic tower visible from the far shore. Freight doors face the quay and shop doors face the spine. Leave a landing square at the bridgehead and water around the headland. Lower the warehouse ridges toward the tip so they clear the tower's silhouette from across the river.

### Gorge fortress

`gorge_fortress` puts two defended shelves on opposite sides of a cut. Land the diagonal crossing on solid abutments, put the outer ward on the western approach shelf and carry the route through the far gate to the northeastern keep. Concentrate barracks and stores on the ledges. Preserve the entire drop below the crossing and a visible strip of ravine beyond it. From the near parapet, the far bridge tower should frame the keep and both cliffs should read below the deck.

### Canal republic

`canal_republic` divides low ground into islands and quays. Follow the S-bend of the grand canal by boat. Use the three cross channels for freight, with workshops at water doors and housing on the lanes behind. Set the council hall and campanile on the civic island where a bridge discharges onto an open piazza. Sight along the canal under the crossing, past low roof bands and up the campanile. Leave clear turning water in front of the hall.

### Star citadel

`star_citadel` needs room for a five-point moat, projecting bastions and recessed curtains on a low, open site. Put guardrooms at the tips, barracks inside the curtains, the drill ground behind the southern gate and the command keep on the inner axis. Keep the ditch and sloping outer apron clear around every point. From the gate approach, the low angular parapet supplies the foreground and the inner keep rises above the central portal.

### Acropolis and lower town

`acropolis_lower_town` places the sanctuary above three rectangular public courts. Wrap market lanes and houses around the foot, cut a landward stair up from the southeastern lower town and reserve the northwestern plateau for a temple or palace precinct. Use the courts as an agora, stoa forecourt and exercise ground. Open the summit terrace toward the valley. Preserve enough exposed escarpment to see the boundary between roof bands, with the summit pediment clear of the lower roofs.

### Ridge pass

`ridge_pass` stretches a settlement along a curved highland saddle between lakes. Chain a pass gate, caravan court and high watch keep from the southwestern approach to the eastern crest. Fit stables and workshops into level pockets, then tuck houses against the sheltered slope. Keep a gap in the roofline at the saddle and an open view down each side. From the low approach, separate towers overlap along the ridge and reveal the higher keep at the last turn. Check the return view from the opposite pass.

## Axes, scale and terrain

Mark the first place a player can see the hero, the landing where its full elevation comes into view and the threshold where a player enters it. For a monumental city, start with a 21–29-block processional avenue and a gate 26–38 blocks high overall. At width 27 the avenue can carry a central carpet or reflecting pool with two dry side walks. Repeat paired colonnade bays at nine-block centers along the edges. At the last bay let the court widen and the columns end, so the hero fills the opening. In a gorge or canal, the open width can include water beside the dry walking route. These are design dimensions. Record source-frame ratios in pixels, mark obscured endpoints as unmeasured and compare block dimensions on the finished site. [Timestamped visual studies](epic-monumentality.md#visual-evidence)

Measure a section from gate eye `E` to a recognizable feature on the hero at height `T`. For distance `d` along a total horizontal run `D`, the sightline is at `E + (T−E) × d/D`. Keep roofs and trees below this ray and place the soffit of any portal above it. Trace a second ray to the opposite shoulder of the hero to protect its visible width. A ridge, bank or cliff can frame the view on either side. Place a two-block doorway or a market stall at the edge of a large pier so its scale reads from the street. [Monumental proportions and placement](epic-monumentality.md)

## 1. Lay out the site

Mark gate, bridgehead, market and landmark coordinates and walking levels. Draw the gate-to-market route around spurs or fan streets out from the square. Follow ridges, riverbanks and changes of grade with short wall runs that close into a polygon. Reserve level landings at both ends of a stair or bridge.

### Generate a legacy masterplan

With the skill's `scripts/` directory on the Python path, pass one of the eight IDs above to `generate_city_plan(archetype, *, width=320, depth=320, seed=0)`. Each dimension must be at least 64. The result is a JSON-compatible planning dictionary. Use its coordinates to grade the site, size buildings and pave routes. [Builder API](../scripts/fantasy_kit.py)

```python
from fantasy_kit import generate_city_plan

plan = generate_city_plan("gorge_fortress", width=320, depth=256, seed=11)
hero = next(plot for plot in plan["plots"] if plot["id"] == plan["hero_plot_id"])
x0, z0, x1, z1 = hero["rect"]
hero_width, hero_depth = x1 - x0, z1 - z0
hero_x, hero_z = hero["anchor"]
```

- **Footprints.** X increases east and Z south. `rect` is half-open, so the final included floor cell is `(x1−1,z1−1)`. Fit roof overhangs, buttresses and entry stairs inside the allocated rectangle. Put the module's floor block at `base_y` and align a surveyed local point with `anchor`. Compare `base_y + recommended_height` across plots before fixing roofs. Match `plot["zone"]` to its record in `zones`.
- **Grade.** Read the `polygons` and `elevation` of each `terrain_bands` record, then survey banks and bearing levels at each crossing. A plan may use one elevation for several separated shelves. Reserve enough run to climb the rise between adjacent thresholds and leave a flat landing at each door.
- **Vistas and open ground.** The main route in `vistas` finishes at `hero_anchor`. Its width scales with the shorter site dimension and is 27 blocks at 320 × 320. Both `vistas` and `lanes` carry a full corridor `width` for each `polyline`. Stake half that width on either side of each segment and carry it round the bends. Residential plots clear both ribbons. `negative_space_area` sums the unique cells in the `water` and `plaza` polygons. `negative_space_ratio` is that sum divided by `width × depth`. A vista contributes to this measure only where it crosses those polygons. Check roofs, bridgeheads and tree canopies from the street.
- **Parcel scale.** A 64-block dimension suits a compact layout study. Measure each finished module before choosing a parcel. A `build_organic_townhouse("l_shape", width=15, depth=13)` uses a 19 × 17 envelope including projections. On a narrow site choose smaller custom cottages or expand both plan dimensions to fit the street library. Compare the built hero and median house heights against `metrics["hero_to_median_residence"]`, measuring from each building's supporting floor.

| Street decision | Construction cue and source |
| --- | --- |
| Main street and lanes | Mark a curve one block wide. Vary the length of its straight runs before stepping sideways, then widen it. Feed a narrow earth lane into the inside of a wider paved bend. Peg the door thresholds before fixing the verge. [Road guide at 12:02](https://www.youtube.com/watch?v=eSprODXIBvM&t=722s) · [Junction at 15:03](https://www.youtube.com/watch?v=eSprODXIBvM&t=903s) |
| Hillside streets | Set doorways on level landings between short flights. Retain the uphill side and let the next chimney, tower or roof appear above the turn. Check that view from the foot of the stairs. [City starting tips at 03:03](https://www.youtube.com/watch?v=oXu26UqBgoc&t=183s) · [Street view at 05:21](https://www.youtube.com/watch?v=oXu26UqBgoc&t=321s) |
| Working districts | Bring supplies from the water gate along a usable quay to workshops and warehouses. Reserve a shore site for a mill and run a path along the edge of terraced fields. [City layouts, waterfront at 12:13](https://www.youtube.com/watch?v=oZM5ObbnsVI&t=733s) · [Marked work yards at 22:24](https://www.youtube.com/watch?v=oZM5ObbnsVI&t=1344s) |
| Public squares | Let an approaching street open between angled frontages. Set a fountain or market cross where two approaches can see it. Keep a continuous lane around it and recess stalls along the edges. [Fountain court at 03:46](https://www.youtube.com/watch?v=oZM5ObbnsVI&t=226s) · [Town guide market at 31:12](https://www.youtube.com/watch?v=59h6blc3uMo&t=1872s) |

## 2. Finish hero landmarks first

Give the cathedral, keep, palace, water gate or town hall its own builder and canvas. Mark the entrance level, ridge height and footprint including projections. Finish the facade, roof junctions, rooms, stairs and lighting. Run `validate(hero)`, walk from the entrance to the principal room, and inspect the plan, four elevations and isometric. Only then place the landmark. Check its silhouette from the gate and market before setting neighboring roof heights.

## 3. Build the street library

Prepare 5–8 distinct archetypes before placing rows. Combining `variant` and `frontage` on `build_organic_townhouse` gives six starting briefs here. Vary silhouettes, entrances and uses before repeating a design.

| Plan | Two distinct uses |
| --- | --- |
| `l_shape` | Turn a compact `home` (`width=15, depth=13`) toward a planted court. Open a wider `bakery` counter onto the lane and reserve its side return for deliveries. |
| `t_shape` | Face a `bookshop` wing toward the square. Set a deeper `home` (`depth=17`) back from a bend with its cross wing overlooking a garden. |
| `corner_jettied` | Turn a turreted `home` toward two streets. Mirror a three-storey `bakery` for a jettied rowhouse at the end of a terrace, with its oriel over the alley and its counter on the main street. |

Step each bay from recessed framed glazing through infill to projecting posts, sills or flower boxes. Divide long returns with bays, a stair or a lean-to. Join the cross gables above the rooms. Show dormers and chimneys from the street. Reserve four clear cells at the framed entry and at least three above any domestic stair to the bedroom. Use `mirror_x()` and quarter-turns with `rotate_y()` to fit the nearest street segment. Align the transformed doorstep, stagger setbacks and eaves, then vary palettes across neighbors. [Timber bays and valleys](style-medieval-town.md) · [Window boxes](style-village-buildings.md)

### Party walls, park and inhabited waterfront

**Zero-gap party walls.** Stake an entire row as one parcel. With four bays eight blocks wide, draw shared wall axes at X=0, 8, 16, 24 and 32. Each pair of neighbors shares the one solid divider, including at different floor heights. Close the exposed gable above the lower roof. Keep the divider free of external windows and carry both roofs to the junction. Put doors and light on the street and yard elevations. Vary the ridge height, gable profile, framed infill and doorway independently for each address. Keep opposing signs and street banners clear of the walking route. In the tutorial the new timber frame touches the existing frontage and the lower gable steps up against the taller house. [Second frame 19:10](https://www.youtube.com/watch?v=cNnIV_d74Js&t=1150s) · [Touching gables 23:00](https://www.youtube.com/watch?v=cNnIV_d74Js&t=1380s)

**Walled conifer park.** The kit adapts the open green flank seen in Arks City into an enclosed conifer park. Reserve a whole block beside the dense row or at the foot of the citadel. Return a low masonry wall at each corner and pair the gate with a real street approach. Take a path between irregular groups of conifers, leaving a lawn or open diagonal to a landmark. Set the tallest trees behind this sightline, with the trunks and the ground plane visible from the entrance. In the plan view the continuous green break should be wide enough to separate roof districts. Record its planted area separately from the planner's water-and-plaza metric.

**Inhabited bridge waterfront.** Mark the route twice, along the middle of the deck for pedestrians and under the widest arch for boats. Align roofed gate passages with the street on both banks. Give shops doors on the deck, windows toward the water, and projecting rooms a visible pier or bracket underneath. Vary gable heights so the crossing keeps a low stretch between the two towers. Return a quay to a bridgehead stair so a player can walk from the landing into a shop. Inspect the structure from the waterline for continuous arches and from the deck for thresholds, signs and a clear path. A bridge-village build shows projecting timber rooms above continuous masonry, a shop-lined passage and alternating gable widths. [Bridge elevation 03:54](https://www.youtube.com/watch?v=CxhQrIVLvMI&t=234s) · [Street 06:30](https://www.youtube.com/watch?v=CxhQrIVLvMI&t=390s) · [Roofline 10:24](https://www.youtube.com/watch?v=CxhQrIVLvMI&t=624s)

| Builder | Before placing |
| --- | --- |
| `build_party_wall_rowblock(units=4, bay_width=8, depth=11, *, street_banners=True, style="medieval", palette=None, seed=0)` | The row runs east–west. At defaults the shop floors are at Y=0, with doors at X=2,10,18,26 on Z=10 facing south. The covered arcade occupies Z=11…12 and the street center is Z=17. The kit fastens each banner line between a projecting jetty and a mast at Z=20. Set `street_banners=False` for an open frontage. |
| `build_inhabited_fortified_bridge(span=63, width=25, *, water_y=-8, seabed_y=-16, style="medieval", palette=None, seed=0)` | Road floor Y=0, running from X=0 to span−1. Align both bank streets to Z=0. Keep the five-wide center clear through the gate (Z=−2…2). Shops face the deck at Z=±5 and their lofts sit at Y=5. Run the host river along ±Z through the central arch and seat the piers at the surveyed bed. |
| `build_pinnacle_lake_bridge(span=49, width=7, *, water_depth=8, deck_height=8, style="gothic", palette=None, seed=0)` | Runs along +X, centered on Z=0. Local water occupies Y=0 and the floor is at `deck_height`. Survey the bed at Y=−`water_depth`. At depths through 12 use the flared pier feet. In deeper water seat the two ends of the clear span on dry bank ledges. |

**Arks City.** In Alsace's city film, a high view reveals a continuous field of russet pitches with white gable ends and taller towers. At street level the timber elevations rise around a small market. A later aerial separates the projecting mass of the citadel from tightly packed streets on one side and a green slope on the other. With `arks_terracotta_city`, alternate russet and orange by whole roof or wing and keep plaster within its dark timber frame. Carry a buff sandstone middle tier on the dark citadel base and finish with a charcoal crown. Give the hill one open flank so the upper mass can be seen from below. [Roof field 00:57](https://www.bilibili.com/video/BV1Ce4y1J79B/?t=57) · [Market 01:22](https://www.bilibili.com/video/BV1Ce4y1J79B/?t=82) · [Citadel and green flank 02:27](https://www.bilibili.com/video/BV1Ce4y1J79B/?t=147)

**White Cloud City in the Lake.** For the named lake-citadel brief, keep the water and green islet slopes exposed between the two crossings. Place a narrow pinnacle bridge at shore level, then cross the gap above it between two gallery doors. Sight from the bank to keep the open strip of lake, dark roof and pale needle tips legible together. Use `monochrome_sanctuary` on the citadel and place the largest rose on the elevation facing the approach. The brief supplies the composition. The cathedral studies document the construction of its component arches and spires. [High Gothic carving and source frames](fine-detailing.md#high-gothic-gables-and-needle-spires)

## 4. Join and walk the districts

Connect thresholds, stair landings, bridges and plaza entrances. Put market counters, benches, trees and lamps in the margins. Carry a curb around a formal walk and feather a field path into coarse ground, grass and short fence runs. Walk from a gate past a stall to the hero entrance and up its stair. Check clearances under jetties and repeat the walk after placing trees and fixtures. [Town guide, curved curb at 13:59](https://www.youtube.com/watch?v=59h6blc3uMo&t=839s) · [Field approach at 33:24](https://www.youtube.com/watch?v=59h6blc3uMo&t=2004s)

For a standing player on a full floor block `(x, F, z)`, set `eye=(x+0.5, F+1+1.62, z+0.5)` in `render_first_person_view(city, "gate.png", eye=eye, target=hero_shoulder)`. `target` is a world point. Save three views at the same vertical field of view. From the gate, read the entrance between repeated supports. From the dry avenue walk, check for an open arch at the crossing. From the stair, look up at the upper facade against the sky. [Preview renderer](../scripts/preview_render.py)

## Architecture-first block budget

Start hills, plazas, walls and terraces with a walkable top and retaining shell. Align the south stair of `build_terraced_platform(width, depth, height, backfill_solid=False)` with its street. A 31 × 25 × 8 shell saves 3,710 blocks for buildings and interiors. Seat `build_plaza_fountain(radius=5)` with its paving at street level.

Require **≥18% detail per standalone building**. Count stairs, slabs, trapdoors, walls, fences, glass panes, lantern fixtures, chains, banners, bars, buttons and doors once each. Divide by the module's occupied cells. In the training repo use `forge.describe_palette(building.palette_counts())["details"]["density"]`. Inspect each elevation as well. Roof stairs can conceal a blank facade in the total.

Finish every shell, facade, roof, furnishing and light before backfill. Measure the remaining budget against `len(host.blocks)` after assembly so overlaps count once. For the same terrace, `solid.blocks.keys() - hollow.blocks.keys()` gives the optional fill cells. Apply only surplus fill from `backfill_solid=True`, leaving cellars, drains and passages clear.
