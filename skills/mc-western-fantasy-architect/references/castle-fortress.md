# Castle keeps, drawbridge barbicans and dungeons

## Tutorial evidence

The five study packets under `forge/datasets/videos/castle-fortress/<video ID>/` contain timestamped frames, contact sheets and source manifests. The times below point to the original videos. Dimensions in the construction sections are measured from the kit builds.

| Tutorial | Evidence in the footage |
| --- | --- |
| Guildford · How to Build a Medieval Castle | Projecting stone footings give the tower shafts a wider base. The open battlement deck has a hatch set inside its merlons. Seen from above, the keep's timber frame divides its great hall into a wider middle bay and narrower side bays. Lanterns hang between the beams in the residence above. [Footings 04:45](https://www.youtube.com/watch?v=tt0nwCIc4qQ&t=285s) · [Battlement 13:40](https://www.youtube.com/watch?v=tt0nwCIc4qQ&t=820s) · [Hall 24:50](https://www.youtube.com/watch?v=tt0nwCIc4qQ&t=1490s) · [Residence 35:40](https://www.youtube.com/watch?v=tt0nwCIc4qQ&t=2140s) |
| armun · Castle Gate with a Drawbridge | The timber leaf runs from the tower threshold to a fixed stone landing. The on-screen instruction leaves the length to the builder and suggests six blocks for this example. Above the gate, two chains hang from grindstones attached to the overhead timber. [Leaf and caption 06:00](https://www.youtube.com/watch?v=lN8N_iHsrkY&t=360s) · [Chain fittings and caption 18:50](https://www.youtube.com/watch?v=lN8N_iHsrkY&t=1130s) |
| dudieboy · How to (Correctly) Build a Medieval Gatehouse in Minecraft | A frontal view puts water on both sides of the leaf, chains at its outer corners and a raised grille behind the stone arch. In the upper storey the two grilles project above the floor. The roof view shows how the merlons turn a re-entrant corner. [Approach 08:50](https://www.youtube.com/watch?v=Rbi67qHHwLM&t=530s) · [Grilles 29:25](https://www.youtube.com/watch?v=Rbi67qHHwLM&t=1765s) · [Parapet 40:16](https://www.youtube.com/watch?v=Rbi67qHHwLM&t=2416s) |
| BlueNerd · Huge Medieval Castle, Part 21 | A projecting pier separates two barred cell fronts. The occupied room groups chests and wall-mounted fittings below a lantern, leaving working space in front. Patched paving runs between the bars and a timber-framed doorway. [Cells 20:50](https://www.youtube.com/watch?v=NNCwUoSBTk4&t=1250s) · [Fittings 33:30](https://www.youtube.com/watch?v=NNCwUoSBTk4&t=2010s) · [Floor 34:50](https://www.youtube.com/watch?v=NNCwUoSBTk4&t=2090s) |
| Dreymasmith Dreams · Anglo Saxon Church, Part 2, the Crypt | A straight paved aisle divides paired piers. The side vault steps inward from carved capitals. Lanterns hang between successive capitals, leaving the floor free. Use this section for the dungeon vault and borrow the cell arrangement from BlueNerd. [Aisle 00:11](https://www.youtube.com/watch?v=s3DGQXsERkM&t=11s) · [Vault 14:14](https://www.youtube.com/watch?v=s3DGQXsERkM&t=854s) · [Lighting 16:39](https://www.youtube.com/watch?v=s3DGQXsERkM&t=999s) |

Three packets include timed excerpts transcribed locally from the original English audio. Dudieboy lays out a ten-block projection and borders the leaf with horizontal logs. Dreymasmith repeats three six-high cuts followed by one five-high cut along both sides of the crypt, then wraps three stair blocks around each pillar to start the vault. BlueNerd removes temporary torches to judge the lantern lighting and counts the remaining floor width before deciding against another row of cells. [Bridge layout 12:31](https://www.youtube.com/watch?v=Rbi67qHHwLM&t=751s) · [Crypt bays 05:46](https://www.youtube.com/watch?v=s3DGQXsERkM&t=346s) · [Vault springing 10:29](https://www.youtube.com/watch?v=s3DGQXsERkM&t=629s) · [Lantern check 28:42](https://www.youtube.com/watch?v=NNCwUoSBTk4&t=1722s) · [Aisle clearance 34:49](https://www.youtube.com/watch?v=NNCwUoSBTk4&t=2089s)

## Keep section

Start the default 23 × 23 keep three courses below its entry floor. Step the footing in one block on each rising course. Carry the corner shafts past the main roof, using two capped turrets and two open fighting tops to break the skyline. Across the straight parapets, project the coping two blocks from the wall. The intervening course carries a corbel every third block, leaving open drop slots between bearings. From the roof, check both the vertical opening in each slot and the walking lane behind it.

Set the floors at Y=0, 6 and 12 and the roof deck at Y=18. Enter from the south, keep the hall's central aisle clear, and put workstations on its east side. The two-block-wide flights climb along the west wall in alternating directions. At the default size the turns have flat landings at Z=10 and 17. Keep beam ends, furnishings and light fittings out of the space directly over each tread. The roof hatch opens inside the crenellations.

## Gate and moat

In the default 23 × 13 gatehouse, the floor of the passage and the bridge deck share Y=0. A vault carries the gallery at Y=7. Look down through the central hole from the adjacent gallery block. Two courses inside the south threshold, the portcullis teeth hang in a transverse slot with three clear body blocks underneath. Backed tower ladders link the passage to the gallery and both tower tops.

Use a five-block-wide timber leaf. Leave the middle three lanes clear and run the stepped suspension chains along the outer two timbers. With an eight-block span, the hinge sill is at Z=12, the lowered leaf occupies Z=13…20, and the fixed landing begins at Z=21. The moat bed is at Y=−4 and the water at Y=−3. Two complete air courses separate the water blocks from the underside of the leaf. Keep crossing supports out of the water channel. With `drawbridge_open=False`, the same eight timber courses stand upright at Z=13. Check that the far bank now ends at open water.

## Dungeon and docking

Build the dungeon as a complete room before burying it. In the default 17 × 27 plan, the central vault reaches Y=7 above the Y=0 floor. Shorter transverse vaults cover the side cells. Put a grille and an operable door between each pair of piers, leave a walking lane along the doors, and fit the south guard bay with a ledger, bench and stores. Position wall sconces above the aisle at the piers so the door thresholds stay clear. In the Elven style use wooden lattice at the cells and portcullis, wooden bridge stays and natural luminous blocks.

The entrance stair is three blocks wide. For `c = width // 2` and `r = stair_rise`, its flat upper landing spans X=`c−1…c+1` at Z=0, Y=`r`. Face the host landing north at Z=−1 on the same level. Treads at Z=1…`r` face north with support Y=`r−z+1`. The flat toe at Z=`r+1` meets the corridor at Y=0. Open three body cells above every tread and preserve the cheeks at X=`c±2`. Excavate the occupied host volume first, since pasting a sparse canvas only writes its placed blocks.

Light the stairs and rooms with visible fixtures first. Above 10,000 placed blocks, sample covered upper air in each room after assembly. Add Creative light blocks at levels 12–15 where the fixture light falls short. Keep grilles, roof slots and the stair shaft clear.

## Builder placement

All three builders return a fresh `VoxelCanvas`. Their northwest corner sets X=Z=0, +Z points south, and Y records the supporting block. Each accepts `style="castle"` or `"elven"`, a palette override and a seed. [Builder library](../scripts/fantasy_kit.py)

| Builder with default dimensions | Connection |
| --- | --- |
| `build_castle_keep(23, 23, 3, storey_height=6)` | South threshold at (11, 0, 22). Leave space in the central north aisle for the dungeon stair. |
| `build_drawbridge_barbican(23, 13, bridge_span=8, drawbridge_open=True)` | Far landing at (11, 0, 21), north exit at (11, 0, 0). Align both with built path surfaces. |
| `build_castle_dungeon(17, 27, stair_rise=10)` | Dock the flat landing at (8, 10, 0). From the toe at (8, 0, 11), the cell galleries and guard post share one level. |

In the Mini Castle Fortress, cross the moat and pass between the towers. The court steps lift the keep two blocks above the gate. The keep's west stair leads to the roof, and its north aisle opens onto the dungeon stair, ten blocks above the cell floor. [Runnable compound](../examples/mini_castle_fortress.py)
