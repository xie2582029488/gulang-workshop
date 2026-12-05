"""Classify surveyed parcels, plan street-facing clusters and seat them on live terrain."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from os import PathLike
from pathlib import Path
from random import Random
from types import MappingProxyType

if __package__:
    from .cluster_layout import plan_cluster_layout
    from .parcel_zoning import classify_parcel_zoning
    from .terrain_fusion import fuse_building_to_terrain
    from .version_compat import parse_blockstate
    from .validator import _stair_bearing
else:
    from cluster_layout import plan_cluster_layout
    from parcel_zoning import classify_parcel_zoning
    from terrain_fusion import fuse_building_to_terrain
    from version_compat import parse_blockstate
    from validator import _stair_bearing


_DIRECTIONS = {"north": (0, -1), "east": (1, 0), "south": (0, 1), "west": (-1, 0)}
_OPPOSITE = {"north": "south", "east": "west", "south": "north", "west": "east"}
_SURVEY_FIELDS = (
    "style", "survey_seed", "slope_counts", "slope_class_grid", "buildable_grid", "hero_site",
    "vistas", "crossings", "waterfront_bastion_lines", "harbor_sites", "road_nodes", "roads", "parcels",
)
_MATERIALS = {
    "foundation": "minecraft:stone_bricks",
    "contact": "minecraft:andesite",
    "curb": "minecraft:cobblestone",
    "tread": "minecraft:stone_brick_stairs",
    "stilt": "minecraft:spruce_log[axis=y]",
    "caisson": "minecraft:cobbled_deepslate",
    "tidal": "minecraft:mossy_stone_bricks",
    "tie": "minecraft:stone_bricks",
}
_AIR = "minecraft:air"
_OPEN = {_AIR, "minecraft:cave_air", "minecraft:void_air", "minecraft:water",
         "minecraft:flowing_water", "minecraft:bubble_column", "minecraft:lava",
         "minecraft:flowing_lava"}
_FOLIAGE = {"short_grass", "tall_grass", "fern", "large_fern", "dead_bush", "snow",
            "dandelion", "poppy"}


def _freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class TerrainView:
    """Read-only survey data. No terrain blocks are generated on manifest load."""

    ground_y: Callable[[int, int], int]
    water_y: int | None
    slope: Callable[[int, int], float]
    survey_plan: Mapping

    def water_depth(self, x: int, z: int) -> int:
        ground = self.ground_y(x, z)
        return 0 if self.water_y is None else max(0, self.water_y - ground)


def load_terrain_site(manifest_or_site) -> TerrainView:
    """Read a schema-v1 manifest path or mapping, or adapt a live TerrainSite."""
    if isinstance(manifest_or_site, TerrainView):
        return manifest_or_site
    if isinstance(manifest_or_site, (str, PathLike)):
        data = json.loads(Path(manifest_or_site).read_text(encoding="utf-8"))
    elif isinstance(manifest_or_site, Mapping):
        data = manifest_or_site
    else:
        site = manifest_or_site
        plan = getattr(site, "survey_plan", None)
        if plan is None:
            handoff = getattr(site, "_handoff", {})
            plan = {key: handoff[key] for key in _SURVEY_FIELDS if key in handoff}
        return TerrainView(site.ground_y, site.water_y, site.slope, _freeze(plan))

    if not isinstance(data, Mapping) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Expected a Terrain DLC schema_version 1 manifest")
    try:
        width, depth, water = data["width"], data["depth"], data["water_y"]
        if (type(width) is not int or type(depth) is not int or min(width, depth) < 1
                or (water is not None and type(water) is not int)):
            raise ValueError("Invalid terrain dimensions or water_y")

        def grid(key, valid):
            rows = data[key]
            if (not isinstance(rows, (list, tuple)) or len(rows) != depth
                    or any(not isinstance(row, (list, tuple)) or len(row) != width for row in rows)
                    or any(not valid(value) for row in rows for value in row)):
                raise ValueError(f"Invalid {key} for {width}x{depth} terrain")
            rows = tuple(map(tuple, rows))

            def lookup(x, z):
                if not (0 <= x < width and 0 <= z < depth):
                    raise KeyError((x, z))
                return rows[z][x]

            return lookup

        ground = grid("height_grid", lambda y: type(y) is int)
        slope = grid("slope_grid", lambda s: type(s) in (int, float) and 0 <= s < float("inf"))
    except KeyError as error:
        raise ValueError(f"Missing terrain manifest field {error.args[0]!r}") from error
    return TerrainView(ground, water, slope, _freeze(
        {key: data[key] for key in _SURVEY_FIELDS if key in data}
    ))


def _material_picker(palette, seed):
    roles = {**_MATERIALS, **(palette or {})}
    rng = Random(seed)

    def pick(role):
        choice = roles[role]
        if isinstance(choice, str):
            return choice
        return rng.choices(tuple(choice), tuple(choice.values()))[0]

    return pick


def _block_id(state):
    return state.partition("[")[0]


def _soft_plant(state):
    return _block_id(state).partition(":")[2] in _FOLIAGE


def _plant(state):
    path = _block_id(state).partition(":")[2]
    return path in _FOLIAGE or path.endswith(("_leaves", "_sapling", "_flower"))


def _bearing(state):
    name = _block_id(state)
    return (name not in _OPEN and not _plant(state) and name not in {"minecraft:chain", "minecraft:light"}
            and not name.endswith(("_door", "_fence", "_wall", "_pane", "torch", "lantern", "rail")))


def _column_beds(canvas, grades):
    """Find actual bearing beds, including the bottom layer beneath a hollow DLC shell."""
    beds = dict(grades)
    for (x, y, z), state in canvas.blocks.items():
        cell = x, z
        if cell in beds and y < beds[cell] and _stair_bearing(state):
            beds[cell] = y
    return beds


def _threshold(blocks, footprint, floor, facing):
    dx, dz = _DIRECTIONS[facing]
    doors = []
    for (x, y, z), state in blocks.items():
        if y != floor + 1 or not _block_id(state).endswith("_door"):
            continue
        _, props = parse_blockstate(state)
        if props.get("half", "lower") == "lower":
            # Door state direction can differ from the exterior of the facade.
            # Favor the requested facing when it agrees, then the outermost door.
            doors.append((props.get("facing") == facing, x * dx + z * dz, x, z))
    if doors:
        _, _, x, z = max(doors)
        return x, z
    edge = max(x * dx + z * dz for x, z in footprint)
    frontal = sorted((x, z) for x, z in footprint if x * dx + z * dz == edge)
    return frontal[len(frontal) // 2]


def _stair_entry_facing(module):
    x, y, z = module.stair_ports["entry"]
    nx, _, nz = module.stair_route[1]

    def outward(face):
        dx, dz = _DIRECTIONS[face]
        # A curved route may start by moving sideways on its own entry apron.
        outside = all((x + dx, y + dy, z + dz) not in module.stair_supports for dy in (-1, 0, 1))
        return outside, (x - nx) * dx + (z - nz) * dz
    return max(_DIRECTIONS, key=outward)


def _approach(site, door, facing, floor, module):
    """Follow a straight surveyed approach with at most one block of rise per tread."""
    dx, dz = _DIRECTIONS[facing]
    path = []
    previous = floor
    for step in range(1, 13):
        x, z = door[0] + dx * step, door[1] + dz * step
        try:
            ground = site.ground_y(x, z)
        except KeyError:
            break
        level = max(previous - 1, min(previous + 1, ground))
        if step == 1 and ground < floor:
            level = floor
        clearance = max(level, previous)
        if any((x, y, z) in module and not _soft_plant(module[x, y, z])
               for y in range(level + 1, clearance + 5)):
            level = previous
        if any((x, y, z) in module and not _soft_plant(module[x, y, z])
               for y in range(level + 1, level + 5)):
            break
        path.append((x, level, z))
        if ground == level and site.water_depth(x, z) == 0:
            return path, True
        previous = level
    return path, False


def place_adapted_building(
    host_canvas, building_canvas, site, anchor, *, local_floor_y=0, door_facing=None,
    max_cut_depth=4, skirt_style="stepped_masonry", palette=None, seed=0,
) -> dict:
    """Place a module on surveyed grade without changing its orientation.

    A two-coordinate anchor translates the module origin in X/Z. A DLC [x,y,z]
    anchor aligns the selected threshold in X/Z; its Y is resampled. Floor Y
    is the supporting block coordinate, and door_world is the lower door cell.
    Architectural stairs use their entry support, outward-facing apron and
    swept-volume placement, returning named ports and routes in host coordinates.
    """
    if skirt_style not in ("stepped_masonry", "arcade_underbuild", "stilts"):
        raise ValueError(f"Unknown skirt_style {skirt_style!r}")
    is_stair = hasattr(building_canvas, "stair_supports")
    if is_stair:
        tx, local_floor_y, tz = building_canvas.stair_ports["entry"]
    if door_facing is None:
        door_facing = _stair_entry_facing(building_canvas) if is_stair else "south"
    if door_facing not in _DIRECTIONS or type(max_cut_depth) is not int or max_cut_depth < 0:
        raise ValueError("Expected a cardinal door_facing and a nonnegative max_cut_depth")
    if len(anchor) not in (2, 3) or any(type(value) is not int for value in anchor):
        raise ValueError("Expected an integer (x,z) offset or [x,y,z] survey anchor")
    site = load_terrain_site(site)
    pick = _material_picker(palette, seed)
    footprint = {}
    for (x, y, z), state in building_canvas.blocks.items():
        if is_stair or (y <= local_floor_y and _bearing(state)):
            footprint[x, z] = min(y, footprint.get((x, z), y))
    if not footprint:
        raise ValueError("Building needs supporting blocks at or below local_floor_y")
    if not is_stair:
        tx, tz = _threshold(building_canvas.blocks, footprint, local_floor_y, door_facing)
    if len(anchor) == 2:
        dx, dz = anchor
    else:
        x, _, z = anchor
        dx, dz = x - tx, z - tz
    door = tx + dx, tz + dz
    floor = site.ground_y(*door)
    dy = floor - local_floor_y
    module = {(x + dx, y + dy, z + dz): state for (x, y, z), state in building_canvas.blocks.items()}
    bottoms = {(x + dx, z + dz): y + dy for (x, z), y in footprint.items()}
    grades = {cell: site.ground_y(*cell) for cell in bottoms}
    path, connected = _approach(site, door, door_facing, floor, module)
    path_cells = {(x, z) for x, _, z in path}
    bed_grades = dict(grades)
    bed_grades.update((cell, site.ground_y(*cell)) for cell in path_cells)
    beds = _column_beds(host_canvas, bed_grades)
    perimeter = {cell for cell in bottoms if any(
        (cell[0] + sx, cell[1] + sz) not in bottoms for sx, sz in _DIRECTIONS.values()
    )}
    edits = {}
    cut = set()
    fill = set()
    surface_fill = set()
    max_cut = 0

    def excavate(x, z, limit):
        nonlocal max_cut
        ground = site.ground_y(x, z)
        max_cut = max(max_cut, ground - limit)
        for y in range(limit + 1, ground + 1):
            point = (x, y, z)
            if _bearing(host_canvas.get_block(*point)):
                cut.add(point)
                edits[point] = _AIR

    def build(point, state, *, surface=False):
        if not _bearing(edits.get(point, host_canvas.get_block(*point))):
            fill.add(point)
            if surface:
                surface_fill.add(point)
        edits[point] = state

    lower = min(x for x, _ in bottoms), min(z for _, z in bottoms)
    upper = max(x for x, _ in bottoms), max(z for _, z in bottoms)
    axis = int(upper[1] - lower[1] > upper[0] - lower[0])
    supports = []
    axis_neighbors = ((-1, 0), (1, 0)) if axis == 0 else ((0, -1), (0, 1))
    for (x, z), bottom in sorted(bottoms.items()):
        ground = grades[x, z]
        if is_stair:
            # The stair placer computes its own bearings and leaves the bank and well intact.
            continue
        excavate(x, z, floor)
        index = (x, z)[axis]
        phase = (index - lower[axis]) % 4
        is_post = (phase == 0 or index == upper[axis]
                   or any((x + sx, z + sz) not in bottoms for sx, sz in axis_neighbors))
        uneven_header = any(bottoms.get((x + sx, z + sz), bottom) != bottom
                            for sx, sz in axis_neighbors)
        grounded = (skirt_style == "stepped_masonry" or is_post or uneven_header
                    or bottom - ground <= 2)
        if grounded:
            low = min(ground - 2, bottom - 1)
        else:
            header = 1 if skirt_style == "stilts" else (1 if phase == 2 else 2)
            low = bottom - header
        for y in range(low, bottom):
            role = "contact" if y <= ground else "foundation"
            if role == "foundation" and skirt_style == "stilts" and grounded:
                role = "stilt"
            build((x, y, z), pick(role))
        if grounded:
            for y in range(beds[x, z], low):
                if not _stair_bearing(host_canvas.get_block(x, y, z)):
                    build((x, y, z), pick("foundation"))
            low = min(low, beds[x, z])
        supports.append({"cell": (x, z), "underside_y": bottom, "grounded": grounded, "base_y": low})

    for i, (x, level, z) in enumerate(path):
        ground = site.ground_y(x, z)
        excavate(x, z, level)
        previous = floor if i == 0 else path[i - 1][1]
        following = path[i + 1][1] if i + 1 < len(path) else level
        # The survey gives the surface height, not overhangs above the path.
        for y in range(level + 1, max(level, previous) + 5):
            point = (x, y, z)
            state = host_canvas.get_block(*point)
            if state != _AIR:
                if _bearing(state):
                    cut.add(point)
                edits[point] = _AIR
        for y in range(beds[x, z], min(ground + 1, level)):
            if not _stair_bearing(host_canvas.get_block(x, y, z)):
                build((x, y, z), pick("foundation"))
        for y in range(ground + 1, level):
            build((x, y, z), pick("foundation"), surface=(x, z) not in bottoms)
        point = (x, level, z)
        if (level > min(previous, following) and level <= max(previous, following)
                and point not in module):
            facing = door_facing if level > previous else _OPPOSITE[door_facing]
            tread = _block_id(pick("tread"))
            build(point, f"{tread}[facing={facing},half=bottom,shape=straight,waterlogged=false]",
                  surface=(x, z) not in bottoms)
        elif level > ground and point not in module:
            build(point, pick("foundation"), surface=(x, z) not in bottoms)
        if (x, z) not in bottoms:
            supports.append({"cell": (x, z), "underside_y": level, "grounded": True,
                             "base_y": min(level, beds[x, z])})

    # A single returned course retains exposed cut edges. An occasional stone
    # at the toe replaces the surface material without changing its grade.
    edges = {}
    approach_levels = {(x, z): y for x, y, z in path}
    for x, z in sorted(path_cells if is_stair else perimeter | path_cells):
        adjacent_floor = approach_levels.get((x, z), floor)
        for sx, sz in _DIRECTIONS.values():
            cell = x + sx, z + sz
            if cell not in bottoms and cell not in path_cells:
                edges[cell] = min(adjacent_floor, edges.get(cell, adjacent_floor))
    for (x, z), level in edges.items():
        try:
            ground = site.ground_y(x, z)
        except KeyError:
            continue
        if site.water_depth(x, z):
            continue
        if ground > level:
            point = (x, level + 1, z)
            if _bearing(host_canvas.get_block(*point)):
                edits[point] = pick("curb")
        elif ground == level - 1 and (x + z + seed) % 3 == 0:
            point = (x, ground, z)
            if _bearing(host_canvas.get_block(*point)):
                edits[point] = pick("contact")

    for point, state in host_canvas.blocks.items():
        x, y, z = point
        if (((not is_stair and (x, z) in bottoms) or (x, z) in path_cells)
                and (_plant(state) or _block_id(state).endswith("_log"))):
            if y > site.ground_y(x, z) and point not in edits:
                edits[point] = _AIR
    for point, state in edits.items():
        host_canvas.set_block(*point, state)
    if is_stair:
        if __package__:
            from .fantasy_kit import paste_architectural_staircase
        else:
            from fantasy_kit import paste_architectural_staircase
        for x, y, z in building_canvas.stair_supports:
            grade = grades[x + dx, z + dz]
            max_cut = max(max_cut, grade - (y + dy))
            for h in range(1, 5):
                point = (x + dx, y + dy + h, z + dz)
                if _bearing(host_canvas.get_block(*point)):
                    cut.add(point)
        placed = paste_architectural_staircase(host_canvas, building_canvas, (dx, dy, dz),
                                                foundation_y=min(beds.values()))
    else:
        host_canvas.paste(building_canvas, (dx, dy, dz))

    warnings = []
    if max_cut > max_cut_depth:
        warnings.append(f"Cut depth {max_cut} exceeds max_cut_depth {max_cut_depth}")
    if not connected:
        warnings.append("Door approach does not reach surveyed dry grade")
    report = {
        "kind": "building", "world_floor_y": floor, "anchor": tuple(anchor),
        "footprint": sorted(bottoms), "door_world": (door[0], floor + 1, door[1]),
        "door_facing": door_facing, "approach": path, "approach_connected": connected,
        "supports": supports, "cut_blocks": len(cut), "fill_blocks": len(fill),
        "surface_fill_blocks": len(surface_fill), "max_cut_observed": max_cut,
        "warnings": warnings,
    }
    if is_stair:
        report.update(placed)
        report["stair_supports"] = sorted(placed["stair_supports"])
        report["stair_footings"] = []
        for (x, z), (bed, toe) in sorted(placed["stair_footings"].items()):
            report["stair_footings"].append((x, z, bed, toe))
            supports.append({"cell": (x, z), "underside_y": toe,
                             "grounded": True, "base_y": bed})
        report["fill_blocks"] += placed["seated_blocks"]
    _record_placement(host_canvas, report)
    return report


def _record_placement(canvas, report):
    if not hasattr(canvas, "_terrain_placements"):
        canvas._terrain_placements = []
    canvas._terrain_placements.append(report)


def _pier_cells(footprint):
    if isinstance(footprint, Mapping):
        if "cells" in footprint:
            footprint = footprint["cells"]
        elif "rect" in footprint:
            footprint = footprint["rect"]
        else:
            footprint = footprint["anchor"]
    footprint = tuple(footprint)
    if not footprint:
        raise ValueError("A pier footprint cannot be empty")
    if all(type(value) is int for value in footprint):
        if len(footprint) == 4:
            x0, z0, x1, z1 = footprint
            return {(x, z) for x in range(min(x0, x1), max(x0, x1) + 1)
                    for z in range(min(z0, z1), max(z0, z1) + 1)}
        if len(footprint) in (2, 3):
            return {(footprint[0], footprint[-1])}
        raise ValueError("Expected an X/Z cell, survey anchor, or four-coordinate rectangle")
    cells = {tuple(cell) for cell in footprint}
    if any(len(cell) != 2 or any(type(value) is not int for value in cell) for cell in cells):
        raise ValueError("Expected a pier footprint of integer (x,z) cells")
    return cells


def _pier_path(start, end):
    """Trace a face-connected horizontal course between two pier shafts."""
    x, z = start
    dx, dz = end[0] - x, end[1] - z
    steps = max(abs(dx), abs(dz))
    yield x, z
    for i in range(1, steps + 1):
        nx, nz = start[0] + round(i * dx / steps), start[1] + round(i * dz / steps)
        if nx != x and nz != z:
            yield nx, z
        yield nx, nz
        x, z = nx, nz


def extend_piers_to_terrain(
    host_canvas, pier_footprints, site, *, top_y, mode="shore_fortified_arcade",
    waterline_weathering=True, tie_beam_depth=8, add_cutwaters=True, embed_depth=2,
    palette=None, seed=0,
) -> dict:
    """Extend ordered pier footprints continuously from their own bed to top_y."""
    if mode not in ("shore_fortified_arcade", "free_standing_bridge"):
        raise ValueError(f"Unknown pier mode {mode!r}")
    if any(type(value) is not int for value in (top_y, embed_depth, tie_beam_depth)) or min(
        embed_depth, tie_beam_depth
    ) < 0:
        raise ValueError("Expected integer top_y and nonnegative embed/tie depths")
    site = load_terrain_site(site)
    pick = _material_picker(palette, seed)
    water = site.water_y
    piers, warnings, ties = [], [], []
    specs = []
    for spec in pier_footprints:
        if isinstance(spec, Mapping) and spec.get("shore_facing") not in (None, *_DIRECTIONS):
            raise ValueError("Expected a cardinal shore_facing")
        cells = _pier_cells(spec)
        grades = {cell: site.ground_y(*cell) for cell in cells}
        depth = max(site.water_depth(*cell) for cell in cells)
        sum_x, sum_z = map(sum, zip(*cells))
        center = min(cells, key=lambda cell: (
            (cell[0] * len(cells) - sum_x) ** 2 + (cell[1] * len(cells) - sum_z) ** 2, cell,
        ))
        specs.append((spec, cells, grades, depth, center))

    reserved = {cell for _, cells, _, _, _ in specs for cell in cells}
    beds = _column_beds(host_canvas, {cell: grade for _, _, grades, _, _ in specs
                                      for cell, grade in grades.items()})
    shafts = set()
    for index, (_, cells, grades, depth, center) in enumerate(specs):
        record = {"center": center, "footprint": sorted(cells), "max_water_depth": depth,
                  "columns": [], "status": "grounded"}
        piers.append(record)
        if mode == "free_standing_bridge" and depth > 12:
            record["status"] = "depth_exceeded"
            warnings.append(f"Pier {index + 1} exceeds the 12-block bridge depth limit ({depth})")
            continue
        if top_y < min(grades.values()):
            record["status"] = "on_grade"
        for (x, z), ground in sorted(grades.items()):
            if ground > top_y:
                continue
            base = ground - embed_depth
            record["columns"].append((x, z, base))
            shafts.add((x, z))
            # Preserve solid seabed below the specified embed depth. Bridge
            # any enclosed cavity directly beneath the shaft to its native bed.
            bed = min(base, beds[x, z])
            if bed < base:
                record.setdefault("bearing_beds", []).append((x, z, bed))
                for y in range(bed, base):
                    if not _stair_bearing(host_canvas.get_block(x, y, z)):
                        host_canvas.set_block(x, y, z, pick("caisson"))
            for y in range(base, top_y + 1):
                role = "caisson" if y <= ground + 1 else "foundation"
                if waterline_weathering and water is not None and water - 2 <= y <= water + 1:
                    role = "tidal"
                host_canvas.set_block(x, y, z, pick(role))

    for record, (spec, cells, grades, depth, center) in zip(piers, specs):
        if record["status"] != "grounded" or not depth:
            continue
        collar = {(x + dx, z + dz) for x, z in cells for dx in (-1, 0, 1)
                  for dz in (-1, 0, 1)} - reserved
        for x, z in sorted(collar):
            try:
                ground = site.ground_y(x, z)
            except KeyError:
                continue
            if ground >= min(water, top_y):
                continue
            bearing_grade = max(grades[px, pz] for px, pz in cells
                                if abs(px - x) <= 1 and abs(pz - z) <= 1)
            collar_top = min(top_y, water, max(ground, bearing_grade) + 1)
            for y in range(ground - min(1, embed_depth), collar_top + 1):
                host_canvas.set_block(x, y, z, pick("caisson"))
        if not add_cutwaters:
            continue
        facing = spec.get("shore_facing") if isinstance(spec, Mapping) else None
        if facing is None and isinstance(spec, Mapping) and "land_anchor" in spec:
            lx, lz = _pier_cells(spec["land_anchor"]).pop()
            facing = max(_DIRECTIONS, key=lambda name: sum(a * b for a, b in zip(
                _DIRECTIONS[name], (center[0] - lx, center[1] - lz)
            )))
        if facing is None:
            def depth_ahead(direction):
                dx, dz = direction
                try:
                    return site.water_depth(center[0] + dx, center[1] + dz)
                except KeyError:
                    return -1
            dx, dz = max(_DIRECTIONS.values(), key=depth_ahead)
        else:
            dx, dz = _DIRECTIONS[facing]
        edge = max(cells, key=lambda cell: (
            cell[0] * dx + cell[1] * dz,
            -abs((cell[0] - center[0]) * dz - (cell[1] - center[1]) * dx), cell,
        ))
        for distance in (1, 2):
            x, z = edge[0] + dx * distance, edge[1] + dz * distance
            try:
                ground = site.ground_y(x, z)
            except KeyError:
                break
            if (x, z) in reserved or ground >= water:
                break
            for y in range(ground + 1, min(top_y, water + 2 - 2 * distance) + 1):
                role = "tidal" if waterline_weathering and y >= water - 2 else "caisson"
                host_canvas.set_block(x, y, z, pick(role))

    for left, right in zip(piers, piers[1:]):
        if (water is None or any(p["status"] != "grounded" for p in (left, right))
                or min(p["max_water_depth"] for p in (left, right)) <= tie_beam_depth):
            continue
        route = list(_pier_path(left["center"], right["center"]))
        highest_bed = max(site.ground_y(x, z) for x, z in route)
        y = max(min(water - 3, top_y), highest_bed + 1)
        if y >= water or y > top_y:
            continue
        for x, z in route:
            if (x, z) not in shafts:
                host_canvas.set_block(x, y, z, pick("tie"))
        ties.append({"y": y, "cells": route})

    report = {"kind": "piers", "mode": mode, "top_y": top_y, "embed_depth": embed_depth,
              "piers": piers, "tie_beams": ties, "warnings": warnings}
    _record_placement(host_canvas, report)
    return report
