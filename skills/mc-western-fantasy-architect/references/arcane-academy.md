# Arcane academies

## Reading the tutorials

The five videos run 2 h 46 min in total. The observations below draw on 77 sampled frames. The tower and observatory instructions also draw on short, locally transcribed excerpts of the original audio. The training repository holds the manifests, keyframes and study packets under `forge/datasets/videos/arcane-academy/<video ID>/`.

| Tutorial | What to look for in the sampled frames |
| --- | --- |
| Jax and Wild · Wizard Tower | Seen from the gate, the left and right finials reach roughly half and three quarters of the center tower’s apparent height. For the timber scroll beside the purple window, the author describes descending two stair blocks, adding an inverted stair below and using a temporary block to turn the tip outward. Short bridges cross the gaps above the pointed turret undersides. [Skyline 00:12](https://www.youtube.com/watch?v=kwm2IaRsWTI&t=12s) · [Scroll 33:43](https://www.youtube.com/watch?v=kwm2IaRsWTI&t=2023s) · [Bridges 49:45](https://www.youtube.com/watch?v=kwm2IaRsWTI&t=2985s) |
| ItsMarloe · Observatory | Projecting brick piers divide the drum. For the copper shell the author repeats a two-stair corner backed by a full block. Paired copper shoulders leave a slit for the angled telescope, whose green-rimmed lens projects above the roof. A ladder reaches the wall ledge and two lecterns flank a map. [Drum 03:00](https://www.youtube.com/watch?v=0mtDd8CiQl8&t=180s) · [Corner course 12:03](https://www.youtube.com/watch?v=0mtDd8CiQl8&t=723s) · [Slit 15:04](https://www.youtube.com/watch?v=0mtDd8CiQl8&t=904s) · [Ledge 21:05](https://www.youtube.com/watch?v=0mtDd8CiQl8&t=1265s) · [Map 33:09](https://www.youtube.com/watch?v=0mtDd8CiQl8&t=1989s) · [Lens 35:26](https://www.youtube.com/watch?v=0mtDd8CiQl8&t=2126s) |
| LionCheater · Alchemist’s Workshop | Two timber gables flank a broad pale masonry bay, with potion signs below. Chests stack between uprights. Inside, the brewing counter faces a lantern-lit worktable across an open aisle. [Gables 06:00](https://www.youtube.com/watch?v=iBrP6E-u_d8&t=360s) · [Signs 15:00](https://www.youtube.com/watch?v=iBrP6E-u_d8&t=900s) · [Storage 18:00](https://www.youtube.com/watch?v=iBrP6E-u_d8&t=1080s) · [Work aisle 19:20](https://www.youtube.com/watch?v=iBrP6E-u_d8&t=1160s) |
| InsaneGaming · Building Hogwarts / Great Hall | A low arcaded range crosses the foreground below a cluster of steep roofs. Repeated offsets in the pale masonry give the tall pointed openings depth. Use these frames for the court elevation. [Roof heights 12:20](https://www.youtube.com/watch?v=Y1_QirsDv6M&t=740s) · [Opening 28:46](https://www.youtube.com/watch?v=Y1_QirsDv6M&t=1726s) · [Piers 32:53](https://www.youtube.com/watch?v=Y1_QirsDv6M&t=1973s) |
| Welsh Lego Builder · Small Hogwarts Classroom | A pale teacher’s desk stands against a black wool board. The reverse view shows low gray seats and single-post desks on either side of the rear door, leaving a straight passage between them. [Desk and board 00:00](https://www.youtube.com/watch?v=YVkmmtHuQcY&t=0s) · [Black wool 04:54](https://www.youtube.com/watch?v=YVkmmtHuQcY&t=294s) · [Door and aisle 05:36](https://www.youtube.com/watch?v=YVkmmtHuQcY&t=336s) |

## Section and circulation

The following proportions, floor layouts and fixtures are adaptations for the kit. Face the hall and workshop doors onto one court. Put the tower near a rear corner so its shaft is still visible above the hall from the gate. On the opposite side, turn the observatory slit toward open sky. Check the skyline from the path at player height. Preserve a strip of sky between the spire and dome, and keep the workshop chimney below the tower’s study windows.

In the mini academy, the south gate aligns with the lecture hall. Branch left across the compass court to the observatory or right to the workshop. The narrow walk beside the hall arcade leads to the tower. [Runnable mini academy](../examples/mini_arcane_academy.py)

| Room | Section and route |
| --- | --- |
| Wizard’s study | Start with 13 blocks across the buttresses and a study floor 14 blocks above grade. Project the study over corbels, flare the skirt of the roof and let the upper spire lean two blocks east and one north. Climb around the timber newel and step off onto a clear landing. Shelve the north wall, set the reading desk to the west and leave the enchanting table accessible from the east window. |
| Observatory | With an 8-block radius, set the observing deck at Y=7, spring the dome at Y=10 and finish the crown at Y=18. Keep a three-block-wide slit open from the southern springing to just past the crown. Aim the sighting tube between its lips and leave a circuit around the meridian ring. Place the map desk against the north side. |
| Alchemy workshop | Keep the roofline low enough to see the flue against the sky. Give the flue a hearth to rise from. Put brewing, water and storage within reach of the same working aisle. Stack supplies on the back wall, leave the counter fronts free and take the stair up one side to the loft. |
| Lecture hall | Start with a 23 × 27 footprint. Face the seats north toward a low demonstration dais. From the south door, leave a clear central aisle to the lectern. Take the side stair to a rear gallery and leave a sightline over the seated rows. Place high windows between wall piers and hang lights above the aisle with at least two clear air blocks over walking surfaces. |

**Light the route at night.** Alternate bracketed lights up the tower stair, put candles on the observing deck’s map desk, light the brewing bench from the wall and hang chandeliers from the hall’s collar ties. After fitting the visible lights, count occupied blocks in the building or assembled campus. Above **10,000**, check between high roof ties and behind the upper gallery for dim pockets. In those pockets place Creative `minecraft:light` in free upper air, selecting one integer level from 12 through 15 per block, for example `minecraft:light[level=13]`. Keep at least three clear blocks above domestic stair treads and landings, and four at every portal and on exterior or ceremonial flights. Preserve the full observing slit. [Lighting rule](architecture-rules.md)

## Builder placement

All four builders accept `style="arcane"` or `"elven"`, a palette override and a seed. The Elven still uses a contained spring, glass receiver and wooden herb racks. Coordinates are local `(x,y,z)`. Floor Y=0 meets the court. Thresholds give the player’s feet position. Tower and dome center on the origin. Workshop and hall start at their northwest corner. Rotate about the origin, translate to site grade and cut adjoining host walls at the transformed doorway. [Builder library](../scripts/fantasy_kit.py)

| Builder | Where it connects |
| --- | --- |
| `build_wizard_tower(radius=6, shaft_height=14)` | Enter at `(0,1,radius)`. Start the spiral at `(0,1,2)` and reach the study floor at Y=`shaft_height`. Allow `radius+2` from center for the eaves, or `radius+6` east and west for the optional crystals. |
| `build_observatory_dome(radius=8, gallery_height=7)` | Enter at `(0,1,radius)`. The west stair ends on the gallery at floor block `(3-radius,gallery_height,-1)`. Reserve `radius+2` around the center for the outer gallery. The dome opens to +Z and overhead. |
| `build_alchemist_workshop(width=15, depth=19)` | Enter at `(width//2,1,depth-1)`. The stairs at X=`width-5` and `width-4` climb north to the loft floor at Y=5, Z=`depth//3`. Leave the aisle by the west brewing counter clear. |
| `build_academy_lecture_hall(width=23, depth=27)` | Enter at `(width//2,1,depth-1)`. The main aisle ends at the north dais. The side stairs at X=`width-5` and `width-4` climb south to gallery floor Y=6, Z=`depth-6`. |

## Intentional floating magic

Validate the tower with `floating_decor=False` and check for zero detached components. Rebuild with the same dimensions and seed, setting `floating_decor=True`. Run `validate(canvas, allow_floating_decor=True)`. The default pair consists of **five blocks each**, with inclusive bounds `(-12,17,2)..(-11,20,2)` and `(11,22,-2)..(12,25,-2)`. Compare both size and bounds in `floating_decor_components`, transforming the expected positions after placement. The flag moves every detached component into the review list, including an accidentally detached roof tip. Hang ordinary lanterns from beams and seat brewing stands and instruments on solid supports. [Validator](../scripts/validator.py)
