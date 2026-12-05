"""Validate sparse builds in world coordinates. Bounds are inclusive.

Connectivity uses shared block faces and the lowest occupied Y as ground.
Walkability is a geometric heuristic for buildings, not Minecraft physics.
It examines supported two-cell-high standing positions, paired doors and
roofed wall openings up to nine blocks wide. See the method in each report.
No check enumerates the volume between distant structures.
"""

from __future__ import annotations

from collections import Counter, deque
from collections.abc import Iterator
from typing import Protocol

if __package__:
    from .version_compat import parse_blockstate
else:
    from version_compat import parse_blockstate


Point = tuple[int, int, int]
Direction = tuple[int, int]
Parsed = tuple[str, dict[str, str]]
_AXES = ((1, 0), (0, 1))
_MAX_ARCH_WIDTH = 9
_MAX_ARCH_HEIGHT = 12
_HORIZONTAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NEIGHBORS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
              (0, 0, 1), (0, 0, -1))
_PASSABLE = {"torch", "wall_torch", "soul_torch", "soul_wall_torch",
             "redstone_torch", "redstone_wall_torch", "short_grass", "grass",
             "tall_grass", "fern", "large_fern", "vine", "glow_lichen",
             "ladder", "redstone_wire", "tripwire", "structure_void", "light"}
_PASSABLE_SUFFIXES = ("_carpet", "_sign", "_button", "_pressure_plate",
                      "_banner", "_rail")
_NO_FLOOR = {"water", "lava", "iron_bars", "chain", "lantern", "soul_lantern",
             "glass_pane", "cobweb", "powder_snow", "fire", "soul_fire"}
_METHOD = (
    "Heuristic on sparse occupied cells. A walk requires a supporting block and "
    "two clear body cells. Paired doors are assumed openable. Cardinal steps "
    "may rise or fall one block with clearance. Exterior grade is one block "
    "above the chosen ground Y (the lowest placed block by default). An exposed approach at that level can use "
    "implied ground immediately beside a built floor. Interior means a supported "
    "cell under a roof with obstructions in at least three cardinal directions. "
    "A covered through-aisle flanked by walls also counts when a lateral step "
    "reaches such an interior cell. "
    "A passing doorway connects a reachable exterior approach to such a cell "
    "on its opposite side. Openings need two jambs and a lintel, with width "
    f"1–{_MAX_ARCH_WIDTH} and clear height 2–{_MAX_ARCH_HEIGHT}. "
    "Partial block shapes, controls, climbing, "
    "entity collisions and gameplay physics are approximated or omitted."
)


class _Canvas(Protocol):
    blocks: dict[Point, str]

    def bounds(self) -> tuple[Point, Point] | None: ...


def _bounds(low: Point, high: Point) -> dict[str, list[int]]:
    return {"min": list(low), "max": list(high)}


def _detached(blocks: dict[Point, str], ground: int, parsed: dict[str, Parsed]) -> list[dict]:
    unseen = {
        point for point, raw in blocks.items()
        if parsed.get(raw, ("", {}))[0].partition(":")[2] != "light"
    }
    detached = []
    while unseen:
        start = unseen.pop()
        stack = [start]
        size = 0
        low, high = list(start), list(start)
        sample = start
        while stack:
            point = stack.pop()
            size += 1
            sample = min(sample, point)
            for axis, value in enumerate(point):
                low[axis] = min(low[axis], value)
                high[axis] = max(high[axis], value)
            x, y, z = point
            for dx, dy, dz in _NEIGHBORS:
                neighbor = (x + dx, y + dy, z + dz)
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    stack.append(neighbor)
        if low[1] > ground:
            detached.append({"size": size, "sample": list(sample),
                             "bounds": {"min": low, "max": high}})
    return sorted(detached, key=lambda part: part["sample"])


def _offset(p: Point, d: Direction, distance: int = 1) -> Point:
    return p[0] + d[0] * distance, p[1], p[2] + d[1] * distance


def _extent(table: dict[tuple[int, int], list[int]], key: tuple[int, int], value: int) -> None:
    limits = table.get(key)
    if limits is None:
        table[key] = [value, value]
    elif value < limits[0]:
        limits[0] = value
    elif value > limits[1]:
        limits[1] = value


