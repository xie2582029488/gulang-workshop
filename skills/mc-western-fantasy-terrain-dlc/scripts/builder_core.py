"""Sparse Minecraft block geometry and deterministic material weathering."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping
from functools import lru_cache

if __package__:
    from .version_compat import format_blockstate, parse_blockstate
else:
    from version_compat import format_blockstate, parse_blockstate


Point = tuple[int, int, int]
AIR = "minecraft:air"
_AIR_STATES = {AIR, "minecraft:cave_air", "minecraft:void_air"}
_CARDINAL = ("north", "east", "south", "west")
_SIGN_ROTATIONS = frozenset(str(i) for i in range(16))
_RAIL_SHAPES = {
    frozenset(pair): "_".join(pair) for pair in (
        ("north", "south"), ("east", "west"), ("north", "east"),
        ("north", "west"), ("south", "east"), ("south", "west"),
    )
}


@lru_cache(maxsize=8192)
def _canonical(state: str) -> str:
    # Keep invalid strings available to the validator with their original spelling.
    try:
        name, props = parse_blockstate(state)
    except ValueError:
        return state
    return format_blockstate(name, props)


def _turn_shape(shape: str, directions: dict[str, str], reflected: bool) -> str:
    if shape.startswith("ascending_"):
        direction = shape.removeprefix("ascending_")
        return "ascending_" + directions.get(direction, direction)
    pair = shape.split("_")
    if len(pair) == 2 and all(part in directions for part in pair):
        return _RAIL_SHAPES.get(frozenset(directions[part] for part in pair), shape)
    if reflected and shape in {"inner_left", "inner_right", "outer_left", "outer_right"}:
        curve, hand = pair
        return curve + ("_left" if hand == "right" else "_right")
    return shape


@lru_cache(maxsize=8192)
def _turn_state(state: str, turns: int, mirror: str) -> str:
    try:
        name, props = parse_blockstate(state)
    except ValueError:
        return state
    if not props:
        return state

    # Indexed clockwise starting at north. Both reflections reverse winding.
    directions = {}
    for i, direction in enumerate(_CARDINAL):
        if mirror == "x":
            i = -i
        elif mirror == "z":
            i = 2 - i
        directions[direction] = _CARDINAL[(i + turns) % 4]

    result = {}
    for key, value in props.items():
        if key == "facing":
            value = directions.get(value, value)
        elif key == "axis" and turns % 2 and value in ("x", "z"):
            value = "z" if value == "x" else "x"
        elif key == "rotation" and value in _SIGN_ROTATIONS:
            # Standing signs, heads and banners use 0=south, 4=west.
            angle = int(value)
            if mirror == "x":
                angle = -angle
            elif mirror == "z":
                angle = 8 - angle
            value = str((angle + 4 * turns) % 16)
        elif key == "shape":
            value = _turn_shape(value, directions, bool(mirror))
        elif key in ("hinge", "type") and mirror and value in ("left", "right"):
            value = "right" if value == "left" else "left"
        elif key == "orientation":
            # Jigsaw and crafter states name two perpendicular directions.
            value = "_".join(directions.get(part, part) for part in value.split("_"))
        # Fences, walls, vines and redstone encode direction in the property key.
        result[directions.get(key, key)] = value
    return format_blockstate(name, result)


class VoxelCanvas:
    """Integer block positions, +Y up, +X east and +Z south."""

    def __init__(self) -> None:
        self.blocks: dict[Point, str] = {}

    def set_block(self, x: int, y: int, z: int, state: str) -> None:
        state = _canonical(state)
        if state in _AIR_STATES:
            self.blocks.pop((x, y, z), None)
        else:
            self.blocks[x, y, z] = state

    def get_block(self, x: int, y: int, z: int) -> str:
        return self.blocks.get((x, y, z), AIR)

    def fill(self, start: Point, end: Point, state: str) -> None:
        """Fill the inclusive box between two corners, in either order."""
        x0, y0, z0 = start
        x1, y1, z1 = end
        xs = range(min(x0, x1), max(x0, x1) + 1)
        ys = range(min(y0, y1), max(y0, y1) + 1)
        zs = range(min(z0, z1), max(z0, z1) + 1)
        for x in xs:
            for y in ys:
                for z in zs:
                    self.set_block(x, y, z, state)

    def hollow_box(self, start: Point, end: Point, state: str) -> None:
        """Draw the six boundary faces, preserving existing blocks inside."""
        x0, y0, z0 = start
        x1, y1, z1 = end
        self.fill((x0, y0, z0), (x1, y0, z1), state)
        self.fill((x0, y1, z0), (x1, y1, z1), state)
        self.fill((x0, y0, z0), (x0, y1, z1), state)
        self.fill((x1, y0, z0), (x1, y1, z1), state)
        self.fill((x0, y0, z0), (x1, y1, z0), state)
        self.fill((x0, y0, z1), (x1, y1, z1), state)

    def line(self, start: Point, end: Point, state: str) -> None:
        """Draw a 26-connected 3-D line including both endpoints."""
        x0, y0, z0 = start
        dx, dy, dz = (b - a for a, b in zip(start, end))
        steps = max(abs(dx), abs(dy), abs(dz))
        if steps == 0:
            self.set_block(x0, y0, z0, state)
            return
        # Integer interpolation gives identical voxels in both travel directions.
        half = steps // 2
        for i in range(steps + 1):
            x = x0 + (i * dx + half) // steps
            y = y0 + (i * dy + half) // steps
            z = z0 + (i * dz + half) // steps
            self.set_block(x, y, z, state)

    def paste(self, other: VoxelCanvas, offset: Point = (0, 0, 0)) -> None:
        """Overlay the source's occupied positions. A canvas can paste itself."""
        dx, dy, dz = offset
        source = other.blocks.copy() if self.blocks is other.blocks else other.blocks
        for (x, y, z), state in source.items():
            self.set_block(x + dx, y + dy, z + dz, state)

    def bounds(self) -> tuple[Point, Point] | None:
        """Inclusive occupied bounds, or None for an empty canvas."""
        iterator = iter(self.blocks)
        first = next(iterator, None)
        if first is None:
            return None
        xmin, ymin, zmin = xmax, ymax, zmax = first
        for x, y, z in iterator:
            xmin, ymin, zmin = min(x, xmin), min(y, ymin), min(z, zmin)
            xmax, ymax, zmax = max(x, xmax), max(y, ymax), max(z, zmax)
        return (xmin, ymin, zmin), (xmax, ymax, zmax)

    def palette_counts(self) -> Counter[str]:
        return Counter(self.blocks.values())

    def rotate_y(self, steps: int = 1) -> VoxelCanvas:
        """Return a copy rotated clockwise around the origin in 90° steps."""
        turns = steps % 4
        result = VoxelCanvas()
        for (x, y, z), state in self.blocks.items():
            if turns == 1:
                x, z = -z, x
            elif turns == 2:
                x, z = -x, -z
            elif turns == 3:
                x, z = z, -x
            result.blocks[x, y, z] = _turn_state(state, turns, "") if turns else state
        return result

    def mirror_x(self) -> VoxelCanvas:
        """Reflect through x=0, producing an independent canvas."""
        result = VoxelCanvas()
        result.blocks = {(-x, y, z): _turn_state(state, 0, "x")
                         for (x, y, z), state in self.blocks.items()}
        return result

    def mirror_z(self) -> VoxelCanvas:
        """Reflect through z=0, producing an independent canvas."""
        result = VoxelCanvas()
        result.blocks = {(x, y, -z): _turn_state(state, 0, "z")
                         for (x, y, z), state in self.blocks.items()}
        return result


