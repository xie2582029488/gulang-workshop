"""Seat an already oriented module in a live, possibly hollow terrain canvas."""

from __future__ import annotations

from collections import defaultdict, deque
from copy import deepcopy
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count
from math import sqrt
from random import Random

if __package__:
    from .builder_core import WeatheringPalette
    from .validator import _stair_bearing
    from .version_compat import parse_blockstate
else:
    from builder_core import WeatheringPalette
    from validator import _stair_bearing
    from version_compat import parse_blockstate


AIR = "minecraft:air"
DIR = {"south": (0, 1), "east": (1, 0), "north": (0, -1), "west": (-1, 0)}
FACE = {vector: name for name, vector in DIR.items()}
ROCK = set("stone granite andesite diorite tuff calcite deepslate bedrock basalt blackstone sandstone red_sandstone terracotta dripstone_block end_stone netherrack obsidian".split())
SOIL = set("grass_block dirt coarse_dirt rooted_dirt podzol mycelium moss_block pale_moss_block mud clay gravel sand red_sand cobblestone mossy_cobblestone snow_block packed_ice ice".split())
WATER = {"water", "flowing_water", "bubble_column", "lava", "flowing_lava"}
PLANTS = set("grass short_grass tall_grass fern large_fern dead_bush snow vine glow_lichen seagrass tall_seagrass kelp kelp_plant lily_pad sugar_cane bamboo azalea flowering_azalea dandelion poppy allium blue_orchid cornflower lily_of_the_valley oxeye_daisy lilac rose_bush sunflower peony sweet_berry_bush".split())
STONE_ROAD = {"stone_bricks", "mossy_stone_bricks", "cracked_stone_bricks", "polished_andesite",
              "polished_diorite", "smooth_stone", "dirt_path", "bricks", "cobbled_deepslate"}
PALETTES = {
    "medieval": ("stone_bricks", "mossy_stone_bricks", "cobblestone", "stone_brick_stairs"),
    "nordic": ("cobblestone", "andesite", "mossy_cobblestone", "cobblestone_stairs"),
    "greek": ("smooth_sandstone", "sandstone", "cut_sandstone", "sandstone_stairs"),
    "elven": ("mossy_stone_bricks", "andesite", "mossy_cobblestone", "mossy_stone_brick_stairs"),
    "gothic": ("deepslate_bricks", "cobbled_deepslate", "tuff", "deepslate_brick_stairs"),
}


@lru_cache(maxsize=8192)
def _name(state):
    return state.partition("[")[0].split(":")[-1]


@lru_cache(maxsize=8192)
def _natural(state):
    name = _name(state)
    return name in SOIL or name in ROCK or name.endswith(("_ore", "_terracotta"))


@lru_cache(maxsize=8192)
def _vegetation(state):
    name = _name(state)
    return name in PLANTS or name.endswith(("_log", "_wood", "_leaves", "_sapling", "_tulip",
                                           "_mushroom", "_orchid", "_roots", "_flower"))


def _point(value, sizes, label):
    if not isinstance(value, (list, tuple)) or len(value) not in sizes or any(type(i) is not int for i in value):
        raise ValueError(f"{label} must contain integer coordinates")
    return tuple(value)


