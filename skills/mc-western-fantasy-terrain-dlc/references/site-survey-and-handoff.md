# Site survey and handoff

`survey_and_plan_site(site, *, style="medieval", seed=0)` returns a JSON-ready dict. The survey seed breaks scoring ties deterministically. Block positions use `[x, y, z]`. Anchors on land use supporting ground-block Y. Road points use walking Y, one block above ground. Inclusive X/Z rectangles are `[x0, z0, x1, z1]`.

## Survey decisions

- **Slopes.** Gradient magnitude comes from the terrain's smoothed height field in blocks of rise per horizontal block. Classify `flat` at ≤0.25, `moderate` at >0.25 through 0.65, and `steep` above 0.65. Check actual elevations before setting finished grades.
- **Hero site and vistas.** Rank usable ground by relative height, nearby platform area, defensive drop, grade, and edge setback. Headland and gorge scoring also considers distance from water. Low relief and the `modern`, `civic`, and `urban` styles prioritize a buildable core. Reserve its `core_rect` before siting lots. Test views from the gate and final approach two blocks above ground toward a target six blocks above the hero anchor. An interrupted ray records its first obstruction. Recheck with actual buildings and foliage.
- **Independent crossings.** Sample straight sections in both grid directions. Look for opposing banks with workable backing grades. For a gorge, sample opposing dry rim bearings above the wet channel. Favor narrow spans with good approaches and space between proposals. `span` is the horizontal distance between bearings and `wet_width` counts submerged cells between them. `max_depth` is the deepest water in the section. At depths ≤12 use `grounded_piers` seated into the bed. At >12 use dry abutments for a `clear_span`, or a `pontoon` for long, bank-to-bank spans with low approaches. Confirm bearing width, deck grade, and water clearance in section.
- **Waterfront bastion lines.** Trace the coast, gorge wall, or delta shore through a shallow shelf within three horizontal blocks of the shore. Each sampled shelf cell is one to twelve blocks deep. The first station, every third station, and the final station each carry an independent `seabed_y` and `footing_y = seabed_y - 2`. Carry each pier continuously to its footing and check adjacent cells across the full pier width before building a fortified arcade or watergate. The independent bridge depth rule applies to channel crossings. Shelf geometry governs the waterfront lines.
- **Harbors.** Seek at least four consecutive shore cells with slope ≤0.5 and ground no more than three blocks above water. Sample a berth up to 14 blocks offshore where the berth and both flanking cells connect to the map edge through water at least four blocks deep. Check clearance for the intended vessel before building.
- **Roads.** Connect the gate to usable crossing banks and a reachable harbor where available, then market and hero approach. Land legs use cardinal A* with costs that increase with elevation change and slope, plus a steep-cell surcharge. Dry steps change by at most one block. A bridge leg refers to a sampled crossing by ID and contains its two approaches. Other legs stay on dry ground.
- **Parcels.** Place street-facing rectangular lots beside the road. Every cell is dry and flat or moderate. Reserve the hero core and reject overlapping lots or lots with more than four blocks of relief. The anchor records natural grade at the street-facing entrance. Choose `flat_townhouse`, `slope_house`, `terraced_row`, `plaza`, or `landmark` from the footprint, relief, and proximity to civic sites.

## `site_manifest.json` schema

All grids have exactly `depth` rows of `width` entries and use `grid[z][x]`. Coordinates use local +X east, +Y up and +Z south. A `Point` has three integer entries, a `Rect` has four, and `Facing` is `north | east | south | west`.

| Top-level terrain field | JSON type |
| --- | --- |
| `schema_version` | Integer `1` |
| `archetype` | One of the [six archetype IDs](terrain-archetypes.md) |
| `width`, `depth` | Positive integers |
| `seed`, `min_y` | Integers. The base `min_y` is the minimum of `height_grid` minus four. |
| `water_y` | Integer or `null` |
| `backfill_solid`, `vegetation` | Booleans |
| `climate` | `temperate`, `cold`, or `dry` |
| `height_grid` | Grid of integers giving the top ground or bed block Y |
| `surface_grid` | Grid of `water`, `shore`, `meadow`, `hillside`, `cliff`, `ridge`, or `summit` |
| `slope_grid` | Grid of finite nonnegative numbers giving grade rounded to four decimal places |

| Top-level package field | JSON type |
| --- | --- |
| `style`, `survey_seed` | Nonempty building brief string and integer survey seed |
| `slope_counts`, `slope_class_grid`, `buildable_grid` | Counts by class, class strings, and booleans for dry buildable ground. Both grids use `[z][x]`. Counts include submerged terrain. |
| `hero_site`, `vistas` | `Hero` or `null`, and array of `Vista` |
| `crossings`, `waterfront_bastion_lines`, `harbor_sites` | Arrays of `Crossing`, `BastionLine`, and `Harbor` |
| `road_nodes`, `roads` | Object mapping node names to ground `Point` values and array of `Road` |
| `parcels` | Array of `Parcel` |
| `terrain_exports` | Object mapping selected `schem` or `litematic` formats to relative filenames |