_MASK64 = (1 << 64) - 1


@lru_cache(maxsize=8192)
def _lattice_value(seed: int, x: int, y: int, z: int) -> float:
    # SplitMix64's finalizer, with distinct odd coordinate multipliers.
    bits = (seed + 0x9E3779B97F4A7C15 + x * 0x9E3779B185EBCA87
            + y * 0xC2B2AE3D27D4EB4F + z * 0x165667B19E3779F9) & _MASK64
    bits = ((bits ^ (bits >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
    bits = ((bits ^ (bits >> 27)) * 0x94D049BB133111EB) & _MASK64
    bits ^= bits >> 31
    return (bits >> 11) / (1 << 53)


def _lerp(a: float, b: float, factor: float) -> float:
    return a + (b - a) * factor


def _weight_sum(weights: Mapping[str, float]) -> float:
    if any(not math.isfinite(w) or w < 0 for w in weights.values()):
        raise ValueError("Material weights must be finite and nonnegative")
    total = sum(weights.values())
    if total <= 0 or not math.isfinite(total):
        raise ValueError("A palette must have a finite, positive total weight")
    return total


class WeatheringPalette:
    """Seeded smooth 3-D value noise and height-dependent material weights."""

    def __init__(self, seed: int = 0, scale: float = 8.0) -> None:
        """Scale is the lattice spacing in blocks. Larger values give larger patches."""
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("Weathering scale must be finite and positive")
        self.seed = seed
        self.scale = scale

    def noise(self, x: float, y: float, z: float) -> float:
        """Sample the same smooth field for any seed, scale and position."""
        coords = (x / self.scale, y / self.scale, z / self.scale)
        ix, iy, iz = (math.floor(v) for v in coords)
        fx, fy, fz = (v - math.floor(v) for v in coords)
        u, v, w = (f * f * (3 - 2 * f) for f in (fx, fy, fz))
        rows = []
        for dz in (0, 1):
            for dy in (0, 1):
                a = _lattice_value(self.seed, ix, iy + dy, iz + dz)
                b = _lattice_value(self.seed, ix + 1, iy + dy, iz + dz)
                rows.append(_lerp(a, b, u))
        return _lerp(_lerp(rows[0], rows[1], v), _lerp(rows[2], rows[3], v), w)

    def choose(self, x: float, y: float, z: float, weights: Mapping[str, float]) -> str:
        """Choose a state by thresholding noise against relative material weights."""
        sample = self.noise(x, y, z) * _weight_sum(weights)
        cumulative = 0.0
        ordered = sorted(state for state, weight in weights.items() if weight > 0)
        for state in ordered:
            cumulative += weights[state]
            if sample < cumulative:
                return state
        return ordered[-1]  # Protect the final bin against floating-point rounding.

    def gradient(
        self, x: float, y: float, z: float, low_weights: Mapping[str, float],
        high_weights: Mapping[str, float], min_y: float, max_y: float,
    ) -> str:
        """Interpolate normalized palettes by height, clamping beyond either end."""
        if max_y <= min_y:
            raise ValueError("max_y must be greater than min_y")
        low_total = _weight_sum(low_weights)
        high_total = _weight_sum(high_weights)
        fraction = min(1.0, max(0.0, (y - min_y) / (max_y - min_y)))
        weights = {
            state: _lerp(low_weights.get(state, 0) / low_total,
                         high_weights.get(state, 0) / high_total, fraction)
            for state in sorted(set(low_weights) | set(high_weights))
        }
        return self.choose(x, y, z, weights)
