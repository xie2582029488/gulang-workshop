"""Write geometry-only Minecraft files from a model with blocks[y,z,x] and palette."""
from __future__ import annotations

from contextlib import contextmanager
import gzip
import itertools
import math
import operator
import os
from pathlib import Path
import struct
import tempfile


SHORT, INT, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY = 2, 3, 7, 8, 9, 10, 11
END = b'\x00'
INT32 = struct.Struct('>i')
XYZ = struct.Struct('>iii')


def _string(value):
    """Java DataOutput.writeUTF, including supplementary Unicode and embedded NUL."""
    units = value.encode('utf-16-be', errors='surrogatepass')
    encoded = bytearray()
    for (unit,) in struct.iter_unpack('>H', units):
        if 0 < unit < 128:
            encoded.append(unit)
        elif unit < 2048:
            encoded.extend((0xC0 | unit >> 6, 0x80 | unit & 63))
        else:
            encoded.extend((0xE0 | unit >> 12, 0x80 | (unit >> 6) & 63, 0x80 | unit & 63))
    if len(encoded) > 65535:
        raise ValueError('NBT string exceeds 65535 encoded bytes')
    return struct.pack('>H', len(encoded)) + encoded


def _tag(kind, name, payload=b''):
    return bytes([kind]) + _string(name) + payload


def _list_header(name, kind, count):
    return _tag(LIST, name, struct.pack('>Bi', kind, count))


@contextmanager
def _gzip_output(path):
    """Commit a complete, reproducibly gzipped file after a successful write."""
    dest = Path(path)
    raw = tempfile.NamedTemporaryFile(dir=dest.parent, prefix=dest.name + '.', delete=False)
    try:
        with raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0, compresslevel=9) as out:
            yield out
        os.replace(raw.name, dest)
    finally:
        Path(raw.name).unlink(missing_ok=True)


def _xyz(values):
    result = tuple(operator.index(v) for v in values)
    if len(result) != 3 or any(v < -(2**31) or v >= 2**31 for v in result):
        raise ValueError('Expected three signed 32-bit integers in XYZ order')
    return result


def _model(model, data_version):
    if type(data_version) is not int or not 0 < data_version < 2**31:
        raise ValueError('data_version must be a positive signed 32-bit integer')
    h, length, width = model.blocks.shape
    size = _xyz((width, h, length))
    if min(size) < 1 or math.prod(size) >= 2**31:
        raise ValueError('Invalid model dimensions for NBT')
    palette = tuple(model.palette)
    if not palette or len(palette) != len(set(palette)):
        raise ValueError('Expected a nonempty palette of distinct states')
    return size, palette


def _index(value, palette_length):
    index = operator.index(value)
    if index < 0 or index >= palette_length:
        raise ValueError(f'Block index {index} outside the palette')
    return index


def _varint(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def write_schematic(model, path, name, generator="minecraft-chinese-architecture/chinese-hall-1",
                    data_version=4189, author="Original procedural example", *, offset=(0, 0, 0)):
    """Write a dense Sponge v2 schematic. Offset is paste-relative XYZ."""
    size, palette = _model(model, data_version)
    if max(size) > 65535:
        raise ValueError('Sponge v2 dimensions must fit unsigned 16-bit fields')
    offset = _xyz(offset)
    codes = [_varint(index) for index in range(len(palette))]
    block_data = bytearray()
    for plane in model.blocks:
        for row in plane:
            for value in row:
                block_data.extend(codes[_index(value, len(palette))])
    with _gzip_output(path) as out:
        out.write(_tag(COMPOUND, 'Schematic'))
        out.write(_tag(INT, 'Version', INT32.pack(2)))
        out.write(_tag(INT, 'DataVersion', INT32.pack(data_version)))
        for label, value in zip(('Width', 'Height', 'Length'), size):
            out.write(_tag(SHORT, label, struct.pack('>H', value)))
        out.write(_tag(INT_ARRAY, 'Offset', INT32.pack(3) + XYZ.pack(*offset)))
        out.write(_tag(INT, 'PaletteMax', INT32.pack(len(palette))))
        out.write(_tag(COMPOUND, 'Palette'))
        for index, state in enumerate(palette):
            out.write(_tag(INT, state, INT32.pack(index)))
        out.write(END)
        out.write(_tag(BYTE_ARRAY, 'BlockData', INT32.pack(len(block_data))))
        out.write(block_data)
        out.write(_list_header('BlockEntities', COMPOUND, 0))
        out.write(_list_header('Entities', COMPOUND, 0))
        out.write(_tag(COMPOUND, 'Metadata'))
        for label, value in [('Name', name), ('Author', author), ('Generator', generator)]:
            out.write(_tag(STRING, label, _string(value)))
        out.write(END + END)


def write_structure_nbt(model, path, data_version=3465, *, positions=None):
    """Write Java structure NBT. Explicit local XYZ positions may include air.

    With positions=None, all cells in the bounding grid are stored. With a
    subset, unlisted cells have no block record and are left alone on placement.
    All stored positions are relative to the model's minimum; no world origin
    or entity data is serialized.
    """
    if __package__:
        from .block_state import split_state
    else:
        from block_state import split_state

    size, palette = _model(model, data_version)
    width, height, length = size
    if positions is None:
        rows = ((x, y, z) for y, z, x in itertools.product(range(height), range(length), range(width)))
        count = math.prod(size)
    else:
        rows = []
        seen = set()
        for xyz in positions:
            pos = _xyz(xyz)
            if any(v < 0 or v >= limit for v, limit in zip(pos, size)):
                raise ValueError(f'Local position {pos} outside model dimensions {size}')
            if pos in seen:
                raise ValueError(f'Duplicate structure position {pos}')
            seen.add(pos)
            rows.append(pos)
        count = len(rows)

    with _gzip_output(path) as out:
        out.write(_tag(COMPOUND, ''))
        out.write(_tag(INT, 'DataVersion', INT32.pack(data_version)))
        out.write(_list_header('size', INT, 3) + XYZ.pack(*size))
        out.write(_list_header('palette', COMPOUND, len(palette)))
        for state in palette:
            name, properties = split_state(state)
            out.write(_tag(STRING, 'Name', _string(name)))
            if properties:
                out.write(_tag(COMPOUND, 'Properties'))
                for key, value in properties.items():
                    out.write(_tag(STRING, key, _string(value)))
                out.write(END)
            out.write(END)
        out.write(_list_header('blocks', COMPOUND, count))
        pos_header = _list_header('pos', INT, 3)
        state_header = _tag(INT, 'state')
        buffer = bytearray()
        for x, y, z in rows:
            index = _index(model.blocks[y, z, x], len(palette))
            buffer.extend(pos_header + XYZ.pack(x, y, z) + state_header + INT32.pack(index) + END)
            if len(buffer) >= 65536:
                out.write(buffer)
                buffer.clear()
        out.write(buffer)
        out.write(_list_header('entities', COMPOUND, 0))
        out.write(END)
