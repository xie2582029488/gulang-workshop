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
from functools import lru_cache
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
    "above the lowest placed block. An exposed approach at that level can use "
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


def validate(canvas: _Canvas, *, allow_floating_decor: bool = False,
             color_audit: bool = False, color_bounds=None, allow_monochrome: bool = False) -> dict:
    """Return a JSON-ready diagnostic report. The input canvas is read-only.

    Request color_audit for a color_hierarchy section on the whole build.
    Supplying inclusive color_bounds or allow_monochrome also enables it.
    """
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
    report = {
        "bounds": _bounds(*bounds) if bounds else None,
        "total_non_air": len(blocks),
        "palette_percentages": {state: round(100 * counts[state] / len(blocks), 6)
                                for state in sorted(counts)},
        "detached_components": [] if allow_floating_decor else detached,
        "invalid_blockstates": invalid,
        "walkability": _WalkMap(blocks, parsed, bounds[0][1]).report() if bounds else _walk_report([]),
    }
    if allow_floating_decor:
        report["floating_decor_components"] = detached
    if color_audit or color_bounds is not None or allow_monochrome:
        if __package__:
            from .color_theory import audit_color_hierarchy
        else:
            from color_theory import audit_color_hierarchy
        report["color_hierarchy"] = audit_color_hierarchy(canvas, bounds=color_bounds,
                                                          allow_monochrome=allow_monochrome)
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
        # Unsealed open doors/trapdoors/gates do not form a watertight barrier.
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

# Stair and enclosure checks deliberately recognise structural Minecraft materials.
# Unknown or partial models cannot establish a foundation or hide a shell cavity.
_FULL_MATERIALS = frozenset("""
ancient_debris andesite bamboo_mosaic barrel basalt bedrock bee_nest beehive
blackstone blast_furnace blue_ice bookshelf bricks budding_amethyst calcite
cartography_table carved_pumpkin chiseled_bookshelf clay coarse_dirt cobblestone
crafter crafting_table creaking_heart crimson_stem crying_obsidian dark_prismarine
deepslate diorite dirt dispenser dropper fletching_table furnace gilded_blackstone
glowstone granite gravel jack_o_lantern jigsaw jukebox lodestone loom melon
muddy_mangrove_roots mushroom_stem mycelium netherrack observer obsidian packed_ice
packed_mud podzol prismarine pumpkin red_sand redstone_lamp respawn_anchor
rooted_dirt sand sandstone sculk sculk_catalyst sea_lantern shroomlight smithing_table
smoker smooth_quartz sponge stone stripped_crimson_stem stripped_warped_stem
suspicious_gravel suspicious_sand target terracotta tnt tuff warped_stem wet_sponge
""".split())
_FULL_SUFFIXES = ("_andesite", "_basalt", "_blackstone", "_block", "_bricks",
                  "_bulb", "_concrete", "_concrete_powder", "_cobblestone",
                  "_copper", "_deepslate", "_diorite", "_froglight",
                  "_granite", "_hyphae", "_log", "_nylium", "_ore", "_pillar",
                  "_planks", "_quartz", "_sandstone", "_stone", "_terracotta",
                  "_tiles", "_tuff", "_wood", "_wool")
_AIR_NAMES = {"air", "cave_air", "void_air", "light", "structure_void"}
_STAIR_SHAPES = {"full", "glass", "top_slab", "bottom_slab", "top_stair", "bottom_stair"}
_CLEAR_DETAIL = (_PASSABLE - {"ladder"}) | {
    "rail", "lever", "dandelion", "poppy", "blue_orchid", "cornflower", "allium",
    "azure_bluet", "oxeye_daisy", "lily_of_the_valley", "peony", "lilac", "rose_bush",
    "sunflower", "wither_rose", "dead_bush", "brown_mushroom", "red_mushroom",
}
# Index faces as -X,+X,-Y,+Y,-Z,+Z. Bear across to a pier or down into it.
_FOUNDATION_FACES = ((1, 0, 0, 1), (-1, 0, 0, 0), (0, 0, 1, 5),
                     (0, 0, -1, 4), (0, -1, 0, 2))


