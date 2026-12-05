# Directional blockstates

Author Java 1.21.4 states as `minecraft:block[property=value,...]`. An east–west ridge has a north slope climbing south and a parallel window spanning east–west.

| Piece | Placement |
| --- | --- |
| Beam | `axis=y` for a post, `x` for an east–west tie, `z` for a north–south purlin. End grain faces along the axis. |
| Stair | `facing` points uphill. Use `half=bottom` on roofs and `top` under corbels. Select `straight`, `inner_left/right` or `outer_left/right` at joins. |
| Slab | `type=bottom` makes a low crown, `top` a flush sill and `double` a full block. |
| Pane, bars, fence, wall | Set connected sides of panes, bars and fences to `true`. Walls use `none/low/tall` per side and `up=true` for a central post. |
| Trapdoor | A closed panel has `half=top/bottom`. An open panel occupies the face opposite `facing`. The upright panel south of a planter faces south. |
| Door, gate, bed | Match upper/lower door halves in facing, hinge, open and powered state. Pair opposite hinges for double doors. Gates use `facing`, `open`, `powered` and `in_wall`. Put a bed head one cell along the foot’s facing with `with_properties(foot, part="head")`. |
| Light, foliage, sign | Lanterns use `hanging=true` under beams and `false` on sills. Set detached leaves `persistent=true`. Standing-sign rotations 0, 4, 8 and 12 face south, west, north and east. Wall signs use cardinal `facing`. |

Use `waterlogged=false` for dry shapes that support it. Shaped IDs can change spelling, as in `stone_bricks` and `stone_brick_stairs`. [Palettes](palettes.md)

`rotate_y(1)` maps (x,y,z) to (−z,y,x) and north to east. `mirror_x()` and `mirror_z()` negate their named coordinates and reverse hinges and stair handedness. All transforms carry log axes and directional arms. Set both door halves before turning, then check arms, wall heights and stair corners against new neighbors. [Canvas transforms](../scripts/builder_core.py)

On downgrade to 1.20.1 or 1.19.2, tuff brick stairs become stone brick stairs, polished tuff slabs become polished andesite slabs, and stripped pale oak becomes stripped birch. Facing, slab type, log axis and waxed oxidized copper patina survive. Pale hanging moss becomes hanging roots needing overhead support. The parser checks syntax and duplicate properties. Check unlisted IDs against the target registry and inspect substitutions after export. [Version mappings](../scripts/version_compat.py)
