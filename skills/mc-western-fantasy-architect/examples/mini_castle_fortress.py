"""A moated fortress with a raised inner ward and a vaulted prison below it.

Walk north from the stone approach across the lowered bridge. A broad stair
leads from the outer court to the keep. Circle the stairwell in the great hall
to enter the dungeon from the north lip. All waypoint coordinates are feet.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from builder_core import AIR, VoxelCanvas, WeatheringPalette
from exporter import export_canvas
from fantasy_kit import (
    _academy_lighting, build_castle_dungeon, build_castle_keep,
    build_drawbridge_barbican, build_forked_bough,
)
import preview_render as preview


KEEP = (-11, 2, 0)
BARBICAN = (-11, 0, 30)
DUNGEON = (-8, -8, 6)
FORTRESS_WAYPOINTS = {
    "approach": (0, 1, 55),
    "gate_passage": (0, 1, 36),
    "courtyard": (0, 1, 28),
    "keep_hall": (0, 3, 18),
    "upper_floor_1": (0, 9, 11),
    "upper_floor_2": (0, 15, 11),
    "roof": (0, 21, 11),
    "dungeon_landing": (0, 3, 6),
    "dungeon_corridor": (0, -7, 17),
    "dungeon_guard": (-1, -7, 29),
}

STONE = "minecraft:stone_bricks"
TRIM = "minecraft:polished_andesite"
SLAB = "minecraft:stone_brick_slab[type=bottom,waterlogged=false]"
LAMP = "minecraft:lantern[hanging=false,waterlogged=false]"
WATER = "minecraft:water[level=0]"
GRASS = "minecraft:grass_block"
STEPS = "minecraft:stone_brick_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]"
NEIGHBORS = ((0, -1), (0, 1), (-1, 0), (1, 0))


def _grow(points):
    return points | {(x + dx, z + dz) for x, z in points for dx, dz in NEIGHBORS}


def _interior(points):
    return {(x, z) for x, z in points
            if all((x + dx, z + dz) in points for dx, dz in NEIGHBORS)}


def _grade(z):
    return min(2, max(0, 27 - z))


def _island_and_moat(c):
    """Retain the island with a hollow rock shell. Enclose all water sources."""
    island = set()
    for z in range(-7, 43):
        width = min(z + 20, 18 - max(0, z - 35) // 2)
        island.update((x, z) for x in range(-width, width + 1))
    # The southern bridge needs eight water blocks, the rest of the ring five.
    basin = island | {(x, z) for x in range(-15, 16) for z in (43, 44, 45)}
    for _ in range(5):
        basin = _grow(basin)
    shore = _grow(_grow(basin))
    for z in range(51, 66):
        width = max(4, 63 - z)
        shore.update((x, z) for x in range(-width, width + 1))
    field = WeatheringPalette(17, 4.5)
    stone = {"minecraft:andesite": 4, "minecraft:cobblestone": 3,
             "minecraft:tuff": 3, "minecraft:cobbled_deepslate": 2}
    pavement = {"minecraft:andesite": 4, STONE: 3, "minecraft:cobblestone": 2}
    gravel = {"minecraft:gravel": 5, "minecraft:andesite": 3, "minecraft:clay": 2}
    # Step the lower rock inwards to carry the prison, leaving its rooms open.
    contours = [island]
    for _ in range(3):
        contours.append(_interior(contours[-1]))
    previous = set()
    for y in range(-9, 3):
        outline = contours[max(0, -6 - y)]
        section = {(x, z) for x, z in outline if y <= _grade(z)}
        skin = (section - _interior(section)) | (section - previous)
        if section - previous:
            skin.update(previous - _interior(previous))
        for x, z in skin:
            c.set_block(x, y, z, field.choose(x, y, z, stone))
        previous = section
    for x, z in island:
        y = _grade(z)
        state = GRASS
        if abs(x) <= 3 or (23 <= z <= 31 and abs(x) <= 11):
            state = field.choose(x, y, z, pavement)
        if z in (25, 26) and abs(x) <= 4:
            state = STEPS
        c.set_block(x, y, z, state)
    for x, z in basin - island:
        c.set_block(x, -4, z, field.choose(x, -4, z, gravel))
        c.set_block(x, -3, z, WATER)
    for x, z in shore - basin:
        roadside = z >= 51 and abs(x) <= 4
        road_y = -max(0, z - 56)
        y = road_y if roadside else min(-1, road_y)
        c.fill((x, max(-9, min(-4, y - 2)), z), (x, y, z), field.choose(x, y, z, stone))
        if roadside:
            state = TRIM if abs(x) == 4 else field.choose(x, y, z, pavement)
            if abs(x) < 4 and 56 <= z <= 64:
                state = STEPS
        else:
            state = GRASS if field.noise(x, 0, z) > 0.31 else "minecraft:coarse_dirt"
        c.set_block(x, y, z, state)
        if state == GRASS and (13 * x + 29 * z) % 17 == 0:
            c.set_block(x, y + 1, z, "minecraft:fern")
    for x, z, turns in ((-12, -13, 0), (24, 8, 1), (-24, 22, 3)):
        tree = build_forked_bough(6, 2, 3, leaf_radius=2)
        tree.paste(build_forked_bough(4, 2, 3, leaf_radius=2).rotate_y(2))
        c.paste(tree.rotate_y(turns), (x, 0, z))


def _curtain(c):
    """A low, clipped ward wall joins the flanks of the higher gate towers."""
    enclosure = set()
    for z in range(-4, 39):
        width = min(16, z + 17, 51 - z)
        enclosure.update((x, z) for x in range(-width, width + 1))
    middle = _interior(enclosure)
    inner = _interior(_interior(middle))
    for x, z in enclosure - inner:
        if z >= 32 and abs(x) <= 11:
            continue
        edge = (x, z) not in middle
        if edge:
            c.fill((x, _grade(z), z), (x, 4, z), STONE)
        c.set_block(x, 5, z, TRIM if edge else STONE)
        if not edge:
            continue
        c.set_block(x, 6, z, STONE)
        along_face = x if z in (-4, 38) else z
        if along_face % 4 in (0, 1):
            c.set_block(x, 7, z, SLAB)
        if along_face % 6 == 0:
            dx = (1 if x > 0 else -1) if z not in (-4, 38) else 0
            dz = 0 if dx else (1 if z > 0 else -1)
            c.fill((x + dx, _grade(z), z + dz), (x + dx, 2, z + dz), STONE)
            c.set_block(x + dx, 3, z + dz, SLAB)
    # Reach the west wall walk from the upper terrace, beside the keep porch.
    for i in range(3):
        x, y = -11 - i, 3 + i
        c.fill((x, 2, 23), (x, y - 1, 24), STONE)
        c.fill((x, y, 23), (x, y, 24), STEPS.replace("north", "west"))


def _forecourt(c):
    for sign in (-1, 1):
        for z in (24, 25, 26):
            x, y = sign * 5, _grade(z)
            c.set_block(x, y, z, TRIM)
            c.set_block(x, y + 1, z, SLAB)
        for z in (24, 54):
            x, y = sign * 5, 2 if z == 24 else -1
            c.fill((x, y, z), (x, y + 1, z), STONE)
            c.set_block(x, y + 2, z, "minecraft:chiseled_stone_bricks")
            c.set_block(x, y + 3, z, LAMP)
    # A windlass over the well and a target butt occupy opposite court margins.
    for dx, dz in NEIGHBORS:
        c.set_block(-8 + dx, 1, 28 + dz, STONE)
    c.set_block(-8, 0, 28, WATER)
    c.set_block(-8, -1, 28, STONE)
    for dx, dz in NEIGHBORS:
        c.set_block(-8 + dx, 0, 28 + dz, STONE)
    for x in (-9, -7):
        c.fill((x, 2, 28), (x, 3, 28), "minecraft:dark_oak_fence")
    c.fill((-9, 4, 28), (-7, 4, 28), "minecraft:stripped_spruce_log[axis=x]")
    c.fill((-8, 2, 28), (-8, 3, 28), "minecraft:chain[axis=y,waterlogged=false]")
    for x, z in ((9, 28), (11, 29)):
        c.set_block(x, 1, z, "minecraft:hay_block[axis=y]")
        c.set_block(x, 2, z, "minecraft:white_wool")
        c.set_block(x, 2, z - 1, "minecraft:stone_button[face=wall,facing=north,powered=false]")
    for x, z in ((-12, 25), (12, 25), (-11, 28), (11, 27)):
        c.set_block(x, _grade(z) + 1, z, "minecraft:flowering_azalea_leaves[persistent=true]")


def _open_cellar(c, dungeon):
    """Carve the descending headroom through the hall floor and its footing."""
    cx, rise = 8, 10
    ox, oy, oz = DUNGEON
    for z in range(rise + 2):
        support = rise if z == 0 else max(0, rise + 1 - z)
        c.fill((ox + cx - 1, oy + support + 1, oz + z),
               (ox + cx + 1, oy + support + 3, oz + z), AIR)
    c.paste(dungeon, DUNGEON)
    # Mark the open edge on three sides. Leave the landing's north end free.
    for x in (-2, 2):
        for z in range(7, 12):
            c.set_block(x, 3, z, "minecraft:dark_oak_fence[north=true,south=true]")
        c.set_block(x, 3, 6, "minecraft:chiseled_stone_bricks")
        c.set_block(x, 4, 6, LAMP)
    for x in range(-2, 3):
        c.set_block(x, 3, 12, "minecraft:dark_oak_fence[east=true,west=true]")
    # The south service door opens into a rock-cut supply bay below the ward.
    c.hollow_box((-2, -8, 33), (2, -4, 37), STONE)
    c.fill((-1, -7, 33), (1, -5, 33), AIR)
    for x in (-1, 1):
        c.set_block(x, -7, 36, "minecraft:barrel[facing=north]")
    c.set_block(0, -5, 36, "minecraft:lantern[hanging=true,waterlogged=false]")


def build_mini_fortress() -> VoxelCanvas:
    """Place three independent landmarks around a stair connecting the wards."""
    keep = build_castle_keep(seed=11)
    gate = build_drawbridge_barbican(drawbridge_open=True, seed=23)
    dungeon = build_castle_dungeon(seed=37)
    c = VoxelCanvas()
    _island_and_moat(c)
    _curtain(c)
    _forecourt(c)
    c.paste(keep, KEEP)
    for z in range(30, 33):
        c.fill((-11, z - 32, z), (-11, 0, z), AIR)
    c.paste(gate, BARBICAN)
    # Remove the standalone moat's end stops where it joins the wet ditch.
    for x in (-11, 11):
        c.fill((x, -3, 43), (x, -3, 50), WATER)
    _open_cellar(c, dungeon)
    samples = [(x, y, z) for y in (5, 11, 17) for x in (-5, 0, 5)
               for z in (5, 11, 17)]
    samples.extend((x, -5, z) for x in (-6, -2, 2, 6) for z in (9, 14, 19, 24, 29))
    samples.extend((x, y, z) for x in (-7, 7) for z in (33, 39) for y in (4, 10))
    _academy_lighting(c, samples)
    return c


def render_fortress_preview(c, path):
    """Use the kit's six architectural views and a seventh, cellar cutaway view."""
    image = preview._Raster()
    visible = {p: s for p, s in c.blocks.items() if not s.startswith("minecraft:light[")}
    bounds = c.bounds()
    dims = [hi - lo + 1 for lo, hi in zip(*bounds)]
    image.rect(0, 0, 1080, 64, preview._INK)
    image.rect(24, 16, 28, 48, preview._BRASS)
    image.label(42, 22, "MOATED FORTRESS", 3, preview._CARD)
    summary = f"X {dims[0]}   Y {dims[1]}   Z {dims[2]}     /     {len(c.blocks):,} BLOCKS"
    image.label(1056 - 12 * len(summary), 25, summary, 2, preview._CARD)
    body = preview._frame(image, (24, 80, 636, 460), "ISOMETRIC", "FROM SOUTHEAST")
    preview._iso(image, body, visible, bounds[0])

    # Slice above the cell furnishings and preserve the descending stair cheeks.
    cut = {}
    for (x, y, z), state in visible.items():
        if -8 <= x <= 8 and 6 <= z <= 32 and y >= -8:
            height = -5
            if abs(x) <= 2 and z <= 16:
                height = max(height, min(2, 10 - z))
            if y <= height:
                cut[x, y, z] = state
    body = preview._frame(image, (650, 80, 1056, 460), "DUNGEON", "ROOF REMOVED")
    preview._iso(image, body, cut, DUNGEON)
    for i, direction in enumerate(("TOP", "SOUTH", "EAST", "NORTH", "WEST")):
        x = 24 + 209 * i
        body = preview._frame(image, (x, 476, x + 196, 680), direction,
                              "NORTH UP" if direction == "TOP" else "")
        preview._ortho(image, body, visible, bounds, direction)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image.png())
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=SKILL_DIR.parents[1] / "forge" / "runs" / "castle_fortress")
    output = parser.parse_args().output_dir
    fortress = build_mini_fortress()
    for path in export_canvas(fortress, output / "mini_fortress").values():
        print(path)
    print(render_fortress_preview(fortress, output / "mini_fortress_preview.png"))
