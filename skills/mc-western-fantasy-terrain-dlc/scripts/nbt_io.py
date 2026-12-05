"""Java NBT and block-state I/O for Sponge v2 and modern Litematica schematics.

Canvas coordinates are relative to the paste origin. Import flattens regions and
discards descriptive metadata and exterior air margins. The sparse canvas models
all three vanilla air variants as air. Entity, biome and tick data raise
ValueError on import unless the caller explicitly requests blocks_only=True.
"""

from __future__ import annotations

import gzip
import math
import struct
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, TypeAlias, cast

if __package__:
    from .builder_core import AIR, Point, VoxelCanvas
    from .version_compat import format_blockstate, parse_blockstate
else:
    from builder_core import AIR, Point, VoxelCanvas
    from version_compat import format_blockstate, parse_blockstate


END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE, BYTE_ARRAY = range(8)
STRING, LIST, COMPOUND, INT_ARRAY, LONG_ARRAY = range(8, 13)
_SCALARS = {BYTE: ">b", SHORT: ">h", INT: ">i", LONG: ">q", FLOAT: ">f", DOUBLE: ">d"}
_MAX_INT = 2**31 - 1
_LONG_MASK = 2**64 - 1


@dataclass(frozen=True)
class Tag:
    """A typed NBT value. Lists carry their element ID and unnamed payloads."""

    type_id: int
    value: Payload


Compound: TypeAlias = dict[str, Tag]
TagList: TypeAlias = tuple[int, list["Payload"]]
Payload: TypeAlias = int | float | str | bytes | list[int] | Compound | TagList
Bounds: TypeAlias = tuple[Point, Point]


def _exact(stream: BinaryIO, count: int) -> bytes:
    # A large, truncated array should fail at EOF without a speculative allocation.
    first = stream.read(min(count, 1 << 20))
    if len(first) == count:
        return first
    chunks = bytearray(first)
    while len(chunks) < count:
        data = stream.read(min(count - len(chunks), 1 << 20))
        if not data:
            raise ValueError("Truncated NBT payload")
        chunks.extend(data)
    return bytes(chunks)


def _string(stream: BinaryIO) -> str:
    length = int.from_bytes(_exact(stream, 2), "big")
    data = _exact(stream, length)
    # Java writes UTF-16 code units as modified UTF-8, including lone surrogates.
    text = data.replace(b"\xc0\x80", b"\x00").decode("utf-8", "surrogatepass")
    if text.isascii():
        return text
    if any(ord(ch) > 0xFFFF for ch in text):
        raise ValueError("Unexpected four-byte UTF-8 character in Java NBT string")
    return text.encode("utf-16-be", "surrogatepass").decode("utf-16-be", "surrogatepass")


def _write_string(stream: BinaryIO, text: str) -> None:
    if text.isascii():
        data = text.encode("ascii")
    else:
        units = struct.iter_unpack(">H", text.encode("utf-16-be", "surrogatepass"))
        data = "".join(chr(unit) for (unit,) in units).encode("utf-8", "surrogatepass")
    data = data.replace(b"\x00", b"\xc0\x80")
    if len(data) > 65535:
        raise ValueError("Java NBT string exceeds 65535 encoded bytes")
    stream.write(len(data).to_bytes(2, "big") + data)


def _validate_type(type_id: int, *, allow_end: bool = False) -> None:
    if not (0 if allow_end else 1) <= type_id <= LONG_ARRAY:
        raise ValueError(f"Invalid NBT tag type {type_id}")


def _read_payload(stream: BinaryIO, kind: int) -> Payload:
    if kind in _SCALARS:
        fmt = _SCALARS[kind]
        return struct.unpack(fmt, _exact(stream, struct.calcsize(fmt)))[0]
    if kind == STRING:
        return _string(stream)
    if kind == COMPOUND:
        fields: Compound = {}
        while (child := _exact(stream, 1)[0]) != END:
            _validate_type(child)
            name = _string(stream)
            if name in fields:
                raise ValueError(f"Duplicate compound field {name!r}")
            fields[name] = Tag(child, _read_payload(stream, child))
        return fields
    if kind == LIST:
        child, count = struct.unpack(">Bi", _exact(stream, 5))
        _validate_type(child, allow_end=count <= 0)
        return child, [_read_payload(stream, child) for _ in range(count)]
    count = int.from_bytes(_exact(stream, 4), "big", signed=True)
    if count < 0:
        raise ValueError("Negative NBT array length")
    if kind == BYTE_ARRAY:
        return _exact(stream, count)
    fmt = ">i" if kind == INT_ARRAY else ">q"
    data = _exact(stream, count * struct.calcsize(fmt))
    return [value for (value,) in struct.iter_unpack(fmt, data)]