@lru_cache(maxsize=4096)
def _architecture_shape(state: str | None) -> str:
    if state is None:
        return "air"
    try:
        block_id, props = parse_blockstate(state)
    except ValueError:
        return "unknown"
    namespace, _, name = block_id.partition(":")
    if namespace != "minecraft":
        return "unknown"
    if name in _AIR_NAMES:
        return "air"
    if block_id in _LIQUID_IDS:
        return "fluid"
    if name.endswith("_slab"):
        return {"bottom": "bottom_slab", "top": "top_slab", "double": "full"}.get(
            props.get("type", "bottom"), "unknown")
    if name.endswith("_stairs"):
        return {"bottom": "bottom_stair", "top": "top_stair"}.get(
            props.get("half", "bottom"), "unknown")
    if name.endswith("_glass") or name in {"glass", "beacon", "ice", "frosted_ice", "slime_block"}:
        return "glass"
    if name.startswith("potted_") or name == "honey_block":
        return "detail"
    if name in {"piston", "sticky_piston"}:
        return "detail" if props.get("extended") == "true" else "full"
    if name in _FULL_MATERIALS or name.endswith(_FULL_SUFFIXES):
        return "full"
    if name in _CLEAR_DETAIL or name.endswith(
            ("_rail", "_button", "_sign", "_banner", "_sapling", "_tulip")):
        return "clear_detail"
    return "detail"


def _stair_bearing(state: str | None) -> bool:
    """Whether the structural block presents a continuous upper face to a tread."""
    return _architecture_shape(state) in {"full", "glass", "top_slab", "top_stair"}


@lru_cache(maxsize=4096)
def _contact_faces(state: str) -> tuple[int, ...]:
    """Four half-by-half quadrants per face, with the same axes on opposite faces."""
    shape = _architecture_shape(state)
    if shape in {"full", "glass"}:
        return (15,) * 6
    if shape == "bottom_slab":
        lower, upper = 15, 0
    elif shape == "top_slab":
        lower, upper = 0, 15
    else:
        _, props = parse_blockstate(state)
        facing = props.get("facing", "north")
        # Each bit is one XZ quadrant, indexed by x + 2*z.
        half = {"north": 3, "east": 10, "south": 12, "west": 5}
        left = {"north": "west", "east": "north", "south": "east", "west": "south"}
        if facing not in half:
            return (0,) * 6
        raised = half[facing]
        curve = props.get("shape", "straight")
        if curve != "straight":
            hand = half[left[facing]]
            if curve in {"inner_right", "outer_right"}:
                hand ^= 15
            if curve in {"inner_left", "inner_right"}:
                raised |= hand
            elif curve in {"outer_left", "outer_right"}:
                raised &= hand
            else:
                return (0,) * 6
        lower, upper = (15, raised) if shape == "bottom_stair" else (raised, 15)

    faces = [0] * 6
    for y, layer in enumerate((lower, upper)):
        for z in (0, 1):
            for x in (0, 1):
                if layer & (1 << (x + 2*z)):
                    faces[x] |= 1 << (z + 2*y)
                    faces[2 + y] |= 1 << (x + 2*z)
                    faces[4 + z] |= 1 << (x + 2*y)
    return tuple(faces)


def _point(value, label: str) -> Point:
    if not isinstance(value, (tuple, list)) or len(value) != 3 or any(
            type(coordinate) is not int for coordinate in value):
        raise ValueError(f"{label} must be an integer (x, y, z) coordinate")
    return tuple(value)


def _foundation_path(blocks, start: Point, ground: int, anchored: set, floating: set) -> bool:
    # A thin soffit may bear across to a pier or newel. Follow structural material
    # with shared contact, favouring downward runs through a pier to the bed.
    if start in anchored:
        return True
    if start in floating:
        return False
    previous = {start: None}
    stack = [start]
    while stack:
        x, y, z = point = stack.pop()
        if y == ground or point in anchored:
            # Other search branches may have descended into a dead end. Only
            # the reconstructed horizontal/downward path has a confirmed seat.
            while point is not None:
                anchored.add(point)
                point = previous[point]
            return True
        faces = _contact_faces(blocks[point])
        for dx, dy, dz, face in _FOUNDATION_FACES:
            nxt = (x + dx, y + dy, z + dz)
            if nxt in previous or nxt in floating:
                continue
            state = blocks.get(nxt)
            if _architecture_shape(state) not in _STAIR_SHAPES:
                continue
            if not (faces[face] & _contact_faces(state)[face ^ 1]):
                continue
            previous[nxt] = point
            stack.append(nxt)
    floating.update(previous)
    return False