def _entry(module, requested, anchor, target):
    """Prefer the nearest exterior door to the street. Infer its exterior from the floor outline."""
    lower_doors = []
    center = None
    for (x, y, z), state in module.blocks.items():
        if _name(state).endswith("_door"):
            _, props = parse_blockstate(state)
            if props.get("half", "lower") == "lower":
                lower_doors.append(((x, y, z), props.get("facing")))
    if requested is not None:
        requested = _point(requested, (2, 3), "door_local")
        if len(requested) == 2:
            matches = [p for p, _ in lower_doors if p[::2] == requested]
            if matches:
                requested = min(matches, key=lambda p: p[1])
            else:
                x, z = requested
                floors = [y for (px, y, pz), state in module.blocks.items()
                          if (px, pz) == (x, z) and _stair_bearing(state)
                          and all((x, y + h, z) not in module.blocks for h in range(1, 5))]
                requested = x, min(floors, default=0) + 1, z
        candidates = [(requested, dict(lower_doors).get(requested))]
    elif lower_doors:
        candidates = lower_doors
    else:
        walkable = defaultdict(list)
        for (x, y, z), state in module.blocks.items():
            if (_stair_bearing(state) and (x, y + 1, z) not in module.blocks
                    and (x, y + 2, z) not in module.blocks):
                walkable[y].append((x, z))
        if not walkable:
            raise ValueError("An open entrance needs a supporting floor or an explicit door_local")
        min_area = max(len(row) for row in walkable.values()) * 0.4
        floor = min(y for y, row in walkable.items() if len(row) >= min_area)
        cells = [(x, z) for x, z in walkable[floor]
                 if all((x, floor + h, z) not in module.blocks for h in (3, 4))]
        if not cells:
            raise ValueError("Supply door_local for a module without an identifiable exterior opening")
        center = (min(x for x, _ in cells) + max(x for x, _ in cells),
                  min(z for _, z in cells) + max(z for _, z in cells))
        candidates = [((x, floor + 1, z), None) for x, z in cells]
    choices = []
    for (x, y, z), state_face in candidates:
        for face, (dx, dz) in DIR.items():
            # A projecting landing can extend beyond the door. Check the next
            # three floor cells and the clear opening, independent of hinge side.
            open_out = all((x + dx, y + h, z + dz) not in module.blocks for h in (0, 1))
            exterior = sum((x + dx * n, y - 1, z + dz * n) not in module.blocks for n in (1, 2, 3))
            distance = 0
            if target:
                distance = abs(target[0] - (anchor[0] + x + dx)) + abs(target[-1] - (anchor[2] + z + dz))
            centered = 0 if center is None else -abs((2 * x - center[0]) if dz else (2 * z - center[1]))
            choices.append(((open_out, face == state_face, exterior, -distance, face == "south",
                             centered, -abs(y - 1)),
                            (x, y, z), face))
    _, door, face = max(choices, key=lambda item: item[0])
    return door, face


class _Ground:
    """One sparse scan of the host, indexed only inside this operation's working window."""

    def __init__(self, host, bounds):
        xmin, xmax, zmin, zmax = bounds
        self.columns = defaultdict(dict)
        for (x, y, z), state in host.blocks.items():
            if xmin <= x <= xmax and zmin <= z <= zmax:
                self.columns[x, z][y] = state
        self.grade, self.bed, self.wet, self.obstacles = {}, {}, set(), set()
        self.roads = dict(getattr(host, "city_route_surfaces", {}))
        self.roads.update(getattr(host, "_fusion_streets", {}))
        self.built = set(getattr(host, "_fusion_reserved", ()))
        for report in getattr(host, "_terrain_placements", ()):
            if report.get("kind") == "building":
                self.built.update(map(tuple, report["footprint"]))
                self.roads.update(((x, z), y) for x, y, z in report["approach"])
            elif report.get("kind") == "piers":
                for pier in report["piers"]:
                    self.built.update((x, z) for x, z, _ in pier["columns"])
                for tie in report["tie_beams"]:
                    self.built.update(map(tuple, tie["cells"]))
        for cell, col in self.columns.items():
            earth = [y for y, state in col.items() if _natural(state)]
            road_y = self.roads.get(cell)
            hard = [(y, state) for y, state in col.items() if not _natural(state)
                    and not _vegetation(state) and _name(state) not in WATER]
            # Recognize an ordinary paved path pasted into a plain VoxelCanvas.
            if road_y is None and len(hard) == 1:
                y, state = hard[0]
                if _name(state) in STONE_ROAD and (not earth or y >= max(earth)):
                    road_y = self.roads[cell] = y
            if earth or road_y is not None:
                self.grade[cell] = road_y if road_y is not None else max(earth)
                self.bed[cell] = min(earth) if earth else road_y
            if any(_name(s) in WATER for s in col.values()):
                self.wet.add(cell)
            if road_y is None and any(y >= self.grade.get(cell, y) for y, _ in hard):
                self.obstacles.add(cell)


