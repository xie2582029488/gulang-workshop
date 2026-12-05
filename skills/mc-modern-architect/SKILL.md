---
name: mc-modern-architect
description: Design and export modern Minecraft Java villas, towers, bridges, transit stations, arenas and shopping streets. Covers curtain walls, interiors, green roofs, waterfronts and civic infrastructure in 1.21.4, 1.20.1 and 1.19.2.
---

# Modern Minecraft Architect

Set the public approach, entry level, structural bay and occupied floor levels before choosing blocks. Draw one section through the entrance, upper floor and roof so the depth of the glazing, stair opening and terrace edge agree.

## Build from the hero outward

1. Reserve the hero building's footprint, street frontage and sightline. Build it on a fresh canvas with its entrance, stairs, facade corners and furnished interior. Check the street elevation and walk the route upstairs before repeating a bay or floor.
2. Spend the block budget on architecture first. Use hollow podiums, terrain and raised plazas. Finish the occupied floors, facade depth, roof silhouette and interiors before spending the surplus on hidden fill. [Massing, curtain walls and budget](references/modern-fundamentals.md)
3. Assemble secondary wings or neighboring buildings around the hero. Align door thresholds and floor levels at each joint. Connect the sidewalk, plaza, water edge and roof garden to the routes people will use. [Interiors, landscape and lighting](references/modern-interiors-urban.md)
4. Give interiors visible fixtures. Add sparse level 12–15 Creative light blocks in the upper part of a designated atrium or lobby when the build exceeds 10,000 placed blocks and has a substantial upper void, or when that void alone exceeds 10,000 air cells. Check it at night.
5. For a civic district, set the bridge deck, platform and concourse levels together. Sight the pitch from the upper seats, check shop signs from the opposite walk and trace the tower stairs to its sky garden. [Bridges, transit, arenas, neon streets and signature towers](references/modern-landmarks-infra.md)
6. **Deep-water bridges & underwater/subterranean shells.** Ground bridge piers to the seabed for water depth ≤ 12; above 12 blocks use a pontoon/floating bridge or long-span cable-stayed/suspension span (never dangling mid-water piers). Seal all 4 walls, floor, roof and glazed windows on underwater/subterranean builds and fully dewater interiors (`validate_watertight_shell`). [Water & subterranean rules](references/modern-landmarks-infra.md#deep-water-bridges-and-watertight-underwater-shells)

## Build and check

- Add the bundled `scripts/` to the Python import path. Builders in `modern_kit` return fresh `VoxelCanvas` modules and accept keyword arguments `palette=None, seed=0`. Pass a preset stem, JSON path, full palette document or semantic overrides. [Builders](scripts/modern_kit.py) · [Five presets](assets/palettes/)
- Place with `host.paste(module, offset)` after rotation or reflection. The canvas uses +X east, +Y up and +Z south. Paste overlays occupied cells, so cut doorways and stair openings out of the host before joining modules. [Canvas](scripts/builder_core.py)
- Run `validate(canvas)` and inspect detached components, state syntax and doorway reports. For a promenade with its walking surface on blocks at Y=4 above a lower waterbed, use `validate(canvas, ground_y=4)`. Trace upper routes separately and inspect the six views with `render_preview(canvas, path)`. [Validator](scripts/validator.py) · [Preview](scripts/preview_render.py)
- Run `export_canvas(canvas, stem, format="both", mc_version="1.21.4")` or select the requested target. Read back the .schem and .litematic at the same target version, then inspect the entrance, curtain-wall recess and interiors in the target viewer. [Exporter](scripts/exporter.py) · [NBT readers](scripts/nbt_io.py) · [Version mapping](scripts/version_compat.py)

With the standalone skill's `scripts/` directory on `PYTHONPATH`, run this from the project where you want the output.

```python
from modern_kit import build_modern_villa
from exporter import export_canvas
from nbt_io import read_litematic, read_schem
from preview_render import render_preview

villa = build_modern_villa(palette="nordic_timber", seed=7)
paths = export_canvas(villa, "out/villa", format="both", mc_version="1.21.4")
render_preview(villa, "out/villa.png")
assert read_schem(paths["schem"]).blocks == read_litematic(paths["litematic"]).blocks == villa.blocks
```
