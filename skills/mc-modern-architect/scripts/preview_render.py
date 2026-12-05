"""Draw a six-view, block-scale architectural contact sheet as a standard RGB PNG.

The projections omit invisible light blocks. Block states influence some colors (e.g.
log ends and copper bulbs), but do not require any Minecraft model resources.
North is -Z. The isometric camera looks down from the southeast.
"""

from __future__ import annotations

import math
import os
import struct
import tempfile
import zlib
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Protocol


_Color = tuple[int, int, int]
_Point = tuple[int, int, int]
_Bounds = tuple[_Point, _Point]
_Box = tuple[int, int, int, int]


class _Canvas(Protocol):
    @property
    def blocks(self) -> Mapping[_Point, str]: ...

    def bounds(self) -> _Bounds | None: ...


_WIDTH, _HEIGHT = 1080, 704
_PAPER = (238, 236, 226)
_CARD = (250, 248, 239)
_LINE = (206, 207, 191)
_GRID = (224, 224, 209)
_INK = (39, 61, 57)
_MUTED = (85, 102, 90)
_BRASS = (183, 143, 77)
_COS30 = math.sqrt(3) / 2

# Self-contained 5x7 capitals. Each byte encodes one row, left to right.
_GLYPHS = {
    "A":"0e11111f111111", "B":"1e11111e11111e", "C":"0f10101010100f",
    "D":"1e11111111111e", "E":"1f10101e10101f", "F":"1f10101e101010",
    "G":"0f10101311110f", "H":"1111111f111111", "I":"0e04040404040e",
    "J":"0702020212120c", "K":"11121418141211", "L":"1010101010101f",
    "M":"111b1515111111", "N":"11191915131311", "O":"0e11111111110e",
    "P":"1e11111e101010", "Q":"0e11111115120d", "R":"1e11111e141211",
    "S":"0f10100e01011e", "T":"1f040404040404", "U":"1111111111110e",
    "V":"11111111110a04", "W":"11111115151b11", "X":"11110a040a1111",
    "Y":"11110a04040404", "Z":"1f01020408101f", "0":"0e11131519110e",
    "1":"040c040404040e", "2":"0e11010204081f", "3":"1e01010e01011e",
    "4":"02060a121f0202", "5":"1f10101e01011e", "6":"0e10101e11110e",
    "7":"1f010204080808", "8":"0e11110e11110e", "9":"0e11110f01010e",
    ",":"00000000000408", "-":"0000001f000000", "/":"01020204080810",
    " ":"00000000000000",
}
_FONT = {letter: bytes.fromhex(rows) for letter, rows in _GLYPHS.items()}