def _apron_distances(footprint, radius):
    """Octile distance to an irregular foundation outline, including concave corners."""
    distance = {}
    frontier = []
    for x, z in footprint:
        if any((x + dx, z + dz) not in footprint for dx, dz in DIR.values()):
            distance[x, z] = 0
            heappush(frontier, (0, x, z))
    offsets = [(dx, dz, 1 if dx * dz == 0 else sqrt(2))
               for dx in (-1, 0, 1) for dz in (-1, 0, 1) if dx or dz]
    while frontier:
        d, x, z = heappop(frontier)
        if d != distance[x, z]:
            continue
        for dx, dz, cost in offsets:
            cell = x + dx, z + dz
            nd = d + cost
            if cell not in footprint and nd <= radius and nd < distance.get(cell, float("inf")):
                distance[cell] = nd
                heappush(frontier, (nd, *cell))
    return {cell: d for cell, d in distance.items() if d}


def _enclosed_floors(bottoms, tops, floor):
    """Infer missing floors only inside a closed bearing outline and under a roof.

    The exterior flood enters reentrant bays; open-sky courtyards stay open.
    Neighboring column bases continue a lower cellar floor across a missing tile.
    """
    xmin, xmax = min(x for x, _ in bottoms) - 1, max(x for x, _ in bottoms) + 1
    zmin, zmax = min(z for _, z in bottoms) - 1, max(z for _, z in bottoms) + 1
    outside = {(xmin, zmin)}
    queue = deque(outside)
    while queue:
        x, z = queue.popleft()
        for dx, dz in DIR.values():
            cell = x + dx, z + dz
            if (xmin <= cell[0] <= xmax and zmin <= cell[1] <= zmax
                    and cell not in outside and cell not in bottoms):
                outside.add(cell)
                queue.append(cell)
    missing = {cell for cell, high in tops.items() if high > floor + 1
               and cell not in outside and cell not in bottoms
               and xmin < cell[0] < xmax and zmin < cell[1] < zmax}
    result = {}
    while missing:
        border = {}
        for x, z in missing:
            neighbors = [bottoms[x + dx, z + dz] for dx, dz in DIR.values() if (x + dx, z + dz) in bottoms]
            if neighbors:
                border[x, z] = min(neighbors)
        if not border:
            border = dict.fromkeys(missing, floor)
        bottoms.update(border)
        result.update(border)
        missing.difference_update(border)
    return result


def _porch(module, footprint, start, floor, facing):
    """Follow full landings and original outward-facing or inward-facing flights."""
    x, z = start
    dx, dz = DIR[facing]
    back = FACE[-dx, -dz]
    previous, prior_stair = floor, None
    prefix = []
    while (x, z) in footprint:
        step_found = False
        for y in (previous, previous - 1, previous + 1):
            state = module.get((x, y, z))
            if not state:
                continue
            stair = None
            if _name(state).endswith("_stairs") and not _stair_bearing(state):
                _, props = parse_blockstate(state)
                stair = props.get("facing")
                if stair not in (facing, back):
                    continue
            elif not _stair_bearing(state):
                continue
            if y > previous and stair != facing or y < previous and prior_stair != back:
                continue
            if any((x, h, z) in module for h in range(y + 1, max(previous, y) + 5)):
                continue
            prefix.append((x, y, z, stair))
            previous, prior_stair = y, stair
            x, z = x + dx, z + dz
            step_found = True
            break
        if not step_found:
            break
    if prefix and prefix[-1][3] is None:
        x, previous, z, _ = prefix.pop()
    elif prior_stair == back:
        previous -= 1
    return prefix, (x, previous, z)


