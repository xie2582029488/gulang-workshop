"""Seat surveyed contour streets, an optional two-flight stair and river crossings."""

from __future__ import annotations

import heapq
from collections import deque

if __package__:
    from .builder_core import VoxelCanvas
    from .fantasy_kit import build_elven_bridge, build_u_switchback_staircase, paste_architectural_staircase
    from .terrain_adapter import extend_piers_to_terrain, load_terrain_site
else:
    from builder_core import VoxelCanvas
    from fantasy_kit import build_elven_bridge, build_u_switchback_staircase, paste_architectural_staircase
    from terrain_adapter import extend_piers_to_terrain, load_terrain_site


_DIRS = {(1, 0): "east", (0, 1): "south", (-1, 0): "west", (0, -1): "north"}


def _turn(x, z, turns):
    return ((x, z), (-z, x), (-x, -z), (z, -x))[turns % 4]


def _distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _rect_cells(rect):
    x0, z0, x1, z1 = rect
    return {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)}


def _stair_link(site, port, level, outward, roads, blocked):
    """Leave the open stair mouth square-on, then meet a street at its surveyed grade."""
    dx, dz = outward
    px, pz = port
    neck = [(px + step * dx, pz + step * dz) for step in (0, 1, 2)]
    start = neck[-1]
    goals = {cell for cell, y in roads.items() if abs(y - level) <= 3 and _distance(cell, start) <= 28}
    if not goals:
        return None
    costs, parent, queue = {start: 0}, {}, [(0, start)]
    while queue:
        cost, cell = heapq.heappop(queue)
        if cost != costs[cell]:
            continue
        if cell in roads:
            if cell not in goals:
                continue
            cells = [cell]
            while cells[-1] != start:
                cells.append(parent[cells[-1]])
            cells = neck[:-1] + cells[::-1]
            end_y = roads[cell]
            if abs(end_y - level) >= len(cells):
                continue
            points, y = [], level
            for i, (x, z) in enumerate(cells):
                remaining = len(cells) - i - 1
                low = max(y - 1, end_y - remaining)
                high = min(y + 1, end_y + remaining)
                y = level if i == 0 else max(low, min(high, site.ground_y(x, z)))
                points.append([x, y + 1, z])
            return points
        for hx, hz in _DIRS:
            nxt = cell[0] + hx, cell[1] + hz
            if nxt in blocked or nxt in neck[:-1] or _distance(start, nxt) > 29:
                continue
            try:
                grade = site.ground_y(*nxt)
                if site.water_depth(*nxt):
                    continue
            except KeyError:
                continue
            delta = abs(grade - site.ground_y(*cell))
            score = cost + 1 + 1.7 * delta + 3 * max(0, delta - 1)
            if score < costs.get(nxt, float("inf")):
                costs[nxt], parent[nxt] = score, cell
                heapq.heappush(queue, (score, nxt))
    return None


