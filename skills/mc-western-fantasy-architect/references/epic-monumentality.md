# Building a monumental approach

Start with the view a player will have from the gate. Give the city one commanding landmark, reserve the ground and sky needed to see it, and set a sequence of large repeated bays between the entrance and the landmark. Fit that sequence to a ridge, tidal island, river bend or gorge. A change of grade can reveal an entire facade in the last few steps.

## Proportion

Record the coordinates used for each measurement. These are **design targets** for a monumental build. Perspective frames can show hierarchy and obstruction, but a block count needs a calibrated plane or the build itself.

| What to measure | How to use the measurement |
| --- | --- |
| Hero against the town | Measure each building from the top of its entrance floor to its highest permanent skyline element. Include built finials consistently. Divide hero height by the median measured height of the inhabited houses. Aim for **2.5–4×**. For 12-block houses this gives a 30–48-block building. Record the hero’s extra terrain elevation separately. |
| Gate silhouette and opening | Record total height / outer pier-to-pier width and clear opening height / clear width as separate ratios. The default gate measures **36/35 = 1.03** outside. Its center opening measures **20/17 = 1.18** at the crown, with 17 blocks clear beneath the central lamp. For a taller processional opening, try **1.2–1.8**. |
| Avenue against its walls | Measure clear width between the inner faces of the flanks. Divide by the average height of the two cornices above the paving. Try **1.2–2.0** on the formal avenue, with a **21–29+ block** overall right of way. Count the pool in the visual width and measure each dry walking lane separately. |
| Negative space in plan | Divide the **union area** of reserved water and open plaza by the declared planning area. Aim for **at least 25%**. Count overlapping reservations once. Exclude unplanned land or sea outside the boundary. Audit vertical obstructions in a reserved sightline separately. |
| Player scale | Keep a **2-block** doorway, figure-sized niche or accessible parapet stair beside one great pier. At 36 blocks a gate is **18 doorway heights**. Preserve the smaller cue when repeating or enlarging a module. |

## Composition

Draw a section through gate, avenue, cross-span, stair and sanctuary before placing houses. Assign the tallest silhouette to the hero, the middle height to the gate and crossing, and a low eave line to the outer streets. Test lateral views as well as the central axis. Across a gorge the two banks can frame an offset keep. On an island the tidal edge can give a steep summit room to rise above the quay.

Compose the main view in three planes. Let the near piers crop the sides, carry a strip of paving or reflective water into the middle distance, and leave sky beside the far spire. Align an **opening** of the aqueduct with the route. Offset the nearest column if it merges with the spire from a lane beside the pool. Terminate narrow market alleys in a bend or pocket square and let their last turn open onto the broad avenue.

Shape the ground in section as well as in plan. Step the ridge shoulders, expose rock below the highest shelf, and let at least one slope or shore taper past the buildings. Short retaining walls belong to particular landings. Keep visible stretches of irregular bank between them. [Terrain joints and grading](terrain-integration.md)

## Arrangement and colossal rhythm

| Element | Set out the repeat | Change it at the destination |
| --- | --- | --- |
| Colonnade | Mark the two end bays. Divide their distance into equal intervals, placing opposing column pairs at matching stations. Keep bases, capitals and cornice shadows readable from the dry walk. | Open a transverse walk at a landing and keep fixtures along the edges. An empty interval can mark a district entrance. |
| Aqueduct | Mark the lower pier centers first. A lower pitch of **14** can carry two upper pitches of **7**. Recess the barrel behind projecting arch rings so depth remains visible at an angle. | Put a lower arch over the boulevard and land the outer piers on rock. Carry a continuous, laterally enclosed watercourse across the top. |
| Grand stair | Give each flight a repeatable rise and a full-width landing. A **12-block** climb in groups of **4** gives three flights. Keep rails continuous at the outside and leave the middle clear. | Widen the final landing along the sanctuary facade. End water channels beside the threshold and maintain two clear body cells on the dry ascent. |
| Sanctuary and town | Repeat buttresses at the structural bays of the nave. Place doors, windows and lower roofs between them so the player can read the scale at the base. | Give the crossing or apse one dominant crown. Let the domestic alley network follow terrain beyond the formal ensemble. |

For a procession moving south (+Z), the triumphal gate straddles X=0, Z=0 with paving at Y=0. The avenue and stair use their northwest footprint corner as the plan origin. Paste an odd-width avenue or stair at `x = -(width // 2)` to share the gate centerline. The stair's last level is `floor_y + rise`. Its length in rows is `rise + (ceil(rise / flight_rise) + 1) * landing_depth`.

The aqueduct runs east (+X), with supports at multiples of `bay_width`. An odd lower-bay count lets its middle **opening** straddle X=0 when the run begins at `-(bays * bay_width // 2)`. A five-bay, 18-block-pitch crossing thus starts at X=−45 with the middle piers at −9 and +9. Keep the side and bottom lining continuous when opening a terminal stop into an adjoining reservoir. [Four builders](../scripts/fantasy_kit.py)

## First-person reveal audits

