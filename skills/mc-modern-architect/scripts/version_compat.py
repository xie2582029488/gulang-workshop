"""Translate architectural block states between three Java Edition releases.

Block IDs on input are assumed to exist in the source palette. A substitution
uses the target block's geometry and supported state values. It cannot translate
block entity data, update neighboring connections, or emulate redstone behavior.
"""

from __future__ import annotations

import re
from collections.abc import Mapping


DATA_VERSIONS: dict[str, int] = {"1.21.4": 4189, "1.20.1": 3465, "1.19.2": 3120}

_ID = re.compile(r"(?:[a-z0-9_.-]+:)?[a-z0-9_./-]+")
_TOKEN = re.compile(r"[a-z0-9_]+")


def _qualified(name: str) -> str:
    if not isinstance(name, str) or not _ID.fullmatch(name):
        raise ValueError(f"Invalid block ID: {name!r}")
    return name if ":" in name else "minecraft:" + name


def parse_blockstate(block_str: str) -> tuple[str, dict[str, str]]:
    """Read an ID with an optional comma-separated list of key=value pairs."""
    if not isinstance(block_str, str):
        raise ValueError(f"Expected a blockstate string, got {type(block_str).__name__}")
    name, opening, remainder = block_str.strip().partition("[")
    name = _qualified(name)
    properties: dict[str, str] = {}
    if opening:
        if not remainder.endswith("]"):
            raise ValueError(f"Unclosed property list in {block_str!r}")
        for field in remainder[:-1].split(","):
            key, equal, value = field.partition("=")
            key, value = key.strip(), value.strip()
            if not equal or not _TOKEN.fullmatch(key) or not _TOKEN.fullmatch(value):
                raise ValueError(f"Invalid property {field!r} in {block_str!r}")
            if key in properties:
                raise ValueError(f"Duplicate property {key!r} in {block_str!r}")
            properties[key] = value
    return name, properties


def format_blockstate(name: str, properties: Mapping[str, str]) -> str:
    """Return a namespaced palette key with properties in stable key order."""
    name = _qualified(name)
    for key, value in properties.items():
        if (not isinstance(key, str) or not _TOKEN.fullmatch(key)
                or not isinstance(value, str) or not _TOKEN.fullmatch(value)):
            raise ValueError(f"Invalid property {key!r}={value!r} for {name}")
    if not properties:
        return name
    fields = ",".join(f"{key}={properties[key]}" for key in sorted(properties))
    return f"{name}[{fields}]"


# These tables contain real registry IDs, including the singular "brick" used
# by shaped blocks. A plain tuff block and the original cut copper family exist
# in all three releases.
_TO_1201 = {
    "chiseled_tuff": "chiseled_stone_bricks",
    "chiseled_tuff_bricks": "chiseled_stone_bricks",
    "polished_tuff": "polished_andesite",
    "polished_tuff_wall": "andesite_wall",
    "tuff_bricks": "stone_bricks",
    "resin_block": "orange_terracotta",
    "resin_bricks": "bricks",
    "chiseled_resin_bricks": "chiseled_red_sandstone",
    "resin_clump": "glow_lichen",
    "creaking_heart": "stripped_birch_log",
    "crafter": "dispenser",
    "heavy_core": "lodestone",
    "trial_spawner": "spawner",
    "vault": "chiseled_deepslate",
    "pale_moss_block": "moss_block",
    "pale_moss_carpet": "moss_carpet",
    "pale_hanging_moss": "hanging_roots",
    "open_eyeblossom": "orange_tulip",
    "closed_eyeblossom": "azure_bluet",
    "potted_open_eyeblossom": "potted_orange_tulip",
    "potted_closed_eyeblossom": "potted_azure_bluet",
    "short_grass": "grass",
}
for _shape in ("slab", "stairs", "wall"):
    _TO_1201[f"tuff_{_shape}"] = f"andesite_{_shape}"
    _TO_1201[f"tuff_brick_{_shape}"] = f"stone_brick_{_shape}"
    _TO_1201[f"resin_brick_{_shape}"] = f"brick_{_shape}"
for _shape in ("slab", "stairs"):
    _TO_1201[f"polished_tuff_{_shape}"] = f"polished_andesite_{_shape}"

