# Elven halls, Rivendell sanctuaries and arcane towers

## Core Elven Material Rule: Nature-First, Minimal Metal

Elves live in harmony with nature, so **metallic blocks and heavy ironwork should be rare or avoided** in Elven architecture:
- Avoid bulk metal surfaces and industrial fittings (`iron_block`, `iron_bars`, `chain`, `anvil`, `hopper`, `netherite`, heavy `copper_grate` / `copper_block` expanses).
- Prefer natural and organic materials: pale stone (`quartz`, `calcite`, `diorite`, `smooth_sandstone`), timber (`pale_oak`, `birch`, `oak`, `warped` / `spruce`), `prismarine` / `dark_prismarine`, `moss_block`, leaves, vines, flowers, and tinted glass.
- For lighting and hangers, prefer organic/mineral lights (`shroomlight`, `sea_lantern`, `pearlescent_froglight`, `ochre_froglight`, `end_rod`, `glow_lichen`) and wooden fence/slab brackets rather than iron chains; keep any metallic accents (such as a delicate gilt finial collar or rare lantern) strictly minimal.

## High-Elven valley sanctuary

Start in section. Set a streambed, bridge landings, waterfall lip and upper hall floor. In plan, sight the high gable through the bridge approach and a gap in the trees. Let an exterior stair turn from the landing up to an open gallery. Put a small pavilion off that route where its arches frame a view of the falls.

Use `high_elven_rivendell` for quartz shafts, pale stone galleries and dark prismarine/verdigris roofs. Its warped eave courses define the underside in shadow. [Palette roles and older-version substitutions](palettes.md)

- **Grade and water.** Give the stream a bed and two banks. Feed the fall from a retained upper pool with one open lip and a lower catch basin. Leave air under the crossing and masonry under each abutment. From the approach, keep the waterfall visible beside the bridge.
- **Bearing and light.** Align each broad lower pier with a one-block upper shaft. For a six-block bay on a nine-block-high arcade, spring the arch halfway up the quartz pillar. Mirror inverted stairs above the shoulders and turn the curve upward into a narrow pointed or ogee crown. Set a hanging lantern behind the crown. Open the outer gallery to daylight and recess cyan or light-blue panes behind the inner jambs.
- **Roof hierarchy.** Establish one long, high ridge. Terminate the ridges of shorter cross wings against its pitch. For a concave section, run shallow slab courses outward from the wall plate and crowd the rises closer together near the ridge. Over the last few gable courses, flare both corners outward in plan and turn the tips up in elevation. Follow the edge with one slender pale verge. A darker warped-teal soffit separates it from the oxidized-copper and prismarine field.
- **Interior.** Pale-oak flooring warms the calcite and quartz shell. Keep the sightline from entry to rear gallery open. Set low seats below the glazing and concentrate tall shelving against solid piers. Suspend the water pavilion's warm lantern below the near eave so a visitor on the bridge can see it through the arches.

## Wood-Elf hall and canopy

Draw two pale end ribs before filling the long roof. Give each rib a narrow foot, a steep lower run and a gentler shoulder. Mark the door on the long axis. Where a side room breaks the slope, set its timber sill above the low eave and its shallow hood below the ridge. A pair of shutters and the shadow beneath the sill make the room legible from the path.

Use `elven_fantasy` for stripped birch uprights, warm oak framing, dark oak soffits and a verdigris roof. For a moss-covered variant, run `build_turf_roof(width, depth, turf="minecraft:moss_block")` over a smaller wing. Let the main gable keep its distinct trim and roof field. [Component library](../scripts/fantasy_kit.py)

Follow existing trees and grade with staggered slab steps. Keep one forecourt open and mass foliage around its edges. On a tree-supported variant, build floor bearers back to visible trunks or forked limbs. Leave a gap between leaf clusters to reveal the supports. Start vine trails from planted shoulders and keep the door, glazing and bridge rails clear. Carry a moss field across one roof plane, breaking it at a pale rib or wood verge. Inside, place bookshelves against posts and a low seat under a tall window.