def _surveyed_footings(canvas, supports, issues):
    """Inspect the prescribed bed-to-toe columns below the lowest flight only."""
    spans = getattr(canvas, "stair_foundations", {})
    anchors = set()
    checked = {}
    for support in supports:
        if support not in spans:
            continue
        x, _, z = support
        bed, toe = spans[support]
        if type(bed) is not int or type(toe) is not int or bed > toe:
            raise ValueError(f"Invalid bed-to-toe interval for stair support {support}")
        span = (x, z, bed, toe)
        if span not in checked:
            bad = []
            for y in range(bed, toe):
                p = x, y, z
                if _architecture_shape(canvas.blocks.get(p)) != "full":
                    bad.append(p)
            foot = x, toe, z
            if not _stair_bearing(canvas.blocks.get(foot)):
                bad.append(foot)
            checked[span] = bad
            if not bad:
                anchors.add((x, bed, z))
        for p in checked[span]:
            issues.append({"issue": "broken_footing", "support": list(support),
                           "position": list(p), "blockstate": canvas.blocks.get(p)})
    return anchors


def validate_staircase_clearance(
    canvas: _Canvas, route_supports, *, min_headroom: int = 3,
) -> dict:
    """Inspect every supplied tread/landing block in final world coordinates.

    Include the full occupied width of landings and flights. The underside needs
    an immediately contacting solid upper face, connected through structural
    blocks to a surveyed bed or the lowest canvas layer. Horizontal bearing at
    a newel is valid. Placed stairs may carry `canvas.stair_foundations`: each
    world-space support maps to the inclusive (bed_y, toe_y) of its lowest
    assigned footing. A recorded foundation must remain solid through every course.
    The headroom count starts at support Y+1 and includes Y+min_headroom.
    """
    if type(min_headroom) is not int or min_headroom < 3:
        raise ValueError("min_headroom must be an integer of at least 3")
    supports = sorted({_point(p, "route support") for p in route_supports})
    blocks = canvas.blocks
    bounds = canvas.bounds()
    issues = []
    anchored = _surveyed_footings(canvas, supports, issues)
    floating = set()
    for support in supports:
        x, y, z = support
        below = (x, y - 1, z)
        tread = _architecture_shape(blocks.get(support))
        if tread not in _STAIR_SHAPES:
            issues.append({"issue": "missing_tread", "support": list(support),
                           "position": list(support), "blockstate": blocks.get(support)})
        if not _stair_bearing(blocks.get(below)):
            issues.append({"issue": "missing_bearing", "support": list(support),
                           "position": list(below), "blockstate": blocks.get(below)})
        elif not _foundation_path(blocks, below, bounds[0][1], anchored, floating):
            issues.append({"issue": "unseated_bearing", "support": list(support),
                           "position": list(below), "blockstate": blocks[below]})
        elif tread == "top_slab" and not _foundation_path(
                blocks, support, bounds[0][1], anchored, floating):
            # Its lower half is empty. A raised half-slab needs a structural side joint.
            issues.append({"issue": "unseated_tread", "support": list(support),
                           "position": list(support), "blockstate": blocks[support]})
        for height in range(1, min_headroom + 1):
            p = (x, y + height, z)
            if _architecture_shape(blocks.get(p)) not in {"air", "clear_detail"}:
                issues.append({"issue": "obstructed_headroom", "support": list(support),
                               "position": list(p), "height": height, "blockstate": blocks[p]})
    if not supports:
        issues.append({"issue": "empty_route"})
    return {"ok": not issues, "checked_supports": len(supports),
            "min_headroom": min_headroom, "issues": issues}


def _in_box(p: Point, box: tuple[Point, Point]) -> bool:
    (x0, y0, z0), (x1, y1, z1) = box
    return x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and z0 <= p[2] <= z1


