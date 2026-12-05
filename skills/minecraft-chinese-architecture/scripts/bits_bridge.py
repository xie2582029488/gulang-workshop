"""Minecraft 1.20.1 / Chisels & Bits Fabric 20.1.20 structural interchange.

Both location tuples and each 16x16x16 NumPy grid are XYZ, with positive Y up.
Coordinates in the container are relative to its minimum corner. Index zero in
the scene material palette is air. Only ordinary block states are encoded as
bits. A provider-defined C&B variant is rejected on read instead of flattened.
"""
import argparse
import gzip
import io
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

local_deps = Path(__file__).with_name(".deps")
if local_deps.is_dir():
    sys.path.insert(0, str(local_deps))
import lz4.frame
import nbtlib as n
import numpy as np

AIR = "minecraft:air"
HOST = "chiselsandbits:chiseled"
ENTITY = "chiselsandbits:chiseled_block"
DATA_VERSION = 3465
STATE_RE = re.compile(r"([a-z0-9_.-]+:[a-z0-9_./-]+)(?:\[([^\]]+)\])?")

# Full-cube vanilla materials for which every bit has the same physical
# properties in 1.20.1: light block 15, no emission, friction 0.6, collidable.
# Additional states can be measured from single-bit blocks saved by the mod.
_OPAQUE = set("""
stone smooth_stone cobblestone stone_bricks bricks blackstone calcite
gold_block quartz_block smooth_quartz sandstone smooth_sandstone
dark_prismarine prismarine prismarine_bricks terracotta
copper_block exposed_copper weathered_copper oxidized_copper
cut_copper exposed_cut_copper weathered_cut_copper oxidized_cut_copper
waxed_copper_block waxed_exposed_copper waxed_weathered_copper waxed_oxidized_copper
waxed_cut_copper waxed_exposed_cut_copper waxed_weathered_cut_copper waxed_oxidized_cut_copper
""".split())
for color in "white orange magenta light_blue yellow lime pink gray light_gray cyan purple blue brown green red black".split():
    _OPAQUE.add(color + "_terracotta")
for wood in "oak spruce birch jungle acacia dark_oak mangrove cherry crimson warped".split():
    _OPAQUE.add(wood + "_planks")
    stems = ("stem", "hyphae") if wood in ("crimson", "warped") else ("log", "wood")
    for suffix in stems:
        _OPAQUE.update((f"{wood}_{suffix}", f"stripped_{wood}_{suffix}"))
OPAQUE_MATERIALS = frozenset("minecraft:" + name for name in _OPAQUE)


@dataclass(frozen=True)
class MaterialProperties:
    """Per-bit properties measured from an occupied bottom-layer bit."""
    light_emission: int
    light_block: int
    weak_power: bool
    blocks_skylight: bool
    friction: float
    sustains_grass_below: bool
    collidable: bool


OPAQUE_PROFILE = MaterialProperties(0, 15, True, True, 0.6, False, True)


@lru_cache(maxsize=8192)
def state_object(state):
    match = STATE_RE.fullmatch(state)
    if not match:
        raise ValueError(f"Invalid namespaced block state {state!r}")
    name, pairs = match.groups()
    data = {"Name": name}
    if pairs:
        props = {}
        for pair in pairs.split(","):
            if not re.fullmatch(r"[a-z0-9_]+=[a-z0-9_.-]+", pair):
                raise ValueError(f"Invalid property {pair!r} on {name}")
            key, value = pair.split("=")
            if key in props:
                raise ValueError(f"Duplicate property {key} on {name}")
            props[key] = value
        data["Properties"] = dict(sorted(props.items()))
    return data


def state_string(data):
    props = data.get("Properties", {})
    suffix = ",".join(f"{k}={v}" for k, v in sorted(props.items()))
    return str(data["Name"]) + (f"[{suffix}]" if suffix else "")


def _compound_state(state):
    entry = state_object(state)
    value = n.Compound({"Name": n.String(entry["Name"])})
    if "Properties" in entry:
        value["Properties"] = n.Compound({k: n.String(v) for k, v in entry["Properties"].items()})
    return value


