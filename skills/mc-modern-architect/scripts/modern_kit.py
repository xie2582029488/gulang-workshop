"""Modern Minecraft architecture in block coordinates (+X east, +Y up, +Z south)."""

from __future__ import annotations

import json
import random
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

if __package__:
    from .builder_core import AIR, VoxelCanvas
    from .version_compat import format_blockstate, parse_blockstate
else:
    from builder_core import AIR, VoxelCanvas
    from version_compat import format_blockstate, parse_blockstate


_PALETTES = Path(__file__).resolve().parent.parent / "assets" / "palettes"


@lru_cache(maxsize=5)
def _preset(name: str) -> dict[str, str]:
    with (_PALETTES / (name + ".json")).open(encoding="utf-8") as stream:
        return json.load(stream)["fittings"]


def _palette(palette=None, default: str = "minimalist_white") -> dict[str, str]:
    """Resolve a bundled name, JSON path, preset document or partial slot overrides."""
    slots = _preset(default).copy()
    if palette is None:
        return slots
    if isinstance(palette, (str, Path)):
        path = Path(palette)
        if isinstance(palette, str) and path.name == palette and not path.suffix:
            if not (_PALETTES / (palette + ".json")).is_file():
                raise ValueError(f"Unknown modern palette {palette!r}")
            palette = _preset(palette)
        else:
            with path.open(encoding="utf-8-sig") as stream:
                palette = json.load(stream)
    if not isinstance(palette, Mapping):
        raise ValueError("Expected a modern palette name, JSON path or mapping")
    values = palette.get("fittings", palette)
    if not isinstance(values, Mapping):
        raise ValueError("Palette fittings must map slot names to block states")
    for key, state in values.items():
        if key not in slots:
            raise ValueError(f"Unknown modern palette slot {key!r}")
        slots[key] = format_blockstate(*parse_blockstate(state))
    return slots


def _state(block: str, **properties) -> str:
    name, original = parse_blockstate(block)
    for key, value in properties.items():
        original[key] = str(value).lower() if isinstance(value, bool) else str(value)
    return format_blockstate(name, original)


def _size(name: str, value: int, minimum: int, maximum: int | None = None) -> int:
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        limits = f"from {minimum} to {maximum}" if maximum is not None else f"of at least {minimum}"
        raise ValueError(f"{name} must be an integer {limits}")
    return value


