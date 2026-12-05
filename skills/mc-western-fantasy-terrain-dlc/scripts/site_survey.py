"""Survey TerrainSite grids and publish a JSON handoff for architecture tools."""

from __future__ import annotations

from collections import deque
from heapq import heappop, heappush
from math import fsum
from pathlib import Path
from random import Random
from shutil import copyfile
from tempfile import TemporaryDirectory

if __package__:
    from .exporter import export_canvas
    from .terrain_forge import CARDINAL, Cell, TerrainSite, _stage_manifest
else:
    from exporter import export_canvas
    from terrain_forge import CARDINAL, Cell, TerrainSite, _stage_manifest


_SURVEY_FIELDS = (
    "style", "survey_seed", "slope_counts", "slope_class_grid", "buildable_grid", "hero_site", "vistas",
    "crossings", "waterfront_bastion_lines", "harbor_sites", "road_nodes", "roads", "parcels",
)


def slope_class(slope: float) -> str:
    if slope <= 0.25:
        return "flat"
    if slope <= 0.65:
        return "moderate"
    return "steep"


def _point(site: TerrainSite, cell: Cell) -> list[int]:
    x, z = cell
    return [x, site.ground_y(x, z), z]


def _cell(point: list[int]) -> Cell:
    return point[0], point[2]


def _distance(a: Cell, b: Cell) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _offset(cell: Cell, direction: Cell, steps: int = 1) -> Cell:
    return cell[0] + direction[0] * steps, cell[1] + direction[1] * steps


def _neighbors(cell: Cell):
    for direction in CARDINAL:
        yield _offset(cell, direction)


def _edge(site: TerrainSite, cell: Cell) -> int:
    x, z = cell
    return min(x, z, site.width - 1 - x, site.depth - 1 - z)


def _crossings(site: TerrainSite, dry: set[Cell]) -> list[dict]:
    gorge = site.archetype == "mountain_gorge"

    def rim(bank: Cell, outward: Cell) -> Cell | None:
        for step in range(25):
            cell = _offset(bank, outward, step)
            backing = _offset(cell, outward)
            if cell not in dry or backing not in dry:
                return None
            if (site.slope(*cell) <= 0.65 and site.ground_y(*cell) >= site.ground_y(*bank) + 5
                    and abs(site.ground_y(*cell) - site.ground_y(*backing)) <= 1):
                return cell
        return None

    candidates = []
    for a in sorted(dry):
        for direction in ((1, 0), (0, 1)):
            wet = _offset(a, direction)
            if wet not in site.height_field or wet in dry:
                continue
            b = wet
            max_depth = 0
            while b in site.height_field and b not in dry:
                max_depth = max(max_depth, site.water_depth(*b))
                b = _offset(b, direction)
            wet_span = _distance(a, b) - 1
            if b not in dry or not 2 <= wet_span <= 64:
                continue
            bank_a, bank_b = a, b
            if gorge:
                bank_a = rim(a, (-direction[0], -direction[1]))
                bank_b = rim(b, direction)
                if bank_a is None or bank_b is None:
                    continue
            span = _distance(bank_a, bank_b)
            if span > 64:
                continue
            back_a, back_b = _offset(bank_a, direction, -1), _offset(bank_b, direction)
            if back_a not in dry or back_b not in dry:
                continue
            grade = max(abs(site.ground_y(*bank_a) - site.ground_y(*back_a)),
                        abs(site.ground_y(*bank_b) - site.ground_y(*back_b)))
            bank_slope = max(site.slope(*bank_a), site.slope(*bank_b))
            ya, yb = site.ground_y(*bank_a), site.ground_y(*bank_b)
            if grade > 1 or bank_slope > 0.65 or abs(ya - yb) > 4:
                continue
            deck_y = max(ya + 1, yb + 1, site.water_y + 2)
            if deck_y - min(ya, yb) - 1 > 4 or any(
                site.ground_y(*_offset(bank_a, direction, step)) >= deck_y
                for step in range(1, span)
            ):
                continue
            candidates.append((span, grade, bank_slope, bank_a, bank_b, max_depth, wet_span, deck_y))

    result = []
    for span, _, _, a, b, max_depth, wet_span, deck_y in sorted(candidates):
        if any(_distance(a, _cell(crossing["bank_a"])) < 12
               or _distance(b, _cell(crossing["bank_b"])) < 12 for crossing in result):
            continue
        mode = "grounded_piers" if max_depth <= 12 else (
            "pontoon" if span >= 26 and span == wet_span + 1 and deck_y == site.water_y + 2
            else "clear_span"
        )
        result.append({
            "id": f"crossing_{len(result) + 1}", "span": span, "wet_width": wet_span,
            "max_depth": max_depth, "deck_y": deck_y,
            "bank_a": _point(site, a), "bank_b": _point(site, b),
            "bridge_mode": mode,
        })
        if len(result) == 6:
            break
    return result