def read_nbt(binary_stream: BinaryIO) -> tuple[str, Tag]:
    """Read one named, uncompressed, big-endian tag from the current position."""
    kind = _exact(binary_stream, 1)[0]
    _validate_type(kind)
    return _string(binary_stream), Tag(kind, _read_payload(binary_stream, kind))


def _write_payload(stream: BinaryIO, kind: int, value: Payload) -> None:
    if kind in _SCALARS:
        stream.write(struct.pack(_SCALARS[kind], value))
    elif kind == STRING:
        _write_string(stream, cast(str, value))
    elif kind == COMPOUND:
        for name, child in cast(Compound, value).items():
            write_nbt(stream, name, child)
        stream.write(b"\x00")
    elif kind == LIST:
        child_type, items = cast(TagList, value)
        _validate_type(child_type, allow_end=not items)
        stream.write(struct.pack(">Bi", child_type, len(items)))
        for item in items:
            _write_payload(stream, child_type, item)
    elif kind == BYTE_ARRAY:
        data = cast(bytes, value)
        stream.write(struct.pack(">i", len(data)))
        stream.write(data)
    else:
        numbers = cast(list[int], value)
        stream.write(struct.pack(">i", len(numbers)))
        fmt = "i" if kind == INT_ARRAY else "q"
        # Bound the struct argument list even for large region arrays.
        for start in range(0, len(numbers), 8192):
            chunk = numbers[start:start + 8192]
            stream.write(struct.pack(f">{len(chunk)}{fmt}", *chunk))


def write_nbt(binary_stream: BinaryIO, name: str, tag: Tag) -> None:
    """Write one named, uncompressed, big-endian tag to the current position."""
    _validate_type(tag.type_id)
    binary_stream.write(bytes([tag.type_id]))
    _write_string(binary_stream, name)
    try:
        _write_payload(binary_stream, tag.type_id, tag.value)
    except (struct.error, OverflowError) as exc:
        raise ValueError(f"Invalid NBT payload for {name!r}: {exc}") from exc


def _root(path: str | Path) -> Compound:
    try:
        with gzip.open(path, "rb") as stream:
            _, root = read_nbt(stream)
            if stream.read(1):
                raise ValueError("Trailing data after root NBT tag")
    except EOFError as exc:
        raise ValueError("Truncated gzip stream") from exc
    if root.type_id != COMPOUND:
        raise ValueError("Schematic root must be a compound")
    return cast(Compound, root.value)


def _save(path: str | Path, root_name: str, fields: Compound) -> None:
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
    try:
        with temporary_path.open("wb") as file:
            with gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as stream:
                write_nbt(stream, root_name, Tag(COMPOUND, fields))
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _field(fields: Compound, name: str, kind: int) -> Payload:
    tag = fields.get(name)
    if tag is None or tag.type_id != kind:
        raise ValueError(f"Expected NBT tag {kind} for {name!r}")
    return tag.value


def _integer(fields: Compound, name: str, kind: int = INT) -> int:
    return cast(int, _field(fields, name, kind))


def _block_only(fields: Compound, names: tuple[str, ...]) -> None:
    for name in names:
        if name in fields:
            tag = fields[name]
            value = cast(TagList, tag.value)[1] if tag.type_id == LIST else tag.value
            if value:
                raise ValueError(f"Block-only import cannot preserve {name}")


def _export_extent(canvas: VoxelCanvas) -> tuple[Point, Point]:
    minimum, maximum = canvas.bounds() or ((0, 0, 0), (0, 0, 0))
    size = cast(Point, tuple(end - start + 1 for start, end in zip(minimum, maximum)))
    if math.prod(size) > _MAX_INT:
        raise ValueError("Schematic volume exceeds the format's signed int capacity")
    return minimum, size