def _seed_room_box(blocks, seed, bounds, portals):
    """Estimate six faces of a simple rectangular room from surviving wall planes."""
    lows = [coord - 1 for coord in bounds[0]]
    highs = [coord + 1 for coord in bounds[1]]
    # First estimate the cross-section from the six rays through the seed.
    def surfaces():
        yield from portals
        for p, state in blocks.items():
            if p not in portals and _architecture_shape(state) == "full":
                yield p

    vertical_limits = {}
    for x, y, z in surfaces():
        _extent(vertical_limits, (x, z), y)
        for axis, coordinate in enumerate((x, y, z)):
            if ((axis != 0 and x != seed[0]) or (axis != 1 and y != seed[1])
                    or (axis != 2 and z != seed[2])):
                continue
            if coordinate < seed[axis]:
                lows[axis] = max(lows[axis], coordinate)
            if coordinate > seed[axis]:
                highs[axis] = min(highs[axis], coordinate)

    # A seed ray through a breach can hit the far cavity skin. Recover a closer
    # wall from a mostly solid cross-section or a surviving masonry frame.
    histograms = [Counter(), Counter(), Counter()]
    rims = [Counter(), Counter(), Counter()]
    corners = [Counter(), Counter(), Counter()]
    for p in surfaces():
        for axis in range(3):
            across, up = (axis + 1) % 3, (axis + 2) % 3
            if (lows[axis] < p[axis] < highs[axis]
                    and lows[across] < p[across] < highs[across]
                    and lows[up] < p[up] < highs[up]):
                histograms[axis][p[axis]] += 1
                edge_a = p[across] in (lows[across] + 1, highs[across] - 1)
                edge_b = p[up] in (lows[up] + 1, highs[up] - 1)
                if edge_a or edge_b:
                    rims[axis][p[axis]] += 1
                if edge_a and edge_b:
                    corners[axis][p[axis]] += 1
    size = [highs[i] - lows[i] - 1 for i in range(3)]
    for axis, counts in enumerate(histograms):
        width, height = size[(axis + 1) % 3], size[(axis + 2) % 3]
        area = width * height
        perimeter = 2 * (width + height) - 4
        for coordinate, count in counts.items():
            framed = (corners[axis][coordinate] == 4
                      and 2 * rims[axis][coordinate] >= perimeter)
            if 2 * count <= area and not framed:
                continue
            if coordinate < seed[axis]:
                lows[axis] = max(lows[axis], coordinate)
            elif coordinate > seed[axis]:
                highs[axis] = min(highs[axis], coordinate)
    box = tuple(v + 1 for v in lows), tuple(v - 1 for v in highs)
    return box, vertical_limits


def _exposure_report(method, volume, breaches, issue="hollow_void_exposure"):
    samples = [list(q) for q in sorted(breaches)[:32]]
    return {"ok": not breaches, "domain_method": method, "interior_volume": volume,
            "breach_count": len(breaches), "breach_cells": samples,
            "issues": [{"issue": issue, "position": q} for q in samples]}


def _vertical_exit(x, y, z, direction, domains, bounds):
    """First height outside the connected union of design intervals in this column."""
    while bounds[0][1] <= y <= bounds[1][1]:
        covering = [box for box in domains if _in_box((x, y, z), box)]
        if not covering:
            return y
        if direction == 1:
            y = min(bounds[1][1], max(box[1][1] for box in covering)) + 1
        else:
            y = max(bounds[0][1], min(box[0][1] for box in covering)) - 1
    return y


