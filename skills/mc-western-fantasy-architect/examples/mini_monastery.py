"""A small abbey with a processional nave and four ranges around a herb garth.

Enter from the south at (0, 1, 28). The north walk opens to the church, the
east walk to the chapter house and the west walk to the refectory. The library
opens off the south walk. The bell tower opens directly into the north aisle.
The cloister paving and all six ground-floor thresholds are at y=0.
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
    build_bell_tower_belfry, build_carved_archway, build_chandelier,
    build_cloister_courtyard, build_grand_library_wing, build_great_hall,
    build_monastery_chapter_house, build_pitched_roof, build_plaza_fountain,
    build_pointed_arch, build_rose_window, load_palette, with_properties,
)
from preview_render import render_preview


STONE = "minecraft:stone_bricks"
TRIM = "minecraft:polished_andesite"
PALE = "minecraft:polished_diorite"
SLATE = "minecraft:deepslate_tiles"
LAMP = "minecraft:lantern[hanging=true,waterlogged=false]"
GLASS = "minecraft:light_blue_stained_glass"
CHURCH = dict(load_palette("default_gothic"), trim={PALE: 1}, roof={SLATE: 1},
              roof_stair={"minecraft:deepslate_tile_stairs": 1},
              roof_slab={"minecraft:deepslate_tile_slab": 1})


def _passage(c, x, z, *, through_x=False):
    """Cut the host and fit an illuminated arch into the same wall plane."""
    dx, dz = (0, 1) if through_x else (1, 0)
    c.fill((x - dx, 1, z - dz), (x + dx, 4, z + dz), AIR)
    arch = build_pointed_arch(5, 5, 1, palette=CHURCH)
    c.paste(arch.rotate_y(int(through_x)), (x, 0, z))
    c.set_block(x, 3, z, LAMP)


def _chancel(c):
    """Cap the narrower choir with a faceted apse and three altar lights."""
    outline = {z: half for z, half in
               [(-7, 2), (-6, 3), (-5, 4), (-4, 4), (-3, 4), (-2, 4), (-1, 4)]}
    plan = {(x, z) for z, half in outline.items() for x in range(-half, half + 1)}
    # Extend the plan into the nave to give the apse a continuous ridge.
    joined = plan | {(x, z) for x in range(-4, 5) for z in range(5)}
    for x, z in sorted(plan):
        c.fill((x, 0, z), (x, 1, z), TRIM)
        neighbors = ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1))
        perimeter = any(point not in joined for point in neighbors)
        if perimeter:
            c.fill((x, 2, z), (x, 8, z), STONE)
            if (z == -7 and abs(x) <= 1) or (abs(x) == 4 and z == -3):
                c.fill((x, 4, z), (x, 6, z), GLASS)
                c.set_block(x, 7, z, "minecraft:yellow_stained_glass")
        course = min(4, 7 + z, 4 - abs(x), 8 + z - abs(x))
        top = 9 + max(course, 0)
        c.set_block(x, top - 1, z, SLATE)
        c.set_block(x, top, z, with_properties("minecraft:deepslate_tile_slab", type="bottom"))
    c.fill((-3, 1, 0), (3, 1, 1), TRIM)
    c.fill((-3, 1, 2), (3, 1, 2), with_properties("minecraft:polished_andesite_stairs", facing="north"))
    c.fill((-1, 2, -5), (1, 2, -5), PALE)
    for x in (-1, 0, 1):
        c.set_block(x, 3, -5, "minecraft:white_candle[candles=3,lit=true,waterlogged=false]")


def _abbey_church():
    """Build the nave, side aisles and choir before placing the bell tower."""
    c = VoxelCanvas()
    ashlar = WeatheringPalette(seed=23, scale=3.5)
    c.fill((-7, 0, 0), (7, 0, 32), STONE)
    c.fill((-1, 0, 0), (1, 0, 32), TRIM)

    for side in (-1, 1):
        for z in range(33):
            for y in range(1, 8):
                x = 7 * side
                c.set_block(x, y, z, ashlar.choose(x, y, z, CHURCH["wall"]))
            for y in range(10, 17):
                x = 4 * side
                c.set_block(x, y, z, ashlar.choose(x, y, z, CHURCH["upper_wall"]))
            for span in range(4, 9):
                x, y = side * span, 15 - span
                c.set_block(x, y - 1, z, SLATE)
                c.set_block(x, y, z, with_properties("minecraft:deepslate_tile_stairs",
                                                     facing="west" if side > 0 else "east"))
            if z % 8 == 0:
                c.fill((8 * side, 0, z), (8 * side, 4, z), STONE)
                c.set_block(8 * side, 5, z, with_properties("minecraft:stone_brick_stairs",
                                                           facing="west" if side > 0 else "east"))
        for bay in (4, 12, 20, 28):
            # The two longitudinal arcades physically bear the clerestory.
            arch = build_pointed_arch(9, 10, 1, palette=CHURCH, seed=bay)
            for u in range(-4, 5):
                head = max(y for x, y, z in arch.blocks if x == u)
                arch.fill((u, head + 1, 0), (u, 10, 0), STONE)
            c.paste(arch.rotate_y(1), (4 * side, 0, bay))
            for span, bottom, height in [(7, 2, 5), (4, 11, 6)]:
                window = build_pointed_arch(5, height, 1, glazed=True, palette=CHURCH)
                c.paste(window.rotate_y(1 if side > 0 else 3), (span * side, bottom, bay))
        # Transverse pews stop short of the processional and side aisles.
        for z in (8, 11, 15, 19, 23, 26):
            c.fill((2 * side, 1, z), (3 * side, 1, z),
                   with_properties("minecraft:spruce_stairs", facing="south"))
        for z in (5, 16, 27):
            c.set_block(6 * side, 7, z, "minecraft:chain[axis=y,waterlogged=false]")
            c.set_block(6 * side, 6, z, LAMP)

    roof = build_pitched_roof(9, 33, 6, style="steep_gothic", palette=CHURCH, seed=54)
    for z in (0, 32):
        for x in range(-7, 8):
            if abs(x) > 4:
                top = 14 - abs(x)
            else:
                top = 16 + min(y for u, y, w in roof.blocks if u == x + 4 and w == z)
            c.fill((x, 1, z), (x, top, z), STONE)
    c.paste(roof, (-4, 16, 0))

    # The choir opens behind a triumphal arch; the west rose is recessed
    # into the full gable above a separate, walk-through two-order entrance.
    triumphal_arch = build_pointed_arch(9, 11, 1, palette=CHURCH, glazed=True)
    for point, state in triumphal_arch.blocks.items():
        c.set_block(*point, AIR if "glass" in state else state)
    _chancel(c)
    c.fill((-2, 1, 32), (2, 5, 32), AIR)
    c.paste(build_carved_archway(7, 8, 2, palette=CHURCH), (-3, 0, 32))
    c.fill((-3, 0, 33), (3, 0, 36), TRIM)
    c.paste(build_rose_window(3, 2, palette=CHURCH), (0, 13, 32))
    for z in (0, 32):
        c.fill((0, 23, z), (0, 25, z), PALE)
        c.fill((-1, 24, z), (1, 24, z), PALE)
    for z in (8, 16, 24):
        c.fill((-3, 15, z), (3, 15, z), "minecraft:stripped_spruce_log[axis=x]")
        c.set_block(0, 14, z, "minecraft:chain[axis=y,waterlogged=false]")
        c.paste(build_chandelier("medieval_iron", radius=1, drop=5), (0, 13, z))
    _passage(c, 7, 12, through_x=True)
    _passage(c, -7, 28, through_x=True)
    return c


def _herb_garth(c):
    c.fill((-12, 0, 4), (12, 0, 20), TRIM)
    for sign in (-1, 1):
        for north in (5, 15):
            c.fill((3 * sign, 0, north), (11 * sign, 0, north + 4), "minecraft:grass_block")
            for x in (4, 7, 10):
                c.set_block(sign * x, 1, north + 3, "minecraft:azalea_leaves[persistent=true]")
                c.set_block(sign * x, 1, north + 1, "minecraft:allium" if north == 5 else "minecraft:cornflower")
    c.paste(build_plaza_fountain(3, paving_width=1), (0, 0, 12))


def _churchyard(c):
    """Carry the public approach west from the church between the burial plots."""
    c.fill((-33, 0, -14), (-18, 0, 1), "minecraft:grass_block")
    c.fill((-33, 0, -9), (-18, 0, -7), "minecraft:andesite")
    for x in range(-33, -17):
        for z in (-14, 1):
            c.set_block(x, 1, z, with_properties("minecraft:stone_brick_wall",
                                                 east="low", west="low", up="false"))
    for z in (*range(-13, -9), *range(-6, 1)):
        c.set_block(-33, 1, z, with_properties("minecraft:stone_brick_wall",
                                               north="low", south="low", up="false"))
    for z in (-10, -6):
        c.fill((-33, 1, z), (-33, 2, z), STONE)
        c.set_block(-33, 3, z, "minecraft:lantern[hanging=false]")
    for x in (-29, -25, -21):
        for z in (-12, -4):
            c.set_block(x, 1, z, "minecraft:chiseled_stone_bricks")
            c.set_block(x, 2, z, with_properties("minecraft:stone_brick_slab", type="bottom"))
            c.set_block(x, 0, z + 1, "minecraft:coarse_dirt")


def build_mini_monastery() -> VoxelCanvas:
    """Place the abbey ranges around a 33×25 cloister and open their junctions."""
    church = _abbey_church()
    tower = build_bell_tower_belfry(9, 28, style="abbey", seed=13)
    chapter = build_monastery_chapter_house(7, 12, style="gothic", seed=4)
    refectory = build_great_hall(17, 25, 15, style="abbey_refectory", seed=5)
    library = build_grand_library_wing(15, 17, 15, style="medieval", seed=9)

    c = VoxelCanvas()
    c.paste(church.rotate_y(1), (17, 0, -8))
    c.paste(tower, (-15, 0, -24))
    c.paste(chapter.rotate_y(1), (26, 0, 12))
    c.paste(refectory.rotate_y(3), (-43, 0, 20))
    c.paste(library.rotate_y(2), (17, 0, 41))
    c.paste(build_cloister_courtyard(33, 25, seed=16), (-16, 0, 0))
    _herb_garth(c)
    _churchyard(c)

    # Each range meets the back wall of a covered walk. Pierce that wall at
    # its partner's entrance; the bell tower already meets the church aisle.
    for x, z, through_x in ((16, 12, True), (-16, 12, True),
                            (5, 0, False), (10, 24, False)):
        _passage(c, x, z, through_x=through_x)
    porch_roof = build_pitched_roof(5, 1, 2, palette="default_gothic")
    for x in (-17, 17):
        for z in (10, 14):
            c.fill((x, 0, z), (x, 4, z), TRIM)
        c.fill((x, 0, 11), (x, 0, 13), STONE)
        c.paste(porch_roof.rotate_y(1), (x, 5, 10))
    c.fill((-3, 0, 24), (3, 0, 30), STONE)
    c.fill((-2, 1, 24), (2, 5, 24), AIR)
    c.paste(build_carved_archway(7, 7, 2, palette=CHURCH), (-3, 0, 24))
    return c


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=SKILL_DIR.parents[1] / "forge" / "runs" / "major_landmarks")
    directory = parser.parse_args().output_dir
    monastery = build_mini_monastery()
    for path in export_canvas(monastery, directory / "mini_monastery").values():
        print(path)
    print(render_preview(monastery, directory / "mini_monastery_preview.png"))