def plan_city_switchback(site, survey, *, seed=0):
    """Reserve an uphill stair and two public streets *before* running parcel layout.

    Merge the returned roads, road_nodes and reserved_rects into the survey, then
    pass the returned spec as plan['switchback'] when calling build_city_routes.
    Returns None when the survey cannot serve both landings at distinct grades.
    """
    site = load_terrain_site(site)
    roads = {(x, z): feet - 1 for road in survey["roads"] if not road["crossing_id"]
             for x, feet, z in road["points"]}
    if not roads:
        return None
    rise, width = 8, 3
    stair = build_u_switchback_staircase(width, rise, flight_rise=4, landing_depth=2, seed=seed)
    low, high = stair.bounds()
    entry, upper = stair.stair_ports["entry"], stair.stair_ports["exit"]
    # Sample the court and the two portals. Recheck the whole rectangle on finalists.
    samples = [(x, y, z) for x, y, z in stair.stair_route[::4]] + [upper]
    forbidden = {cell for rect in survey.get("reserved_rects", ()) for cell in _rect_cells(rect)}
    core = (survey.get("hero_site") or {}).get("core_rect")
    if core:
        forbidden.update(_rect_cells(core))
    plaza = survey.get("plaza_rect")
    market = survey.get("road_nodes", {}).get("market")
    if plaza is None and market:
        x, _, z = market
        plaza = (x - 3, z - 3, x + 3, z + 3)
    if plaza:
        forbidden.update(_rect_cells(plaza))
    radius = survey.get("road_width", 3) // 2
    occupied = forbidden | {(x + dx, z + dz) for x, z in roads
                            for dx in range(-radius, radius + 1) for dz in range(-radius, radius + 1)}
    anchors = {(x + dx, z + dz) for x, z in list(roads)[::3]
               for dx in range(-13, 14, 3) for dz in range(-13, 14, 3)}
    choices = []
    for turns in range(4):
        ex, ez = _turn(entry[0], entry[2], turns)
        ux, uz = _turn(upper[0], upper[2], turns)
        rotated = [(*_turn(x, z, turns), y) for x, y, z in samples]
        corners = [_turn(x, z, turns) for x in (low[0], high[0]) for z in (low[2], high[2])]
        mx, mz = map(min, zip(*corners))
        hx, hz = map(max, zip(*corners))
        for ax, az in anchors:
            ox, oz = ax - ex, az - ez
            up = ox + ux, oz + uz
            try:
                bottom, top = site.ground_y(ax, az), site.ground_y(*up)
                if top - bottom < 2:
                    continue
                base = round((bottom + top - rise) / 2)
                errors = [abs(base + y - site.ground_y(ox + x, oz + z)) for x, z, y in rotated]
            except KeyError:
                continue
            rect = ox + mx, oz + mz, ox + hx, oz + hz
            if any(p in occupied for p in ((ax, az), up, (rect[0], rect[1]), (rect[2], rect[3]))):
                continue
            score = sum(errors) / len(errors) + 0.45 * max(errors) + 0.4 * abs(top - bottom - rise)
            choices.append((score, turns, ox, base, oz, rect, (ax, az), up))
    for _, turns, ox, base, oz, rect, entry, upper in sorted(choices):
        body = _rect_cells(rect)
        if body & occupied:
            continue
        outward = _turn(0, -1, turns)
        approaches = {(x + step * outward[0], z + step * outward[1])
                      for x, z in (entry, upper) for step in (1, 2)}
        if approaches & forbidden:
            continue
        try:
            if any(site.water_depth(*cell) for cell in body | approaches):
                continue
        except KeyError:
            continue
        # Keep pavement shoulders outside both retained arms.
        blocked = forbidden | {(x + dx, z + dz) for x, z in body
                               for dx in range(-radius, radius + 1) for dz in range(-radius, radius + 1)}
        links, nodes = [], {}
        for name, port, level in (("lower", entry, base), ("upper", upper, base + rise)):
            path = _stair_link(site, port, level, outward, roads, blocked)
            if not path:
                break
            first, last = "switchback_" + name, "switchback_" + name + "_junction"
            nodes[first], nodes[last] = [*path[0]], [*path[-1]]
            nodes[first][1] -= 1
            nodes[last][1] -= 1
            links.append({"id": first + "_approach", "from": first, "to": last,
                          "points": path, "crossing_id": None})
            blocked.update((x + dx, z + dz) for x, _, z in path for dx in range(-radius, radius + 1)
                           for dz in range(-radius, radius + 1))
        if len(links) == 2:
            return {"width": width, "rise": rise, "offset": [ox, base, oz], "turns": turns,
                    "roads": links, "road_nodes": nodes, "reserved_rects": [list(rect)]}
    return None


