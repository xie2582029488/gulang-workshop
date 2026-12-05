"""Generate deterministic natural Minecraft terrain and serialize its survey grids."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

if __package__:
    from .builder_core import VoxelCanvas
else:
    from builder_core import VoxelCanvas

Cell = tuple[int, int]
CARDINAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
ARCHETYPES = (
    "river_valley", "coastal_headland", "mountain_gorge",
    "highland_ridge", "tiered_hill", "marsh_delta", "river_promontory",
)
SURFACES = ("water", "shore", "meadow", "hillside", "cliff", "ridge", "summit")
CLIMATES = ("temperate", "cold", "dry")
WET_ARCHETYPES = {"river_valley", "coastal_headland", "mountain_gorge", "marsh_delta", "river_promontory"}
SCHEMA_VERSION = 1


@dataclass
class TerrainSite:
    archetype: str
    width: int
    depth: int
    seed: int
    water_y: int | None
    canvas: VoxelCanvas
    height_field: dict[Cell, int]
    surface_kind: dict[Cell, str]
    slope_field: dict[Cell, float]
    backfill_solid: bool = False
    vegetation: bool = True
    climate: str = "temperate"
    _handoff: dict = field(default_factory=dict, repr=False)

    @property
    def min_y(self) -> int:
        return min(self.height_field.values()) - 4

    def ground_y(self, x: int, z: int) -> int:
        return self.height_field[x, z]

    def water_depth(self, x: int, z: int) -> int:
        ground = self.ground_y(x, z)
        return 0 if self.water_y is None else max(0, self.water_y - ground)

    def is_water(self, x: int, z: int) -> bool:
        return self.water_depth(x, z) > 0

    def slope(self, x: int, z: int) -> float:
        return self.slope_field[x, z]

    def to_manifest_dict(self) -> dict:
        def rows(grid: dict) -> list:
            return [[grid[x, z] for x in range(self.width)] for z in range(self.depth)]

        return {
            "schema_version": SCHEMA_VERSION,
            "archetype": self.archetype,
            "width": self.width,
            "depth": self.depth,
            "seed": self.seed,
            "water_y": self.water_y,
            "min_y": self.min_y,
            "backfill_solid": self.backfill_solid,
            "vegetation": self.vegetation,
            "climate": self.climate,
            "height_grid": rows(self.height_field),
            "surface_grid": rows(self.surface_kind),
            "slope_grid": rows(self.slope_field),
            **self._handoff,
        }

    def save_manifest(self, path: str | Path) -> Path:
        return _write_manifest(path, self.to_manifest_dict())

    @classmethod
    def load_manifest(cls, path: str | Path) -> TerrainSite:
        """Read all survey grids and reconstruct the generated voxel canvas."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or type(data.get("schema_version")) is not int:
            raise ValueError("Expected a terrain manifest object with an integer schema_version")
        if data["schema_version"] != SCHEMA_VERSION:
            raise ValueError(f"Unsupported terrain schema_version {data['schema_version']}")
        try:
            archetype, width, depth, seed, water_y, solid, vegetation, climate = (
                data[key] for key in (
                    "archetype", "width", "depth", "seed", "water_y",
                    "backfill_solid", "vegetation", "climate",
                )
            )
            _validate_options(archetype, width, depth, seed, water_y, solid, vegetation, climate)

            def read_grid(key: str, valid) -> dict:
                rows = data[key]
                if (not isinstance(rows, list) or len(rows) != depth
                        or any(not isinstance(row, list) or len(row) != width for row in rows)):
                    raise ValueError(f"{key} must contain {depth} rows of width {width}")
                if any(not valid(value) for row in rows for value in row):
                    raise ValueError(f"Invalid value in {key}")
                return {(x, z): value for z, row in enumerate(rows) for x, value in enumerate(row)}

            heights = read_grid("height_grid", lambda value: type(value) is int)
            surface = read_grid("surface_grid", lambda value: value in SURFACES)
            slopes = read_grid(
                "slope_grid",
                lambda value: type(value) in (int, float) and 0 <= value < math.inf,
            )
            site = cls(archetype, width, depth, seed, water_y, VoxelCanvas(), heights, surface,
                       slopes, solid, vegetation, climate)
            if type(data.get("min_y")) is not int or data["min_y"] != site.min_y:
                raise ValueError("min_y must equal the lowest ground elevation minus four")
            if any((kind == "water") != site.is_water(*cell) for cell, kind in surface.items()):
                raise ValueError("surface_grid water cells must agree with height_grid and water_y")
        except KeyError as error:
            raise ValueError(f"Missing manifest field {error.args[0]!r}") from error
        terrain_fields = site.to_manifest_dict().keys()
        site._handoff = {key: value for key, value in data.items() if key not in terrain_fields}
        _render(site)
        return site