def _route(ground, start, target, floor, module, footprint, facing):
    """A* over full landings; each flight has 1–5 collinear, correctly faced stair blocks."""
    door_floor = floor
    door_side = start
    prefix, start_pos = _porch(module, footprint, start, floor, facing)
    sx, floor, sz = start_pos
    dx, dz = DIR[facing]
    if target is None:
        # Prefer a direct, sufficiently long flight to live dry grade.
        for run in range(2, 41):
            cell = sx + dx * run, sz + dz * run
            if (cell in ground.grade and cell not in footprint
                    and cell not in (ground.wet - ground.roads.keys()) | ground.built | ground.obstacles):
                delta = abs(ground.grade[cell] - floor)
                if delta + (delta + 4) // 5 <= run:
                    target = (cell[0], ground.grade[cell], cell[1])
                    break
        if target is None:
            # At a shore or a map edge the open landing can turn along the bank.
            blocked = (ground.wet - ground.roads.keys()) | ground.built | ground.obstacles | footprint
            candidates = []
            for (x, z), y in ground.grade.items():
                run = abs(x - sx) + abs(z - sz)
                delta = abs(y - floor)
                if ((x, z) not in blocked and run >= max(1, delta + (delta + 4) // 5)
                        and (x - sx) * dx + (z - sz) * dz >= 0):
                    candidates.append((run + delta, x, y, z))
            if not candidates:
                raise ValueError("Door has no dry exterior grade; supply a reachable road_target")
            target = min(candidates)[1:]
    gx, gz = target[0], target[-1]
    if (gx, gz) not in ground.grade:
        raise ValueError(f"No live terrain under road_target {(gx, gz)}")
    goal_y = ground.grade[gx, gz] if len(target) == 2 else target[1]
    if (gx, gz) in ground.roads and goal_y != ground.roads[gx, gz]:
        raise ValueError("road_target Y disagrees with the existing street")
    goal = (gx, goal_y, gz)
    # A raised portico may open directly onto a lower street shoulder. Allow
    # walking sideways across its own unobstructed apron to reach a stair bay.
    porch = {(x, z) for x, z in footprint
             if (x - door_side[0]) * dx + (z - door_side[1]) * dz >= 0
             and _stair_bearing(module.get((x, floor, z)))
             and all((x, floor + h, z) not in module for h in range(1, 5))}
    excluded = ground.built | (ground.wet - ground.roads.keys()) | ground.obstacles | (footprint - porch)
    excluded.update((x, z) for x, _, z, _ in prefix)
    direction = 1 if goal_y >= floor else -1

    @lru_cache(maxsize=None)
    def clearance(x, y, z, highest):
        return all((x, by, z) not in module for by in range(y + 1, highest + 5))

    @lru_cache(maxsize=None)
    def allowed(x, y, z, stair, high):
        cell = x, z
        if cell in excluded or cell not in ground.grade or not clearance(x, y, z, high):
            return False
        if cell in footprint and (cell not in porch or y != floor or stair is not None):
            return False
        if cell not in footprint and (x, y, z) in module:
            return False
        if cell in ground.roads:
            if y != ground.roads[cell]:
                return False
            col = ground.columns[cell]
            if any(h in col for h in range(y + 1, high + 5)):
                return False
            state = col.get(y, AIR)
            if _name(state).endswith("_stairs"):
                _, props = parse_blockstate(state)
                # A level crossing of already-built stairs on a road shoulder
                # can traverse their half-height change sideways.
                return ((stair == props.get("facing") or stair is None)
                        and props.get("half", "bottom") == "bottom")
            return stair is None
        return True

    if not allowed(*start_pos, None, floor):
        raise ValueError(f"Doorway at {(sx - dx, floor + 1, sz - dz)} lacks a clear exterior landing at {start_pos}")
    if not allowed(*goal, None, goal_y):
        raise ValueError(f"road_target {goal} has no available dry landing with four clear blocks")
    frontier, serial = [], count()
    g = {start_pos: 0.0}
    previous = {}
    heappush(frontier, (0, next(serial), 0.0, start_pos))
    while frontier:
        _, _, cost, here = heappop(frontier)
        if cost != g[here]:
            continue
        if here == goal:
            chunks = []
            while here != start_pos:
                here, chunk = previous[here]
                chunks.append(chunk)
            path = [*prefix, (*start_pos, None)] + [p for chunk in reversed(chunks) for p in chunk]
            for i, (px, py, pz, _) in enumerate(path):
                prior = path[i - 1][1] if i else door_floor
                if not clearance(px, py, pz, max(py, prior)):
                    raise ValueError(f"An authored porch obstructs the headroom at {(px, py, pz)}")
            return path
        x, y, z = here
        used = {(sx, sz)}
        here_parent = here
        while here_parent in previous:
            here_parent, chunk = previous[here_parent]
            used.update((px, pz) for px, _, pz, _ in chunk)

        def relax(chunk):
            dest = chunk[-1][:3]
            new_cost = cost + sum(1 + 0.18 * abs(py - ground.grade[px, pz])
                                  for px, py, pz, _ in chunk)
            if new_cost < g.get(dest, float("inf")):
                g[dest] = new_cost
                previous[dest] = here, chunk
                heuristic = abs(dest[0] - gx) + abs(dest[2] - gz)
                heappush(frontier, (new_cost + heuristic, next(serial), new_cost, dest))

        for face, (vx, vz) in DIR.items():
            nx, nz = x + vx, z + vz
            if (nx, nz) in used:
                continue
            if allowed(nx, y, nz, None, y):
                relax(((nx, y, nz, None),))
            if direction > 0 and not allowed(x, y, z, None, y + 1):
                continue
            flight = []
            stair = face if direction > 0 else FACE[-vx, -vz]
            for j in range(1, min(abs(goal_y - y), 5) + 1):
                nx, nz = x + j * vx, z + j * vz
                tread = y + j if direction > 0 else y - j + 1
                # Check the higher neighbor on either side of this tread.
                if (nx, nz) in used or not allowed(nx, tread, nz, stair, tread + int(j > 1 and direction < 0)):
                    break
                if j > 1 and direction > 0:
                    px, py, pz, _ = flight[-1]
                    if not allowed(px, py, pz, stair, py + 1):
                        break
                flight.append((nx, tread, nz, stair))
                ly, lx, lz = y + direction * j, nx + vx, nz + vz
                if (lx, lz) not in used and allowed(lx, ly, lz, None, max(ly, tread)):
                    relax((*flight, (lx, ly, lz, None)))
    raise ValueError(f"No graded masonry approach from {start_pos} to {goal}")


def _translated_metadata(source, host, offset):
    """Preserve optional plain-NBT canvas extensions, without mutating source records."""
    def shifted(coords):
        return type(coords)(v + d for v, d in zip(coords, offset))

    def record(data):
        result = deepcopy(data)
        for key in ("Pos", "pos", "blockPos"):
            if isinstance(result.get(key), (list, tuple)) and len(result[key]) == 3:
                result[key] = shifted(result[key])
        for keys in (("x", "y", "z"), ("TileX", "TileY", "TileZ")):
            if all(k in result for k in keys):
                for k, d in zip(keys, offset):
                    result[k] += d
        if "Passengers" in result:
            result["Passengers"] = [record(p) for p in result["Passengers"]]
        return result

    updates = {}
    for key in ("entities", "block_entities"):
        rows = getattr(source, key, None)
        if not rows:
            continue
        if key == "block_entities" and isinstance(rows, dict):
            merged = dict(getattr(host, key, {}))
            for p, item in rows.items():
                merged[shifted(p)] = record(item)
        else:
            merged = list(getattr(host, key, ()))
            merged.extend(record(item) for item in rows)
        updates[key] = merged
    return updates


def fuse_building_to_terrain(terrain_canvas, building_canvas, anchor_xyz, *, style="medieval",
                             door_local=None, road_target=None, yard_blend_radius=4, seed=0):
    """Paste a building at its exact XYZ offset and join its lower door to a live street.

    door_local is a local lower-door (x,y,z), or its (x,z) for automatic height.
    road_target is a world (x,support_y,z), or (x,z) to meet the existing surface.
    The first exterior support and the ends of stair flights are level landings.
    Water and occupied parcels are excluded. Planning failures leave the host intact.
    """
    anchor = _point(anchor_xyz, (3,), "anchor_xyz")
    if type(yard_blend_radius) is not int or yard_blend_radius < 0:
        raise ValueError("yard_blend_radius must be a nonnegative integer")
    if type(seed) is not int or not isinstance(style, str):
        raise ValueError("Expected integer seed and string style")
    if not building_canvas.blocks or terrain_canvas is building_canvas:
        raise ValueError("Expected a nonempty, separate building canvas")
    target = None if road_target is None else _point(road_target, (2, 3), "road_target")
    if door_local is None:
        door_local = getattr(building_canvas, "door_local", None)
    local_door, facing = _entry(building_canvas, door_local, anchor, target)
    lx, ly, lz = local_door
    entrance = building_canvas.get_block(lx, ly, lz)
    if _name(entrance).endswith("_door"):
        if parse_blockstate(entrance)[1].get("half", "lower") != "lower":
            raise ValueError("door_local must identify the lower door block")
    elif any((lx, ly + h, lz) in building_canvas.blocks for h in range(4)):
        raise ValueError(f"Open doorway {local_door} needs four clear blocks in the supplied module")
    ax, ay, az = anchor
    door = (local_door[0] + ax, local_door[1] + ay, local_door[2] + az)
    floor = door[1] - 1
    fx, fz = DIR[facing]
    module = {(x + ax, y + ay, z + az): s for (x, y, z), s in building_canvas.blocks.items()}
    bottoms, tops = {}, {}
    for (x, y, z), state in module.items():
        cell = x, z
        tops[cell] = max(y, tops.get(cell, y))
        if y <= floor and (_stair_bearing(state) or _name(state).endswith(("_stairs", "_slab"))):
            bottoms[cell] = min(y, bottoms.get(cell, y))
    if not bottoms:
        raise ValueError("Building has no foundation at or below its doorway")
    door_cell = door[0], door[2]
    bottoms.setdefault(door_cell, floor)
    implied = _enclosed_floors(bottoms, tops, floor)
    footprint = set(bottoms)
    start = door[0] + fx, door[2] + fz
    far = (target[0], target[-1]) if target else (start[0] + 40 * fx, start[1] + 40 * fz)
    pad = max(8, yard_blend_radius + 2, 5 + abs(floor - target[1]) if target and len(target) == 3 else 8)
    xs = [x for x, _ in tops] + [far[0]]
    zs = [z for _, z in tops] + [far[1]]
    ground = _Ground(terrain_canvas, (min(xs) - pad, max(xs) + pad, min(zs) - pad, max(zs) + pad))
    missing = footprint - ground.grade.keys()
    if missing:
        raise ValueError(f"No live bearing under footprint at {min(missing)}")
    lowest_live_bed = min(ground.bed.values())
    below = [cell for cell, bottom in bottoms.items() if bottom < lowest_live_bed]
    if below:
        raise ValueError(f"Foundation at {min(below)} would extend below the live terrain base {lowest_live_bed}")
    occupied = footprint & (ground.wet | ground.roads.keys() | ground.built | ground.obstacles)
    if occupied:
        raise ValueError(f"Footprint overlaps water, an existing street or construction at {min(occupied)}")
    for pos in module:
        x, y, z = pos
        if (x, z) in footprint:
            continue
        old_span = getattr(terrain_canvas, "_fusion_envelopes", {}).get((x, z))
        if ((old_span and old_span[0] <= y <= old_span[1]) or
                ((x, z) in ground.built and y in ground.columns.get((x, z), {})) or
                ((x, z) in ground.obstacles and y in ground.columns.get((x, z), {})) or
                ((x, z) in ground.roads and ground.roads[x, z] <= y <= ground.roads[x, z] + 4) or
                _name(terrain_canvas.get_block(*pos)) in WATER):
            raise ValueError(f"Building projection conflicts with existing construction or water at {pos}")
    route = _route(ground, start, target, floor, module, footprint, facing)
    if min(y for _, y, _, _ in route) < lowest_live_bed:
        raise ValueError("Approach would extend below the lowest live terrain bed")
    walk = {(x, z): y for x, y, z, _ in route}
    metadata = _translated_metadata(building_canvas, terrain_canvas, anchor)
    edits = {}
    supports, retaining, yard = [], [], []
    fill = surface_fill = max_cut = 0
    apron = _apron_distances(footprint, max(3, yard_blend_radius))
    stone, aged, rubble, stair = PALETTES.get(style.lower(), PALETTES["medieval"])
    stone, aged, rubble = ("minecraft:" + s for s in (stone, aged, rubble))
    noise = WeatheringPalette(seed, scale=4)
    rng = Random(seed)
    reserved = (ground.built | ground.wet | ground.roads.keys() | ground.obstacles |
                set(getattr(terrain_canvas, "city_reserved_parcels", ())))

    def masonry(x, y, z):
        field = noise.noise(x, y, z)
        return aged if field > 0.72 else rubble if field < 0.30 else stone

    def write(x, y, z, state):
        pos = x, y, z
        if terrain_canvas.get_block(x, y, z) != state:
            edits[pos] = state
        else:
            edits.pop(pos, None)

    def bearing(x, z, top):
        """Keep sound strata. Plug every air seam down to the actual lowest bed."""
        nonlocal fill
        bed = ground.bed[x, z]
        if top < bed:
            # When an unfilled skin has no native rock directly under the
            # excavated floor, continue to the lowest actual bed in this view.
            # At the bottom datum the module itself replaces the bearing cell.
            bed = lowest_live_bed
        grade = ground.grade[x, z]
        for y in range(bed, top + 1):
            old = terrain_canvas.get_block(x, y, z)
            if not _stair_bearing(old) or y >= grade - 1 or y == top:
                fill += int(not _stair_bearing(old))
                write(x, y, z, masonry(x, y, z))
        return bed

    def clear(cell, low, high, *, remove_canopy=False):
        nonlocal max_cut
        x, z = cell
        reference = low - 1 if cell not in footprint else bottoms[cell]
        max_cut = max(max_cut, min(high, ground.grade[cell]) - reference)
        for y, state in ground.columns[cell].items():
            if y >= low and (y <= high or (remove_canopy and _vegetation(state))):
                write(x, y, z, AIR)

    for (x, z), bottom in sorted(bottoms.items()):
        clear((x, z), bottom, max(floor + 4, tops.get((x, z), floor)), remove_canopy=True)
        bed = bearing(x, z, bottom - 1)
        supports.append({"cell": (x, z), "base_y": bed, "underside_y": bottom, "grounded": True})
    if (door[0], floor, door[2]) not in module:
        write(door[0], floor, door[2], stone)
    for (x, z), y in implied.items():
        write(x, y, z, stone)

    # Fit battered toes into low grade. A four-block exposed face receives a
    # lower outer course; higher faces widen progressively up to three courses.
    skirt = set()
    for (x, z), distance in sorted(apron.items()):
        cell = x, z
        if distance > 3 or cell in reserved or cell in walk or cell not in ground.grade:
            continue
        course = floor - 1 - 2 * max(1, round(distance))
        if ground.grade[cell] < course:
            bearing(x, z, course)
            skirt.add(cell)

    # Retain the excavated bank along both the building and its approach.
    # Fill a second column behind each facing where a hollow terrain shell
    # would otherwise leave the masonry hanging in front of an empty mountain.
    edges = {}
    for (x, z), level in {**bottoms, **walk}.items():
        for vx, vz in DIR.values():
            side = x + vx, z + vz
            if side in footprint or side in walk or side in reserved:
                continue
            if ground.grade.get(side, level) > level:
                edges[side] = min(edges.get(side, level), level)
    backed = set()
    for (x, z), level in sorted(edges.items()):
        grade = ground.grade[x, z]
        bed = bearing(x, z, level)
        for y in range(max(bed, level + 1), grade + 1):
            write(x, y, z, masonry(x, y, z))
            retaining.append((x, y, z))
        for vx, vz in DIR.values():
            if (x - vx, z - vz) not in footprint and (x - vx, z - vz) not in walk:
                continue
            rear = x + vx, z + vz
            if rear in reserved or rear in footprint or rear in walk or rear in edges or rear in backed:
                continue
            if rear not in ground.grade:
                continue
            # Keep the surveyed bank cap. The lower bed and all backing gaps
            # up to the original skin are solid rock after this operation.
            backed.add(rear)
            for y in range(ground.bed[rear], ground.grade[rear]):
                if not _stair_bearing(terrain_canvas.get_block(rear[0], y, rear[1])):
                    write(rear[0], y, rear[1], "minecraft:stone")
                    fill += 1

    for i, (x, y, z, stair_face) in enumerate(route):
        cell = x, z
        if cell in ground.roads:
            continue
        prev_y = route[i - 1][1] if i else floor
        next_y = route[i + 1][1] if i + 1 < len(route) else y
        clear(cell, y + 1, max(y, prev_y, next_y) + 4)
        if cell not in bottoms:
            bed = bearing(x, z, y - 1)
            supports.append({"cell": cell, "base_y": bed, "underside_y": y, "grounded": True})
            surface_fill += max(0, y - ground.grade[cell])
        if (x, y, z) not in module:
            tread = (f"minecraft:{stair}[facing={stair_face},half=bottom,shape=straight,waterlogged=false]"
                     if stair_face else stone)
            write(x, y, z, tread)

    # Work only on the live cap. Distance and coherent noise break up the
    # outside edge; decor is restricted to clear ground beside the entrance.
    lamp_sites = []
    for (x, z), distance in sorted(apron.items()):
        cell = x, z
        if (distance > yard_blend_radius or cell in reserved or cell in walk or cell in edges
                or cell in skirt or cell in tops or cell not in ground.grade):
            continue
        y = ground.grade[cell]
        col = ground.columns[cell]
        if any(h > y and _name(s) not in PLANTS for h, s in col.items()):
            continue
        falloff = 1 - distance / (yard_blend_radius + 1)
        field = noise.noise(x, y, z)
        if rng.random() > falloff * 0.90 + 0.34 * (field - 0.40):
            continue
        roll = 0.65 * rng.random() + 0.35 * field
        surface = ("cobblestone" if roll < falloff * 0.50 else "gravel" if roll < 0.55
                   else "coarse_dirt" if roll < 0.73 else "moss_block")
        # Gravel requires a directly bearing subgrade even on a thin skin.
        if surface == "gravel" and not _stair_bearing(col.get(y - 1)):
            write(x, y - 1, z, rubble)
        for h, s in col.items():
            if h > y and _name(s) in PLANTS:
                write(x, h, z, AIR)
        write(x, y, z, "minecraft:" + surface)
        yard.append((x, y, z))
        if surface in ("moss_block", "coarse_dirt") and rng.random() < 0.23:
            write(x, y + 1, z, "minecraft:azalea")
        if abs(y - floor) <= 2 and abs(x - start[0]) + abs(z - start[1]) <= 5:
            lamp_sites.append((abs(x - start[0]) + abs(z - start[1]), x, y, z))
    if lamp_sites:
        _, x, y, z = min(lamp_sites)
        write(x, y + 1, z, rubble)
        write(x, y + 2, z, "minecraft:lantern[hanging=false,waterlogged=false]")

    # Excavation measures the natural voxels left as air in the finished
    # rooms and walkways, once the module, threshold and plinth are in place.
    # Replacing the original cap with a floor is a separate operation.
    cut = replaced = 0
    for pos in edits.keys() | module.keys():
        old = terrain_canvas.get_block(*pos)
        final = module[pos] if pos in module else edits[pos]
        if _natural(old) and old != final:
            if final == AIR:
                cut += 1
            else:
                replaced += 1
    for pos, state in edits.items():
        terrain_canvas.set_block(*pos, state)
    terrain_canvas.paste(building_canvas, anchor)
    for key, value in metadata.items():
        setattr(terrain_canvas, key, value)
    report = {
        "kind": "building", "approach_kind": "graded", "anchor": anchor, "style": style,
        "door_world": door, "door_facing": facing, "world_floor_y": floor,
        "footprint": sorted(footprint), "supports": supports,
        "approach": [p[:3] for p in route], "approach_connected": True,
        "retaining_wall": retaining, "yard_blend": yard, "cut_blocks": cut,
        "replaced_terrain_blocks": replaced,
        "fill_blocks": fill, "surface_fill_blocks": surface_fill,
        "max_cut_observed": max_cut, "warnings": [],
    }
    if not hasattr(terrain_canvas, "_terrain_placements"):
        terrain_canvas._terrain_placements = []
    terrain_canvas._terrain_placements.append(report)
    if not hasattr(terrain_canvas, "_fusion_reserved"):
        terrain_canvas._fusion_reserved = set()
        terrain_canvas._fusion_streets = {}
        terrain_canvas._fusion_envelopes = {}
    terrain_canvas._fusion_reserved.update(set(tops) | skirt | edges.keys())
    terrain_canvas._fusion_streets.update(walk)
    lows = dict(bottoms)
    for x, y, z in module:
        lows[x, z] = min(y, lows.get((x, z), y))
    terrain_canvas._fusion_envelopes.update({cell: (lows[cell], top) for cell, top in tops.items()})
    return report
