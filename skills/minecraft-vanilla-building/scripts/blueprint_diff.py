"""Compare local block coordinates and stored properties in two Axiom v2 blueprints."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import struct

import numpy as np

from nbt import readnbt
from palette import state_name


def read_segment(stream):
    length, = struct.unpack(">i", stream.read(4))
    if length < 0:
        raise ValueError("Negative segment length")
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Incomplete blueprint segment")
    return data


def sections(path):
    with path.open("rb") as stream:
        if stream.read(4) != struct.pack(">i", 182827830):
            raise ValueError("Invalid Axiom blueprint signature")
        header = readnbt(read_segment(stream))
        if header["Version"] != 2:
            raise ValueError("Expected Axiom blueprint version 2")
        read_segment(stream)  # Thumbnail
        region = readnbt(gzip.decompress(read_segment(stream)))
        if stream.read(1):
            raise ValueError("Unexpected trailing blueprint data")
    result = {}
    for section in region["BlockRegion"]:
        key = tuple(section[axis] for axis in "XYZ")
        if key in result:
            raise ValueError(f"Duplicate section {key}")
        result[key] = section["BlockStates"]
    return region["DataVersion"], result


def decode(section, ids):
    if section is None:
        return np.zeros(4096, dtype=np.int32)
    palette = []
    for entry in section["palette"]:
        token = state_name(entry["Name"], entry.get("Properties", {}))
        palette.append(ids.setdefault(token, len(ids)))
    if not palette:
        raise ValueError("Section has an empty palette")
    if len(palette) == 1:
        return np.full(4096, palette[0], dtype=np.int32)
    bits = max(4, (len(palette) - 1).bit_length())
    per_word = 64 // bits
    words = np.asarray(section["data"], dtype=np.uint64)
    if len(words) != (4095 // per_word + 1):
        raise ValueError("Packed section length differs from palette bit width")
    cells = np.arange(4096, dtype=np.uint64)
    local = (words[cells // per_word] >> (bits * (cells % per_word))) % (2**bits)
    return np.asarray(palette, dtype=np.int32)[local]


def compare(before_path, after_path, protected):
    version, before = sections(before_path)
    revision, after = sections(after_path)
    if version != revision:
        raise ValueError(f"Different Minecraft data versions: {version} and {revision}")
    ids = {"minecraft:void_air": 0}
    changed = protected_changed = 0
    present = Counter()
    examples = []
    for key in sorted(before.keys() | after.keys()):
        left = decode(before.get(key), ids)
        right = decode(after.get(key), ids)
        differences = left != right
        changed += int(differences.sum())
        named = {index: token for token, index in ids.items()}
        watch = [index for index, token in named.items() if token.split("[", 1)[0] in protected]
        if not watch:
            continue
        for index, count in zip(*np.unique(left[np.isin(left, watch)], return_counts=True)):
            present[named[index].split("[", 1)[0]] += int(count)
        affected = differences & (np.isin(left, watch) | np.isin(right, watch))
        protected_changed += int(affected.sum())
        for cell in np.flatnonzero(affected)[:8-len(examples)]:
            y, rem = divmod(int(cell), 256)
            z, x = divmod(rem, 16)
            xyz = [16 * axis + offset for axis, offset in zip(key, (x, y, z))]
            examples.append([xyz, named[left[cell]], named[right[cell]]])
    return dict(data_version=version, changed_cells=changed, protected_baseline_counts=present,
                absent_from_baseline=sorted(protected - present.keys()),
                protected_changed_cells=protected_changed, examples=examples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--protect", nargs="+", default=[], metavar="BLOCK_ID")
    args = parser.parse_args()
    protected = {s if ":" in s else "minecraft:" + s for s in args.protect}
    report = compare(args.before, args.after, protected)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(int(bool(report["protected_changed_cells"] or report["absent_from_baseline"])))