def _navigable_water(site: TerrainSite, water: set[Cell]) -> set[Cell]:
    channel = {cell for cell in water if site.water_depth(*cell) >= 4}
    navigable = {cell for cell in channel if _edge(site, cell) == 0}
    queue = deque(navigable)
    while queue:
        for neighbor in _neighbors(queue.popleft()):
            if neighbor in channel and neighbor not in navigable:
                navigable.add(neighbor)
                queue.append(neighbor)
    return navigable


def _waterfront(site: TerrainSite, dry: set[Cell], water: set[Cell]) -> tuple[list[dict], list[dict]]:
    navigable = _navigable_water(site, water)
    shelves = {}
    harbor_runs = {}
    if site.water_y is None:
        return [], []
    for shore in sorted(dry):
        for direction in CARDINAL:
            if _offset(shore, direction) not in water:
                continue
            axis = 1 if direction[0] else 0
            along, across = shore[axis], shore[1 - axis]
            water_cells = []
            for step in range(1, 15):
                cell = _offset(shore, direction, step)
                if cell not in water:
                    break
                water_cells.append(cell)
            shelf = next((cell for cell in reversed(water_cells[:3])
                          if 1 <= site.water_depth(*cell) <= 12), None)
            if shelf is not None:
                shelves.setdefault(direction, {}).setdefault(along, []).append((across, shore, shelf))
            tangent = (-direction[1], direction[0])
            berth = next((cell for cell in water_cells if cell in navigable
                          and all(_offset(cell, tangent, i) in navigable for i in (-1, 1))), None)
            if berth is not None and site.slope(*shore) <= 0.5 and site.ground_y(*shore) <= site.water_y + 3:
                harbor_runs.setdefault(direction, {}).setdefault(along, []).append((across, shore, berth))

    def trace(samples: dict, minimum: int):
        # Keep separate runs when a transect intersects several distinct shores.
        for direction, transects in samples.items():
            active = []
            axis = 1 if direction[0] else 0
            for along, points in sorted(transects.items()):
                extended = []
                for sample in sorted(points):
                    options = [(index, run) for index, run in enumerate(active)
                               if run[-1][1][axis] == along - 1
                               and abs(run[-1][0] - sample[0]) <= 1
                               and abs(run[-1][2][1 - axis] - sample[2][1 - axis]) <= 1]
                    if options:
                        index, run = min(options, key=lambda item: abs(item[1][-1][0] - sample[0]))
                        active.pop(index)
                        run.append(sample)
                    else:
                        run = [sample]
                    extended.append(run)
                yield from ((direction, run) for run in active if len(run) >= minimum)
                active = extended
            yield from ((direction, run) for run in active if len(run) >= minimum)

    facings = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
    waterfront = []
    if site.archetype in {"coastal_headland", "mountain_gorge", "marsh_delta"}:
        for direction, run in sorted(trace(shelves, 10), key=lambda item: -len(item[1])):
            mid = run[len(run) // 2][1]
            if any(_distance(mid, _cell(line["piers"][len(line["piers"]) // 2]["land_anchor"])) < 18
                   for line in waterfront):
                continue
            piers = []
            for index in sorted({*range(0, len(run), 3), len(run) - 1}):
                _, land, cell = run[index]
                x, z = cell
                seabed = site.ground_y(x, z)
                piers.append({"anchor": [x, site.water_y, z], "land_anchor": _point(site, land),
                              "seabed_y": seabed, "footing_y": seabed - 2,
                              "water_depth": site.water_depth(x, z)})
            waterfront.append({
                "id": f"bastion_{len(waterfront) + 1}", "shore_facing": facings[direction],
                "deck_y": max(site.water_y + 2, max(pier["land_anchor"][1] for pier in piers) + 1),
                "piers": piers, "shelf_trace": [_point(site, cell) for _, _, cell in run],
            })
            if len(waterfront) == 6:
                break

    harbors = []
    for direction, run in sorted(trace(harbor_runs, 4), key=lambda item: -len(item[1])):
        _, shore, berth = run[len(run) // 2]
        if any(_distance(shore, _cell(harbor["anchor"])) < 12 for harbor in harbors):
            continue
        harbors.append({
            "id": f"harbor_{len(harbors) + 1}", "anchor": _point(site, shore),
            "water_facing": facings[direction], "shore": [_point(site, cell) for _, cell, _ in run],
            "berth": [berth[0], site.water_y, berth[1]], "berth_depth": site.water_depth(*berth),
        })
        if len(harbors) == 6:
            break
    return waterfront, harbors


def _hero(site: TerrainSite, dry: set[Cell], buildable: set[Cell],
          tie: dict[Cell, float], style: str) -> tuple[Cell, str, float]:
    lowest = min(site.ground_y(*cell) for cell in dry)
    highest = max(site.ground_y(*cell) for cell in dry)
    origin = (site.width // 2, site.depth // 2)
    flat_core = highest - lowest <= 6 or style.casefold() in ("modern", "civic", "urban")
    coast_distance = {}
    if site.archetype in {"coastal_headland", "mountain_gorge"}:
        shore = [cell for cell in dry if any(neighbor in site.height_field and neighbor not in dry
                                             for neighbor in _neighbors(cell))]
        coast_distance = dict.fromkeys(shore, 0)
        for cell in shore:
            for neighbor in _neighbors(cell):
                if neighbor in dry and neighbor not in coast_distance:
                    coast_distance[neighbor] = coast_distance[cell] + 1
                    shore.append(neighbor)

    def score(cell: Cell) -> float:
        height = site.ground_y(*cell)
        probes = [_offset(cell, direction, step) for direction in CARDINAL for step in (2, 5, 9)]
        platform = sum(probe in dry and abs(site.ground_y(*probe) - height) <= 2 for probe in probes)
        exposure = sum(probe in site.height_field and height - site.ground_y(*probe) >= 5
                       for probe in probes)
        elevation = (height - lowest) / max(1, highest - lowest)
        edge = min(1, _edge(site, cell) / 6)
        core = sum((cell[0] + dx, cell[1] + dz) in buildable
                   for dx in range(-2, 3) for dz in range(-2, 3))
        if flat_core:
            return platform + 3 * edge - 0.08 * _distance(cell, origin) - 5 * site.slope(*cell) + core * 0.25
        rim_bonus = 0
        if cell in coast_distance:
            # Favor a platform above the shore with room behind its cliff edge.
            setback = min(20, min(site.width, site.depth) / 7)
            rim_bonus = max(0, 6 - 0.4 * abs(coast_distance[cell] - setback)) * elevation
        return (17 * elevation + 0.58 * platform + 0.45 * exposure + 3 * edge
                + rim_bonus - 6 * site.slope(*cell) + core * 0.25)

    cell = max(buildable, key=lambda candidate: (score(candidate), tie[candidate]))
    kind = "flat_core" if flat_core else "defensible_high_ground"
    return cell, kind, score(cell)


def _road_neighbors(site: TerrainSite, dry: set[Cell], cell: Cell):
    for neighbor in _neighbors(cell):
        if neighbor in dry:
            rise = abs(site.ground_y(*cell) - site.ground_y(*neighbor))
            if rise <= 1:
                yield neighbor, rise


def _reachable(site: TerrainSite, dry: set[Cell], start: Cell) -> set[Cell]:
    seen = {start}
    queue = deque([start])
    while queue:
        for neighbor, _ in _road_neighbors(site, dry, queue.popleft()):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def _road_path(site: TerrainSite, dry: set[Cell], start: Cell, end: Cell) -> list[Cell]:
    queue = [(_distance(start, end), 0.0, start)]
    cost = {start: 0.0}
    previous = {}
    while queue:
        _, current_cost, cell = heappop(queue)
        if current_cost != cost[cell]:
            continue
        if cell == end:
            path = [end]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return path[::-1]
        for neighbor, rise in _road_neighbors(site, dry, cell):
            slope = max(site.slope(*cell), site.slope(*neighbor))
            next_cost = current_cost + 1 + 3 * rise ** 2 + 4 * slope ** 2
            if slope > 0.65:
                next_cost += 12
            if next_cost < cost.get(neighbor, float("inf")):
                cost[neighbor] = next_cost
                previous[neighbor] = cell
                heappush(queue, (next_cost + _distance(neighbor, end), next_cost, neighbor))
    raise ValueError(f"No dry road from {start} to {end}")


def _roads(site: TerrainSite, dry: set[Cell], hero: Cell, crossings: list[dict],
           harbors: list[dict], tie: dict[Cell, float]) -> tuple[dict, list[dict]]:
    district = _reachable(site, dry, hero)
    waypoints = {}
    entry_district = district
    used_crossing = None
    for crossing in crossings:
        a, b = _cell(crossing["bank_a"]), _cell(crossing["bank_b"])
        if (a in district) != (b in district):
            entry, exit_bank = (b, a) if a in district else (a, b)
            used_crossing = crossing["id"]
            entry_district = _reachable(site, dry, entry)
            waypoints["crossing_approach"], waypoints["crossing_landing"] = entry, exit_bank
            break
    harbor = next((_cell(harbor["anchor"]) for harbor in harbors
                   if _cell(harbor["anchor"]) in district), None)
    if harbor is not None:
        waypoints["harbor"] = harbor
    elif used_crossing is None:
        for crossing in crossings:
            a, b = _cell(crossing["bank_a"]), _cell(crossing["bank_b"])
            if a in district and b in district:
                entry, exit_bank = sorted((a, b), key=lambda bank: -_distance(bank, hero))
                waypoints["crossing_approach"], waypoints["crossing_landing"] = entry, exit_bank
                used_crossing = crossing["id"]
                break
    arrival = next(iter(waypoints.values()), hero)
    boundary = min(_edge(site, cell) for cell in entry_district)
    gate = min((cell for cell in entry_district if _edge(site, cell) <= boundary + 1),
               key=lambda cell: (12 * site.slope(*cell)
                                 + abs(_distance(cell, arrival) - min(site.width, site.depth) * 0.22),
                                 tie[cell]))
    source = next(reversed(waypoints.values()), gate)
    midpoint = ((source[0] + hero[0]) // 2, (source[1] + hero[1]) // 2)
    buildable = {cell for cell in district if site.slope(*cell) <= 0.65}

    def market_rank(cell: Cell):
        room = sum(_offset(cell, direction, step) in buildable
                   for direction in CARDINAL for step in (1, 2, 3))
        return (0.36 * _distance(cell, midpoint) + 6 * site.slope(*cell) - 0.6 * room,
                tie[cell])

    reserved = {hero, gate, *waypoints.values()}
    market = min(buildable - reserved or district - reserved or district, key=market_rank)
    local_dry = {cell for cell in district if _distance(cell, hero) <= 7}
    approach = min((cell for cell in _reachable(site, local_dry, hero) if _distance(cell, hero) >= 2
                    and cell not in reserved and cell != market),
                   key=lambda cell: (_distance(cell, market) + 7 * site.slope(*cell), tie[cell]),
                   default=hero)
    waypoints = {"gate": gate, **waypoints, "market": market, "hero_approach": approach}
    roads = []
    names = list(waypoints)
    for start, end in zip(names, names[1:]):
        a, b = waypoints[start], waypoints[end]
        if a == b:
            continue
        crossing_id = used_crossing if start == "crossing_approach" else None
        cells = [a, b] if crossing_id else _road_path(site, dry, a, b)
        points = [[x, site.ground_y(x, z) + 1, z] for x, z in cells]
        roads.append({"id": f"road_{len(roads) + 1}", "from": start, "to": end, "points": points,
                      "crossing_id": crossing_id})
    return waypoints, roads


def _vistas(site: TerrainSite, waypoints: dict, hero: Cell) -> list[dict]:
    target = _point(site, hero)
    target[1] += 6
    vistas = []
    for name in ("gate", "hero_approach"):
        origin = _point(site, waypoints[name])
        if _cell(origin) == hero:
            continue
        origin[1] += 2
        steps = max(abs(target[0] - origin[0]), abs(target[2] - origin[2])) * 2
        blocker = None
        for step in range(1, steps):
            t = step / steps
            x, z = (round(origin[i] + t * (target[i] - origin[i])) for i in (0, 2))
            ray_y = origin[1] + t * (target[1] - origin[1])
            ground = site.water_y if site.is_water(x, z) else site.ground_y(x, z)
            if ground + 1 > ray_y:
                blocker = _point(site, (x, z))
                break
        vistas.append({"from": name, "eye": origin, "target": target.copy(), "corridor_width": 5,
                       "visible": blocker is None, "first_obstruction": blocker})
    return vistas


def _parcels(site: TerrainSite, dry: set[Cell], roads: list[dict],
             waypoints: dict, hero: Cell, core: list[int]) -> list[dict]:
    road_cells = {_cell(point) for road in roads for point in road["points"]}
    reserved = road_cells | {(x, z) for x in range(core[0], core[2] + 1)
                            for z in range(core[1], core[3] + 1)}
    parcels = []
    facings = {(1, 0): "west", (-1, 0): "east", (0, 1): "north", (0, -1): "south"}
    market = waypoints["market"]
    for road in roads:
        if road["crossing_id"]:
            continue
        path = [_cell(point) for point in road["points"]]
        for index, cell in enumerate(path):
            neighbor = path[min(index + 1, len(path) - 1)] if index == 0 else path[index - 1]
            tangent = neighbor[0] - cell[0], neighbor[1] - cell[1]
            if tangent == (0, 0):
                continue
            for side in (-1, 1):
                if len(parcels) >= 24:
                    return parcels
                across = -side * tangent[1], side * tangent[0]
                for half_front, depth in ((3, 6), (2, 5), (1, 4)):
                    cells = [_offset(_offset(cell, tangent, i), across, j)
                             for i in range(-half_front, half_front + 1) for j in range(1, depth + 1)]
                    if any(c not in dry or c in reserved or site.slope(*c) > 0.65 for c in cells):
                        continue
                    heights = [site.ground_y(*c) for c in cells]
                    low, high = min(heights), max(heights)
                    if high - low > 4:
                        continue
                    avg = fsum(site.slope(*c) for c in cells) / len(cells)
                    anchor = _offset(cell, across)
                    if abs(site.ground_y(*anchor) - site.ground_y(*cell)) > 1:
                        continue
                    if high - low <= 1 and avg <= 0.25:
                        if depth >= 5 and _distance(cell, market) <= 8:
                            kind = "plaza"
                        elif depth >= 6 and _distance(cell, hero) <= 20:
                            kind = "landmark"
                        else:
                            kind = "flat_townhouse"
                    else:
                        kind = "terraced_row" if high - low >= 3 else "slope_house"
                    xs, zs = zip(*cells)
                    parcels.append({
                        "id": f"parcel_{len(parcels) + 1}", "rect": [min(xs), min(zs), max(xs), max(zs)],
                        "anchor": _point(site, anchor), "front_facing": facings[across],
                        "min_y": low, "max_y": high, "avg_slope": round(avg, 4), "recommended_kind": kind,
                    })
                    reserved.update(cells)
                    break
    return parcels


def _rect_distance(rect: list[int], cell: Cell) -> int:
    x0, z0, x1, z1 = rect
    x, z = cell
    return max(x0 - x, 0, x - x1) + max(z0 - z, 0, z - z1)


def _parcel_access(site: TerrainSite, dry: set[Cell], lot: set[Cell]) -> dict[Cell, int]:
    """Walk at most eight dry, one-block-grade steps from the footprint."""
    distance = dict.fromkeys(lot, 0)
    queue = deque(lot)
    while queue:
        cell = queue.popleft()
        if distance[cell] == 8:
            continue
        for neighbor, _ in _road_neighbors(site, dry, cell):
            if neighbor not in distance:
                distance[neighbor] = distance[cell] + 1
                queue.append(neighbor)
    return distance


def _cliff_section(site: TerrainSite, dry: set[Cell], lot: set[Cell]) -> dict | None:
    """Find a rising dry section from a parcel edge into an adjacent steep face."""
    sections = []
    for toe in lot:
        for direction in CARDINAL:
            if _offset(toe, direction) in lot:
                continue
            previous = site.ground_y(*toe)
            for run in range(1, 5):
                face = _offset(toe, direction, run)
                if face not in dry or site.ground_y(*face) < previous:
                    break
                previous = site.ground_y(*face)
                rise = previous - site.ground_y(*toe)
                if rise >= 4 and site.slope(*face) > 0.65:
                    sections.append((-rise, run, toe, face))
    if not sections:
        return None
    neg_rise, run, toe, face = min(sections)
    return {"toe": _point(site, toe), "face": _point(site, face), "rise": -neg_rise, "run": run}


def _survey_parcel_zones(site: TerrainSite, dry: set[Cell], plan: dict) -> None:
    """Enrich street lots in place, preserving the legacy footprints and entrances."""
    if not plan["parcels"]:
        return
    dry_low = min(site.ground_y(*cell) for cell in dry)
    dry_high = max(site.ground_y(*cell) for cell in dry)
    relief = dry_high - dry_low
    hero = plan["hero_site"]
    market = _cell(plan["road_nodes"]["market"])
    # Count distinct connections along the actual routes. Adjacent parallel
    # lanes do not create a junction unless the surveyed paths connect there.
    links: dict[Cell, set[Cell]] = {}
    for road in plan["roads"]:
        path = [_cell(point) for point in road["points"]]
        for a, b in zip(path, path[1:]):
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
    junctions = [cell for cell, neighbors in links.items() if len(neighbors) >= 3]
    banks = [(c["id"], _cell(c[side])) for c in plan["crossings"] for side in ("bank_a", "bank_b")]
    shores = [(h["id"], _cell(point)) for h in plan["harbor_sites"] for point in h["shore"]]
    harbors = {h["id"]: h for h in plan["harbor_sites"]}
    outskirts_width = max(4, min(site.width, site.depth) // 8)
    for parcel in plan["parcels"]:
        rect = parcel["rect"]
        x0, z0, x1, z1 = rect
        lot = {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)}
        access = _parcel_access(site, dry, lot)
        crossing = min(((access[b], key, b) for key, b in banks if access.get(b, 9) <= 4), default=None)
        harbor = min(((access[s], key, s) for key, s in shores if access.get(s, 9) <= 4), default=None)
        wet = min(((_rect_distance(rect, (x, z)), (x, z))
                   for x in range(max(0, x0 - 4), min(site.width, x1 + 5))
                   for z in range(max(0, z0 - 4), min(site.depth, z1 + 5))
                   if (x, z) not in dry and _rect_distance(rect, (x, z)) <= 4), default=None)
        cliff = _cliff_section(site, dry, lot)
        grade = slope_class(parcel["avg_slope"])
        scaled_height = 3 * (parcel["anchor"][1] - dry_low)
        if relief < 6 or scaled_height < relief:
            tier = "low"
        elif scaled_height < 2 * relief:
            tier = "mid"
        else:
            tier = "high"
        hero_distance = _rect_distance(rect, _cell(hero["anchor"]))
        market_distance = _rect_distance(rect, market)
        junction = min(((access[j], j) for j in junctions if j in access), default=None)
        boundary = min(x0, z0, site.width - 1 - x1, site.depth - 1 - z1)
        lot_relief = parcel["max_y"] - parcel["min_y"]
        if crossing:
            zone = "crossing_fortification"
        elif harbor and wet and parcel["max_y"] <= site.water_y + 3:
            zone = "harbor_waterfront"
        elif tier == "high" and hero["kind"] == "defensible_high_ground" and hero_distance <= 12:
            zone = "summit_landmark"
        elif grade == "flat" and lot_relief <= 1 and (market in access or junction):
            zone = "civic_market_plaza"
        elif cliff:
            zone = "cliff_carved_facade"
        elif (boundary <= outskirts_width and min(hero_distance, market_distance) >= max(8, outskirts_width)
              and parcel["avg_slope"] <= 0.35 and lot_relief <= 2):
            zone = "outer_agrarian"
        else:
            zone = "contour_residential"
        parcel.update(
            slope_class=grade, elevation_tier=tier, waterfront_edge=bool(wet and wet[0] == 1),
            recommended_zone=zone,
            site_evidence={
                "dry_y_range": [dry_low, dry_high], "boundary_distance": boundary,
                "hero_distance": hero_distance, "market_distance": market_distance,
                "market_walk": access.get(market),
                "junction": _point(site, junction[1]) if junction else None,
                "junction_distance": _rect_distance(rect, junction[1]) if junction else None,
                "junction_walk": junction[0] if junction else None,
                "water_cell": _point(site, wet[1]) if wet else None,
                "water_distance": wet[0] if wet else None,
                "crossing_id": crossing[1] if crossing else None,
                "bank": _point(site, crossing[2]) if crossing else None,
                "bank_walk": crossing[0] if crossing else None,
                "harbor_id": harbor[1] if harbor else None,
                "shore": _point(site, harbor[2]) if harbor else None,
                "shore_walk": harbor[0] if harbor else None,
                "berth": harbors[harbor[1]]["berth"].copy() if harbor else None,
                "berth_depth": harbors[harbor[1]]["berth_depth"] if harbor else None,
                "cliff_section": cliff,
            },
        )


def survey_and_plan_site(site: TerrainSite, *, style="medieval", seed=0) -> dict:
    """Return deterministic, JSON-native terrain measurements and siting proposals."""
    if not isinstance(style, str) or not style.strip() or type(seed) is not int:
        raise ValueError("style must be a non-empty string and seed must be an integer")
    rng = Random(seed)
    water = {cell for cell in site.height_field if site.is_water(*cell)}
    dry = site.height_field.keys() - water
    classes = {cell: slope_class(slope) for cell, slope in site.slope_field.items()}
    buildable = {cell for cell in dry if classes[cell] != "steep"}
    counts = dict.fromkeys(("flat", "moderate", "steep"), 0)
    for classification in classes.values():
        counts[classification] += 1
    crossings = _crossings(site, dry)
    waterfront, harbors = _waterfront(site, dry, water)
    plan = {
        "style": style, "survey_seed": seed, "slope_counts": counts,
        "slope_class_grid": [[classes[x, z] for x in range(site.width)] for z in range(site.depth)],
        "buildable_grid": [[(x, z) in buildable for x in range(site.width)] for z in range(site.depth)],
        "hero_site": None, "vistas": [], "crossings": crossings,
        "waterfront_bastion_lines": waterfront, "harbor_sites": harbors,
        "road_nodes": {}, "roads": [], "parcels": [],
    }
    if buildable:
        tie = {cell: rng.random() for cell in sorted(dry)}
        hero, kind, score = _hero(site, dry, buildable, tie, style)
        x, z = hero
        radius = next(radius for radius in (2, 1, 0) if all(
            (x + dx, z + dz) in buildable for dx in range(-radius, radius + 1)
            for dz in range(-radius, radius + 1)
        ))
        core = [x - radius, z - radius, x + radius, z + radius]
        waypoints, roads = _roads(site, dry, hero, crossings, harbors, tie)
        plan.update(
            hero_site={"anchor": _point(site, hero), "kind": kind, "score": round(score, 4),
                       "core_rect": core, "surface": site.surface_kind[hero], "slope": site.slope(*hero)},
            vistas=_vistas(site, waypoints, hero),
            road_nodes={name: _point(site, cell) for name, cell in waypoints.items()},
            roads=roads, parcels=_parcels(site, dry, roads, waypoints, hero, core),
        )
        _survey_parcel_zones(site, dry, plan)
    return plan


def save_site_package(site: TerrainSite, survey_plan: dict, out_dir: str | Path, stem="terrain",
                      *, export_format: str | None = None, mc_version="1.21.4") -> Path:
    """Publish a combined site_manifest.json and optionally export the terrain canvas."""
    directory = Path(out_dir)
    if not isinstance(stem, str) or not stem or stem in {".", ".."} or any(c in stem for c in '/\\:'):
        raise ValueError("stem must be a single filename stem")
    exports = {
        None: (), "schem": ("schem",), "litematic": ("litematic",), "both": ("schem", "litematic"),
    }
    if export_format not in exports:
        raise ValueError(f"Unsupported export format {export_format!r}")
    output = directory / stem
    if output.suffix.lower() in {".schem", ".litematic"}:
        output = output.with_suffix("")
    paths = {fmt: output.with_name(f"{output.name}.{fmt}") for fmt in exports[export_format]}
    manifest_path = directory / "site_manifest.json"
    if manifest_path.is_dir():
        raise IsADirectoryError(str(manifest_path))
    manifest = {
        **site.to_manifest_dict(), **{key: survey_plan[key] for key in _SURVEY_FIELDS},
        "terrain_exports": {fmt: path.name for fmt, path in paths.items()},
    }
    staged_manifest = _stage_manifest(manifest_path, manifest)
    try:
        if paths:
            with TemporaryDirectory(dir=directory, prefix=".site-package-") as staging:
                backups = {path: Path(staging) / path.name for path in paths.values() if path.is_file()}
                for path, backup in backups.items():
                    copyfile(path, backup)
                export_canvas(site.canvas, output, export_format, mc_version)
                try:
                    staged_manifest.replace(manifest_path)
                except OSError:
                    for path in paths.values():
                        if path in backups:
                            copyfile(backups[path], path)
                        else:
                            path.unlink(missing_ok=True)
                    raise
        else:
            staged_manifest.replace(manifest_path)
    finally:
        staged_manifest.unlink(missing_ok=True)
    return manifest_path


def load_site_package(manifest_path: str | Path) -> tuple[TerrainSite, dict]:
    """Return the reconstructed terrain and the attached survey plan."""
    site = TerrainSite.load_manifest(manifest_path)
    manifest = site.to_manifest_dict()
    try:
        plan = {key: manifest[key] for key in _SURVEY_FIELDS}
    except KeyError as error:
        raise ValueError(f"Missing survey field {error.args[0]!r}") from error
    return site, plan