def validate_no_hollow_void_exposure(
    canvas: _Canvas, interior_seed: Point, *, exterior_portals=None,
) -> dict:
    """Bounded six-face flood of an embedded room, including sight through glazing.

    Declare designed air volumes on the *final* canvas as `interior_domains`,
    an iterable of inclusive (low, high) boxes. Include connecting corridors and
    inside doorways. Declare each intentional exterior aperture cell in
    `exterior_portals`. A portal on a declared interior edge caps only its
    outward crossings. A portal strictly within that union is invalid.
    The first outside air cell is
    a breach even when the terrain cavity is completely sealed from the sky.
    Partial or see-through models can be backed by a solid layer.

    With no domain map, estimate the six wall planes of a single simple box.
    A sparsely surviving divider can resemble trim, and a fully removed division
    leaves no voxel evidence. Supply domains for heavily breached, furnished,
    branching or vaulted rooms.
    """
    seed = _point(interior_seed, "interior_seed")
    portals = set() if exterior_portals is None else {
        _point(p, "exterior portal") for p in exterior_portals}
    if seed in portals:
        raise ValueError("interior_seed must be inside the room, apart from exterior_portals")
    blocks = canvas.blocks
    bounds = canvas.bounds()
    explicit = getattr(canvas, "interior_domains", None)
    method = "declared_boxes" if explicit is not None else "inferred_box"
    if bounds is None or not _in_box(seed, bounds):
        return _exposure_report(method, 0, {seed}, "seed_outside_canvas")
    if _architecture_shape(blocks.get(seed)) not in {"air", "clear_detail"}:
        raise ValueError(f"interior_seed {seed} must be a passable room cell")
    vertical_limits = None
    edge_portals = set()
    if explicit is None:
        estimated, vertical_limits = _seed_room_box(blocks, seed, bounds, portals)
        domains = [estimated]
    else:
        domains = []
        for corners in explicit:
            low, high = (_point(p, "domain corner") for p in corners)
            if any(a > b for a, b in zip(low, high)):
                raise ValueError("interior domain minimum must not exceed maximum")
            domains.append((low, high))
        if not any(_in_box(seed, box) for box in domains):
            raise ValueError("interior_seed is outside the declared interior_domains")
        for p in portals:
            if not any(_in_box(p, box) for box in domains):
                continue
            x, y, z = p
            if all(any(_in_box((x + dx, y + dy, z + dz), box) for box in domains)
                   for dx, dy, dz in _NEIGHBORS):
                raise ValueError(f"exterior portal {p} is strictly inside interior_domains")
            edge_portals.add(p)
        # A sparse site may declare a district-sized air box. Use the same
        # vertical escape shortcut as the inferred room when a voxel flood of
        # one box is much larger than a scan of the occupied scene.
        if any((hi[0]-lo[0]+1) * (hi[1]-lo[1]+1) * (hi[2]-lo[2]+1)
               > max(65536, 8 * len(blocks)) for lo, hi in domains):
            vertical_limits = {}
            for (x, y, z), state in blocks.items():
                if _architecture_shape(state) == "full":
                    _extent(vertical_limits, (x, z), y)
            for x, y, z in portals:
                _extent(vertical_limits, (x, z), y)
        portals -= edge_portals

    queue = deque([seed])
    visited = {seed}
    breaches = set()
    interior_volume = 1
    while queue:
        x, y, z = point = queue.popleft()
        # In a sparse, unannotated scene a distant object can extend the canvas
        # bounds by millions. An unobstructed vertical ray proves exposure
        # immediately; report the crossed face without flooding to that object.
        if vertical_limits is not None and _architecture_shape(blocks.get(point)) in {"air", "fluid"}:
            bottom, top = vertical_limits.get((x, z), (y + 1, y - 1))
            if y > top:
                breaches.add((x, _vertical_exit(x, y, z, 1, domains, bounds), z))
            if y < bottom:
                breaches.add((x, _vertical_exit(x, y, z, -1, domains, bounds), z))
            if y > top or y < bottom:
                return _exposure_report(method, interior_volume, breaches)
        for dx, dy, dz in _NEIGHBORS:
            q = (x + dx, y + dy, z + dz)
            if q in visited or q in portals:
                continue
            if point in edge_portals and not any(_in_box(q, box) for box in domains):
                continue
            shape = _architecture_shape(blocks.get(q))
            if shape == "full":
                continue
            visited.add(q)
            if not _in_box(q, bounds):
                breaches.add(q)
                continue
            inside = any(_in_box(q, box) for box in domains)
            if not inside and shape in {"air", "fluid", "unknown"}:
                breaches.add(q)
                continue
            if inside and shape in {"air", "clear_detail", "fluid"}:
                interior_volume += 1
            # A pane, stair or fitting outside the design volume can have opaque
            # backing. Traverse its cell to inspect the space behind/around it.
            queue.append(q)
    return _exposure_report(method, interior_volume, breaches)