Use a supported point on the route. If the top of the walkable surface is at `feet_y`, the eye is at `feet_y + 1.62`. A full block at Y=0 has a top at Y=1, hence an eye at **2.62**. Adjust for a slab or stair tread if the camera is standing on one. Place X and Z inside the dry walking surface. Use the same vertical FOV for the three views when comparing apparent scale.

| Station | What must survive in the image | If it disappears |
| --- | --- | --- |
| Before the gate | Piers frame a continuous passage, with a piece of the avenue and distant acropolis visible through it. The gate crown reads against the sky. | Step back to include the crown. Move the farther crossing or lift its arch if the opening ends in a wall. |
| Pool-side walk | The near colonnade gives scale, the aqueduct crosses overhead in the middle distance and the far stair or spire identifies the destination. | Move to the walk-side edge of the pool, adjust the bay alignment, or lower the obstructing cornice. |
| On the stair | The next tread or landing still anchors the bottom of the frame while the sanctuary facade and crown rise above it. | Take an earlier landing or set the target between the entry and crown. Audit both feet-to-door clearance and the upward sightline. |

For a horizontal distance `d`, a landmark point at `y` sits at elevation angle `atan2(y - eye_y, d)`. Compare the angles to the bottom and top of the subject with the camera pitch ± half its vertical FOV. At multiple distances along the ray, compare its height with the underside of the nearest vault and the top of any crossing. The exported build settles whether columns, lights or tree crowns break the view. [Perspective renderer](../scripts/preview_render.py)

## Upgraded monumental city paradigm

1. Choose the settlement boundary and landform. Mark the hero’s anchor, its entrance grade and the site of the comparatively low inhabited roofs. [Eight urban plans](city-planning.md)
2. Reserve the wide approach and connected plaza or water polygons. Measure the open fraction before parceling the residential ground.
3. Build the hero, gate, colonnade, crossing and stair as a continuous route. Vary pitch at the main thresholds. Align each module by its floor and opening.
4. Fit working districts into the residual land. Keep a dry walk beside reflecting water and trace both service traffic and the ceremonial route to their destinations.
5. Walk the three stations, audit the measured section and inspect the silhouette from off-axis. Only then fill empty residential plots or add secondary towers.

### Default city-plan audit

These are measurements of `generate_city_plan(id, width=320, depth=320, seed=0)`. Every plan reserves a **27-block** main corridor. The open-area denominator is **102,400** plan cells. Each house clears the entire width of both the main corridor and the local lane. Heights in this table are the recommendations returned for the actual parcels in that plan.

| Archetype | Open water or plaza | Residential plots | Hero / median house height |
| --- | ---: | ---: | ---: |
| `concentric_ring` | 32.17% | 49 | 3.23× |
| `tidal_pyramid` | 33.73% | 40 | 3.00× |
| `river_peninsula` | 50.80% | 33 | 2.80× |
| `gorge_fortress` | 29.19% | 65 | 3.00× |
| `canal_republic` | 33.95% | 67 | 3.00× |
| `star_citadel` | 47.79% | 27 | 3.23× |
| `acropolis_lower_town` | 34.21% | 64 | 3.23× |
| `ridge_pass` | 42.23% | 46 | 3.00× |

### Measured axial acropolis

In the built example the sanctuary entrance surface is at Y=16 and the top of its finial cell is at Y=103. Its height above that surface is **87 blocks**. Using the same top-of-floor to top-of-finial-or-cap convention, the two inhabited buildings measure 21 and 24 blocks. The hero stands **3.87×** their median height before adding the rise of the site. The overall avenue width is 33 blocks. Its narrowest pool-side walks each provide seven continuous dry blocks. Five lower aqueduct arches carry ten upper arches. Beyond them three flights of five blocks each lead to the sanctuary. [Isometric](../../../forge/runs/epic_monumentality/epic_approach_iso.png) · [Assembly](../../../forge/runs/epic_monumentality/build_epic_approach.py)

Within the organic terrain outline, 6,027 XZ positions have visible water as their top surface and 1,373 have clear, level paving in one of three declared public squares. The disjoint union covers **7,400 / 26,424 = 28.00%**. Streets, steps, grass and trees contribute zero to the numerator. Charging the 35 extra canopy positions outside the terrain to the denominator still gives **27.97%**. [Verification record](../../../forge/runs/epic_monumentality/verification.json)

| Standing eye in world X, Y, Z | Visible reveal |
| --- | --- |
| (0.5, 2.62, −21.5) | Gate crown against the sky, with pavement, colonnades and the far spire inside the opening. [Gate reveal](../../../forge/runs/epic_monumentality/fp_gate_reveal.png) |
| (−7.5, 2.62, 23.5) | From a dry pool-side walk, near standards frame both aqueduct registers. The grand stair appears under the central arch and the sanctuary rises above the trough. [Boulevard lookup](../../../forge/runs/epic_monumentality/fp_boulevard_lookup.png) |
| (−7.5, 7.62, 100.5) | From the first raised landing, a side rill and patterned risers lead up to the rose window and three spires. The next flight hides the sanctuary threshold at this stage of the climb. [Stair reveal](../../../forge/runs/epic_monumentality/fp_stair_acropolis.png) |