class _WalkMap:
    def __init__(self, blocks: dict[Point, str], parsed: dict[str, Parsed], ground: int) -> None:
        self.barriers: set[Point] = set()
        self.doors: dict[Point, Parsed] = {}
        self.roofs: dict[Direction, int] = {}
        # At each possible foot height, index obstructions to feet OR head.
        self.rows: dict[tuple[int, int], list[int]] = {}
        self.columns: dict[tuple[int, int], list[int]] = {}
        supports = set()
        for point, raw in blocks.items():
            name, props = parsed.get(raw, ("", {}))
            path = name.partition(":")[2]
            if path in _PASSABLE or path == "rail" or path.endswith(_PASSABLE_SUFFIXES):
                continue
            x, y, z = point
            self.barriers.add(point)
            for foot_y in (y, y - 1):
                _extent(self.rows, (foot_y, z), x)
                _extent(self.columns, (foot_y, x), z)
            if path.endswith("_door"):
                self.doors[point] = (name, props)
                continue
            if path in _NO_FLOOR or path.endswith(("_wall", "_fence", "_pane", "_fence_gate")):
                continue
            if name:
                supports.add((x, y + 1, z))
                self.roofs[x, z] = max(y, self.roofs.get((x, z), y))

        self.pairs: set[Point] = set()
        for point, (name, props) in self.doors.items():
            x, y, z = point
            upper = (x, y + 1, z)
            upper_name, upper_props = self.doors.get(upper, ("", {}))
            if (props.get("half", "lower") == "lower" and name == upper_name
                    and upper_props.get("half") == "upper"
                    and all(props.get(k) == upper_props.get(k) for k in ("facing", "hinge")
                            if k in props and k in upper_props)):
                self.pairs.add(point)
                self.barriers.difference_update((point, upper))

        self.floors = {p for p in supports if self.clear(p)}
        self.nodes = set(self.floors)
        exterior = set()
        grade = ground + 1
        for x, y, z in self.floors:
            if abs(y - grade) > 1:
                continue
            for dx, dz in ((0, 0), *_HORIZONTAL):
                p = (x + dx, grade, z + dz)
                if (p not in self.doors and self.clear(p) and max(self.walls_by_axis(p)) < 2
                        and (p in self.floors or (p[0], grade - 1, p[2]) not in blocks)):
                    exterior.add(p)
        self.nodes.update(exterior)
        self.reachable = set(exterior)
        queue = deque(exterior)
        while queue:
            p = queue.popleft()
            for d in _HORIZONTAL:
                for neighbor in self.steps(p, d):
                    if neighbor not in self.reachable:
                        self.reachable.add(neighbor)
                        queue.append(neighbor)

    def clear(self, p: Point) -> bool:
        x, y, z = p
        return p not in self.barriers and (x, y + 1, z) not in self.barriers

    def walls_by_axis(self, p: Point) -> tuple[int, int]:
        x, y, z = p
        left, right = self.rows.get((y, z), (x, x))
        front, back = self.columns.get((y, x), (z, z))
        return (left < x) + (right > x), (front < z) + (back > z)

    def steps(self, p: Point, d: Direction) -> Iterator[Point]:
        x, y, z = p
        nx, nz = x + d[0], z + d[1]
        for ny in (y, y + 1, y - 1):
            q = nx, ny, nz
            if q not in self.nodes:
                continue
            if ny > y and (x, y + 2, z) in self.barriers:
                continue
            if ny < y and (nx, ny + 2, nz) in self.barriers:
                continue
            yield q

    def covered_floor(self, p: Point) -> bool:
        x, y, z = p
        return p in self.floors and self.roofs[x, z] >= y + 2

    def interior(self, p: Point) -> bool:
        if not self.covered_floor(p):
            return False
        walls = self.walls_by_axis(p)
        if sum(walls) >= 3:
            return True
        # A sightline between aligned portals can run through a sheltered room.
        # Look across that aisle for a connected piece of the enclosed room.
        for axis, count in zip(_AXES, walls):
            if count == 2:
                across = (axis, (-axis[0], -axis[1]))
                return any(self.covered_floor(q) and sum(self.walls_by_axis(q)) >= 3
                           for d in across for q in self.steps(p, d))
        return False

    def passage(self, p: Point, axis: Direction) -> bool:
        if p not in self.floors or p not in self.reachable:
            return False
        for sign in (-1, 1):
            inward = (sign * axis[0], sign * axis[1])
            outward = (-inward[0], -inward[1])
            outside = any(q in self.reachable and not self.interior(q)
                          for q in self.steps(p, outward))
            if outside and any(self.interior(q) for q in self.steps(p, inward)):
                return True
        return False

    def arch(self, p: Point, axis: Direction) -> list[Point]:
        """Identify a straight run once, starting next to its first jamb."""
        tangent = (axis[1], axis[0])
        left = _offset(p, tangent, -1)
        if left not in self.barriers:
            return []
        cells = []
        for width in range(_MAX_ARCH_WIDTH + 1):
            q = _offset(p, tangent, width)
            if q in self.barriers:
                break
            x, y, z = q
            if (q not in self.floors or q in self.doors or width == _MAX_ARCH_WIDTH
                    or not any((x, y + dy, z) in self.barriers
                               for dy in range(2, _MAX_ARCH_HEIGHT + 1))):
                return []
            cells.append(q)
        # An exposed jamb face distinguishes a wall opening from a narrow hall.
        if not cells or not any(
            _offset(left, axis, sign) not in self.barriers
            and _offset(q, axis, sign) not in self.barriers for sign in (-1, 1)
        ):
            return []
        # A roof span *inside* the building can also have jamb-like ends.
        # An entrance has an outward sightline, or opens on an unroofed court.
        axis_index = 0 if axis[0] else 1
        if not any(self.walls_by_axis(cell)[axis_index] < 2 for cell in cells):
            opposite = (-axis[0], -axis[1])
            if not any(self.roofs.get((n[0], n[2]), n[1]) < n[1] + 2
                       for cell in cells for d in (axis, opposite)
                       for n in self.steps(cell, d)):
                return []
        return cells

    def report(self) -> dict:
        doorways = []
        anchors = {((x, y - 1, z) if props.get("half") == "upper" else (x, y, z))
                   for (x, y, z), (_, props) in self.doors.items()}
        for p in sorted(anchors):
            facing = self.doors.get(p, ("", {}))[1].get("facing")
            axes = {"north": ((0, 1),), "south": ((0, 1),),
                    "east": ((1, 0),), "west": ((1, 0),)}.get(facing, _AXES)
            paired = p in self.pairs
            doorways.append({"position": list(p), "kind": "door", "width": 1,
                             "paired": paired,
                             "accessible": paired and any(self.passage(p, a) for a in axes)})
        for p in self.floors - self.doors.keys():
            for axis in _AXES:
                opening = self.arch(p, axis)
                if opening:
                    doorways.append({"position": list(p), "kind": "opening",
                                     "width": len(opening), "normal_axis": "x" if axis[0] else "z",
                                     "accessible": any(self.passage(q, axis) for q in opening)})
        doorways.sort(key=lambda item: (item["position"], item.get("normal_axis", "")))
        return _walk_report(doorways)


