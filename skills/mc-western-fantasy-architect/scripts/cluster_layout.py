"""Pack measured building envelopes along surveyed streets and reserve the approaches."""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Mapping
from functools import lru_cache
from random import Random

if __package__:
    from . import fantasy_kit
    from .parcel_zoning import classify_parcel_zoning
else:
    import fantasy_kit
    from parcel_zoning import classify_parcel_zoning


FACES = ("south", "west", "north", "east")
VECTORS = dict(zip(FACES, ((0, 1), (-1, 0), (0, -1), (1, 0))))
SUMMIT = "summit_landmark"
HARBOR = "harbor_waterfront"
CROSSING = "crossing_fortification"
PLAZA = "civic_market_plaza"
HOUSES = "contour_residential"
CLIFF = "cliff_carved_facade"
FARM = "outer_agrarian"


def _xz(point):
    return point[0], point[-1]


def _turn(x, z, turns):
    return ((x, z), (-z, x), (-x, -z), (z, -x))[turns]


def _cells(rect):
    x0, z0, x1, z1 = rect
    return ((x, z) for z in range(z0, z1 + 1) for x in range(x0, x1 + 1))


def _overlap(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _line(a, b):
    """Cardinal raster of a polyline segment, including both terminals."""
    x, z = a
    dx, dz = b[0] - x, b[1] - z
    nx, nz = abs(dx), abs(dz)
    ix = iz = 0
    yield x, z
    while ix < nx or iz < nz:
        if iz == nz or ix < nx and (2 * ix + 1) * nz <= (2 * iz + 1) * nx:
            x += 1 if dx > 0 else -1
            ix += 1
        else:
            z += 1 if dz > 0 else -1
            iz += 1
        yield x, z


def _nearby(targets):
    """Exact nearest public cell in squared Euclidean distance with stable ties."""
    rows = defaultdict(list)
    for x, z in targets:
        rows[z].append(x)
    for xs in rows.values():
        xs.sort()

    @lru_cache(maxsize=256)
    def rows_by_distance(z):
        return sorted(rows, key=lambda row: (abs(row - z), row))

    @lru_cache(maxsize=32768)
    def nearest(x, z):
        best = (float("inf"), 0, 0)
        for row in rows_by_distance(z):
            vertical = (row - z) ** 2
            if vertical > best[0]:
                break
            xs = rows[row]
            i = bisect_left(xs, x)
            for column in xs[max(0, i - 1):i + 1]:
                best = min(best, (vertical + (column - x) ** 2, column, row))
        return best[1:]
    return nearest


def _area_counter(width, depth, cells):
    """Integral image for constant-time wet-ground and through-street checks."""
    sums = [[0] * (width + 1) for _ in range(depth + 1)]
    for z in range(depth):
        count = 0
        for x in range(width):
            count += (x, z) in cells
            sums[z + 1][x + 1] = sums[z][x + 1] + count

    def count_in(rect):
        x0, z0, x1, z1 = rect
        return sums[z1 + 1][x1 + 1] - sums[z0][x1 + 1] - sums[z1 + 1][x0] + sums[z0][x0]
    return count_in


def _stock_module(zone, style, variant):
    """Measure the real kit including eaves, shop canopies, plinth and furnishings."""
    northern = style.casefold() in {"nordic", "viking"}
    house = "build_organic_townhouse"
    kwargs = {"width": 15, "depth": 13, "variant": "l_shape", "frontage": "home"}
    records = {
        SUMMIT: ("build_castle_keep", {"width": 19, "depth": 19, "storeys": 3}, (9, 1, 18), "south"),
        CROSSING: ("build_round_tower", {"radius": 4, "height": 10}, (0, 1, 4), "south"),
        HARBOR: ("build_harbor_lighthouse", {"radius": 5, "shaft_height": 12}, (0, 3, 7), "south"),
        PLAZA: (house, dict(kwargs, frontage="bakery"), (2, 1, 12), "south"),
        CLIFF: ("build_cliff_carved_colonnade_gallery",
                {"length": 17, "depth": 8, "height": 10, "tiers": 1}, (4, 1, 7), "south"),
        FARM: ("build_nordic_turf_house", {"width": 11, "length": 15, "smithy": False}, (5, 1, 0), "north"),
    }
    if zone == HOUSES and variant >= 2:
        width, depth = (7, 8) if variant == 2 else (5, 6)
        name, kwargs, door, face = ("build_frontage_cottage", {"width": width, "depth": depth,
                                    "variant": variant}, (0, 1, 0), "south")
    elif zone == HOUSES and northern:
        name, kwargs, door, face = records[FARM]
    elif zone == HOUSES:
        kwargs.update(variant=("l_shape", "t_shape")[variant % 2])
        name, door, face = house, ((2, 1, 12) if variant % 2 == 0 else (6, 1, 12)), "south"
    else:
        name, kwargs, door, face = records[zone]
    if style.casefold() == "elven" and zone in {SUMMIT, HARBOR, CLIFF}:
        kwargs = dict(kwargs, style="elven")
    canvas = getattr(fantasy_kit, name)(**kwargs)
    lo, hi = canvas.bounds()
    center = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
    peak = min((p for p in canvas.blocks if p[1] == hi[1]),
               key=lambda p: ((p[0] - center[0]) ** 2 + (p[2] - center[1]) ** 2, p))
    return {"builder": name, "kwargs": kwargs, "local_rect": [lo[0], lo[2], hi[0], hi[2]],
            "local_door": door, "local_facing": face, "height": hi[1] - door[1] + 1,
            "local_peak": peak}


def _orient(module, turns):
    x0, z0, x1, z1 = module["local_rect"]
    dx, dy, dz = module["local_door"]
    peak = module.get("local_peak", [(x0 + x1) // 2, dy - 1 + module["height"], (z0 + z1) // 2])
    corners = [_turn(x, z, turns) for x in (x0, x1) for z in (z0, z1)]
    xs, zs = zip(*corners)
    rx, rz = _turn(dx, dz, turns)
    px, pz = _turn(peak[0], peak[2], turns)
    face = FACES[(FACES.index(module.get("local_facing", "south")) + turns) % 4]
    return (min(xs), min(zs), max(xs), max(zs)), (rx, dy, rz), (px, peak[1], pz), face


def _append_links(links, points, source, identifier, crossing=None):
    if len(points) < 2:
        return
    def record(run, kind):
        link = {"id": f"link_{len(links) + 1}", "kind": kind, "source": source,
                "road_id" if source == "road" else "placement_id": identifier,
                "from": run[0], "to": run[-1], "points": run, "rise": run[-1][1] - run[0][1]}
        if crossing:
            link.update(crossing_id=crossing["id"], bridge_mode=crossing.get("bridge_mode"),
                        deck_y=crossing.get("deck_y"))
        links.append(link)
    if crossing:
        record(points, "bridge")
        return
    start = 0
    old = None
    for i in range(1, len(points)):
        kind = "stair" if points[i][1] != points[i - 1][1] else "path"
        if old is not None and kind != old:
            record(points[start:i], old)
            start = i - 1
        old = kind
    record(points[start:], old)


def _public_space(data):
    # terrain_routes also consumes the public terrain adapter, so import at call time.
    if __package__:
        from .terrain_routes import bridge_landing_grades, survey_street_paving
    else:
        from terrain_routes import bridge_landing_grades, survey_street_paving
    width, depth = data["width"], data["depth"]
    grid, water = data["height_grid"], data.get("water_y")
    inside = lambda x, z: 0 <= x < width and 0 <= z < depth
    road_width = data.get("road_width", 3)
    if type(road_width) is not int or road_width < 1 or road_width % 2 != 1:
        raise ValueError("road_width must be a positive odd number")
    radius = road_width // 2
    nodes = data.get("road_nodes", {})
    market = nodes.get("market")
    plaza_rect = data.get("plaza_rect")
    if plaza_rect is None and market:
        x, z = _xz(market)
        plaza_rect = [max(0, x - 3), max(0, z - 3), min(width - 1, x + 3), min(depth - 1, z + 3)]
    plaza_cells = set()
    if plaza_rect:
        plaza_cells = {(x, z) for x, z in _cells(plaza_rect) if inside(x, z)
                       and (water is None or grid[z][x] >= water)}
    plaza = {"rect": list(plaza_rect), "center": market} if plaza_rect else None
    roads = []
    crossings = {record["id"]: record for record in data.get("crossings", [])}
    links, public, roadbed = [], {}, set(plaza_cells)
    for index, road in enumerate(data.get("roads", ())):
        vertices = road.get("points", [])
        crossing = crossings.get(road.get("crossing_id"))
        path = []
        if len(vertices) == 1:
            x, feet, z = vertices[0]
            path.append([x, feet - 1, z])
        for start, finish in zip(vertices, vertices[1:]):
            for x, z in _line(_xz(start), _xz(finish)):
                if not inside(x, z) or path and _xz(path[-1]) == (x, z):
                    continue
                y = grid[z][x]
                if (x, z) == _xz(start):
                    y = start[1] - 1
                elif (x, z) == _xz(finish):
                    y = finish[1] - 1
                elif crossing:
                    y = crossing["deck_y"] - 1
                path.append([x, y, z])
                if crossing:
                    roadbed.update((x + dx, z + dz) for dx in range(-2, 3) for dz in range(-2, 3))
        road_id = road.get("id", f"road_{index + 1}")
        authored = vertices if crossing else [[x, y + 1, z] for x, y, z in path]
        roads.append({**road, "id": road_id, "points": authored, "crossing_id": road.get("crossing_id")})
        if crossing:
            _append_links(links, path, "road", road_id, crossing)
    used = [r["crossing_id"] for r in roads if r["crossing_id"]]
    ports = bridge_landing_grades(crossings, used)

    def ground(x, z):
        if not inside(x, z):
            raise KeyError((x, z))
        return grid[z][x]

    profiles, surfaces, _, _ = survey_street_paving(roads, ports, road_width, ground)
    roadbed.update(surfaces)
    public.update({cell: grid[cell[1]][cell[0]] for cell in plaza_cells})
    public.update(surfaces)
    for profile in profiles:
        _append_links(links, profile["points"], "road", profile["id"])
    if not public:
        for record in data.get("parcels", []):
            x, z = _xz(record["anchor"])
            dx, dz = VECTORS.get(record.get("front_facing"), (0, 1))
            if inside(x + dx, z + dz):
                public[x + dx, z + dz] = grid[z + dz][x + dx]
        roadbed.update(public)
    return roads, list(crossings.values()), links, public, roadbed, plaza


def _view_origins(data, plaza):
    eyes = {v["from"]: (v["eye"], v.get("corridor_width", 5)) for v in data.get("vistas", [])}
    for name in ("gate", "hero_approach", "market"):
        point = data.get("road_nodes", {}).get(name)
        if point and name not in eyes:
            x, y, z = point
            eyes[name] = ([x, y + 2, z], 5)
    if plaza and "market" not in eyes:
        a, b, c, d = plaza["rect"]
        x, z = (a + c) // 2, (b + d) // 2
        eyes["market"] = ([x, data["height_grid"][z][x] + 2, z], 5)
    return eyes


def _terrain_blocker(data, eye, target):
    steps = 2 * max(abs(eye[0]-target[0]), abs(eye[2]-target[2]))
    grid, water = data["height_grid"], data.get("water_y")
    for i in range(1, steps):
        f = i / steps
        x = round(eye[0] + f * (target[0]-eye[0]))
        z = round(eye[2] + f * (target[2]-eye[2]))
        grade = grid[z][x] if water is None else max(grid[z][x], water)
        if grade + 1 > eye[1] + f * (target[1]-eye[1]):
            return [x, grade, z]
    return None


def _vistas(data, plaza, summit):
    hero = data.get("hero_site") or {}
    if summit:
        target = summit["peak"]
    elif hero.get("anchor"):
        x, y, z = hero["anchor"]
        target = [x, y + 6, z]
    else:
        return [], set()
    eyes = _view_origins(data, plaza)
    corridors, reserved = [], set()
    for name, (eye, width) in eyes.items():
        if _xz(eye) == _xz(target):
            continue
        cells = set()
        for x, z in _line(_xz(eye), _xz(target)):
            for sx in range(x - width // 2, x + (width - 1) // 2 + 1):
                for sz in range(z - width // 2, z + (width - 1) // 2 + 1):
                    if 0 <= sx < data["width"] and 0 <= sz < data["depth"]:
                        cells.add((sx, sz))
        blocker = _terrain_blocker(data, eye, target)
        corridors.append({"from": name, "eye": list(eye), "target": list(target),
                          "visible": blocker is None, "first_obstruction": blocker,
                          "corridor_width": width, "cells": [list(p) for p in sorted(cells)]})
        reserved.update(cells)
    return corridors, reserved


def _seeds(zone, data):
    """Use named survey sites first, especially the crossing actually on the route."""
    records = [p for p in data["parcels"] if p.get("zone_type") == zone]
    nodes = data.get("road_nodes", {})
    preferred = {SUMMIT: "hero_site", PLAZA: "road_node", CROSSING: "crossing", HARBOR: "harbor_site"}
    if zone in preferred:
        primary = [p for p in records if p.get("source") == preferred[zone]]
        if primary:
            records = primary
    point = {"market": PLAZA, "harbor": HARBOR, "crossing_landing": CROSSING}
    focus = next((nodes[n] for n, role in point.items() if role == zone and n in nodes), None)
    if zone == SUMMIT and data.get("hero_site"):
        focus = data["hero_site"]["anchor"]
    if focus and records:
        records.sort(key=lambda p: sum((a - b) ** 2 for a, b in zip(_xz(p["anchor"]), _xz(focus))))
    if zone == CROSSING:
        active = {road.get("crossing_id") for road in data.get("roads", ())}
        sites = {p.get("source_id"): p for p in records}
        banks = []
        for row in data.get("crossings", ()):
            if row["id"] not in active or row["id"] not in sites:
                continue
            for key in ("bank_a", "bank_b"):
                banks.append({**sites[row["id"]], "anchor": row[key]})
        if banks:
            records = banks
    if zone == PLAZA and data.get("plaza_rect"):
        x0, z0, x1, z1 = data["plaza_rect"]
        x, z = (x0+x1)//2, (z0+z1)//2
        records.insert(0, {"id": "market", "anchor": [x, data["height_grid"][z][x], z]})
    return records


def _door_path(door, target, facing):
    """Travel outward along the entrance axis before turning onto the street."""
    x, z = door
    tx, tz = target
    elbow = (tx, z) if VECTORS[facing][0] else (x, tz)
    yield from _line(door, elbow)
    second = _line(elbow, target)
    next(second)
    yield from second


class _Lots:
    def __init__(self, data, public, roads, plaza, seed):
        self.data = data
        self.width, self.depth = data["width"], data["depth"]
        self.grid = data["height_grid"]
        self.public = public
        self.nearest = _nearby(public)
        self.wet = {(x, z) for z, row in enumerate(self.grid) for x, y in enumerate(row)
                    if data.get("water_y") is not None and y < data["water_y"]}
        self.wet_count = _area_counter(self.width, self.depth, self.wet)
        self.roadbed = roads
        self.no_build = _area_counter(self.width, self.depth, roads)
        self.reserved = [tuple(r) for r in data.get("reserved_rects", [])]
        self.paths = set()
        self.eyes = _view_origins(data, plaza)
        self.rng = Random(seed)
        self.placements = []

    def protect_views(self, cells):
        self.no_build = _area_counter(self.width, self.depth, self.roadbed | cells)

    def candidates(self, zone, sites, modules):
        """Try real façades along public frontages and centered on exceptional terrain."""
        anchors = [_xz(site["anchor"]) for site in sites]
        origins = sorted((x, z) for x, z in self.public if any(
            (x + dx, z + dz) not in self.public for dx, dz in VECTORS.values()))
        radius = self.data.get("road_width", 3) // 2
        for module in modules:
            for turns in range(4):
                rect, door, peak, face = _orient(module, turns)
                dx, dz = VECTORS[face]
                projection = max((x - door[0]) * dx + (z - door[2]) * dz
                                 for x in (rect[0], rect[2]) for z in (rect[1], rect[3]))
                translations = set()
                for x, z in origins:
                    # The first pass is flush to a plaza edge, the second to a street curb.
                    for extra in sorted({1, radius + 1, radius + 3}):
                        setback = projection + extra
                        translations.add((x - dx * setback - door[0], z - dz * setback - door[2]))
                if zone != HOUSES:
                    for ax, az in anchors:
                        for sx in range(-8, 9, 2):
                            for sz in range(-8, 9, 2):
                                translations.add((ax + sx - (rect[0] + rect[2]) // 2,
                                                  az + sz - (rect[1] + rect[3]) // 2))
                for ox, oz in sorted(translations):
                    bounds = rect[0] + ox, rect[1] + oz, rect[2] + ox, rect[3] + oz
                    x0, z0, x1, z1 = bounds
                    if x0 < 0 or z0 < 0 or x1 >= self.width or z1 >= self.depth:
                        continue
                    if self.no_build(bounds) or any(_overlap(bounds, r) for r in self.reserved):
                        continue
                    wet = self.wet_count(bounds)
                    if wet:
                        continue
                    if zone == HARBOR and self.wet and not self.wet_count((
                        max(0, x0-6), max(0, z0-6), min(self.width-1, x1+6), min(self.depth-1, z1+6)
                    )):
                        continue
                    x, z = ox + door[0], oz + door[2]
                    tx, tz = self.nearest(x, z)
                    forward = (tx-x)*dx + (tz-z)*dz
                    sideways = abs((tx-x)*dz - (tz-z)*dx)
                    if forward <= sideways or (x, z) in self.wet:
                        continue
                    cx, cz = (x0+x1)//2, (z0+z1)//2
                    # Keep specialized buildings within reach of the evidence that justified them.
                    index = min(range(len(anchors)), key=lambda i:
                                (anchors[i][0]-cx)**2 + (anchors[i][1]-cz)**2) if anchors else 0
                    dist = ((anchors[index][0]-cx)**2 + (anchors[index][1]-cz)**2)**.5 if anchors else 0
                    reach = max(x1-x0, z1-z0)//2 + (18 if zone == FARM else 12)
                    if zone != HOUSES and dist > reach:
                        continue
                    ys = [self.grid[j][i] for i in (x0, cx, x1) for j in (z0, cz, z1)]
                    relief = max(ys)-min(ys)
                    if zone != CLIFF and relief > (14 if zone == SUMMIT else 10):
                        continue
                    floor = self.grid[z][x]
                    path = list(_door_path((x, z), (tx, tz), face))
                    if any(p in self.wet for p in path):
                        continue
                    # The door, porch and first exterior landing must be level. A flat
                    # 1–2 block adjustment here seats a short approach on the street.
                    end_y = self.public[tx, tz]
                    if abs(end_y - floor) <= 2:
                        floor = end_y
                    available = max(0, len(path) - projection - 3)
                    if abs(end_y - floor) + max(0, (abs(end_y-floor)-1)//5) > available:
                        continue
                    backslope = 0
                    if zone == CLIFF:
                        bx, bz = (x0 if dx > 0 else x1 if dx < 0 else x), (z0 if dz > 0 else z1 if dz < 0 else z)
                        backslope = self.grid[bz][bx] - floor
                        if backslope < 1:
                            continue
                    if zone == HOUSES:
                        # Prefer substantial gables when both they and a narrow infill bay fit.
                        score = .14*dist + .6*relief + forward + .8*sideways - .09*min(x1-x0, z1-z0)
                    else:
                        score = 2*dist + .6*relief + .45*(forward + sideways) - .9*min(12, backslope)
                        if zone in (PLAZA, HARBOR) and index:
                            score += 35
                    obstructions = 0
                    if zone == SUMMIT:
                        target = (ox+peak[0], floor-door[1]+1+peak[1], oz+peak[2])
                        obstructions = sum(_terrain_blocker(self.data, eye, target) is not None
                                           for eye, _ in self.eyes.values())
                    rank = obstructions, score, self.rng.random()
                    yield rank, (module, turns, bounds, door, peak, face, ox, oz, path, floor,
                                 sites[index]["id"] if sites else None)

    def seat(self, zone, options, links, limit):
        count = 0
        for _, candidate in sorted(options, key=lambda item: item[0]):
            module, turns, rect, door, peak, face, ox, oz, path, floor, owner = candidate
            if (any(_overlap(rect, r) for r in self.reserved)
                    or any(rect[0] <= x <= rect[2] and rect[1] <= z <= rect[3] for x, z in self.paths)
                    or any(r[0] <= x <= r[2] and r[1] <= z <= r[3] for x, z in path for r in self.reserved)):
                continue
            oy = floor - door[1] + 1
            door_world = [ox + door[0], floor + 1, oz + door[2]]
            tx, tz = path[-1]
            end_y = self.public[tx, tz]
            target = [tx, end_y, tz]
            record = {"id": f"{zone}_{count + 1}", "zone_type": zone, "zone": zone,
                      "parcel_id": owner, "builder": module["builder"], "kwargs": dict(module.get("kwargs", {})),
                      "turns": turns, "offset": [ox, oy, oz], "local_door": list(door),
                      "door": door_world, "facing": face, "street_target": target, "rect": list(rect),
                      "height": module["height"], "roof_y": floor + module["height"],
                      "peak": [ox + peak[0], oy + peak[1], oz + peak[2]]}
            self.placements.append(record)
            # Endpoints and one-step treads are fixed. Follow the natural grade inside that envelope.
            supports, previous = [], floor
            for i, (x, z) in enumerate(path):
                left = len(path) - 1 - i
                lower = max(floor-i, end_y-left, previous-1)
                upper = min(floor+i, end_y+left, previous+1)
                y = max(lower, min(upper, self.grid[z][x]))
                supports.append([x, y, z])
                previous = y
            _append_links(links, supports, "door", record["id"])
            # A cut bank needs one retaining course around the wall. A deep fill
            # flares out another two blocks below the eaves, even on a tight street.
            x0, z0, x1, z1 = rect
            margin = 1
            if floor - min(self.grid[z][x] for x in (x0, x1) for z in (z0, z1)) >= 4:
                margin = 3
            self.reserved.append((x0-margin, z0-margin, x1+margin, z1+margin))
            self.paths.update(path)
            count += 1
            if count >= limit:
                break
        return count


def plan_cluster_layout(site_manifest, *, style="medieval", seed=0) -> dict:
    """Fit a dense, oriented building cluster to a schema-v1 terrain handoff.

    Place each module with `rotate_y(turns)`, followed by its XYZ `offset`.
    `door` is a lower doorway/portal cell. Street targets and link points are
    supporting blocks. Rectangles include all projections. For custom builders,
    supply `cluster_modules[zone]` with builder, kwargs, inclusive local_rect,
    lower local_door, local_facing, height above floor and optional local_peak.
    Reserve switchbacks or other works in `reserved_rects` before packing.
    """
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    data = classify_parcel_zoning(site_manifest, style=style)
    roads, crossings, links, public, roadbed, plaza = _public_space(data)
    lots = _Lots(data, public, roadbed, plaza, seed)
    overrides = data.get("cluster_modules", {})
    unplaced = []

    def place(zone):
        sites = _seeds(zone, data)
        if not public or not sites and zone != HOUSES:
            return
        if zone == HOUSES and not data.get("parcels"):
            return
        if zone in overrides:
            modules = overrides[zone]
            if isinstance(modules, Mapping):
                modules = [modules]
        else:
            modules = [_stock_module(zone, style, variant) for variant in range(4 if zone == HOUSES else 1)]
        limit = max(1, len(public)) if zone == HOUSES else 1
        if modules and not lots.seat(zone, lots.candidates(zone, sites, modules), links, limit):
            unplaced.append({"zone_type": zone, "parcel_ids": [p["id"] for p in sites],
                             "reason": "No rotated envelope and usable entrance fit the reserved site."})

    place(SUMMIT)
    sightlines, vista_cells = _vistas(data, plaza, next(iter(lots.placements), None))
    lots.protect_views(vista_cells)
    for zone in (HARBOR, CROSSING, PLAZA, CLIFF, FARM, HOUSES):
        place(zone)
    return {"style": style, "seed": seed, "placements": lots.placements, "links": links,
            "sightlines": sightlines, "plaza": plaza, "unplaced": unplaced, "roads": roads,
            "crossings": crossings, "switchback": data.get("switchback"),
            "road_width": data.get("road_width", 3),
            "public_surfaces": [[x, y, z] for (x, z), y in sorted(public.items())],
            "reserved_rects": data.get("reserved_rects", [])}