## Visual evidence

These observations come from the decoded source frames. The two Minas Tirith videos document separate builds. Pixel proportions in an oblique shot depend on distance from the camera. Use directly visible doorways and repeated bays for scale, and use an orthogonal plan or the exported blocks for the 25% land-use audit.

| Study | Visible feature and design decision |
| --- | --- |
| Spiral_6 · Minas Tirith wall timelapse | Repeated piers break the curtain into bays. The dark outer arch frame in the 640 × 360 frontal shot measures roughly 95–100 pixels wide and 75–80 high, for an **apparent** height/width of about 0.8. Measuring the built portal's clear aperture requires a section. [Curtain piers, 07:55](https://www.youtube.com/watch?v=v8pHVq4KtNU&t=475s) · [Frontal gate, 09:03](https://www.youtube.com/watch?v=v8pHVq4KtNU&t=543s) |
| Minecraft Middle Earth · Minas Tirith cinematic | A narrow ascending lane nearly fills the frame with masonry. The upper court opens onto intersecting paths, a hall entry and an off-center tower. In the high view, the round green court spans roughly **four to seven nearby roof widths in projection**. This is a cue for sizing the court before dividing the remaining land. [Lane, 01:38](https://www.youtube.com/watch?v=KrDDHGACpok&t=98s) · [Upper court, 02:08](https://www.youtube.com/watch?v=KrDDHGACpok&t=128s) · [Court from above, 02:30](https://www.youtube.com/watch?v=KrDDHGACpok&t=150s) |
| Elysium Fire · Novigrad | Two registers of arches run along the pale cliff while lower, warm-roofed houses follow a different grade. The wooded ridge separates the skyline into roof groups between taller crowns. A cross-span can mediate between the cliff and inhabited street. [Cliff arcades, 01:43](https://www.youtube.com/watch?v=fpRAU_2rNYw&t=103s) · [Ridge silhouette, 05:39](https://www.youtube.com/watch?v=fpRAU_2rNYw&t=339s) |
| AntiquatedBuilds · Atticiana, Roman city showcase | The street points at the Temple of Jupiter. The stair and six-column front occupy the end of the approach. A later service alley leaves only a strip of sky between domestic walls. Transfer the change in street section and the terminal colonnade to a ceremonial precinct. [Street axis, 03:00](https://www.youtube.com/watch?v=VsFXlXeCNXA&t=180s) · [Temple, 03:42](https://www.youtube.com/watch?v=VsFXlXeCNXA&t=222s) · [Alley, 16:43](https://www.youtube.com/watch?v=VsFXlXeCNXA&t=1003s) |
| Varuna · Medieval Island City | The waterfront platform sits below the ridge towers. At 01:56 the near tower and a farther cottage measure about **200 and 115 pixels** high. Their different depths affect that apparent 1.7× contrast. Later the street passes between tower silhouettes with sky visible through the interval. [Waterfront, 00:38](https://www.youtube.com/watch?v=QjFxDVEVn3U&t=38s) · [Tower and cottage, 01:56](https://www.youtube.com/watch?v=QjFxDVEVn3U&t=116s) · [Tower interval, 02:14](https://www.youtube.com/watch?v=QjFxDVEVn3U&t=134s) |
| BlueNerd · Medieval port project | Matching gables frame an ascending stair. A player on the open paving supplies a direct human-scale cue. Farther on, a smaller lane frames a distant pale tower. Protect a narrow sightline through the working quarter as well as the principal axis. [Gables and stair, 06:49](https://www.youtube.com/watch?v=b0867JX4HU0&t=409s) · [Player on paving, 13:34](https://www.youtube.com/watch?v=b0867JX4HU0&t=814s) · [Distant tower, 21:13](https://www.youtube.com/watch?v=b0867JX4HU0&t=1273s) |
| andyisyoda · Medieval Island Kingdom | Domed corners cap the cliff above terraces that descend toward the shore. In the canal shot, the waterway directs the eye between low, occupied banks. Keep the quay and upper palace on separate levels and test an approach by water. [Cliff profile, 05:18](https://www.youtube.com/watch?v=nZv38KOmvqA&t=318s) · [Canal perspective, 05:52](https://www.youtube.com/watch?v=nZv38KOmvqA&t=352s) |
| FyreUK · Dwarven City | Tiny player figures cross the approach bridge toward the mountain entrance. A long high bridge spans a deep cavern, and bands in the hall floor carry the eye toward a distant arch. A ravine can itself supply the foreground void while the floor rhythm carries the final interior reveal. [Players, 00:26](https://www.youtube.com/watch?v=uKrDHNqvcZ4&t=26s) · [Bridge, 02:10](https://www.youtube.com/watch?v=uKrDHNqvcZ4&t=130s) · [Hall, 06:47](https://www.youtube.com/watch?v=uKrDHNqvcZ4&t=407s) |

The training repository includes frame sheets, notes, original playback times and media provenance for each study. [Eight-source evidence index](../../../forge/datasets/videos/epic-megastructures/index.md)
