"""Rank architectural uses for measured parcels in a Terrain DLC site package."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from collections.abc import Mapping
from math import fsum, isfinite
from os import PathLike
from pathlib import Path


_CARDINAL = {"north": (0, -1), "east": (1, 0), "south": (0, 1), "west": (-1, 0)}
_BUILDERS = {
    "summit_landmark": ("build_castle_keep", "build_bell_tower_belfry", "build_greek_acropolis_terrace"),
    "harbor_waterfront": ("build_natural_riverbank_quay", "build_harbor_lighthouse", "build_waterwheel_mill"),
    "crossing_fortification": ("build_drawbridge_barbican", "build_inhabited_fortified_bridge"),
    "civic_market_plaza": ("build_market_square", "build_great_hall", "build_plaza_fountain"),
    "contour_residential": ("build_slope_foundation_house", "build_organic_townhouse", "build_party_wall_rowblock"),
    "cliff_carved_facade": ("build_cliff_carved_colonnade_gallery", "build_retaining_wall_terrace",
                            "build_mountain_switchback_rampart"),
    "outer_agrarian": ("build_four_sail_rotor", "build_monastery_chapter_house", "build_whimsical_fantasy_cottage"),
}
_STYLE_BUILDERS = {
    "greek": {"summit_landmark": "build_greek_acropolis_terrace", "civic_market_plaza": "build_greek_stoa_colonnade",
              "contour_residential": "build_santorini_cliff_cluster", "outer_agrarian": "build_greek_peristyle_villa"},
    "nordic": {"summit_landmark": "build_nordic_stave_church", "harbor_waterfront": "build_viking_fjord_boathouse",
               "crossing_fortification": "build_nordic_palisade_gatehouse", "civic_market_plaza": "build_nordic_mead_hall",
               "contour_residential": "build_nordic_turf_house", "outer_agrarian": "build_nordic_turf_house"},
    "elven": {"summit_landmark": "build_world_tree_sanctuary", "crossing_fortification": "build_elven_bridge",
              "civic_market_plaza": "build_elven_gazebo", "contour_residential": "build_whimsical_fantasy_cottage"},
    "gothic": {"summit_landmark": "build_bell_tower_belfry", "crossing_fortification": "build_pinnacle_lake_bridge"},
}


def _builders(zone, style, evidence):
    choices = _BUILDERS[zone]
    first = choices[0]
    short_side, long_side = sorted((evidence["width"], evidence["depth"]))
    if zone == "contour_residential" and evidence["avg_slope"] <= .25:
        first = "build_party_wall_rowblock" if short_side >= 19 and long_side >= 22 else "build_organic_townhouse"
    if zone == "civic_market_plaza" and short_side < 25:
        first = "build_plaza_fountain"
    families = (("greek", ("greek", "hellenic", "cycladic", "santorini", "classical")),
                ("nordic", ("nordic", "viking", "norse", "fjord")), ("elven", ("elven", "elf")),
                ("gothic", ("gothic", "cathedral")))
    for family, words in families:
        if any(word in style.casefold() for word in words):
            first = _STYLE_BUILDERS[family].get(zone, first)
            break
    return list(dict.fromkeys((first, *choices)))


def _cell(point):
    return point[0], point[2]


def _cells(rect):
    x0, z0, x1, z1 = rect
    return ((x, z) for z in range(z0, z1 + 1) for x in range(x0, x1 + 1))


def _distance(rect, cell):
    x, z = cell
    return max(rect[0] - x, 0, x - rect[2]) + max(rect[1] - z, 0, z - rect[3])


def _near(distance, limit):
    return distance is not None and distance <= limit


def _facing(start, end):
    dx, dz = end[0] - start[0], end[1] - start[1]
    return max(_CARDINAL, key=lambda name: dx * _CARDINAL[name][0] + dz * _CARDINAL[name][1])


def _road_cells(roads):
    """Track actual incident headings, including intermediate cells of sparse straight legs."""
    incident = defaultdict(set)
    for road in roads:
        if road.get("crossing_id"):
            continue
        route = [_cell(p) for p in road["points"]]
        for cell in route:
            incident[cell]
        for (x, z), (tx, tz) in zip(route, route[1:]):
            if x != tx and z != tz:
                continue
            dx, dz = (tx > x) - (tx < x), (tz > z) - (tz < z)
            while (x, z) != (tx, tz):
                incident[x, z].add((dx, dz))
                x, z = x + dx, z + dz
                incident[x, z].add((-dx, -dz))
    return (set(incident), [cell for cell, headings in incident.items() if len(headings) >= 3],
            [cell for cell, headings in incident.items() if len(headings) == 1])


class _Geography:
    def __init__(self, manifest):
        self.width, self.depth = manifest["width"], manifest["depth"]
        self.heights, self.slopes = manifest["height_grid"], manifest["slope_grid"]
        self.water = manifest.get("water_y")
        if (type(self.width) is not int or type(self.depth) is not int or min(self.width, self.depth) < 1
                or (self.water is not None and type(self.water) is not int)):
            raise ValueError("Invalid terrain dimensions or water datum")
        for grid in (self.heights, self.slopes):
            if len(grid) != self.depth or any(len(row) != self.width for row in grid):
                raise ValueError("Terrain grids must contain depth rows of width entries")
        wet = []
        low, high = None, None
        for z, row in enumerate(self.heights):
            for x, y in enumerate(row):
                slope = self.slopes[z][x]
                if type(y) is not int or type(slope) not in (int, float) or not isfinite(slope) or slope < 0:
                    raise ValueError(f"Invalid ground elevation or slope at {(x, z)}")
                if self.water is not None and y < self.water:
                    wet.append((x, z))
                else:
                    low = y if low is None else min(y, low)
                    high = y if high is None else max(y, high)
        self.low, self.high = low, high
        self.nodes = {name: _cell(point) for name, point in manifest.get("road_nodes", {}).items()}
        roads, self.junctions, self.lane_ends = _road_cells(manifest.get("roads", ()))
        self.roads = self.distances(roads)
        self.road_walks = self.distances(roads, walkable=True)
        self.wet = self.distances(wet)
        self.hero = manifest.get("hero_site")
        self.crossings = [(item, _cell(item[key])) for item in manifest.get("crossings", ())
                          for key in ("bank_a", "bank_b")]
        self.harbors = []
        for item in manifest.get("harbor_sites", ()):
            berth = _cell(item["berth"])
            if self.water is not None and self.inside(berth):
                depth = self.water - self.ground(berth)
                if depth >= 4:
                    self.harbors.append((item, depth))
        self.center = self.nodes.get("market", _cell(self.hero["anchor"]) if self.hero
                                     else (self.width // 2, self.depth // 2))
        self.outer_radius = max(6, min(self.width, self.depth) // 5)
        self.hero_setback = max(8, min(26, min(self.width, self.depth) // 6))

    def inside(self, cell):
        return 0 <= cell[0] < self.width and 0 <= cell[1] < self.depth

    def ground(self, cell):
        return self.heights[cell[1]][cell[0]]

    def dry(self, cell):
        return self.inside(cell) and (self.water is None or self.ground(cell) >= self.water)

    def distances(self, cells, *, walkable=False):
        """Exact cardinal distances, optionally constrained to dry, one-block-grade steps."""
        if not cells:
            return None
        rows = [[-1] * self.width for _ in range(self.depth)]
        queue = deque()
        for x, z in cells:
            if not self.inside((x, z)):
                raise ValueError(f"Survey point {(x, z)} is outside the terrain")
            if not walkable or self.dry((x, z)):
                rows[z][x] = 0
                queue.append((x, z))
        while queue:
            x, z = queue.popleft()
            for dx, dz in _CARDINAL.values():
                nx, nz = x + dx, z + dz
                if not self.inside((nx, nz)) or rows[nz][nx] != -1:
                    continue
                if walkable and (not self.dry((nx, nz)) or abs(self.heights[z][x] - self.heights[nz][nx]) > 1):
                    continue
                rows[nz][nx] = rows[z][x] + 1
                queue.append((nx, nz))
        return rows

    def face(self, cell):
        """Measure signed relief across short dry sections along both axes."""
        x, z = cell
        best = (0, 0.0, "south", cell, cell)
        for name, (dx, dz) in _CARDINAL.items():
            base = (x - 2 * dx, z - 2 * dz)
            tip = (x + 2 * dx, z + 2 * dz)
            if not self.dry(base) or not self.dry(tip):
                continue
            section = [(x + i * dx, z + i * dz) for i in (-1, 0, 1)]
            if all(self.dry(p) for p in section):
                rise = self.ground(base) - self.ground(tip)
                slope = max(self.slopes[pz][px] for px, pz in [base, *section, tip])
                if (rise, slope) > best[:2]:
                    best = (rise, slope, name, tip, base)
        return best

    def dry_rect(self, cell, radius, max_relief=None):
        """Largest fully dry square around a feature, bounded by the measured grades."""
        x, z = cell
        for size in range(radius, -1, -1):
            rect = [x-size, z-size, x+size, z+size]
            if not self.inside(rect[:2]) or not self.inside(rect[2:]):
                continue
            heights = [self.ground(p) for p in _cells(rect)]
            if self.water is not None and min(heights) < self.water:
                continue
            if max_relief is None or max(heights) - min(heights) <= max_relief:
                return rect
        return None


def _evidence(geo, parcel):
    rect = parcel["rect"]
    if (len(rect) != 4 or any(type(v) is not int for v in rect) or rect[0] > rect[2] or rect[1] > rect[3]
            or not geo.inside(rect[:2]) or not geo.inside(rect[2:])):
        raise ValueError(f"Invalid terrain parcel rectangle: {rect!r}")
    cells = list(_cells(rect))
    cell = _cell(parcel["anchor"])
    if not geo.inside(cell) or _distance(rect, cell) or any(not geo.dry(p) for p in cells):
        raise ValueError(f"Parcel {parcel['id']!r} needs a dry rectangle containing its ground anchor")
    heights = [geo.ground(p) for p in cells]
    low, high = min(heights), max(heights)
    avg = fsum(geo.slopes[z][x] for x, z in cells) / len(cells)
    surface_y = geo.ground(cell)
    elevation = (surface_y - geo.low) / max(1, geo.high - geo.low)
    wet = min(geo.wet[z][x] for x, z in cells) if geo.wet else None
    road = min(geo.roads[z][x] for x, z in cells) if geo.roads else None
    road_walk = (min((geo.road_walks[z][x] for x, z in cells if geo.road_walks[z][x] >= 0), default=None)
                 if geo.road_walks else None)
    # A nearby bank beyond a wall or another channel cannot serve this parcel.
    walks = dict.fromkeys(cells, 0)
    queue = deque(cells)
    while queue:
        x, z = queue.popleft()
        if walks[x, z] == 8:
            continue
        for dx, dz in _CARDINAL.values():
            nxt = x + dx, z + dz
            if nxt not in walks and geo.dry(nxt) and abs(geo.ground(nxt) - geo.ground((x, z))) <= 1:
                walks[nxt] = walks[x, z] + 1
                queue.append(nxt)
    crossing = min((pair for pair in geo.crossings if _near(walks.get(pair[1]), 4)),
                   key=lambda pair: (walks[pair[1]], pair[0]["id"], pair[1]), default=None)
    harbor = None
    for item, depth in geo.harbors:
        shore = min((_cell(p) for p in item.get("shore") or [item["anchor"]] if _near(walks.get(_cell(p)), 4)),
                    key=lambda p: (walks[p], p), default=None)
        if shore is not None and (harbor is None or walks[shore] < harbor[0]):
            harbor = walks[shore], item, depth, shore
    # Look at the threshold, parcel corners and centre for a cuttable rock face.
    samples = {cell, (rect[0], rect[1]), (rect[0], rect[3]), (rect[2], rect[1]), (rect[2], rect[3]),
               ((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)}
    rise, steepness, facing, toe, face = max(geo.face(p) for p in samples)
    # A flat surveyed lot can also abut a rock cut located just outside its boundary.
    cliff_section = {"toe": [toe[0], geo.ground(toe), toe[1]], "face": [face[0], geo.ground(face), face[1]],
                     "rise": rise, "run": 4} if rise >= 4 and steepness > .65 else None
    for x, z in cells:
        for name, (dx, dz) in _CARDINAL.items():
            if _distance(rect, (x+dx, z+dz)) == 0:
                continue
            base_y = previous = geo.ground((x, z))
            for run in range(1, 5):
                p = (x + dx*run, z + dz*run)
                if not geo.dry(p) or geo.ground(p) < previous:
                    break
                previous = geo.ground(p)
                local_rise, grade = previous-base_y, geo.slopes[p[1]][p[0]]
                if local_rise >= 4 and grade > .65 and (local_rise, grade) >= (rise, steepness):
                    rise, steepness, facing = local_rise, grade, _facing(p, (x, z))
                    cliff_section = {"toe": [x, base_y, z], "face": [p[0], previous, p[1]],
                                     "rise": rise, "run": run}
    junction_walk = min((walks[p] for p in geo.junctions if p in walks), default=None)
    return {
        "area": len(cells), "width": rect[2]-rect[0]+1, "depth": rect[3]-rect[1]+1,
        "min_y": low, "max_y": high, "relief": high-low, "avg_slope": round(avg, 4),
        "ground_y": surface_y, "relative_elevation": round(elevation, 4),
        "slope_class": "flat" if avg <= .25 else "moderate" if avg <= .65 else "steep",
        "elevation_tier": "low" if geo.high - geo.low < 6 or elevation < 1/3 else "mid" if elevation < 2/3 else "high",
        "waterfront_edge": wet == 1, "water_distance": wet,
        "height_above_water": None if geo.water is None else surface_y - geo.water,
        "road_distance": road, "road_walk": road_walk,
        "junction_distance": min((_distance(rect, c) for c in geo.junctions), default=None),
        "market_walk": walks.get(geo.nodes.get("market")), "junction_walk": junction_walk,
        "market_distance": _distance(rect, geo.nodes["market"]) if "market" in geo.nodes else None,
        "center_distance": _distance(rect, geo.center),
        "hero_distance": _distance(rect, _cell(geo.hero["anchor"])) if geo.hero else None,
        "crossing_distance": walks[crossing[1]] if crossing else None,
        "bank_walk": walks[crossing[1]] if crossing else None, "shore_walk": harbor[0] if harbor else None,
        "crossing_id": crossing[0]["id"] if crossing else None,
        "crossing_span": crossing[0].get("span") if crossing else None,
        "bridge_mode": crossing[0].get("bridge_mode") if crossing else None,
        "bank": [crossing[1][0], geo.ground(crossing[1]), crossing[1][1]] if crossing else None,
        "harbor_distance": harbor[0] if harbor else None, "harbor_id": harbor[1]["id"] if harbor else None,
        "berth": list(harbor[1]["berth"]) if harbor else None,
        "shore": [harbor[3][0], geo.ground(harbor[3]), harbor[3][1]] if harbor else None,
        "berth_depth": harbor[2] if harbor else None, "face_rise": rise, "face_slope": round(steepness, 4),
        "face_facing": facing, "cliff_section": cliff_section,
    }


def _rank(geo, parcel, e, style):
    candidates = []
    source = parcel.get("source", "survey_parcel")

    def offer(zone, score, reason):
        if parcel.get("recommended_zone") == zone:
            score += 2
        choices = _builders(zone, style, e)
        candidates.append({"zone_type": zone, "score": round(score, 2), "builders": choices,
                           "reasons": [reason, f"{e['area']} dry cells, ground Y {e['min_y']}–{e['max_y']}, "
                                              f"mean grade {e['avg_slope']:.2f}"]})

    if (geo.hero and geo.hero.get("kind") == "defensible_high_ground"
            and _near(e["hero_distance"], 12) and e["elevation_tier"] == "high"):
        offer("summit_landmark", 95 - e["hero_distance"] + 8 * (source == "hero_site"),
              f"Defensible hero site {e['hero_distance']} blocks away on high ground at Y {e['ground_y']}")
    if _near(e["crossing_distance"], 4) and (e["slope_class"] != "steep" or source == "crossing"):
        offer("crossing_fortification", 94 - 2 * e["crossing_distance"] + 9 * (source == "crossing"),
              f"Surveyed {e['crossing_id']} bank {e['crossing_distance']} blocks from the parcel")
    if (_near(e["harbor_distance"], 4) and _near(e["water_distance"], 4)
            and e["height_above_water"] <= 3 and e["avg_slope"] <= .65):
        offer("harbor_waterfront", 92 - e["harbor_distance"] + 12 * (source == "harbor_site"),
              f"Low shore at {e['harbor_id']}, with {e['berth_depth']} blocks of water at the surveyed berth")
    civic_distance = min((d for d in (e["market_walk"], e["junction_walk"]) if d is not None),
                         default=None)
    if _near(civic_distance, 8) and e["avg_slope"] <= .4 and e["relief"] <= 2:
        offer("civic_market_plaza", 86 - civic_distance + min(5, e["area"] / 32) + 12 * (source == "road_node"),
              f"Level approach within {civic_distance} walkable dry steps of the market or a street junction")
    if e["face_rise"] >= 4 and e["face_slope"] > .65:
        offer("cliff_carved_facade", 74 + min(e["face_rise"], 12) + 12 * (source == "terrain_feature"),
              f"A dry section rises {e['face_rise']} blocks within four, facing {e['face_facing']}")
    boundary = min(parcel["rect"][0], parcel["rect"][1], geo.width - 1 - parcel["rect"][2],
                   geo.depth - 1 - parcel["rect"][3])
    if (e["center_distance"] >= geo.outer_radius and e["avg_slope"] <= .35 and e["relief"] <= 3
            and not _near(e["hero_distance"], geo.hero_setback)
            and (geo.roads is None or e["road_walk"] is not None)
            and not _near(e["water_distance"], 2) and (boundary <= min(geo.width, geo.depth) // 8
                                                       or not _near(e["road_distance"], 2))):
        offer("outer_agrarian", 77 + min(8, e["area"] / 16),
              f"Gentle outer ground {e['center_distance']} blocks from the civic centre")
    if e["avg_slope"] <= .65 and e["relief"] <= 4:
        reason = f"Dry {'terrace' if e['relief'] else 'lot'}"
        if e["road_distance"] is not None:
            reason += f" {e['road_distance']} blocks from the surveyed street"
        offer("contour_residential", 51 + 10 * _near(e["road_distance"], 3) + min(8, e["relief"] * 2), reason)
    return sorted(candidates, key=lambda c: (-c["score"], c["zone_type"]))


def _classify(geo, parcel, style):
    e = _evidence(geo, parcel)
    candidates = _rank(geo, parcel, e, style)
    first = candidates[0] if candidates else None
    return {
        **parcel, **{key: e[key] for key in ("area", "min_y", "max_y", "avg_slope", "slope_class",
                                             "elevation_tier", "waterfront_edge")},
        "anchor": [parcel["anchor"][0], e["ground_y"], parcel["anchor"][2]],
        "source": parcel.get("source", "survey_parcel"), "site_evidence": {**parcel.get("site_evidence", {}), **e},
        "zone_type": first["zone_type"] if first else None, "candidates": candidates,
        "recommended_builders": list(first["builders"]) if first else [],
    }


def _feature(geo, source, name, cell, rect, facing):
    x, z = cell
    return {"id": f"site_{source}_{name}", "source": source, "source_id": name, "rect": list(rect),
            "anchor": [x, geo.ground(cell), z], "front_facing": facing}


def _inland_rect(geo, cell, facing, *, quay=False):
    """Probe the bank landward of its quay or bridge bearing."""
    x, z = cell
    dx, dz = _CARDINAL[facing]
    for width, depth in ((11, 8), (9, 6), (7, 5), (5, 4), (3, 3), (1, 4), (1, 1)):
        # Tapered shorelines may have room to only one side of the bearing.
        for left in sorted(range(width), key=lambda offset: abs(offset - width//2)):
            corners = [(x - dx*j + dz*i, z - dz*j - dx*i)
                       for j in (0, depth-1) for i in (-left, width-1-left)]
            xs, zs = zip(*corners)
            rect = [min(xs), min(zs), max(xs), max(zs)]
            if not all(geo.dry(p) for p in _cells(rect)):
                continue
            if quay and any(geo.ground(p) > geo.water + 3 for p in _cells(rect)):
                continue
            if not quay or fsum(geo.slopes[z][x] for x, z in _cells(rect)) <= .65 * width * depth:
                return rect
    return None


def _civic_site(geo, node, name):
    """Search nearby level dry ground if the surveyed market node sits on a ramp."""
    x, z = node
    options = []
    for nz in range(max(0, z-5), min(geo.depth, z+6)):
        for nx in range(max(0, x-5), min(geo.width, x+6)):
            cell = nx, nz
            if not geo.dry(cell) or geo.slopes[nz][nx] > .4:
                continue
            rect = geo.dry_rect(cell, 5, 2)
            area = (rect[2] - rect[0] + 1) * (rect[3] - rect[1] + 1)
            distance = abs(x-nx) + abs(z-nz)
            score = min(25, area) - 2 * distance - 10 * geo.slopes[nz][nx]
            options.append((score, cell, rect))
    if options:
        _, cell, rect = max(options)
        return _feature(geo, "road_node", name, cell, rect, _facing(cell, node) if cell != node else "south")
    return None


def _survey_sites(geo, manifest):
    if geo.hero and geo.hero.get("kind") == "defensible_high_ground":
        cell = _cell(geo.hero["anchor"])
        if geo.dry(cell):
            approach = geo.nodes.get("hero_approach", geo.center)
            rect = geo.hero.get("core_rect") or geo.dry_rect(cell, 4, 3)
            yield "summit_landmark", _feature(geo, "hero_site", "hero", cell, rect, _facing(cell, approach))
    market = geo.nodes.get("market")
    centres = [(market, "market")] if market else []
    centres.extend((point, f"junction_{point[0]}_{point[1]}") for point in sorted(geo.junctions)
                   if not market or abs(point[0] - market[0]) + abs(point[1] - market[1]) > 12)
    for node, name in centres:
        civic = _civic_site(geo, node, name)
        if civic:
            yield "civic_market_plaza", civic
    for item in manifest.get("crossings", ()):
        banks = [_cell(item[key]) for key in ("bank_a", "bank_b")]
        # Prefer the bank connected to a road, then the side with better bearing area.
        options = []
        for cell, other in (banks, banks[::-1]):
            if geo.dry(cell):
                facing = _facing(cell, other)
                rect = _inland_rect(geo, cell, facing)
                road = geo.roads[cell[1]][cell[0]] if geo.roads else 0
                options.append((road, -((rect[2]-rect[0]+1) * (rect[3]-rect[1]+1)), cell, rect, facing))
        if options:
            _, _, cell, rect, facing = min(options)
            yield "crossing_fortification", _feature(geo, "crossing", item["id"], cell, rect, facing)
    for item, _ in geo.harbors:
        cell = _cell(item["anchor"])
        if geo.dry(cell):
            facing = item.get("water_facing") or _facing(cell, _cell(item["berth"]))
            rect = _inland_rect(geo, cell, facing, quay=True)
            if rect:
                yield "harbor_waterfront", _feature(geo, "harbor_site", item["id"], cell, rect, facing)


def _land_sites(geo, parcels):
    """Find open outer ground and cuttable dry cliff sections missed by street lots."""
    winners = {p["zone_type"] for p in parcels}
    wanted = {"outer_agrarian", "cliff_carved_facade", "contour_residential"} - winners
    if not wanted or geo.low is None or (not geo.nodes and not parcels):
        return
    best = {}
    stride = max(1, min(geo.width, geo.depth) // 64)
    for z in range(stride, geo.depth - stride, stride):
        for x in range(stride, geo.width - stride, stride):
            cell = (x, z)
            if not geo.dry(cell):
                continue
            slope = geo.slopes[z][x]
            road = geo.roads[z][x] if geo.roads else None
            water = geo.wet[z][x] if geo.wet else None
            distance = abs(x - geo.center[0]) + abs(z - geo.center[1])
            edge = min(x, z, geo.width-1-x, geo.depth-1-z)
            scores = {}
            if "cliff_carved_facade" in wanted and slope > .65:
                rise, peak_slope, facing, _, _ = geo.face(cell)
                if rise >= 4 and peak_slope > .65:
                    access = abs((road if road is not None else 12) - 12)
                    scores["cliff_carved_facade"] = 5*min(10, rise) + min(12, edge) - .4*access, facing
            farm_walk = geo.road_walks[z][x] if geo.road_walks else None
            if ("outer_agrarian" in wanted and slope <= .35 and distance >= geo.outer_radius + 5
                    and edge >= 4 and not _near(road, 6) and not _near(water, 6)
                    and (not geo.road_walks or 0 <= farm_walk <= 32)):
                access = abs((farm_walk if farm_walk is not None else 15) - 15)
                lane = min((abs(x-tx) + abs(z-tz) for tx, tz in geo.lane_ends), default=15)
                relative = (geo.ground(cell) - geo.low) / max(1, geo.high - geo.low)
                scores["outer_agrarian"] = min(12, edge) - .5*access - .2*lane - 8*slope - 12*relative, "south"
            if "contour_residential" in wanted and .08 <= slope <= .65 and _near(road, 8) and edge >= 3:
                scores["contour_residential"] = 12 - abs(road-4) - 10*abs(slope-.3), "south"
            for zone, (score, facing) in scores.items():
                if zone not in best or score > best[zone][0]:
                    radius, relief = {"cliff_carved_facade": (3, None), "outer_agrarian": (6, 3),
                                      "contour_residential": (3, 4)}[zone]
                    rect = geo.dry_rect(cell, radius, relief)
                    if zone == "outer_agrarian" and rect[2]-rect[0] < 6:
                        continue
                    parcel = _feature(geo, "terrain_feature", zone, cell, rect, facing)
                    # Check the complete parcel before selecting this grid sample.
                    evidence = _evidence(geo, parcel)
                    candidates = _rank(geo, parcel, evidence, "medieval")
                    if candidates and candidates[0]["zone_type"] == zone:
                        best[zone] = score, parcel
    for zone in sorted(best):
        yield best[zone][1]


def classify_parcel_zoning(site_manifest, *, style="medieval") -> dict:
    """Return a JSON-ready site handoff with ranked, terrain-supported architectural uses.

    Accept a combined Terrain DLC manifest mapping, path or loaded TerrainSite. Original
    street lots retain their IDs. Extra rows mark real surveyed features and dry terrain
    samples; they are alternative siting proposals and may overlap. Rectangles are
    inclusive and anchors are ground-block XYZ. Builder names are recommendations;
    the layout and placement stages must check the actual rotated module footprint.
    """
    if not isinstance(style, str) or not style.strip():
        raise ValueError("style must be a nonempty string")
    if isinstance(site_manifest, (str, PathLike)):
        manifest = json.loads(Path(site_manifest).read_text(encoding="utf-8"))
    elif hasattr(site_manifest, "to_manifest_dict"):
        manifest = site_manifest.to_manifest_dict()
    else:
        manifest = site_manifest
    if (not isinstance(manifest, Mapping) or type(manifest.get("schema_version", 1)) is not int
            or manifest.get("schema_version", 1) != 1):
        raise ValueError("Expected a Terrain DLC schema_version 1 site manifest")
    try:
        geo = _Geography(manifest)
    except KeyError as error:
        raise ValueError(f"Missing terrain field {error.args[0]!r}") from error
    parcels = [_classify(geo, parcel, style) for parcel in manifest.get("parcels", ())
               if manifest.get("zoning_schema_version") != 1 or parcel.get("source") == "survey_parcel"]
    ids = {parcel["id"] for parcel in parcels}
    if len(ids) != len(parcels):
        raise ValueError("Survey parcel IDs must be unique")

    def append(parcel):
        base = parcel["id"]
        suffix = 2
        while parcel["id"] in ids:
            parcel["id"] = f"{base}_{suffix}"
            suffix += 1
        ids.add(parcel["id"])
        parcels.append(parcel)

    for intended, feature in _survey_sites(geo, manifest):
        row = _classify(geo, feature, style)
        if row["zone_type"] == intended:
            append(row)
    for feature in _land_sites(geo, parcels):
        append(_classify(geo, feature, style))
    return {**manifest, "zoning_schema_version": 1, "style": style, "parcels": parcels}