def _walk_report(doorways: list[dict]) -> dict:
    count = sum(item["accessible"] for item in doorways)
    return {"doorway_count": len(doorways), "accessible_doorway_count": count,
            "has_accessible_interior": bool(count), "doorways": doorways, "method": _METHOD}


def validate(canvas: _Canvas, *, allow_floating_decor: bool = False, ground_y: int | None = None) -> dict:
    """Check the sparse canvas. ground_y is the supporting block Y of the exterior approach.

    Walkability defaults to the lowest occupied layer. Set ground_y to the street
    or quay deck surface when basements or a harbor bed extend below that layer.
    Structural connectivity always uses the lowest occupied layer.
    """
    if ground_y is not None and type(ground_y) is not int:
        raise ValueError("ground_y must be an integer block coordinate")
    blocks = canvas.blocks
    bounds = canvas.bounds()
    counts = Counter(blocks.values())
    parsed: dict[str, Parsed] = {}
    samples: dict[str, Point] = {}
    invalid = []
    for point, state in blocks.items():
        samples[state] = min(point, samples.get(state, point))
    for state in sorted(counts):
        try:
            parsed[state] = parse_blockstate(state)
        except ValueError as exc:
            invalid.append({"blockstate": state, "count": counts[state],
                            "sample": list(samples[state]), "reason": str(exc)})
    detached = _detached(blocks, bounds[0][1], parsed) if bounds else []
    if bounds:
        public_ground = bounds[0][1] if ground_y is None else ground_y
        walkability = _WalkMap(blocks, parsed, public_ground).report()
    else:
        walkability = _walk_report([])
    if ground_y is not None:
        walkability["ground_y"] = ground_y
    report = {
        "bounds": _bounds(*bounds) if bounds else None,
        "total_non_air": len(blocks),
        "palette_percentages": {state: round(100 * counts[state] / len(blocks), 6)
                                for state in sorted(counts)},
        "detached_components": [] if allow_floating_decor else detached,
        "invalid_blockstates": invalid,
        "walkability": walkability,
    }
    if allow_floating_decor:
        report["floating_decor_components"] = detached
    return report


