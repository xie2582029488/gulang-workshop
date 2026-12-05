"""Build a surveyed coastal settlement and render its terrain-first handoff."""

from __future__ import annotations

import json
import sys
from importlib import import_module
from math import sqrt
from pathlib import Path

ARCHITECT = Path(__file__).resolve().parents[1]
TERRAIN = ARCHITECT.parent / "mc-western-fantasy-terrain-dlc"
sys.path.insert(0, str(ARCHITECT.parent))
sys.path.insert(0, str(ARCHITECT / "scripts"))

# Each skill ships its own builder_core, so load the DLC as a qualified package.
terrain_forge = import_module(f"{TERRAIN.name}.scripts.terrain_forge")
site_survey = import_module(f"{TERRAIN.name}.scripts.site_survey")

from builder_core import VoxelCanvas
from fantasy_kit import build_castle_keep, build_frontage_cottage, build_round_tower
from preview_render import render_preview
from terrain_adapter import extend_piers_to_terrain, load_terrain_site, place_adapted_building
from validator import validate_terrain_fit

DIRECTIONS = {"south": (0, 1), "west": (-1, 0), "north": (0, -1), "east": (1, 0)}
STONE = "minecraft:stone_bricks"


def place_keep(host, site):
    hx, _, hz = site.survey_plan["hero_site"]["anchor"]
    ax, _, az = site.survey_plan["road_nodes"]["hero_approach"]
    facing = max(DIRECTIONS, key=lambda name: (ax - hx) * DIRECTIONS[name][0]
                 + (az - hz) * DIRECTIONS[name][1])
    keep = build_castle_keep(width=19, depth=19, storeys=2, seed=9)
    keep = keep.rotate_y(list(DIRECTIONS).index(facing))
    low, high = keep.bounds()
    origin = (hx - (low[0] + high[0]) // 2, hz - (low[2] + high[2]) // 2)
    return place_adapted_building(host, keep, site, origin, door_facing=facing,
                                 skirt_style="arcade_underbuild", seed=9)


def cottage(frontage, depth, index):
    """A narrow timber house sized to the surveyed frontage and backing depth."""
    return build_frontage_cottage(frontage // 2 * 2 + 1, depth, index)


def place_houses(host, site, keep):
    occupied = set(keep["footprint"])
    parcels = site.survey_plan["parcels"]
    houses = []
    for parcel in parcels:
        if parcel["recommended_kind"] not in ("slope_house", "flat_townhouse", "terraced_row"):
            continue
        x0, z0, x1, z1 = parcel["rect"]
        cells = {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)}
        if occupied & cells or parcel["max_y"] < site.water_y + 3:
            continue
        facing = parcel["front_facing"]
        width, depth = x1 - x0 + 1, z1 - z0 + 1
        if facing in ("east", "west"):
            width, depth = depth, width
        # Keep a margin behind the deepest parcels for masonry and planting.
        house = cottage(width, min(depth, 5), len(houses)).rotate_y(list(DIRECTIONS).index(facing))
        placement = place_adapted_building(host, house, site, parcel["anchor"],
                                           door_facing=facing, seed=len(houses))
        houses.append(placement)
        occupied.update(cells)
        if len(houses) == 4:
            return houses
    raise RuntimeError("The survey did not provide four suitable town parcels")


def place_watergate(host, site):
    line = next(line for line in site.survey_plan["waterfront_bastion_lines"]
                if line["shore_facing"] == "south" and len(line["piers"]) >= 9)
    shelf = [(x, z) for x, _, z in line["shelf_trace"]]
    selected = line["piers"][1:12:2]
    indexes = [shelf.index((pier["anchor"][0], pier["anchor"][2])) for pier in selected]
    facing = line["shore_facing"]
    sx, sz = DIRECTIONS[facing]
    deck = max(line["deck_y"], site.water_y + 8)
    towers = build_round_tower(3, 12, roof_height=6, shape="octagonal", seed=6)
    specs = []
    for i, pier in enumerate(selected):
        x, z = shelf[indexes[i]]
        cells = {(x + sx * j - sz * k, z + sz * j + sx * k)
                 for j in (-1, 0, 1) for k in (0, 1)}
        if i in (0, len(selected) - 1):
            cells = {(x + tx, z + tz) for tx, ty, tz in towers.blocks if ty == 0}
        specs.append({**pier, "cells": cells, "shore_facing": facing})
    report = extend_piers_to_terrain(host, specs, site, top_y=deck, tie_beam_depth=2, seed=9)

    for left, right in zip(indexes, indexes[1:]):
        # Widen the traced shelf into a wall walk and spring each arch at its bearings.
        for index in range(left, right + 1):
            t = (index - left) / (right - left)
            spring = deck - 5 + round(3 * sqrt(max(0, 1 - (2 * t - 1) ** 2)))
            x, z = shelf[index]
            for j in (-1, 0, 1):
                px, pz = x + sx * j, z + sz * j
                for y in range(max(spring, site.ground_y(px, pz) + 1), deck + 1):
                    state = "minecraft:polished_andesite" if y == spring else STONE
                    host.set_block(px, y, pz, state)
                if abs(j) == 1 and (j == 1 or index % 2 == 0):
                    host.set_block(px, deck + 1, pz, STONE)
                    if index % 2 == 0:
                        host.set_block(px, deck + 2, pz, STONE)
    for index, target in ((indexes[0], indexes[1]), (indexes[-1], indexes[-2])):
        x, z = shelf[index]
        tx, tz = shelf[target]
        door = max(DIRECTIONS, key=lambda name:
                   (tx - x) * DIRECTIONS[name][0] + (tz - z) * DIRECTIONS[name][1])
        tower = towers.rotate_y(list(DIRECTIONS).index(door))
        # Open the wall walk through the tower portal, then install the tower.
        dx, dz = DIRECTIONS[door]
        for step in range(1, 5):
            for y in (deck + 1, deck + 2):
                if site.ground_y(x + dx * step, z + dz * step) < y:
                    host.set_block(x + dx * step, y, z + dz * step, "minecraft:air")
        host.paste(tower, (x, deck, z))
    return report


def main():
    out = ARCHITECT / "examples" / "_verify_out"
    seed = 9
    natural = terrain_forge.generate_natural_terrain(
        "coastal_headland", width=128, depth=128, seed=seed, vegetation=False,
    )
    surveyed = site_survey.survey_and_plan_site(natural, seed=seed)
    manifest = site_survey.save_site_package(natural, surveyed, out)
    site = load_terrain_site(manifest)

    host = VoxelCanvas()
    host.paste(natural.canvas)
    for road in site.survey_plan["roads"]:
        if road["crossing_id"] is None:
            for x, feet, z in road["points"]:
                host.set_block(x, feet - 1, z, "minecraft:gravel")
    keep = place_keep(host, site)
    houses = place_houses(host, site, keep)
    watergate = place_watergate(host, site)
    result = validate_terrain_fit(host, site, [keep, *houses, watergate])
    print(json.dumps(result, indent=2))
    if not result["ok"]:
        raise SystemExit("Terrain fit validation failed")
    print(render_preview(host, out / "terrain_first_preview.png"))


if __name__ == "__main__":
    main()
