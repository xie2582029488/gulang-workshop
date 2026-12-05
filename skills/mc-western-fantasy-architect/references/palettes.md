# Choosing materials

`load_palette(name)` takes a preset filename stem and returns editable weights by role. Pass the name or mapping to builders with a `palette` parameter. Sample adjacent fields in building coordinates with a common weathering seed. [Material helpers](../scripts/fantasy_kit.py)

## Hue & Value Playbook

1. **Read the tower from the gate.** In a grayscale thumbnail, keep the plinth darkest, walls mid-light and roof or trim distinct against the wall. If the roof merges into the wall, change a whole pitch. Zeeno starts with a neutral frame and subdued walls, then adds the dark roof edge and focal color. [Zeeno, 08:35](https://www.youtube.com/watch?v=oweLF4evl7E&t=515s)
2. **Set the color of the light.** In sun, carry blue, violet or cyan shadows through a quiet middle to yellow, orange or cream highlights. Under cold moonlight, shift from warm dark recesses to pale blue-gray faces. Desaturate the swatches under equal light to check that each rank brightens. [The Loosest of Gooses, equal values at 03:29](https://www.youtube.com/watch?v=--H4jQ5-z1E&t=209s) · [Warm and cold light at 16:40](https://www.youtube.com/watch?v=--H4jQ5-z1E&t=1000s)
3. **Budget the visible elevation at about 60/30/10.** Give 60% to calm mid-value wall, 30% to a connected roof or timber frame and 10% to the focal accent or lighting. A small saturated rose window can draw the eye from the gate. The ratio adapts Snarple's demonstration of proportional contrast. [Snarple, 18:16](https://www.youtube.com/watch?v=jrCNMHACGik&t=1096s)
4. **Paint ambient occlusion (AO) at contacts.** Recess the glass. Darken the reveal and buttress root by one rank, the deepest joint under the eave by two. Return to the wall value toward the exposed lip. [BdoubleO100, floor and eave shadows at 14:45](https://www.youtube.com/watch?v=EHRCJM3hiZI&t=885s)
5. **Keep microtexture inside its value band.** Lay terracotta or granite in small, same-value patches within brickwork. Dither between neighboring ranks at their edges with a common seed. Thin moss outward from damp joints. Replace high-contrast salt-and-pepper pockmarks wherever they interrupt the arch in the street view. [Ro11en, broken bands at 03:17](https://www.youtube.com/watch?v=ED8ZuRG7qIQ&t=197s) · [Moss transition at 04:46](https://www.youtube.com/watch?v=ED8ZuRG7qIQ&t=286s)

### Block ramps from shadow to light

| Builder preset | Five primary blocks in value order | Where to put the color |
| --- | --- | --- |
| [`warm_terracotta_hue_shift`](../assets/palettes/warm_terracotta_hue_shift.json) | Blue terracotta → purple terracotta → bricks → white terracotta → smooth sandstone | Cool the gate base, carry brick across its piers and pick out the sunlit arch with sandstone. |
| [`twilight_prismarine_gothic`](../assets/palettes/twilight_prismarine_gothic.json) | Polished blackstone → dark prismarine → waxed weathered cut copper → polished diorite → bone block | Place blackstone at the feet of buttresses and keep the pale upper ranks for the gallery and carved crest. |

Elven ramps keep both primaries and texture partners metal-free. The `elven` ramp uses dark prismarine → prismarine → prismarine bricks → cut sandstone → bone block. For other styles, `allow_metal=False` applies the same filter. Both kits expose the three signature ramp names, including `bauhaus_hue_shifted_modern`. [Ramp and surface API](../scripts/color_theory.py)

Each band exposes its `primary` and same-value `partners`. In `BLOCK_COLORS["minecraft:bricks"]`, `value` is linear luminance from 0 to 1, `hsv` gives hue, saturation and brightness, and `texture_noise_class` describes grain. The inclusive bounds below select the masonry panel beneath a projecting roof.

```python
from builder_core import VoxelCanvas
from color_theory import (
    apply_recess_ambient_occlusion, apply_vertical_value_gradient,
    build_hue_shifted_gradient,
)

wall = VoxelCanvas()
panel = ((0, 0, 0), (12, 8, 0))
wall.fill(*panel, "stone_bricks")
wall.fill((0, 9, -2), (12, 9, 1), "deepslate_tiles")
ramp = build_hue_shifted_gradient("warm_terracotta_hue_shift", steps=5)
apply_vertical_value_gradient(wall, panel, ramp, target_blocks={"minecraft:stone_bricks"}, seed=17)
apply_recess_ambient_occlusion(wall, panel, gradient=ramp, recess_darkening=2)
```

For a moonlit variant, pass `shadow_shift="warm", highlight_shift="cool"`. The warm terracotta ramp then rises from gray terracotta through red terracotta, light gray terracotta and purpur block to clay.

Inspect the facade with `audit_color_hierarchy(canvas, bounds=facade_bounds)` from `color_theory`. It groups measured colors on visible vertical faces in CIELAB and labels their area shares `field`, `structure` and `accent` from largest to smallest. From the gate, trace the actual frame along the piers and check that the accent draws the eye to the portal or focal window. For a grounding issue, compare the lower and upper wall in grayscale. The audit measures this difference in perceptual lightness (L* scaled to 0–1). For deliberate monochrome, `allow_monochrome=True` waives the hue-shift check and retains the value and distribution checks.

## Preset fittings

| Preset | Material cue |
| --- | --- |
| [Gothic](../assets/palettes/default_gothic.json) | Blue and red glazing behind dark tracery, deepslate below polished-andesite frames. [Window](https://www.youtube.com/watch?v=Hn2i6Sith4A&t=0s) |
| [Half-timber](../assets/palettes/medieval_half_timber.json) | Cobbles and brown lower walls, spruce framing, quartz and calcite infill, brick roof. [Jetty](https://www.youtube.com/watch?v=sK2TL4NM7aI&t=2086s) |
| [Pale oak and slate](../assets/palettes/pale_oak_slate.json) | Pale timbers under dark cross gables. The `roof_edge_stair` fitting picks out the deepslate-brick verge. [Tavern](style-village-buildings.md#pale-oak-tavern) |
| [Fortress](../assets/palettes/castle_fortress.json) | Rough stone into ashlar, continuous parapet cap and dark slate over covered towers. [Wall](https://www.youtube.com/watch?v=lSfP0_e4MnM&t=1320s) |
| [Wizard](../assets/palettes/arcane_wizard.json) | Crimson roof, tuff and deepslate supporting a purple oculus, amethyst and cool light. [Crown](https://www.youtube.com/watch?v=rS0fpKM2FUw&t=2425s) · [Window](https://www.youtube.com/watch?v=rS0fpKM2FUw&t=3240s) |
| [Wood-Elf woodland](../assets/palettes/elven_fantasy.json) | Birch and sandstone infill, stripped oak frame, stripped birch columns. Pair waxed oxidized/weathered cut copper with dark oak soffits. [Elven guide](style-arcane-elven.md#wood-elf-hall-and-canopy) |
| [Rivendell High-Elven](../assets/palettes/high_elven_rivendell.json) | Smooth quartz, calcite and polished diorite around fluted quartz shafts. Pair waxed oxidized cut copper and dark prismarine with warped soffits and pale oak joinery. [Elven guide](style-arcane-elven.md#high-elven-valley-sanctuary) |
| [Monochrome sanctuary](../assets/palettes/monochrome_sanctuary.json) | Mid-grey plinth, white quartz and calcite shafts, blackstone outlines and dark slate roofs. Reserve amber clerestory glass and amethyst for focal points. |
| [Arks terracotta city](../assets/palettes/arks_terracotta_city.json) | Dark stone shopfronts, cream plaster between timber posts, russet and burnt-orange roofs. Buff sandstone picks out the middle of the citadel beneath its charcoal crown. |
| [Celestial sky garden](../assets/palettes/celestial_sky_garden.json) | Carry pale quartz and sandstone arches around prismarine-lined water. Use gold at selected joints and let azalea and cherry break the terrace edge. |
| [Enchanted Feywood](../assets/palettes/enchanted_feywood.json) | Set warped timber against spruce and mossy masonry. Use amethyst and living light for accents on metal-free canopy platforms. |

Grade `foundation` into `plinth_cap`. Use `wall` and `upper_wall` for infill, `timber` for beams, `trim` at edges and `floor` on decks. Pair `roof` with `roof_stair` and `roof_slab`, then `ridge` and `finial`. Use `masonry_stair`, `masonry_slab` and `masonry_wall` for corbels, courses and slender uprights.

Fit `window` and `window_accent` between jambs with `shutter`, `sill` and `planter`. Complete both halves of `door`. Reserve `accent` and `light` for focal points. Use `load_fittings(name)` for preset-specific fittings.

Both Elven presets separate `column` and `railing` from wall infill. Place `eave`, `eave_stair` and `eave_slab` beneath the roof skin. Use `gilt` (gold block) sparingly on a crest or joint. Set `water` at a pool or lip, `water_light` (sea lantern) into its bed and `hanging_light` (lantern) under a beam. Group `foliage` around supports, with `flowering_foliage` at exposed edges. Face the `vine` fitting toward its support.

Author both presets in Java 1.21.4. Exporting to 1.20.1 or 1.19.2 converts pale oak to the corresponding birch piece and carries across axes, rail connections, door halves and trapdoor orientation. Waxed cut copper variants, dark prismarine and warped wood retain their forms and colors on both targets. [Version mappings](../scripts/version_compat.py)

For the monochrome spires, assign `spire_light` and `spire_dark` to whole ribs or needles. Each has matching `_stair` and `_slab` roles for the taper. Set `clerestory_glass` in deep openings and place a lantern behind it.

For Arks streets, use `ground_wall` below the jetty and alternate `plaster` and `plaster_warm` by house. Assign `roof_russet` or `roof_orange` to a whole pitch and carry its matching `_stair` and `_slab` roles to the verge. Grade `citadel_base` into `citadel_middle` through the lower courses, then into `citadel_crown` near the parapet. Both city palettes use block states available in all three supported releases.
