# Gothic chapels and cathedrals

## Nave, vault and window

A pointed arch sets nave width and pier spacing. Align its ridge with the portal and taller front towers. Carry grouped shafts from cross-shaped feet through both arcade levels. [Pier](https://www.youtube.com/watch?v=Il4cAf5v6qE&t=183s) · [Arcade](https://www.youtube.com/watch?v=Il4cAf5v6qE&t=918s) · [Cathedral](https://www.youtube.com/watch?v=O3E0CRA4zPE&t=3160s)

Shells124’s square vault spans seven clear blocks between piers. Mark side midpoints and connect four corner ribs to the crown. Add two ribs from intermediate piers for a six-part vault. [Bay](https://www.youtube.com/watch?v=Il4cAf5v6qE&t=198s) · [Ribs](https://www.youtube.com/watch?v=Il4cAf5v6qE&t=690s)

Place two pointed lights under a round oculus. Fork uprights toward the upper motif and repeat inside a larger light. Align the colors from the aisle by raising the rear glazing. [Window](https://www.youtube.com/watch?v=Hn2i6Sith4A&t=263s) · [Pattern](https://www.youtube.com/watch?v=Hn2i6Sith4A&t=704s) · [Tracery](https://www.youtube.com/watch?v=Hn2i6Sith4A&t=1186s) · [Sightline](https://www.youtube.com/watch?v=Hn2i6Sith4A&t=1376s)

Center `build_pointed_arch` on the floor. A compact chapel bay spaces piers six blocks apart. Above the sill leave four courses five cells wide, two three wide and two one wide. Turn stairs at the shoulders, recess glass one cell and project the grounded piers one. Seat `build_flying_buttress` on the shoulder at Z=0, with an outer pier at +Z and daylight below. Center `build_rose_window` in XY with tracery in front of glass. Sight down the nave from the portal.

## Village chapels

The Nordic library offsets its tower beside a lower hall with timber visible above the ridge. The Iberian chapel has two facing wing doors under ridges perpendicular to its tall central roof. A four-post turret rises from that roof. Set the broad cap before tapering to the finial. Both the double-opening bell-cote and faceted-apse variations carry several single-cell courses above the taper.

Seat `build_open_tower_stage(width, height, bay_width=4)` on four bearings at X,Z = ±(width//2). The south bay meets the deck at Y=−1. Rails and uprights trim the other faces. `chain_length` suspends a fitting from the top tie, a gold block in the Nordic original. Seat the cap at Y=`height`.

## Undercrofts and cloisters

The 42 × 7 × 37 pale residence sample is a basement. Its offset south stair climbs west along the wall. Moss carpet lies on a cobbled course. Bark-faced joists cross in both directions below a leaf canopy. Inspect floor and ceiling slices separately. A funerary-gallery variation continues the joists through a raised crossing.

`build_cloister(27, 19, aisle_width=2, bay_width=5, height=5)` starts at the exterior northwest corner at (0,0,0). Aisle width counts clear cells, bay width sets approximate pier spacing and height sets the inner eave above Y=0 paving. All four covered walks face an unpaved garden. With an even number of bays, the south portal uses the western middle bay. Locate its clear cells at Y=1, Z=depth−1 before turning or joining the module. Add steps at an opening for a sunken garden.
