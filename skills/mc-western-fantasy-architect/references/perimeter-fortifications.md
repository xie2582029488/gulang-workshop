# Perimeter fortifications and scenic walls

## Curtain walls and gates

Trace the gate road, tower landings and terrace edges along the ridge or riverbank. On a shallow diagonal, advance two or three blocks before stepping sideways one. Carry the whole wall section through each step, overlap at least two walking cells and return the parapet around the outside corner. Let a lower outer curtain and a taller inner ward follow different contours. Connect their levels at a stair landing or gatehouse. [Stepped deck at 6:04](https://www.youtube.com/watch?v=UIVXzBBnEIs&t=364s) · [Piers meeting sloping ground at 10:39](https://www.youtube.com/watch?v=UIVXzBBnEIs&t=639s)

Give each bay a battered toe, a recessed slit gallery and a level crown. Put buttresses at bay divisions. Carry the outer parapet on inverted stair brackets with open machicolations between them. Set the street opening and crossing deck before filling the gate arch. LionCheater starts with two 5 × 5 tower footprints. [Crown and buttresses at 0:30](https://www.youtube.com/watch?v=UIVXzBBnEIs&t=30s) · [Gate plan at 0:07](https://www.youtube.com/watch?v=tbwg1panl14&t=7s) · [Arch soffit at 9:10](https://www.youtube.com/watch?v=tbwg1panl14&t=550s)

`build_curved_city_wall(length=21, height=11, *, bend=3, thickness=5, palette="castle_fortress", seed=0)` runs along +X. Its exterior face starts and ends at Z=0 and reaches Z=`-bend` at midspan. Zero gives a straight run. At face Z=`f`, the deck floor is Y=`height-1`, with clear lanes from `f` through `f+thickness-2` and an outer parapet at `f-2`. Repeat whole runs at X=`length`. For a diagonal between offset gates, take X=0..10 of the default module and repeat that half at successive offsets of `(11, 0, -3)`. Minimum length, height and thickness are 13, 8 and 4. Keep `abs(bend)` within `(length-1)//4`.

## Outer arcades and cloister walks

Face the bank with a slit wall and the garth with open arches. Carry each vault from pier to opposite bearing. Hang a light from the crown above player headroom. On a retaining terrace, step the higher masonry behind the wall to admit daylight from the court. Emarond’s interior view shows the two elevations sharing one aisle. The overhead view shows the low roof turning around the garden. [Inside the walk at 0:31](https://www.youtube.com/watch?v=ZZ8x-ppxK7Q&t=31s) · [Court roofs at 6:12](https://www.youtube.com/watch?v=ZZ8x-ppxK7Q&t=372s)

`build_outer_arcade_wall(bays=4, bay_width=5, height=9, *, style="gothic", palette=None, seed=0)` puts the backing at Z=0, court piers at Z=6 and paving at Y=0. Leave Z=2..4 free along the run. Paste the next module at X=`bays*bay_width` to share one pier. Choose `gothic` for crossing ribs, `cloister` for a barrel vault, or `elven` for an ogee arcade, foliage capitals and metal-free lights. A single bay works at width 4 and height 7. Use `build_cloister` for a complete garden circuit. [Cloister placement](style-gothic.md#undercrofts-and-cloisters)

## Semicircular bastions

Outline a drum, reduce the shaft radius by one above the toe and restore it at the deck. Cut the complete ring along a diameter to form the D. Preserve the rounded shell at the nose and two shoulders, with the chord open to the wall. Cut the slit reveals along different radii and check each from inside the gallery. Continue the crenels around the arc and keep the wall-walk entry clear. BamTheBuilder’s faceted drum and projecting band supply the round section. The open chord and radial apertures adapt it to a curtain. [Drum plan at 0:28](https://www.youtube.com/watch?v=ZRml3Ag_0gc&t=28s) · [Corbel band at 2:20](https://www.youtube.com/watch?v=ZRml3Ag_0gc&t=140s)

`build_semicircular_bastion(radius=6, height=13, *, parapet=True, palette="castle_fortress", seed=0)` centers the chord on X=Z=0 and projects to Z=`-radius`. Minimum radius is 4 and height is 8. A west-side ladder joins grade, the covered gallery and the open fighting deck at Y=`height-1`. `parapet=False` exposes the deck edge. For a side entrance, match deck levels, open three cells of host parapet and bridge the machicolation row locally. Here the bastion meets the crown of a straight curtain.

```python
from fantasy_kit import build_curved_city_wall, build_semicircular_bastion

wall = build_curved_city_wall(height=13, bend=0)
wall.paste(build_semicircular_bastion(height=13), (10, 0, -2))
wall.fill((9, 13, -2), (11, 15, -2), "minecraft:air")
wall.fill((9, 12, -1), (11, 12, -1), "minecraft:stone_bricks")
```

On a bend, seat the chord at `f-2` on three columns with the same face. Below the crown, extend both back jambs toward +Z to meet each course of the shaft or footing. With `bend=3` in the example, the chord moves to Z=−5. At Y=7 the jambs at X=5 and 15 need masonry at Z=−4 and −3. The upper decks meet at Y=12. A lower passage needs a tread from the bastion gallery at Y=4 to the wall gallery at Y=5. For a terminal bastion, quarter-turn it and butt its chord against the open wall end.

## Scenic overlooks

Set the deck flush with the cliff path. Carry its exposed lip back to the rock on stepped corbels and a continuous edge beam. Leave daylight between brackets. Return a low balustrade around three edges, concentrate taller lights at the two outer corners and check the horizon from standing height at the center. For a belvedere, spring canopy ribs from the sides above the rail. The cliffside tutorial shows timber arms projecting from the rock face and the valley visible above the balcony edge. [Projecting beams at 5:43](https://www.youtube.com/watch?v=VmxDfKgc8wY&t=343s) · [Balcony sightline at 25:17](https://www.youtube.com/watch?v=VmxDfKgc8wY&t=1517s)

`build_scenic_overlook(width=13, depth=9, drop=8, *, style="gothic", canopy=False, palette=None, seed=0)` enters at Z=0 and projects toward +Z. Set Y=0 at the landing. Put the cliff against the back of the roots down to Y=`-drop`. Rails occupy Y=1 and the exposed corner lamps Y=2. `canopy=True` adds a pointed Gothic, shallow medieval timber or reverse-curved Elven roof. The `elven` rail, light and roof stay metal-free with borrowed palettes. Minimum width, depth and drop are 7, 5 and 3.

Two training blueprints give compact proportions. The Towns and Towers desert fort (`outpost/forts/desert/base_plate.nbt`) has four 3-wide sandstone arches on a 4-block pitch, with flipped stair shoulders under the deck. The Dungeons and Taverns bridge balcony (`nether_fortress_bridge_breaker_balcony.nbt`) spans seven blocks and projects two, with brackets at X=1 and 5 and five front fence cells between corner piers. The source packs live under `forge/datasets/raw_packs/`. The five timestamped study packets live under `forge/datasets/videos/perimeter-fortifications/<video ID>/`.