def _canonical(state: str) -> str:
    name, properties = parse_blockstate(state)
    return format_blockstate(name, properties)


def _states(canvas: VoxelCanvas) -> tuple[list[str], dict[str, int]]:
    canonical = {state: _canonical(state) for state in set(canvas.blocks.values())}
    palette = [AIR] + sorted(set(canonical.values()) - {AIR})
    numbers = {state: index for index, state in enumerate(palette)}
    return palette, {state: numbers[value] for state, value in canonical.items()} | {AIR: 0}


def _points(minimum: Point, size: Point) -> Iterator[Point]:
    x0, y0, z0 = minimum
    width, height, length = size
    for y in range(y0, y0 + height):
        for z in range(z0, z0 + length):
            for x in range(x0, x0 + width):
                yield x, y, z


def _varint(value: int) -> bytes:
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def _varints(data: bytes) -> Iterator[int]:
    value = shift = 0
    for byte in data:
        if shift == 28 and byte > 7:
            raise ValueError("Palette VarInt exceeds a nonnegative 32-bit integer")
        value |= (byte & 127) << shift
        if byte < 128:
            yield value
            value = shift = 0
        else:
            shift += 7
    if shift:
        raise ValueError("Unterminated palette VarInt")


def read_schem(path: str | Path, *, blocks_only: bool = False) -> VoxelCanvas:
    """Read Sponge v2 block states, optionally discarding entities and biomes."""
    return read_schem_with_version(path, blocks_only=blocks_only)[0]


def read_schem_with_version(
    path: str | Path, *, blocks_only: bool = False
) -> tuple[VoxelCanvas, int]:
    """Read Sponge Schematic v2 and its declared Minecraft DataVersion."""
    root = _root(path)
    if _integer(root, "Version") != 2:
        raise ValueError("Expected Sponge Schematic version 2")
    data_version = _integer(root, "DataVersion")
    if not blocks_only:
        _block_only(root, ("BlockEntities", "TileEntities", "Entities", "BiomeData", "BiomePalette"))
    size = cast(Point, tuple(_integer(root, key, SHORT) & 65535 for key in ("Width", "Height", "Length")))
    if 0 in size:
        raise ValueError("Sponge dimensions must be positive")
    minimum: Point = (0, 0, 0)
    if "Offset" in root:
        offset = cast(list[int], _field(root, "Offset", INT_ARRAY))
        if len(offset) != 3:
            raise ValueError("Expected three coordinates in Sponge Offset")
        minimum = (offset[0], offset[1], offset[2])
    if "Metadata" in root:
        metadata = cast(Compound, _field(root, "Metadata", COMPOUND))
        we_keys = ("WEOffsetX", "WEOffsetY", "WEOffsetZ")
        if any(key in metadata for key in we_keys):
            # WorldEdit's root Offset is the source world minimum. Its metadata
            # records the minimum relative to the clipboard paste origin.
            minimum = cast(Point, tuple(_integer(metadata, key) for key in we_keys))
    lookup: dict[int, str] = {}
    palette = cast(Compound, _field(root, "Palette", COMPOUND))
    for state in palette:
        index = _integer(palette, state)
        if index < 0 or index in lookup:
            raise ValueError(f"Invalid or duplicate Sponge palette index {index}")
        lookup[index] = _canonical(state)
    if "PaletteMax" in root and max(lookup, default=-1) >= _integer(root, "PaletteMax"):
        raise ValueError("Sponge palette index exceeds PaletteMax")
    data = cast(bytes, _field(root, "BlockData", BYTE_ARRAY))
    if len(data) < math.prod(size):
        raise ValueError("Sponge BlockData is shorter than its dimensions")
    canvas = VoxelCanvas()
    for position, index in zip(_points(minimum, size), _varints(data), strict=True):
        if index not in lookup:
            raise ValueError(f"Unknown Sponge palette index {index}")
        state = lookup[index]
        if state != AIR:
            canvas.set_block(*position, state)
    return canvas, data_version