@lru_cache(maxsize=8192)
def _info(state):
    return n.Compound({"state": n.String(json.dumps(state_object(state), separators=(",", ":")))})


def _uninfo(info):
    if "variant" in info:
        raise ValueError("Provider-defined C&B state variants need their provider; refusing a lossy conversion")
    return state_string(json.loads(str(info["state"])))


def _bytes_tag(data):
    return n.ByteArray(np.frombuffer(data, dtype="i1"))


def _raw_nbt(root):
    stream = io.BytesIO()
    n.File(root).write(stream)
    return stream.getvalue()


def _pack_local(indices, width):
    if width == 0:
        return b""
    shifts = np.arange(width, dtype=np.uint16)
    planes = (indices.reshape(-1, 1) >> shifts) & 1
    return np.packbits(planes.astype(np.uint8).ravel(), bitorder="little").tobytes().rstrip(b"\0")


def _unpack_local(raw, width):
    if len(raw) > 512 * width:
        raise ValueError("C&B block contains data beyond its 4096 entries")
    if width == 0:
        return np.zeros((16, 16, 16), dtype=np.uint16)
    bits = np.unpackbits(np.frombuffer(raw.ljust(512 * width, b"\0"), dtype=np.uint8),
                         bitorder="little").reshape(4096, width)
    weights = 1 << np.arange(width, dtype=np.uint16)
    return (bits @ weights).reshape(16, 16, 16)


def _materials(materials):
    states = tuple(state_string(state_object(str(s))) for s in materials)
    if not states or states[0] != AIR or len(states) != len(set(states)):
        raise ValueError("materials must start with minecraft:air and contain unique states")
    return states


def _grid(grid, count):
    array = np.asarray(grid)
    if array.shape != (16, 16, 16) or array.dtype.kind not in "ui":
        raise ValueError("Each microblock must have integer indices and shape (16,16,16) in XYZ order")
    if int(array.min()) < 0 or int(array.max()) >= count:
        raise ValueError("Microblock material index out of bounds")
    return array


@lru_cache(maxsize=65536)
def _opaque_column(mask):
    # Matches a column authored by adding bits to an initially empty native
    # block. In this specific mod release onBlockStateAdded updates skylight
    # and height but leaves the separate none_air_bits auxiliary array empty.
    return n.Compound({
        "skylight_blocking_bits": _bytes_tag(mask.to_bytes(2, "little").rstrip(b"\0")),
        "highestBit": n.Short(mask.bit_length() - 1),
        "highestBitFriction": n.Float(0.6),
        "lowest_bit_can_sustain_grass": n.Byte(not (mask & 1)),
        "none_air_bits": n.ByteArray([]),
        "can_propagate_skylight_down": n.Byte(0),
    })


def _collision_words(occupied):
    raw = np.packbits(occupied.ravel(), bitorder="little").tobytes()
    words = np.frombuffer(raw, dtype="<i8")
    last = np.flatnonzero(words)
    return n.LongArray(words[:int(last[-1]) + 1] if len(last) else [])


def _opaque_caches(local_grid, count):
    occupied = local_grid.reshape(16, 16, 16) != 0
    masks = occupied.transpose(0, 2, 1) @ (1 << np.arange(16, dtype=np.uint32))
    table = n.Compound()
    for x, row in enumerate(masks):
        columns = n.Compound({str(z): _opaque_column(int(row[z])) for z in np.flatnonzero(row)})
        if columns:
            table[str(x)] = columns
    occupied_words = _collision_words(occupied)
    return {"column_statistics": table, "blockShouldCheckWeakPowerCount": n.Int(count),
            "totalLightLevel": n.Int(0), "totalLightBlockLevel": n.Int(15 * count),
            "collision_data": n.Compound({"ALL": n.LongArray([-1] * 64),
                "NONE_AIR": occupied_words, "COLLIDEABLE_ONLY": occupied_words})}