def light_upper_void(canvas: VoxelCanvas, lower: tuple[int, int, int],
                upper: tuple[int, int, int]) -> None:
    """Light the upper air in one interior volume without replacing fittings or skylights."""
    x0, y0, z0 = lower
    x1, y1, z1 = upper
    dx, dy, dz = x1 - x0 + 1, y1 - y0 + 1, z1 - z0 + 1
    if min(dx, dy, dz) <= 0:
        return
    if len(canvas.blocks) <= 10_000 or dy < 6:
        if dx * dy * dz <= 10_000:
            return
        # Piers or mezzanines can take the free volume below the nominal box volume.
        air = 0
        for y in range(y1, y0 - 1, -1):
            for x in range(x0, x1 + 1):
                air += sum((x, y, z) not in canvas.blocks for z in range(z0, z1 + 1))
                if air > 10_000:
                    break
            if air > 10_000:
                break
        if air <= 10_000:
            return
    # Centre the grid in each bay. The top layer sits one block below the ceiling.
    def centres(start: int, length: int) -> range:
        count = (length + 7) // 8
        return range(start + (length - 1 - (count - 1) * 8) // 2, start + length, 8)

    for y in range(y1 - min(1, dy - 1), y0 + (dy - 1) // 2 - 1, -6):
        for x in centres(x0, dx):
            for z in centres(z0, dz):
                if (x, y, z) not in canvas.blocks:
                    canvas.set_block(x, y, z, "minecraft:light[level=14]")


def _residence_door(c, x, floor, z, facing="south", hinge="left"):
    for dy, half in ((1, "lower"), (2, "upper")):
        c.set_block(x, floor + dy, z, _state("dark_oak_door", facing=facing,
                    half=half, hinge=hinge, open=False, powered=False))


def _residence_bed(c, x, floor, head_z, color):
    for part, dz in (("head", 0), ("foot", 1)):
        c.set_block(x, floor + 1, head_z + dz, _state(color + "_bed",
                    facing="north", part=part, occupied=False))


def _residence_rail(c, points, y, material):
    points = set(points)
    connect = {"west": (-1, 0), "east": (1, 0), "north": (0, -1), "south": (0, 1)}
    for x, z in points:
        state = material
        if "_pane" in material or "iron_bars" in material or "_fence" in material:
            sides = {key: (x + dx, z + dz) in points or
                     c.get_block(x + dx, y, z + dz) != AIR
                     for key, (dx, dz) in connect.items()}
            state = _state(material, **sides)
        c.set_block(x, y, z, state)


def _residence_seating(c, x, floor, z, length):
    c.fill((x, floor + 1, z), (x + length - 1, floor + 1, z),
           _state("smooth_quartz_stairs", facing="north"))
    c.fill((x, floor + 1, z + 2), (x + length - 1, floor + 1, z + 2),
           _state("smooth_stone_slab", type="bottom"))


def _residence_board(p):
    wood = p["wood"]
    return _state(wood, axis="x") if "axis=" in wood else wood


def _villa_facades(c, x0, x1, n, s, floor, p):
    """Continuous glazing behind independent piers and the header."""
    for z in (n, s):
        c.fill((x0, floor + 1, z), (x1, floor + 4, z), p["glass"])
        c.fill((x0, floor + 5, z), (x1, floor + 5, z), _residence_board(p))
        for x in range(x0, x1 + 1, 6):
            c.fill((x, floor + 1, z), (x, floor + 4, z), p["trim"])
    for x in (x0, x1):
        c.fill((x, floor + 1, n), (x, floor + 5, s), p["wall"])
        for z in range(n + 2, s - 2, 5):
            c.fill((x, floor + 2, z), (x, floor + 4, min(s - 2, z + 3)), p["glass"])


def _villa_stair(c, width, floor, p):
    x0 = width // 2 - 5
    top = floor + 6
    c.fill((x0, top, 6), (x0 + 5, top, 7), AIR)
    for i in range(6):
        y = floor + i + 1
        c.fill((x0 + i, y, 6), (x0 + i, y, 7),
               _state("smooth_quartz_stairs", facing="east"))
        if i:
            c.set_block(x0 + i, y - 1, 6, p["wood"])
    for z in (5, 8):
        _residence_rail(c, [(x, z) for x in range(x0, x0 + 6)], top + 1, p["rail"])


def build_modern_villa(width=40, depth=30, floors=2, *, palette=None, seed=0):
    """South-facing pool villa on a complete lot. Floors stand at y=1+6*i.

    The recessed entrance is at (8,2,3*depth//5). The gallery stair rises
    east from x=width//2-5 at z=6..7. Every upper floor has a usable terrace.
    """
    _size("width", width, 30)
    _size("depth", depth, 24)
    _size("floors", floors, 2, 4)
    p = _palette(palette, default="minimalist_white")
    c = VoxelCanvas()
    rng = random.Random(seed)
    rear, front = 3, depth * 3 // 5
    west, east = 3, width - 7
    upper_west = min(max(9, width // 4), width // 2 - 7)
    upper_east = width - 5
    deck_west, deck_east, deck_s = upper_west - 1, width - 3, front + 2
    pool_x, pool_n, pool_e, pool_s = width // 2, front + 4, width - 4, depth - 3

    # The pool shell has a bottom under every source and a continuous coping.
    c.fill((0, 0, 0), (width - 1, 0, depth - 1), p["soil"])
    c.fill((west - 1, 1, rear - 1), (deck_east, 1, front + 3), p["paving"])
    c.fill((west, 1, rear), (east, 1, front), p["floor"])
    c.fill((pool_x - 2, 1, pool_n - 1), (pool_e + 1, 1, pool_s + 1), _residence_board(p))
    c.fill((pool_x, 1, pool_n), (pool_e, 1, pool_s), p["trim"])
    c.fill((pool_x + 1, 0, pool_n + 1), (pool_e - 1, 0, pool_s - 1), "prismarine_bricks")
    c.fill((pool_x + 1, 1, pool_n + 1), (pool_e - 1, 1, pool_s - 1), p["water"])
    for x in range(pool_x + 2, pool_e, 5):
        c.set_block(x, 0, pool_n + 1, p["light"])
    c.fill((7, 0, front + 4), (10, 0, depth - 1), p["paving"])
    c.fill((7, 1, front + 4), (10, 1, front + 4), _state("smooth_quartz_stairs", facing="north"))

    _villa_facades(c, west, east, rear, front, 1, p)
    c.fill((west, 2, front), (6, 6, front), p["wall"])
    for dx in (0, 1):
        _residence_door(c, 8 + dx, 1, front, hinge=("right", "left")[dx])
    _residence_door(c, east - 3, 1, front)
    # Ground pavilion roof and warm ceiling. The roof is also the west terrace.
    c.fill((west - 1, 7, rear - 1), (east + 1, 7, front + 1), p["structure"])
    c.fill((west, 7, rear), (east, 7, front), _residence_board(p))
    for x in (west, east - 2):
        c.fill((x, 2, rear + 1), (x, 6, rear + 1), p["structure"])
    c.fill((west, 2, rear + 1), (west + 5, 4, rear + 1), "bookshelf")
    c.fill((east - 6, 2, rear + 1), (east - 1, 2, rear + 1), p["wood"])
    c.set_block(east - 3, 2, rear + 1, "smoker[facing=south]")
    c.set_block(east - 2, 2, rear + 1, "water_cauldron[level=3]")
    c.fill((east - 6, 3, rear + 1), (east - 4, 3, rear + 1), "smooth_stone_slab[type=bottom]")
    _residence_seating(c, west + 2, 1, front - 5, 3)
    c.fill((east - 6, 2, front - 6), (east - 6, 2, front - 4), p["wood"])
    for dz in (-6, -4):
        c.set_block(east - 5, 2, front + dz, "oak_stairs[facing=east]")
    for x in (west + 3, east - 3):
        c.set_block(x, 7, front - 4, p["light"])
    # The larger first-floor tray cantilevers east and toward the pool.
    for level in range(1, floors):
        y = 1 + 6 * level
        c.fill((deck_west, y, rear - 1), (deck_east, y, deck_s), p["structure"])
        c.fill((deck_west + 1, y, rear), (deck_east - 1, y, deck_s - 1), p["floor"])
        c.fill((upper_west, y, front), (deck_east - 1, y, deck_s - 1), _residence_board(p))
        c.fill((deck_west, y - 1, front + 1), (deck_east - 1, y - 1, deck_s - 1), _residence_board(p))
        c.fill((east + 1, y - 1, rear), (deck_east - 1, y - 1, front), _residence_board(p))
        for x in range(deck_west + 2, deck_east - 1, 7):
            c.set_block(x, y - 1, deck_s - 1, p["light"])
        _villa_facades(c, upper_west, upper_east, rear, front - 1, y, p)
        _residence_door(c, width - 11, y, front - 1)
        # A narrow opaque bedroom wing sits behind the open sleeping gallery.
        cut = max(width // 2 + 3, upper_east - 8)
        c.fill((cut, y + 1, rear + 1), (cut, y + 4, front - 2), p["wall"])
        c.fill((cut, y + 1, rear + 5), (cut, y + 3, rear + 6), AIR)
        _residence_bed(c, upper_east - 2, y, rear + 2, "white")
        _residence_bed(c, upper_east - 3, y, rear + 2, "white")
        c.set_block(upper_east - 1, y + 1, rear + 2, p["wood"])
        c.set_block(upper_east - 1, y + 2, rear + 2, "lantern[hanging=false]")
        # A timber privacy screen sits ahead of the recessed glass, with gaps.
        for x in range(upper_west + 1, min(cut - 1, upper_west + 6), 2):
            c.fill((x, y + 1, front), (x, y + 5, front), p["wood"])
        guard = [(x, deck_s) for x in range(deck_west, deck_east + 1)]
        guard += [(x, z) for x in (deck_west, deck_east) for z in range(front - 1, deck_s)]
        guard += [(deck_east, z) for z in range(rear, front - 1)]
        if level == 1:
            guard += [(west - 1, z) for z in range(rear - 1, front + 2)]
            guard += [(x, z) for z in (rear - 1, front + 1) for x in range(west, deck_west)]
        else:
            guard += [(deck_west, z) for z in range(rear - 1, front - 1)]
        _residence_rail(c, guard, y + 1, p["rail"])
        c.fill((deck_west + 1, y + 1, deck_s - 1), (deck_west + 3, y + 1, deck_s - 1), p["curb"])
        c.fill((deck_west + 1, y + 2, deck_s - 1), (deck_west + 3, y + 2, deck_s - 1), p["leaves"])
        if level == 1:
            c.fill((upper_west, y + 1, front - 4), (upper_west, y + 2, front - 4), AIR)
        light_upper_void(c, (upper_west + 1, y + 1, rear + 1), (cut - 1, y + 4, front - 2))
    roof = 1 + 6 * floors
    c.fill((deck_west, roof, rear - 1), (deck_east, roof, deck_s), p["structure"])
    c.fill((deck_west + 1, roof, rear), (deck_east - 1, roof, deck_s - 1), p["ceiling"])
    c.fill((deck_west + 1, roof - 1, front), (deck_east - 1, roof - 1, deck_s - 1), _residence_board(p))
    for x in range(deck_west + 2, deck_east, 7):
        c.set_block(x, roof - 1, front + 1, p["light"])
    # A short rooftop plant screen leaves the horizontal roofline predominant.
    c.fill((upper_east - 5, roof + 1, rear + 1), (upper_east - 1, roof + 1, rear + 3), p["metal"])
    for x in (upper_east - 4, upper_east - 2):
        c.set_block(x, roof + 2, rear + 2, "polished_blackstone_slab[type=bottom]")
    # Cast after plates so that stair openings survive every overlay.
    for level in range(floors - 1):
        _villa_stair(c, width, 1 + 6 * level, p)
    light_upper_void(c, (west + 1, 2, rear + 1), (east - 1, 5, front - 1))
    for x, z in ((3, depth - 5), (width - 3, 2)):
        height = rng.randint(4, 5)
        c.fill((x, 1, z), (x, height, z), "stripped_oak_log[axis=y]")
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if abs(dx) + abs(dz) <= 3:
                    c.set_block(x + dx, height, z + dz, p["leaves"])
                    if abs(dx) + abs(dz) <= 2:
                        c.set_block(x + dx, height + 1, z + dz, p["leaves"])
    return c


def _apartment_balcony(c, p, left, right, floor, front, projection, planted):
    last_z = front + projection
    c.fill((left, floor, front + 1), (right, floor, last_z), p["trim"])
    c.fill((left + 1, floor, front + 1), (right - 1, floor, last_z - 1), p["wood"])
    guard = [(x, last_z) for x in range(left, right + 1)]
    guard += [(x, z) for x in (left, right) for z in range(front + 1, last_z)]
    _residence_rail(c, guard, floor + 1, p["rail"])
    if planted:
        c.set_block(left, floor + 1, last_z, p["curb"])
        c.set_block(left, floor + 2, last_z, p["leaves"])


def _apartment_rooms(c, p, left, right, core, front, floor, level, seed):
    mid = (left + core) // 2
    # Northern gallery, two independently lockable homes and common stairs.
    c.fill((left + 1, floor + 1, 6), (core - 1, floor + 4, 6), p["wall"])
    c.fill((mid, floor + 1, 7), (mid, floor + 4, front - 1), p["wall"])
    c.fill((core, floor + 1, 6), (core, floor + 4, front - 1), p["wall"])
    for i, (a, b) in enumerate(((left, mid), (mid, core))):
        centre = (a + b) // 2
        _residence_door(c, centre, floor, 6, "north")
        _residence_door(c, centre, floor, front)
        projection = 4 if (level + i) % 2 else 2
        _apartment_balcony(c, p, a + 1, b - 1, floor, front, projection, projection == 4)
        color = ("light_gray", "white", "cyan")[(seed + level + i) % 3]
        _residence_bed(c, a + 1, floor, 8, color)
        c.set_block(b - 1, floor + 1, 7, "barrel[facing=south]")
        c.set_block(b - 2, floor + 1, 7, "smoker[facing=south]")
        c.set_block(b - 1, floor + 2, 7, "smooth_stone_slab[type=bottom]")
        c.set_block(b - 1, floor + 1, front - 2, "oak_stairs[facing=east]")
        c.set_block(b - 2, floor + 1, front - 2, "smooth_quartz_slab[type=bottom]")
        c.set_block(centre, floor + 5, front - 3, p["light"])
        light_upper_void(c, (a + 1, floor + 1, 7), (b - 1, floor + 4, front - 1))
    c.set_block(right - 2, floor + 4, 3, p["light"])


def _apartment_stair(c, width, floor, p):
    x = width - 7
    top = floor + 5
    c.fill((x, top, 6), (x + 1, top, 10), AIR)
    for i in range(5):
        y, z = floor + i + 1, 10 - i
        c.fill((x, y, z), (x + 1, y, z), "polished_andesite_stairs[facing=north]")
        if i:
            c.set_block(x + 1, y - 1, z, p["structure"])
    for edge in (x - 1, x + 2):
        _residence_rail(c, [(edge, z) for z in range(6, 11)], top + 1, p["rail"])


def build_modern_apartment_block(width=36, depth=26, floors=5, *, palette=None, seed=0):
    """A shop and separate residential lobby beneath two homes per floor.

    The south shopfront at z=depth-8 has entrances at x=8 and width-7.
    The residential flight climbs north in a double-width bay ending at z=5.
    Opposite bay depths alternate up the facade, keeping every balcony usable.
    """
    _size("width", width, 28)
    _size("depth", depth, 22)
    _size("floors", floors, 2, 16)
    p = _palette(palette, default="minimalist_white")
    c = VoxelCanvas()
    left, right = 3, width - 4
    core, front = right - 7, depth - 7
    mid = (left + core) // 2
    street = front - 1
    c.fill((0, 0, 0), (width - 1, 0, depth - 1), p["paving"])
    c.fill((0, 0, depth - 1), (width - 1, 0, depth - 1), p["curb"])
    c.fill((left, 0, 2), (right, 0, street), p["floor"])
    # Continuous column-to-column plates carry the projecting balcony beams.
    for level in range(1, floors + 1):
        y = level * 5
        c.fill((left - 1, y, 1), (right + 1, y, front + 1), p["trim"])
        c.fill((left, y, 2), (right, y, front), p["floor"])
    # Deep retail reveal, solid rear service wall and side display windows.
    c.fill((left, 1, 2), (right, 4, 2), p["wall"])
    for x in (left, right):
        c.fill((x, 1, 2), (x, 4, street), p["structure"])
        c.fill((x, 2, 5), (x, 3, street - 2), p["glass"])
    c.fill((left + 1, 1, street), (right - 1, 4, street), p["glass"])
    c.fill((core, 1, 4), (core, 4, street), p["wall"])
    _residence_door(c, core, 0, 4, "east")
    for x in (left, mid, core, right):
        c.fill((x, 1, street), (x, 4, street), p["structure"])
    for x in (8, width - 7):
        _residence_door(c, x, 0, street)
    # Shop blade, timber shop canopy, counters, shelving and cafe seating.
    c.fill((left, 4, street + 1), (core - 1, 4, front + 2), p["wood"])
    c.fill((left, 4, front + 2), (core - 1, 4, front + 2), p["accent"])
    c.fill((left + 1, 4, front + 2), (left + 1, 5, front + 3), p["metal"])
    c.set_block(left + 1, 4, front + 3, p["light"])
    for x in range(left + 4, core, 6):
        c.set_block(x, 4, front, p["light"])
    c.fill((left + 1, 1, 3), (min(core - 3, left + 7), 1, 3), p["wood"])
    c.set_block(left + 2, 1, 3, "smoker[facing=south]")
    c.set_block(left + 3, 1, 3, "water_cauldron[level=3]")
    c.fill((left + 1, 2, 3), (left + 4, 3, 3), "bookshelf")
    c.fill((core - 3, 1, 7), (core - 2, 1, 9), p["wood"])
    c.set_block(core - 2, 2, 7, "lectern[facing=west]")
    for z in range(7, street - 2, 4):
        c.set_block(left + 1, 1, z, "oak_stairs[facing=north]")
        c.set_block(left + 1, 1, z + 1, "smooth_quartz_slab[type=bottom]")
    c.fill((width - 8, 2, 3), (width - 6, 2, 3), p["wood"])
    c.set_block(right - 1, 3, street - 2, p["light"])
    light_upper_void(c, (left + 1, 1, 3), (core - 1, 4, street - 1))
    # Upper shell. The street side is glass behind deep concrete balcony edges.
    for level in range(1, floors):
        y = level * 5
        for z in (2, front):
            c.fill((left, y + 1, z), (right, y + 4, z), p["glass"])
            c.fill((left, y + 4, z), (right, y + 4, z), p["ceiling"])
            for x in range(left, right + 1, 5):
                c.fill((x, y + 1, z), (x, y + 3, z), p["metal"])
        for x in (left, right):
            c.fill((x, y + 1, 2), (x, y + 4, front), p["wall"])
            for z in range(4, front - 1, 5):
                c.fill((x, y + 2, z), (x, y + 3, min(z + 2, front - 1)), p["glass"])
        for x in (left, mid, core, right):
            c.fill((x, y + 1, front), (x, y + 4, front), p["structure"])
        _apartment_rooms(c, p, left, right, core, front, y, level, seed)
    # Tall sunshades gather the separate lobby and stair gallery into one bay.
    for x in range(core + 1, right + 1, 2):
        c.fill((x, 4, front + 1), (x, floors * 5 + 1, front + 1), p["wood"])
    for level in range(floors - 1):
        _apartment_stair(c, width, level * 5, p)
    roof = floors * 5
    for z in (1, front + 1):
        c.fill((left - 1, roof + 1, z), (right + 1, roof + 1, z), p["curb"])
    for x in (left - 1, right + 1):
        c.fill((x, roof + 1, 1), (x, roof + 1, front + 1), p["curb"])
    c.fill((core + 1, roof + 1, 3), (right - 1, roof + 2, 7), p["structure"])
    c.fill((core, roof + 3, 2), (right, roof + 3, 8), p["trim"])
    for x in range(left + 3, core - 2, 4):
        c.fill((x, roof + 1, 5), (x + 1, roof + 1, 6), p["metal"])
        c.fill((x, roof + 2, 5), (x + 1, roof + 2, 5), "polished_blackstone_slab[type=bottom]")
    # Two bicycle racks by the residential entrance and a planted street bench.
    for x in (width - 5, width - 3):
        _residence_rail(c, [(x, depth - 4), (x, depth - 3)], 1, "iron_bars")
    c.fill((2, 1, depth - 3), (5, 1, depth - 3), p["curb"])
    c.fill((2, 2, depth - 3), (5, 2, depth - 3), p["leaves"])
    c.fill((2, 1, depth - 2), (5, 1, depth - 2), "oak_slab[type=bottom]")
    return c


def _tower_outline(width, depth, tier):
    """Southwest notch and two progressively deeper, asymmetric setbacks."""
    west_shift = min(5, (width - 17) // 2)
    front_shift = min(5, (depth - 12) // 2)
    xmin = 2 + (0, (west_shift + 1) // 2, west_shift)[tier]
    xmax = width - 3 - int(tier == 2)
    zmin = 2 + int(tier == 2)
    zmax = depth - 3 - (0, (front_shift + 1) // 2, front_shift)[tier]
    notch = 4 if width >= 27 else 3
    cells = {(x, z) for x in range(xmin, xmax + 1) for z in range(zmin, zmax + 1)
             if x >= xmin + notch or z <= zmax - 2}
    return cells, (xmin, xmax, zmin, zmax)


def _tower_edges(cells):
    directions = ((0, 1), (1, 0), (0, -1), (-1, 0))
    return {(x, z): [(dx, dz) for dx, dz in directions if (x + dx, z + dz) not in cells]
            for x, z in sorted(cells)
            if any((x + dx, z + dz) not in cells for dx, dz in directions)}


def _tower_rail(canvas, material, points, y):
    points = set(points)
    directions = {'north': (0, -1), 'south': (0, 1), 'east': (1, 0), 'west': (-1, 0)}
    for x, z in points:
        state = material
        if '_pane' in state or '_fence' in state or 'iron_bars' in state:
            joins = {key: (x + dx, z + dz) in points or
                     canvas.get_block(x + dx, y, z + dz) != AIR
                     for key, (dx, dz) in directions.items()}
            state = _state(state, **joins)
        canvas.set_block(x, y, z, state)


def _tower_stairs(canvas, materials, width, depth, roof_y):
    x0 = width // 3
    north, south = depth // 2 - 3, depth // 2 + 2
    # Punch the complete stair shaft before adding the flights. Every four
    # rises end at one of two full-width crossover landings.
    canvas.fill((x0, 1, north + 1), (x0 + 3, roof_y + 2, south - 1), AIR)
    for y in range(0, roof_y + 1, 4):
        landing_z = south if (y // 4) % 2 == 0 else north
        canvas.fill((x0, y, landing_z), (x0 + 3, y, landing_z), materials['floor'])
        if y == roof_y:
            break
        northbound = landing_z == south
        lane = x0 if northbound else x0 + 2
        direction = 'north' if northbound else 'south'
        tread = _state('minecraft:smooth_stone_slab', type='top')
        stair = _state('minecraft:polished_andesite_stairs', facing=direction)
        for step in range(1, 5):
            z = landing_z + (-step if northbound else step)
            for x in (lane, lane + 1):
                canvas.set_block(x, y + step - 1, z, tread)
                canvas.set_block(x, y + step, z, stair)
    return x0, landing_z


def _tower_elevation(canvas, materials, bounds, edges, y0, y1, level, seed):
    xmin, xmax, zmin, zmax = bounds
    for (x, z), outward in edges.items():
        dx, dz = outward[0]
        axis_coord = x - xmin if dz else z - zmin
        corner = len(outward) > 1
        # Glass sits behind projecting blade mullions. The east and west
        # elevations use a different bay spacing from the street elevation.
        bay = 5 if dz else 4
        mullion = corner or axis_coord % bay == 0
        curtain = materials['metal'] if mullion else materials['glass']
        canvas.fill((x, y0 + 1, z), (x, y1 - 1, z), curtain)
        canvas.set_block(x, y0, z, materials['metal'])
        if level == 0 and not mullion:
            canvas.set_block(x, y0 + 5, z, materials['trim'])
        # Paired long-edge blades wrap the stepped street corner. A single
        # spare fin on each rear bay keeps the glazed elevations legible.
        if corner or (mullion and axis_coord % (2 * bay) == 0):
            for fx, fz in outward:
                fin = materials['trim'] if dz or corner else materials['structure']
                if corner and x <= xmin + 4 and z >= zmax - 2:
                    fin = materials['accent']
                canvas.fill((x + fx, y0, z + fz), (x + fx, y1 - 1, z + fz), fin)
        if not mullion and axis_coord % bay == 2 and (axis_coord // bay + level + seed) % 3 == 0:
            canvas.set_block(x - dx, y1 - 1, z - dz, materials['light'])


def _tower_terrace(canvas, materials, old_cells, new_cells, y):
    terrace = old_cells - new_cells
    edges = _tower_edges(old_cells)
    for x, z in sorted(terrace):
        canvas.set_block(x, y, z, materials['paving'])
        if (x, z) not in edges and (x - 1, z) in edges and z % 6 in (1, 2):
            canvas.set_block(x, y + 1, z, materials['soil'])
            canvas.set_block(x, y + 2, z, _state('minecraft:azalea_leaves', persistent=True))
    _tower_rail(canvas, materials['rail'], terrace & edges.keys(), y + 1)
    # The new return wall must have a door onto the old plate.
    for x, z in sorted(_tower_edges(new_cells)):
        if all((x - step, z) in terrace for step in (1, 2)) and (x - 2, z) not in edges:
            canvas.fill((x - 1, y + 1, z), (x, y + 2, z), AIR)
            break


def _tower_lobby(canvas, materials, width, depth):
    middle, front = width // 2, depth - 3
    # Free-standing concierge island at the east of the arrival axis.
    desk_x, desk_z = width - 7, depth - 9
    canvas.fill((desk_x - 2, 1, desk_z), (desk_x + 1, 1, desk_z), materials['wood'])
    canvas.fill((desk_x - 2, 2, desk_z), (desk_x + 1, 2, desk_z),
                _state('minecraft:smooth_quartz_slab', type='bottom'))
    canvas.set_block(desk_x + 1, 1, desk_z - 1, materials['wood'])
    for x in range(5, width - 4, 6):
        canvas.set_block(x, 0, 4, materials['light'])
        canvas.set_block(x, 1, 4, _state('minecraft:spruce_stairs', facing='north'))
    for x in range(middle - 2, middle + 3):
        canvas.fill((x, 1, front), (x, 4, depth - 1), AIR)
        canvas.fill((x, 0, front), (x, 0, depth - 1), materials['floor'])
    canvas.fill((middle - 4, 5, front), (middle + 4, 5, depth - 1), materials['trim'])
    for x in (middle - 4, middle + 4):
        canvas.fill((x, 1, depth - 1), (x, 4, depth - 1), materials['metal'])
        canvas.set_block(x + (1 if x < middle else -1), 5, depth - 2, materials['light'])
    # Warm soffit below the tall clear lobby, visible through the street wall.
    canvas.fill((middle - 4, 7, front - 2), (middle + 4, 7, front - 2), materials['wood'])
    for x in range(middle - 3, middle + 4, 3):
        canvas.set_block(x, 7, front - 2, materials['light'])


def _tower_office(canvas, materials, bounds, y, level, seed):
    xmin, xmax, zmin, zmax = bounds
    # Each tenant floor has a narrow fitted suite along the north glazing.
    # All circulation, including the central stair approaches, stays clear.
    for x in range(xmin + 3 + (level + seed) % 2, xmax - 1, 6):
        table_z = zmin + 2
        canvas.set_block(x, y + 1, table_z, materials['wood'])
        canvas.set_block(x + 1, y + 1, table_z,
                         _state('minecraft:smooth_quartz_slab', type='top'))
        canvas.set_block(x, y + 1, table_z + 1,
                         _state('minecraft:polished_andesite_stairs', facing='south'))
        canvas.set_block(x, y + 3, table_z + 1, materials['light'])
    canvas.set_block(xmax - 2, y + 3, zmax - 2, materials['light'])


def _tower_bridge_port(canvas, materials, width, depth, wall_x):
    y, z = 12, depth // 2
    canvas.fill((wall_x, y, z - 3), (width - 1, y, z + 3), materials['structure'])
    canvas.fill((wall_x, y + 1, z - 2), (width - 1, y + 3, z + 2), AIR)
    for side_z in (z - 3, z + 3):
        canvas.fill((wall_x, y + 1, side_z), (width - 1, y + 3, side_z), materials['glass'])
        canvas.fill((width - 1, y + 1, side_z), (width - 1, y + 3, side_z), materials['metal'])
    canvas.fill((wall_x, y + 4, z - 3), (width - 1, y + 4, z + 3), materials['trim'])
    canvas.set_block(width - 2, y + 4, z, materials['light'])


def _tower_roof(canvas, materials, cells, bounds, width, depth, roof_y, core_x, landing_z):
    xmin, xmax, zmin, zmax = bounds
    for x, z in cells:
        canvas.set_block(x, roof_y, z, materials['paving'])
    _tower_rail(canvas, materials['rail'], _tower_edges(cells), roof_y + 1)
    north, south = depth // 2 - 3, depth // 2 + 2
    # A roof-access bulkhead protects the last flight and the crossover.
    left, right = core_x - 1, core_x + 4
    for z in range(north - 1, south + 2):
        for x in (left, right):
            canvas.fill((x, roof_y + 1, z), (x, roof_y + 3, z), materials['metal'])
    for z in (north - 1, south + 1):
        canvas.fill((left, roof_y + 1, z), (right, roof_y + 3, z), materials['metal'])
        canvas.fill((left + 1, roof_y + 2, z), (right - 1, roof_y + 2, z), materials['glass'])
    canvas.fill((left, roof_y + 4, north - 1), (right, roof_y + 4, south + 1), materials['trim'])
    canvas.fill((right, roof_y + 1, landing_z), (right, roof_y + 3, landing_z), AIR)
    canvas.set_block(right - 1, roof_y + 4, landing_z, materials['light'])
    # Octagonal inset helipad, fully flush paint and inset threshold lights.
    pad_left, pad_right = right + 1, xmax - 1
    radius = min(6, (pad_right - pad_left) // 2, (zmax - zmin - 2) // 2)
    cx, cz = (pad_left + pad_right) // 2, (zmin + zmax) // 2
    cut = max(1, radius // 2)
    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            if abs(dx) + abs(dz) > 2 * radius - cut:
                continue
            ring = max(abs(dx), abs(dz)) == radius or abs(dx) + abs(dz) == 2 * radius - cut
            paint = materials['marking'] if ring else materials['road']
            if (abs(dx) == 1 and abs(dz) <= 1) or (dx == 0 and dz == 0):
                paint = 'minecraft:yellow_concrete'
            if (abs(dx) == radius and dz == 0) or (abs(dz) == radius and dx == 0):
                paint = materials['light']
            canvas.set_block(cx + dx, roof_y, cz + dz, paint)


def build_curtain_wall_tower(width=31, depth=27, floors=13, *, palette=None, seed=0):
    """Build a stepped office tower. Ground faces +Z and a Y=12 skyport faces +X.

    Floor slabs sit at Y=0, 8, 12, ... and the roof at 8+4*(floors-1).
    All dimensions include exterior details. The roof bulkhead adds four blocks.
    """
    _size('width', width, 23)
    _size('depth', depth, 21)
    _size('floors', floors, 3)
    materials = _palette(palette, default='glass_skyscraper')
    canvas = VoxelCanvas()
    levels = [0] + [8 + 4 * i for i in range(floors)]
    outlines = [_tower_outline(width, depth, tier) for tier in range(3)]
    profiles = [(*outline, _tower_edges(outline[0])) for outline in outlines]
    middle_floor = max(2, floors // 2)
    crown_floor = max(middle_floor + 1, floors * 3 // 4)
    previous = set()
    terrace_doors = []
    for level in range(floors):
        y, upper = levels[level:level + 2]
        tier = int(level >= middle_floor) + int(level >= crown_floor)
        cells, bounds, edges = profiles[tier]
        for x, z in cells:
            canvas.set_block(x, y, z, materials['floor'])
        _tower_elevation(canvas, materials, bounds, edges, y, upper, level, seed)
        if previous and cells != previous:
            terrace_doors.append((previous, cells, y))
        if level:
            _tower_office(canvas, materials, bounds, y, level, seed)
        if y == 12:
            port_wall = bounds[1]
        previous = cells
    _tower_lobby(canvas, materials, width, depth)
    # Sparse invisible fill light for unusually large public halls.
    light_upper_void(canvas, (3, 1, 3), (width - 4, 7, depth - 6))
    for old, new, y in terrace_doors:
        _tower_terrace(canvas, materials, old, new, y)
    roof = levels[-1]
    core_x = width // 3
    landing_z = depth // 2 - 3 if (roof // 4) % 2 else depth // 2 + 2
    _tower_roof(canvas, materials, previous, bounds, width, depth, roof, core_x, landing_z)
    _tower_stairs(canvas, materials, width, depth, roof)
    _tower_bridge_port(canvas, materials, width, depth, port_wall)
    return canvas


def build_modern_skybridge(length=19, width=7, height=6, *, palette=None, seed=0):
    """A glazed Warren-truss bridge along X with open, flush thresholds at Y=0."""
    _size('length', length, 5)
    _size('width', width, 5)
    _size('height', height, 5)
    materials = _palette(palette, default='glass_skyscraper')
    canvas = VoxelCanvas()
    roof = height - 1
    canvas.fill((0, 0, 0), (length - 1, 0, width - 1), materials['floor'])
    canvas.fill((0, roof, 0), (length - 1, roof, width - 1), materials['trim'])
    # Interior glazing passes continuously behind the exposed inclined steel.
    for z in (1, width - 2):
        canvas.fill((0, 1, z), (length - 1, roof - 1, z), materials['glass'])
        canvas.fill((0, 1, z), (length - 1, 1, z), materials['metal'])
    for x in range(length):
        if x not in (0, length - 1) and x % 5 != 0:
            canvas.fill((x, roof, 2), (x, roof, width - 3), materials['glass'])
        elif x not in (0, length - 1):
            canvas.set_block(x, roof, width // 2, materials['light'])
    canvas.set_block((length - 1) // 2, roof, width // 2, materials['light'])
    # Evenly distribute full diagonal panels, including a short final span.
    bays = max(1, round((length - 1) / max(4, height - 1)))
    stations = [round(i * (length - 1) / bays) for i in range(bays + 1)]
    for z in (0, width - 1):
        canvas.fill((0, 0, z), (length - 1, 0, z), materials['metal'])
        for x in (0, length - 1):
            canvas.fill((x, 1, z), (x, roof - 1, z), materials['structure'])
        for i, (a, b) in enumerate(zip(stations, stations[1:])):
            low, high = (1, roof - 1) if (i + seed) % 2 == 0 else (roof - 1, 1)
            canvas.line((a, low, z), (b, high, z), materials['structure'])
    return canvas


def _pav_glass_wall(canvas, p, start, end, top_at, axis, openings=()):
    """Glazing sits in continuous head and sill channels between bay posts."""
    x0, z0 = start
    x1, z1 = end
    length = x1 - x0 if axis == "x" else z1 - z0
    for t in range(length + 1):
        x = x0 + (t if axis == "x" else 0)
        z = z0 + (t if axis == "z" else 0)
        top = top_at(x)
        for y in range(2, top):
            if any(lo <= t <= hi and bottom <= y <= cap
                   for lo, hi, bottom, cap in openings):
                continue
            post = t in (0, length) or t % 6 == 0
            material = p["metal"] if post or y == top - 1 else p["glass"]
            canvas.set_block(x, y, z, material)


def _pav_rail(canvas, p, x, y, z, axis):
    along_x = axis == "x"
    canvas.set_block(x, y, z, _state(p["rail"], north=not along_x, south=not along_x,
                                     west=along_x, east=along_x))


def _pav_bench(canvas, p, x0, x1, z, y=2):
    """A timber seat bridges two narrow feet above the paving."""
    canvas.set_block(x0, y, z, p["metal"])
    canvas.set_block(x1, y, z, p["metal"])
    canvas.fill((x0, y + 1, z), (x1, y + 1, z), "minecraft:spruce_slab[type=bottom]")


def build_modern_pavilion(width=49, depth=39, height=19, *, palette=None, seed=0):
    """Folded-roof museum. The south entry and west skywalk reach two galleries.

    Dimensions include the reflecting court. The inside edge of the west
    skywalk is x=3. The west gallery landing is at y=12 in the default museum;
    the stair shortens under lower roofs and on shallower plots.
    """
    _size("width", width, 27)
    _size("depth", depth, 25)
    _size("height", height, 11)
    p = _palette(palette)
    canvas = VoxelCanvas()
    rng = random.Random(seed)
    last_x, last_z = width - 1, depth - 1
    fold = width * 3 // 5
    south = depth - max(9, depth // 4 + 1)
    east_south = south + 2
    east_north = max(7, depth // 4)
    front_x = max(11, fold * 2 // 3)
    fall = min(5, max(2, height // 4))

    def west_roof(x):
        return height - 2 - (min(x, fold) * fall // fold)

    def east_roof(x):
        return max(7, height * 3 // 5) + (x - fold - 1) // max(1, last_x - fold - 1)

    canvas.fill((0, 0, 0), (last_x, 0, last_z), p["structure"])
    canvas.fill((0, 1, 0), (last_x, 1, last_z), p["paving"])
    canvas.fill((3, 1, 4), (fold, 1, south), p["floor"])
    canvas.fill((fold + 1, 1, east_north), (last_x - 3, 1, east_south), p["floor"])
    canvas.fill((front_x - 2, 1, south), (front_x + 2, 1, last_z), p["floor"])

    deck_y = min(12, west_roof(8) - 4, south - 9)
    stair_base = south - 3
    landing = stair_base - (deck_y - 1)
    portal_z = max(6, min(depth // 3, landing - 1))
    west_open = [(portal_z - 5, portal_z - 3, deck_y + 1, deck_y + 3)]
    _pav_glass_wall(canvas, p, (3, 4), (3, south), west_roof, "z", west_open)
    _pav_glass_wall(canvas, p, (3, 4), (fold, 4), west_roof, "x")
    _pav_glass_wall(canvas, p, (3, south), (fold, south), west_roof, "x",
                    [(front_x - 5, front_x - 1, 2, 6)])
    # The eastern wing opens directly to the main gallery along its shared wall.
    _pav_glass_wall(canvas, p, (fold, 4), (fold, south), west_roof, "z",
                    [(east_north - 3, south - 5, 2, east_roof(fold + 1) - 2)])
    for z in (east_north, east_south):
        _pav_glass_wall(canvas, p, (fold + 1, z), (last_x - 3, z), east_roof, "x")
    _pav_glass_wall(canvas, p, (last_x - 3, east_north), (last_x - 3, east_south),
                    east_roof, "z")
    _pav_glass_wall(canvas, p, (fold + 1, south + 1), (fold + 1, east_south),
                    east_roof, "z")

    # A row of cross beams continues visibly through the glazing into the eaves.
    # The oblique white fascia projects deepest from the high north-west gallery.
    for x in range(fold + 1):
        y = west_roof(x)
        back = 1
        tip = min(last_z - 2, south + 2 + (fold - x) * 5 // fold)
        for z in range(back, tip + 1):
            skylight = (max(5, fold // 3) <= x <= fold - 4
                        and 7 <= z <= south - 4 and (z - 7) % 8 < 6)
            canvas.set_block(x, y, z, p["glass"] if skylight else p["wall"])
            if x in (0, fold) or z in (back, tip):
                canvas.set_block(x, y + 1, z, "minecraft:smooth_quartz_slab[type=bottom]")
            if z in (back, tip) or x in (0, fold):
                canvas.set_block(x, y - 1, z, p["metal"])
            elif z % 6 == 3:
                canvas.set_block(x, y - 1, z, p["wood"])
            elif z > south and z < tip - 1:
                canvas.set_block(x, y - 1, z, "minecraft:spruce_slab[type=top]")
            if z == south + 1 and x % 6 == 0:
                canvas.set_block(x, y - 1, z, p["light"])

    for x in range(fold + 1, width):
        y = east_roof(x)
        for z in range(east_north - 2, east_south + 3):
            skylight = (fold + 3 <= x <= last_x - 4 and east_north + 3 <= z <= east_south - 3
                        and (x - fold) % 6 != 0)
            canvas.set_block(x, y, z, p["glass"] if skylight else p["wall"])
            if x in (fold + 1, last_x) or z in (east_north - 2, east_south + 2):
                canvas.set_block(x, y - 1, z, p["wood"])
                canvas.set_block(x, y + 1, z, "minecraft:smooth_quartz_slab[type=bottom]")
    for z in range(east_north + 2, east_south, 3):
        canvas.fill((last_x - 2, 2, z), (last_x - 2, east_roof(last_x - 2) - 1, z),
                    p["wood"])

    # Two stone fins carry the canopy above the public entry with room to pass between.
    for x in (front_x - 3, front_x + 3):
        canvas.fill((x, 2, south), (x, west_roof(x) - 2, south + 1), p["structure"])
    # The skywalk threshold projects to the western plot boundary. Inside, three
    # full-width stairs run side by side; the open stringer follows the incline.
    canvas.fill((0, deck_y, portal_z - 1), (3, deck_y, portal_z + 1), p["floor"])
    for z in (portal_z - 2, portal_z + 2):
        for x in range(4):
            canvas.set_block(x, deck_y, z, p["trim"])
            _pav_rail(canvas, p, x, deck_y + 1, z, "x")
    canvas.fill((4, deck_y, 5), (8, deck_y, landing), p["floor"])
    for z in range(5, landing + 1):
        _pav_rail(canvas, p, 8, deck_y + 1, z, "z")
    for i in range(deck_y - 1):
        z, y = stair_base - i, i + 2
        canvas.fill((5, y, z), (7, y, z), "minecraft:smooth_quartz_stairs[facing=north]")
        canvas.fill((5, y - 1, z), (8, y - 1, z), p["wood"])
        canvas.set_block(8, y, z, p["trim"])
        _pav_rail(canvas, p, 8, y + 1, z, "z")

    # The permanent gallery displays a torqued pair of copper arches on a
    # low lit plinth. Its warm silhouette remains legible through the clerestory.
    ax, az = max(11, fold * 2 // 3), max(8, south // 2)
    canvas.fill((ax - 2, 2, az - 2), (ax + 2, 2, az + 2), p["structure"])
    arch = rng.choice(("minecraft:weathered_cut_copper", "minecraft:oxidized_cut_copper"))
    for dx, dy in ((-2, 0), (-2, 1), (-1, 1), (-1, 2), (-1, 3), (0, 3),
                   (0, 4), (1, 4), (2, 4), (2, 3), (2, 2)):
        canvas.set_block(ax + dx, 3 + dy, az, arch)
    for dz, dy in ((-2, 0), (-2, 1), (-1, 1), (-1, 2), (0, 2), (0, 3),
                   (1, 3), (2, 3)):
        canvas.set_block(ax + 1, 3 + dy, az + dz, "minecraft:cut_copper")
    for dx in (-2, 2):
        canvas.set_block(ax + dx, 2, az + 2, p["light"])
    if east_south - east_north >= 8:
        bx, bz = (fold + last_x - 2) // 2, (east_south + east_north) // 2
        canvas.fill((bx - 1, 2, bz - 1), (bx + 1, 2, bz + 1), p["structure"])
        canvas.set_block(bx, 3, bz, p["light"])
        canvas.set_block(bx, 4, bz, "minecraft:amethyst_block")
        _pav_bench(canvas, p, bx - 1, bx + 1, east_south - 2)
    # A flush reflecting basin is contained on all four sides by the court.
    pool_x, pool_z = fold + 1, east_south + 3
    canvas.fill((pool_x, 0, pool_z), (last_x - 2, 0, last_z - 2), p["trim"])
    canvas.fill((pool_x, 1, pool_z), (last_x - 2, 1, last_z - 2), p["water"])
    for x in range(pool_x + 1, last_x - 1, 5):
        canvas.set_block(x, 0, pool_z, p["light"])
    _pav_bench(canvas, p, 4, 8, last_z - 4)
    for x in range(6, fold, 6):
        canvas.set_block(x, 1, south + 1, p["light"])
    for x in range(6, fold, 6):
        for z in range(6, south, 7):
            canvas.set_block(x, west_roof(x) - 1, z, p["light"])
    light_upper_void(canvas, (4, 2, 5), (fold - 1, west_roof(fold) - 1, south - 1))
    light_upper_void(canvas, (fold + 1, 2, east_north + 1),
                (last_x - 4, east_roof(fold + 1) - 1, east_south - 1))
    return canvas


def build_modern_staircase_atrium(width=27, depth=25, height=15, *, palette=None, seed=0):
    """Glazed stair hall with two return flights, an open landing and a mezzanine.

    The entrance is in the south wall at z=depth-3. A northbound lower
    flight leads across the common landing to a southbound upper flight.
    The upper promenade returns along the west wall beneath the roof lantern.
    """
    _size("width", width, 15)
    _size("depth", depth, 17)
    _size("height", height, 10)
    p = _palette(palette)
    canvas = VoxelCanvas()
    last_x, last_z = width - 1, depth - 1
    south = depth - 3
    run_width = max(2, min(4, width // 7))
    left = width // 2 - run_width - 1
    spine = left + run_width
    right = spine + run_width
    # Both flights fit beside a two-row turnaround and beneath the skylight.
    rise = min(max(4, height // 2 - 1), 2 * (depth - 10))
    lower = (rise + 1) // 2
    base = depth - 6
    turn = base - lower
    exit_z = turn + rise - lower + 1
    mezz = 1 + rise
    roof = max(height - 3, mezz + 3)
    lantern_top = height - 1
    threshold = left + run_width // 2
    canvas.fill((0, 0, 0), (last_x, 0, last_z), p["structure"])
    canvas.fill((0, 1, 0), (last_x, 1, last_z), p["paving"])
    canvas.fill((1, 1, 1), (last_x - 1, 1, south), p["floor"])
    canvas.fill((threshold - 1, 1, south), (threshold + 1, 1, last_z), p["floor"])
    for z in (1, south):
        openings = [(threshold - 2, threshold, 2, 4)] if z == south else []
        _pav_glass_wall(canvas, p, (1, z), (last_x - 1, z), lambda x: roof, "x", openings)
    for x in (1, last_x - 1):
        _pav_glass_wall(canvas, p, (x, 1), (x, south), lambda xx: roof, "z")
    # Solid media wall and paired lines of timber sunscreen frame the glazed hall.
    for x in range(2, max(3, left - 2)):
        canvas.fill((x, 2, 1), (x, roof - 1, 1), p["wall"])
    for z in range(3, south, 3):
        canvas.fill((0, 2, z), (0, roof - 1, z), p["wood"])
    for x in range(right + 3, last_x - 1, 3):
        canvas.fill((x, 2, south + 1), (x, roof - 1, south + 1), p["wood"])

    # The raised roof lantern has a transparent vertical curb. Its narrower
    # timber members shade the clear span, with electric light in the bearings.
    lx0, lx1 = max(3, width // 4), min(last_x - 3, last_x - width // 4)
    lz0, lz1 = max(3, depth // 4), south - 3
    for x in range(width):
        for z in range(depth):
            if lx0 <= x <= lx1 and lz0 <= z <= lz1:
                edge = x in (lx0, lx1) or z in (lz0, lz1)
                rib = (z - lz0) % 5 == 0
                if edge:
                    canvas.set_block(x, roof, z, p["trim"])
                    canvas.set_block(x, lantern_top - 1, z, p["glass"])
                if rib:
                    canvas.set_block(x, lantern_top - 1, z, p["wood"])
                canvas.set_block(x, lantern_top, z, p["metal"] if edge or rib else p["glass"])
            else:
                canvas.set_block(x, roof, z, p["wall"])
                if x in (0, last_x) or z in (0, last_z):
                    canvas.set_block(x, roof + 1, z, "minecraft:smooth_quartz_slab[type=bottom]")
                if z in (0, last_z) or x in (0, last_x):
                    canvas.set_block(x, roof - 1, z, p["metal"])
                elif z >= south:
                    canvas.set_block(x, roof - 1, z, "minecraft:spruce_slab[type=top]")
    for z in range(lz0, lz1 + 1, 5):
        for x in (lx0, lx1):
            canvas.set_block(x, roof, z, p["light"])

    # The two occupied treads, open stringers, and glazed guards are all placed
    # relative to the walking surface; no cross rail interrupts the turn.
    for i in range(lower):
        y, z = 2 + i, base - i
        canvas.fill((left, y - 1, z), (spine - 1, y - 1, z), p["wood"])
        canvas.fill((left, y, z), (spine - 1, y, z), "minecraft:smooth_quartz_stairs[facing=north]")
        for x in (left - 1, spine):
            canvas.set_block(x, y, z, p["trim"])
            _pav_rail(canvas, p, x, y + 1, z, "z")
    land_y = lower + 1
    canvas.fill((left - 1, land_y, turn - 1), (right + 1, land_y, turn), p["floor"])
    for x in range(left - 1, right + 2):
        _pav_rail(canvas, p, x, land_y + 1, turn - 1, "x")
    for x in (left - 1, right + 1):
        _pav_rail(canvas, p, x, land_y + 1, turn, "z")
        canvas.fill((x, 2, turn - 1), (x, land_y - 1, turn - 1), p["structure"])
    for i in range(rise - lower):
        y, z = land_y + 1 + i, turn + 1 + i
        canvas.fill((spine + 1, y - 1, z), (right, y - 1, z), p["wood"])
        canvas.fill((spine + 1, y, z), (right, y, z), "minecraft:smooth_quartz_stairs[facing=south]")
        for x in (spine, right + 1):
            canvas.set_block(x, y, z, p["trim"])
            _pav_rail(canvas, p, x, y + 1, z, "z")

    # The mezzanine runs around two sides of the void and offers a seated
    # lookout at the north window. Its south bridge is open at the upper stair.
    west_edge = min(left - 2, max(3, width // 5))
    canvas.fill((2, mezz, exit_z), (last_x - 2, mezz, south - 1), p["floor"])
    canvas.fill((2, mezz, 2), (west_edge + 1, mezz, exit_z - 1), p["floor"])
    canvas.fill((west_edge + 1, mezz, 2), (spine + 1, mezz, 4), p["floor"])
    for x in range(west_edge + 1, last_x - 1):
        if not spine + 1 <= x <= right:
            _pav_rail(canvas, p, x, mezz + 1, exit_z, "x")
    for z in range(5, exit_z):
        _pav_rail(canvas, p, west_edge + 1, mezz + 1, z, "z")
    for x in range(west_edge + 1, spine + 2):
        _pav_rail(canvas, p, x, mezz + 1, 4, "x")
    for z in (2, 3):
        _pav_rail(canvas, p, spine + 1, mezz + 1, z, "z")
    for x in range(3, last_x - 1, 5):
        canvas.set_block(x, mezz - 1, exit_z, p["light"])
    # Two weighted pendant lengths articulate the double-height eastern bay.
    pendant_x = min(last_x - 3, right + 4)
    for k, z in enumerate(range(5, max(6, turn - 2), 5)):
        drop = min(3 + ((seed + k) % 2), roof - 5)
        anchor = next(y for y in range(roof, lantern_top + 1)
                      if canvas.get_block(pendant_x, y, z) != AIR)
        canvas.fill((pendant_x, roof - drop + 1, z),
                    (pendant_x, anchor - 1, z), "minecraft:chain[axis=y]")
        canvas.set_block(pendant_x, roof - drop, z, p["light"])
    for x in range(3, last_x - 1, 6):
        for z in range(3, south, 6):
            canvas.set_block(x, 1, z, p["light"])
    light_upper_void(canvas, (2, 2, 2), (last_x - 2, roof - 1, south - 1))
    return canvas


def _urban_full_curb(materials):
    curb = materials["curb"]
    if parse_blockstate(curb)[0].endswith("_slab"):
        return _state(curb, type="double", waterlogged=False)
    return curb


def _urban_lamp(canvas, materials, x, z, toward_road):
    """A slender steel post carrying a cantilevered luminaire over one lane."""
    canvas.set_block(x, 1, z, materials["metal"])
    canvas.fill((x, 2, z), (x, 3, z), "minecraft:polished_blackstone_wall")
    canvas.fill((x, 4, z), (x, 5, z), "minecraft:iron_bars")
    tip = z + toward_road * 3
    canvas.fill((x, 6, z), (x, 6, tip), "minecraft:polished_blackstone_slab[type=bottom]")
    canvas.set_block(x, 5, tip, materials["light"])


def build_modern_street_segment(length=41, width=17, *, palette=None, seed=0):
    """Two-way street along +X. Both edge sidewalks and the middle zebra are flush at y=0."""
    _size("length", length, 15)
    _size("width", width, 11)
    materials = _palette(palette)
    canvas = VoxelCanvas()
    sidewalk = max(3, min(5, (width - 5) // 2))
    middle_x, middle_z = length // 2, width // 2
    north_curb, south_curb = sidewalk - 1, width - sidewalk
    canvas.fill((0, 0, 0), (length - 1, 0, width - 1), materials["paving"])
    canvas.fill((0, 0, sidewalk), (length - 1, 0, south_curb - 1), materials["road"])
    for z in (north_curb, south_curb):
        canvas.fill((0, 0, z), (length - 1, 0, z), _urban_full_curb(materials))
        canvas.fill((middle_x - 2, 0, z), (middle_x + 2, 0, z), "minecraft:smooth_sandstone")
    for x in range(length):
        if abs(x - middle_x) > 4 and x % 7 < 3:
            canvas.set_block(x, 0, middle_z, materials["marking"])
    for z in range(sidewalk, south_curb):
        if (z - sidewalk) % 2 == 0:
            canvas.fill((middle_x - 2, 0, z), (middle_x + 2, 0, z), materials["marking"])
        if z != middle_z:
            stop = middle_x + 4 if z < middle_z else middle_x - 4
            canvas.set_block(stop, 0, z, materials["marking"])

    # Keep the furniture on the curb line. Two unobstructed blocks continue even
    # through the narrowest segment, and the center crossing has full headroom.
    leaf = _state(materials["leaves"], persistent=True)
    side = random.Random(seed).randrange(2)
    for left, right in ((1, middle_x - 4), (middle_x + 4, length - 2)):
        count = max(1, (right - left + 8) // 14)
        for i in range(count):
            bay_lo = left + (right - left + 1) * i // count
            bay_hi = left + (right - left + 1) * (i + 1) // count - 1
            x = (bay_lo + bay_hi) // 2
            lamp_z, hedge_z = (north_curb, south_curb) if side == 0 else (south_curb, north_curb)
            _urban_lamp(canvas, materials, x, lamp_z, 1 if lamp_z == north_curb else -1)
            hedge_lo, hedge_hi = max(bay_lo, x - 2), min(bay_hi, x + 2)
            canvas.fill((hedge_lo, 1, hedge_z), (hedge_hi, 1, hedge_z), materials["wall"])
            canvas.fill((hedge_lo + 1, 2, hedge_z), (hedge_hi - 1, 2, hedge_z), leaf)
            side ^= 1
    return canvas


def _urban_shade_tree(canvas, materials, x, z, width, depth, rng):
    """Forks spread a flattened deciduous crown above the seats and outer path."""
    canvas.set_block(x, 2, z, materials["soil"])
    log = "minecraft:stripped_oak_log"
    canvas.fill((x, 3, z), (x, 7, z), _state(log, axis="y"))
    sway = rng.choice((-1, 1))
    lobes = [(x, 9, z, 3), (x - 2, 8, z + sway, 2),
             (x, 8, z - 2 * sway, 2), (x + 1, 8, z + sway, 2)]
    for branch_x, _, branch_z, _ in lobes[1:]:
        canvas.line((x, 6, z), (branch_x, 7, z), _state(log, axis="x"))
        canvas.line((branch_x, 7, z), (branch_x, 7, branch_z), _state(log, axis="z"))
    leaf = _state(materials["leaves"], persistent=True)
    for cx, cy, cz, radius in lobes:
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                for dy in (-1, 0, 1):
                    footprint = dx * dx + dz * dz + 3 * dy * dy
                    if footprint > radius * radius or (footprint == radius * radius and rng.random() < .25):
                        continue
                    px, pz = cx + dx, cz + dz
                    if 0 <= px < width and 0 <= pz < depth and canvas.get_block(px, cy + dy, pz) == AIR:
                        canvas.set_block(px, cy + dy, pz, leaf)


def _urban_water_terraces(canvas, materials, x0, x1, z0, z1):
    """Raised source table spills through a recessed weir into the surrounding pool."""
    water = _state(materials["water"], level=0)
    coping = _urban_full_curb(materials)
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            rim = x in (x0, x1) or z in (z0, z1)
            canvas.set_block(x, 3, z, materials["trim"] if rim else water)
            if not rim and (x - x0) % 4 == 2 and (z - z0) % 6 == 3:
                canvas.set_block(x, 2, z, materials["light"])
    left, right = x0 + 1, x1 - 1
    back, lip = z0 + 1, z0 + (z1 - z0) // 2
    center = (left + right) // 2
    spill_half = max(0, (right - left - 2) // 4)
    for x in range(left, right + 1):
        for z in range(back, lip + 1):
            canvas.set_block(x, 3, z, materials["wall"])
            rim = x in (left, right) or z in (back, lip)
            state = coping if rim else water
            if z == lip and abs(x - center) <= spill_half:
                state = _state(materials["water"], level=1)
                canvas.set_block(x, 4, lip + 1, _state(materials["water"], level=2))
            canvas.set_block(x, 4, z, state)


def build_modern_plaza_fountain(width=35, depth=31, *, palette=None, seed=0):
    """Water court on the west, sunken east seating court, and shaded promenade.

    Outer paving and the open north/south axis at x=width//2 sit at y=2.
    Two three-block-wide stairways at x=width//2+3 descend to the y=0 court.
    """
    _size("width", width, 19)
    _size("depth", depth, 19)
    materials = _palette(palette)
    canvas = VoxelCanvas()
    rng = random.Random(seed)
    axis = width // 2
    west, east = axis + 2, width - 4
    north, south = 4, depth - 5
    joint = _urban_full_curb(materials)
    canvas.fill((0, 0, 0), (width - 1, 0, depth - 1), materials["floor"])
    for x in range(width):
        for z in range(depth):
            if west <= x <= east and north <= z <= south:
                end_distance = min(z - north, south - z)
                if end_distance >= 2:
                    continue
                if west + 1 <= x <= min(west + 3, east - 1):
                    y = 2 - end_distance
                    if y == 2:
                        canvas.set_block(x, 1, z, materials["wall"])
                    facing = "north" if z <= north + 1 else "south"
                    canvas.set_block(x, y, z, _state("minecraft:polished_andesite_stairs",
                                                      facing=facing, half="bottom", shape="straight"))
                    continue
            canvas.set_block(x, 1, z, materials["wall"])
            seam = x in (1, width - 2) or z in (2, depth - 3) or (z % 8 == 0 and x <= axis)
            canvas.set_block(x, 2, z, joint if seam else materials["paving"])

    _urban_water_terraces(canvas, materials, 2, axis - 2, north, south)
    # Seats sit half a block above the lower floor and face each other across
    # a clear through-route from both stairs. The east retaining wall is their back.
    for z in range(north + 3, south - 2):
        if (z - north - 3) % 7 < 5:
            for x in (west, east):
                canvas.set_block(x, 1, z, "minecraft:oak_slab[type=bottom]")
    tree_count = max(2, (south - north) // 9)
    for i in range(tree_count):
        z = north + 2 + (south - north - 4) * i // (tree_count - 1)
        x = east + 1
        for dz in (-1, 1):
            canvas.set_block(x, 2, z + dz, materials["soil"])
            canvas.set_block(x, 3, z + dz, materials["planting"])
        _urban_shade_tree(canvas, materials, x, z, width, depth, rng)
    return canvas


def _terrace_screen(canvas, palette, cells, posts, bottom, height):
    """Glaze each straight run and return the panes around its corners."""
    neighbors = {"west": (-1, 0), "east": (1, 0),
                 "north": (0, -1), "south": (0, 1)}
    for x, z in sorted(cells):
        if (x, z) in posts:
            block = palette["metal"]
        else:
            arms = {side: (x + dx, z + dz) in cells
                    for side, (dx, dz) in neighbors.items()}
            block = _state(palette["pane"], **arms)
        canvas.fill((x, bottom, z), (x, bottom + height - 1, z), block)


def _terrace_wood_form(palette, form):
    timber = palette["wood"].split("[", 1)[0].rsplit(":", 1)[-1]
    if timber in {"bamboo_block", "stripped_bamboo_block"}:
        return f"minecraft:bamboo_{form}"
    for suffix in ("_planks", "_wood", "_log", "_stem", "_hyphae"):
        if timber.endswith(suffix):
            species = timber.removesuffix(suffix).removeprefix("stripped_")
            return f"minecraft:{species}_{form}"
    return f"minecraft:oak_{form}"


def build_infinity_pool_terrace(width=23, depth=15, *, palette=None, seed=0):
    """An L-shaped sundeck and a south-projecting, two-block-deep glass pool.

    The north entry and dry deck are at floor y=4. The pool has a seating
    ledge below the north coping and source water up to the south glass lip.
    Keep the void under the south tip clear when pasting onto a hillside.
    """
    _size("width", width, 13)
    _size("depth", depth, 11)
    p = _palette(palette)
    canvas = VoxelCanvas()
    rng = random.Random(seed)
    pool_x = max(6, 2 * width // 5)
    pool_z = max(3, depth // 4)
    wing_end = depth - 1 - max(3, depth // 5)
    glass = p["glass"]
    decking = _terrace_wood_form(p, "planks")

    # The last three or more pool sections hang beyond the dry wing; the
    # paired shear walls and transverse beam are all behind this line.
    for x in (1, pool_x + 1, width - 3):
        canvas.fill((x, 0, 1), (x + 1, 2, 2), p["structure"])
        canvas.fill((x, 0, wing_end - 2), (x + 1, 2, wing_end - 1), p["structure"])
    canvas.fill((1, 1, wing_end - 1), (width - 2, 1, wing_end - 1), p["structure"])

    for x in range(width):
        for z in range(depth):
            if x >= pool_x and z >= pool_z:
                bed = p["trim"] if z == depth - 1 else "minecraft:prismarine_bricks"
                if z == depth - 2:
                    bed = glass
                elif pool_x < x < width - 1 and (x - pool_x) % 5 == 2 and (z - pool_z) % 6 == 3:
                    bed = "minecraft:sea_lantern"
                canvas.set_block(x, 2, z, bed)
                if x in (pool_x, width - 1) or z in (pool_z, depth - 1):
                    side = glass if z > wing_end or (x == width - 1 and z > pool_z) else p["trim"]
                    canvas.fill((x, 3, z), (x, 4, z), side)
                else:
                    # A full-block shelf leaves one water layer over the step.
                    shallow = z == pool_z + 1
                    canvas.set_block(x, 3, z, "minecraft:prismarine_bricks" if shallow else p["water"])
                    canvas.set_block(x, 4, z, p["water"])
            elif z <= wing_end:
                canvas.set_block(x, 3, z, p["structure"])
                edge = x in (0, width - 1) or z == wing_end
                canvas.set_block(x, 4, z, p["trim"] if edge else decking)

    west = {(0, z) for z in range(wing_end + 1)}
    west.update((x, wing_end) for x in range(pool_x))
    _terrace_screen(canvas, p, west, {(0, 0), (0, wing_end)}, 5, 1)
    east = {(width - 1, z) for z in range(pool_z)}
    _terrace_screen(canvas, p, east, {(width - 1, 0)}, 5, 1)

    # Four posts carry two transverse beams and separated timber shade fins.
    back, front = 3, wing_end - 1
    shade_right = pool_x - 2
    for z in (back, front):
        for x in (0, shade_right):
            canvas.fill((x, 5, z), (x, 7, z), p["metal"])
        timber = p["wood"]
        beam = _state(timber, axis="x") if "axis=" in timber else timber
        canvas.fill((0, 8, z), (shade_right, 8, z), beam)
    fins = _state(_terrace_wood_form(p, "slab"), type="bottom")
    for x in range(0, shade_right + 1, 2):
        canvas.fill((x, 9, back - 1), (x, 9, front + 1), fins)
    seat_back = _state("minecraft:smooth_quartz_stairs", facing="north")
    cushion = _state("minecraft:smooth_quartz_slab", type="bottom")
    for x in range(1, shade_right, 2):
        for z in range(back + 1, front, 6):
            canvas.set_block(x, 5, z, seat_back)
            canvas.fill((x, 5, z + 1), (x, 5, min(z + 2, front)), cushion)
    for x in range(1, shade_right, 3):
        canvas.set_block(x, 5, 1, p["trim"])
        leaves = ("minecraft:azalea_leaves", "minecraft:flowering_azalea_leaves")
        canvas.set_block(x, 6, 1, _state(rng.choice(leaves), persistent=True))
    return canvas


def _terrace_garden_bed(canvas, p, x0, z0, x1, z1, rng, tree):
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            if x in (x0, x1) or z in (z0, z1):
                canvas.set_block(x, 2, z, p["trim"])
                continue
            canvas.set_block(x, 2, z, p["soil"])
            cell = (x - x0 + 2 * (z - z0)) % 6
            if cell == 0:
                plant = "minecraft:flowering_azalea_leaves[distance=7,persistent=true,waterlogged=false]"
            elif cell in (1, 2):
                plant = "minecraft:fern"
            elif cell == 3:
                plant = p["planting"]
            else:
                plant = rng.choice(("minecraft:allium", "minecraft:azure_bluet", "minecraft:moss_carpet"))
            canvas.set_block(x, 3, z, plant)
    if tree:
        # A short multi-tier canopy over the west border, pruned back at the
        # promenade. Narrow beds keep an asymmetric crown within the coping.
        tx, tz = (x0 + x1) // 2, (z0 + z1) // 2
        canvas.fill((tx, 3, tz), (tx, 5, tz), "minecraft:stripped_oak_log[axis=y]")
        for x in range(max(x0, tx - 2), min(x1, tx + 2) + 1):
            for z in range(max(z0, tz - 2), min(z1, tz + 2) + 1):
                distance = abs(tx - x) + abs(tz - z)
                if 0 < distance <= 2:
                    canvas.set_block(x, 5, z, _state(p["leaves"], persistent=True))
                if distance <= 1:
                    canvas.set_block(x, 6, z, _state(p["leaves"], persistent=True))


def build_rooftop_garden_deck(width=17, depth=13, *, palette=None, seed=0):
    """A roof garden with a three-wide public promenade at floor y=1.

    Both ends are open on x=width//2. Staggered planted beds, a specimen
    tree, two bench courts, a timber pergola and the northwest windscreen flank it.
    """
    _size("width", width, 13)
    _size("depth", depth, 11)
    p = _palette(palette, "biophilic_green")
    canvas = VoxelCanvas()
    rng = random.Random(seed)
    mid = width // 2
    decking = _terrace_wood_form(p, "planks")
    canvas.fill((0, 0, 0), (width - 1, 0, depth - 1), p["structure"])
    for x in range(width):
        for z in range(depth):
            floor = p["paving"] if abs(x - mid) <= 1 else decking
            if x in (0, width - 1) or (z in (0, depth - 1) and abs(x - mid) > 1):
                floor = p["trim"]
            if abs(x - mid) == 1 and z % 6 == 3:
                floor = "minecraft:sea_lantern"
            canvas.set_block(x, 1, z, floor)

    west = {(0, z) for z in range(depth)}
    west.update((x, end) for x in range(mid - 1) for end in (0, depth - 1))
    west_posts = {(0, 0), (0, depth - 1), (mid - 2, 0), (mid - 2, depth - 1)}
    west_posts.update((0, z) for z in range(5, depth - 2, 6))
    _terrace_screen(canvas, p, west, west_posts, 2, 2)
    east = {(width - 1, z) for z in range(depth)}
    east.update((x, end) for x in range(mid + 2, width) for end in (0, depth - 1))
    east_posts = {(width - 1, 0), (width - 1, depth - 1)}
    _terrace_screen(canvas, p, east, east_posts, 2, 1)

    _terrace_garden_bed(canvas, p, 1, 2, mid - 2, depth - 5, rng, True)
    _terrace_garden_bed(canvas, p, mid + 2, 4, width - 2, depth - 2, rng, False)
    seat = _terrace_wood_form(p, "stairs")
    for x0, x1, z, facing in ((1, mid - 2, depth - 3, "south"),
                              (mid + 2, width - 2, 2, "north")):
        canvas.fill((x0, 2, z), (x1, 2, z), _state(seat, facing=facing))

    # A second, sheltered bench court occupies the open end of the east bed.
    # Its rafter ends stop at the promenade, leaving the full route open.
    first, last = mid + 2, width - 2
    timber = p["wood"]
    beam = _state(timber, axis="x") if "axis=" in timber else timber
    for z in (1, 3):
        for x in (first, last):
            canvas.fill((x, 2, z), (x, 4, z), p["metal"])
        canvas.fill((first, 5, z), (last, 5, z), beam)
    rafter = _state(_terrace_wood_form(p, "slab"), type="bottom")
    for x in range(first, last + 1, 2):
        canvas.fill((x, 6, 0), (x, 6, 4), rafter)
    return canvas


def _landmark_connects(material):
    name, _ = parse_blockstate(material)
    return name.endswith(("_pane", "_fence")) or name == "minecraft:iron_bars"


def _landmark_rail(canvas, points, y, material):
    if _landmark_connects(material):
        _residence_rail(canvas, points, y, material)
    else:
        for x, z in points:
            canvas.set_block(x, y, z, material)


def _landmark_wood_form(materials, form):
    # Only the two Nether stem families yield timber planks and stairs.
    name, _ = parse_blockstate(materials["wood"])
    timber = name.removeprefix("minecraft:").removeprefix("stripped_")
    if timber.endswith("_stem") and timber not in {"crimson_stem", "warped_stem"}:
        return f"minecraft:oak_{form}"
    return _terrace_wood_form(materials, form)


def _bridge_leg_inset(rise, pylon_height, width):
    """Keep the low leg outside the walk, then incline it toward the shared crown."""
    inward = (width - 1) // 2 - 1
    run = pylon_height - 9
    return inward * min(run, max(0, rise - 6)) // run


def _bridge_tower(canvas, p, x, deck_y, width, height):
    end_z = width - 1
    for edge in (0, width - 4):
        # Streamlined pile cap and narrow concrete shaft below each outboard leg.
        canvas.fill((x - 2, 0, edge), (x + 2, 1, edge + 3), p["paving"])
        canvas.fill((x - 3, 0, edge + 1), (x + 3, 1, edge + 2), p["paving"])
        canvas.fill((x - 1, 2, edge + 1), (x + 1, deck_y - 3, edge + 2), p["structure"])
        canvas.fill((x - 2, deck_y - 4, edge), (x + 2, deck_y - 3, edge + 3), p["structure"])
    canvas.fill((x - 1, deck_y - 3, 0), (x + 1, deck_y - 2, end_z), p["structure"])
    for z in (1, end_z - 1):
        canvas.fill((x - 2, deck_y - 2, z), (x + 2, deck_y - 1, z), p["metal"])

    prior = 0
    for rise in range(1, height - 1):
        y = deck_y + rise
        inset = _bridge_leg_inset(rise, height, width)
        half = 2 if rise <= max(6, height // 3) else 1
        for lo, hi, outside in ((prior, inset + 1, prior),
                                (end_z - inset - 1, end_z - prior, end_z - prior)):
            canvas.fill((x - half, y, lo), (x + half, y, hi), p["structure"])
            canvas.set_block(x, y, outside, p["accent"])
        prior = inset
    crown = deck_y + height - 1
    canvas.fill((x - 1, crown, (width - 1) // 2 - 1),
                (x + 1, crown, width // 2 + 1), p["metal"])
    canvas.set_block(x, crown + 1, width // 2, "minecraft:redstone_torch[lit=true]")


def _bridge_stay(points, start, end):
    """Rasterize a slender stay with face contacts at every change of direction."""
    steps = max(abs(b - a) for a, b in zip(start, end))
    point = list(start)
    points.add(start)
    for i in range(1, steps + 1):
        for axis in (0, 1, 2):
            value = start[axis] + ((end[axis] - start[axis]) * i + steps // 2) // steps
            if point[axis] != value:
                point[axis] = value
                points.add(tuple(point))


def build_cable_stayed_bridge(length=129, width=23, deck_y=12, pylon_height=36,
                              *, palette=None, seed=0):
    """Two A-pylons carry an east-west road and paired waterside walks.

    Join a street at x=0 or length-1, at road surface y=deck_y. The two clear
    planked lanes at z=2..3 and width-4..width-3 rise one block on entry.
    The waterway beneath the middle span is open; the pile caps start at y=0.
    """
    _size("length", length, 45)
    _size("width", width, 17)
    _size("deck_y", deck_y, 6)
    _size("pylon_height", pylon_height, 16)
    p = _palette(palette)
    c = VoxelCanvas()
    last, edge, middle = length - 1, width - 1, width // 2
    towers = ((length - 1) // 4, last - (length - 1) // 4)
    c.fill((0, deck_y, 0), (last, deck_y, edge), p["paving"])
    c.fill((0, deck_y, 5), (last, deck_y, edge - 5), p["road"])
    for x in (0, last):
        c.fill((x, 0, 1), (x, deck_y - 1, edge - 1), p["paving"])
    # Longitudinal edge fascia and recessed girders pick up the transverse ribs.
    for z in (0, edge):
        c.fill((0, deck_y - 1, z), (last, deck_y - 1, z), p["structure"])
    for z in range(3, middle, 6):
        for girder_z in (z, edge - z):
            c.fill((0, deck_y - 2, girder_z), (last, deck_y - 1, girder_z), p["trim"])
    for x in range(0, length, 6):
        c.fill((x, deck_y - 1, 1), (x, deck_y - 1, edge - 1), p["metal"])

    # Both sidewalks finish flush at the abutments and rise on real stair treads.
    planks = _landmark_wood_form(p, "planks")
    treads = _landmark_wood_form(p, "stairs")
    for lo, hi, curb in ((1, 3, 4), (edge - 3, edge - 1, edge - 4)):
        for x in (0, last):
            c.fill((x, deck_y, lo), (x, deck_y, hi), planks)
        c.fill((2, deck_y + 1, lo), (last - 2, deck_y + 1, hi), planks)
        c.fill((2, deck_y + 1, curb), (last - 2, deck_y + 1, curb), p["paving"])
        for x, facing in ((1, "east"), (last - 1, "west")):
            c.fill((x, deck_y + 1, lo), (x, deck_y + 1, hi), _state(treads, facing=facing))
            c.set_block(x, deck_y + 1, curb, p["curb"])
        c.fill((3, deck_y + 2, curb), (last - 3, deck_y + 2, curb), p["curb"])
        for x in range(5, last - 3, 8):
            c.set_block(x, deck_y + 1, curb, p["light"])
    for z in (0, edge):
        c.fill((0, deck_y + 1, z), (last, deck_y + 1, z), p["structure"])
        _landmark_rail(c, [(x, z) for x in range(length)], deck_y + 2, p["rail"])

    # Use intermediate lane dashes only where a carriageway has room for them.
    stripes = [middle]
    for offset in range(4, min(middle, edge - middle) - 6, 4):
        stripes.extend((middle - offset, middle + offset))
    for z in stripes:
        for x in range(2, length, 8):
            c.fill((x, deck_y, z), (min(x + 3, last), deck_y, z), p["marking"])
    if width >= 21:
        for z in (5, edge - 5):
            c.fill((0, deck_y, z), (last, deck_y, z), p["marking"])

    # Alternate the bank carrying the first fixture. Solid lamp heads illuminate
    # the carriageway; the open-air towers and navigation span have no interior.
    first = random.Random(seed).randrange(2)
    for i, (z, direction) in enumerate(((4, 1), (edge - 4, -1))):
        lamp = VoxelCanvas()
        _urban_lamp(lamp, p, 0, 0, direction)
        for x in range(6 + 7 * ((i + first) % 2), last - 4, 16):
            if all(abs(x - tower) > 2 for tower in towers):
                c.paste(lamp, (x, deck_y, z))

    stay_cells = set()
    for tower in towers:
        _bridge_tower(c, p, tower, deck_y, width, pylon_height)
        limits = (2, last // 2 - 2) if tower == towers[0] else (last // 2 + 2, last - 2)
        for limit in limits:
            reach = abs(limit - tower)
            direction = 1 if limit > tower else -1
            stays = max(2, min(8, (reach + 1) // 6))
            for i in range(1, stays + 1):
                anchor = tower + direction * (3 + (reach - 3) * i // stays)
                rise = pylon_height - 4 - (stays - i) * pylon_height // (4 * stays)
                inset = _bridge_leg_inset(rise, pylon_height, width)
                for z, socket_z in ((0, inset), (edge, edge - inset)):
                    c.fill((anchor, deck_y + 2, z), (anchor, deck_y + 4, z), p["metal"])
                    c.set_block(anchor, deck_y + 3, z, p["accent"])
                    end = (tower + direction, deck_y + rise, socket_z)
                    _bridge_stay(stay_cells, (anchor, deck_y + 4, z), end)
    by_level = {}
    for x, y, z in stay_cells:
        if c.get_block(x, y, z) == AIR:
            by_level.setdefault(y, []).append((x, z))
    for y, points in by_level.items():
        _residence_rail(c, points, y, "minecraft:iron_bars")
    return c


def _station_train_shed(c, p, width, south, islands):
    """A glazed barrel with full-height arch ribs, open webs and a ridge lantern."""
    middle = (south + 1) / 2
    radius = (south - 1) / 2
    heights = {z: 11 + round(10 * (1 - ((z - middle) / radius) ** 2))
               for z in range(1, south + 1)}
    left, right = 1, width - 2
    bays = max(3, round((right - left) / 8))
    frames = [left + round(i * (right - left) / bays) for i in range(bays + 1)]
    ridge = int(middle)

    # Each step has a glazed vertical return, including the clerestory upstand.
    for z, y in heights.items():
        cap = y + 2 if abs(z - ridge) <= 1 else y
        sides = [heights[n] + (2 if abs(n - ridge) <= 1 else 0)
                 for n in (z - 1, z + 1) if n in heights]
        c.fill((left, min(cap, *sides), z), (right, cap, z), p["glass"])
        if z in (1, south):
            c.fill((left, y, z), (right, y, z), p["accent"])
        elif z in (ridge - 1, ridge + 1):
            c.fill((left, cap, z), (right, cap, z), p["metal"])
        elif abs(z - middle) > radius * 0.72:
            c.fill((left, y, z), (right, y, z), p["ceiling"])

    for z in (1, south):
        c.fill((left, 9, z), (right, 9, z), p["structure"])
    for x in range(left + 2, right, 5):
        c.set_block(x, heights[ridge] + 2, ridge, p["light"])
    for x in frames:
        for z, y in heights.items():
            neighbor = min(heights.get(z - 1, y), heights.get(z + 1, y))
            top = y + 2 if abs(z - ridge) <= 1 else y
            c.fill((x, neighbor, z), (x, top, z), p["metal"])
            c.fill((x, neighbor - 3, z), (x, y - 3, z), p["ceiling"])
            if (z - 1) % 4 == 0 or z == south:
                c.fill((x, y - 2, z), (x, y - 1, z), p["metal"])
            elif (z - 1) % 4 in (1, 2):
                c.set_block(x, y - ((z - 1) % 4), z, p["metal"])
        for z in (1, south):
            c.fill((x, 1, z), (x, 3, z), p["structure"])
            c.fill((x, 4, z), (x, heights[z] - 1, z), p["metal"])
        for center in islands:
            y = heights[center] - 3
            c.fill((x, y - 2, center), (x, y - 1, center), "chain[axis=y]")
            c.fill((x, y - 3, center - 1), (x, y - 3, center + 1), p["light"])

    # Transfer the south foot of any central arch onto a portal at the bridge.
    mid = width // 2
    c.fill((mid - 2, 7, south - 1), (mid + 2, 9, south), AIR)
    c.fill((mid - 4, 10, south), (mid + 4, 10, south), p["metal"])
    for x in (mid - 4, mid + 4):
        c.fill((x, 1, south), (x, 9, south), p["structure"])

    # The curved hall is one room. Count its air under the local section when
    # the placed-block threshold alone would leave an otherwise large void dark.
    air_count = 0
    if len(c.blocks) <= 10_000:
        for z, roof in heights.items():
            air_count += sum((x, y, z) not in c.blocks for x in range(left + 1, right)
                             for y in range(3, roof))
            if air_count > 10_000:
                break
    if len(c.blocks) > 10_000 or air_count > 10_000:
        for z in range(4, south, 7):
            roof = heights[z]
            for x in range(left + 4, right, 8):
                for y in range(roof - 2, max(8, (roof + 3) // 2) - 1, -6):
                    if c.get_block(x, y, z) == AIR:
                        c.set_block(x, y, z, "light[level=14]")


def _station_platform_board(c, p, x, center, number):
    """A two-sided, pixel-built service number, legible from along the island."""
    route = ("cyan_concrete", "orange_concrete")[number - 1]
    for z in (center - 3, center + 3):
        c.fill((x, 3, z), (x, 6, z), p["metal"])
    c.fill((x, 6, center - 3), (x, 12, center + 3), "black_concrete")
    c.fill((x, 12, center - 3), (x, 12, center + 3), route)
    glyph = (("010", "110", "010", "010", "111"),
             ("111", "001", "111", "100", "111"))[number - 1]
    for row, pixels in enumerate(glyph):
        for column, pixel in enumerate(pixels):
            if pixel == "1":
                # Mirror the inset on the far face to keep both faces readable.
                c.set_block(x - 1, 11 - row, center - 1 + column, "ochre_froglight")
                c.set_block(x + 1, 11 - row, center + 1 - column, "ochre_froglight")


def _station_departure_board(c, x0, x1, z, time, route):
    """Build the clock in blocks so geometry-only schematics retain its digits."""
    digits = {"0": ("111", "101", "101", "101", "111"),
              "1": ("010", "110", "010", "010", "111"),
              "2": ("111", "001", "111", "100", "111"),
              "4": ("101", "101", "111", "001", "001"),
              "5": ("111", "100", "111", "001", "111"),
              "8": ("111", "101", "111", "101", "111"),
              ":": ("0", "1", "0", "1", "0")}
    c.fill((x0, 2, z), (x1, 7, z), "black_concrete")
    c.fill((x0, 2, z + 1), (x1, 2, z + 1), route)
    display = time if x1 - x0 + 1 >= 17 else time[-2:]
    length = sum(len(digits[ch][0]) + 1 for ch in display) - 1
    x = x0 + (x1 - x0 + 1 - length) // 2
    for ch in display:
        for row, pixels in enumerate(digits[ch]):
            for col, pixel in enumerate(pixels):
                if pixel == "1":
                    c.set_block(x + col, 7 - row, z + 1, "ochre_froglight")
        x += len(digits[ch][0]) + 1


def _station_islands(c, p, width, south, rails, rng):
    middle = width // 2
    c.fill((0, 0, 0), (width - 1, 0, south), p["structure"])
    c.fill((0, 1, 0), (width - 1, 1, south), "andesite")
    for track in rails:
        for x in range(width):
            sleeper = "dark_oak_log[axis=z]" if x % 3 == 1 else "gravel"
            c.fill((x, 1, track - 1), (x, 1, track + 1), sleeper)
            if x % 12 == 7:
                c.set_block(x, 1, track, "redstone_block")
                rail = "powered_rail[powered=true,shape=east_west]"
            else:
                rail = "rail[shape=east_west]"
            c.set_block(x, 2, track, rail)

    for i, (first, last) in enumerate(((rails[0] + 1, rails[1] - 1),
                                       (rails[2] + 1, rails[3] - 1))):
        center = (first + last) // 2
        c.fill((1, 1, first), (width - 2, 1, last), p["structure"])
        c.fill((1, 2, first), (width - 2, 2, last), p["paving"])
        for z in (first, last):
            c.fill((1, 2, z), (width - 2, 2, z), "yellow_terracotta")
            for x in range(4, width - 3, 6):
                c.set_block(x, 2, z, p["light"])
        for start in (4, width - 8):
            for offset, facing in ((-2, "south"), (2, "north")):
                c.fill((start, 3, center + offset), (start + 3, 3, center + offset),
                       _state(_landmark_wood_form(p, "stairs"), facing=facing))
        board_x = width - 11 if i == 0 else 10
        _station_platform_board(c, p, board_x, center, i + 1)
        for x in (middle - 9, middle + 9):
            c.set_block(x, 3, center + 2, "barrel[facing=up]")
            c.set_block(x, 4, center + 2, "iron_trapdoor[half=bottom,open=false]")
    for x in range(1, width - 1):
        if rng.randrange(5) == 0:
            c.set_block(x, 1, (rails[1] + rails[2]) // 2, "tuff")


def _station_booking_hall(c, p, width, depth, south):
    mid, west, east, street = width // 2, 3, width - 4, depth - 4
    back = south + 2
    c.fill((0, 0, south + 1), (width - 1, 0, depth - 1), p["paving"])
    c.fill((west, 0, back), (east, 0, street), p["floor"])
    # Low side wings stop at a taller glazed lantern over the principal stair.
    for a, b in ((west, mid - 5), (mid + 5, east)):
        c.fill((a - 1, 8, back - 1), (b + 1, 8, street + 1), p["structure"])
        c.fill((a, 8, back), (b, 8, street), p["ceiling"])
        c.fill((a - 1, 8, street + 1), (b + 1, 8, street + 1), p["accent"])
        for z in (back, street):
            c.fill((a, 1, z), (b, 7, z), p["glass"])
            for x in range(a, b + 1, 5):
                c.fill((x, 1, z), (x, 7, z), p["metal"])
        for z in range(back + 2, street, 4):
            c.set_block((a + b) // 2, 8, z, p["light"])
    for x in (west, east):
        c.fill((x, 1, back), (x, 7, street), p["structure"])
        c.fill((x, 3, back + 2), (x, 6, street - 2), p["glass"])
    # Shaded waiting-room glazing and two low photovoltaic banks above it.
    for x in range(mid + 8, east, 3):
        c.fill((x, 2, street + 1), (x, 6, street + 1), p["wood"])
    for z in (back + 3, back + 7):
        for x in range(mid + 8, east - 1):
            if (x - mid) % 6 != 0:
                c.set_block(x, 9, z, "dark_prismarine_slab[type=bottom]")
                c.set_block(x, 9, z + 1, "dark_prismarine_slab[type=bottom]")
    for x in (mid - 5, mid + 5):
        c.fill((x, 8, back), (x, 12, street), p["glass"])
        for z in (back, street):
            c.fill((x, 1, z), (x, 13, z), p["metal"])
    c.fill((mid - 5, 13, south), (mid + 5, 13, street), p["glass"])
    for x in (mid - 5, mid + 5):
        c.fill((x, 13, south), (x, 13, street), p["ceiling"])
    for z in range(south, street + 1, 4):
        c.fill((mid - 5, 13, z), (mid + 5, 13, z), p["metal"])
        c.set_block(mid, 13, z, p["light"])
    c.fill((mid - 4, 1, street), (mid + 4, 12, street), p["glass"])
    c.fill((mid - 3, 1, street), (mid + 3, 4, street), AIR)
    c.fill((mid - 6, 5, street), (mid + 6, 5, street + 2), p["structure"])
    c.fill((mid - 6, 5, street + 2), (mid + 6, 5, street + 2), p["accent"])
    for x in (mid - 3, mid + 3):
        c.set_block(x, 5, street + 1, p["light"])
    # Backlit analog clock with clipped corners, recess and dark hands.
    for y in range(7, 14):
        for x in range(mid - 3, mid + 4):
            distance = (x - mid) ** 2 + (y - 10) ** 2
            if distance <= 10:
                material = "black_concrete" if distance > 5 else p["light"]
                c.set_block(x, y, street + 1, material)
    c.fill((mid, 10, street + 2), (mid, 12, street + 2), p["trim"])
    c.fill((mid, 10, street + 2), (mid + 1, 10, street + 2), p["trim"])
    # Fixed timetable boards and a recessed counter are visible from the entrance.
    desk_end = mid - 7
    c.fill((west + 2, 1, back + 2), (desk_end, 1, back + 2), p["wood"])
    for x in range(west + 3, desk_end, 4):
        c.set_block(x, 2, back + 2, "lectern[facing=north]")
    _station_departure_board(c, west + 1, desk_end, back, "08:15", "cyan_concrete")
    _station_departure_board(c, mid + 7, east - 1, back, "08:42", "orange_concrete")
    # Street-side waiting room shares the hall without impeding the main flight.
    for z in (back + 4, back + 8):
        c.fill((mid + 8, 1, z), (east - 2, 1, z),
               _state(_landmark_wood_form(p, "stairs"), facing="north"))
    for x in (west + 1, east - 3):
        c.fill((x, 1, street + 2), (x + 2, 1, street + 2), p["curb"])
        c.fill((x, 2, street + 2), (x + 2, 2, street + 2), p["leaves"])


def build_modern_transit_station(width=63, depth=49, *, palette=None, seed=0):
    """An east-west through station with two islands below a glazed train shed.

    Approach the south door at (width//2, 1, depth-4) from the y=0 pavement.
    Its broad stair climbs north to a cross-track concourse at y=6. Descend
    west to island one or east to island two; both platforms have floors at y=2.
    The four live track connectors lie at x=0 and width-1, all at rail y=2.
    """
    _size("width", width, 43)
    _size("depth", depth, 45)
    p = _palette(palette, "glass_skyscraper")
    c = VoxelCanvas()
    mid, south = width // 2, depth - 19
    rails = (3, south // 2 - 2, south // 2 + 2, south - 2)
    islands = ((rails[0] + rails[1]) // 2, (rails[2] + rails[3]) // 2)
    _station_islands(c, p, width, south, rails, random.Random(seed))
    _station_booking_hall(c, p, width, depth, south)
    north, landing = islands[0] - 2, south + 4
    c.fill((mid - 3, 6, north), (mid + 3, 6, landing), p["structure"])
    c.fill((mid - 2, 6, north), (mid + 2, 6, landing), p["paving"])
    for z in range(north + 1, landing + 1, 6):
        for x in (mid - 2, mid + 2):
            c.set_block(x, 6, z, p["light"])
    guards = {(x, north) for x in range(mid - 3, mid + 4)}
    for side, center in ((-1, islands[0]), (1, islands[1])):
        edge = mid + side * 3
        guards.update((edge, z) for z in range(north + 1, landing + 1)
                      if abs(z - center) > 1)
        # Island treads touch the bridge edge at the top and the platform below.
        for step in range(4):
            x, y = edge + side * (step + 1), 6 - step
            state = _state("polished_andesite_stairs", facing="east" if side == -1 else "west")
            c.fill((x, y, center - 1), (x, y, center + 1), state)
            for z in (center - 2, center + 2):
                c.fill((x, 3, z), (x, y, z), p["metal"])
                c.set_block(x, y + 1, z, p["rail"])
        # Bridge piers sit beside the island aisles and outside the train gauge.
        c.fill((edge, 3, center - 2), (edge, 5, center - 2), p["structure"])
    _landmark_rail(c, guards, 7, p["rail"])
    for i in range(6):
        y, z = i + 1, south + 10 - i
        c.fill((mid - 2, y, z), (mid + 2, y, z), "polished_andesite_stairs[facing=north]")
        for x in (mid - 3, mid + 3):
            c.fill((x, 1, z), (x, y, z), p["metal"])
            if i in (0, 3):
                c.set_block(x, y, z, p["light"])
            rail = p["rail"]
            if _landmark_connects(rail):
                rail = _state(rail, north=True, south=True, east=False, west=False)
            c.set_block(x, y + 1, z, rail)
    for x in (mid - 3, mid + 3):
        c.fill((x, 1, landing), (x, 5, landing), p["structure"])
    _station_train_shed(c, p, width, south, islands)
    light_upper_void(c, (mid - 4, 2, south + 3), (mid + 4, 12, depth - 5))
    return c


def _arena_member(c, a, b, material):
    """Join diagonal frame voxels through shared faces so thin braces remain continuous."""
    span = max(abs(end - start) for start, end in zip(a, b))
    previous = a
    c.set_block(*a, material)
    for i in range(1, span + 1):
        x, y, z = (start + ((end - start) * i + span // 2) // span
                   for start, end in zip(a, b))
        c.set_block(previous[0], y, previous[2], material)
        c.set_block(x, y, previous[2], material)
        c.set_block(x, y, z, material)
        previous = (x, y, z)


def _arena_pitch(c, cx, cz, hx, hz, marking):
    """Striped turf, touch lines, halfway circle, penalty areas and netted goals."""
    radius = min(4, hz // 2)
    box_z = max(4, hz // 2 + 1)
    box_depth = max(3, hx // 4)
    for x in range(-hx, hx + 1):
        for z in range(-hz, hz + 1):
            on_circle = abs((x * x + z * z) ** .5 - radius) <= .48
            penalty_box = ((abs(x) == hx - box_depth and abs(z) <= box_z)
                           or (abs(x) >= hx - box_depth and abs(z) == box_z))
            line = abs(x) in (0, hx) or abs(z) == hz or on_circle or penalty_box
            grass = "green_concrete" if ((x + hx) // 4) % 2 else "moss_block"
            c.set_block(cx + x, 0, cz + z, marking if line else grass)
    for sign in (-1, 1):
        end = cx + sign * hx
        back = end + sign
        for z in (cz - 2, cz + 2):
            c.fill((end, 1, z), (end, 3, z), "quartz_pillar[axis=y]")
            c.fill((back, 1, z), (back, 2, z), "white_stained_glass_pane")
        c.fill((end, 3, cz - 2), (end, 3, cz + 2), "quartz_pillar[axis=z]")
        c.fill((back, 1, cz - 1), (back, 2, cz + 1),
               "white_stained_glass_pane[north=true,south=true]")


def _arena_concert(c, p, cx, cz, hx, hz):
    """End stage with a curved thrust, walk-up stair, LED back wall and flown rig."""
    c.fill((cx - hx, 0, cz - hz), (cx + hx, 0, cz + hz), "gray_concrete")
    left, lip = cx - hx + 1, cx - hx + max(5, hx // 2)
    side = max(4, hz - 2)
    for x in range(left, lip + 4):
        for z in range(cz - side, cz + side + 1):
            if x <= lip or (x - lip) ** 2 + (z - cz) ** 2 < 11:
                c.fill((x, 1, z), (x, 2, z), p["road"])
                if abs(z - cz) == side or x == lip + 3:
                    c.set_block(x, 2, z, p["accent"])
    for z in range(cz - 1, cz + 2):
        c.set_block(lip + 4, 1, z, "polished_andesite_stairs[facing=west]")
        c.set_block(lip + 3, 2, z, "polished_andesite_stairs[facing=west]")
    c.fill((left, 3, cz - side), (left, 8, cz + side), p["trim"])
    for z in range(cz - side + 1, cz + side):
        for y in range(4, 8):
            stripe = (z - cz + y) % 8
            shade = ("cyan_concrete" if stripe < 4 else
                     "light_blue_stained_glass" if stripe == 4 else "blue_concrete")
            c.set_block(left + 1, y, z, shade)
    for z in (cz - side, cz + side):
        c.fill((lip, 3, z), (lip, 9, z), p["metal"])
        c.fill((left, 9, z), (lip, 9, z), p["structure"])
        c.fill((lip, 6, z), (lip + 1, 8, z), "black_concrete")
    c.fill((lip, 9, cz - side), (lip, 9, cz + side), p["metal"])
    for z in range(cz - side + 2, cz + side, 3):
        c.set_block(lip, 8, z, p["light"])


def _arena_roof_y(dx, dz, radius, inner, outer, tiers, cx, cz):
    # Higher along the two long sidelines, with a second rise toward the masts.
    ax, az = abs(dx) / cx, abs(dz) / cz
    wave = az * az / max(.01, ax * ax + az * az)
    camber = min(1., max(0., (radius - inner) / (outer + 1 - inner)))
    return tiers + 5 + round(3 * wave + 3 * camber)


def _arena_frames(c, p, cx, cz, core_x, core_z, inner, outer, tiers):
    from math import cos, pi, sin

    # Divide one quadrant by its true perimeter length. This keeps upright spacing
    # even around the fillets and aligns the side frames with the roof outriggers.
    quadrant = core_x + pi * outer / 2 + core_z
    count = max(5, round(quadrant / 8))
    for i in range(count):
        distance = (i + .5) * quadrant / count
        if distance <= core_x:
            bx, bz, nx, nz = distance, -core_z, 0, -1
        elif distance < quadrant - core_z:
            angle = (distance - core_x) / outer
            bx, bz, nx, nz = core_x, -core_z, sin(angle), -cos(angle)
        else:
            bx, bz = core_x, distance - quadrant
            nx, nz = 1, 0
        for sx in (-1, 1):
            for sz in (-1, 1):
                def point(radius, tangent=0):
                    return (cx + sx * round(bx + radius * nx - tangent * nz),
                            cz + sz * round(bz + radius * nz + tangent * nx))

                def roof_point(radius, tangent=0):
                    x, z = point(radius, tangent)
                    y = _arena_roof_y(x - cx, z - cz, radius, inner, outer, tiers, cx, cz)
                    return (x, y, z)

                foot_x, foot_z = point(outer - 2)
                stem_x, stem_z = point(outer)
                stem = (stem_x, tiers + 2, stem_z)
                _arena_member(c, (foot_x, 1, foot_z), stem, p["metal"])
                # The Y bifurcates above the gallery and supports two membrane edges.
                for tangent in (-2, 2):
                    rim = roof_point(outer + 1, tangent)
                    _arena_member(c, stem, rim, p["ceiling"])
                    shoulder = roof_point((outer + inner) / 2, tangent / 2)
                    inside = roof_point(inner + .5)
                    _arena_member(c, (rim[0], rim[1] + 1, rim[2]),
                                  (shoulder[0], shoulder[1] + 1, shoulder[2]), p["metal"])
                    _arena_member(c, (shoulder[0], shoulder[1] + 1, shoulder[2]),
                                  (inside[0], inside[1] + 1, inside[2]), p["metal"])
                c.set_block(inside[0], inside[1] - 1, inside[2], p["light"])
                x, z = point(outer - 6)
                c.set_block(x, tiers - 1, z, p["light"])


def _arena_entries(c, p, cx, cz, core_x, core_z, outer, tiers):
    # Each gate faces its own public approach. The sheltered central bay stays level
    # all the way to the event floor, with ticket counters outside its clear width.
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        shell = (core_x if dx else core_z) + outer - 3

        def position(u, radius, y):
            return (cx + dx * radius - dz * u, y, cz + dz * radius + dx * u)

        for u in (-5, 5):
            c.fill(position(u, shell, 1), position(u, shell, 5), p["structure"])
            c.fill(position(u, shell + 2, 1), position(u, shell + 2, 4), p["metal"])
            c.set_block(*position(u, shell + 3, 3), p["light"])
        c.fill(position(-5, shell, 5), position(5, shell + 4, 5), p["accent"])
        c.fill(position(-5, shell + 4, 5), position(5, shell + 4, 5), p["trim"])
        for u in (-3, 3):
            c.set_block(*position(u, shell + 3, 5), p["light"])

        # Scoreboards hang behind the last rows at the two ends.
        if dx:
            board = shell - 2
            c.fill(position(-4, board, tiers + 3), position(4, board, tiers + 6), p["trim"])
            for u in (-3, 3):
                c.fill(position(u, board, tiers + 7),
                       position(u, board, tiers + 8), p["metal"])
            for sign in (-1, 1):
                for u, y in ((1, 4), (2, 4), (2, 5)):
                    c.set_block(*position(sign * u, board, tiers + y), p["light"])


def build_modern_stadium_arena(width=89, depth=73, tiers=6, *, event="pitch",
                               palette=None, seed=0):
    """Four-gate stadium with a ground concourse, rising bowl and oculus canopy.

    All four cardinal approaches meet the event floor at y=0. A pair of aisles
    flanks each field tunnel and climbs to the rear promenade at y=tiers.
    Set event="concert" for a walk-up west stage; the pitch runs lengthwise on X.
    Width must be at least 4*tiers+51 and depth at least 4*tiers+43.
    """
    from math import hypot

    _size("tiers", tiers, 4, 10)
    _size("width", width, 4 * tiers + 51)
    _size("depth", depth, 4 * tiers + 43)
    if event not in ("pitch", "concert"):
        raise ValueError("event must be 'pitch' or 'concert'")
    p = _palette(palette, "glass_skyscraper")
    c = VoxelCanvas()
    cx, cz = width // 2, depth // 2
    seat_end = 8 + 2 * tiers
    outer, inner = seat_end + 6, 8 + tiers * .9
    core_x = (width - 1) // 2 - outer - 3
    core_z = (depth - 1) // 2 - outer - 3
    colors = ("dark_prismarine_stairs", "warped_stairs", "prismarine_brick_stairs")
    offset = random.Random(seed).randrange(len(colors))
    roof_cells = []
    for x in range(width):
        dx = x - cx
        for z in range(depth):
            dz = z - cz
            edge_x, edge_z = max(0, abs(dx) - core_x), max(0, abs(dz) - core_z)
            radius = hypot(edge_x, edge_z)
            cross = min(abs(dx), abs(dz))
            if radius > outer + 3.1 and cross > 5:
                continue
            # Cast one floor under the field and stands; undercrofts stay hollow.
            ground = p["paving"]
            if 5.5 <= radius < 7:
                ground = p["road"]
            if radius >= outer - 3 and cross in (3, 5):
                ground = p["accent"]
            c.set_block(x, 0, z, ground)

            if 8 <= radius < seat_end:
                j = int((radius - 8) // 2)
                level, back = j + 1, (radius - 8) % 2 >= 1
                tunnel = cross <= 2
                if level >= 4 or not tunnel:
                    aisle = cross <= 4 or (edge_z > edge_x and
                                           abs(abs(dx) - max(7, core_x - 2)) <= 1)
                    deck = p["structure"]
                    if aisle:
                        deck = p["paving"] if back else "smooth_stone_slab[type=bottom]"
                    c.set_block(x, level, z, deck)
                    # The riser connects the consecutive row plates at the nose.
                    if not back and (level >= 5 or not tunnel):
                        c.set_block(x, level - 1, z, p["structure"])
                    if back and not aisle:
                        if edge_x > edge_z:
                            facing = "west" if dx < 0 else "east"
                        else:
                            facing = "north" if dz < 0 else "south"
                        section = (abs(dx) + abs(dz)) // 8
                        chair = colors[(section + j // 3 + offset) % len(colors)]
                        c.set_block(x, level + 1, z, chair + "[facing=" + facing + "]")
            if seat_end <= radius < outer - 2:
                c.set_block(x, tiers, z, p["floor"])
            if outer - 3.6 <= radius < outer - 2.15:
                # Dark spandrels articulate the continuous recessed glazed drum.
                for y in range(1, tiers + 8):
                    if cross <= 4 and y < 5:
                        continue
                    mullion = y in (1, tiers, tiers + 5)
                    c.set_block(x, y, z, p["structure"] if mullion else p["glass"])
            if inner <= radius < outer + 1.6:
                y = _arena_roof_y(dx, dz, radius, inner, outer, tiers, cx, cz)
                edge = radius < inner + 1.2 or radius >= outer + .3
                fabric = p["ceiling"]
                if seat_end + 1 <= radius < seat_end + 3:
                    fabric = p["glass"]
                c.set_block(x, y, z, p["trim"] if edge else fabric)
                if edge:
                    c.set_block(x, y - 1, z, p["accent"])
                roof_cells.append((x, y, z, radius))

    if event == "pitch":
        _arena_pitch(c, cx, cz, core_x + 3, core_z + 3, p["marking"])
    else:
        _arena_concert(c, p, cx, cz, core_x + 3, core_z + 3)
    _arena_frames(c, p, cx, cz, core_x, core_z, inner, outer, tiers)
    _arena_entries(c, p, cx, cz, core_x, core_z, outer, tiers)

    # Ticket/refreshment kiosks open outward onto the lower circuit.
    for sign_x in (-1, 1):
        for sign_z in (-1, 1):
            x = cx + sign_x * max(7, core_x - 2)
            z = cz + sign_z * (core_z + seat_end - 1)
            c.fill((x - 2, 1, z), (x + 2, 1, z), p["wood"])
            c.fill((x - 2, 3, z), (x + 2, 3, z), p["accent"])
            for xx in (x - 2, x + 2):
                c.set_block(xx, 2, z, p["metal"])
            c.set_block(x, 3, z, p["light"])

    # Limit invisible light to air under the membrane and the gallery soffits.
    # The oculus stays open to sky. Physical floodlights remain on each outrigger.
    large = len(c.blocks) > 10_000
    if not large:
        large = sum(c.get_block(x, h, z) == AIR for x, y, z, _ in roof_cells
                    for h in range(tiers + 1, y)) > 10_000
    if large:
        for x, y, z, radius in roof_cells:
            if (x - cx) % 7 or (z - cz) % 7:
                continue
            if c.get_block(x, y - 3, z) == AIR:
                c.set_block(x, y - 3, z, "minecraft:light[level=14]")
            if seat_end - 1 <= radius < outer - 3 and c.get_block(x, tiers - 2, z) == AIR:
                c.set_block(x, tiers - 2, z, "minecraft:light[level=13]")
    return c


def _neon_shop_shell(c, p, left, right, front, roof):
    """A glazed display bay with flush entrances, deep jambs and side windows."""
    door = (left + right + 1) // 2
    c.fill((left, 0, 2), (right, 0, front), p["floor"])
    for floor, ceiling in ((0, 7), (7, roof)):
        c.fill((left, floor + 1, 2), (right, ceiling - 1, 2), p["wall"])
        c.fill((left + 2, ceiling - 3, 2), (right - 2, ceiling - 2, 2), p["glass"])
        for x in (left, right):
            c.fill((x, floor + 1, 2), (x, ceiling - 1, front), p["structure"])
            for z in range(4, front - 2, 5):
                c.fill((x, floor + 2, z), (x, ceiling - 3, min(front - 2, z + 2)), p["glass"])
            foot = 3 if floor == 0 else floor + 1
            c.fill((x, foot, front + 1), (x, ceiling, front + 1), p["trim"])
        c.fill((left + 1, floor + 1, front), (right - 1, ceiling - 1, front), p["glass"])
        for x in (left + 3, right - 3):
            c.fill((x, floor + 1, front), (x, ceiling - 1, front), p["trim"])
        c.fill((left, ceiling, 2), (right, ceiling, front + 1), p["structure"])
        c.fill((left + 1, ceiling, 3), (right - 1, ceiling, front - 1), p["floor"])
        for x in range(left + 6, right - 1, 6):
            for z in range(6, front, 7):
                c.set_block(x, ceiling, z, p["light"])
    c.fill((door - 1, 3, front + 1), (door + 2, 3, front + 1), p["metal"])
    for dx, hinge in ((0, "right"), (1, "left")):
        _residence_door(c, door + dx, 0, front, hinge=hinge)
    _residence_door(c, right - 4, 0, 2, facing="north")
    c.fill((right - 5, 3, 2), (right - 3, 3, 2), p["metal"])
    return door


def _neon_stair(c, p, left, base, rise):
    """Run north along the west wall. Both landings open onto the aisle to the east."""
    stair_x = left + 2
    top = base + rise
    low_z = 5 if base == 0 else 7
    high_z = low_z + rise - 1
    c.fill((stair_x, top, low_z), (stair_x + 1, top, high_z), AIR)
    for i in range(rise):
        z, y = high_z - i, base + i + 1
        c.fill((stair_x, y, z), (stair_x + 1, y, z), "polished_andesite_stairs[facing=north]")
        if i:
            c.fill((stair_x, y - 1, z), (stair_x + 1, y - 1, z), p["wood"])
    for x in (stair_x - 1, stair_x + 2):
        _landmark_rail(c, [(x, z) for z in range(low_z, high_z + 1)], top + 1, p["rail"])


def _neon_fittings(c, p, left, right, front, shop, rng):
    door = (left + right + 1) // 2
    # Counters leave a straight aisle inside the double doors. Casework faces the aisle.
    c.fill((right - 3, 1, 4), (right - 2, 1, 8), p["wood"])
    c.set_block(right - 3, 2, 8, "lectern[facing=west]")
    if shop == 0:
        c.set_block(right - 2, 2, 4, "smoker[facing=west]")
        c.set_block(right - 2, 2, 5, "water_cauldron[level=3]")
        for floor in (0, 7):
            for x in range(left + 5, right - 1, 4):
                if x <= door + 1 and x + 1 >= door:
                    continue
                for z, direction in ((front - 5, "north"), (front - 3, "south")):
                    c.fill((x, floor + 1, z), (x + 1, floor + 1, z),
                           _state("spruce_stairs", facing=direction))
                c.set_block(x, floor + 1, front - 4, "smooth_quartz_slab[type=top]")
            c.set_block(right - 1, floor + 1, front - 1, p["wood"])
            c.set_block(right - 1, floor + 2, front - 1, "potted_flowering_azalea_bush")
    elif shop == 1:
        c.set_block(right - 2, 2, 4, "brewing_stand")
        c.fill((right - 1, 1, front - 5), (right - 1, 4, front - 3), "red_concrete")
        c.fill((right - 2, 2, front - 5), (right - 2, 3, front - 3), "honeycomb_block")
        # Paired banks of upholstered cinema seats face a screen above the street-side doors.
        for z in range(6, front - 2, 3):
            for x in range(left + 6, right - 1):
                if x != door + 1:
                    c.set_block(x, 8, z, "crimson_stairs[facing=north]")
        c.fill((left + 6, 9, front - 1), (right - 2, 15, front - 1), p["trim"])
        c.fill((left + 7, 10, front - 1), (right - 3, 14, front - 1), "smooth_quartz")
    else:
        # Low record bins, sleeves and a listening counter along the opposite wall.
        for floor in (0, 7):
            for z in range(5, front - 2, 4):
                c.fill((right - 4, floor + 1, z), (right - 2, floor + 1, z), "bookshelf")
                for x in range(right - 4, right - 1):
                    color = rng.choice(("cyan", "magenta", "yellow", "purple"))
                    c.set_block(x, floor + 2, z, color + "_carpet")
            c.fill((left + 4, floor + 1, front - 2), (left + 6, floor + 1, front - 2), "note_block")
            for x in (left + 4, left + 6):
                c.set_block(x, floor + 2, front - 2, "black_carpet")
            c.set_block(left + 5, floor + 2, front - 2, "polished_blackstone_button[face=floor,facing=north]")


def _neon_marquee(c, p, left, right, front, shop):
    """Mount a steaming cup, PIX cinema lettering and a beamed eighth-note pair."""
    colors = ("orange", "pink", "cyan")
    tubes = ("ochre_froglight", "pearlescent_froglight", "verdant_froglight")
    patterns = (
        ("..#.#....", ".#.#.....", ".........", "######...", "#....###.",
         "#....#.#.", ".#####.#.", "..###....", "#######.."),
        ("###.###.#.#", "#.#..#..#.#", "###..#...#.", "#....#..#.#", "#...###.#.#"),
        ("...#####", "...#...#", "...#####", "...#...#", "...#...#",
         ".###.###", "###.###."),
    )
    pattern = patterns[shop]
    mid = (left + right + 1) // 2
    width = len(pattern[0])
    start = mid - width // 2
    top = (16, 14, 17)[shop]
    bottom = top - len(pattern) + 1
    for y in range(bottom - 1, top + 2):
        inset = int(y in (bottom - 1, top + 1) and shop != 1)
        c.fill((start - 1 + inset, y, front + 1), (start + width - inset, y, front + 1), p["trim"])
    for row, pixels in enumerate(pattern):
        for col, pixel in enumerate(pixels):
            if pixel == "#":
                x, y = start + col, top - row
                c.set_block(x, y, front + 1, tubes[shop])
                c.set_block(x, y, front + 2, colors[shop] + "_stained_glass")
    # Each marquee has its own silhouette even from the end of the street.
    for x in range(left + 1, right):
        border = min(x - left, right - x)
        projection = (min(border, 3), 4 if border >= 2 else 3, 3 if border > 2 else 2)[shop]
        c.fill((x, 4, front + 1), (x, 4, front + projection), p["trim"])
        c.set_block(x, 4, front + projection, colors[shop] + "_concrete")
        if x % 3 == 0:
            c.set_block(x, 4, front + projection - 1, tubes[shop])
        if shop == 1:
            c.set_block(x, 5, front + projection, tubes[shop] if x % 2 else "red_concrete")
        elif shop == 2 and x % 3 == 0:
            c.fill((x, 5, front + 1), (x, 5, front + projection), p["accent"])
    if shop == 0:
        for x in (left + 2, left + 4, right - 3):
            c.fill((x, 8, front + 1), (x, 13, front + 1), p["wood"])
    elif shop == 1:
        for x in (left + 1, right - 1):
            for dx, height in ((0, 19), (1 if x == left + 1 else -1, 21)):
                c.fill((x + dx, 6, front + 1), (x + dx, height, front + 1), p["structure"])
                c.fill((x + dx, 16, front + 2), (x + dx, height, front + 2), "ochre_froglight")
    else:
        # Double-sided neon blade projects into the public sightline.
        for y in (9, 13):
            c.fill((right - 1, y, front + 1), (right - 1, y, front + 4), p["metal"])
        c.fill((right - 1, 8, front + 4), (right - 1, 14, front + 5), "cyan_concrete")
        c.fill((right - 1, 9, front + 5), (right - 1, 13, front + 5), "sea_lantern")


def build_neon_commercial_street(length=57, depth=25, *, palette=None, seed=0):
    """South-facing café, cinema and record shop on a level waterfront promenade.

    The clear public spine runs along X at z=depth-3, floor y=0. Double doors
    at each shop's midpoint along z=depth-9 lead to sales floors at y=0 and 7.
    The central cinema also has a rear balcony at y=13 over the auditorium.
    """
    _size("length", length, 47)
    _size("depth", depth, 23)
    p = _palette(palette, default="glass_skyscraper")
    c = VoxelCanvas()
    front = depth - 9
    rng = random.Random(seed)
    c.fill((0, 0, 0), (length - 1, 0, depth - 1), p["paving"])
    for z in (front + 1, depth - 4, depth - 1):
        c.fill((0, 0, z), (length - 1, 0, z), _urban_full_curb(p))
    voids = []
    for shop, roof in enumerate((13, 19, 15)):
        left = 1 + (length - 2) * shop // 3
        right = (length - 2) * (shop + 1) // 3
        door = _neon_shop_shell(c, p, left, right, front, roof)
        if shop == 1:
            # The upper circle wraps the stalls; the front half stays double height.
            edge = front - 5
            c.fill((left, 13, 2), (right, 13, edge), p["floor"])
            c.fill((left, 13, edge + 1), (left + 4, 13, front), p["floor"])
            guard = [(x, edge) for x in range(left + 5, right)]
            guard += [(left + 4, z) for z in range(edge, front)]
            _landmark_rail(c, guard, 14, p["rail"])
            c.fill((left + 6, 14, edge - 2), (right - 2, 14, edge - 2), "crimson_stairs[facing=north]")
            voids.append(((left + 5, 8, edge + 1), (right - 1, 18, front - 2)))
        _neon_fittings(c, p, left, right, front, shop, rng)
        _neon_stair(c, p, left, 0, 7)
        if shop == 1:
            _neon_stair(c, p, left, 7, 6)
        # Ground where each landing opens onto the shop, with a wall-mounted sconce.
        for y in (4, 10):
            c.set_block(left + 1, y, 4, p["light"])
            c.set_block(left + 1, y, 3, p["structure"])
        _neon_marquee(c, p, left, right, front, shop)
        if shop == 0:
            c.fill((left, roof, 2), (left, roof, front + 1), "waxed_cut_copper")
            c.fill((left, roof, front + 1), (right, roof, front + 1), "waxed_cut_copper")
            c.set_block(left + 4, 1, front + 3, "spruce_fence")
            c.set_block(left + 4, 2, front + 3, "smooth_quartz_slab[type=bottom]")
            for dx, facing in ((-1, "west"), (1, "east")):
                c.set_block(left + 4 + dx, 1, front + 3, _state("spruce_stairs", facing=facing))
        elif shop == 2:
            # An equalizer wraps the exposed record-store end wall.
            for i, z in enumerate(range(3, front)):
                bars = (2, 3, 5, 3, 2, 4, 6, 4)
                height = bars[i % len(bars)]
                c.fill((right + 1, 7, z), (right + 1, 6 + height, z), p["accent"])
                c.set_block(right + 1, 7 + height, z, "cyan_stained_glass")
        for z in (3, 4):
            c.fill((right - 5, roof + 1, z), (right - 2, roof + 1, z), p["metal"])
        for x in (right - 5, right - 3):
            c.set_block(x, roof + 2, 4, "polished_blackstone_slab[type=bottom]")
        for x in range(left + 3, right - 2, 6):
            c.fill((x, roof, 6), (x + 2, roof, front - 3), "glass")
        # Crossing routes at the door centres stay clear between furniture islands.
        c.fill((door, 0, front + 1), (door + 1, 0, depth - 1), p["floor"])
        _urban_lamp(c, p, left + 1, depth - 1, -1)
        c.fill((left + 3, 1, depth - 1), (door - 2, 1, depth - 1), p["wall"])
        c.fill((left + 3, 2, depth - 1), (door - 2, 2, depth - 1), p["leaves"])
        if shop != 1:
            tree = left + 4
            c.set_block(tree, 2, depth - 1, "stripped_oak_log[axis=y]")
            c.set_block(tree, 3, depth - 1, "stripped_oak_log[axis=y]")
            c.fill((tree - 1, 4, depth - 1), (tree + 1, 4, depth - 2), p["leaves"])
            c.set_block(tree, 5, depth - 1, "flowering_azalea_leaves[persistent=true]")
        c.fill((door + 3, 1, depth - 1), (right - 1, 1, depth - 1), "spruce_stairs[facing=south]")
        voids.append(((left + 5, 1, 3), (right - 1, 6, front - 1)))
    for lower, upper in voids:
        light_upper_void(c, lower, upper)
    return c


def _signature_bounds(width, depth, y, roof):
    # The head is roughly half as wide as the plinth. The bottom two storeys
    # stay plumb and the last third of the shaft converges more quickly.
    fraction = max(0.0, (y - 10) / (roof - 10))
    taper = fraction * (0.65 + 0.35 * fraction)
    dx = round(min((width - 17) // 2, width // 5) * taper)
    dz = round(min((depth - 18) // 2, depth // 5) * taper)
    return 2 + dx, width - 3 - dx, 2 + dz, depth - 5 - dz


class _SignatureTurn:
    """Rotate a horizontal section around the centre of the fixed stair core."""

    def __init__(self, cx, cz, degrees):
        from math import cos, radians, sin
        self.cx, self.cz = cx, cz
        self.cosine, self.sine = cos(radians(degrees)), sin(radians(degrees))

    def cell(self, x, z):
        dx, dz = x - self.cx, z - self.cz
        return (round(self.cx + self.cosine * dx - self.sine * dz),
                round(self.cz + self.sine * dx + self.cosine * dz))

    def local(self, x, z):
        dx, dz = x - self.cx, z - self.cz
        return (self.cx + self.cosine * dx + self.sine * dz,
                self.cz - self.sine * dx + self.cosine * dz)


def _signature_outline(bounds, turn=None):
    left, right, back, front = bounds
    clip = max(1, min(right - left, front - back) // 6)
    if turn is None:
        cells = {(x, z) for x in range(left, right + 1) for z in range(back, front + 1)
                 if min(x - left, right - x) + min(z - back, front - z) >= clip}
    else:
        corners = [turn.cell(x, z) for x in (left, right) for z in (back, front)]
        xs, zs = zip(*corners)
        cells = set()
        # Classify target block centres in local plan coordinates. Rotating
        # a source bitmap instead can miss cells on the long tilted edges.
        for x in range(min(xs) - 1, max(xs) + 2):
            for z in range(min(zs) - 1, max(zs) + 2):
                lx, lz = turn.local(x, z)
                ex, ez = min(lx - left, right - lx), min(lz - back, front - lz)
                if min(ex, ez) >= -0.5 and ex + ez >= clip - 0.7:
                    cells.add((x, z))
    return cells, _tower_edges(cells), clip


def _signature_strut(c, start, end, material):
    """A stepped rib whose consecutive slices touch by a block face."""
    ax, ay, az = start
    bx, by, bz = end
    previous_x, previous_z = ax, az
    for i in range(by - ay + 1):
        t = i / max(1, by - ay)
        x, z, y = round(ax + t * (bx - ax)), round(az + t * (bz - az)), ay + i
        c.fill((previous_x, y, previous_z), (x, y, previous_z), material)
        c.fill((x, y, previous_z), (x, y, z), material)
        previous_x, previous_z = x, z


def _signature_truss(c, p, bounds, clip, y, bays, previous, turn=None, edges=None):
    """Opposed diagonal members share nodes across the four curtain-wall faces."""
    left, right, back, front = bounds
    phase = 20 - abs(20 - y % 40)
    nodes = {}
    for along_x, wall, sign in ((True, back, -1), (True, front, 1),
                                (False, left, -1), (False, right, 1)):
        a, b = (left + clip, right - clip) if along_x else (back + clip, front - clip)
        # Keep member identities through taper changes. Each twenty-block-high
        # frame contracts sideways with the curtain without losing a node.
        spans = bays[0 if along_x else 1]
        for i in range(spans):
            lo, hi = a + (b - a) * i // spans, a + (b - a) * (i + 1) // spans
            for member, offset in enumerate((phase, 20 - phase)):
                at = lo + (offset * (hi - lo) + 10) // 20
                x, z = (at, wall) if along_x else (wall, at)
                ox, oz = (x, z + sign) if along_x else (x + sign, z)
                if turn is not None:
                    # Seat the projected member on the actual exterior face
                    # of the rasterized pane, including its stepped corners.
                    tx, tz = turn.cell(x, z)
                    dx, dz = ((-turn.sine * sign, turn.cosine * sign) if along_x
                              else (turn.cosine * sign, turn.sine * sign))
                    nearby = ((a, b, nx, nz) for a in range(tx - 1, tx + 2)
                              for b in range(tz - 1, tz + 2) for nx, nz in edges.get((a, b), ()))
                    x, z, nx, nz = min(nearby, key=lambda s: (s[0] - tx) ** 2 + (s[1] - tz) ** 2
                                       - 0.4 * (s[2] * dx + s[3] * dz))
                    ox, oz = x + nx, z + nz
                key = along_x, sign, i, member
                px, pz = previous.get(key, (ox, oz))
                # Overlap the previous course by a face, including the small
                # perpendicular turn where the glazing steps back one block.
                c.fill((px, y, pz), (ox, y, pz), p["metal"])
                c.fill((ox, y, pz), (ox, y, oz), p["metal"])
                # On a sloping face the backing cell can also carry a rib
                # turning in from the previous storey. Leave its steel intact.
                if turn is None or c.get_block(x, y, z) not in (p["metal"], p["light"]):
                    c.set_block(x, y, z, p["trim"])
                c.set_block(ox, y, oz, p["light"] if y % 20 == 10 else p["metal"])
                nodes[key] = ox, oz
    return nodes


def _signature_stairs(c, p, cx, cz, roof):
    north, south = cz - 3, cz + 3
    # Punch the shaft afterwards so plate edges and ceiling fixtures never
    # close the headroom. Crossovers are level across both two-wide flights.
    c.fill((cx - 2, 1, north + 1), (cx + 2, roof + 2, south - 1), AIR)
    for y in range(0, roof + 1, 5):
        outward = 1 if y % 10 else -1
        landing = north if outward == 1 else south
        c.fill((cx - 2, y, landing), (cx + 2, y, landing), p["floor"])
        c.fill((cx - 2, y + 1, landing), (cx + 2, y + 2, landing), AIR)
        if y == roof:
            break
        x = cx + 1 if outward == 1 else cx - 2
        tread = _state("polished_andesite_stairs", facing="south" if outward == 1 else "north")
        for i in range(1, 6):
            z = landing + outward * i
            c.fill((x, y + i - 1, z), (x + 1, y + i - 1, z), p["structure"])
            c.fill((x, y + i, z), (x + 1, y + i, z), tread)
    for x in (cx - 3, cx + 3):
        c.fill((x, 1, north + 1), (x, roof + 1, south - 1), p["structure"])
        for y in range(3, roof, 5):
            c.fill((x, y, cz - 1), (x, y + 1, cz + 1), p["glass"])
            c.set_block(x, y, cz, p["light"])
    c.fill((cx, 1, cz), (cx, roof, cz), p["wood"])


def _signature_office(c, p, bounds, cx, cz, y, ceiling, level, seed, floor_cells=None, roof_cells=None):
    left, right, back, front = bounds
    # North desks alternate with shared south conference tables. The aisles
    # on either side of the centrally glazed stair never run into a desk.
    for z, sign in ((back + 2, 1), (front - 2, -1)):
        for x in range(left + 3, right - 2, 6):
            if floor_cells is not None:
                common = [k for k in range(back, front + 1)
                          if all((a, k) in floor_cells for a in (x, x + 1, x + 2))]
                if len(common) < 7:
                    continue
                z = min(common) + 2 if sign == 1 else max(common) - 2
                bay = ((x, y + 1, z), (x + 1, y + 1, z), (x + 2, y + 1, z),
                       (x + 1, y + 2, z), (x + 1, y + 1, z + sign))
                if any(c.get_block(*pos) != AIR for pos in bay):
                    continue
            if x <= cx + 2 and x + 2 >= cx - 2 and min(abs(z - cz), abs(z + sign - cz)) <= 3:
                continue
            c.set_block(x, y + 1, z, p["wood"])
            c.fill((x + 1, y + 1, z), (x + 2, y + 1, z), "smooth_quartz_slab[type=top]")
            if (level + seed + x) % 3 != 0:
                c.set_block(x + 1, y + 2, z, "black_carpet")
            seat = _state("dark_oak_stairs", facing="south" if sign == 1 else "north")
            c.set_block(x + 1, y + 1, z + sign, seat)
            if roof_cells is not None and (x + 1, z) in roof_cells:
                c.set_block(x + 1, ceiling - 1, z, p["light"])
    for x in (left + 3, right - 3):
        for z in (back + 3, front - 3):
            if roof_cells is not None and not all((a, z) in roof_cells for a in (x, x + (1 if x < cx else -1))):
                continue
            c.fill((x, ceiling - 1, z), (x + (1 if x < cx else -1), ceiling - 1, z), p["light"])


def _signature_lobby(c, p, width, depth):
    cx, front = width // 2, depth - 5
    # Timber-lined porte-cochere behind the double-height truss portals.
    c.fill((cx - 2, 1, front), (cx + 2, 4, depth - 1), AIR)
    c.fill((cx - 4, 5, front), (cx + 4, 5, depth - 1), p["trim"])
    c.fill((cx - 3, 5, front + 1), (cx + 3, 5, depth - 2), _residence_board(p))
    for x in (cx - 3, cx + 3):
        c.fill((x, 1, front + 1), (x, 4, front + 1), p["metal"])
    for x in (cx - 4, cx + 4):
        c.fill((x, 1, depth - 1), (x, 4, depth - 1), p["accent"])
        c.set_block(x + (1 if x < cx else -1), 5, front + 2, p["light"])
    for x in (5, width - 6):
        for z in range(7, front - 4, 6):
            c.fill((x, 8, z), (x, 9, z), "chain[axis=y]")
            c.set_block(x, 7, z, p["light"])
    # West waiting salon and east reception island flank the entry to the core.
    c.fill((5, 1, front - 5), (7, 1, front - 5), "dark_oak_stairs[facing=north]")
    c.fill((5, 1, front - 7), (7, 1, front - 7), "smooth_quartz_slab[type=bottom]")
    c.fill((width - 10, 1, front - 5), (width - 6, 1, front - 5), p["wood"])
    c.fill((width - 10, 2, front - 5), (width - 6, 2, front - 5), "smooth_quartz_slab[type=bottom]")
    c.set_block(width - 6, 1, front - 6, p["wood"])


def _signature_garden(c, p, bounds, y, cx, cz, rng, turn=None):
    left, right, back, front = bounds
    canopy = p["leaves"]
    if parse_blockstate(canopy)[0].endswith("_leaves"):
        canopy = _state(canopy, persistent=True)
    # Twin specimen beds are seen through the recessed winter-garden glass.
    for x, z in ((left + 5, back + 5), (right - 5, front - 5)):
        if turn is not None:
            x, z = turn.cell(x, z)
        c.fill((x - 1, y, z - 1), (x + 1, y, z + 1), p["soil"])
        c.fill((x, y + 1, z), (x, y + 4, z), "stripped_oak_log[axis=y]")
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                distance = abs(dx) + abs(dz)
                if distance in (1, 2):
                    c.set_block(x + dx, y + 4, z + dz, canopy)
                if distance <= 1:
                    c.set_block(x + dx, y + 5, z + dz, canopy)
        c.set_block(x - 1, y + 1, z + 1, rng.choice(("allium", "azure_bluet", "fern")))
    for x in range(left + 4, right - 2, 5):
        # A continuous timber gallery looks out across individual planter boxes.
        px, pz = turn.cell(x, back + 1) if turn else (x, back + 1)
        c.set_block(px, y + 1, pz, p["soil"])
        c.set_block(px, y + 2, pz, canopy)
    for x in (left + 3, right - 3):
        bx, bz = turn.cell(x, cz) if turn else (x, cz)
        c.fill((bx, y + 1, bz - 1), (bx, y + 1, bz + 1),
               _state("spruce_stairs", facing="west" if x < cx else "east"))
        for z in (back + 4, front - 4):
            lx, lz = turn.cell(x, z) if turn else (x, z)
            c.fill((lx, y + 8, lz), (lx, y + 9, lz), "chain[axis=y]")
            c.set_block(lx, y + 7, lz, p["light"])
    if turn is None:
        c.fill((cx - 1, y + 1, front - 2), (cx + 1, y + 3, front - 2), AIR)
    else:
        # Open the whole local doorway on a diagonal, including stair-step returns.
        dx, dz = turn.cell(cx, front - 2)
        for x in range(dx - 3, dx + 4):
            for z in range(dz - 3, dz + 4):
                lx, lz = turn.local(x, z)
                if abs(lx - cx) <= 1.6 and abs(lz - front + 2) <= 1.1:
                    c.fill((x, y + 1, z), (x, y + 3, z), AIR)


def _signature_crown(c, p, bounds, cx, cz, roof, turn=None):
    left, right, back, front = bounds
    _, edges, _ = _signature_outline(bounds, turn)
    _landmark_rail(c, edges, roof + 1, p["rail"])
    # A translucent mechanical lantern backlights four pairs of flying ribs.
    for y in range(roof + 1, roof + 7):
        for x in range(cx - 3, cx + 4):
            for z in range(cz - 4, cz + 5):
                if x not in (cx - 3, cx + 3) and z not in (cz - 4, cz + 4) and y < roof + 6:
                    continue
                rib = x in (cx - 3, cx + 3) and z in (cz - 4, cz + 4)
                state = p["accent"] if rib or y == roof + 6 else p["glass"]
                c.set_block(x, y, z, state)
    exit_z = cz - 4 if (roof // 5) % 2 else cz + 4
    c.fill((cx - 1, roof + 1, exit_z), (cx + 1, roof + 3, exit_z), AIR)
    outer_z = exit_z + (-1 if exit_z < cz else 1)
    side_exit = None
    if all((x, outer_z) in edges or c.get_block(x, roof, outer_z) == AIR
           for x in range(cx - 1, cx + 2)):
        landing_z = cz - 3 if exit_z < cz else cz + 3
        for sign in (-1, 1):
            if (cx + 4 * sign, landing_z) not in edges and c.get_block(cx + 4 * sign, roof, landing_z) != AIR:
                side_exit = (cx + 3 * sign, landing_z)
                break
    c.fill((cx - 2, roof + 6, cz), (cx + 2, roof + 6, cz), p["light"])
    peak = (cx + 2, roof + 15, cz)
    for x in (left + 2, right - 2):
        for z in (back + 2, front - 2):
            sx, sz = x + (1 if x < cx else -1), z + (1 if z < cz else -1)
            ax, az = turn.cell(x, z) if turn else (x, z)
            sx, sz = turn.cell(sx, sz) if turn else (sx, sz)
            shoulder = (sx, roof + (5 if x < cx else 9), sz)
            _signature_strut(c, (ax, roof, az), shoulder, p["metal"])
            _signature_strut(c, shoulder, peak, p["metal"])
            c.set_block(*shoulder, p["light"])
    c.fill(peak, (cx + 2, roof + 18, cz), p["metal"])
    c.fill((cx + 2, roof + 19, cz), (cx + 2, roof + 20, cz), "end_rod[facing=up]")
    c.set_block(cx + 2, roof + 21, cz, "lightning_rod[facing=up]")
    return side_exit


def build_supertall_signature_tower(width=35, depth=33, floors=24, *, palette=None, seed=0,
                                    twist_degrees=0):
    """Tapered diagrid tower, south walk-in lobby, sky garden and sail crown.

    The five-wide south entry is centered at (width//2, 0, depth-5). The
    lobby and mid-tower garden each have ten blocks between floor plates.
    Garden Y=5*(floors//2+1), roof Y=5*(floors+2), mast tip Y=roof+21.
    A two-wide return stair serves every occupied level and the roof.
    Optionally rotate the shaft up to 30 degrees either way about that fixed
    core. Positive rotation is clockwise in a north-up plan. The rotation
    starts above the lobby, pauses at the sky garden and ends at the roof.
    """
    _size("width", width, 23)
    _size("depth", depth, 23)
    _size("floors", floors, 8)
    if type(twist_degrees) not in (float, int) or not -30 <= twist_degrees <= 30:
        raise ValueError("twist_degrees must be a number from -30 to 30")
    c = VoxelCanvas()
    p = _palette(palette, default="glass_skyscraper")
    cx, cz = width // 2, depth // 2
    garden = 5 * (floors // 2 + 1)
    roof = 5 * (floors + 2)
    levels = [y for y in range(0, roof + 1, 5) if y not in (5, garden + 5)]
    c.fill((0, 0, 0), (width - 1, 0, depth - 1), p["paving"])
    profiles = {}
    def turn_at(y):
        if twist_degrees == 0 or y <= 10:
            return None
        rise = min(y - 10, garden - 10) + max(0, y - garden - 10)
        return _SignatureTurn(cx, cz, twist_degrees * rise / (roof - 20))

    def profile(bounds, turn):
        if turn is not None:
            return _signature_outline(bounds, turn)
        if bounds not in profiles:
            profiles[bounds] = _signature_outline(bounds)
        return profiles[bounds]

    previous = set()
    previous_nodes = {}
    base = _signature_bounds(width, depth, 0, roof)
    profiles[base] = _signature_outline(base)
    clip = profiles[base][2]
    bays = tuple(max(1, (span - 2 * clip + 5) // 11)
                 for span in (base[1] - base[0], base[3] - base[2]))
    for y in range(roof + 1):
        winter = garden < y < garden + 10
        bounds = _signature_bounds(width, depth, garden if winter else y, roof)
        left, right, back, front = bounds
        skin = (left + 2, right - 2, back + 2, front - 2) if winter else bounds
        turn = turn_at(y)
        cells, edges, clip = profile(skin, turn)
        # Flash the small ledge left as the curtain steps towards its point.
        if cells is not previous and not winter:
            for x, z in previous - cells:
                c.set_block(x, y, z, p["trim"])
            if turn is not None:
                for x, z in cells - previous:
                    c.set_block(x, y, z, p["trim"])
        if y in levels:
            for x, z in cells:
                c.set_block(x, y, z, p["wood"] if y == garden else p["floor"])
        for x, z in edges:
            if y in levels:
                material = p["accent"] if y in (garden, garden + 10, roof) else p["trim"]
            else:
                lx, lz = turn.local(x, z) if turn else (x, z)
                mullion = (min(abs(lx - skin[0]), abs(lx - skin[1])) < 1 and (round(lz) - cz) % 6 == 3
                           or min(abs(lz - skin[2]), abs(lz - skin[3])) < 1 and (round(lx) - cx) % 6 == 3)
                material = p["structure"] if mullion else p["glass"]
            c.set_block(x, y, z, material)
        if winter:
            previous_nodes = {}
            for x in (left + 2, right - 2):
                for z in (back + 2, front - 2):
                    px, pz = turn.cell(x, z) if turn else (x, z)
                    c.set_block(px, y, pz, p["accent"])
        else:
            previous_nodes = _signature_truss(c, p, bounds, clip, y, bays, previous_nodes, turn, edges)
        previous = cells
    _signature_lobby(c, p, width, depth)
    for level, (y, ceiling) in enumerate(zip(levels, levels[1:])):
        bounds = _signature_bounds(width, depth, y, roof)
        turn = turn_at(y)
        if y == garden:
            _landmark_rail(c, profile(bounds, turn)[1], y + 1, p["rail"])
            _signature_garden(c, p, bounds, y, cx, cz, random.Random(seed), turn)
        elif y:
            floor_cells, roof_cells = None, None
            if twist_degrees:
                floor_cells = profile(bounds, turn)[0]
                roof_bounds = _signature_bounds(width, depth, ceiling, roof)
                roof_cells = profile(roof_bounds, turn_at(ceiling))[0]
                xs, zs = zip(*floor_cells)
                bounds = (min(xs), max(xs), min(zs), max(zs))
            _signature_office(c, p, bounds, cx, cz, y, ceiling, level, seed, floor_cells, roof_cells)
    side_exit = _signature_crown(c, p, _signature_bounds(width, depth, roof, roof), cx, cz, roof, turn_at(roof))
    _signature_stairs(c, p, cx, cz, roof)
    if side_exit:
        # The extra width lets the exit turn behind the toe of a crown rib.
        x, z = side_exit
        c.fill((x, roof + 1, z), (x, roof + 3, z + (1 if z < cz else -1)), AIR)
    # Keep all invisible supplementary lights inside the glazing at both ends
    # of the tall room, beyond the guarded stair flights and visible fixtures.
    for y in (0, garden):
        left, right, back, front = _signature_bounds(width, depth, y, roof)
        inset = 3 if y else 1
        skin = (left + inset - 1, right - inset + 1, back + inset - 1, front - inset + 1)
        # The clipped corners are deliberately outside this light survey.
        turn = turn_at(y)
        if turn is not None:
            cells, edges, _ = profile(skin, turn)
            inside = cells - edges.keys()
            # Cover the rotated room with short axial strips. Every source
            # lies under the roof and behind the faceted glazing.
            zs = [z for _, z in inside]
            for first, last in ((min(zs), cz - 4), (cz - 3, cz + 3), (cz + 4, max(zs))):
                for start in range(first, last + 1, 6):
                    end = min(start + 5, last)
                    row = {x for x, z in inside if z == start and (x, end) in inside}
                    if not row:
                        continue
                    spans = [(min(row), max(row))]
                    if cz - 3 <= start <= cz + 3:
                        spans = [(min(row), cx - 4), (cx + 4, max(row))]
                    for a, b in spans:
                        light_upper_void(c, (a, y + 1, start), (b, y + 9, end))
            continue
        edge_margin = max(1, profiles[skin][2])
        for z0, z1 in ((back + inset, cz - 4), (cz + 4, front - inset)):
            light_upper_void(c, (left + inset + edge_margin, y + 1, z0),
                             (right - inset - edge_margin, y + 9, z1))
    return c
