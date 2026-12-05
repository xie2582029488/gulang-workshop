"""Build and export the river town of Asterford on the Terrain DLC's live survey."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter, deque
from importlib import import_module
from pathlib import Path

ARCHITECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ARCHITECT.parent))
sys.path.insert(0, str(ARCHITECT / "scripts"))
terrain_forge = import_module("mc-western-fantasy-terrain-dlc.scripts.terrain_forge")
site_survey = import_module("mc-western-fantasy-terrain-dlc.scripts.site_survey")

from builder_core import VoxelCanvas
from cluster_layout import plan_cluster_layout
from exporter import export_canvas
from fantasy_kit import (
    build_bell_tower_belfry, build_castle_keep, build_cliff_carved_colonnade_gallery,
    build_four_sail_rotor, build_round_tower,
)
from nbt_io import read_litematic_with_version, read_schem_with_version
from parcel_zoning import classify_parcel_zoning
from terrain_fusion import fuse_building_to_terrain
from terrain_routes import build_city_routes, plan_city_switchback
from validator import validate_no_hollow_void_exposure, validate_terrain_fit

SEED = 27
DEFAULT_OUT = ARCHITECT.parents[1] / "forge" / "runs" / "terrain_city_fusion_exam"
WOOD = "dark_oak_log"
DECK = "spruce_planks"
STONE = "stone_bricks"
DIR = {"south": (0, 1), "west": (-1, 0), "north": (0, -1), "east": (1, 0)}


def stair(material, facing, half="bottom"):
    return f"{material}_stairs[facing={facing},half={half},shape=straight,waterlogged=false]"


def doors(c, x, y, z):
    for dy, half in enumerate(("lower", "upper")):
        c.set_block(x, y + dy, z, f"spruce_door[facing=south,half={half},hinge=left,open=false,powered=false]")


def pennant(c, x, y, z, color, direction=1):
    c.fill((x, y, z), (x, y + 4, z), "dark_oak_fence")
    for i, dy in enumerate((0, 0, -1, -1)):
        c.set_block(x + direction * (i + 1), y + 4 + dy, z, color + "_wool")
        if i in (0, 1):
            c.set_block(x + direction * (i + 1), y + 3, z, color + "_wool")


def keep():
    c = build_castle_keep(width=23, depth=23, storeys=2, storey_height=7, seed=4)
    belfry = build_bell_tower_belfry(width=9, height=28, style="cathedral", seed=11)
    c.paste(belfry, (7, 14, 7))
    # The central bell tower rests on the roof deck; four independently roofed
    # guard turrets surround it. A copper pennon identifies the riverside seat.
    pennant(c, 11, 41, 11, "red")
    c.fill((10, 4, 20), (12, 4, 21), "air")
    return c, (11, 1, 20)


def gallery():
    c = build_cliff_carved_colonnade_gallery(
        length=24, height=10, depth=8, tiers=2, style="gondor", seed=12,
    )
    # The central of three arches has its own threshold in the longitudinal walk.
    return c, (12, 1, 7)


HOUSE_STYLES = (
    ("white_terracotta", "brick", 7, 9, 2),
    ("calcite", "deepslate_tile", 9, 10, 2),
    ("yellow_terracotta", "mud_brick", 7, 9, 2),
    ("smooth_sandstone", "brick", 9, 10, 1),
    ("white_terracotta", "spruce", 7, 10, 2),
    ("smooth_sandstone", "deepslate_tile", 9, 9, 2),
)


def townhouse(variant=0):
    plaster, roof, w, d, storeys = HOUSE_STYLES[variant % len(HOUSE_STYLES)]
    c = VoxelCanvas()
    mid, eave = w // 2, 1 + 4 * storeys
    c.fill((1, 0, 1), (w - 2, 0, d - 2), STONE)
    for y in range(1, eave + 1):
        # The upper south face overhangs the shop downstairs by one block.
        front = d - (2 if y <= 4 else 1)
        for x in range(1, w - 1):
            for z in range(1, front + 1):
                if y % 4 == 0:
                    c.set_block(x, y, z, DECK)
                if x not in (1, w - 2) and z not in (1, front):
                    continue
                corners = x in (1, w - 2) and z in (1, front)
                post = corners or (z in (1, front) and x == mid and y >= 5)
                if post or y in (4, eave):
                    state = f"{WOOD}[axis={'y' if post else 'x' if z in (1, front) else 'z'}]"
                elif y % 4 in (2, 3) and (
                    (z in (1, front) and x in (2, w - 3)) or
                    (x in (1, w - 2) and z % 4 == 3)
                ):
                    state = "honeycomb_block" if (z + variant) % 4 == 0 else "light_gray_stained_glass"
                else:
                    state = plaster if y > 1 else "cobblestone"
                c.set_block(x, y, z, state)
    for x in range(w):
        ridge_y = eave + 1 + min(x, w - 1 - x)
        for z in range(d):
            facing = "east" if x < mid else "west"
            face = stair(roof, facing) if x != mid else f"{roof}_slab[type=bottom]"
            c.set_block(x, ridge_y, z, face)
            if z in (1, d - 1) and 1 <= x < w - 1:
                for y in range(eave + 1, ridge_y):
                    state = f"{WOOD}[axis=y]" if x == mid or ridge_y == y + 1 else plaster
                    c.set_block(x, y, z, state)
    # Window boxes cap the cantilevers and a mixed brick chimney breaks the ridge.
    c.fill((1, 4, d - 1), (w - 2, 4, d - 1), f"{WOOD}[axis=x]")
    c.set_block(mid, 4, d - 1, "air")
    for x in (1, w - 2):
        c.set_block(x, 3, d - 1, stair("dark_oak", "north", "top"))
    top = eave + min(2, mid) + 3
    c.fill((2, eave, 2), (2, top, 2), "bricks")
    c.set_block(2, top + 1, 2, "brick_wall")
    c.set_block(mid, 0, d - 1, "stone_bricks")
    doors(c, mid, 1, d - 2)
    c.set_block(mid + 1, 3, d - 2, "ochre_froglight")
    c.set_block(2, 1, 2, "barrel[facing=up]")
    if storeys > 1:
        for y in range(1, 6):
            c.set_block(2, y, 3, "ladder[facing=east,waterlogged=false]")
    return c, (mid, 1, d - 2)


def gatehouse():
    c = VoxelCanvas()
    for i, (x, z, h) in enumerate(((3, 4, 9), (13, 4, 11))):
        c.paste(build_round_tower(3, h, roof_height=5, roof_style="spire", seed=5 + i), (x, 0, z))
    c.fill((5, 0, 2), (11, 0, 6), STONE)
    c.fill((5, 5, 2), (11, 8, 6), STONE)
    for x in range(6, 11):
        for y in range(5, 8 - abs(8 - x)):
            c.fill((x, y, 2), (x, y, 6), "air")
        c.set_block(x, 9, 6, "chiseled_stone_bricks" if x % 2 == 0 else "stone_brick_slab")
    c.set_block(8, 7, 6, "chiseled_stone_bricks")
    pennant(c, 13, 16, 4, "red", direction=-1)
    c.fill((7, 0, 6), (9, 0, 7), STONE)
    return c, (8, 1, 7)


def market():
    c = VoxelCanvas()
    w, d = 15, 13
    for x in range(w):
        for z in range(d):
            c.set_block(x, 0, z, "polished_andesite" if x % 5 == 0 or z % 5 == 0 else "andesite")
    for n, (x, z) in enumerate(((1, 1), (10, 1), (1, 8), (10, 8))):
        color = ("red", "yellow", "blue", "orange")[n]
        for dx in (0, 3):
            for dz in (0, 3):
                c.fill((x + dx, 1, z + dz), (x + dx, 3, z + dz), "spruce_fence")
        for dx in range(-1, 5):
            for dz in range(4):
                mat = color if dx % 2 else "white"
                c.set_block(x + dx, 4 + int(dz in (1, 2)), z + dz, mat + "_wool")
        c.fill((x, 1, z + 2), (x + 3, 1, z + 2), DECK)
        c.set_block(x + 1, 2, z + 2, ("barrel[facing=up]", "flower_pot", "hay_block", "pumpkin")[n])
    c.hollow_box((6, 1, 4), (8, 1, 6), "mossy_stone_bricks")
    c.set_block(7, 1, 5, "water[level=0]")
    c.fill((6, 2, 5), (6, 4, 5), "dark_oak_fence")
    c.fill((8, 2, 5), (8, 4, 5), "dark_oak_fence")
    c.fill((5, 5, 5), (9, 5, 5), "dark_oak_slab")
    return c, (7, 1, d - 1)


def weigh_house():
    c, door = townhouse(3)
    # Hoisting frame beside the harbormaster's shed.
    c.fill((10, 0, 3), (12, 0, 7), STONE)
    c.fill((11, 1, 4), (11, 10, 4), "stripped_spruce_log[axis=y]")
    c.fill((7, 10, 4), (12, 10, 4), "stripped_dark_oak_log[axis=x]")
    c.line((11, 6, 4), (8, 9, 4), "dark_oak_planks")
    c.fill((8, 6, 4), (8, 9, 4), "chain[axis=y]")
    c.set_block(8, 5, 4, "barrel[facing=up]")
    return c, door


def windmill():
    c = VoxelCanvas()
    cx, cz = 7, 5
    for y in range(15):
        radius = 4.1 if y < 3 else (3.5 if y < 9 else 3.1)
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                r = math.hypot(dx, dz)
                if r > radius or (y not in (0, 7, 14) and r < radius - 1):
                    continue
                state = (STONE if y < 3 else f"{WOOD}[axis=y]" if
                         (abs(dx) == abs(dz) or y in (7, 13)) else "calcite")
                c.set_block(cx + dx, y, cz + dz, state)
    for y, r in enumerate((4, 3, 2, 1, 0), 15):
        for dx in range(-r, r + 1):
            for dz in range(-r, r + 1):
                if math.hypot(dx, dz) <= r + 0.2:
                    c.set_block(cx + dx, y, cz + dz, "dark_oak_planks")
    c.paste(build_four_sail_rotor(7, blade_width=3, timber="spruce_log", cloth="white_wool"), (cx, 12, 10))
    c.fill((cx, 0, 8), (cx, 0, 10), STONE)
    c.fill((cx, 1, 8), (cx, 2, 8), "air")
    doors(c, cx, 1, 9)
    return c, (cx, 1, 9)


FACTORIES = {
    "castle_belfry_keep": keep, "cliff_arcade": gallery, "cloth_market": market,
    "river_gatehouse": gatehouse, "harbor_weigh_house": weigh_house,
    "sail_windmill": windmill, "contour_townhouse": townhouse,
}
ZONES = {
    "summit_landmark": "castle_belfry_keep", "cliff_carved_facade": "cliff_arcade",
    "civic_market_plaza": "cloth_market", "crossing_fortification": "river_gatehouse",
    "harbor_waterfront": "harbor_weigh_house", "outer_agrarian": "sail_windmill",
    "contour_residential": "contour_townhouse",
}


def catalog():
    specs, cache = {}, {}
    for zone, builder in ZONES.items():
        specs[zone] = []
        for variant in range(len(HOUSE_STYLES) if builder == "contour_townhouse" else 1):
            kwargs = {"variant": variant} if builder == "contour_townhouse" else {}
            c, door = FACTORIES[builder](**kwargs)
            low, high = c.bounds()
            specs[zone].append({
                "builder": builder, "kwargs": kwargs, "local_rect": [low[0], low[2], high[0], high[2]],
                "local_door": list(door), "height": high[1] - door[1] + 1,
                "local_peak": list(min(p for p in c.blocks if p[1] == high[1])), "local_facing": "south",
            })
            cache[builder, variant] = c, door
    return specs, cache


def survey_town(site):
    """Extend the DLC network to an upstream quay, an outer lane and a market crossroads."""
    survey = site_survey.survey_and_plan_site(site, style="medieval", seed=SEED)
    nodes = survey["road_nodes"]
    switch = plan_city_switchback(site, survey, seed=SEED)
    if not switch:
        raise ValueError("The southern shoulder offers no suitable switchback.")
    dry = {p for p in site.height_field if not site.is_water(*p)}
    def point(cell):
        return [cell[0], site.ground_y(*cell), cell[1]]
    def add_road(name, start, end, target):
        nodes[end] = point(target)
        first = nodes[start][0], nodes[start][2]
        path = site_survey._road_path(site, dry, first, target)
        survey["roads"].append({"id": name, "from": start, "to": end, "crossing_id": None,
                                "points": [[x, site.ground_y(x, z) + 1, z] for x, z in path]})

    riverbank = nodes["crossing_landing"]
    shore = min((h for h in survey["harbor_sites"] if h["water_facing"] == "east"),
                key=lambda h: abs(h["anchor"][2] - survey["hero_site"]["anchor"][2]))
    add_road("quay_lane", "crossing_landing", "upper_quay", (shore["anchor"][0], shore["anchor"][2]))
    ox, _, oz = nodes["crossing_approach"]
    away = 1 if ox > riverbank[0] else -1
    add_road("mill_lane", "crossing_approach", "mill_lane_end", (ox + 20 * away, oz))
    ex, _, ez = nodes["mill_lane_end"]
    lots = []
    for dx in range(-6, 7):
        for dz in (*range(-18, -9), *range(10, 19)):
            x, z = ex + dx, ez + dz
            cells = [(u, v) for u in range(x - 8, x + 9) for v in range(z - 6, z + 7)]
            if not all(p in dry for p in cells):
                continue
            heights = [site.ground_y(*p) for p in cells]
            relief = max(heights) - min(heights)
            slope = sum(site.slope(*p) for p in cells) / len(cells)
            if relief <= 3 and slope <= 0.35:
                lots.append(((abs(dx) + abs(dz) + relief * 3 + slope, x, z), {
                    "id": "mill_close", "rect": [x - 8, z - 6, x + 8, z + 6], "anchor": point((x, z)),
                    "front_facing": "south" if dz < 0 else "north", "min_y": min(heights),
                    "max_y": max(heights), "avg_slope": round(slope, 4),
                    "recommended_kind": "farm", "recommended_zone": "outer_agrarian"}))
    survey["parcels"].append(min(lots, key=lambda lot: lot[0])[1])
    # Reuse the existing lower market approach where it rounds the middle shoulder.
    climb = next(r for r in survey["roads"] if r["to"] == "market")
    crest = nodes["market"]
    mid_level = riverbank[1] + (crest[1] - riverbank[1]) // 4
    def grade(p):
        x, y, z = p
        heights = [site.ground_y(x + i, z + j) for i in range(-3, 4) for j in range(-3, 4)]
        return abs(y - 1 - mid_level) + 3 * (max(heights) - min(heights)) + 2 * site.slope(x, z)
    junction = min(climb["points"], key=grade)
    nodes["market_cross"] = [junction[0], junction[1] - 1, junction[2]]
    for side, suffix in ((-1, "west"), (1, "east")):
        candidates = [p for p in dry if 10 <= side * (p[0] - junction[0]) <= 15
                      and abs(p[1] - junction[2]) <= 5 and site.slope(*p) <= 0.9]
        target = min(candidates, key=lambda p: (abs(site.ground_y(*p) - mid_level),
                                                abs(p[1] - junction[2]), p))
        add_road("cross_street_" + suffix, "market_cross", "market_" + suffix, target)
    # Follow a nearly level bench west of the main hairpin. Its outer elbow
    # and second mouth create real frontages on both sides of the upper town.
    middle_y = riverbank[1] + round((crest[1] - riverbank[1]) * .67)
    fork = min(climb["points"], key=lambda p:abs(p[1] - 1 - middle_y))
    join = min(climb["points"], key=lambda p:abs(p[1] - 1 - (middle_y + 5)))
    nodes["masons_fork"] = point((fork[0], fork[2]))
    flank = min((p for p in dry if 14 <= fork[0] - p[0] <= 20 and abs(p[1] - fork[2]) <= 9),
                key=lambda p: (abs(site.ground_y(*p) - middle_y), site.slope(*p), abs(p[1] - fork[2])))
    add_road("upper_contour", "masons_fork", "masons_elbow", flank)
    add_road("upper_contour_return", "masons_elbow", "masons_join", (join[0], join[2]))
    # A short high street connects the castle court with the lip of the bluff.
    cp = nodes["market"]
    high_bench = min((p for p in dry if 13 <= p[0] - cp[0] <= 16 and -6 <= p[1] - cp[2] <= 0),
                     key=lambda p:(abs(site.ground_y(*p) - cp[1]), site.slope(*p), p))
    add_road("bellfounders_lane", "market", "bellfounders_end", high_bench)
    hero = survey["hero_site"]["anchor"]
    upper_end = min((p for p in dry if hero[0] + 15 <= p[0] <= hero[0] + 24
                     and hero[2] - 16 <= p[1] <= hero[2] - 13),
                    key=lambda p:(abs(site.ground_y(*p) - site.ground_y(*high_bench)), site.slope(*p), p))
    add_road("canons_walk", "bellfounders_end", "canons_close", upper_end)
    # Rename the old upper market court; the new public square has four usable arms.
    nodes["upper_court"] = nodes["market"]
    for r in survey["roads"]:
        for key in ("from", "to"):
            if r[key] == "market":
                r[key] = "upper_court"
            if r[key] == "market_cross":
                r[key] = "market"
    nodes["market"] = nodes.pop("market_cross")
    survey["roads"].extend(switch["roads"])
    nodes.update(switch["road_nodes"])
    site_survey._survey_parcel_zones(site, dry, survey)
    return survey, switch


def design(site):
    survey, switch = survey_town(site)
    # Keep every generator and survey field in the handoff; the planner can be
    # rerun from the exported JSON without regenerating relief or resurveying.
    descriptors, cache = catalog()
    site._handoff.update(cluster_modules=descriptors, reserved_rects=switch["reserved_rects"],
                         switchback=switch, road_width=3)
    data = {**site.to_manifest_dict(), **survey}
    zoned = classify_parcel_zoning(data, style="medieval")
    plan = plan_cluster_layout(zoned, style="medieval", seed=SEED)
    return survey, zoned, plan, cache


def cells(rect, margin=0):
    a, b, c, d = rect
    return {(x, z) for x in range(a - margin, c + margin + 1) for z in range(b - margin, d + margin + 1)}


def moorings(host, site, survey, shed, protected):
    """Project a three-block timber wharf from the measured shore to the navigable berth."""
    px, _, pz = shed["street_target"]
    harbors = sorted(survey["harbor_sites"], key=lambda h:
                     abs(h["anchor"][0] - px) + abs(h["anchor"][2] - pz))
    for harbor in harbors:
        vx, vz = DIR[harbor["water_facing"]]
        for x, _, z in sorted(harbor["shore"], key=lambda p: abs(p[0] - px) + abs(p[2] - pz)):
            def at(j, k):
                return x + vx * j - vz * k, z + vz * j + vx * k
            tip = next((j for j in range(5, 12) if at(j, 0) in site.height_field
                        and site.water_depth(*at(j, 0)) >= 4), None)
            if tip is None:
                continue
            deck = {at(j, k) for j in range(tip + 1) for k in (-1, 0, 1)}
            if deck & protected or not deck <= site.height_field.keys():
                continue
            # Take a short, dry gangway back to a built street on the same bank.
            lane = next((j for j in range(0, -13, -1) if at(j, 0) in host.city_route_surfaces), None)
            if lane is None or any(at(j, 0) in protected for j in range(lane, 0)):
                continue
            level = site.water_y + 1
            for j in range(lane, tip + 1):
                for k in ((0,) if j < 0 else (-1, 0, 1)):
                    u, v = at(j, k)
                    y = host.city_route_surfaces.get((u, v), max(level, site.ground_y(u, v)))
                    if (u, v) not in host.city_route_surfaces:
                        host.set_block(u, y, v, DECK)
                    if j >= 0 and k and j in (0, tip // 2, tip):
                        bed = site.ground_y(u, v)
                        host.fill((u, bed - 1, v), (u, y + 1, v), "stripped_spruce_log[axis=y]")
                        if j == tip:
                            host.set_block(u, y + 2, v, "lantern[hanging=false]")
                    protected.add((u, v))
            # A skiff lies alongside the perpendicular outer arm of the wharf.
            hull = {at(tip + j, k) for j in range(2, 5) for k in range(-4, 5) if j == 3 or abs(k) < 4}
            if hull <= site.height_field.keys() and not hull & protected and all(site.is_water(*q) for q in hull):
                for j in (2, 3, 4):
                    for k in range(-4, 5):
                        u, v = at(tip + j, k)
                        if (u, v) in hull:
                            cap = "dark_oak_planks" if abs(k) >= 3 or j != 3 else "spruce_slab[type=bottom]"
                            host.set_block(u, site.water_y + 1, v, cap)
                u, v = at(tip + 3, 0)
                host.fill((u, level + 1, v), (u, level + 8, v), "stripped_spruce_log[axis=y]")
                for k in range(-3, 4):
                    for dy in range(4, 8):
                        if abs(k) == 3 and dy == 4:
                            continue
                        u, v = at(tip + 3 + int(dy in (5, 6)), k)
                        host.set_block(u, level + dy, v, "white_wool" if k % 3 else "red_wool")
                protected.update(hull)
            return {"harbor_id": harbor["id"], "anchor": [x, level, z], "water_facing": harbor["water_facing"],
                    "pier_length": tip + 1, "gangway_length": -lane, "seabed_depth": site.water_depth(*at(tip, 0)),
                    "moored_boat": hull <= protected}
    raise ValueError("No navigable quay connected to a street near the harbor lot.")


def outskirts(host, site, plan, protected):
    """Furrows bend around the mill, windbreaks occupy the wilder valley margins."""
    rng = random.Random(SEED)
    mill = next(p for p in plan["placements"] if p["zone"] == "outer_agrarian")
    a, b, c, d = mill["rect"]
    mx, mz = (a + c) // 2, (b + d) // 2
    crops = 0
    orchard = 0
    for (x, z), y in site.height_field.items():
        dx, dz = x - mx, z - mz
        if (x, z) in protected or site.is_water(x, z) or site.slope(x, z) > 0.65:
            continue
        if abs(dx) < 29 and abs(dz) < 20 and (dx / 30)**2 + (dz / 22)**2 < 1:
            if x % 10 == 0 or z % 9 == 0:
                continue
            if x % 10 == 1 and z % 9 < 8:
                host.set_block(x, y, z, "water[level=0]")
            else:
                host.set_block(x, y, z, "farmland[moisture=7]")
                crop = "carrots" if (x // 10 + z // 9) % 4 == 0 else "wheat"
                host.set_block(x, y + 1, z, f"{crop}[age={rng.choice((6, 7, 7))}]")
                crops += 1
            protected.add((x, z))
    # Group trees on quiet spurs. A full crown and two air blocks separate the
    # forest from every street, building and marked landmark sightline.
    occupied = set(protected)
    for line in plan["sightlines"]:
        occupied.update(tuple(p) for p in line["cells"])
    trees = 0
    for _ in range(750):
        x, z = rng.randrange(4, site.width - 4), rng.randrange(4, site.depth - 4)
        y = site.ground_y(x, z)
        if site.is_water(x, z) or site.slope(x, z) > 0.78:
            continue
        cluster = math.sin(x / 12 + math.cos(z / 15)) + math.cos(z / 13 - x / 21)
        if cluster < -0.1 or cells((x, z, x, z), 4) & occupied:
            continue
        near_mill = abs(x - mx) < 31 and abs(z - mz) < 24
        conifer = not near_mill and (y > site.water_y + 16 or rng.random() < 0.38)
        wood = "spruce" if conifer else "oak"
        h = rng.randrange(7, 12) if conifer else rng.randrange(4, 7)
        host.fill((x, y + 1, z), (x, y + h, z), f"{wood}_log[axis=y]")
        layers = [(i, max(0, math.ceil((h + 1 - i) * .33)) if i % 2 else max(1, (h - i) // 4))
                  for i in range(3, h + 2)] if conifer else [(h - 2, 2), (h - 1, 3), (h, 2), (h + 1, 2), (h + 2, 1)]
        for i, r in layers:
            for dx in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    if dx * dx + dz * dz > r * r + 1 or (dx, dz) == (0, 0) and i <= h:
                        continue
                    host.set_block(x + dx, y + i, z + dz, f"{wood}_leaves[distance=1,persistent=true,waterlogged=false]")
        occupied.update(cells((x, z, x, z), 2))
        orchard += int(near_mill)
        trees += 1
    return {"crop_blocks": crops, "trees": trees, "orchard_trees": orchard}


def world(point, placement):
    x, y, z = point
    for _ in range(placement["turns"]):
        x, z = -z, x
    a, b, c = placement["offset"]
    return a + x, b + y, c + z


def gallery_check(host, gallery_lot):
    # The declared air domain reaches the front face; both tiers are inspected
    # independently and only their intended arches are exterior apertures.
    result = []
    for floor in (0, 10):
        a, b = world((1, floor + 1, 4), gallery_lot), world((22, floor + 8, 7), gallery_lot)
        host.interior_domains = [(tuple(map(min, zip(a, b))), tuple(map(max, zip(a, b))))]
        front = [world((x, y, 7), gallery_lot) for x in range(1, 23) for y in range(floor + 1, floor + 9)]
        # Cap each opening on its own exterior plane (including its partly-open stair trim).
        result.append(validate_no_hollow_void_exposure(host, world((12, floor + 2, 4), gallery_lot),
                                                       exterior_portals=front))
    del host.interior_domains
    return result


def access_check(host, routes, plan, reports):
    """Walk final floor heights from the bridge, checking clear headroom above each run."""
    heights = dict(host.city_route_surfaces)
    for report in reports:
        for x, y, z in report["approach"]:
            heights[x, z] = y
    start = tuple(routes["bridges"][0]["route"][0][::2])
    seen = {start}
    pending = deque([start])
    while pending:
        x, z = pending.popleft()
        for dx, dz in DIR.values():
            cell = x + dx, z + dz
            if cell not in heights or cell in seen or abs(heights[cell] - heights[x, z]) > 1:
                continue
            u, v = cell
            y = heights[cell]
            if host.get_block(u, y, v) == "minecraft:air" or any(
                    host.get_block(u, y + dy, v) != "minecraft:air" for dy in range(1, 5)):
                continue
            seen.add(cell)
            pending.append(cell)
    return {
        "reachable_doorsteps": sum(tuple(report["approach"][0][::2]) in seen for report in reports),
        "total_doorsteps": len(reports), "reachable_route_columns": len(seen),
        "total_route_columns": len(heights),
    }


def skyline_checks(host, plan, module, summit):
    occupied = {world(local, summit) for local in module.blocks}
    peak = max(y for x, y, z in occupied)
    crown = sorted((p for p in occupied if p[1] >= peak - 8), key=lambda p:(-p[1], p[0], p[2]))
    def first_solid(eye, target):
        # Four samples per block along the longest component, traced centre to centre.
        n = 4 * max(abs(a - b) for a, b in zip(eye, target))
        last = tuple(eye)
        for k in range(1, n + 1):
            p = tuple(math.floor(a + .5 + (b - a) * k / n) for a, b in zip(eye, target))
            if p != last and p in host.blocks:
                return p
            last = p
        return None
    checks = []
    for vista in plan["sightlines"]:
        eye, target = vista["eye"], vista["target"]
        first = first_solid(eye, target)
        # A closer turret may conceal the pennant even when the castle is visible.
        hit = next((found for p in crown if (found := first_solid(eye, p)) in occupied), None)
        checks.append({"from": vista["from"], "eye": eye, "planned_target": target,
                       "first_solid_on_target_ray": first, "planned_peak_visible": first == tuple(target),
                       "summit_visible": hit is not None, "first_visible_landmark_block": hit})
    return checks


def build(out):
    site = terrain_forge.generate_natural_terrain(
        "river_promontory", width=152, depth=128, seed=SEED, vegetation=False,
    )
    survey, zoned, plan, cache = design(site)
    if plan["unplaced"] or set(p["zone"] for p in plan["placements"]) != set(ZONES):
        raise ValueError(f"Incomplete district allocation: {plan['unplaced']}")
    manifest = site_survey.save_site_package(site, survey, out)
    host = VoxelCanvas()
    host.paste(site.canvas)
    routes = build_city_routes(host, site, plan, seed=SEED)
    lots = plan["placements"]
    envelopes = set().union(*(cells(p["rect"]) for p in lots))
    door_aisles = {(x, z) for link in plan["links"] if link["source"] == "door"
                  for x, y, z in link["points"]}
    host.city_reserved_parcels = envelopes | door_aisles
    reports = []
    for i, p in enumerate(lots):
        module, _ = cache[p["builder"], p["kwargs"].get("variant", 0)]
        module = module.rotate_y(p["turns"])
        tx, ty, tz = p["street_target"]
        target = (tx, host.city_route_surfaces.get((tx, tz), ty), tz)
        try:
            report = fuse_building_to_terrain(host, module, p["offset"], door_local=p["local_door"],
                                              road_target=target, yard_blend_radius=4, seed=SEED + i)
        except ValueError as error:
            raise ValueError(f"{p['id']} at {p['door']} to {target}: {error}") from error
        reports.append(report)
    protected = envelopes | {(x, z) for r in reports for x, y, z in r["approach"]}
    harbor = next(p for p in lots if p["zone"] == "harbor_waterfront")
    quay = moorings(host, site, survey, harbor, protected)
    protected.update(host.city_route_surfaces)
    for rect in plan["reserved_rects"]:
        protected.update(cells(rect))
    landscape = outskirts(host, site, plan, protected)
    gallery_lot = next(p for p in lots if p["zone"] == "cliff_carved_facade")
    exposure = gallery_check(host, gallery_lot)
    access = access_check(host, routes, plan, reports)
    fit = validate_terrain_fit(host, site, reports)
    summit = next(p for p in lots if p["zone"] == "summit_landmark")
    sightlines = skyline_checks(host, plan, cache[summit["builder"], 0][0], summit)
    counts = Counter(p["zone"] for p in lots)
    metrics = {
        "name": "Asterford", "seed": SEED, "mc_version": "1.21.4", "archetype": site.archetype,
        "bounds": host.bounds(), "landform_dimensions": [site.width, site.depth],
        "live_blocks": len(host.blocks), "distinct_blockstates": len(set(host.blocks.values())),
        "natural_blocks_before_fusion": len(site.canvas.blocks), "hollow_landform": not site.backfill_solid,
        "water_y": site.water_y, "ground_range": [min(site.height_field.values()), max(site.height_field.values())],
        "zone_counts": dict(counts), "road_count": len(routes["roads"]), "bridge":
            [{"id": b["id"], "route": b["route"], "bearing_status": [p["status"] for p in b["bearings"]["piers"]]}
             for b in routes["bridges"]],
        "switchback": {"ports": routes["switchback"]["ports"], "route": routes["switchback"]["route"]},
        "dock": quay, "landscape": landscape, "access": access, "gallery_shell_checks": exposure,
        "terrain_fit": fit,
        "placements": [{**p, "door_facing_after_fusion": r["door_facing"], "approach": r["approach"],
                       "cut": r["cut_blocks"], "fill": r["fill_blocks"],
                       "replaced_terrain_blocks": r["replaced_terrain_blocks"], "support_columns": len(r["supports"]),
                       "retaining_blocks": len(r["retaining_wall"]), "yard_blend_blocks": len(r["yard_blend"])}
                      for p, r in zip(lots, reports)],
        "zoning": {p["id"]:p["zone_type"] for p in zoned["parcels"]},
        "plaza": plan["plaza"], "sightlines": sightlines,
    }
    if (not fit["ok"] or not all(c["ok"] for c in exposure)
            or access["reachable_doorsteps"] != len(reports)
            or not all(v["planned_peak_visible"] for v in sightlines if v["from"] in ("gate", "market"))):
        raise ValueError(f"Final-canvas audit failed: {access}, {fit['issues']}, {exposure}, {sightlines}")
    exports = export_canvas(host, out / "terrain_city_fusion_exam", format="both", mc_version="1.21.4")
    metrics["readback"] = {}
    for fmt, reader in (("schem", read_schem_with_version), ("litematic", read_litematic_with_version)):
        replica, version = reader(exports[fmt])
        if version != 4189 or replica.blocks != host.blocks:
            raise ValueError(f"{fmt} does not match the final 1.21.4 canvas")
        metrics["readback"][fmt] = {"data_version": version, "blocks": len(replica.blocks), "identical": True}
    (out / "fusion_report.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(manifest), "exports": list(map(str, exports.values())),
                      "blocks": len(host.blocks), "zone_counts": dict(counts), "access": access}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    build(parser.parse_args().out)