def _bridge(host, site, crossing, seed):
    ax, _, az = crossing["bank_a"]
    bx, _, bz = crossing["bank_b"]
    span = abs(bx - ax) + abs(bz - az)
    if span < 2 or (bx != ax and bz != az):
        raise ValueError("A surveyed bridge needs distinct, aligned bank bearings")
    dx, dz = (bx - ax) // span, (bz - az) // span
    turns = tuple(_DIRS).index((dx, dz))
    base = crossing["deck_y"] - 1
    half = 2
    if span >= 8:
        module = build_elven_bridge(span + 1, 2 * half + 1, min(4, span // 4),
                                    arch_depth=min(7, max(2, span // 5)),
                                    palette="default_gothic", seed=seed)
    else:
        module = VoxelCanvas()
        for i in range(span + 1):
            for side in range(-half, half + 1):
                module.set_block(i, 0, side, "spruce_planks")
                if abs(side) == half and i not in (0, span):
                    module.set_block(i, 1, side, "spruce_fence[east=true,west=true]")
                if abs(side) == half:
                    module.set_block(i, -1, side, "stripped_spruce_log[axis=x]")
    # Finish both abutments as full-width landing courses. Quayside roads can
    # join from either side. Start the guard and the paired lamps one row in.
    for i in (0, span):
        for side in (-half, half):
            for h in range(1, 5):
                module.blocks.pop((i, h, side), None)
    seats = []
    for bank_x, bank_z in ((ax, az), (bx, bz)):
        cells = [(bank_x - dz * side, bank_z + dx * side) for side in range(-half, half + 1)]
        seats.append({"cells": cells})
    piers = extend_piers_to_terrain(host, seats, site, top_y=base - 1,
                                   mode="free_standing_bridge", add_cutwaters=False, seed=seed)
    if any(record["status"] == "depth_exceeded" for record in piers["piers"]):
        raise ValueError("A bridge abutment projects beyond its surveyed bank shelf")
    tops = [max(y for x, y, z in module.blocks if x == i and z == 0) for i in range(span + 1)]
    path, surfaces = [], {}
    for i, local_y in enumerate(tops):
        x, y, z = ax + dx * i, base + local_y, az + dz * i
        path.append([x, y, z])
        aisle_half = half if i in (0, span) else half - 1
        for side in range(-aisle_half, aisle_half + 1):
            px, pz = x - dz * side, z + dx * side
            surfaces[px, pz] = y
            for h in range(y + 1, max(site.ground_y(px, pz), y + 4) + 1):
                host.blocks.pop((px, h, pz), None)
    host.paste(module.rotate_y(turns), (ax, base, az))
    return {"id": crossing["id"], "route": path, "bearings": piers}, surfaces


def survey_street_paving(roads, bridge_ports, width, ground_y):
    """Return walk grades shared by the parcel planner and final pavement builder."""
    profiles, center, facing = [], {}, {}
    for road in roads:
        if road["crossing_id"]:
            continue
        points = [(x, feet - 1, z) for x, feet, z in road["points"]]
        if not points:
            continue
        for a, b in zip(points, points[1:]):
            if _distance((a[0], a[2]), (b[0], b[2])) != 1:
                raise ValueError(f"Road {road['id']} requires ordered cardinal centerline cells")
        profiles.append((road["id"], points))
        for x, y, z in points:
            center[x, z] = y
    # The bridge ends in a flat course. Put the final rising tread on the dry
    # street immediately before it so a traveler can walk onto the landing.
    queue = deque()
    for (bx, bz), y in bridge_ports.items():
        for dx, dz in ((0, 0), *_DIRS):
            cell = bx + dx, bz + dz
            if cell in center:
                queue.append((cell, y))
    while queue:
        (x, z), y = queue.popleft()
        if y <= center[x, z]:
            continue
        center[x, z] = y
        for dx, dz in _DIRS:
            neighbor = x + dx, z + dz
            if neighbor in center and center[neighbor] < y - 1:
                queue.append((neighbor, y - 1))
    summaries = []
    for road_id, points in profiles:
        path = [[x, center[x, z], z] for x, _, z in points]
        for (x, y, z), (u, v, w) in zip(path, path[1:]):
            if abs(v - y) > 1:
                raise ValueError(f"Road {road_id} jumps more than one block at {(x, z)}")
            if v > y:
                facing.setdefault((u, w), _DIRS[u - x, w - z])
            elif y > v:
                facing.setdefault((x, z), _DIRS[x - u, z - w])
        summaries.append({"id": road_id, "points": path})
    radius = width // 2
    nearest = {}
    for x, z in center:
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                cell = x + dx, z + dz
                try:
                    ground_y(*cell)
                except KeyError:
                    continue
                rank = (dx * dx + dz * dz, abs(ground_y(*cell) - center[x, z]), x, z)
                if cell not in nearest or rank < nearest[cell]:
                    nearest[cell] = rank
    surfaces = {cell: center[cx, cz] for cell, (_, _, cx, cz) in nearest.items()}
    return summaries, surfaces, nearest, facing


def _streets(host, site, roads, bridge_ports, width, seed):
    summaries, surfaces, nearest, facing = survey_street_paving(
        roads, bridge_ports, width, site.ground_y)
    for (x, z), (_, _, cx, cz) in nearest.items():
        y, ground = surfaces[x, z], site.ground_y(x, z)
        for upper in range(y + 1, max(ground + 1, y + 4) + 1):
            host.blocks.pop((x, upper, z), None)
        for h in range(min(y - 2, ground), y):
            host.set_block(x, h, z, "cobblestone" if h < y - 1 else "andesite")
        # An exposed cut through a hollow terrain shell needs a solid uphill cheek.
        for dx, dz in _DIRS:
            nx, nz = x + dx, z + dz
            if (nx, nz) in surfaces:
                continue
            try:
                bank = site.ground_y(nx, nz)
            except KeyError:
                continue
            if bank >= y + 2:
                for h in range(y - 1, bank):
                    host.set_block(nx, h, nz, "stone_bricks" if h >= bank - 2 else "andesite")
        if (cx, cz) in facing:
            state = f"stone_brick_stairs[facing={facing[cx, cz]},half=bottom,shape=straight,waterlogged=false]"
        elif any((x + dx, z + dz) not in surfaces for dx, dz in _DIRS):
            state = "polished_andesite"
        else:
            pattern = (11 * x + 23 * z + seed) % 19
            state = "stone_bricks" if pattern > 3 else ("andesite" if pattern > 0 else "cobblestone")
        host.set_block(x, y, z, state)
    return summaries, surfaces


def bridge_landing_grades(crossings, used):
    """Grade the full five-block landing of each active bridge."""
    ports = {}
    for cid in used:
        crossing = crossings[cid]
        a, b = crossing["bank_a"], crossing["bank_b"]
        for x, _, z in (a, b):
            for side in range(-2, 3):
                cell = (x, z + side) if a[2] == b[2] else (x + side, z)
                ports[cell] = crossing["deck_y"] - 1
    return ports


def build_city_routes(host, site, plan, *, seed=0):
    """Build a planned street network before seating lots. Report support Y, not feet Y.

    Dry roads use the DLC's ordered [x,feet_y,z] points. Bridge segments reference
    a crossing id. Optional switchback placement comes from plan_city_switchback.
    host.city_route_surfaces gives the final floor-block Y for each walkable column.
    """
    site = load_terrain_site(site)
    width = plan.get("road_width", 3)
    if type(width) is not int or width < 1 or width % 2 == 0:
        raise ValueError("Road width must be a positive odd number")
    roads = plan.get("roads", site.survey_plan.get("roads", ()))
    crossings = {record["id"]: record for record in plan.get("crossings", site.survey_plan.get("crossings", ()))}
    used = dict.fromkeys(road["crossing_id"] for road in roads if road["crossing_id"])
    ports = bridge_landing_grades(crossings, used)
    streets, surfaces = _streets(host, site, roads, ports, width, seed)
    bridges = []
    for cid in used:
        bridge, aisle = _bridge(host, site, crossings[cid], seed)
        bridges.append(bridge)
        surfaces.update(aisle)
    switchback = None
    spec = plan.get("switchback")
    if spec:
        stair = build_u_switchback_staircase(spec["width"], spec["rise"], flight_rise=4,
                                            landing_depth=2, seed=seed)
        placement = paste_architectural_staircase(host, stair, tuple(spec["offset"]), turns=spec["turns"])
        surfaces.update({(x, z): y for x, y, z in placement["stair_supports"]})
        switchback = {"route": [list(p) for p in placement["stair_route"]],
                      "ports": {key: list(p) for key, p in placement["stair_ports"].items()},
                      "supports": [list(p) for p in sorted(placement["stair_supports"])]}
    # At a bank reached from the side, a paving shoulder can run under a
    # parapet. Keep those columns out of the street targets offered to doors.
    host.city_route_surfaces = {
        (x, z): y for (x, z), y in surfaces.items()
        if all((x, y + h, z) not in host.blocks for h in range(1, 5))
    }
    plaza = plan.get("plaza")
    if plaza:
        for x, z in _rect_cells(plaza["rect"]):
            if (x, z) in surfaces or site.water_depth(x, z):
                continue
            y = site.ground_y(x, z)
            state = "polished_andesite" if (x + z) % 5 == 0 else "stone_bricks"
            host.set_block(x, y, z, state)
            host.city_route_surfaces[x, z] = y
    return {"roads": streets, "bridges": bridges, "switchback": switchback}