def _material_profile(state, profiles):
    if state in profiles:
        value = profiles[state]
        profile = value if isinstance(value, MaterialProperties) else MaterialProperties(**value)
        if not (0 <= profile.light_emission <= 15 and 0 <= profile.light_block <= 15):
            raise ValueError(f"Invalid 1.20.1 light level for {state}: {profile}")
        return profile
    if state.split("[", 1)[0] in OPAQUE_MATERIALS:
        return OPAQUE_PROFILE
    raise ValueError(f"No measured C&B material properties for {state}. Export a native "
                     "bottom-layer single-bit specimen and run 'profiles' to measure it.")


@lru_cache(maxsize=65536)
def _measured_column(light_mask, top, friction, grass):
    return n.Compound({
        "skylight_blocking_bits": _bytes_tag(light_mask.to_bytes(2, "little").rstrip(b"\0")),
        "highestBit": n.Short(top), "highestBitFriction": n.Float(friction),
        "lowest_bit_can_sustain_grass": n.Byte(grass), "none_air_bits": n.ByteArray([]),
        "can_propagate_skylight_down": n.Byte(not light_mask),
    })


def _measured_caches(local_grid, counts, properties):
    if all(p == OPAQUE_PROFILE for p in properties):
        return _opaque_caches(local_grid, int(counts[1:].sum()))
    indices = local_grid.reshape(16, 16, 16)
    occupied = indices != 0
    blocks_sky = np.array([False] + [p.blocks_skylight for p in properties])
    collidable = np.array([False] + [p.collidable for p in properties])
    grass = [True] + [p.sustains_grass_below for p in properties]
    light_masks = blocks_sky[indices].transpose(0, 2, 1) @ (1 << np.arange(16, dtype=np.uint32))
    tops = 15 - np.argmax(occupied[:, ::-1, :], axis=1)
    table = n.Compound()
    for x, row in enumerate(occupied.any(axis=1)):
        columns = n.Compound()
        for z in np.flatnonzero(row):
            top = int(tops[x, z])
            surface = properties[int(indices[x, top, z]) - 1]
            columns[str(z)] = _measured_column(int(light_masks[x, z]), top, surface.friction,
                                                grass[int(indices[x, 0, z])])
        if columns:
            table[str(x)] = columns
    def total(field):
        return n.Int(sum(int(count) * int(getattr(prop, field)) for count, prop in zip(counts[1:], properties)))
    return {"column_statistics": table, "blockShouldCheckWeakPowerCount": total("weak_power"),
            "totalLightLevel": total("light_emission"), "totalLightBlockLevel": total("light_block"),
            "collision_data": n.Compound({"ALL": n.LongArray([-1] * 64),
                "NONE_AIR": _collision_words(occupied), "COLLIDEABLE_ONLY": _collision_words(collidable[indices])})}


def _frame(local_grid, palette, counts, profiles):
    width = (len(palette) - 1).bit_length()
    storage = n.Compound({"palette": n.List[n.Compound]([_info(s) for s in palette]),
                          "data": _bytes_tag(_pack_local(local_grid, width))})
    majority = 1 + int(np.argmax(counts[1:]))
    entries = [n.Compound({"block_information": _info(s), "count": n.Int(c)})
               for s, c in zip(palette[1:], counts[1:])]
    stats = n.Compound({"primary_block_information": _info(palette[majority]),
                        "blockStates": n.List[n.Compound](entries),
                        "blockCount": n.Int(int(counts[1:].sum())),
                        "can_be_flooded": n.Byte(1),
                        "emits_light_based_on_full_block": n.Byte(0)})
    properties = [_material_profile(state, profiles) for state in palette[1:]]
    stats.update(_measured_caches(local_grid, counts, properties))
    raw = _raw_nbt({"chiseledData": storage, "statistics": stats})
    # Streaming keeps the original Java writer's 4 MiB maximum block size in
    # the header even for tiny payloads (one-shot Python LZ4 downsizes this).
    frame = lz4.frame.LZ4FrameCompressor(block_size=lz4.frame.BLOCKSIZE_MAX4MB, block_linked=False)
    return frame.begin() + frame.compress(raw) + frame.flush()