for _wax in ("", "waxed_"):
    for _patina in ("", "exposed_", "weathered_", "oxidized_"):
        _prefix = _wax + _patina
        _TO_1201[_prefix + "chiseled_copper"] = _prefix + "cut_copper"
        _TO_1201[_prefix + "copper_grate"] = "iron_bars"
        _TO_1201[_prefix + "copper_bulb"] = "redstone_lamp"
        _TO_1201[_prefix + "copper_door"] = "iron_door"
        _TO_1201[_prefix + "copper_trapdoor"] = "iron_trapdoor"

_TO_1192 = {
    "bamboo_block": "birch_log",
    "stripped_bamboo_block": "stripped_birch_log",
    "bamboo_mosaic": "birch_planks",
    "bamboo_mosaic_stairs": "birch_stairs",
    "bamboo_mosaic_slab": "birch_slab",
    "chiseled_bookshelf": "bookshelf",
    "decorated_pot": "flower_pot",
    "suspicious_sand": "sand",
    "suspicious_gravel": "gravel",
    "calibrated_sculk_sensor": "sculk_sensor",
    "piglin_head": "zombie_head",
    "piglin_wall_head": "zombie_wall_head",
    "pink_petals": "pink_tulip",
    "torchflower": "orange_tulip",
    "torchflower_crop": "wheat",
    "potted_torchflower": "potted_orange_tulip",
    "pitcher_plant": "lilac",
    "pitcher_crop": "lilac",
    "sniffer_egg": "turtle_egg",
}
_WOOD_FORMS = (
    "planks", "stairs", "slab", "door", "trapdoor", "fence", "fence_gate",
    "button", "pressure_plate", "sign", "wall_sign", "hanging_sign", "wall_hanging_sign",
)
for _wood, _rules in (("pale_oak", _TO_1201), ("cherry", _TO_1192), ("bamboo", _TO_1192)):
    for _form in _WOOD_FORMS:
        _rules[f"{_wood}_{_form}"] = f"birch_{_form}"
    if _wood != "bamboo":  # bamboo and bamboo_sapling already existed in 1.19.2
        for _form in ("log", "wood", "leaves", "sapling"):
            _rules[f"{_wood}_{_form}"] = f"birch_{_form}"
        for _form in ("log", "wood"):
            _rules[f"stripped_{_wood}_{_form}"] = f"stripped_birch_{_form}"
        _rules[f"potted_{_wood}_sapling"] = "potted_birch_sapling"

# No hanging sign existed in 1.19.2, even for an otherwise available wood.
for _wood in ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "crimson", "warped"):
    _TO_1192[f"{_wood}_hanging_sign"] = f"{_wood}_sign"
    _TO_1192[f"{_wood}_wall_hanging_sign"] = f"{_wood}_wall_sign"
for _wood in ("cherry", "bamboo"):
    _TO_1192[f"{_wood}_hanging_sign"] = "birch_sign"
    _TO_1192[f"{_wood}_wall_hanging_sign"] = "birch_wall_sign"


_BOOL = ("false", "true")
_CARDINAL = ("north", "east", "south", "west")
_FACING = (*_CARDINAL, "up", "down")
_SIXTEEN = tuple(str(number) for number in range(16))
_HALF = ("upper", "lower")
_TOP_BOTTOM = ("top", "bottom")
_CONNECTIONS = dict.fromkeys(_CARDINAL, _BOOL)
_COLUMN = {"axis": ("x", "y", "z")}
_WET = {"waterlogged": _BOOL}
_SIGN = {"rotation": _SIXTEEN, **_WET}
_WALL_SIGN = {"facing": _CARDINAL, **_WET}

