---
name: mc-western-fantasy-terrain-dlc
description: Generate natural Minecraft Java landforms and survey them for Western fantasy settlements. Use for terrain canvases, defensible sites, crossings, harbors, contour roads, buildable parcels, and site_manifest.json handoffs.
---

# 西幻建筑DLC 地形

Use Python 3.10+ and the standard library. Put this skill's `scripts/` on the Python import path.

## Stage 1 · Natural Terrain Forge

Choose a landform, dimensions, seed, and climate from [Terrain archetypes](references/terrain-archetypes.md). Call `generate_natural_terrain(...)` in `terrain_forge.py` to obtain a `TerrainSite`. It holds the natural block canvas, bare-ground heights, surface categories, and slopes. Keep hollow terrain for schematic builds. Choose solid backfill if the build needs continuous subsurface mass.

## Stage 2 · Site Survey & Handoff

Call `survey_and_plan_site(site, style="medieval", seed=0)` in `site_survey.py`. Review the connected route, sightline obstructions, crossing beds, waterfront footings, and lot grades before committing architecture. See [Site survey and handoff](references/site-survey-and-handoff.md) for the design rules and manifest contract.

For file handoff, use `save_site_package(site, plan, out_dir, export_format="schem")`. Keep the schematic beside the returned `site_manifest.json`. Use `load_site_package(path)` to recover `(site, plan)` in Python.

Run [the river valley and coastal headland demo](examples/demo_river_valley_survey.py) to check both stages and the handoff. It saves its packages under `examples/demo_output/`.

## Stage 3 · Architecture

Pass the terrain canvas and survey or the exported files to `mc-western-fantasy-architect`, `mc-modern-architect`, or the requested architecture skill. Carry coordinates, elevations and the water datum together. [Check parcel zoning, street access and the four-block apron](references/site-survey-and-handoff.md#handoff-to-the-building-crew) before committing the final footprint.