class _Raster:
    def __init__(self) -> None:
        self.data = bytearray(bytes(_PAPER) * (_WIDTH * _HEIGHT))

    def rect(self, x0: int, y0: int, x1: int, y1: int, color: _Color) -> None:
        x0, x1 = max(0, x0), min(_WIDTH, x1)
        y0, y1 = max(0, y0), min(_HEIGHT, y1)
        if x0 >= x1 or y0 >= y1:
            return
        stripe = bytes(color) * (x1 - x0)
        start = 3 * (y0 * _WIDTH + x0)
        for _ in range(y0, y1):
            self.data[start:start + len(stripe)] = stripe
            start += _WIDTH * 3

    def polygon(self, points: list[tuple[float, float]], color: _Color) -> None:
        # Sample pixel centers with half-open edges so adjacent faces share a seam.
        edges = [(a, b) for a, b in zip(points, points[1:] + points[:1])
                 if a[1] != b[1]]
        top = max(0, math.ceil(min(y for _, y in points) - 0.5))
        bottom = min(_HEIGHT, math.ceil(max(y for _, y in points) - 0.5))
        for row in range(top, bottom):
            y = row + 0.5
            crossings = [x1 + (x2 - x1) * (y - y1) / (y2 - y1)
                         for (x1, y1), (x2, y2) in edges
                         if min(y1, y2) <= y < max(y1, y2)]
            if crossings:
                self.rect(math.ceil(min(crossings) - 0.5), row,
                          math.ceil(max(crossings) - 0.5), row + 1, color)

    def label(self, x: int, y: int, message: str, size: int, color: _Color) -> None:
        for letter in message:
            for row, bits in enumerate(_FONT[letter]):
                for col in range(5):
                    if bits & (16 >> col):
                        self.rect(x + col * size, y + row * size,
                                  x + (col + 1) * size, y + (row + 1) * size, color)
            x += 6 * size

    def png(self) -> bytes:
        def chunk(kind: bytes, data: bytes) -> bytes:
            return (struct.pack(">I", len(data)) + kind + data +
                    struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))

        stride = _WIDTH * 3
        rows = b"".join(b"\0" + self.data[i:i + stride]
                        for i in range(0, len(self.data), stride))
        header = struct.pack(">IIBBBBB", _WIDTH, _HEIGHT, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


_WOODS: dict[str, tuple[_Color, _Color]] = {
    # family: (cut timber, bark)
    "dark_oak": ((91, 66, 45), (70, 52, 37)),
    "pale_oak": ((213, 203, 179), (112, 104, 100)),
    "spruce": ((147, 108, 70), (85, 63, 48)),
    "birch": ((209, 186, 136), (216, 207, 179)),
    "oak": ((180, 145, 93), (106, 86, 60)),
    "jungle": ((177, 130, 92), (98, 83, 54)),
    "acacia": ((177, 102, 71), (114, 109, 95)),
    "mangrove": ((144, 76, 63), (88, 69, 58)),
    "cherry": ((223, 176, 170), (95, 68, 73)),
    "bamboo": ((198, 177, 101), (151, 145, 76)),
    "crimson": ((129, 75, 92), (100, 47, 68)),
    "warped": ((63, 139, 130), (54, 94, 92)),
}
_DYES: dict[str, _Color] = {
    "light_blue": (87, 157, 192), "light_gray": (160, 163, 149),
    "white": (226, 225, 211), "orange": (209, 124, 55),
    "magenta": (172, 93, 163), "yellow": (226, 183, 67), "lime": (128, 173, 65),
    "pink": (218, 148, 161), "gray": (83, 91, 92), "cyan": (55, 140, 150),
    "purple": (129, 87, 155), "blue": (68, 91, 153), "brown": (129, 92, 64),
    "green": (96, 128, 58), "red": (178, 76, 65), "black": (49, 52, 55),
}
# Specific finishes precede their parent material.
_MATERIALS: tuple[tuple[str, _Color], ...] = (
    ("red_sandstone", (186, 115, 65)), ("sandstone", (216, 197, 147)),
    ("red_nether_brick", (121, 64, 64)), ("nether_brick", (77, 54, 63)),
    ("mud_brick", (155, 122, 94)), ("resin", (214, 122, 49)),
    ("deepslate_tile", (74, 81, 89)), ("deepslate", (91, 97, 102)),
    ("blackstone", (69, 67, 76)), ("end_stone", (213, 208, 151)),
    ("glowstone", (218, 170, 92)), ("redstone", (154, 72, 61)),
    ("lodestone", (135, 144, 144)), ("budding_amethyst", (156, 125, 183)),
    ("dark_prismarine", (68, 111, 102)), ("prismarine", (104, 160, 142)),
    ("mossy", (118, 133, 102)), ("moss", (109, 143, 78)),
    ("tuff", (122, 136, 124)), ("calcite", (215, 211, 196)),
    ("quartz", (224, 218, 199)), ("granite", (165, 124, 106)),
    ("diorite", (184, 183, 168)), ("andesite", (145, 150, 147)),
    ("basalt", (95, 98, 105)), ("dripstone", (152, 126, 105)),
    ("cobblestone", (137, 142, 132)), ("stone_brick", (151, 155, 145)),
    ("brick", (172, 105, 85)), ("stone", (152, 154, 145)),
    ("sea_lantern", (168, 213, 194)), ("soul_lantern", (94, 196, 207)),
    ("lantern", (242, 180, 78)), ("soul_torch", (99, 195, 210)),
    ("torch", (238, 177, 77)), ("candle", (236, 211, 150)),
    ("chain", (92, 101, 100)), ("iron", (174, 179, 170)),
    ("gold", (221, 184, 82)), ("amethyst", (160, 129, 189)),
    ("obsidian", (61, 56, 73)), ("snow", (230, 236, 226)),
    ("ice", (153, 194, 208)), ("grass", (122, 155, 80)),
    ("fern", (96, 140, 81)), ("vine", (94, 136, 72)),
    ("podzol", (125, 96, 64)), ("dirt", (144, 113, 77)),
    ("mud", (109, 97, 89)), ("gravel", (155, 151, 139)),
    ("sand", (215, 202, 157)), ("clay", (161, 169, 178)),
    ("terracotta", (175, 119, 89)), ("lava", (232, 132, 51)),
    ("water", (85, 145, 169)), ("hay", (189, 158, 77)),
    ("barrel", (155, 116, 73)), ("bookshelf", (151, 105, 73)),
    ("campfire", (212, 151, 75)), ("bone", (212, 205, 174)),
    ("pumpkin", (193, 131, 56)), ("netherrack", (129, 78, 76)),
)


@lru_cache(maxsize=4096)
def _base_color(state: str, axis: str) -> _Color:
    name, _, properties = state.partition("[")
    name = name.rsplit(":", 1)[-1]
    if "leaves" in name or "sapling" in name or "leaf_litter" in name:
        if "cherry" in name:
            return (211, 148, 161)
        if "pale_oak" in name:
            return (154, 164, 139)
        if "spruce" in name:
            return (74, 108, 89)
        if "azalea" in name:
            return (112, 144, 81)
        return (97, 137, 76)
    if "copper" in name:
        if "bulb" in name and "lit=true" in properties:
            return (234, 176, 96)
        if "oxidized" in name:
            return (83, 154, 130)
        if "weathered" in name:
            return (111, 150, 124)
        if "exposed" in name:
            return (171, 133, 105)
        return (193, 124, 90)
    if "glass" in name:
        if "tinted" in name:
            return (110, 99, 121)
        for prefix, color in _DYES.items():
            if name.startswith(prefix + "_"):
                r, g, b = ((part * 3 + 210 * 2) // 5 for part in color)
                return r, g, b
        return (153, 196, 199)
    for family, (cut, bark) in _WOODS.items():
        if name.startswith((family + "_", "stripped_" + family + "_")):
            if name.endswith(("_log", "_wood", "_stem", "_hyphae")):
                if name.startswith("stripped_"):
                    return cut
                if name.endswith(("_log", "_stem")):
                    grain = next((part[-1] for part in properties.rstrip("]").split(",")
                                  if part.startswith("axis=")), "y")
                    if axis == grain:
                        return cut
                return bark
            return cut
    for prefix, color in _DYES.items():
        if name.startswith(prefix + "_") and any(token in name for token in
                ("wool", "carpet", "concrete", "terracotta", "banner", "bed", "candle")):
            if "terracotta" in name:
                r, g, b = ((part * 3 + clay * 2) // 5
                           for part, clay in zip(color, (157, 110, 87)))
                return r, g, b
            return color
    for token, color in _MATERIALS:
        if token in name:
            return color
    return (154, 145, 130)


def _shade(state: str, axis: str, pos: _Point, light: float) -> _Color:
    x, y, z = pos
    # Small, repeatable block variation preserves the reading of large flat walls.
    noise = ((x * 17 ^ y * 11 ^ z * 7) % 9) - 4
    r, g, b = (min(255, max(0, round(value * light) + noise))
               for value in _base_color(state, axis))
    return r, g, b


def _frame(image: _Raster, box: _Box, title: str, legend: str) -> _Box:
    x0, y0, x1, y1 = box
    image.rect(x0, y0, x1, y1, _LINE)
    image.rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, _CARD)
    image.label(x0 + 16, y0 + 15, title, 2, _INK)
    image.label(x1 - 16 - len(legend) * 6, y0 + 18, legend, 1, _MUTED)
    image.rect(x0 + 14, y0 + 40, x1 - 14, y0 + 41, _LINE)
    body = (x0 + 14, y0 + 50, x1 - 14, y1 - 12)
    for y in range(body[1] + 6, body[3], 18):
        for x in range(body[0] + 6, body[2], 18):
            image.rect(x, y, x + 1, y + 1, _GRID)
    return body


def _ortho(image: _Raster, body: _Box, blocks: Mapping[_Point, str],
           bounds: _Bounds, direction: str) -> None:
    # Each triplet selects the horizontal, vertical and depth coordinates.
    # The signs convert screen axes to right/down and depth to nearest = largest.
    axes = {"TOP": (0, 1, 2, 1, 1, 1), "NORTH": (0, -1, 1, -1, 2, -1),
            "SOUTH": (0, 1, 1, -1, 2, 1), "EAST": (2, -1, 1, -1, 0, 1),
            "WEST": (2, 1, 1, -1, 0, -1)}
    u, us, v, vs, d, ds = axes[direction]
    lo, hi = bounds
    dims = tuple(high - low + 1 for high, low in zip(hi, lo))
    x0, y0, x1, y1 = body
    span = dims[u] if direction == "TOP" else max(dims[0], dims[2])
    scale = min((x1 - x0 - 8) / span, (y1 - y0 - 8) / dims[v], 42.0)
    left = (x0 + x1 - dims[u] * scale) / 2
    top = (y0 + y1 - dims[v] * scale) / 2
    origin_u = lo[u] if us > 0 else hi[u]
    origin_v = lo[v] if vs > 0 else hi[v]
    visible: dict[tuple[int, int], _Point] = {}
    for pos in blocks:
        col, row = (pos[u] - origin_u) * us, (pos[v] - origin_v) * vs
        if scale < 1:
            # Bound the depth buffer by screen resolution for huge sparse builds.
            col, row = math.floor((col + 0.5) * scale), math.floor((row + 0.5) * scale)
        key = col, row
        old = visible.get(key)
        if old is None or pos[d] * ds > old[d] * ds or (pos[d] == old[d] and pos > old):
            visible[key] = pos

    axis = "xyz"[d]
    factor = 1.04 if direction == "TOP" else 1.0
    size = max(1.0, scale)
    for (col, row), pos in visible.items():
        px = round(left + col * size)
        py = round(top + row * size)
        right = round(left + (col + 1) * size)
        bottom = round(top + (row + 1) * size)
        state = blocks[pos]
        color = _shade(state, axis, pos, factor)
        image.rect(px, py, right, bottom, color)
        if scale >= 5:
            # A thin edge occurs only at a depth change or exterior boundary.
            previous = visible.get((col, row - 1))
            if previous is None or pos[d] != previous[d]:
                image.rect(px, py, right, py + 1, _shade(state, axis, pos, factor * 0.82))
            previous = visible.get((col - 1, row))
            if previous is None or pos[d] != previous[d]:
                image.rect(px, py, px + 1, bottom, _shade(state, axis, pos, factor * 0.88))


def _iso(image: _Raster, body: _Box, blocks: Mapping[_Point, str], origin: _Point) -> None:
    ox, oy, oz = origin
    x0, y0, x1, y1 = body
    # Accumulate projected bounds from occupied blocks, including all cube corners.
    min_u = min_v = math.inf
    max_u = max_v = -math.inf
    for x, y, z in blocks:
        dx, dy, dz = x - ox, y - oy, z - oz
        u, v = dx - dz, dx + dz - 2 * dy
        min_u, max_u = min(min_u, u - 1), max(max_u, u + 1)
        min_v, max_v = min(min_v, v - 2), max(max_v, v + 2)
    scale = min((x1 - x0 - 12) / ((max_u - min_u) * _COS30),
                (y1 - y0 - 10) / ((max_v - min_v) * 0.5), 72.0)
    a, b = _COS30 * scale, 0.5 * scale
    left = x0 + ((x1 - x0) - (max_u - min_u) * a) / 2
    upper = y0 + ((y1 - y0) - (max_v - min_v) * b) / 2

    # A line of sight through one projected center has a single nearest voxel.
    # For subpixel voxels this also bounds the buffer by the size of the panel.
    nearest: dict[tuple[int, int], tuple[int, _Point, bool, bool, bool]] = {}
    for pos in blocks:
        x, y, z = pos
        east = (x + 1, y, z) not in blocks
        south = (x, y, z + 1) not in blocks
        top = (x, y + 1, z) not in blocks
        if not (east or south or top):
            continue
        dx, dy, dz = x - ox, y - oy, z - oz
        u, v = dx - dz, dx + dz - 2 * dy
        if scale < 1:
            u = math.floor(left + (u - min_u) * a)
            v = math.floor(upper + (v - min_v) * b)
        key = u, v
        candidate = (dx + dy + dz, pos, east, south, top)
        if key not in nearest or candidate > nearest[key]:
            nearest[key] = candidate
    if scale < 1:
        for (px, py), (_, pos, east, south, top) in nearest.items():
            if top:
                axis, light = "y", 1.10
            elif south:
                axis, light = "z", 0.93
            else:
                axis, light = "x", 0.76
            image.rect(px, py, px + 1, py + 1, _shade(blocks[pos], axis, pos, light))
        return

    # Along a camera ray all three world coordinates increase. Sorting by their
    # sum is a valid back-to-front order for non-overlapping, axis-aligned cubes.
    for (u, v), (_, pos, east, south, top) in sorted(nearest.items(), key=lambda item: item[1]):
        px, py = left + (u - min_u) * a, upper + (v - min_v) * b
        state = blocks[pos]
        if south:
            image.polygon([(px - a, py + b), (px, py + scale),
                           (px, py), (px - a, py - b)], _shade(state, "z", pos, 0.93))
        if east:
            image.polygon([(px, py + scale), (px + a, py + b),
                           (px + a, py - b), (px, py)], _shade(state, "x", pos, 0.76))
        if top:
            image.polygon([(px, py - scale), (px + a, py - b),
                           (px, py), (px - a, py - b)], _shade(state, "y", pos, 1.10))


def render_preview(canvas: _Canvas, path: str | os.PathLike[str]) -> Path:
    """Write a PNG with four elevations, a north-up plan and a southeast isometric."""
    image = _Raster()
    blocks = canvas.blocks
    bounds = canvas.bounds()
    image.rect(0, 0, _WIDTH, 64, _INK)
    image.rect(24, 16, 28, 48, _BRASS)
    image.label(42, 22, "ARCHITECTURE PREVIEW", 3, _CARD)
    summary = f"{len(blocks):,} BLOCKS"
    if bounds:
        dims = [high - low + 1 for low, high in zip(*bounds)]
        summary = f"X {dims[0]}   Y {dims[1]}   Z {dims[2]}     /     " + summary
    text_size = 2 if len(summary) <= 54 else 1
    image.label(_WIDTH - 25 - len(summary) * 6 * text_size,
                (64 - 7 * text_size) // 2, summary, text_size, _CARD)

    # The header describes the export. Frame and occlude geometry using only visible blocks.
    light_states = {state for state in set(blocks.values())
                    if state.partition("[")[0] in ("light", "minecraft:light")}
    if light_states:
        blocks = {pos: state for pos, state in blocks.items() if state not in light_states}
        if blocks:
            bounds = (tuple(min(pos[i] for pos in blocks) for i in range(3)),
                      tuple(max(pos[i] for pos in blocks) for i in range(3)))

    iso_body = _frame(image, (24, 84, 664, 452), "ISOMETRIC", "FROM SOUTHEAST")
    plan_body = _frame(image, (676, 84, 1056, 452), "TOP VIEW", "NORTH UP")
    bodies = [iso_body, plan_body]
    if bounds and blocks:
        _iso(image, iso_body, blocks, bounds[0])
        _ortho(image, plan_body, blocks, bounds, "TOP")
    for i, (direction, legend) in enumerate((
            ("NORTH", "E - W"), ("SOUTH", "W - E"), ("EAST", "S - N"), ("WEST", "N - S"))):
        x = 24 + 261 * i
        body = _frame(image, (x, 468, x + 249, 680), direction, legend)
        bodies.append(body)
        if bounds and blocks:
            _ortho(image, body, blocks, bounds, direction)
    if not blocks:
        for x0, y0, x1, y1 in bodies:
            image.label((x0 + x1 - 9 * 6) // 2, (y0 + y1 - 7) // 2,
                        "NO BLOCKS", 1, _MUTED)

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = image.png()
    temporary = tempfile.NamedTemporaryFile(dir=output.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(payload)
        os.replace(temporary_path, output)
    finally:
        temporary_path.unlink(missing_ok=True)
    return output