def encode_block(grid, materials, *, profiles=None):
    """Return (host state, native BlockEntity or None). Uniform grids become normal blocks."""
    return _encode(_grid(grid, len(materials)), _materials(materials), profiles or {})


def _encode(grid, materials, profiles):
    used, inverse, counts = np.unique(grid, return_inverse=True, return_counts=True)
    if len(used) == 1:
        return materials[int(used[0])], None
    if used[0] != 0:
        used = np.concatenate(([0], used))
        counts = np.concatenate(([0], counts))
        inverse += 1
    palette = tuple(materials[int(i)] for i in used)
    frame = _frame(inverse.astype(np.uint16), palette, counts, profiles)
    return HOST, n.Compound({"id": n.String(ENTITY), "version": n.Int(0),
                             "data": n.Compound({"compressed": n.Byte(1), "data": _bytes_tag(frame)})})


def payload(entity):
    if str(entity.get("id", entity.get("Id", ""))) != ENTITY or int(entity.get("version", -1)) != 0:
        raise ValueError("Expected a Fabric 20.1.20 chiseled_block BlockEntity with storage version 0")
    body = entity["data"]
    if "compressed" not in body:
        return body
    if not int(body["compressed"]):
        return body["data"]
    return n.File.parse(io.BytesIO(lz4.frame.decompress(bytes(body["data"]))))


def _decode_storage(storage):
    materials = tuple(_uninfo(entry) for entry in storage["palette"])
    if not 1 <= len(materials) <= 4097:
        raise ValueError("C&B palette size outside 1..4097")
    grid = _unpack_local(bytes(storage["data"]), (len(materials) - 1).bit_length())
    if grid.max() >= len(materials):
        raise ValueError("Invalid palette index inside C&B storage")
    return grid, materials


def decode_block(entity):
    """Return geometry only: (16³ XYZ local uint16 array, ordered native material-state tuple)."""
    return _decode_storage(payload(entity)["chiseledData"])


def _coords(pos, size):
    if len(pos) != 3 or any(not isinstance(p, (int, np.integer)) for p in pos):
        raise ValueError(f"Expected integer XYZ position, got {pos!r}")
    if any(p < 0 or p >= limit for p, limit in zip(pos, size)):
        raise ValueError(f"Position {pos!r} outside size {size}")
    return tuple(map(int, pos))


def _entries(size_xyz, blocks, microblocks, materials, profiles):
    size = tuple(size_xyz)
    if len(size) != 3 or any(not isinstance(s, (int, np.integer)) or s <= 0 for s in size):
        raise ValueError(f"Invalid structure size {size}")
    materials = _materials(materials)
    # A microblock explicitly replaces the underlying ordinary block.
    for pos, state in blocks.items():
        pos = _coords(pos, size)
        if pos not in microblocks:
            state = state_string(state_object(str(state)))
            if state != AIR:
                if state.split("[", 1)[0] == HOST:
                    raise ValueError(f"C&B block at {pos} is missing its editable bit grid")
                yield pos, state, None
    cache = {}
    for pos, grid in microblocks.items():
        pos = _coords(pos, size)
        array = _grid(grid, len(materials))
        key = (array.dtype.str, array.tobytes())
        if key not in cache:
            encoded = _encode(array, materials, profiles)
            if len(cache) < 2048:
                cache[key] = encoded
        else:
            encoded = cache[key]
        state, entity = encoded
        if state != AIR:
            yield pos, state, entity


