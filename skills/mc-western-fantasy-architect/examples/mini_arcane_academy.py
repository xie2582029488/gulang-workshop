"""A four-building academy arranged around an eight-point compass court.

Enter the south gate at (-4, 1, 27). The lecture hall terminates the meridian
walk. The western observatory looks across the court toward the alchemist's
workshop. A path past the hall arcade leads to the wizard's spiral stair.

Run this file with Python 3.10+ to export the two blueprints and six-view PNG.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from builder_core import VoxelCanvas
from exporter import export_canvas
from fantasy_kit import (
    _academy_lighting, build_academy_lecture_hall, build_alchemist_workshop,
    build_carved_archway, build_forked_bough, build_observatory_dome, build_pointed_arch,
    build_wizard_tower, with_properties,
)
from preview_render import render_preview


ASHLAR = "minecraft:stone_bricks"
PAVER = "minecraft:polished_andesite"
PALE = "minecraft:polished_diorite"
SLATE = "minecraft:deepslate_bricks"
COPPER = "minecraft:waxed_cut_copper"
LAMP = "minecraft:lantern[hanging=false,waterlogged=false]"
HEDGE = "minecraft:azalea_leaves[persistent=true]"


def _chamfered(x0, z0, x1, z1, cut):
    return {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)
            if min(x - x0, x1 - x) + min(z - z0, z1 - z) >= cut}


def _walk(points, radius):
    """Widen the centerline before edging so adjacent lanes share a junction."""
    walk = set()
    for (x, z), (end_x, end_z) in zip(points, points[1:]):
        dx, dz = end_x - x, end_z - z
        length = max(abs(dx), abs(dz))
        for step in range(length + 1):
            cx, cz = x + round(dx * step / length), z + round(dz * step / length)
            for i in range(-radius, radius + 1):
                for j in range(-radius, radius + 1):
                    if i * i + j * j <= radius * radius + 1:
                        walk.add((cx + i, cz + j))
    return walk


def _terrace(c):
    # Each range has a short strip of lawn behind it. The outer masonry follows
    # these wings, with a rounded observatory apron and a projecting gate landing.
    lawn = (_chamfered(-32, -15, 29, 23, 5) | _chamfered(-24, -40, 10, -5, 4)
            | _chamfered(7, -35, 30, -10, 5) | _chamfered(6, 1, 34, 25, 4)
            | _chamfered(-33, 8, -12, 24, 4) | _chamfered(-13, 17, 5, 30, 4))
    lawn.update((x, z) for x in range(-39, -14) for z in range(-13, 12)
                if (x + 27)**2 + (z + 1)**2 <= 145)
    court = _chamfered(-14, -9, 6, 11, 6)
    paving = (court | _walk([(-4, 30), (-4, 9), (-5, -6), (-5, -11)], 2)
              | _walk([(-9, 1), (-15, 1), (-18, -1), (-21, -1)], 2)
              | _walk([(1, 5), (6, 8), (8, 13), (13, 14)], 2)
              | _walk([(1, -3), (7, -7), (15, -9), (19, -13), (19, -18)], 2)
              | _walk([(-4, 15), (-15, 15), (-29, 15)], 1)
              | _walk([(-16, 0), (-13, 6), (-13, 15)], 1)
              | _walk([(8, -7), (8, -32)], 1))
    neighbors = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for x, z in sorted(lawn):
        edge = any((x + dx, z + dz) not in lawn for dx, dz in neighbors)
        if edge:
            c.set_block(x, -1, z, SLATE)
        state = ASHLAR if edge else "minecraft:grass_block"
        if (x, z) in paving:
            curb = any((x + dx, z + dz) not in paving for dx, dz in neighbors)
            state = PALE if curb else PAVER
        c.set_block(x, 0, z, state)

    # Four long cardinal points and shorter diagonal points are set flush into
    # a midnight-green field. The daily north-south transit line runs to the gate.
    for z in range(-10, 31):
        c.set_block(-4, 0, z, COPPER if z % 4 == 0 else "minecraft:chiseled_stone_bricks")
    for dx in range(-7, 8):
        for dz in range(-7, 8):
            x, z = -4 + dx, 1 + dz
            short, long = sorted((abs(dx), abs(dz)))
            if long * long + short * short > 52:
                continue
            state = "minecraft:dark_prismarine"
            if long * long + short * short >= 38:
                state = SLATE
            if short == 0 or (short == 1 and long <= 4) or (short == long <= 3):
                state = COPPER if dx + dz > 0 else PALE
            if short == long == 0 or (short == 0 and long == 7):
                state = "minecraft:glowstone"
            c.set_block(x, 0, z, state)


def _lamp(c, x, z):
    c.set_block(x, 1, z, "minecraft:chiseled_tuff_bricks")
    c.fill((x, 2, z), (x, 3, z), "minecraft:polished_blackstone_wall[up=true]")
    c.set_block(x, 4, z, LAMP)


def _herb_garden(c):
    # The beds open to the path from both ends, with a covered seat at the
    # head of the rill and a stone bridge between the two planting strips.
    for x in range(-30, -15):
        for z in (10, 14, 17, 19, 22):
            c.set_block(x, 0, z, ASHLAR)
        if -29 <= x <= -17:
            c.set_block(x, -1, 18, "minecraft:sea_lantern" if x % 5 == 0 else SLATE)
            c.set_block(x, 0, 18, "minecraft:water[level=0]")
        for z, herb in ((12, "allium"), (13, "cornflower"), (20, "azure_bluet")):
            if x % 4 and x > -26 and x != -22:
                c.set_block(x, 1, z, f"minecraft:{herb}")
        if x % 3 == 0:
            c.set_block(x, 1, 21, HEDGE)
    for z in range(16, 22):
        if 17 <= z <= 19:
            c.set_block(-22, 1, z, "minecraft:polished_diorite_slab[type=bottom]")
        else:
            c.set_block(-22, 0, z, PALE)
    c.set_block(-30, 0, 18, ASHLAR)
    c.set_block(-16, 0, 18, ASHLAR)
    c.set_block(-25, 1, 18, "minecraft:lily_pad")

    for x in (-30, -26):
        for z in (13, 17):
            c.set_block(x, 1, z, PAVER)
            c.fill((x, 2, z), (x, 4, z), "minecraft:stripped_dark_oak_log[axis=y]")
        c.fill((x, 5, 12), (x, 5, 18), "minecraft:stripped_dark_oak_log[axis=z]")
    for z in (12, 14, 16, 18):
        c.fill((-31, 6, z), (-25, 6, z), "minecraft:dark_oak_slab[type=bottom]")
        for x in (-30, -29):
            c.set_block(x, 7, z, "minecraft:flowering_azalea_leaves[persistent=true]")
    c.fill((-30, 1, 14), (-30, 1, 16), with_properties("minecraft:dark_oak_stairs", facing="west"))


def _hall_arcade(c):
    # At the hall's east flank a shallow copper shed bears on three pale
    # arcades. The south end opens directly onto the tower path.
    for z in (-28, -22, -16):
        arch = build_pointed_arch(7, 6, 1, palette={
            "foundation": {ASHLAR: 1}, "trim": {PALE: 1},
            "masonry_stair": {"minecraft:polished_diorite_stairs": 1},
        })
        c.paste(arch.rotate_y(1), (10, 0, z))
        c.set_block(8, 5, z, "minecraft:lantern[hanging=true,waterlogged=false]")
    for z in range(-31, -12):
        c.fill((7, 0, z), (9, 0, z), PAVER)
        c.set_block(6, 6, z, "minecraft:stripped_dark_oak_log[axis=z]")
        c.fill((7, 6, z), (8, 6, z), "minecraft:waxed_weathered_cut_copper")
        c.set_block(9, 6, z, "minecraft:waxed_weathered_cut_copper_stairs[facing=west]")
        c.fill((10, 6, z), (11, 6, z), "minecraft:waxed_oxidized_cut_copper_slab[type=bottom]")


def _grounds(c):
    _terrace(c)
    _herb_garden(c)
    _hall_arcade(c)
    gate = build_carved_archway(7, 7, 2, palette="arcane_wizard")
    c.paste(gate, (-7, 0, 25))
    for x in (-11, -10, -9, -8, 0, 1, 2, 3):
        c.set_block(x, 1, 25, ASHLAR)
        c.set_block(x, 2, 25, "minecraft:stone_brick_slab[type=bottom]")
    for x, z in [(-11, 25), (3, 25), (-11, -6), (2, 8), (-16, 4),
                 (8, 10), (15, -12), (24, -14)]:
        _lamp(c, x, z)

    for x, z, facing in [(-11, 5, "west"), (3, -3, "east")]:
        c.fill((x, 1, z), (x, 1, z + 2), with_properties("minecraft:dark_oak_stairs", facing=facing))
    for x, z, turns in [(-24, -18, 2), (-22, -27, 3), (24, -2, 1), (4, 18, 0)]:
        bough = build_forked_bough(6, 2, 3, leaf_radius=2, timber="minecraft:oak_log")
        low = build_forked_bough(4, 2, 3, leaf_radius=2, timber="minecraft:oak_log",
                                 leaves="minecraft:oak_leaves")
        bough.paste(low.rotate_y(2))
        c.paste(bough.rotate_y(turns), (x, 1, z))


def build_mini_academy() -> VoxelCanvas:
    """Assemble four independent modules around the court's sightlines."""
    tower = build_wizard_tower(6, 17, seed=42)
    observatory = build_observatory_dome(8, 7, seed=17)
    workshop = build_alchemist_workshop(15, 19, seed=8)
    hall = build_academy_lecture_hall(23, 27, palette={
        "roof": {"minecraft:deepslate_tiles": 1},
        "roof_stair": {"minecraft:deepslate_tile_stairs": 1},
        "roof_slab": {"minecraft:deepslate_tile_slab": 1},
    }, seed=31)

    campus = VoxelCanvas()
    _grounds(campus)
    campus.paste(hall, (-16, 0, -36))
    campus.paste(tower, (19, 0, -24))
    campus.paste(observatory.rotate_y(3), (-27, 0, -1))
    campus.paste(workshop.rotate_y(1), (30, 0, 7))
    # Sample the nave, study, drum and loft after all visible fittings are in
    # place. The lateral dome samples leave the meridian slit untouched.
    _academy_lighting(campus, [
        (-5, 10, -28), (-5, 10, -21), (-5, 10, -14),
        (19, 12, -22), (21, 20, -24), (-29, 10, -5), (-29, 10, 3),
        (25, 8, 13), (18, 5, 15),
    ])
    return campus


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=SKILL_DIR.parents[1] / "forge" / "runs" / "arcane_academy")
    output = parser.parse_args().output_dir
    academy = build_mini_academy()
    for path in export_canvas(academy, output / "mini_academy").values():
        print(path)
    print(render_preview(academy, output / "mini_academy_preview.png"))
