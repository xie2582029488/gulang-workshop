# Abbeys, libraries, great halls and belfries

## Abbey compound and chapter house

Mark the church axis, open garth and room thresholds on the ground. Give the church the longest uninterrupted ridge, the bell tower the highest silhouette and the covered walks the lowest eaves. Keep the chapter-house lantern clear of the nave roof. Grendor lays out the ranges in colored lines, then steps a low roof into the taller church wall. SixWings shows how an open tower stage still reads from the approach below a steep site. [Range plan at 2:55](https://www.youtube.com/watch?v=oVa_DPIn1Qk&t=175s) · [Roof junction at 18:41](https://www.youtube.com/watch?v=oVa_DPIn1Qk&t=1121s) · [Tower and approach at 0:33](https://www.youtube.com/watch?v=ee0DFZQCngY&t=33s)

Build the church, chapter house, refectory and tower separately. In the example the church occupies the north range, the chapter house opens from the east walk, the refectory from the west and the scriptorium from the south. The ringing stair or ladder belongs off a church aisle. Place `build_cloister_courtyard(width, depth)` at the shared floor level, find its actual south opening and cut a passage through each adjoining wall. Frame each wall crossing with an arch and keep four clear blocks over the threshold. Continue the covered walk around all four sides. The garth can stay open to rain while the route from choir to meals stays dry. [Runnable mini-monastery](../examples/mini_monastery.py)

`build_monastery_chapter_house(radius=7, height=12, *, style="gothic", palette="default_gothic", seed=0)` measures radius to the cardinal wall faces and height to the eaves. Its floor is centered at `(0,0,0)`. Join the south approach at `z=radius+2` and reserve the same clearance for the radial buttresses on all sides. Set the eight wall angles before placing the center pier, fan the vault ribs out to the angle supports, recess each lancet behind its reveal and back the stone seats onto the inner wall. The middle aisle divides around the pier. `abbey` lowers the octagonal crown, while `gothic` adds pinnacles and a portal light. Minimum radius 5, eave height 8.

## Library and academy

Place the stair and its landing first. NeatCraft shows the stair returning into the floor framing and later fits a shelf stack between the timber uprights. In a taller reading hall, repeat that landing at each gallery, keep the central well open and reserve the glazed bays for daylight. Put groups of shelves against solid piers and gable walls, paired desks and lecterns near the light, and a rail around each open edge with a break at the stairs. Clerestory windows and glazed strips between rafters bring light past the upper shelves. [Stair and landing at 9:06](https://www.youtube.com/watch?v=9CYYw30tRBA&t=546s) · [Upper flight at 20:58](https://www.youtube.com/watch?v=9CYYw30tRBA&t=1258s) · [Shelf bay at 42:11](https://www.youtube.com/watch?v=9CYYw30tRBA&t=2531s)

`build_grand_library_wing(width=17, depth=23, height=15, *, tiers=2, style="medieval", palette=None, seed=0)` counts mezzanines above the ground floor. Enter at `(width//2,1,depth-1)`. Decks start at Y=4 and repeat every four blocks. From X=4 or 5 at `z=depth//2+3`, climb north, step onto the landing at `z=depth//2-2` and turn toward the west gallery for the next flight. Width ≥15, depth ≥17 and height ≥`4*tiers+7` allow standing clearance. `elven` screens both its base palette and supplied overrides for metal, including the roof, railing and fixtures. Use pale timber, prismarine, persistent foliage and natural lights.

The default `arcane` composition hangs a three-block focal orb over the reading well. For a floating variant of that size, remove its lowest chain after validating the supported building. Inspect `floating_decor_components` so an extra detached shelf or lamp remains visible during review.

```python
from fantasy_kit import build_grand_library_wing
from validator import validate

academy = build_grand_library_wing(style="arcane")
assert not validate(academy)["detached_components"]
academy.set_block(8, 10, 13, "minecraft:air")
report = validate(academy, allow_floating_decor=True)
assert [part["size"] for part in report["floating_decor_components"]] == [3]
```

## Ceremonial hall

Set the south portal, central procession aisle, dais steps and high seat on one sightline. Divide the long walls into equal bays and carry the clerestory sill band through the piers. In a guildhall, timber hammerbeams project from the wall posts and carry short upper posts, curved braces and collars. A palace can spring diagonal stone ribs from four piers to a bay boss. A refectory can use transverse stone arches below continuous timber purlins. Light the beam faces and leave a turning space beyond the table ends. Catlinecrafting shows a horizontal timber course below the high windows and a lit council table with space around its edge. [Clerestory at 7:38](https://www.youtube.com/watch?v=xyGsQaPNoMI&t=458s) · [Beam lighting at 28:39](https://www.youtube.com/watch?v=xyGsQaPNoMI&t=1719s) · [Council table at 43:57](https://www.youtube.com/watch?v=xyGsQaPNoMI&t=2637s)

`build_great_hall(width=19, depth=29, height=16, *, style="guildhall", palette=None, seed=0)` accepts `guildhall`, `palace` and `abbey_refectory`. Height sets the ridge crest. The stepped portal projects two blocks beyond the south wall. Walk north along `x=width//2`, climb the stair at Z=5 and stand on the north dais at feet Y=2. A five-block hearth beside the dais has masonry cheeks, a stepped smoke hood and a flue above the eaves. Suspend chandeliers from collars or vault bosses over clear headroom. Minimum wall footprint 15 × 19, height 13.

Hang the visible fixtures first. Once a furnished hall exceeds **10,000 placed blocks**, fill dim upper-vault pockets with Creative `minecraft:light` blocks at levels 12–15. Count occupied cells. Sample between trusses below the roof in empty air, above the gallery and aisle routes. The builder places `minecraft:light[level=13]` where even unobstructed light from existing fixtures would fall below 8. Smaller halls rely on their visible lights.

## Bell tower

Step a broad plinth inward beneath the shaft. Carry corner buttresses above the plinth, set their outer shoulders back first and recess the lancets between them. At the ringing floor, exchange the closed shaft for open bays. Space horizontal timber louvers vertically so air and sky show between them. Carry a timber tie from pier to pier, suspend a ceiling-attached bell beneath it and taper the roof above the chamber. Shells124 shows the stacked floors, paired louver panels and the gap behind them at bell level. [Stacked stages at 10:28](https://www.youtube.com/watch?v=dAC11nbh6ec&t=628s) · [Paired louvers at 19:19](https://www.youtube.com/watch?v=dAC11nbh6ec&t=1159s) · [Inside the belfry at 24:09](https://www.youtube.com/watch?v=dAC11nbh6ec&t=1449s)

`build_bell_tower_belfry(width=9, height=28, *, style="abbey", palette="default_gothic", seed=0)` includes its finial in the requested height. At the default size the entrance faces south, the ringing deck sits at Y=12, the bell at Y=16, the tie at Y=17 and the finial at Y=27. The backed ladder at X=Z=2 passes through the deck. Step east onto the landing. `abbey` has a square pyramidal spire, `cathedral` a faceted spire with corner pinnacles and `civic` a timber chamber with a glazed crown. Minimum width 7, height 20.

The five visual study packets, timestamped frames and manifests are in `forge/datasets/videos/major-landmarks/<video ID>/` in the training repository.