```text
Hero        {anchor: Point, kind: "flat_core" | "defensible_high_ground",
             score: number, core_rect: Rect, surface: surface_grid enum, slope: number}
Vista       {from: node name, eye: Point, target: Point, corridor_width: int,
             visible: bool, first_obstruction: Point | null}
Crossing    {id: string, span: int, wet_width: int, max_depth: int, deck_y: int,
             bank_a: Point, bank_b: Point,
             bridge_mode: "grounded_piers" | "clear_span" | "pontoon"}
BastionLine {id: string, shore_facing: Facing, deck_y: int,
             shelf_trace: Point[], piers: Pier[]}
Pier        {anchor: Point, land_anchor: Point, seabed_y: int, water_depth: int,
             footing_y: int}
Harbor      {id: string, anchor: Point, shore: Point[], water_facing: Facing,
             berth: Point, berth_depth: int}
Road        {id: string, from: node name, to: node name, points: Point[],
             crossing_id: crossing ID | null}
Parcel      {id: string, rect: Rect, anchor: Point, front_facing: Facing,
             min_y: int, max_y: int, avg_slope: number,
             recommended_kind: "flat_townhouse" | "slope_house" | "terraced_row" |
                               "plaza" | "landmark",
             slope_class: "flat" | "moderate" | "steep",
             elevation_tier: "low" | "mid" | "high", waterfront_edge: bool,
             recommended_zone: Zone, site_evidence: object}
Zone        summit_landmark | harbor_waterfront | crossing_fortification |
            civic_market_plaza | contour_residential | cliff_carved_facade |
            outer_agrarian
```

Road node names are `gate`, `market`, `hero_approach`, and when connected `crossing_approach`, `crossing_landing`, or `harbor`. A bridge leg stores only its two walking-height thresholds. `shelf_trace` runs along the bed, while pier `anchor` and harbor `berth` are at the water surface.

Lists can be empty where the landform lacks a usable feature. Where a site has no buildable dry ground, `hero_site` is null and `road_nodes` is empty.

`save_site_package(site, plan, out_dir, stem="terrain")` returns the path to `site_manifest.json`. Use a separate output directory per site. Optional `export_format="schem"`, `"litematic"`, or `"both"` writes terrain files under `stem`. `mc_version` defaults to Java 1.21.4. The top-level `terrain_exports` maps formats to filenames relative to the manifest directory and is empty for a JSON-only handoff.

`TerrainSite.save_manifest(path)` can also write the standalone terrain fields. `TerrainSite.load_manifest(path)` reconstructs the natural canvas from the saved grids and settings and preserves any package fields. `load_site_package(manifest_path)` returns `(TerrainSite, survey_plan)`. Optional schematic files preserve the exported block canvas if you made manual edits. Apply the same placement offset to the schematic and manifest coordinates.

## Parcel zoning evidence

Read `recommended_kind` for the original footprint type and `recommended_zone` for its geographic use. The four parcel attributes and `site_evidence` extend schema v1. Earlier packages can be passed to the architecture classifier, which evaluates the saved geography. Keep the existing lot ID, rectangle and entrance when carrying a survey forward.

| Survey evidence | Meaning |
| --- | --- |
| `slope_class`, `elevation_tier` | Class the parcel's mean slope at the same 0.25 and 0.65 thresholds as the terrain. The anchor's height falls in the lower, middle or upper third of the site's dry elevation range. Sites with less than six blocks of dry relief use the low tier throughout. |
| `waterfront_edge`, `water_cell`, `water_distance` | The flag requires direct cardinal contact with water. The evidence gives the nearest wet cell's **bed** coordinates within four horizontal steps of the lot. A lake edge alone supplies no evidence of a berth. |
| `crossing_id`, `bank`, `bank_walk`, `harbor_id`, `shore`, `shore_walk`, `berth`, `berth_depth` | An eligible crossing bank or harbor shore lies within four dry steps from the lot, each rising or falling at most one block. The surveyed berth is on the water surface, connects to navigable water and is at least four blocks deep. Missing observations are null. |
| `dry_y_range`, `boundary_distance`, `hero_distance`, `market_distance`, `market_walk`, `junction`, `junction_distance`, `junction_walk`, `cliff_section` | Distances use the inclusive lot edge. A civic lot can reach the market or a junction in at most eight dry steps. A junction has at least three distinct road connections. A cliff section records `toe`, `face`, `rise` and `run` for at least four blocks of rise in at most four outward blocks, with a steep face. |

The street-lot hint checks for a reachable bridgehead first. A harbor lot needs a usable shore and low waterfront land. A summit needs high-tier ground near the defensible hero. A civic lot needs a flat site by the market or a junction. A cliff gallery needs a measured rising face. A farm needs gentle outskirts away from the hero and market. Remaining street lots take contour housing. Available features vary by landform. The architecture classifier can also evaluate a surveyed crossing or summit outside the street lots. [Survey implementation](../scripts/site_survey.py)

## Handoff to the building crew

1. Load the combined package. Mark the core, water datum, bearings, roads and each vista's eye, target and corridor width on the same local grid.
2. Pass the manifest to `classify_parcel_zoning` and `plan_cluster_layout` in the architecture skill's `terrain_adapter`. Compare the zone and its evidence with the rotated roof, doorway, cellar and yard footprint. A steep ledge takes a carved gallery, retaining wall or switchback. A low navigable shore can take a working quay.
3. Pick the threshold support Y, then inspect the cut and fill in section. Take solid masonry down to each low-side bearing, widen the exposed plinth toward its toe and line the uphill cut.
4. Join the lower door cell to a real street support. Road points use walking Y, so the support for `[x,y,z]` is `[x,y-1,z]`. Align or turn the module before calling `fuse_building_to_terrain` with its XYZ translation. Verify the completed stair reaches its street in both directions.
5. Reserve four blocks outside the footprint for the apron. Blend gravel and masonry by the door into the surveyed soil, stone or planting, keeping road surfaces, water and sightlines clear. Inspect the doorway, low-side bearing and nearest road turn on the assembled terrain. [Architect's five-step workflow and placement API](../../mc-western-fantasy-architect/references/building-craft-and-zoning.md#five-steps-from-terrain-to-street)