def _stage_manifest(target: Path, data: dict) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=target.parent,
                                prefix=".site-", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
    except BaseException:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise
    return temporary


def _write_manifest(path: str | Path, data: dict) -> Path:
    target = Path(path)
    temporary = _stage_manifest(target, data)
    try:
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _validate_options(archetype, width, depth, seed, water_y, backfill_solid, vegetation, climate):
    if archetype not in ARCHETYPES:
        raise ValueError(f"Unknown terrain archetype {archetype!r}. Choose from {ARCHETYPES}")
    if any(type(size) is not int or size < 1 for size in (width, depth)):
        raise ValueError("width and depth must be positive integers")
    if type(seed) is not int or (water_y is not None and type(water_y) is not int):
        raise ValueError("seed must be an integer and water_y must be an integer or None")
    if type(backfill_solid) is not bool or type(vegetation) is not bool:
        raise ValueError("backfill_solid and vegetation must be booleans")
    if climate not in CLIMATES:
        raise ValueError(f"Unknown climate {climate!r}. Choose from {CLIMATES}")


@lru_cache(maxsize=32768)
def _value(seed: int, x: int, z: int) -> float:
    bits = (seed * 0x9E3779B9 ^ x * 0x85EBCA77 ^ z * 0xC2B2AE3D) & 0xFFFFFFFF
    bits = ((bits ^ (bits >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
    bits = ((bits ^ (bits >> 15)) * 0x846CA68B) & 0xFFFFFFFF
    return (bits ^ (bits >> 16)) / 4294967295


def _smooth(amount: float) -> float:
    amount = max(0.0, min(1.0, amount))
    return amount * amount * (3 - 2 * amount)


def _noise(seed: int, x: float, z: float) -> float:
    ix, iz = math.floor(x), math.floor(z)
    a, b = _smooth(x - ix), _smooth(z - iz)
    near = _value(seed, ix, iz) * (1 - a) + _value(seed, ix + 1, iz) * a
    far = _value(seed, ix, iz + 1) * (1 - a) + _value(seed, ix + 1, iz + 1) * a
    return (near * (1 - b) + far * b) * 2 - 1


def _relief(archetype: str, seed: int, u: float, v: float) -> float:
    x = u + 0.085 * _noise(seed + 1, u * 3, v * 3)
    z = v + 0.085 * _noise(seed + 2, u * 3, v * 3)
    rolling = (_noise(seed + 3, x * 4, z * 4)
               + 0.45 * _noise(seed + 4, x * 9, z * 9)
               + 0.19 * _noise(seed + 5, x * 21, z * 21))
    ridged = (1 - abs(_noise(seed + 6, x * 6, z * 6))) ** 2
    channel = 0.50 + 0.105 * math.sin(v * 7.5 + _value(seed, 0, 0) * 6)
    distance = abs(u - channel)
    if archetype == "river_promontory":
        # A rocky spur on the inside of a river bend.  Its steep eastern nose
        # falls to a narrow shelf; the long southern shoulder grades into town lots.
        bend = math.exp(-((v - 0.37) / 0.21) ** 2)
        river = 0.55 + 0.14 * bend + 0.025 * math.sin(v * 8 + rolling * 0.3)
        half_width = 0.092 - 0.041 * math.exp(-((v - 0.63) / 0.105) ** 2)
        shore = abs(u - river) - half_width
        if shore < 0:
            return -8.5 * _smooth(-shore / (half_width * 0.86))
        bank = _smooth((shore - 0.014) / 0.064)
        if u > river:
            return bank * (2 + 2 * rolling + 7 * _smooth(shore / 0.35))
        terraces = 5 * _smooth(shore / 0.19) + 3 * _smooth(shore / 0.36)
        radius = math.hypot((u - 0.345) / 0.236, (v - 0.34) / 0.335)
        radius += 0.033 * rolling + 0.017 * math.sin(v * 24)
        south = _smooth((v - 0.36) / 0.34)
        crag = 27 * _smooth((1.03 - radius) / (0.27 + 0.65 * south))
        # A broad descending shoulder provides a continuous natural walk off
        # the summit even where the short sides of the crag are sheer.
        shoulder = (27 * _smooth((v - 0.05) / 0.24) * (1 - _smooth((v - 0.35) / 0.57))
                    * _smooth((0.27 - abs(u - 0.32)) / 0.18))
        crag = max(crag, shoulder)
        return bank * (2.8 + rolling * 1.7 + terraces + crag)
    if archetype == "river_valley":
        edge = 0.063 + 0.019 * _noise(seed + 7, 0, v * 5)
        banks = _smooth((distance - edge) / 0.06)
        upland = _smooth((distance - 0.16) / 0.35)
        bed = -8 + 8 * _smooth(distance / edge)
        return bed + banks * (4 + rolling * 4) + upland * (20 + rolling * 11 + 6 * ridged)
    if archetype == "mountain_gorge":
        wall = _smooth((distance - 0.041) / 0.12)
        table = _smooth((distance - 0.24) / 0.23)
        return (-17 + 8 * _smooth(distance / 0.055) + wall * (32 + ridged * 2.5)
                + table * (17 + rolling * 7 + 7 * ridged))
    if archetype == "coastal_headland":
        nose = math.exp(-((v - 0.56) / 0.17) ** 2)
        cove = math.exp(-((v - 0.25) / 0.15) ** 2)
        coast = u - (0.29 + 0.27 * nose - 0.10 * cove
                     + 0.036 * _noise(seed + 7, 0, v * 7))
        offshore = -23 * _smooth(-coast / 0.28)
        cliff = _smooth((coast - 0.018) / (0.10 + 0.18 * cove))
        inland = _smooth((coast - 0.09) / 0.2)
        return offshore + 15 * coast + cliff * (10 + 18 * nose + 8 * ridged) + inland * rolling * 9
    if archetype == "highland_ridge":
        crest = 1 - _smooth(abs(u - 0.48 - 0.11 * math.sin(7 * z)) / 0.38)
        saddle = 0.66 + 0.34 * (0.5 + 0.5 * math.cos(14 * z))
        return 10 + rolling * 5 + crest * (38 * saddle + 15 * ridged + rolling * 10)
    if archetype == "tiered_hill":
        radius = math.hypot((x - 0.48) * 1.08, (z - 0.52) * 0.86) + rolling * 0.027
        benches = (8 * _smooth((0.46 - radius) / 0.085)
                   + 10 * _smooth((0.34 - radius) / 0.082)
                   + 12 * _smooth((0.21 - radius) / 0.083))
        return 4 + benches + rolling * 3 + 4 * ridged * _smooth((0.18 - radius) / 0.16)
    branch_a = abs(u - channel + 0.28 * _smooth(v))
    branch_b = abs(u - channel - 0.29 * _smooth(v))
    distributary = min(branch_a, branch_b, distance + 0.01)
    bed = 7 * (1 - _smooth(distributary / (0.058 + 0.024 * v)))
    levees = _smooth((distributary - 0.03) / 0.10)
    estuary = 7 * _smooth((v - 0.79) / 0.21)
    return 1.5 + 4 * levees + rolling * 2.6 - bed - estuary


def generate_natural_terrain(
    archetype: str, *, width: int = 160, depth: int = 160, seed: int = 0,
    water_y: int | None = None, backfill_solid: bool = False,
    vegetation: bool = True, climate: str = "temperate",
) -> TerrainSite:
    """Build the landform, survey grids and sparse natural block canvas."""
    _validate_options(archetype, width, depth, seed, water_y, backfill_solid, vegetation, climate)
    if water_y is None and archetype in WET_ARCHETYPES:
        water_y = 62
    datum = 62 if water_y is None else water_y
    scale = max(0.45, min(2.0, min(width, depth) / 128))
    heights = {
        (x, z): datum + round(scale * _relief(archetype, seed, x / max(1, width - 1),
                                              z / max(1, depth - 1)))
        for z in range(depth) for x in range(width)
    }
    site = TerrainSite(archetype, width, depth, seed, water_y, VoxelCanvas(),
                       heights, {}, {}, backfill_solid, vegetation, climate)
    dry = sorted(y for y in heights.values() if water_y is None or y >= water_y)
    ridge = dry[int((len(dry) - 1) * 0.76)] if dry else datum + 10
    summit = dry[int((len(dry) - 1) * 0.94)] if dry else datum + 15
    for (x, z), height in heights.items():
        left, right = max(0, x - 2), min(width - 1, x + 2)
        near, far = max(0, z - 2), min(depth - 1, z + 2)
        dx = (heights[right, z] - heights[left, z]) / max(1, right - left)
        dz = (heights[x, far] - heights[x, near]) / max(1, far - near)
        slope = round(math.hypot(dx, dz), 4)
        site.slope_field[x, z] = slope
        if water_y is not None and height < water_y:
            kind = "water"
        elif slope > 0.9:
            kind = "cliff"
        elif water_y is not None and height <= water_y + 2 and any(
            heights.get((x + dx, z + dz), height) < water_y
            for dx, dz in (*CARDINAL, (2, 0), (-2, 0), (0, 2), (0, -2))
        ):
            kind = "shore"
        elif height >= max(summit, datum + 9):
            kind = "summit"
        elif height >= max(ridge, datum + 6):
            kind = "ridge"
        else:
            kind = "hillside" if slope > 0.25 else "meadow"
        site.surface_kind[x, z] = kind
    _render(site)
    return site


def _render(site: TerrainSite) -> None:
    heights, width, depth = site.height_field, site.width, site.depth
    seed, base, water_y = site.seed, site.min_y, site.water_y
    datum = 62 if water_y is None else water_y
    set_block = site.canvas.set_block
    strata = ("stone", "stone", "andesite", "stone", "tuff", "deepslate")
    for (x, z), height in heights.items():
        kind = site.surface_kind[x, z]
        neighbor_heights = [heights.get((x + dx, z + dz), height) for dx, dz in CARDINAL]
        minimum = min(height, *neighbor_heights)
        thickness = 2 + int(_value(seed + 19, x, z) > 0.65)
        bottom = max(base, min(height - thickness + 1, minimum))
        perimeter = x in (0, width - 1) or z in (0, depth - 1)
        if perimeter or site.backfill_solid:
            bottom = base
        scree = max(neighbor_heights) >= height + 2 and _value(seed + 20, x, z) > 0.23
        sediment = _noise(seed + 21, x / 11, z / 11)
        if kind in ("water", "shore"):
            if site.archetype == "marsh_delta" and sediment > -0.3:
                cap = subsoil = "mud"
            else:
                cap = subsoil = "sand" if sediment > -0.1 and not scree else "gravel"
        elif scree:
            cap, subsoil = ("cobblestone" if sediment > 0 else "gravel"), "andesite"
        elif kind == "cliff" or site.slope(x, z) > 0.65:
            cap = subsoil = None
        else:
            cap, subsoil = "grass_block", "dirt"
            if site.vegetation and sediment > 0.38 and site.climate != "dry":
                cap = "moss_block"
        if subsoil in ("sand", "gravel"):
            bottom = min(bottom, height - 2)
        tilt = math.floor(0.16 * x - 0.09 * z + 2.5 * sediment)
        for y in range(bottom, height + 1):
            rock = strata[((y + tilt) // 4) % len(strata)]
            if rock == "deepslate" and y >= datum + 5:
                rock = "andesite"
            material = (cap if y == height else subsoil if y >= height - 1 else None) or rock
            set_block(x, y, z, "minecraft:" + material)
        if bottom > base:
            set_block(x, base, z, "minecraft:stone")
        if water_y is not None and kind == "water":
            for y in range(height + 1, water_y + 1):
                set_block(x, y, z, "minecraft:water[level=0]")
    if site.vegetation:
        _plant(site)


def _plant(site: TerrainSite) -> None:
    seed = site.seed
    canvas = site.canvas
    for (x, z), height in site.height_field.items():
        if site.surface_kind[x, z] not in ("meadow", "hillside", "ridge", "summit"):
            continue
        if canvas.get_block(x, height, z) not in ("minecraft:grass_block", "minecraft:moss_block"):
            continue
        cover = _noise(seed + 31, x / 18, z / 18)
        if _value(seed + 32, x, z) < (0.035 if site.climate == "dry" else 0.11):
            canvas.set_block(x, height + 1, z, "minecraft:short_grass")
        if (not (3 <= x < site.width - 3 and 3 <= z < site.depth - 3)
                or site.slope(x, z) > 0.58):
            continue
        tile_x, tile_z = x // 7, z // 7
        if (x % 7 != 2 + int(_value(seed + 33, tile_x, tile_z) * 3)
                or z % 7 != 2 + int(_value(seed + 34, tile_x, tile_z) * 3)):
            continue
        if cover < (0.43 if site.climate == "dry" else 0.04):
            continue
        spruce = (site.climate == "cold" or site.archetype in ("mountain_gorge", "highland_ridge")
                  or (site.climate == "temperate" and cover > 0.49))
        wood = "spruce" if spruce else "oak"
        tree_height = (6 if spruce else 4) + int(_value(seed + 35, x, z) * 2)
        top = height + tree_height
        for y in range(height + 1, top + 1):
            canvas.set_block(x, y, z, f"minecraft:{wood}_log[axis=y]")
        layers = ((-3, 2), (-2, 1), (-1, 2), (0, 1), (1, 0)) if spruce else (
            (-1, 2), (0, 2), (1, 1), (2, 0),
        )
        leaves = f"minecraft:{wood}_leaves[distance=1,persistent=true,waterlogged=false]"
        for dy, radius in layers:
            for dx in range(-radius, radius + 1):
                for dz in range(-radius, radius + 1):
                    if abs(dx) + abs(dz) > radius + 1:
                        continue
                    point = (x + dx, top + dy, z + dz)
                    if canvas.get_block(*point) in ("minecraft:air", "minecraft:short_grass"):
                        canvas.set_block(*point, leaves)