def write_schem(path: str | Path, canvas: VoxelCanvas, data_version: int = 4189) -> None:
    """Export the occupied bounds as a gzip-compressed Sponge v2 schematic."""
    minimum, size = _export_extent(canvas)
    if max(size) > 65535:
        raise ValueError("Sponge dimensions exceed unsigned short capacity")
    palette, numbers = _states(canvas)
    encoded = {state: _varint(index) for state, index in numbers.items()}
    data = bytearray()
    for position in _points(minimum, size):
        data.extend(encoded[canvas.blocks.get(position, AIR)])
    fields: Compound = {
        "Version": Tag(INT, 2), "DataVersion": Tag(INT, data_version),
        "Offset": Tag(INT_ARRAY, list(minimum)), "PaletteMax": Tag(INT, len(palette)),
        "Metadata": Tag(COMPOUND, {"WEOffset" + axis: Tag(INT, n) for axis, n in zip("XYZ", minimum)}),
        "Palette": Tag(COMPOUND, {state: Tag(INT, i) for i, state in enumerate(palette)}),
        "BlockData": Tag(BYTE_ARRAY, bytes(data)), "BlockEntities": Tag(LIST, (COMPOUND, [])),
    }
    for key, value in zip(("Width", "Height", "Length"), size):
        fields[key] = Tag(SHORT, value if value < 32768 else value - 65536)
    _save(path, "Schematic", fields)


def _vector(point: Point) -> Tag:
    return Tag(COMPOUND, {axis: Tag(INT, n) for axis, n in zip("xyz", point)})


def _read_vector(region: Compound, key: str) -> Point:
    fields = cast(Compound, _field(region, key, COMPOUND))
    return _integer(fields, "x"), _integer(fields, "y"), _integer(fields, "z")


def _palette_entry(state: str) -> Compound:
    name, props = parse_blockstate(state)
    fields = {"Name": Tag(STRING, name)}
    if props:
        fields["Properties"] = Tag(COMPOUND, {k: Tag(STRING, v) for k, v in props.items()})
    return fields


def _read_palette(region: Compound) -> list[str]:
    kind, entries = cast(TagList, _field(region, "BlockStatePalette", LIST))
    if kind != COMPOUND or not entries:
        raise ValueError("Expected a nonempty list of block-state compounds")
    palette: list[str] = []
    for entry in entries:
        fields = cast(Compound, entry)
        name = cast(str, _field(fields, "Name", STRING))
        props: dict[str, str] = {}
        if "Properties" in fields:
            prop_tags = cast(Compound, _field(fields, "Properties", COMPOUND))
            props = {key: cast(str, _field(prop_tags, key, STRING)) for key in prop_tags}
        state = format_blockstate(name, props)
        if state in ("minecraft:cave_air", "minecraft:void_air"):
            state = AIR
        palette.append(state)
    return palette


