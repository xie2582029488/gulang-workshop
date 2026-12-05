# Terrain archetypes

`generate_natural_terrain(archetype, *, width=160, depth=160, seed=0, water_y=None, backfill_solid=False, vegetation=True, climate="temperate")` returns a `TerrainSite`. X and Z start at zero. Y is the actual Minecraft elevation. Wet archetypes use water Y=62 when omitted. The dry archetypes use a terrain datum of 62 and accept an explicit water level. The examples use 128 × 128 blocks so the banks, shelves, and building sites have room to develop.

| Archetype | Relief and hydrology | Natural siting cues |
| --- | --- | --- |
| `river_valley` | A meandering, generally shallow channel with low banks, floodplain shelves, and rolling uplands. | Compare narrow reaches with room behind both banks. Use the gentle floodplain for access and rising ground for prominent buildings. |
| `river_promontory` | A broad river bends around a west-bank rock spur. A narrow eastern cliff, gentler southern shoulder and low opposite floodplain share the channel. | Survey the crag for a summit building, the shoulder for contour streets and the narrows below the spur for a crossing. |
| `coastal_headland` | A projecting bluff, sheltered cove, shallow nearshore shelf, and deeper offshore bed. | Look for a cove landing and a bluff crest set back from the cliff. Trace fortifications along the measured shelf. |
| `mountain_gorge` | A narrow incised river between steep rock walls, rim benches, and higher plateaus. | Sample bridge bearings on both rim benches. Judge the whole section, including the drop from deck to water. |
| `highland_ridge` | An undulating crest broken by saddles and branching shoulders. Dry by default. | Use saddles for contour approaches and broader summit platforms for landmarks. |
| `tiered_hill` | Rounded, irregular benches at several elevations, with steeper transitions between them. Dry by default. | Run roads around the shelves and reserve longer approaches at the breaks in grade. |
| `marsh_delta` | Distributary channels, low levees, muddy shallows, and a widening estuary. | Keep roads and parcels on firmer high ground. Check continuous navigable water before placing a landing. |

## Surface materials

Seeded relief combines broad noise with smaller variations. The exposed stone, andesite, tuff, and deeper deepslate are grouped into warped four-block bands so visible rock courses continue across adjacent cells. Scree collects below local rises using cobble, gravel, and andesite. Shore and bed materials alternate sand and gravel, with mud in parts of the delta. Source water fills each wet column to `water_y`.

Buildable soils can carry grass, dirt, and moss. Set `vegetation=False` for a bare survey canvas. With vegetation enabled, ground cover and oak or spruce placement are deterministic and vary with climate, exposure, and slope. `cold` favors spruce and `dry` reduces cover. Survey grids record bare terrain beneath any plants.

## Hollow-shell budget

The default canvas uses a thin top shell, extra thickness where steps expose rock, support beneath gravity blocks, walls around the footprint, and a stone base at `min_y`. The base sits four blocks below the lowest ground. `backfill_solid=True` fills every column down to that base. Hollow sites can need local backfill wherever architectural foundations extend below the surface shell. Keep the same terrain parameters when comparing material budgets.