def _save_file(path, fields, name=""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # gzip timestamp is fixed to keep repeated exports byte-for-byte reproducible.
    import os
    import tempfile
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as target:
        tmp = Path(target.name)
    try:
        with tmp.open("wb") as raw, gzip.GzipFile(fileobj=raw, filename="", mode="wb", mtime=0) as gz:
            n.File(fields, root_name=name).write(gz)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_structure(path, size_xyz, blocks, microblocks, materials, *, profiles=None):
    """Write editable C&B entities and ordinary blocks in a vanilla structure template (sparse air)."""
    palette = {AIR: 0}
    entries = []
    for pos, state, entity in _entries(size_xyz, blocks, microblocks, materials, profiles or {}):
        row = n.Compound({"pos": n.List[n.Int](pos), "state": n.Int(palette.setdefault(state, len(palette)))})
        if entity is not None:
            row["nbt"] = entity
        entries.append(row)
    _save_file(path, {"DataVersion": n.Int(DATA_VERSION), "size": n.List[n.Int](size_xyz),
                      "palette": n.List[n.Compound]([_compound_state(s) for s in palette]),
                      "blocks": n.List[n.Compound](entries), "entities": n.List[n.Compound]()})


def _varints(values, palette_size):
    if palette_size <= 128:
        return values.astype(np.uint8).tobytes()
    raw = bytearray()
    for value in values:
        value = int(value)
        while value >= 128:
            raw.append((value & 127) | 128)
            value >>= 7
        raw.append(value)
    return bytes(raw)


def _unvarints(raw, count):
    if len(raw) == count and all(b < 128 for b in raw):
        return np.frombuffer(raw, dtype=np.uint8)
    values = []
    value = shift = 0
    for b in raw:
        value |= (b & 127) << shift
        if b < 128:
            values.append(value)
            shift = value = 0
        else:
            shift += 7
            if shift > 28:
                raise ValueError("Oversized Sponge palette VarInt")
    if shift or len(values) != count:
        raise ValueError("Truncated or excessive Sponge block data")
    return np.array(values, dtype=np.uint32)


def write_schem(path, size_xyz, blocks, microblocks, materials, *, profiles=None):
    """Write Sponge Schematic v2; all unoccupied positions represent ordinary air."""
    sx, sy, sz = map(int, size_xyz)
    if min(sx, sy, sz) <= 0 or max(sx, sy, sz) > 65535:
        raise ValueError("Sponge dimensions must be in 1..65535")
    palette = {AIR: 0}
    cells = np.zeros((sy, sz, sx), dtype=np.uint32)
    entities = []
    for (x, y, z), state, entity in _entries(size_xyz, blocks, microblocks, materials, profiles or {}):
        cells[y, z, x] = palette.setdefault(state, len(palette))
        if entity is not None:
            be = n.Compound(entity)
            be["Id"] = be.pop("id")
            be["Pos"] = n.IntArray([x, y, z])
            entities.append(be)
    dims = [n.Short(v if v < 32768 else v - 65536) for v in (sx, sy, sz)]
    _save_file(path, {"Version": n.Int(2), "DataVersion": n.Int(DATA_VERSION),
                      "Width": dims[0], "Height": dims[1], "Length": dims[2],
                      "Offset": n.IntArray([0, 0, 0]), "PaletteMax": n.Int(len(palette)),
                      "Palette": n.Compound({k: n.Int(v) for k, v in palette.items()}),
                      "BlockData": _bytes_tag(_varints(cells.ravel(), len(palette))),
                      "BlockEntities": n.List[n.Compound](entities),
                      "Entities": n.List[n.Compound]()}, name="Schematic")


def _container(root):
    if int(root.get("DataVersion", -1)) != DATA_VERSION:
        raise ValueError("Expected Java 1.20.1 DataVersion 3465; an explicit data-version conversion is needed")
    if root.get("entities") or root.get("Entities"):
        raise ValueError("This geometry container cannot preserve standalone entities")
    if "blocks" in root:
        if "palettes" in root:
            raise ValueError("Multi-palette structure templates require an explicit variant selection")
        size = tuple(map(int, root["size"]))
        if len(size) != 3 or min(size) <= 0:
            raise ValueError(f"Invalid structure size {size}")
        states = [state_string(item) for item in root["palette"]]
        def structure_rows():
            for item in root["blocks"]:
                index = int(item["state"])
                if not 0 <= index < len(states):
                    raise ValueError("Vanilla structure palette index out of bounds")
                yield tuple(map(int, item["pos"])), states[index], item.get("nbt")
        return size, structure_rows()
    if int(root.get("Version", 0)) != 2:
        raise ValueError("Expected vanilla structure NBT or Sponge Schematic v2")
    size = tuple(int(root[k]) & 65535 for k in ("Width", "Height", "Length"))
    if min(size) <= 0:
        raise ValueError(f"Invalid Sponge dimensions {size}")
    metadata = root.get("Metadata", {})
    for section in (root, metadata, metadata.get("WorldEdit", {})):
        for key in ("Offset", "Origin", "WEOrigin", "WEOffset"):
            if key in section and any(int(v) != 0 for v in section[key]):
                raise ValueError(f"Nonzero {key} needs an explicit external origin/offset transformation")
        for key in ("WEOriginX", "WEOriginY", "WEOriginZ", "WEOffsetX", "WEOffsetY", "WEOffsetZ"):
            if int(section.get(key, 0)) != 0:
                raise ValueError(f"Nonzero {key} cannot be preserved in this local-coordinate scene")
    if any(key in root for key in ("BiomeData", "BiomePalette", "Biomes")):
        raise ValueError("Sponge biome data cannot be preserved in this geometry container")
    sx, sy, sz = size
    states = {int(index): str(state) for state, index in root["Palette"].items()}
    be = {}
    for item in root.get("BlockEntities", []):
        pos = _coords(tuple(map(int, item["Pos"])), size)
        if pos in be:
            raise ValueError(f"Duplicate Sponge block entity at {pos}")
        be[pos] = item
    data = _unvarints(bytes(root["BlockData"]), sx * sy * sz).reshape(sy, sz, sx)
    air_id = int(root["Palette"].get(AIR, -1))
    for x, y, z in be:
        if int(data[y, z, x]) == air_id:
            raise ValueError(f"Block entity on air at {(x, y, z)}")
    def rows():
        for y, z, x in zip(*np.nonzero(data != air_id)):
            pos = int(x), int(y), int(z)
            yield pos, states[int(data[y, z, x])], be.get(pos)
    return size, rows()


def read_scene(path):
    """Inverse of both writers, returning size, blocks, microblocks and scene materials.

    Raises on foreign entity data, preventing accidental loss on conversion.
    """
    size, rows = _container(n.load(path))
    blocks, microblocks, material_ids = {}, {}, {AIR: 0}
    seen = set()
    for pos, state, be in rows:
        _coords(pos, size)
        if pos in seen:
            raise ValueError(f"Duplicate block at {pos}")
        seen.add(pos)
        if be is not None:
            if state != HOST:
                raise ValueError(f"Unsupported block entity at {pos} ({state}); refusing to discard its data")
            extra = set(be) - {"id", "Id", "Pos", "version", "data", "x", "y", "z", "keepPacked"}
            if extra:
                raise ValueError(f"Additional block entity data at {pos} would be lost: {sorted(extra)}")
            body = payload(be)
            stats = body["statistics"]
            if not int(stats.get("can_be_flooded", 1)) or int(stats.get("emits_light_based_on_full_block", 0)):
                raise ValueError(f"Non-default C&B flood or light behavior at {pos} requires a native-preserving editor")
            local, palette = _decode_storage(body["chiseledData"])
            if len(material_ids) + len(set(palette) - material_ids.keys()) > 65536:
                raise ValueError("Scene material palette exceeds uint16 capacity")
            lookup = np.array([material_ids.setdefault(s, len(material_ids)) for s in palette], dtype=np.uint16)
            microblocks[pos] = lookup[local]
        elif state.split("[", 1)[0] == HOST:
            raise ValueError(f"Missing C&B block entity at {pos}")
        elif state != AIR:
            blocks[pos] = state
    return size, blocks, microblocks, tuple(material_ids)


def _npz_write(path, scene):
    size, blocks, micro, mats = scene
    dtype = np.uint8 if len(mats) <= 256 else np.uint16
    with Path(path).open("wb") as stream:
        np.savez_compressed(stream, size_xyz=size, materials=np.asarray(mats, dtype=str),
                            block_positions=np.asarray(list(blocks), dtype=np.int32).reshape(-1, 3),
                            block_states=np.asarray(list(blocks.values()), dtype=str),
                            micro_positions=np.asarray(list(micro), dtype=np.int32).reshape(-1, 3),
                            micro_grids=np.asarray(list(micro.values()), dtype=dtype).reshape(-1, 16, 16, 16))


def _npz_read(path):
    with np.load(path, allow_pickle=False) as file:
        blocks = dict(zip(map(tuple, file["block_positions"]), map(str, file["block_states"]), strict=True))
        micro = dict(zip(map(tuple, file["micro_positions"]), file["micro_grids"], strict=True))
        return tuple(file["size_xyz"]), blocks, micro, tuple(map(str, file["materials"]))


def measure_profiles(path):
    """Read native, single, bottom-layer bit specimens saved together as a structure."""
    _, rows = _container(n.load(path))
    profiles = {}
    for pos, _, entity in rows:
        if entity is None:
            continue
        local, states = decode_block(entity)
        occupied = np.array([name != AIR for name in states])[local]
        used = np.argwhere(occupied)
        if len(used) != 1 or int(used[0][1]) != 0:
            raise ValueError(f"Material reference {pos} must contain one occupied bit at local y=0")
        x, y, z = map(int, used[0])
        state = states[int(local[x, y, z])]
        stats = payload(entity)["statistics"]
        column = stats["column_statistics"][str(x)][str(z)]
        mask = np.asarray(stats["collision_data"]["COLLIDEABLE_ONLY"], dtype="<i8").tobytes()
        bit = x * 256 + y * 16 + z
        collides = bool(bit // 8 < len(mask) and mask[bit // 8] & (1 << (bit % 8)))
        profile = MaterialProperties(int(stats["totalLightLevel"]), int(stats["totalLightBlockLevel"]),
            bool(stats["blockShouldCheckWeakPowerCount"]), not bool(column["can_propagate_skylight_down"]),
            float(column["highestBitFriction"]), bool(column["lowest_bit_can_sustain_grass"]), collides)
        if state in profiles and profiles[state] != profile:
            raise ValueError(f"Conflicting native material measurements for {state}")
        profiles[state] = profile
    if not profiles:
        raise ValueError("The structure contained no one-bit C&B material references")
    return profiles


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    inspect = sub.add_parser("inspect", help="Read a structure or schematic and count its editable bits")
    inspect.add_argument("source", type=Path)
    convert = sub.add_parser("convert", help="Convert between .nbt, .schem and XYZ .npz")
    convert.add_argument("source", type=Path)
    convert.add_argument("target", type=Path)
    convert.add_argument("--profiles", type=Path, help="C&B material-property JSON measured from native specimens")
    measure = sub.add_parser("profiles", help="Measure native one-bit material reference blocks at local Y=0")
    measure.add_argument("source", type=Path)
    measure.add_argument("target", type=Path)
    args = cli.parse_args()
    if args.action == "profiles":
        profiles = {state: asdict(p) for state, p in measure_profiles(args.source).items()}
        args.target.write_text(json.dumps(profiles, indent=2) + "\n", encoding="utf-8")
        return
    scene = _npz_read(args.source) if args.source.suffix.lower() == ".npz" else read_scene(args.source)
    if args.action == "convert":
        suffix = args.target.suffix.lower()
        if suffix == ".npz":
            _npz_write(args.target, scene)
        elif suffix in (".nbt", ".schem"):
            profiles = json.loads(args.profiles.read_text(encoding="utf-8")) if args.profiles else {}
            (write_structure if suffix == ".nbt" else write_schem)(args.target, *scene, profiles=profiles)
        else:
            cli.error("Expected .nbt, .schem or .npz target")
        return
    size, blocks, micro, mats = scene
    counts = Counter()
    for grid in micro.values():
        used, amounts = np.unique(grid, return_counts=True)
        counts.update({mats[int(i)]: int(c) for i, c in zip(used, amounts) if i})
    print(json.dumps({"size_xyz": list(map(int, size)), "ordinary_blocks": len(blocks),
                      "chiseled_blocks": len(micro), "occupied_bits": sum(counts.values()),
                      "bit_material_counts": dict(counts)}, indent=2))


if __name__ == "__main__":
    main()