def _pack(canvas: VoxelCanvas, minimum: Point, size: Point, ids: dict[str, int], bits: int) -> list[int]:
    words = [0] * ((math.prod(size) * bits + 63) // 64)
    x0, y0, z0 = minimum
    width, _, length = size
    for (x, y, z), state in canvas.blocks.items():
        index = ((y - y0) * length + z - z0) * width + x - x0
        word, shift = divmod(index * bits, 64)
        value = ids[state]
        words[word] |= (value << shift) & _LONG_MASK
        if shift + bits > 64:
            words[word + 1] |= value >> (64 - shift)
    for i, word_value in enumerate(words):
        if word_value >= 1 << 63:
            words[i] = word_value - (1 << 64)
    return words


def _unpack(words: list[int], count: int, bits: int) -> Iterator[int]:
    if len(words) != (count * bits + 63) // 64:
        raise ValueError("BlockStates long array length disagrees with the region size and palette")
    mask = (1 << bits) - 1
    for index in range(count):
        word, shift = divmod(index * bits, 64)
        value = (words[word] & _LONG_MASK) >> shift
        if shift + bits > 64:
            value |= words[word + 1] << (64 - shift)
        yield value & mask


def _overlaps(a: Bounds, b: Bounds) -> bool:
    return all(a[0][i] <= b[1][i] and b[0][i] <= a[1][i] for i in range(3))


def _contains(bounds: Bounds, point: Point) -> bool:
    return all(bounds[0][i] <= point[i] <= bounds[1][i] for i in range(3))


def read_litematic(path: str | Path, *, blocks_only: bool = False) -> VoxelCanvas:
    """Read v5–7 block states, optionally discarding entity and tick data."""
    return read_litematic_with_version(path, blocks_only=blocks_only)[0]


def read_litematic_with_version(
    path: str | Path, *, blocks_only: bool = False
) -> tuple[VoxelCanvas, int | None]:
    """Merge signed v5–7 subregions in paste coordinates; return MinecraftDataVersion.

    Overlapping regions must agree, including at air positions. A conflicting
    overlap would otherwise depend on region iteration order. The version is
    None when the file has no MinecraftDataVersion tag.
    """
    root = _root(path)
    if _integer(root, "Version") not in (5, 6, 7):
        raise ValueError("Expected Litematica version 5, 6 or 7")
    version_key = "MinecraftDataVersion"
    data_version = _integer(root, version_key) if version_key in root else None
    regions = cast(Compound, _field(root, "Regions", COMPOUND))
    canvas = VoxelCanvas()
    previous: list[Bounds] = []
    for region_name in regions:
        region = cast(Compound, _field(regions, region_name, COMPOUND))
        if not blocks_only:
            _block_only(region, ("Entities", "TileEntities", "PendingBlockTicks", "PendingFluidTicks"))
        origin = _read_vector(region, "Position")
        signed = _read_vector(region, "Size")
        if 0 in signed:
            raise ValueError(f"Zero dimension in region {region_name!r}")
        size = cast(Point, tuple(abs(s) for s in signed))
        # A negative extent counts its origin cell: e.g. x=8, size=-3 spans 6..8.
        minimum = cast(Point, tuple(p + min(0, s + 1) for p, s in zip(origin, signed)))
        maximum = cast(Point, tuple(p + s - 1 for p, s in zip(minimum, size)))
        bounds = minimum, maximum
        overlaps = [box for box in previous if _overlaps(box, bounds)]
        palette = _read_palette(region)
        words = cast(list[int], _field(region, "BlockStates", LONG_ARRAY))
        bits = max(2, (len(palette) - 1).bit_length())
        indices = _unpack(words, math.prod(size), bits)
        for coord, index in zip(_points(minimum, size), indices, strict=True):
            if index >= len(palette):
                raise ValueError(f"Unknown Litematica palette index {index} in {region_name!r}")
            state = palette[index]
            if overlaps and any(_contains(box, coord) for box in overlaps):
                if state != canvas.get_block(*coord):
                    raise ValueError(f"Conflicting region overlap at {coord} in {region_name!r}")
            if state != AIR:
                canvas.set_block(*coord, state)
        previous.append(bounds)
    return canvas, data_version


def write_litematic(path: str | Path, canvas: VoxelCanvas, data_version: int = 4189) -> None:
    """Export one positive-sized region anchored at the canvas's occupied minimum."""
    minimum, size = _export_extent(canvas)
    palette, ids = _states(canvas)
    bits = max(2, (len(palette) - 1).bit_length())
    name = Path(path).stem
    region: Compound = {
        "Position": _vector(minimum), "Size": _vector(size),
        "BlockStatePalette": Tag(LIST, (COMPOUND, [_palette_entry(s) for s in palette])),
        "BlockStates": Tag(LONG_ARRAY, _pack(canvas, minimum, size, ids, bits)),
    }
    for key in ("Entities", "TileEntities", "PendingBlockTicks", "PendingFluidTicks"):
        region[key] = Tag(LIST, (COMPOUND, []))
    now_ms = time.time_ns() // 1_000_000
    metadata: Compound = {
        "Name": Tag(STRING, name), "Author": Tag(STRING, ""), "Description": Tag(STRING, ""),
        "RegionCount": Tag(INT, 1), "TotalBlocks": Tag(INT, len(canvas.blocks)),
        "TotalVolume": Tag(INT, math.prod(size)), "EnclosingSize": _vector(size),
        "TimeCreated": Tag(LONG, now_ms), "TimeModified": Tag(LONG, now_ms),
    }
    # The 1.19.2/1.20.1 mod reads through v6. Post-1.20.4 uses v7.
    fields: Compound = {
        "Version": Tag(INT, 6 if data_version <= 3700 else 7), "SubVersion": Tag(INT, 1),
        "MinecraftDataVersion": Tag(INT, data_version), "Metadata": Tag(COMPOUND, metadata),
        "Regions": Tag(COMPOUND, {name: Tag(COMPOUND, region)}),
    }
    _save(path, "", fields)
