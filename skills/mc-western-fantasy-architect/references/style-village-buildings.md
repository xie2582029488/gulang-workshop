# Village buildings

Dimensions below are X × Y × Z.

## Pale-oak tavern

The 17 × 15 × 19 tavern has a two-cell north–south ridge at Y=12 crossing the east–west ridge at Y=11. Continue the higher slope across the junction. A hollow 4 × 3 north flue reaches Y=14.

Run `build_draped_eave(9, drops=(1,3,0,2), clear_span=(4,5))` along the X fascia at Y=Z=0. Leaves project to Z=1 with moss beneath. Both endpoints of the clear span omit moss above a door, window or light.

## Swiss meadow house

A 17 × 11 × 13 house gains three blocks from its long eaves to its east–west ridge at Y=10. Alternating top and bottom dark-oak slabs give half-block rises. A dark belt separates stone and calcite below from the spruce storey above.

`build_flower_box(3)` puts three soil cells along X at Y=Z=0. Upright panels line its front and ends. Back it against Z=−1 with glazing above, closed trapdoor brackets below and suitable soil for one-cell plants. On the long walls, posts divide two runs of three berry bushes on coarse dirt.

## Plains windmill

The 18 × 26 × 17 mill carries its south-facing wheel on one Z plane from Y=7 to 25. Set the hub so the bottom tip clears the approach and the top rises above the cap.

`build_four_sail_rotor(9, blade_width=2, axle_depth=3)` places its hub at (0,0,0) and axle toward −Z. Pale cloth edges each tapered lattice sail. The upward arm widens west. Mirror across X to reverse the wheel’s handedness.