## Elven modules

The following dimensions are local design choices for the kit. Socket descriptions use block coordinates before rotation. [Python component library](../scripts/fantasy_kit.py)

| Builder | Placement |
| --- | --- |
| `build_elven_swooping_roof(width=13, depth=19, overhang=2)` | Place the wall corner at X=Z=0 and run the ridge along Z. Reserve the overhang on all four sides. The low fascia reaches Y=−1 and finials rise above gilt collars to Y=`rise+3`. For depth ≥13 the long eaves lift twice along each side. |
| `build_elven_colonnade(bays=3, bay_width=6, height=9)` | Lay the arcade along X, with feet at `(i * bay_width, 0, 0)`. The next arcade shares its last pier at X=`bays * bay_width`. Seat the gallery beam above the crowns at Y=`height`. Set `draped=True` for foliage facing +Z. |
| `build_elven_gazebo(radius=6, height=8)` | Center the octagonal floor at the origin and meet a cardinal entrance at Y=0. Leave room for eaves reaching one block beyond the floor radius and a tip at Y=`height+roof_height+2`. |
| `build_elven_bridge(length=23, width=5, rise=3, arch_depth=5)` | Meet the two landings at `(0,0,0)` and `(length-1,0,0)`. Odd width includes both rails. The deck crests at Y=`rise` and each rib reaches Y=`-arch_depth` at the bank. Clear a channel beneath the crown. |

## Video observations

The five originals run 182.51 minutes in total. The study covers all 152 local keyframes. Fresh transcriptions of four original English recordings were aligned to 116 frame windows, including silent montage intervals. Lexiya's 36-frame packet includes ten legible on-screen instructions. A full-track audio check found no instructional narration. The local packet transcript files were inaccessible during this study. Measurements below belong to the tutorial examples. The kit dimensions above are original design choices.