# All fallback destinations with properties are covered here. Full cubes and
# other stateless replacements drop source properties. Keys and values both
# matter, e.g. a door accepts upper/lower but a trapdoor accepts top/bottom.
_SCHEMAS: dict[str, dict[str, tuple[str, ...]]] = {
    "redstone_lamp": {"lit": _BOOL},
    "glow_lichen": {**dict.fromkeys(_FACING, _BOOL), **_WET},
    "iron_bars": {**_CONNECTIONS, **_WET},
    "dispenser": {"facing": _FACING, "triggered": _BOOL},
    "hanging_roots": _WET,
    "sculk_sensor": {"power": _SIXTEEN, "sculk_sensor_phase": ("inactive", "active", "cooldown"), **_WET},
    "zombie_head": {"rotation": _SIXTEEN},
    "zombie_wall_head": {"facing": _CARDINAL},
    "wheat": {"age": tuple(str(number) for number in range(8))},
    "lilac": {"half": _HALF},
    "turtle_egg": {"eggs": ("1", "2", "3", "4"), "hatch": ("0", "1", "2")},
}
_FORM_SCHEMAS = {
    "stairs": {"facing": _CARDINAL, "half": _TOP_BOTTOM, "shape": ("straight", "inner_left", "inner_right", "outer_left", "outer_right"), **_WET},
    "slab": {"type": (*_TOP_BOTTOM, "double"), **_WET},
    "wall": {**dict.fromkeys(_CARDINAL, ("none", "low", "tall")), "up": _BOOL, **_WET},
    "door": {"facing": _CARDINAL, "half": _HALF, "hinge": ("left", "right"), "open": _BOOL, "powered": _BOOL},
    "trapdoor": {"facing": _CARDINAL, "half": _TOP_BOTTOM, "open": _BOOL, "powered": _BOOL, **_WET},
    "fence": {**_CONNECTIONS, **_WET},
    "fence_gate": {"facing": _CARDINAL, "in_wall": _BOOL, "open": _BOOL, "powered": _BOOL},
    "button": {"face": ("floor", "wall", "ceiling"), "facing": _CARDINAL, "powered": _BOOL},
    "pressure_plate": {"powered": _BOOL},
    "log": _COLUMN,
    "wood": _COLUMN,
    "sapling": {"stage": ("0", "1")},
    "leaves": {"persistent": _BOOL, "distance": tuple(str(number) for number in range(1, 8)), **_WET},
    "sign": _SIGN,
    "wall_sign": _WALL_SIGN,
    "hanging_sign": {"attached": _BOOL, **_SIGN},
    "wall_hanging_sign": _WALL_SIGN,
}
for _dest in set(_TO_1201.values()) | set(_TO_1192.values()):
    if _dest.startswith("potted_"):
        continue
    # Match the longest form first to distinguish a wall sign from a sign.
    for _form in sorted(_FORM_SCHEMAS, key=len, reverse=True):
        if _dest.endswith("_" + _form):
            _SCHEMAS[_dest] = _FORM_SCHEMAS[_form]
            break

_CRAFTER_ORIENTATIONS = {
    "north_up", "east_up", "south_up", "west_up",
    "up_north", "up_east", "up_south", "up_west",
    "down_north", "down_east", "down_south", "down_west",
}
_HEAD_INSTRUMENTS = {"zombie", "skeleton", "creeper", "dragon", "wither_skeleton", "piglin", "custom_head"}


def downgrade_blockstate(block_str: str, target_version: str) -> str:
    """Return a palette key for the exact target version.

    Unmapped names (including mod IDs) retain their properties. Explicit
    replacements keep only properties and values supported by the destination.
    The 1.19.2 target applies both downgrade steps in release order.
    """
    if target_version not in DATA_VERSIONS:
        raise ValueError(f"Unsupported Minecraft version {target_version!r}. Choose from {', '.join(DATA_VERSIONS)}.")
    name, props = parse_blockstate(block_str)
    namespace, source = name.split(":", 1)
    if target_version == "1.21.4" or namespace != "minecraft":
        return format_blockstate(name, props)

    dest = _TO_1201.get(source, source)
    if target_version == "1.19.2":
        dest = _TO_1192.get(dest, dest)
    if source == "crafter" and props.get("orientation") in _CRAFTER_ORIENTATIONS:
        props["facing"] = props["orientation"].split("_", 1)[0]

    if dest != source:
        allowed = _SCHEMAS.get(dest, {})
        props = {key: value for key, value in props.items() if value in allowed.get(key, ())}
    elif dest == "barrier":
        props.pop("waterlogged", None)
    elif dest.endswith(("_head", "_skull")):
        props.pop("powered", None)
    elif target_version == "1.19.2" and dest == "note_block" and props.get("instrument") in _HEAD_INSTRUMENTS:
        props["instrument"] = "harp"
    return format_blockstate("minecraft:" + dest, props)
