"""Java 1.20.1 BlockState normalization and horizontal geometric transforms.

Local axes are +X east, +Y up and +Z south. Mirror X first (east ↔ west),
then rotate clockwise as seen from above, in quarter turns. Only state
properties are transformed. Inventories, sign text and other NBT require
separate handling. Fixed model features may lack a rotated/mirrored variant.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re


REGISTRY_PATH = (Path(__file__).resolve().parents[1] / "references" /
                 "art-study-20261112" / "l01" / "registry-1.20.1.json")
CARDINALS = ("north", "east", "south", "west")
STATE = re.compile(r"^([a-z0-9_.-]+:[a-z0-9_./-]+)(?:\[([^\[\]]+)\])?$")
RAIL_ENDS = {
    frozenset(shape.split("_")): shape for shape in
    ("north_south", "east_west", "north_east", "north_west", "south_east", "south_west")
}
HANDEDNESS = {
    "left": "right", "right": "left",
    "inner_left": "inner_right", "inner_right": "inner_left",
    "outer_left": "outer_right", "outer_right": "outer_left",
}
BOOKSHELF_SLOTS = {
    f"slot_{i}_occupied": f"slot_{3 * (i // 3) + 2 - i % 3}_occupied"
    for i in range(6)
}


def split_state(state):
    """Parse a namespaced state without adding properties or requiring vanilla."""
    if not isinstance(state, str) or not (match := STATE.fullmatch(state)):
        raise ValueError(f"Invalid block state: {state!r}")
    props = {}
    if match[2]:
        for part in match[2].split(","):
            pair = part.split("=")
            if len(pair) != 2 or not all(pair) or pair[0] in props:
                raise ValueError(f"Invalid or duplicate property: {state!r}")
            props[pair[0]] = pair[1]
    return match[1], props


def join_state(base, props):
    if not props:
        return base
    fields = ",".join(f"{k}={v}" for k, v in sorted(props.items()))
    return f"{base}[{fields}]"


@lru_cache(maxsize=1)
def _registry():
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8-sig"))


def normalize_state(state, *, fill_defaults=True):
    """Validate a vanilla state against the bundled registry; accept short IDs."""
    if isinstance(state, str) and ":" not in state:
        state = "minecraft:" + state
    base, props = split_state(state)
    namespace, name = base.split(":", 1)
    if namespace != "minecraft" or name not in _registry():
        raise ValueError(f"Unregistered Java 1.20.1 block: {base}")
    allowed, defaults = _registry()[name]
    for key, value in props.items():
        if key not in allowed or value not in allowed[key]:
            raise ValueError(f"Invalid property on {base}: {key}={value}")
    return join_state(base, {**defaults, **props} if fill_defaults else props)


def transform_state(state, turns=0, mirror_x=False):
    """Mirror X, then turn. Preserve the set of supplied properties up to remapping.

    For a partial vanilla state whose omitted defaults should be transformed too,
    pass normalize_state(state). Mod states receive only the recognized geometric
    transformations; their registry and model conventions are outside this API.
    """
    if type(turns) is not int or type(mirror_x) is not bool:
        raise ValueError("turns must be an integer and mirror_x a boolean")
    base, props = split_state(state)
    turns %= 4
    directions = {
        d: CARDINALS[((-i if mirror_x else i) + turns) % 4]
        for i, d in enumerate(CARDINALS)
    }
    out = {}
    for key, value in props.items():
        if key in directions:
            key = directions[key]
        elif key == "facing":
            value = directions.get(value, value)
        elif key == "axis" and turns % 2 and value in ("x", "z"):
            value = "z" if value == "x" else "x"
        elif key == "rotation":
            if not value.isdigit() or not 0 <= int(value) < 16:
                raise ValueError(f"Invalid 16-way rotation: {state}")
            step = int(value)
            value = str(((-step if mirror_x else step) + 4 * turns) % 16)
        elif key == "orientation":
            value = "_".join(directions.get(part, part) for part in value.split("_"))
        elif key == "shape" and base.endswith("rail"):
            if value.startswith("ascending_"):
                direction = value.removeprefix("ascending_")
                value = "ascending_" + directions.get(direction, direction)
            elif value in RAIL_ENDS.values():
                ends = frozenset(directions[part] for part in value.split("_"))
                value = RAIL_ENDS[ends]
        elif mirror_x and key in ("hinge", "type", "shape"):
            value = HANDEDNESS.get(value, value)
        elif mirror_x and base == "minecraft:chiseled_bookshelf":
            key = BOOKSHELF_SLOTS.get(key, key)
        out[key] = value
    return join_state(base, out)


def rotate_state(state, turns):
    """Rotate a namespaced state without filling unspecified properties."""
    return transform_state(state, turns)


def mirror_state(state):
    """Reflect a namespaced state through X=0 (east ↔ west)."""
    return transform_state(state, mirror_x=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", help="Java 1.20.1 block ID, optionally with [properties]")
    parser.add_argument("--turns", type=int, default=0, help="clockwise quarter turns")
    parser.add_argument("--mirror-x", action="store_true", help="reverse X before turning")
    parser.add_argument("--explicit-only", action="store_true",
                        help="keep only supplied properties; omit registry defaults")
    args = parser.parse_args()
    try:
        state = normalize_state(args.state, fill_defaults=not args.explicit_only)
        print(transform_state(state, args.turns, args.mirror_x))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
