"""Height-based masonry color, recess shading and facade color measurements.

The two paint passes edit a VoxelCanvas or a sparse {(x, y, z): state} mapping
in place and return the number of changed positions. Bounds are inclusive.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections import defaultdict, deque
from collections.abc import Mapping
from functools import lru_cache

# Both skill folders can be loaded in one process, including by file path.
# Give standalone loads a local package so every import resolves to its own kit.
if __package__:
    from ._color_audit import audit_color_hierarchy
    from ._color_palette import BLOCK_COLORS, build_hue_shifted_gradient
    from .builder_core import WeatheringPalette
else:
    import sys
    from importlib import import_module
    from pathlib import Path
    from types import ModuleType

    _directory = Path(__file__).resolve().parent
    _package = "_mc_color_" + str(abs(hash(_directory)))
    if _package not in sys.modules:
        _bundle = ModuleType(_package)
        _bundle.__path__ = [str(_directory)]
        sys.modules[_package] = _bundle
    _palette = import_module("._color_palette", _package)
    BLOCK_COLORS = _palette.BLOCK_COLORS
    build_hue_shifted_gradient = _palette.build_hue_shifted_gradient
    WeatheringPalette = import_module(".builder_core", _package).WeatheringPalette
    audit_color_hierarchy = import_module("._color_audit", _package).audit_color_hierarchy

__all__ = ["BLOCK_COLORS", "build_hue_shifted_gradient", "apply_vertical_value_gradient",
           "apply_recess_ambient_occlusion", "audit_color_hierarchy"]

_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_AIR = {"air", "cave_air", "void_air", "light", "water", "lava"}
_THIN = ("_torch", "_button", "_carpet", "_sign", "_banner", "_sapling", "_rail",
         "_flower", "_coral_fan", "_pressure_plate", "_fence")
_DECOR = {"torch", "lantern", "soul_lantern", "end_rod", "chain", "iron_bars",
          "snow", "vine", "short_grass", "tall_grass", "fern", "dead_bush"}
_SPECIAL = ("glass", "leaves", "coral", "glow", "lantern", "froglight", "shroomlight",
            "redstone_lamp", "magma", "ice", "chest", "sculk", "candle", "sponge")
_SHAPES = ("_stairs", "_slab", "_wall", "_door", "_trapdoor", "_pane", "_fence_gate")
_FRAME = ("_pillar", "_log", "_wood", "_stem", "_hyphae", "bamboo_block")
_MASONRY = {"stone", "andesite", "diorite", "granite", "calcite", "tuff", "blackstone",
            "deepslate", "prismarine", "bricks", "quartz_block", "terracotta", "clay",
            "cobblestone", "sandstone", "basalt", "mud_bricks", "packed_mud"}


@lru_cache(maxsize=4096)
def _id(state):
    base = state.partition("[")[0]
    return base if ":" in base else "minecraft:" + base


@lru_cache(maxsize=4096)
def _barrier(state):
    name = _id(state).split(":", 1)[1]
    if name in _AIR or name in _DECOR or name.endswith(_THIN):
        return False
    return not ("open=true" in state and name.endswith(("_door", "_trapdoor", "_fence_gate")))


@lru_cache(maxsize=4096)
def _casts_shadow(state):
    return _barrier(state) and "glass" not in _id(state) and "ice" not in _id(state)


@lru_cache(maxsize=4096)
def _wall_material(state, preserve=True):
    bid = _id(state)
    if not bid.startswith("minecraft:"):
        return False
    name = bid.removeprefix("minecraft:")
    if not _barrier(state) or name.endswith(_SHAPES) or any(tag in name for tag in _SPECIAL):
        return False
    if name.endswith((*_FRAME, "_glazed_terracotta")) or name.startswith("chiseled_"):
        return not preserve
    if "[" in state:
        return False
    # Source walls may include ordinary masonry beyond the calibrated palette.
    if name in _MASONRY or name.endswith(("_bricks", "_stone", "_sandstone", "_terracotta",
                                          "_planks", "_concrete", "_wool", "_quartz",
                                          "_deepslate", "_blackstone", "_cobblestone",
                                          "_andesite", "_diorite", "_granite", "_tuff")):
        return True
    return BLOCK_COLORS.get(bid, {}).get("paintable", False)


def _bounds(bounds, blocks):
    if bounds is None:
        occupied = (p for p, state in blocks.items() if _id(state).split(":", 1)[1] not in _AIR)
        first = next(occupied, None)
        if first is None:
            return (0, 0, 0), (-1, -1, -1)
        low, high = first, first
        for point in occupied:
            low, high = tuple(map(min, low, point)), tuple(map(max, high, point))
        return low, high
    if isinstance(bounds, Mapping):
        bounds = bounds["min"], bounds["max"]
    if len(bounds) == 6:
        low, high = bounds[:3], bounds[3:]
    else:
        low, high = bounds
    if len(low) != 3 or len(high) != 3 or any(type(v) is not int for v in (*low, *high)):
        raise ValueError("bounds must contain two integer XYZ corners")
    return tuple(map(min, low, high)), tuple(map(max, low, high))


def _ramp(gradient):
    result = []
    for band in gradient:
        if isinstance(band, str):
            states = (band,)
        else:
            states = (band["primary"], *band.get("partners", ()))
        if any("[" in state or not BLOCK_COLORS.get(_id(state), {}).get(
                "paintable", _wall_material(state)) for state in states):
            raise ValueError(f"Expected opaque wall materials in gradient band {states!r}")
        result.append(tuple(dict.fromkeys(map(_id, states))))
    if not result:
        raise ValueError("gradient must contain at least one band")
    return result


class _Exterior:
    """Flood X-axis air spans. Unbounded spans reach daylight immediately.

    A sparse palace or an offset collection of modules never needs a dense
    bounding-box flood. Closed windows seal rooms but cast no masonry shadow.
    """

    def __init__(self, blocks):
        rows = defaultdict(list)
        for (x, y, z), state in blocks.items():
            if _barrier(state):
                rows[y, z].append(x)
        self.rows = {}
        for key, values in rows.items():
            values.sort()
            edges = [values[0]]
            for last, x in zip(values, values[1:]):
                if x > last + 1:
                    edges.extend((last + 1, x))
            edges.append(values[-1] + 1)
            self.rows[key] = edges
        self.known = {}

    def reaches(self, x, y, z):
        edges = self.rows.get((y, z), ())
        index = bisect_right(edges, x)
        if index % 2:
            return False
        if index == 0 or index == len(edges):
            return True
        first = (y, z, index)
        if first in self.known:
            return self.known[first]
        seen = {first}
        queue = deque([first])
        outside = False
        while queue and not outside:
            cy, cz, gap = queue.popleft()
            row = self.rows[cy, cz]
            left, right = row[gap - 1], row[gap]
            for ny, nz in ((cy - 1, cz), (cy + 1, cz), (cy, cz - 1), (cy, cz + 1)):
                other = self.rows.get((ny, nz), ())
                # Each air span intersects [left, right) exactly once.
                i = bisect_right(other, left)
                i += i % 2
                while i <= len(other) and (i == 0 or other[i - 1] < right):
                    adjacent = (ny, nz, i)
                    if i == 0 or i == len(other) or self.known.get(adjacent):
                        outside = True
                        break
                    if adjacent not in seen and adjacent not in self.known:
                        seen.add(adjacent)
                        queue.append(adjacent)
                    i += 2
                if outside:
                    break
        self.known.update(dict.fromkeys(seen, outside))
        return outside


def _inside(point, box):
    (x, y, z), ((x0, y0, z0), (x1, y1, z1)) = point, box
    return x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1


def _commit(grid, changes):
    if isinstance(grid, Mapping):
        grid.update(changes)
    else:
        for point, state in changes.items():
            grid.set_block(*point, state)
    return len(changes)


def _crossbar(blocks, x, y, z, bid, tangent):
    tx, ty, tz = tangent
    if _id(blocks.get((x, y, z), "air")) != bid:
        return False
    before = blocks.get((x - tx, y - ty, z - tz), "air")
    after = blocks.get((x + tx, y + ty, z + tz), "air")
    return _wall_material(before) and _id(before) == _id(after) != bid


def _frame(blocks, point, state, faces):
    """Protect narrow projected posts and contrasting continuous masonry ribs."""
    x, y, z = point
    bid = _id(state)
    if len(faces) >= 3:
        # The diagonal sections of a one-block octagonal skin can expose all
        # four cardinal faces. Recognize the wall continuing past this cell on
        # two opposing bearings. A fin attached to a flat wall has all its
        # neighbors behind it, while a detached post has none.
        neighbors = []
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if dx or dz:
                    other = blocks.get((x + dx, y, z + dz), "air")
                    if _wall_material(other) or "glass" in _id(other):
                        neighbors.append((dx, dz, _id(other)))
        if not any(ax * bx + az * bz < 0 and bid in (a, b)
                   for i, (ax, az, a) in enumerate(neighbors)
                   for bx, bz, b in neighbors[i + 1:]):
            return True
    for dx, dz in faces:
        # Tangent neighbors are coplanar with this facade. Check two adjacent
        # rows/columns as well so isolated weathering doesn't resemble joinery.
        for tangent, (ax, ay, az) in (((dz, 0, dx), (0, 1, 0)), ((0, 1, 0), (dz, 0, dx))):
            if (_crossbar(blocks, x, y, z, bid, tangent) and
                    any(_crossbar(blocks, x + ax * n, y + ay * n, z + az * n, bid, tangent)
                        for n in (-1, 1))):
                return True
    return False


def apply_vertical_value_gradient(grid, bounds, gradient, *, noise_amp=0.18, seed=0,
                                  target_blocks=None, preserve_structural=True):
    """Paint exposed wall faces from dark plinth to bright crown.

    noise_amp is a fraction of wall height, capped at one band of displacement.
    Zero uses the primary of the nearest height band. Optional target_blocks is
    a material ID or iterable of IDs. Disabling structural preservation admits
    full-cube posts and ribs. Partial shapes and glazing retain their geometry.
    """
    if not math.isfinite(noise_amp) or noise_amp < 0:
        raise ValueError("noise_amp must be finite and nonnegative")
    ramp = _ramp(gradient)
    blocks = grid if isinstance(grid, Mapping) else grid.blocks
    box = _bounds(bounds, blocks)
    if isinstance(target_blocks, str):
        target_blocks = (target_blocks,)
    targets = None if target_blocks is None else set(map(_id, target_blocks))
    exterior = _Exterior(blocks)
    low, high = box[0][1], box[1][1]
    warp = WeatheringPalette(seed, 5.0)
    grain = WeatheringPalette(seed + 1, 2.25)
    texture = WeatheringPalette(seed + 2, 3.3)
    changes = {}
    for point, state in blocks.items():
        if not _inside(point, box) or not _wall_material(state, preserve_structural):
            continue
        if targets is not None and _id(state) not in targets:
            continue
        x, y, z = point
        if not any(_barrier(blocks.get((x, yy, z), "air")) for yy in (y - 1, y + 1)):
            continue
        faces = [(dx, dz) for dx, dz in _SIDES if exterior.reaches(x + dx, y, z + dz)]
        if not faces or (preserve_structural and _frame(blocks, point, state, faces)):
            continue
        last = len(ramp) - 1
        level = (y - low) * last / max(high - low, 1)
        if noise_amp and low < y < high:
            wobble = .76 * warp.noise(x, y, z) + .24 * grain.noise(x, y, z)
            level += (2 * wobble - 1) * min(1.0, noise_amp * last)
        index = min(last, max(0, math.floor(level + .5)))
        band = ramp[index]
        next_state = band[0]
        if noise_amp and len(band) > 1:
            sample = texture.noise(x, y, z)
            if sample > .61:
                choice = min(len(band) - 2, int(grain.noise(x, y, z) * (len(band) - 1)))
                next_state = band[1 + choice]
        if _id(state) != next_state or "[" in state:
            changes[point] = next_state
    return _commit(grid, changes)


def _shadow(blocks, exterior, point, state, depth, bottom):
    x, y, z = point
    if exterior.reaches(x, y + 1, z):
        return False  # A whole-block substitution also changes the sky-lit cap.
    faces = [(dx, dz) for dx, dz in _SIDES if exterior.reaches(x + dx, y, z + dz)]
    if _frame(blocks, point, state, faces):
        return False
    if y > bottom and exterior.reaches(x, y - 1, z):
        return True  # Downward-facing underside of a lintel, vault or stair-step.
    for dx, dz in faces:
        fx, fz = x + dx, z + dz
        if any(_casts_shadow(blocks.get((fx, y + rise, fz), "air"))
               for rise in range(1, depth + 1)):
            return True
        # Inside corner. The perpendicular return must be attached to the wall
        # face: a detached diagonal block alone cannot form a window jamb.
        for tx, tz in ((dz, dx), (-dz, -dx)):
            if (_casts_shadow(blocks.get((fx + tx, y, fz + tz), "air")) and
                    _casts_shadow(blocks.get((x + tx, y, z + tz), "air"))):
                return True
    return False


@lru_cache(maxsize=2048)
def _auto_shadow(bid, steps):
    swatch = BLOCK_COLORS.get(bid)
    if swatch is None:
        return bid
    value = swatch["value"]
    goal = value - steps * .09
    candidates = []
    for other, sample in BLOCK_COLORS.items():
        if (not _wall_material(other) or sample["value"] > value - .025 or
                (sample["metal"] and not swatch["metal"])):
            continue
        same_family = swatch["family"] == sample["family"]
        hue_distance = abs((sample["hue"] - swatch["hue"] + 180) % 360 - 180) / 180
        score = (abs(sample["value"] - goal) + (.10 if not same_family else 0)
                 + .14 * hue_distance * min(sample["hsv"][1], swatch["hsv"][1])
                 + .08 * abs(sample["hsv"][1] - swatch["hsv"][1]))
        candidates.append((score, other))
    return min(candidates)[1] if candidates else bid


def apply_recess_ambient_occlusion(grid, bounds, *, overhang_depth=2, recess_darkening=1,
                                   gradient=None):
    """Lower exterior recesses by one or two ranks. Zero disables the pass.

    A supplied dark-to-light ramp constrains both source and replacement IDs.
    Without one, select a darker swatch near the source hue and material family.
    overhang_depth measures the reach below a projecting eave in blocks.
    """
    if type(overhang_depth) is not int or overhang_depth < 0:
        raise ValueError("overhang_depth must be a nonnegative integer")
    if type(recess_darkening) is not int or not 0 <= recess_darkening <= 2:
        raise ValueError("recess_darkening must be 0, 1 or 2")
    if not overhang_depth or not recess_darkening:
        return 0
    blocks = grid if isinstance(grid, Mapping) else grid.blocks
    box = _bounds(bounds, blocks)
    ramp = _ramp(gradient) if gradient is not None else None
    ranks = {}
    if ramp is not None:
        ranks = {state: i for i, band in enumerate(ramp) for state in band}
        ranks.update((band[0], i) for i, band in enumerate(ramp))
    exterior = _Exterior(blocks)
    bottom = min((y for (_, y, _), state in blocks.items() if _barrier(state)), default=0)
    changes = {}
    for point, state in blocks.items():
        if not _inside(point, box) or not _wall_material(state):
            continue
        bid = _id(state)
        if ramp is not None and ranks.get(bid, 0) == 0:
            continue
        if not _shadow(blocks, exterior, point, state, overhang_depth, bottom):
            continue
        if ramp is None:
            darker = _auto_shadow(bid, recess_darkening)
        else:
            index = max(0, ranks[bid] - recess_darkening)
            darker = next((option for option in ramp[index] if
                           BLOCK_COLORS.get(option, {}).get("value", -1) <
                           BLOCK_COLORS.get(bid, {}).get("value", 2)), bid)
        if darker != bid:
            changes[point] = darker
    return _commit(grid, changes)