_LIQUID_IDS = frozenset({
    "minecraft:water", "minecraft:flowing_water",
    "minecraft:lava", "minecraft:flowing_lava",
    "minecraft:bubble_column",
})


def _is_liquid(block_id: str, props: dict[str, str]) -> bool:
    return block_id in _LIQUID_IDS or props.get("waterlogged") == "true"


def validate_watertight_shell(
    canvas: _Canvas,
    interior_seed: Point,
    *,
    water_y: int | None = None,
) -> dict:
    """Verify an underwater or subterranean enclosure is 6-sided sealed and dry.

    Flood-fills 6-connected non-sealing cells from ``interior_seed`` inside the
    canvas bounds. Escaping the bounds (or hitting exterior liquid at or below
    ``water_y``) flags ``watertight=False`` (e.g. missing wall or unsealed
    window). Any liquid or ``waterlogged=true`` block inside the flooded cavity
    flags ``dry=False`` (incomplete dewatering).
    """
    blocks = canvas.blocks
    bounds = canvas.bounds()
    if not bounds:
        return {"watertight": False, "dry": False, "interior_volume": 0,
                "breach_cells": [list(interior_seed)], "interior_liquids": []}
    (min_x, min_y, min_z), (max_x, max_y, max_z) = bounds
    parsed: dict[str, Parsed] = {}
    for state in set(blocks.values()):
        try:
            parsed[state] = parse_blockstate(state)
        except ValueError:
            parsed[state] = (state, {})

    def _seals(point: Point) -> bool:
        state = blocks.get(point)
        if state is None:
            return False
        bid, props = parsed[state]
        if bid in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air", "minecraft:light"):
            return False
        if _is_liquid(bid, props):
            return False
        if props.get("open") == "true":
            return False
        return True

    if _seals(interior_seed):
        raise ValueError(f"interior_seed {interior_seed} is occupied by a solid block")

    visited: set[Point] = {interior_seed}
    queue: deque[Point] = deque([interior_seed])
    breaches: list[list[int]] = []
    liquids: list[dict] = []

    while queue:
        x, y, z = queue.popleft()
        state = blocks.get((x, y, z))
        if state is not None:
            bid, props = parsed[state]
            if _is_liquid(bid, props):
                liquids.append({"position": [x, y, z], "blockstate": state})
        if x < min_x or x > max_x or y < min_y or y > max_y or z < min_z or z > max_z:
            breaches.append([x, y, z])
            continue
        for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            nxt = (x + dx, y + dy, z + dz)
            if nxt in visited or _seals(nxt):
                continue
            visited.add(nxt)
            queue.append(nxt)

    watertight = len(breaches) == 0
    dry = len(liquids) == 0
    if water_y is not None and liquids:
        submerged_liquids = [item for item in liquids if item["position"][1] <= water_y]
    else:
        submerged_liquids = liquids
    return {
        "watertight": watertight,
        "dry": dry,
        "interior_volume": len(visited) - len(breaches),
        "breach_cells": breaches[:16],
        "interior_liquids": submerged_liquids[:32],
    }