| Study | Evidence in the sampled frames |
| --- | --- |
| Domed temple · 32 frames | Twelve posts surround a dark inner room. Pairs on the flat sides leave three clear blocks between them. Nine-block upper quartz shafts carry corbels and a continuous band. Build four converging primary ribs and their secondary starts before filling the dome panels with cyan glass. [Setting out 01:58](https://www.youtube.com/watch?v=RfBMsu3ifUQ&t=118s) · [Upper shafts 14:25](https://www.youtube.com/watch?v=RfBMsu3ifUQ&t=865s) · [Side ribs 31:02](https://www.youtube.com/watch?v=RfBMsu3ifUQ&t=1862s) · [Infill 33:12](https://www.youtube.com/watch?v=RfBMsu3ifUQ&t=1992s) |
| andyisyoda · 30 frames | The ground-founded house measures 24 long by 21 wide including its quartz ribs. Smooth sandstone bounds a four-block-high window. Lay out a quarter of the shell before repeating it. A bracketed oriel breaks one slope, while a stepped forecourt and hanging greenery connect the house to the trees. [Footprint 02:25](https://www.youtube.com/watch?v=2hoJi1AEz4I&t=145s) · [Window 08:35](https://www.youtube.com/watch?v=2hoJi1AEz4I&t=515s) · [Roof course 16:31](https://www.youtube.com/watch?v=2hoJi1AEz4I&t=991s) · [Approach 32:36](https://www.youtube.com/watch?v=2hoJi1AEz4I&t=1956s) |
| Dukonred · 28 frames | Leave one birch log visible above each setback of the V-frame and connect the control points with blue clay. The historical pack also retextures cobblestone walls as slender birch members. Lower cross gables run into the main pitch, with warm slab tips lifted beyond the ridge and dark grilles behind pale jambs. [Birch outline 01:37](https://www.youtube.com/watch?v=68Cl7KyFUmU&t=97s) · [Roof infill 03:49](https://www.youtube.com/watch?v=68Cl7KyFUmU&t=229s) · [Wall texture 09:33](https://www.youtube.com/watch?v=68Cl7KyFUmU&t=573s) · [Gable tips 17:25](https://www.youtube.com/watch?v=68Cl7KyFUmU&t=1045s) |
| Lexiya · 36 frames | Jungle stairs and slabs bracket the gallery. Spruce stairs and trapdoors deepen the rim of a round window. A low seat and bookshelves hug the walls and preserve daylight through the middle of the room. Dark oak trim outlines the moss roof, with flowering leaves concentrated at selected edges. [Brackets 21:31](https://www.youtube.com/watch?v=dhhR0llMw8w&t=1291s) · [Window 30:29](https://www.youtube.com/watch?v=dhhR0llMw8w&t=1829s) · [Seat 39:27](https://www.youtube.com/watch?v=dhhR0llMw8w&t=2367s) · [Moss 53:48](https://www.youtube.com/watch?v=dhhR0llMw8w&t=3228s) |
| Rivendell · 26 frames | A square-grid prototype establishes the prismarine and copper roof pattern before the author adapts it to curved wings. The White Council takes the form of a large gazebo. An elevated walk rests on heavy piers, and paired arch openings lift the hall eave. For the valley, shape angled cliff masses, smooth selected surfaces, then cut them back to hold waterfalls and a large pool. [Prototype 00:25](https://www.youtube.com/watch?v=eF_BtNEloeM&t=25s) · [Roof materials 01:39](https://www.youtube.com/watch?v=eF_BtNEloeM&t=99s) · [Gazebo 06:34](https://www.youtube.com/watch?v=eF_BtNEloeM&t=394s) · [Eave 07:29](https://www.youtube.com/watch?v=eF_BtNEloeM&t=449s) · [Cliffs 08:26](https://www.youtube.com/watch?v=eF_BtNEloeM&t=506s) · [Falls 10:45](https://www.youtube.com/watch?v=eF_BtNEloeM&t=645s) |

## Hall and tower precedents

| Building | Frame and roof |
| --- | --- |
| Stone tower | Match the climb to the deck opening. Run the turquoise eave around the shaft. [Floor](https://www.youtube.com/watch?v=oua4ERZ6Wps&t=472s) · [Eave](https://www.youtube.com/watch?v=oua4ERZ6Wps&t=1038s) |
| Wizard spire | Wrap stairs around a nine-block core. Bracket the upper room one cell outward. Center a five-block window on the approach and leave sky beside a companion spire. [Stair](https://www.youtube.com/watch?v=rS0fpKM2FUw&t=1303s) · [Upper room](https://www.youtube.com/watch?v=rS0fpKM2FUw&t=2520s) |
| Elven hall | Two rows of three posts, five blocks apart, carry three cross frames. Keep the middle passage open. Project turquoise eaves one cell and step pale verges up the slope. [Frame](https://www.youtube.com/watch?v=DRheuT3tiQo&t=2983s) · [Roof](https://www.youtube.com/watch?v=DRheuT3tiQo&t=4329s) |

## Arcane lighthouse

Recess the joins between low flat-roofed wings. Both towers share a projecting cap level. One narrow shaft continues to a blunt tip. Compare their cap heights in elevation and the taller shaft’s offset in plan.

Seat `build_lantern_crown(width=5, height=6)` above the central ladder hatch at (0,0,0). The cornice projects one cell. A flat lid at Y=`height` suspends the light above a two-cell exit to +Z.

## Forest lookout

The elven tower’s lowest square eave occupies 141 of 169 plan cells. Slim fence divisions and lights split the open galleries halfway up the tower. Size the mast separately from the hip. Set `build_pitched_roof(..., style="hipped")` for equal pitch, shallow slab courses and a ridge along the long axis, or `wizard_spire` for a tapered cap. [Open tower stage](style-gothic.md#village-chapels)

Seat `build_forked_bough(rise, reach, spread)` at a root. The trunk bends toward −X and branches to (reach, rise, ±spread). Rotate limbs of different reaches around the shaft, with daylight between crowns and clearance at the approach. Set `leaf_radius=0` to expose the wood.