def validate_terrain_fit(canvas: _Canvas, site, placements=None, *, max_cut_ratio=0.18) -> dict:
    """Audit reported terrain joins against the final canvas and the original survey.

    Surface disturbance measures excavation plus approach fill outside the
    footprint, per six blocks of original ground under each worked column.
    Footings and structural underbuild are reported separately from this ratio.
    """
    if __package__:
        from .terrain_adapter import _bearing, _DIRECTIONS, _soft_plant, load_terrain_site
    else:
        from terrain_adapter import _bearing, _DIRECTIONS, _soft_plant, load_terrain_site

    if not 0 <= max_cut_ratio <= 1:
        raise ValueError("max_cut_ratio must be between 0 and 1")
    site = load_terrain_site(site)
    reports = getattr(canvas, "_terrain_placements", ()) if placements is None else placements
    if isinstance(reports, dict):
        reports = [reports]
    issues, warnings, buildings, pier_runs = [], [], [], []

    def block(x, y, z):
        return canvas.blocks.get((x, y, z), "minecraft:air")

    def clear(x, y, z, door=False, headroom=4):
        for step in range(headroom):
            state = block(x, y + step, z)
            name, props = parse_blockstate(state)
            if name in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air") or _soft_plant(state):
                continue
            if door and name.endswith("_door") and props.get("half") == ("upper" if step else "lower"):
                continue
            return False
        return True

    for index, report in enumerate(reports):
        warnings.extend(report["warnings"])
        if report["kind"] == "building":
            floating = []
            for support in report["supports"]:
                x, z = support["cell"]
                underside = support["underside_y"]
                base = support["base_y"]
                if support["grounded"]:
                    base = min(base, site.ground_y(x, z))
                if (not _bearing(block(x, underside, z)) or
                        any(not _stair_bearing(block(x, y, z)) for y in range(base, underside))):
                    floating.append((x, z))
            if floating:
                issues.append({"placement": index, "issue": "floating_underside", "cells": floating})

            x, door_y, z = report["door_world"]
            floors = [(x, door_y - 1, z), *report["approach"]]
            dx, dz = _DIRECTIONS[report["door_facing"]]
            # A conventional door still has two leaves. The exterior approach
            # and the framed entries of architectural stairs require four cells.
            portal_height = 2 if block(x, door_y, z).partition("[")[0].endswith("_door") else 4
            blocked = (not report["approach_connected"] or not report["approach"]
                       or not clear(x, door_y, z, door=True, headroom=portal_height))
            for i, (px, y, pz) in enumerate(floors):
                if not _bearing(block(px, y, pz)):
                    blocked = True
                if i > 0:
                    sx, sy, sz = floors[i - 1]
                    step = (px - sx, pz - sz)
                    # A graded route can turn after its first landing at the door.
                    valid_step = (step in _DIRECTIONS.values() if i > 1 and
                                  report.get("approach_kind") == "graded" else step == (dx, dz))
                    if (not valid_step or abs(y - sy) > 1
                            or not clear(px, max(y, sy) + 1, pz)
                            or not clear(px, y + 1, pz)):
                        blocked = True
            if blocked:
                issues.append({"placement": index, "issue": "blocked_door_approach",
                               "door_world": report["door_world"]})
            if "stair_supports" in report:
                clearance = validate_staircase_clearance(canvas, report["stair_supports"], min_headroom=4)
                if not clearance["ok"]:
                    issues.append({"placement": index, "issue": "staircase_clearance",
                                   "stair_issues": clearance["issues"]})

            affected = set(map(tuple, report["footprint"]))
            affected.update((px, pz) for px, _, pz in report["approach"])
            ratio = (report["cut_blocks"] + report["surface_fill_blocks"]) / (6 * len(affected))
            if ratio > max_cut_ratio:
                issues.append({"placement": index, "issue": "excessive_terrain_disturbance",
                               "ratio": ratio, "limit": max_cut_ratio})
            buildings.append({"placement": index, "cut_blocks": report["cut_blocks"],
                              "fill_blocks": report["fill_blocks"], "disturbance_ratio": ratio})
        elif report["kind"] == "piers":
            top = report["top_y"]
            for pier_index, pier in enumerate(report["piers"]):
                depths = [site.water_depth(x, z) for x, z in pier["footprint"]]
                if report["mode"] == "free_standing_bridge" and max(depths) > 12:
                    issues.append({"placement": index, "pier": pier_index, "issue": "bridge_depth_exceeded"})
                    continue
                ungrounded = []
                beds = {(x, z): y for x, z, y in pier.get("bearing_beds", ())}
                for x, z in pier["footprint"]:
                    ground = site.ground_y(x, z)
                    base = ground - report["embed_depth"] if ground <= top else top
                    base = min(base, beds.get((x, z), base))
                    if any(not _stair_bearing(block(x, y, z)) for y in range(base, top + 1)):
                        ungrounded.append((x, z))
                if ungrounded:
                    issues.append({"placement": index, "pier": pier_index, "issue": "ungrounded_pier",
                                   "cells": ungrounded})
            for tie in report["tie_beams"]:
                if any(not _bearing(block(x, tie["y"], z)) for x, z in tie["cells"]):
                    issues.append({"placement": index, "issue": "interrupted_submerged_tie_beam",
                                   "y": tie["y"]})
            pier_runs.append({"placement": index, "piers": len(report["piers"]),
                              "tie_beams": len(report["tie_beams"])})
        else:
            raise ValueError(f"Unrecognized terrain placement kind {report['kind']!r}")

    if not buildings and not pier_runs:
        issues.append({"issue": "no_terrain_placements"})
    return {"ok": not issues, "issues": issues, "warnings": warnings,
            "buildings": buildings, "pier_runs": pier_runs}
