# Castle walls, gatehouses and watchtowers

## Gate and wall walk

Mark the gate-to-hall path below and the parapet walk above. A clipped 9 × 9 tower has seven-block faces. A compact court can use a 31 × 25 perimeter, seven-block towers and a gate three blocks clear. [Plan](https://www.youtube.com/watch?v=lSfP0_e4MnM&t=241s) · [Tower](https://www.youtube.com/watch?v=lSfP0_e4MnM&t=408s) · [Court](https://www.youtube.com/watch?v=lSfP0_e4MnM&t=1920s)

Run `build_battlements` along X with brackets toward +Z. Reserve a parapet and two walking cells. Meet tower landings at deck height and bring a stair up from the court. Space merlons inward from the corners. Keep drop slots open between inverted brackets and check slits from inside. [Walk](https://www.youtube.com/watch?v=lSfP0_e4MnM&t=1200s) · [Coping](https://www.youtube.com/watch?v=ctajiQaba3A&t=600s) · [Corners](https://www.youtube.com/watch?v=ctajiQaba3A&t=612s)

Mark a raised threshold before grading its approach. Lift the grille above headroom. Flank the gate with unequal towers and line one courtyard edge with a timber residence. [Gate](https://www.youtube.com/watch?v=ctajiQaba3A&t=1500s) · [Residence](https://www.youtube.com/watch?v=lSfP0_e4MnM&t=600s) · [Threshold](https://www.youtube.com/watch?v=ctajiQaba3A&t=1760s) · [Approach](https://www.youtube.com/watch?v=ctajiQaba3A&t=1870s)

`build_curtain_enclosure(31, 25, deck_height=5, bastion_radius=3, gate_width=3)` builds a masonry enclosure from the northwest corner at (0,0,0). Enter from the south and cross the paved court to the north stair. Two walking lanes continue over the gate and through four bastion decks. Lower chambers open diagonally into the court. Rotate the whole enclosure to turn its gate.

## Timber forts

The rustic fort base plate joins a tall gabled hall and a lower parallel wing. Its raised stone landings meet an uneven yard fence. Step the posts up with the grade, hang panels beside timber bays and break the rail at each threshold. A waterside variation can bridge two separate quay landings.

The taiga base plate has a rounded stockade and a strip of yard around one dominant lodge. Draw its broad eave, slab shoulder, short ridge and offset flue as separate footprints. A cliff variation can place a signal bastion across a bridged cleft.

`build_palisade(25, 19, height=4, corner_cut=3, post_spacing=5, gate_width=3)` sets timber posts on stone feet with lower log panels between them. The south gate opens at grade Y=0. Cut corners in blocks along each side and paste onto existing ground to preserve the yard and lodge.

## Covered watchtower

Center `build_round_tower` on X=Z=0. Mount `build_watch_gallery` from a deck corner with one cell beyond the shaft bearings and its hatch above the ladder.

For the Tudor lookout, `build_jettied_tier(width, depth, clearance=4, hatch=(x,z))` starts at the minimum X/Z shaft corner at deck level. Brackets sit at Y=−1. Framed walls project one cell, the slab lip two. Seat the roof at `clearance+2`. The study’s hip springs six courses above the projecting floor. Raising that eave while holding the mast tip fixed shortens the taper.
