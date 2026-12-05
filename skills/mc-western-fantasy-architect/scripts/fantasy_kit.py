"""Composable Minecraft Java architecture in local block coordinates.

Each builder returns a fresh VoxelCanvas. Rotate a component before pasting it.
Facades look south (+Z), with +X to the right when viewed from the street.
Pass a preset stem or the role mapping returned by load_palette.
"""

from __future__ import annotations

import json
import math
import random
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Literal

if __package__:
    from .builder_core import VoxelCanvas, WeatheringPalette
    from .city_plan import generate_city_plan as _generate_city_plan
    from .color_theory import BLOCK_COLORS, apply_recess_ambient_occlusion
    from .version_compat import format_blockstate, parse_blockstate
else:
    from builder_core import VoxelCanvas, WeatheringPalette
    from city_plan import generate_city_plan as _generate_city_plan
    from color_theory import BLOCK_COLORS, apply_recess_ambient_occlusion
    from version_compat import format_blockstate, parse_blockstate


PaletteSpec = str | Mapping[str, Mapping[str, float]]
_PALETTE_DIR = Path(__file__).resolve().parents[1] / "assets" / "palettes"


def generate_city_plan(archetype: str, *, width: int = 320, depth: int = 320, seed: int = 0) -> dict:
    """Return terrain, routes, hero and housing parcels, and measured open space.

    A plot rectangle uses exclusive upper X/Z edges. Route widths are full
    widths in blocks. Each site dimension must be at least 64 blocks.
    """
    return _generate_city_plan(archetype, width=width, depth=depth, seed=seed)


def _dimension(name: str, value: int, minimum: int) -> None:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")


def _read_preset(name: str) -> dict:
    if not name or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(f"Expected a palette name such as 'default_gothic', got {name!r}")
    path = _PALETTE_DIR / f"{name}.json"
    if not path.is_file():
        raise ValueError(f"Unknown palette {name!r}")
    preset = json.loads(path.read_text(encoding="utf-8"))
    if preset["mc_version"] != "1.21.4":
        raise ValueError(f"Expected a 1.21.4 palette in {path.name}")
    return preset


def load_palette(name: str) -> dict[str, dict[str, float]]:
    """Read an installed 1.21.4 preset by stem. Each call returns editable roles."""
    return _read_preset(name)["roles"]


def load_fittings(name: str) -> dict[str, str]:
    """Return the preset's named interior and hardware states, if present."""
    return _read_preset(name).get("fittings", {})


def _nordic_roles(default: str, palette: PaletteSpec | None) -> dict[str, Mapping[str, float]]:
    """Keep specialized timber, hearth and winter roles with a partial override."""
    roles = load_palette(default)
    if palette is not None and palette != default:
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    return roles


def with_properties(state: str, **properties: str) -> str:
    """Apply orientation or placement properties, preserving the rest of the state."""
    name, original = parse_blockstate(state)
    return format_blockstate(name, original | properties)


class _Materials:
    def __init__(self, palette: PaletteSpec, seed: int) -> None:
        self.roles = load_palette(palette) if isinstance(palette, str) else palette
        self.weather = WeatheringPalette(seed=seed, scale=4.0)

    def pick(self, role: str, x: int = 0, y: int = 0, z: int = 0, **properties: str) -> str:
        weights = self.roles[role]
        state = self.weather.choose(x, y, z, weights)
        if properties:
            return with_properties(state, **properties)
        return state

    def gradient(self, low: str, high: str, x: int, y: int, z: int,
                 min_y: int, max_y: int) -> str:
        return self.weather.gradient(x, y, z, self.roles[low], self.roles[high], min_y, max_y)


_CARVING_PRESETS = {
    "gothic": "default_gothic", "gothic_lancet": "default_gothic", "gothic_grand": "default_gothic",
    "castle": "castle_fortress", "medieval": "medieval_half_timber",
    "medieval_shuttered": "medieval_half_timber", "medieval_iron": "medieval_half_timber",
    "elven": "high_elven_rivendell", "elven_ogee": "high_elven_rivendell",
    "elven_natural": "high_elven_rivendell",
}
_JOINERY_WOODS = {"oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "pale_oak",
                  "mangrove", "cherry", "bamboo", "warped", "crimson"}
_ELVEN_STONE_AND_WOOD = {
    "stone", "cobblestone", "deepslate", "blackstone", "granite", "andesite", "diorite",
    "quartz", "calcite", "sandstone", "tuff", "prismarine", "amethyst", "terracotta",
    "glass", "leaves", "azalea", "moss", "mossy", *_JOINERY_WOODS,
}
_ELVEN_LIGHTS = {"sea_lantern", "shroomlight", "glowstone", "end_rod",
                 "pearlescent_froglight", "ochre_froglight", "verdant_froglight"}


def _elven_carving_state(role: str, state: str) -> bool:
    """Keep natural materials in carved fittings, including when borrowing a castle palette."""
    namespace, block = parse_blockstate(state)[0].split(":", 1)
    if namespace != "minecraft" or block == "gilded_blackstone" or block.endswith("_ore"):
        return False
    if block in _ELVEN_LIGHTS:
        return True
    return role != "light" and not _ELVEN_STONE_AND_WOOD.isdisjoint(block.split("_"))


def _persistent_leaves(state: str) -> str:
    if parse_blockstate(state)[0].endswith("_leaves"):
        return with_properties(state, persistent="true")
    return state


def _suspended_light(state: str) -> str:
    block = parse_blockstate(state)[0]
    if block in ("minecraft:lantern", "minecraft:soul_lantern"):
        return with_properties(state, hanging="true")
    if block == "minecraft:end_rod":
        return with_properties(state, facing="down")
    return state


def _carving_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    """Overlay shape roles on the style preset. Match small joinery to its shutter wood."""
    defaults = load_palette(_CARVING_PRESETS[style])
    if style == "elven_natural":
        defaults["light"] = {"minecraft:shroomlight": 1}
    overrides = load_palette(palette) if isinstance(palette, str) else palette
    if overrides and style.startswith("elven"):
        # Retain the weight ratios of suitable choices. An all-metal override
        # leaves the original natural fitting in place.
        for role, choices in overrides.items():
            natural = {state: weight for state, weight in choices.items()
                       if _elven_carving_state(role, state)}
            if any(weight > 0 for weight in natural.values()):
                defaults[role] = natural
    elif overrides:
        defaults.update(overrides)

    woods = {}
    for state, weight in defaults["shutter"].items():
        wood = parse_blockstate(state)[0].removeprefix("minecraft:").removesuffix("_trapdoor")
        if wood in _JOINERY_WOODS:
            woods[wood] = woods.get(wood, 0) + weight
    for role, form in (("wood_stair", "stairs"), ("fence_gate", "fence_gate")):
        defaults.setdefault(role, {f"minecraft:{wood}_{form}": weight
                                   for wood, weight in (woods or {"spruce": 1}).items()})
    return _Materials(defaults, seed)


def _gable_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    """Choose ashlar, pale ribs and a dark-backed cornice independently."""
    defaults = {
        "recess": "blackstone", "wall": "stone_bricks", "rib": "smooth_quartz",
        "rib_stair": "smooth_quartz_stairs", "rib_slab": "smooth_quartz_slab",
        "shaft": "diorite_wall", "mullion": "andesite_wall", "coping": "smooth_quartz",
        "coping_stair": "smooth_quartz_stairs", "drip": "polished_blackstone_bricks",
        "boss": "chiseled_quartz_block", "petal": "gray_stained_glass",
        "jewel": "yellow_stained_glass", "needle": "end_rod[facing=up]",
    }
    if style == "elven":
        defaults.update(wall="polished_diorite", petal="cyan_stained_glass",
                        jewel="lime_stained_glass")
    roles = {role: {"minecraft:" + state: 1} for role, state in defaults.items()}
    # Explicit gable roles take precedence over generic kit or sanctuary roles.
    overrides = load_palette(palette) if isinstance(palette, str) else palette or {}
    aliases = {
        "recess": ("spire_dark",), "wall": ("wall",), "rib": ("plinth_cap", "spire_light"),
        "rib_stair": ("masonry_stair", "spire_light_stair"),
        "rib_slab": ("masonry_slab", "spire_light_slab"), "shaft": ("masonry_wall",),
        "mullion": ("masonry_wall",),
        "coping": ("spire_light",), "coping_stair": ("spire_light_stair",),
        "drip": ("foundation",), "boss": ("accent",),
        "petal": ("window",), "jewel": ("window_accent", "clerestory_glass"), "needle": (),
    }
    for role, names in aliases.items():
        for name in (*names, "gable_" + role):
            choices = overrides.get(name, {})
            if style == "elven":
                choices = {state: weight for state, weight in choices.items()
                           if _harbor_elven_state(role, state)}
            if any(weight > 0 for weight in choices.values()):
                roles[role] = choices
    return _Materials(roles, seed)


def _gable_lancet(c: VoxelCanvas, m: _Materials, left: int, right: int, crown: int) -> None:
    """Cut a blind light, then set two hooked cusps within its deep pointed hood."""
    centre = (left + right) / 2
    radius = (right - left) / 2
    rise = min(crown - 4, max(3, round(radius * 1.15)))
    spring = crown - rise
    for x in range(left, right + 1):
        t = abs(x - centre) / radius
        head = crown - math.ceil(rise * (1 - math.sqrt(max(0, 1 - (t * t + 2 * t) / 3))))
        facing = "west" if x < centre else "east"
        if x in (left, right):
            for y in range(2, spring + 1):
                c.set_block(x, y, 2, m.pick("shaft", x, y, 2, up="true"))
            c.set_block(x, spring, 2, m.pick("boss", x, spring, 2))
            c.set_block(x, 2, 2, m.pick("rib", x, 2, 2))
            continue
        # Each side light rounds upward one column in from the jamb. The
        # next column descends into a pendant cusp, then turns sharply up
        # into the taller centre light. Keep both lobes open below the cusp.
        inset = min(x - left, right - x)
        soffit = head
        if inset == 1:
            soffit = min(head, spring + 2)
        elif inset == 2 and abs(x - centre) >= 0.9:
            soffit = min(head, spring + 2)
        for y in range(2, soffit):
            c.set_block(x, y, 1, "air")
        for y in range(soffit, head):
            c.set_block(x, y, 1, m.pick("rib", x, y, 1))
        c.set_block(x, head, 2, m.pick("rib", x, head, 2))
        if inset == 2 and abs(x - centre) >= 0.9:
            c.set_block(x, soffit, 2, m.pick("rib", x, soffit, 2))
            c.set_block(x, soffit - 1, 1, m.pick("rib_stair", x, soffit - 1, 1,
                                               half="top", facing=facing, shape="straight"))
        elif abs(x - centre) >= 1:
            c.set_block(x, soffit, 2, m.pick("rib_stair", x, soffit, 2,
                                           half="top", facing=facing, shape="straight"))
    if right - left >= 7:
        # Recess the slender middle shaft behind the hood. Its fork reaches
        # the undersides of the cusps, leaving a third light above the two stems.
        mid = round(centre)
        for y in range(2, spring + 1):
            c.set_block(mid, y, 1, m.pick("mullion", mid, y, 1, up="true"))
        for dx in (-1, 1):
            c.set_block(mid + dx, spring + 1, 1, m.pick("rib_stair", mid + dx, spring + 1, 1,
                        facing="west" if dx < 0 else "east", half="bottom", shape="straight"))


def _gable_rose(c: VoxelCanvas, m: _Materials, cx: int, cy: int, radius: int) -> None:
    """Cut a radial wheel with a rebated rim and a projecting central boss."""
    sectors = 8 if radius >= 5 else 4
    sector = math.tau / sectors
    for dy in range(-radius - 1, radius + 2):
        for dx in range(-radius - 1, radius + 2):
            x, y = cx + dx, cy + dy
            distance = math.hypot(dx, dy)
            if distance > radius + 1.05:
                continue
            angle = math.atan2(dx, dy) % sector
            to_rib = distance * math.sin(min(angle, sector - angle))
            if distance >= radius + 0.45:
                c.set_block(x, y, 1, m.pick("drip", x, y, 1))
            elif distance >= radius - 0.55:
                c.set_block(x, y, 1, m.pick("drip", x, y, 1))
                c.set_block(x, y, 2, m.pick("rib", x, y, 2))
            elif to_rib <= max(0.51, radius * 0.065):
                c.set_block(x, y, 1, m.pick("rib", x, y, 1))
                if dx == 0:
                    c.set_block(x, y, 2, m.pick("shaft", x, y, 2, up="true"))
                elif dy == 0:
                    c.set_block(x, y, 2, m.pick("rib_slab", x, y, 2, type="top"))
                else:
                    c.set_block(x, y, 2, m.pick("rib_stair", x, y, 2,
                                facing="east" if dx > 0 else "west",
                                half="bottom" if dy > 0 else "top", shape="straight"))
            else:
                c.set_block(x, y, 1, "air")
                # The cutwork reads against exposed black. Reserve a few
                # small pieces of glass for the outer tips of the lateral fans.
                if distance > radius * 0.68 and 0 < abs(dy) <= max(1, radius // 4):
                    role = "jewel" if dy < 0 else "petal"
                    c.set_block(x, y, 0, m.pick(role, abs(dx), abs(dy), 0))
    c.set_block(cx, cy, 2, m.pick("rib", cx, cy, 2))
    c.set_block(cx, cy, 3, m.pick("boss", cx, cy, 3))


def _gable_shield(c: VoxelCanvas, m: _Materials, cx: int, top: int) -> None:
    """Bed an escutcheon in the tympanum and raise its cross two planes forward."""
    for row, half in enumerate((0, 1, 2, 2)):
        y = top - 3 + row
        for dx in range(-half, half + 1):
            c.set_block(cx + dx, y, 1, m.pick("recess", cx + dx, y, 1))
            if dx == 0 or (row == 2 and abs(dx) == 1):
                c.set_block(cx + dx, y, 2, m.pick("rib", cx + dx, y, 2))
                role = "boss" if row == 2 and dx == 0 else "rib_slab" if dx else "shaft"
                props = {"type": "top"} if dx else {}
                c.set_block(cx + dx, y, 3, m.pick(role, cx + dx, y, 3, **props))


def _gable_pinnacle(c: VoxelCanvas, m: _Materials, cx: int, shoulder: int) -> None:
    """Carry the rake on a buttress, a three-wide gablet and a single needle."""
    for x in range(cx - 1, cx + 2):
        for y in range(shoulder + 2):
            for z in (1, 2):
                role = "rib" if x == cx else "wall"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            if y in (1, shoulder - 2):
                c.set_block(x, y, 3, m.pick("rib_slab", x, y, 3, type="top"))
        peak_y = shoulder + 2
        if x == cx:
            c.set_block(x, peak_y, 2, m.pick("coping", x, peak_y, 2))
        else:
            c.set_block(x, peak_y, 2, m.pick("coping_stair", x, peak_y, 2, half="bottom",
                                            facing="east" if x < cx else "west", shape="straight"))
    for y in range(2, shoulder + 1):
        c.set_block(cx, y, 3, m.pick("shaft", cx, y, 3, up="true"))
    for y, role in ((shoulder + 3, "boss"), (shoulder + 4, "shaft"),
                    (shoulder + 5, "shaft"), (shoulder + 6, "needle")):
        c.set_block(cx, y, 2, m.pick(role, cx, y, 2))


def _greek_temple_column(c: VoxelCanvas, m: _Materials, x: int, z: int, abacus: int,
                         order: str, across_x: bool) -> None:
    """A fluted drum, neck and echinus, or a moulded base and transverse scrolls."""
    arms = ((0, -1, "south"), (1, 0, "west"), (0, 1, "north"), (-1, 0, "east"))
    foot = 3
    if order == "ionic":
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                state = (m.pick("masonry_slab", x, foot, z, type="bottom") if dx and dz
                         else m.pick("trim", x, foot, z))
                c.set_block(x + dx, foot, z + dz, state)
        foot += 1
    for y in range(foot, abacus - 1):
        c.set_block(x, y, z, m.pick("column", x, y, z))
        for dx, dz, inward in arms:
            u, v = x + dx, z + dz
            # The four recessed corners continue up the shaft. Narrow only the
            # last two drums below the collar to keep the taper out of the base.
            if y >= abacus - 3:
                state = m.pick("masonry_wall", u, y, v, up="true", **{inward: "tall"})
            else:
                state = m.pick("column", u, y, v)
            c.set_block(u, y, v, state)
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            u, v = x + dx, z + dz
            c.set_block(u, abacus - 1, v, m.pick("capital", u, abacus - 1, v))
            c.set_block(u, abacus, v, m.pick("trim", u, abacus, v))
    if order == "doric":
        # Inverted stairs splay out to the lip of the square abacus.
        for dx, dz, inward in arms:
            c.set_block(x + 2 * dx, abacus, z + 2 * dz,
                        m.pick("masonry_stair", x, abacus, z, facing=inward, half="top",
                               shape="straight"))
    else:
        for sign in (-1, 1):
            u, v = (x + sign * 2, z) if across_x else (x, z + sign * 2)
            c.set_block(u, abacus, v, m.pick("masonry_slab", u, abacus, v, type="bottom"))
            c.set_block(u, abacus - 1, v, m.pick("capital", u, abacus - 1, v))
            inward = ("east" if sign < 0 else "west") if across_x else (
                "south" if sign < 0 else "north")
            c.set_block(u, abacus - 2, v, m.pick("masonry_stair", u, abacus - 2, v,
                                                facing=inward, half="top", shape="straight"))
            faces = ((0, -1, "north"), (0, 1, "south")) if across_x else (
                (-1, 0, "west"), (1, 0, "east"))
            for dx, dz, facing in faces:
                c.set_block(u + dx, abacus - 1, v + dz,
                            f"minecraft:stone_button[face=wall,facing={facing},powered=false]")


def _greek_temple_frieze(c: VoxelCanvas, m: _Materials, posts: list[int], fixed: int,
                         outward: int, along_x: bool, abacus: int, order: str) -> None:
    """The Doric triglyph axes continue over the column and the middle of each bay."""
    marks = set(posts)
    marks.update((a + b) // 2 for a, b in zip(posts, posts[1:]))
    for t in range(posts[0] - 1, posts[-1] + 2):
        for inset in (-1, 0, 1):
            cross = fixed + inset * outward
            x, z = (t, cross) if along_x else (cross, t)
            c.set_block(x, abacus + 1, z, m.pick("trim", x, abacus + 1, z))
            for y in (abacus + 2, abacus + 3):
                c.set_block(x, y, z, m.pick("metope", x, y, z))
        x, z = (t, fixed + 2 * outward) if along_x else (fixed + 2 * outward, t)
        if order == "doric" and t in marks:
            for y in (abacus + 2, abacus + 3):
                c.set_block(x, y, z, m.pick("pigment_blue", x, y, z))
            c.set_block(x, abacus + 1, z, m.pick("masonry_slab", x, abacus + 1, z, type="top"))
        elif order == "ionic":
            role = "pigment_red" if t in posts else "frieze"
            c.set_block(x, abacus + 2, z, m.pick(role, x, abacus + 2, z))
            if t % 2 == 0:
                c.set_block(x, abacus + 3, z,
                            m.pick("masonry_slab", x, abacus + 3, z, type="top"))


def _greek_temple_roof(c: VoxelCanvas, m: _Materials, width: int, depth: int, spring: int) -> None:
    """Half-course pan tiles with raised covers, a marble rake and a shallow relief field."""
    cx = (width - 1) / 2
    run = cx - 3
    rise = max(4, round(run / 3.2))
    for x in range(3, width - 3):
        half_steps = round(2 * rise * (1 - abs(x - cx) / run))
        roof_y = spring + half_steps // 2
        for z in range(3, depth - 3):
            rim = z in (3, depth - 4)
            # A cover-tile seam runs from ridge to eave every four courses.
            raised = int(not rim and min(z - 3, depth - 4 - z) > 1 and (z - 4) % 4 == 0)
            course = half_steps + raised
            y = spring + course // 2
            solid = "trim" if rim else "roof"
            slab = "masonry_slab" if rim else "roof_slab"
            bed = "trim" if x in (3, width - 4) else solid
            c.set_block(x, y - 1, z, m.pick(bed, x, y - 1, z))
            state = m.pick(solid, x, y, z) if course % 2 else m.pick(slab, x, y, z, type="bottom")
            c.set_block(x, y, z, state)
            if abs(x - cx) <= 0.5 and not rim:
                c.set_block(x, y, z, m.pick("roof", x, y, z))
        for back, face in ((5, 4), (depth - 6, depth - 5)):
            for y in range(spring, roof_y):
                c.set_block(x, y, back, m.pick("tympanum", x, y, back))
            # A flanking procession kneels towards a standing central figure.
            # The lowest figures recline in the narrowing outer angles.
            h = roof_y - spring
            dx = abs(x - round(cx))
            if h <= 1:
                continue
            if dx == 0:
                rows = range(min(5, h))
            elif dx in (1, 2):
                rows = (0, 2) if dx == 1 else (2,)
            else:
                rows = ((0,), (0, 1), (1, 2), (), (0,))[((dx - 3) % 5)]
            for row in rows:
                if row < h - 1 or dx == 0 and row < h:
                    role = "relief" if dx == 0 or row > 0 else "masonry_slab"
                    props = {"type": "bottom"} if role == "masonry_slab" else {}
                    c.set_block(x, spring + row, face, m.pick(role, x, spring + row, face, **props))
    # Low palmettes at the three angles terminate each pediment.
    for z in (3, depth - 4):
        for x in (3, width - 4):
            c.set_block(x, spring, z, m.pick("trim", x, spring, z))
            c.set_block(x, spring + 1, z, m.pick("masonry_slab", x, spring + 1, z, type="bottom"))
        apex = spring + rise
        mid = round(cx)
        c.set_block(mid, apex, z, m.pick("trim", mid, apex, z))
        c.set_block(mid, apex + 1, z, m.pick("capital", mid, apex + 1, z))
        c.set_block(mid, apex + 2, z, m.pick("masonry_wall", mid, apex + 2, z, up="true"))
        for dx in (-1, 1):
            c.set_block(mid + dx, apex + 1, z, m.pick("masonry_stair", mid + dx, apex + 1, z,
                        facing="east" if dx < 0 else "west", half="bottom", shape="straight"))


def _greek_temple_cella(c: VoxelCanvas, m: _Materials, width: int, depth: int,
                        abacus: int, side_posts: list[int]) -> None:
    """Pronaos, axial bronze doors swung back, benches, votive lamps and cult image."""
    west, east, north, south = 12, width - 13, 14, depth - 17
    mid = width // 2
    for x in range(west, east + 1):
        for z in range(north, south + 1):
            edge = x in (west, east) or z in (north, south)
            if edge:
                for y in range(3, abacus + 1):
                    if z == south and abs(x - mid) <= 2 and y < abacus - 2:
                        continue
                    role = "trim" if y in (3, abacus - 2) else "wall"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
                continue
            # Turn a two-tone key border around the altar and central floor.
            ix, iz = min(x - west, east - x), min(z - north, south - z)
            if ix == 1 or iz == 1:
                c.set_block(x, 2, z, m.pick("trim", x, 2, z))
            elif ((ix in (2, 3) and (z - north + 3 * (ix - 2)) % 6 <= 3) or
                  (iz in (2, 3) and (x - west + 3 * (iz - 2)) % 6 <= 3)):
                c.set_block(x, 2, z, m.pick("mosaic", x, 2, z))
    for z in side_posts[1:-1]:
        if not north + 4 <= z <= south - 3:
            continue
        for x, inward, facing in ((west, 1, "west"), (east, -1, "east")):
            c.fill((x - inward, 3, z), (x - inward, abacus - 1, z), m.pick("column", x, 3, z))
            for dz in (-1, 0, 1):
                c.set_block(x + inward, 3, z + dz, m.pick("masonry_stair", x, 3, z + dz,
                            facing=facing, half="bottom", shape="straight"))
            c.set_block(x + inward, 7, z, m.pick("masonry_slab", x, 7, z, type="top"))
            c.set_block(x + inward, 8, z, "minecraft:lantern[hanging=false]")
    for dx in (-3, 3):
        x = mid + dx
        c.fill((x, 3, south + 1), (x, abacus - 3, south + 1), m.pick("column", x, 3, south))
        c.set_block(x, abacus - 2, south + 1, m.pick("capital", x, abacus - 2, south))
        # The monumental leaves are parked against the jambs, facing the nave.
        for y in range(3, abacus - 3):
            for z in (south - 1, south - 2):
                c.set_block(x, y, z, m.pick("bronze", x, y, z))
    c.fill((mid - 3, abacus - 1, south + 1), (mid + 3, abacus - 1, south + 1),
           m.pick("trim", mid, abacus - 1, south))

    # The figure, stepped throne and shield share the raised base. Keep the
    # approach and a route around the votive furniture at the original floor.
    altar = north + 3
    for dx in range(-4, 5):
        for y in range(4, abacus - 1):
            x = mid + dx
            if abs(dx) == 4:
                c.set_block(x, y, north + 1, m.pick("column", x, y, north))
            else:
                role = "ochre" if y in (4, abacus - 2) else "pigment_blue"
                c.set_block(x, y, north + 1, m.pick(role, x, y, north))
    c.fill((mid - 4, abacus - 1, north + 1), (mid + 4, abacus - 1, north + 1),
           m.pick("trim", mid, abacus - 1, north))
    c.fill((mid - 3, 3, altar - 2), (mid + 3, 3, altar + 2), m.pick("plinth_cap", mid, 3, altar))
    c.fill((mid - 2, 4, altar - 1), (mid + 2, 4, altar + 1), m.pick("trim", mid, 4, altar))
    for dx in (-1, 1):
        c.fill((mid + dx, 5, altar), (mid + dx, 6, altar), m.pick("column", mid + dx, 5, altar))
    c.fill((mid - 1, 7, altar), (mid + 1, 8, altar), m.pick("relief", mid, 7, altar))
    c.set_block(mid, 9, altar, m.pick("trim", mid, 9, altar))
    c.set_block(mid, 10, altar, m.pick("gilt", mid, 10, altar))
    c.set_block(mid + 2, 8, altar, m.pick("trim", mid + 2, 8, altar))
    for y in range(4, 11):
        c.set_block(mid + 3, y, altar, "minecraft:birch_fence")
    c.set_block(mid + 3, 11, altar, "minecraft:end_rod[facing=up]")
    for dx, y in ((-2, 6), (-3, 7), (-2, 7), (-1, 7), (-2, 8)):
        c.set_block(mid + dx, y, altar + 1, m.pick("bronze", mid + dx, y, altar + 1))
    c.set_block(mid - 2, 7, altar + 2,
                "minecraft:stone_button[face=wall,facing=south,powered=false]")
    for dx in (-4, 4):
        x = mid + dx
        c.set_block(x, 3, altar + 4, m.pick("capital", x, 3, altar))
        c.set_block(x, 4, altar + 4, "minecraft:candle[candles=4,lit=true,waterlogged=false]")


def build_greek_peripteral_temple(
    width: int = 43, depth: int = 69, *, order: Literal["doric", "ionic"] = "doric",
    column_height: int = 14, palette: PaletteSpec | None = "marble_acropolis", seed: int = 0,
) -> VoxelCanvas:
    """Build a south-facing temple with a continuous peristyle and a furnished cella.

    X=0..width-1 and Z=0..depth-1 enclose the three steps at Y=0,1,2.
    Enter on X=width//2 from Z=depth-1. From the stylobate (feet Y=3),
    reach the statue dais at Z=19 or circumnavigate behind the cella on X=9.
    Columns rise to the abacus at Y=2+column_height. The default is hexastyle.
    """
    _dimension("width", width, 35)
    _dimension("depth", depth, 43)
    _dimension("column_height", column_height, 10)
    if order not in ("doric", "ionic"):
        raise ValueError("order must be 'doric' or 'ionic'")
    roles = load_palette("marble_acropolis")
    if palette is not None and palette != "marble_acropolis":
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    m = _Materials(roles, seed)
    c = VoxelCanvas()
    abacus = 2 + column_height
    for y in range(3):
        for x in range(y, width - y):
            for z in range(y, depth - y):
                role = ("foundation", "plinth_cap", "floor")[y]
                state = m.pick(role, x, y, z)
                if abs(x - width // 2) <= 3 and z in (y, depth - 1 - y):
                    state = m.pick("masonry_stair", x, y, z, facing="south" if z == y else "north",
                                   half="bottom", shape="straight")
                c.set_block(x, y, z, state)
    # An even facade count centres the open axial bay. Carry the resulting
    # intercolumniation around both flanks, distributing integer remainders.
    across = max(4, 2 * round(((width - 13) / 6 + 1) / 2))
    pitch = (width - 13) / (across - 1)
    along = max(5, 1 + round((depth - 13) / pitch))
    xs = [6 + round(i * (width - 13) / (across - 1)) for i in range(across)]
    zs = [6 + round(i * (depth - 13) / (along - 1)) for i in range(along)]
    for z in (zs[0], zs[-1]):
        for x in xs:
            _greek_temple_column(c, m, x, z, abacus, order, True)
    for x in (xs[0], xs[-1]):
        for z in zs[1:-1]:
            _greek_temple_column(c, m, x, z, abacus, order, False)
    for i, outward in ((0, -1), (-1, 1)):
        _greek_temple_frieze(c, m, xs, zs[i], outward, True, abacus, order)
        _greek_temple_frieze(c, m, zs, xs[i], outward, False, abacus, order)
    # Recess each ceiling panel behind a grid of transverse and longitudinal
    # beams. Their shadow and the alternating bosses read from the porch below.
    for x in range(5, width - 5):
        for z in range(5, depth - 5):
            if x in (5, width - 6) or z in (5, depth - 6):
                continue
            c.set_block(x, abacus + 2, z, m.pick("wall", x, abacus + 2, z))
            bar_x, bar_z = (x - 6) % 4 == 0, (z - 6) % 4 == 0
            if bar_x or bar_z:
                c.set_block(x, abacus + 1, z, m.pick("trim", x, abacus + 1, z))
            if bar_x and bar_z:
                c.set_block(x, abacus, z, m.pick("capital", x, abacus, z))
            elif (x - 8) % 8 == 0 and (z - 8) % 8 == 0:
                c.set_block(x, abacus + 2, z, "minecraft:ochre_froglight[axis=y]")
    for x in range(3, width - 3):
        for z in range(3, depth - 3):
            if min(x, width - 1 - x, z, depth - 1 - z) <= 6:
                c.set_block(x, abacus + 4, z, m.pick("trim", x, abacus + 4, z))
    _greek_temple_cella(c, m, width, depth, abacus, zs)
    _greek_temple_roof(c, m, width, depth, abacus + 5)
    return c


def build_gothic_tracery_gable(
    width: int = 31, height: int = 29, *, style: Literal["gothic", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Carve a south-facing gable into four occupied depth planes.

    Seat the rear at z=0 and the sill at y=0. The outside bounds are
    x=0..width-1, y=0..height-1, z=0..3. The cross finishes the central
    ridge; the flanking needles sit above the ends of the stepped rake.
    """
    _dimension("width", width, 23)
    _dimension("height", height, 23)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the rose and cross")
    if style not in ("gothic", "elven"):
        raise ValueError("style must be 'gothic' or 'elven'")
    m = _gable_materials(style, palette, seed)
    c = VoxelCanvas()
    cx = width // 2
    shoulder = round(height * 0.32)
    peak = height - 5
    slope = (peak - shoulder) / (cx - 1)
    roof = [peak - round(min(cx - 1, abs(x - cx)) * slope) for x in range(width)]
    for x, top in enumerate(roof):
        for y in range(top + 1):
            c.set_block(x, y, 0, m.pick("recess", x, y, 0))
            c.set_block(x, y, 1, m.pick("wall", x, y, 1))
        c.set_block(x, 0, 2, m.pick("drip", x, 0, 2))
        c.set_block(x, 0, 3, m.pick("rib_stair", x, 0, 3, facing="north", half="top",
                                   shape="straight"))
        c.set_block(x, 1, 2, m.pick("rib", x, 1, 2))
        c.set_block(x, 1, 3, m.pick("rib_slab", x, 1, 3, type="bottom"))

    radius = max(3, min((width - 7) // 4, (height - 4) // 5))
    # Fit the whole circle beneath both sloping rakes, including its bevel.
    shield_top = min(peak - 3, roof[cx - 2] - 1)
    cy = min(peak - 1 - math.ceil((radius + 0.7) * math.hypot(1, slope)),
             shield_top - 3 - radius)
    bays = max(3, 2 * ((width - 7) // 16) + 1)
    jambs = [3 + round(i * (width - 7) / bays) for i in range(bays + 1)]
    for left, right in zip(jambs, jambs[1:]):
        mid = (left + right) // 2
        crown = min(roof[mid] - 2, cy - radius + min(2, abs(mid - cx) // 3))
        _gable_lancet(c, m, left, right, crown)
    _gable_rose(c, m, cx, cy, radius)
    _gable_shield(c, m, cx, shield_top)

    for x in range(1, width - 1):
        top = roof[x]
        outward = roof[x - 1] if x <= cx else roof[x + 1]
        for y in range(max(0, outward - 1), top):
            c.set_block(x, y, 2, m.pick("drip", x, y, 2))
        for y in range(outward + 1, top + 1):
            c.set_block(x, y, 3, m.pick("coping", x, y, 3))
        c.set_block(x, top, 2, m.pick("coping", x, top, 2))
        c.set_block(x, top, 3, m.pick("coping_stair", x, top, 3, half="bottom",
                                     facing="east" if x < cx else "west", shape="straight"))
    for x in (1, width - 2):
        _gable_pinnacle(c, m, x, shoulder)

    for y in range(peak - 2, height):
        c.set_block(cx, y, 2, m.pick("rib", cx, y, 2))
        role = "boss" if y in (peak - 1, height - 3) else "shaft"
        c.set_block(cx, y, 3, m.pick(role, cx, y, 3))
    for dx in (-2, -1, 1, 2):
        y = height - 3
        role = "rib_slab" if abs(dx) == 2 else "rib"
        props = {"type": "top"} if abs(dx) == 2 else {}
        c.set_block(cx + dx, y, 2, m.pick(role, cx + dx, y, 2, **props))
    return c


def build_plinth(width: int, depth: int, height: int = 3, *,
                 palette: PaletteSpec = "default_gothic", seed: int = 0) -> VoxelCanvas:
    """Solid rectangular footing starting at (0,0,0). Set walls on the inset top.

    The broad foot steps inward after the first course and every two courses
    thereafter. The inset stops before either dimension would disappear.
    """
    _dimension("width", width, 3)
    _dimension("depth", depth, 3)
    _dimension("height", height, 1)
    stone = _Materials(palette, seed)
    canvas = VoxelCanvas()
    max_inset = (min(width, depth) - 1) // 2
    for y in range(height):
        inset = min((y + 1) // 2, max_inset)
        for x in range(inset, width - inset):
            for z in range(inset, depth - inset):
                state = stone.gradient("foundation", "plinth_cap", x, y, z, 0, max(1, height - 1))
                canvas.set_block(x, y, z, state)
    return canvas


def _terrace_parapet(canvas: VoxelCanvas, materials: _Materials, y: int,
                     rail: set[tuple[int, int]]) -> None:
    """Connect each balustrade run and cap its corners and gateposts."""
    for x, z in rail:
        arms = {name: "low" if neighbor in rail else "none" for name, neighbor in (
            ("west", (x - 1, z)), ("east", (x + 1, z)),
            ("north", (x, z - 1)), ("south", (x, z + 1)))}
        along_x = arms["west"] == arms["east"] == "low"
        along_z = arms["north"] == arms["south"] == "low"
        if along_x or along_z:
            state = materials.pick("masonry_wall", x, y, z, up="false", **arms)
        else:
            state = materials.pick("plinth_cap", x, y, z)
            canvas.set_block(x, y + 1, z, materials.pick("masonry_slab", x, y + 1, z,
                                                         type="bottom"))
        canvas.set_block(x, y, z, state)


def _needle_belfry(c: VoxelCanvas, m: _Materials, radius: int, deck: int,
                   height: int, *, bridge_level: bool) -> None:
    """Pointed arcades with glazing set one block behind the stone intrados."""
    disk, inside = _tower_section(radius, True)
    lip, _ = _tower_section(radius + 1, True)
    for x, z in lip:
        if bridge_level and max(abs(x), abs(z)) <= 2:
            continue  # Keep the continuing flight open through the first floor.
        role = "floor" if (x, z) in inside else "plinth_cap"
        c.set_block(x, deck, z, m.pick(role, x, deck, z))

    for x, z in disk - inside:
        if bridge_level and abs(x) == abs(z) == 3:
            continue  # Clear the gallery's inner corners around the 5x5 stairwell.
        on_axis_face = max(abs(x), abs(z)) == radius
        u = min(abs(x), abs(z))
        for dy in range(1, height):
            head = height - 1 - u
            portal = bridge_level and abs(x) == radius
            sill = 1 if portal else 2
            if on_axis_face and u <= 1 and sill <= dy < head:
                if not portal:
                    across_x = abs(z) == radius
                    px, pz = (x, z - (1 if z > 0 else -1)) if across_x else (
                        x - (1 if x > 0 else -1), z)
                    if dy == sill:
                        c.set_block(px, deck + dy - 1, pz, m.pick("plinth_cap", px, deck, pz))
                    dark = "minecraft:black_stained_glass_pane"
                    c.set_block(px, deck + dy, pz, _glazing(
                        dark, east=across_x, west=across_x, north=not across_x,
                        south=not across_x))
                continue
            role = "upper_wall"
            if on_axis_face and u <= 1 and dy == head:
                role = "accent" if u == 0 else "trim"
            elif dy in (1, height - 1):
                role = "plinth_cap"
            c.set_block(x, deck + dy, z, m.pick(role, x, deck + dy, z))

    # Engaged shafts cast a second, deeper reveal around each dark lancet.
    for quarter in range(4):
        face = VoxelCanvas()
        for x in (-2, 2):
            for dy in range(1, height):
                role = "masonry_wall" if 1 < dy < height - 1 else "trim"
                face.set_block(x, deck + dy, radius + 1, m.pick(role, x, deck + dy, radius))
        c.paste(face.rotate_y(quarter))


def _needle_roof(c: VoxelCanvas, m: _Materials, cx: int, cz: int, eave: int,
                 radius: int, rise: int, *, pale: bool) -> None:
    """An octagonal concave skirt, retaining the lap under each smaller course."""
    inner_above: set[tuple[int, int]] = set()
    field = "spire_light" if pale else "spire_dark"
    for level in range(rise, -1, -1):
        r = round(radius * (1 - level / rise) ** 1.35)
        disk, inner = _tower_section(r, True)
        y = eave + level
        for u, v in disk - (inner & inner_above):
            x, z = cx + u, cz + v
            role = "trim" if level == 0 else field
            c.set_block(x, y, z, m.pick(role, x, y, z))
        inner_above = inner
    c.set_block(cx, eave + rise + 1, cz, m.pick("finial", cx, eave + rise + 1, cz))
    c.set_block(cx, eave + rise + 2, cz, "minecraft:end_rod[facing=up]")


def _needle_turretlet(c: VoxelCanvas, m: _Materials, radius: int,
                      deck: int, sx: int, sz: int) -> None:
    """Carry a small lookout on diagonal masonry corbels seated in the shaft."""
    root = math.floor((radius - 0.5) * math.sqrt(2)) // 2
    center = math.floor(radius / math.sqrt(2)) + 2
    cx, cz = sx * center, sz * center
    floor_y = deck - (2 if sz > 0 else 0)
    for d in range(root, center + 1):
        y = floor_y - 2 * (center - d) - 1
        # The lower tooth is embedded in masonry. Wider, overlapping caps
        # translate the load one block outward on each axis every two courses.
        for dy in (0, 1):
            for u, v in ((0, 0), (-1, 0), (0, -1), (-1, -1)):
                x, z = sx * (d + u), sz * (d + v)
                c.set_block(x, y + dy, z, m.pick("trim", x, y + dy, z))
    disk, inside = _tower_section(2, True)
    drum_height = 6 if sz < 0 else 5
    for u, v in disk:
        x, z = cx + u, cz + v
        c.set_block(x, floor_y, z, m.pick("plinth_cap", x, floor_y, z))
        if (u, v) in inside:
            continue
        for dy in range(1, drum_height):
            slit = min(abs(u), abs(v)) == 0 and 2 <= dy < drum_height - 1
            if slit:
                state = _glazing("minecraft:gray_stained_glass_pane", east=v != 0,
                                 west=v != 0, north=u != 0, south=u != 0)
            else:
                state = m.pick("upper_wall", x, floor_y + dy, z)
            c.set_block(x, floor_y + dy, z, state)
    _needle_roof(c, m, cx, cz, floor_y + drum_height, 2, 7, pale=sx == sz)


def _needle_orbit(c: VoxelCanvas, radius: int, center_y: int, *, tilt_x: bool) -> None:
    """Violet glass and amethyst facets circle four luminous cardinal nodes."""
    disk, interior = _tower_section(radius, True)
    ring = disk - interior
    heights = {(x, z): center_y + round(2 * (x if tilt_x else -z) / radius) for x, z in ring}
    for (x, z), y in heights.items():
        neighbors = ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1))
        if any(heights.get(neighbor, y) < y for neighbor in neighbors):
            c.set_block(x, y - 1, z, "minecraft:purpur_slab[type=top]")
        if x == 0 or z == 0:
            c.set_block(x, y, z, "minecraft:sea_lantern")
            c.set_block(x, y + 1, z, "minecraft:amethyst_cluster[facing=up]")
        elif min(abs(x), abs(z)) % 3 == 1:
            c.set_block(x, y, z, "minecraft:purple_stained_glass")
        else:
            c.set_block(x, y, z, "minecraft:amethyst_block")


def build_needle_spire_cluster(radius: int = 5, shaft_height: int = 24, *,
                               style: Literal["gothic", "arcane", "elven"] = "gothic",
                               palette: PaletteSpec | None = None, seed: int = 0,
                               floating_decor: bool = False) -> VoxelCanvas:
    """South-entry needle tower with a spiral, two belfries and four corner turrets.

    At y=shaft_height, bridges land on both (+/-(radius+1), y, 0) deck edges.
    The second belfry floor is seven blocks higher. The central tip reaches
    y=shaft_height+3*radius+15. Radius must be >=5 and shaft_height >=12.
    Optional detached orbits require allow_floating_decor=True at validation.
    """
    _dimension("radius", radius, 5)
    _dimension("shaft_height", shaft_height, 12)
    if type(floating_decor) is not bool:
        raise ValueError("floating_decor must be a boolean")
    if style == "gothic":
        m = _carving_materials(style, palette if palette is not None else "monochrome_sanctuary", seed)
    elif style == "elven":
        m = _harbor_materials("elven", palette, seed)
    elif style == "arcane":
        m = _academy_materials("arcane", palette, seed)
    else:
        raise ValueError("style must be 'gothic', 'arcane' or 'elven'")
    m.roles.setdefault("spire_light", m.roles["upper_wall"])
    m.roles.setdefault("spire_dark", m.roles["roof"])
    c = VoxelCanvas()
    _academy_tower_base(c, m, radius, shaft_height)
    _needle_belfry(c, m, radius, shaft_height, 7, bridge_level=True)
    _needle_belfry(c, m, radius - 1, shaft_height + 7, 6, bridge_level=False)
    for sx in (-1, 1):
        for sz in (-1, 1):
            _needle_turretlet(c, m, radius, shaft_height, sx, sz)
    _academy_spiral(c, m, 0, shaft_height + 7)
    for index, y in enumerate(range(5, shaft_height - 2, 7)):
        x = (-1 if index % 2 else 1) * (radius - 2)
        c.set_block(x, y, 0, m.pick("masonry_slab", x, y, 0, type="top"))
        c.set_block(x, y - 1, 0, _suspended_light(m.pick("light", x, y - 1, 0)))
    eave = shaft_height + 13
    c.line((0, eave - 1, 1 - radius), (0, eave - 1, radius - 1),
           _with_beam_axis(m.pick("timber"), "z"))
    bell = ("minecraft:amethyst_cluster[facing=down]" if style == "elven" else
            "minecraft:bell[attachment=ceiling,facing=south,powered=false]")
    c.set_block(0, eave - 2, 0, bell)
    _needle_roof(c, m, 0, 0, eave, radius, 3 * radius, pale=False)
    if floating_decor:
        _needle_orbit(c, radius + 3, eave + radius + 1, tilt_x=True)
        _needle_orbit(c, radius + 1, eave + 2 * radius + 1, tilt_x=False)
    return c


def build_terraced_platform(
    width: int, depth: int, height: int, *, backfill_solid: bool = False,
    palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build two masonry terraces with a centered stair climbing from the south.

    The lower enclosure spans x=0..width-1, z=0..depth-1. Its promenade is at
    y=height//2. The stair foot projects two flat grade blocks beyond the lower
    flight, ending at z=depth+height//2+1, y=0. The upper deck is at y=height.
    Its south gate is at z=depth-3-(height-height//2); the other three edges
    are inset by min(3,max(1,min(width,depth)//12)). Coordinates denote floor
    blocks; paste a building one block above its floor pad. The closed shell
    includes its underside. Select backfill_solid to fill the cavity with stone.
    """
    _dimension("width", width, 9)
    _dimension("depth", depth, 9)
    _dimension("height", height, 3)
    if type(backfill_solid) is not bool:
        raise ValueError("backfill_solid must be a boolean")
    mid = height // 2
    inset = min(3, max(1, min(width, depth) // 12))
    upper_south = depth - 3 - (height - mid)
    if upper_south - inset < 3:
        raise ValueError("depth must leave at least four upper deck rows beyond the stairs")
    lane = min(7, max(3, width // 5))
    lane += (width - lane) % 2
    left = (width - lane) // 2
    right = left + lane - 1
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()

    levels = {(x, z): mid for x in range(width) for z in range(depth)}
    upper_rail = set()
    for x in range(inset, width - inset):
        for z in range(inset, upper_south + 1):
            levels[x, z] = height
            if (x in (inset, width - 1 - inset) or z == inset
                    or (z == upper_south and not left <= x <= right)):
                upper_rail.add((x, z))

    treads, cheeks = set(), set()
    for z in range(upper_south + 1, depth + mid + 2):
        if z < depth - 2:
            top = height + 1 + upper_south - z
        elif z < depth:
            continue  # Two full-width level rows open onto the lower promenade.
        else:
            top = max(0, depth + mid - z)
        for x in range(left - 1, right + 2):
            levels[x, z] = top
            if top:
                if left <= x <= right:
                    treads.add((x, z))
                else:
                    cheeks.add((x, z))

    hearting = materials.pick("foundation")
    for (x, z), top in levels.items():
        canvas.set_block(x, 0, z, materials.pick("foundation", x, 0, z))
        if top == 0:
            continue
        # Neighbor heights bound the exposed vertical face of each column.
        low = min(levels.get(p, -1) for p in ((x - 1, z), (x + 1, z),
                                              (x, z - 1), (x, z + 1)))
        face_start = max(1, min(top, low + 1))
        if (x, z) in treads:
            # Back the riser so successive half-block treads share a face.
            face_start = min(face_start, max(1, top - 1))
        if backfill_solid and face_start > 1:
            canvas.fill((x, 1, z), (x, face_start - 1, z), hearting)
        for y in range(face_start, top):
            role = "plinth_cap" if y == mid else "foundation"
            canvas.set_block(x, y, z, materials.pick(role, x, y, z))
        if (x, z) in treads:
            state = materials.pick("masonry_stair", x, top, z, facing="north", half="bottom",
                                   shape="straight")
        else:
            state = materials.pick("plinth_cap", x, top, z)
        canvas.set_block(x, top, z, state)
        if (x, z) in cheeks:
            canvas.set_block(x, top + 1, z, materials.pick("masonry_slab", x, top + 1, z,
                                                           type="bottom"))

    _terrace_parapet(canvas, materials, height + 1, upper_rail)
    lower_rail = {(x, depth - 1) for x in range(width) if not left <= x <= right}
    _terrace_parapet(canvas, materials, mid + 1, lower_rail)
    return canvas


def _greek_theatre_skene(c: VoxelCanvas, m: _Materials, radius: int, half: int) -> None:
    """Raise a shallow actors' stage with a pediment, low galleries and two dressing rooms."""
    front, rear = radius + 6, radius + 11
    gable = min(7, (half - 5) // 2)
    for x in range(-half, half + 1):
        for z in range(radius + 2, rear + 1):
            if z == radius + 2:
                # A broad, half-height first tread leads onto the actors' apron.
                c.set_block(x, 1, z, m.pick("masonry_slab", x, 1, z, type="bottom"))
            else:
                role = "trim" if z == radius + 3 else "plinth_cap"
                c.set_block(x, 1, z, m.pick(role, x, 1, z))

    for sign in (-1, 1):
        # The low gallery separates the raised centre roof from each tiled pavilion.
        end = half - 5
        bays = max(1, round((end - gable) / 4))
        for i in range(bays + 1):
            x = sign * round(gable + (end - gable) * i / bays)
            c.set_block(x, 2, front, m.pick("pigment_red"))
            c.fill((x, 3, front), (x, 5, front), m.pick("column"))
            c.set_block(x, 6, front, m.pick("capital"))
        for u in range(gable, end + 1):
            x = sign * u
            for z in range(front, rear + 1):
                c.set_block(x, 7, z, m.pick("masonry_slab", x, 7, z, type="bottom"))
            c.set_block(x, 6, rear, m.pick("trim"))
            if u in (gable, end):
                c.fill((x, 2, rear), (x, 5, rear), m.pick("column"))
        # Each end pavilion has a doorway to the acting floor and a rear exit.
        for u in range(end, half + 1):
            x = sign * u
            for z in range(front, rear + 1):
                if u in (end, half) or z in (front, rear):
                    for y in range(2, 8):
                        if z in (front, rear) and u in (end + 2, end + 3) and y < 5:
                            continue
                        role = "trim" if u in (end, half) else "wall"
                        c.set_block(x, y, z, m.pick(role, x, y, z))
            for z in range(front - 1, rear + 2):
                pitch = min(z - front + 1, rear + 1 - z)
                top = 8 + pitch // 2
                if u in (end, half):
                    c.fill((x, 7, z), (x, top - 1, z), m.pick("trim"))
                roof_role = "masonry_slab" if u in (end, half) else "roof_slab"
                role = "trim" if u in (end, half) else "roof"
                state = (m.pick(roof_role, x, top, z, type="bottom") if pitch % 2 == 0
                         else m.pick(role, x, top, z))
                c.set_block(x, top, z, state)

    columns = (-gable + 1, -2, 2, gable - 1)
    for x in columns:
        c.set_block(x, 2, front, m.pick("pigment_red"))
        c.fill((x, 3, front), (x, 6, front), m.pick("column"))
        c.set_block(x, 7, front, m.pick("capital"))
    for x in range(-gable, gable + 1):
        c.set_block(x, 8, front, m.pick("trim"))
        c.set_block(x, 9, front, m.pick("metope" if x in columns else "frieze"))
        for y in range(2, 10):
            if abs(x) <= 1 and y <= 5:
                continue
            painted_jamb = abs(x) == 2 and y <= 6
            lintel = abs(x) <= 1 and y == 6
            role = "pigment_red" if painted_jamb else "bronze" if lintel else "wall"
            c.set_block(x, y, rear, m.pick(role, x, y, rear))
        pitch = gable - abs(x)
        top = 10 + pitch // 2
        for z in range(front - 1, rear + 2):
            end_face = z in (front - 1, rear + 1)
            if end_face:
                c.set_block(x, 9, z, m.pick("masonry_slab", x, 9, z, type="top"))
                field_z = front if z < front else rear
                for y in range(10, top):
                    role = "relief" if y == 10 and abs(x) in (0, 2) else "tympanum"
                    c.set_block(x, y, field_z, m.pick(role, x, y, field_z))
            slab, solid = ("masonry_slab", "trim") if end_face else ("roof_slab", "roof")
            state = (m.pick(slab, x, top, z, type="bottom") if pitch % 2 == 0
                     else m.pick(solid, x, top, z))
            c.set_block(x, top, z, state)


def build_greek_amphitheatre(
    orchestra_radius: int = 8, rows: int = 8, *, palette: PaletteSpec = "marble_acropolis",
    seed: int = 0,
) -> VoxelCanvas:
    """Cut a semicircular theatron north of a circular orchestra centred at (0,0,0).

    The east and west parodoi enter at z=2, y=0. The skene faces north; its
    acting floor is at y=1, z=orchestra_radius+4. Each pair of radial blocks
    gains one block of elevation, with a two-block cross-aisle after rows//2.
    The rear walk is at y=rows, one block inside the outside retaining course.
    Bounds extend to ±(orchestra_radius+2*rows+6) in X, to its negative in Z,
    and to orchestra_radius+12 behind the stage. Heights denote floor blocks.
    """
    _dimension("orchestra_radius", orchestra_radius, 5)
    _dimension("rows", rows, 4)
    roles = load_palette("marble_acropolis")
    if palette != "marble_acropolis":
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    m = _Materials(roles, seed)
    c = VoxelCanvas()
    inner = orchestra_radius + 2
    outer = orchestra_radius + 2 * rows + 6
    cross = inner + 2 * (rows // 2)
    # Each ray has a constant *block* width; using an angular tolerance would
    # pinch the front entrances and consume entire seating wedges at the back.
    rays = [(math.sin(math.radians(a)), -math.cos(math.radians(a)))
            for a in (-60, -30, 0, 30, 60)]
    heart = m.pick("foundation")
    for z in range(-outer, orchestra_radius + 12):
        for x in range(-outer, outer + 1):
            d = math.floor(math.hypot(x, z) + 0.5)
            if z <= 0 and inner <= d <= outer:
                spoke = any(abs(x * dz - z * dx) <= 1.05 for dx, dz in rays)
                if cross <= d < cross + 2:
                    top, role = rows // 2, "floor"
                elif d >= outer - 2:
                    top, role = rows, "plinth_cap"
                else:
                    run = d - inner - (2 if d >= cross + 2 else 0)
                    row, rear = divmod(run, 2)
                    top = row + rear
                    role = ("masonry_slab" if spoke else "trim") if rear else "floor"
                if top:
                    if z == 0 or d >= outer - 1:
                        for y in range(top):
                            face = "plinth_cap" if y % 4 == 3 else "foundation"
                            c.set_block(x, y, z, m.pick(face, x, y, z))
                    else:
                        c.fill((x, 0, z), (x, top - 1, z), heart)
                state = (m.pick(role, x, top, z, type="bottom") if role == "masonry_slab"
                         else m.pick(role, x, top, z))
                c.set_block(x, top, z, state)
                if d == outer and not spoke:
                    c.set_block(x, rows + 1, z,
                                m.pick("masonry_slab", x, rows + 1, z, type="bottom"))
                continue
            orchestra = d < inner
            entrance = 1 <= z <= 4
            apron = z > 0 and abs(x) <= outer - 2 and z <= orchestra_radius + 11
            if orchestra or entrance or apron:
                role = "floor"
                if d == orchestra_radius:
                    role = "bronze"
                elif d == orchestra_radius - 1 or d == 2:
                    role = "trim"
                elif 2 < d < orchestra_radius and (x == 0 or z == 0) and d % 2 == 0:
                    role = "ochre"
                elif not orchestra and entrance and z in (1, 4):
                    role = "plinth_cap"
                c.set_block(x, 0, z, m.pick(role, x, 0, z))

    # Low enough to see the actors over the sacrifice table from the front row.
    c.set_block(0, 1, 0, m.pick("capital"))
    c.set_block(0, 2, 0, m.pick("masonry_slab", type="bottom"))
    _greek_theatre_skene(c, m, orchestra_radius, outer - 2)
    return c


def build_timber_wall(width: int, height: int, *, bay_width: int = 6,
                      windows: bool = True, palette: PaletteSpec = "medieval_half_timber",
                      seed: int = 0) -> VoxelCanvas:
    """Timber frame at z=0, plaster at -1, glass at -2. Floor line is y=0.

    Bay widths are measured between posts and distributed to fit the facade.
    The top/bottom rails and end posts meet adjoining modules at x=0,width-1.
    Windows have a boxed reveal, vertical shutters and a planted projecting sill.
    """
    _dimension("width", width, 5)
    _dimension("height", height, 5)
    _dimension("bay_width", bay_width, 4)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    bays = max(1, min((width - 1) // 4, round((width - 1) / bay_width)))
    posts = [round(i * (width - 1) / bays) for i in range(bays + 1)]
    post_columns = set(posts)
    for x in range(width):
        for y in range(height):
            canvas.set_block(x, y, -1, materials.pick("upper_wall", x, y, -1))
            if x in post_columns or y in (0, height - 1):
                axis = "y" if x in post_columns else "x"
                canvas.set_block(x, y, 0, materials.pick("timber", x, y, 0, axis=axis))

    for left, right in zip(posts, posts[1:]):
        center = (left + right) // 2
        if not windows:
            # Short angled knee braces meet the posts and carry the top plate.
            brace_run = min((right - left) // 2, height // 2)
            for step in range(1, brace_run):
                for x in (left + step, right - step):
                    y = height - 1 - brace_run + step
                    canvas.set_block(x, y, 0, materials.pick("timber", x, y, 0, axis="x"))
            continue
        pane_width = min(3, right - left - 3)
        start = center - (pane_width - 1) // 2
        end = start + pane_width - 1
        bottom, top = 2, min(height - 2, 2 + (height - 2) // 2)
        # The reveals join the glazing to the infill even at the narrowest span.
        for x in range(start - 1, end + 2):
            for y in range(bottom - 1, top + 2):
                inside = start <= x <= end and bottom <= y <= top
                if inside:
                    canvas.set_block(x, y, -1, "minecraft:air")
                    canvas.set_block(x, y, -2, materials.pick("window", x, y, -2))
                else:
                    axis = "y" if x < start or x > end else "x"
                    canvas.set_block(x, y, -2, materials.pick("timber", x, y, -2, axis=axis))
        for x in (start - 1, end + 1):
            for y in range(bottom, top + 1):
                canvas.set_block(x, y, 0, materials.pick("shutter", x, y, 0,
                                                         facing="south", open="true"))
        for x in range(start - 1, end + 2):
            canvas.set_block(x, bottom - 1, 0, materials.pick("sill", x, bottom - 1, 0,
                                                             type="top"))
        # Put the box outside the reveal so the pane remains legible above it.
        canvas.set_block(center, bottom - 1, 1, materials.pick("sill", center, bottom - 1, 1,
                                                              type="top"))
        canvas.set_block(center, bottom, 1, materials.pick("planter", center, bottom, 1))
    return canvas


def _greek_tholos_roof(canvas: VoxelCanvas, mat: _Materials, span: int, eave: int,
                      blue: bool) -> None:
    """Lay a hollow roof, backing the risers where the dome turns steeply."""
    rise = round(span * (0.70 if blue else 0.48))

    def half_courses(distance: float) -> int:
        t = min(1.0, distance / span)
        profile = math.sqrt(1.0 - t * t) if blue else 1.0 - t
        return round(2 * rise * profile)

    disk, _ = _tower_section(span, False)
    for x, z in disk:
        distance = math.hypot(x, z)
        course = half_courses(distance)
        top = eave + (course + 1) // 2
        outer_course = half_courses(distance + 1)
        bottom = eave + (outer_course + 1) // 2
        angle = math.atan2(z, x)
        # Eight meridians hold the dome. Conical pan tiles have narrower
        # overlapping cover tiles following twelve rays out of the crown.
        pitch = math.tau / (8 if blue else 12)
        rib_width = .73 if blue else .42
        ridge = distance * abs(math.sin((angle + pitch / 2) % pitch - pitch / 2)) < rib_width
        body = "dome_blue" if blue else "roof"
        for y in range(bottom, top):
            canvas.set_block(x, y, z, mat.pick(body, x, y, z))
        if blue:
            state = mat.pick("dome_rib" if ridge else body, x, top, z)
            if ridge and distance > 1:
                canvas.set_block(x, top + 1, z, mat.pick("dome_rib_slab", x, top + 1, z,
                                                         type="bottom"))
        elif course % 2:
            state = mat.pick("roof_slab", x, top, z, type="bottom")
        elif ridge and distance > 1:
            state = mat.pick("roof_stair", x, top, z, facing=_toward_tower_axis(x, z),
                             half="bottom", shape="straight")
        else:
            state = mat.pick(body, x, top, z)
        canvas.set_block(x, top, z, state)
    # Low bronze boss and four marble petals terminate both roof profiles.
    peak = eave + rise
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        canvas.set_block(dx, peak, dz, mat.pick("masonry_slab", dx, peak, dz, type="bottom"))
    canvas.set_block(0, peak, 0, mat.pick("capital", 0, peak, 0))
    canvas.set_block(0, peak + 1, 0, mat.pick("bronze", 0, peak + 1, 0))


def build_greek_tholos_rotunda(
    radius: int = 10, column_height: int = 7, *,
    roof_style: Literal["conical", "blue_dome"] = "conical",
    palette: PaletteSpec = "marble_acropolis", seed: int = 0,
) -> VoxelCanvas:
    """Build a circular peristyle around a round cella and its bronze brazier.

    Radius measures from the hearth to the column axes. The three-step base
    extends radius+4 in each cardinal direction. Align a garden path with any
    axis at grade y=0. The ambulatory and chamber share floor blocks at y=2.
    The eave starts at y=column_height+8. The bronze crown is one block above
    the peak, which rises 0.48 or 0.70 times (radius+2), rounded to a block.
    """
    _dimension("radius", radius, 8)
    _dimension("column_height", column_height, 5)
    if roof_style not in ("conical", "blue_dome"):
        raise ValueError("roof_style must be 'conical' or 'blue_dome'")
    roles = load_palette("marble_acropolis")
    if palette != "marble_acropolis":
        overrides = load_palette(palette) if isinstance(palette, str) else palette
        roles.update(overrides)
        if "dome" in overrides and "dome_blue" not in overrides:
            roles["dome_blue"] = overrides["dome"]
    mat = _Materials(roles, seed)
    canvas = VoxelCanvas()
    cella = radius - 4
    count = 4 * max(2, int(math.tau * radius / 20))
    pitch = math.tau / count
    architrave = column_height + 5

    for y in range(3):
        step_radius = radius + 4 - y
        disk, _ = _tower_section(step_radius, False)
        for x, z in disk:
            d = math.hypot(x, z)
            if min(abs(x), abs(z)) <= 1 and max(abs(x), abs(z)) == step_radius:
                state = mat.pick("masonry_stair", x, y, z, facing=_toward_tower_axis(x, z),
                                 half="bottom", shape="straight")
            else:
                role = ("foundation", "plinth_cap", "floor")[y]
                if y == 2 and d > step_radius - .65:
                    role = "trim"
                elif y == 2 and (abs(d - 2.25) < .42 or abs(d - (cella + 2)) < .37):
                    role = "mosaic"
                state = mat.pick(role, x, y, z)
            canvas.set_block(x, y, z, state)

    # Half a bay of rotation centres each axial route between two shafts.
    shoulders = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for i in range(count):
        angle = (i + .5) * pitch
        x, z = round(radius * math.cos(angle)), round(radius * math.sin(angle))
        canvas.set_block(x, 3, z, mat.pick("plinth_cap", x, 3, z))
        for y in range(4, architrave - 1):
            canvas.set_block(x, y, z, _with_beam_axis(mat.pick("column", x, y, z), "y"))
        canvas.set_block(x, architrave - 1, z, mat.pick("capital", x, architrave - 1, z))
        for dx, dz in shoulders:
            a, b = x + dx, z + dz
            canvas.set_block(a, 3, b, mat.pick("masonry_slab", a, 3, b, type="bottom"))
            canvas.set_block(a, architrave - 1, b, mat.pick(
                "masonry_stair", a, architrave - 1, b, facing=_toward_tower_axis(dx, dz),
                half="top", shape="straight"))

    wall_disk, wall_interior = _tower_section(cella, False)
    lintel = max(6, architrave - 3)
    for x, z in wall_disk - wall_interior:
        axial = min(abs(x), abs(z)) <= 1
        for y in range(3, architrave + 3):
            if axial and y < lintel:
                continue
            role = "wall"
            if y == 3 or y == lintel:
                role = "trim"
            if y == architrave:
                role = "pigment_red"
            if y == lintel and axial and (x == 0 or z == 0):
                role = "relief"
            canvas.set_block(x, y, z, mat.pick(role, x, y, z))

    roof_disk, _ = _tower_section(radius + 2, False)
    for x, z in roof_disk:
        d = math.hypot(x, z)
        angle = math.atan2(z, x)
        to_column = abs((angle % pitch) - pitch / 2) * radius
        if radius - 1.1 <= d <= radius + 1.15:
            canvas.set_block(x, architrave, z, mat.pick("trim", x, architrave, z))
            frieze = "pigment_blue" if to_column <= .62 else "metope"
            canvas.set_block(x, architrave + 1, z, mat.pick(frieze, x, architrave + 1, z))
        if d >= cella - .65:
            ceiling = "timber" if d < radius - 1.1 and to_column <= .6 else "trim"
            canvas.set_block(x, architrave + 2, z, mat.pick(ceiling, x, architrave + 2, z))

    # The edge of the altar is a half-course below the brazier. Its four
    # access aisles stay open from the garden to within reach of the fire.
    canvas.set_block(0, 3, 0, mat.pick("bronze", 0, 3, 0))
    for x, z in shoulders:
        canvas.set_block(x, 3, z, mat.pick("masonry_slab", x, 3, z, type="bottom"))
    canvas.set_block(0, 4, 0, "campfire[facing=south,lit=true,signal_fire=false,waterlogged=false]")
    _greek_tholos_roof(canvas, mat, radius + 2, architrave + 3, roof_style == "blue_dome")
    return canvas


def build_pointed_arch(
    width: int = 9, height: int = 11, depth: int = 2, *,
    palette: PaletteSpec = "default_gothic", seed: int = 0, glazed: bool = False,
) -> VoxelCanvas:
    """Build a two-centred arch in XY with an optional recessed lancet.

    Width is the odd outside span including both jambs. The foot is at y=0,
    the crown at height-1 and the moulding faces +Z. Glazing occupies z=0.
    """
    _dimension("width", width, 5)
    _dimension("height", height, 5)
    _dimension("depth", depth, 1)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the arch crown")
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    radius = width // 2
    band = max(1, width // 9)
    spring = max(2, min(height - 3, round((height - 1) * 0.42)))
    rise = height - 1 - spring

    # Half of the intersection of two radius-2 circles centred a unit
    # either side of the centreline. Scale its rise to the available head.
    offsets = []
    for y in range(height):
        t = max(0, y - spring) / rise
        half_span = math.floor(radius * (math.sqrt(4 - 3 * t * t) - 1) + 0.15)
        offsets.append(max(1, half_span) if y < height - 1 else 0)

    for y, outer in enumerate(offsets):
        next_outer = offsets[min(y + 1, height - 1)]
        # Each shoulder overlaps the course above, including for shallow bays.
        inner = max(0, next_outer - band + 1)
        for x in range(-outer, outer + 1):
            if abs(x) < inner:
                if glazed:
                    role = "window_accent" if abs(x) == inner - 1 and inner > 1 else "window"
                    canvas.set_block(x, y, 0, materials.pick(role, x, y, 0))
                continue
            for z in range(depth):
                if y == 0:
                    state = materials.pick("foundation", x, y, z)
                elif z == depth - 1 or y == spring:
                    # At a change of slope the soffit steps up toward the
                    # opening. The deep half of an inverted stair faces out.
                    if y > spring and outer > next_outer and abs(x) == inner and x:
                        state = materials.pick("masonry_stair", x, y, z,
                                               facing="east" if x > 0 else "west", half="top")
                    else:
                        state = materials.pick("trim", x, y, z)
                else:
                    state = materials.gradient("wall", "upper_wall", x, y, z, 0, height - 1)
                canvas.set_block(x, y, z, state)
    return canvas


def _archway_course(style: str, rise_fraction: float) -> float:
    """Horizontal advance from the spring to the crown, in units of half-span."""
    if style == "castle":
        return 1 - math.sqrt(1 - rise_fraction ** 2)
    if style == "elven":
        # The S-curve turns in at the haunch and back up at the pointed tip.
        return rise_fraction - 0.14 * math.sin(math.tau * rise_fraction)
    # Two intersecting circular arcs give the lancet a pitched crown.
    return 2 - math.sqrt(4 - 3 * rise_fraction ** 2)


def build_carved_archway(
    width: int = 5, height: int = 7, depth: int = 3, *,
    style: Literal["gothic", "castle", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a walk-through portal with its outermost order facing south.

    The feet stand at y=0 on the two sides of x=0..width-1. Successive
    orders recede from z=depth-1 toward z=0; extra depth extends the throat.
    Both middle lanes remain clear at grade for even widths.
    """
    _dimension("width", width, 5)
    _dimension("height", height, 5)
    _dimension("depth", depth, 2)
    if style not in ("gothic", "castle", "elven"):
        raise ValueError("style must be 'gothic', 'castle' or 'elven'")
    materials = _carving_materials(style, palette, seed)
    canvas = VoxelCanvas()
    middle = (width - 1) // 2
    shafts = []

    for z in range(depth):
        order = min(2, depth - 1 - z)
        jamb = min(order, middle - 1)
        span = middle - jamb
        outer_crown = height - 2 if style == "castle" and height >= 6 else height - 1
        crown = max(4, outer_crown - order)
        spring = max(2, round(crown * (0.62 if style == "castle" else 0.35)))
        offsets = []
        for y in range(crown):
            t = max(0, y - spring) / (crown - spring)
            offsets.append(jamb + min(span - 1, round(span * _archway_course(style, t))))
        offsets.append(middle)

        for y, outer in enumerate(offsets):
            # Meet the next course on a face even when a shallow arch takes
            # several horizontal steps in a single course.
            inner = offsets[min(y + 1, crown)]
            outer_face = 0 if y <= spring or style == "castle" else outer
            for edge in range(outer_face, inner + 1):
                for x in {edge, width - 1 - edge}:
                    if edge == middle and y == crown:
                        role = "accent"
                    elif y == 0:
                        role = "foundation"
                    elif inner > outer and edge == min(inner, middle - 1):
                        facing = "west" if x < middle else "east"
                        state = materials.pick("masonry_stair", x, y, z, facing=facing,
                                               half="top", shape="straight")
                        canvas.set_block(x, y, z, state)
                        continue
                    elif y == spring:
                        role = "plinth_cap"
                    elif y < spring and edge == jamb and style == "gothic":
                        role = "masonry_wall"
                        shafts.append((x, y, z))
                    elif y < spring and edge == jamb and style == "elven":
                        role = "trim"
                    elif edge < outer or (style == "castle" and y < spring):
                        role = "wall"
                    else:
                        role = "trim"
                    canvas.set_block(x, y, z, materials.pick(role, x, y, z))

        if style == "castle" and crown < height - 1 and order == 0:
            # Coping and paired merlons on the outer archivolt only.
            for x in range(width):
                edge = min(x, width - 1 - x)
                if edge < middle and edge % 3 == 0:
                    canvas.set_block(x, crown + 1, z, materials.pick("plinth_cap", x, crown + 1, z))
                elif edge < middle:
                    canvas.set_block(x, crown, z, materials.pick("masonry_slab", x, crown, z,
                                                                type="bottom"))
        if style == "elven" and order == 0:
            # A leaf rests on each impost where the ogee first leaves the pier.
            leaf_y = next(y for y, offset in enumerate(offsets) if offset > jamb)
            for x in (jamb, width - 1 - jamb):
                leaf = materials.pick("planter", x, leaf_y, z)
                canvas.set_block(x, leaf_y, z, _persistent_leaves(leaf))

        if z == 0:
            # The full crown stone one row above the light carries the fitting.
            for x in {middle, width - 1 - middle}:
                light_y = crown - 2
                state = materials.pick("light", x, light_y, z)
                canvas.set_block(x, light_y, z, _suspended_light(state))

    # Seat the slim wall posts against their returns and the next pier order.
    for x, y, z in shafts:
        state = canvas.get_block(x, y, z)
        if parse_blockstate(state)[0].endswith("_wall"):
            arms = {direction: "low" if neighbor in canvas.blocks else "none"
                    for direction, neighbor in (("north", (x, y, z - 1)), ("south", (x, y, z + 1)),
                                                ("east", (x + 1, y, z)), ("west", (x - 1, y, z)))}
            canvas.set_block(x, y, z, with_properties(state, up="true", **arms))
    return canvas


def build_flying_buttress(
    reach: int = 7, height: int = 10, width: int = 3, *,
    palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build a flyer in YZ from its wall seat at z=0 to its pier at z=reach.

    Height includes the wall coping. The odd width specifies the full pier
    and wall-seat thickness in X. Only the outboard pier bears on y=0.
    """
    _dimension("reach", reach, 4)
    _dimension("height", height, 6)
    _dimension("width", width, 1)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the flying rib")
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    half_pier = width // 2
    half_rib = max(0, half_pier - max(1, width // 4))
    pier_depth = min(1 + half_pier, max(1, reach // 3))
    spring_z = reach - pier_depth + 1
    spring_y = max(2, height // 3)
    thickness = max(2, height // 8)
    shoulder = height - thickness
    prior_soffit = shoulder

    for z in range(spring_z + 1):
        t = z / spring_z
        soffit = spring_y + round((shoulder - spring_y) * math.sqrt(1 - t * t))
        # Adjacent voussoirs share a full face even at a steep final step.
        coping = min(height - 1, max(soffit + thickness - 1, prior_soffit))
        half_width = half_pier if z == 0 else half_rib
        bottom = soffit - 1 if z == 0 else soffit
        for x in range(-half_width, half_width + 1):
            for y in range(bottom, coping + 1):
                if y == coping and z > 0 and soffit < prior_soffit:
                    state = materials.pick("masonry_stair", x, y, z, facing="north", half="bottom")
                elif y == coping or y == bottom:
                    state = materials.pick("trim", x, y, z)
                else:
                    state = materials.pick("wall", x, y, z)
                canvas.set_block(x, y, z, state)
        prior_soffit = soffit

    pier_top = spring_y + thickness - 1
    for z in range(spring_z, reach + 1):
        for x in range(-half_pier, half_pier + 1):
            for y in range(pier_top + 1):
                if y == pier_top:
                    state = materials.pick("trim", x, y, z)
                else:
                    state = materials.gradient("foundation", "wall", x, y, z, 0, pier_top)
                canvas.set_block(x, y, z, state)

    # The pinnacle loads the outer pier and remains below the wall seat.
    pinnacle_top = min(height - 2, pier_top + max(1, height // 5))
    for y in range(pier_top + 1, pinnacle_top + 1):
        half_width = half_rib * (pinnacle_top - y) // (pinnacle_top - pier_top)
        for x in range(-half_width, half_width + 1):
            role = "masonry_wall" if y == pinnacle_top else "trim"
            canvas.set_block(x, y, reach, materials.pick(role, x, y, reach))
    return canvas


def _window_heads(style: str, width: int, height: int) -> list[int]:
    """Height of the hood in each column, reflected about a one- or two-cell crown."""
    half = (width - 1) // 2
    crown = height - 1
    spring = min(crown - 2, 2 + (height - 2) // 2)
    if style == "elven_ogee":
        spring = max(3, spring - 1)
    heads = []
    for x in range(width):
        inset = min(x, width - 1 - x)
        t = inset / half
        if style == "medieval_shuttered":
            heads.append(crown - int(inset < 2))
            continue
        if style == "gothic_lancet":
            # Arc struck from the opposite jamb of an equilateral lancet.
            curve = math.sqrt(t * (4 - t) / 3)
        else:
            # The outer and inner curves change concavity at the haunch.
            curve = (t + 3 * ((2 * t - 1) ** 3 + 1) / 2) / 4
        heads.append(spring + math.floor((crown - spring) * curve + 1e-9))
    return heads


def _lancet_tracery(canvas: VoxelCanvas, materials: _Materials, heads: list[int]) -> None:
    """Seat each shaft or branch against the underside of its own hood course."""
    width = len(heads)
    left, right = (width - 1) // 2, width // 2
    fork = heads[0] - 1
    reach = min((width - 3) // 4, heads[left] - 1 - fork)
    # The lowest course in each stepped reveal is level with the next
    # column outward. Its inverted stair has a bearing face under the tread.
    seat = heads[left - reach - 1] - 1
    shaft_top = fork if reach else seat
    bars = {(x, y) for x in range(left, right + 1) for y in range(2, shaft_top + 1)}
    previous = fork
    for step in range(1, reach + 1):
        level = fork + (seat - fork) * step // reach
        for x in (left - step, right + step):
            bars.update((x, y) for y in range(previous, level + 1))
        previous = level
    for x, y in sorted(bars):
        canvas.set_block(x, y, 1, materials.pick(
            "masonry_wall", x, y, 1, up="true", north="none", south="none",
            west="low" if (x - 1, y) in bars else "none",
            east="low" if (x + 1, y) in bars else "none"))


def build_ornate_window(
    style: Literal["gothic_lancet", "medieval_shuttered", "elven_ogee"] = "gothic_lancet", *,
    width: int = 5, height: int = 7, palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a south-facing window complete with projecting sill and two bearing corbels.

    Cut the host wall for the shaped glazing at z=0. The reveal and mullions
    occupy z=1, with the outer moulding at z=2. Bounds are (0,0,0) through
    (width-1,height-1,2), including both corbels at y=0 and the sill at y=1.
    Minimum width and height are 5 and 6. Even spans have a paired crown.
    """
    if style not in ("gothic_lancet", "medieval_shuttered", "elven_ogee"):
        raise ValueError(f"Unknown ornate window style {style!r}")
    _dimension("width", width, 5)
    _dimension("height", height, 6)
    materials = _carving_materials(style, palette, seed)
    canvas = VoxelCanvas()
    heads = _window_heads(style, width, height)
    timber = style == "medieval_shuttered"
    elven = style == "elven_ogee"
    bearings = {1, width - 2}

    def place(x: int, y: int, z: int, role: str, **props: str) -> None:
        canvas.set_block(x, y, z, materials.pick(role, x, y, z, **props))

    def frame(x: int, y: int, z: int, axis: str) -> None:
        if timber or (elven and axis == "y"):
            state = _with_beam_axis(materials.pick("timber", x, y, z), axis)
        else:
            state = materials.pick("trim", x, y, z)
        canvas.set_block(x, y, z, state)

    for x, head in enumerate(heads):
        inset = min(x, width - 1 - x)
        outward = "west" if x < width / 2 else "east"
        inward = "east" if outward == "west" else "west"
        if x in bearings:
            frame(x, 0, 1, "z")
            place(x, 0, 2, "wood_stair" if timber else "masonry_stair",
                  facing="north", half="top", shape="straight")
            frame(x, 1, 2, "x")
        else:
            place(x, 1, 2, "sill", type="top")
        for z in (0, 1):
            frame(x, 1, z, "x")

        for y in range(2, head):
            if inset == 0:
                for z in (0, 1):
                    frame(x, y, z, "y")
                if timber:
                    place(x, y, 2, "shutter", facing="south", open="true", half="bottom")
                else:
                    place(x, y, 2, "masonry_wall", north="tall", south="none",
                          east="none", west="none", up="true")
            else:
                role = "window_accent" if y == head - 1 else "window"
                pane = _glazing(materials.pick(role, x, y, 0), west=heads[x - 1] >= y,
                                east=heads[x + 1] >= y, north=False, south=False)
                canvas.set_block(x, y, 0, pane)
        frame(x, head, 0, "x")

        if timber:
            frame(x, height - 1, 1, "x")
            if head < height - 1:
                place(x, head, 1, "wood_stair", facing=outward, half="top", shape="straight")
            place(x, head, 2, "sill", type="bottom")
            if inset:
                place(x, max(3, height - 3), 1, "fence_gate", facing="south",
                      in_wall="false", open="false", powered="false")
            continue

        # Join the stepped arch at the reveal. Inverted stairs leave the
        # glazing visible through the lower half of each sloping joint.
        outside = x - 1 if outward == "west" else x + 1
        haunch = heads[outside] if inset else head
        for y in range(haunch, head):
            if y == haunch and 2 * x == width - 1:
                if style == "gothic_lancet" and width < 7:
                    # The rear half of the stair bears directly on the narrow
                    # central mullion while leaving a recess toward the street.
                    place(x, y, 1, "masonry_stair", facing="north", half="top", shape="straight")
                else:
                    place(x, y, 1, "masonry_slab", type="top")
            elif y == haunch:
                place(x, y, 1, "masonry_stair", facing=outward, half="top", shape="straight")
            elif elven and head == height - 1:
                place(x, y, 1, "masonry_wall", north="none", south="none",
                      east="none", west="none", up="true")
            else:
                frame(x, y, 1, "x")
        frame(x, head, 1, "x")
        if head == height - 1:
            place(x, head, 2, "eave_slab" if elven else "masonry_slab", type="bottom")
        elif elven and 2 * inset < (width - 1) // 2:
            place(x, head, 2, "eave_stair", facing=outward, half="top", shape="straight")
        else:
            place(x, head, 2, "eave_stair" if elven else "masonry_stair",
                  facing=inward, half="bottom", shape="straight")
        if elven and not inset:
            leaf = materials.pick("foliage", x, head + 1, 1)
            canvas.set_block(x, head + 1, 1, _persistent_leaves(leaf))

    if style == "gothic_lancet":
        _lancet_tracery(canvas, materials, heads)
    return canvas


def build_rose_window(
    radius: int = 5, depth: int = 2, *, palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build a glazed rose centred at (0, 0, 0), with its stonework facing +Z.

    The outside diameter is 2*radius+1. Glass lies on the back plane.
    Wider roses acquire eight lights and a scalloped band inside the rim.
    """
    _dimension("radius", radius, 3)
    _dimension("depth", depth, 1)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    lights = 4 if radius < 7 else 8
    sector = math.tau / lights
    rim_width = max(1.4, radius * 0.12)
    ring_edge = radius + 0.4 - rim_width
    hub = max(1.0, radius * 0.24)
    rib_half_width = max(0.51, radius * 0.045)

    for y in range(-radius, radius + 1):
        for x in range(-radius, radius + 1):
            distance = math.hypot(x, y)
            if distance > radius + 0.4:
                continue
            # One quadrant controls geometry, colours and material variation
            # for all four reflections, including custom weighted palettes.
            sample_x, sample_y = abs(x), abs(y)
            angle = math.atan2(sample_y, sample_x)
            within = angle % sector
            distance_to_rib = distance * math.sin(min(within, sector - within))
            rim = distance >= ring_edge
            eye_ring = radius >= 5 and abs(distance - hub) <= max(0.72, rib_half_width)
            diagonal_step = lights == 8 and abs(abs(x) - abs(y)) <= 1
            radial_rib = distance >= hub and (distance_to_rib <= rib_half_width or diagonal_step)
            # Join each pair of ribs with a pointed petal head. At small
            # diameters the lights need these cells for their coloured glass.
            peak = 1 - abs(2 * within / sector - 1)
            head_radius = radius * (0.55 + 0.24 * peak)
            petal_head = radius >= 10 and abs(distance - head_radius) <= max(1.0, rib_half_width)
            if rim or eye_ring or radial_rib or petal_head:
                for z in range(depth):
                    role = "wall" if rim and z < depth - 1 else "trim"
                    canvas.set_block(x, y, z, materials.pick(role, sample_x, sample_y, z))
            else:
                # A contrasting central oculus and petal tips stay legible
                # even where a small window has room for only four lights.
                accent = distance < hub or distance >= radius * 0.66
                role = "window_accent" if accent else "window"
                canvas.set_block(x, y, 0, materials.pick(role, sample_x, sample_y, 0))
    return canvas


def _roof_course(profile: str, distance: float, rise: int) -> int:
    """Height at a normalized distance from eave (0) to ridge (1)."""
    if profile == "curved":
        distance = 0.25 * distance + 0.75 * distance ** 2
    elif profile == "steep_gothic":
        # A shallow sprocket at the foot meets the steep principal rafter.
        distance = max(0.5 * distance, (7 * distance - 1) / 6)
    elif profile == "wizard_spire":
        distance = distance ** 1.65
    return math.floor(distance * rise + 0.5)


def build_pitched_roof(
    width: int, depth: int, rise: int | None = None, *,
    style: Literal["a_frame", "curved", "steep_gothic", "hipped", "wizard_spire"] = "a_frame",
    palette: PaletteSpec = "medieval_half_timber", seed: int = 0,
) -> VoxelCanvas:
    """Roof a width-by-depth wall footprint at x=z=0, with one block of overhang.

    Gables span X with the ridge along Z. Eaves sit at y=0 above inverted fascia at y=-1.
    The ridge or spire reaches y=rise and its crest or finial reaches rise+1.
    Hipped roofs rise at equal pitch on all sides to a ridge along the long axis.
    Wizard spires taper to the plan center.
    """
    if style not in ("a_frame", "curved", "steep_gothic", "hipped", "wizard_spire"):
        raise ValueError(f"Unknown roof style {style!r}")
    _dimension("width", width, 3)
    four_sided = style in ("hipped", "wizard_spire")
    _dimension("depth", depth, 3 if four_sided else 1)
    x_run, z_run = (width + 1) // 2, (depth + 1) // 2
    if rise is None:
        rise = {
            "a_frame": x_run, "curved": math.ceil(1.25 * x_run),
            "steep_gothic": math.ceil(1.6 * x_run),
            "hipped": max(1, min(x_run, z_run) // 2), "wizard_spire": 2 * min(x_run, z_run),
        }[style]
    _dimension("rise", rise, 1)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    if style == "hipped":
        x_run = z_run = min(x_run, z_run)
    xs, zs = range(-1, width + 1), range(-1, depth + 1)
    x_slope = {x: min(x + 1, width - x) / x_run for x in xs}
    z_inset = {z: min(z + 1, depth - z) for z in zs}
    z_slope = {z: inset / z_run if four_sided else 1.0 for z, inset in z_inset.items()}
    heights = {}
    for x in xs:
        for z in zs:
            t = min(x_slope[x], z_slope[z])
            heights[x, z] = _roof_course(style, t, rise)

    for (x, z), y in heights.items():
        end = z in (-1, depth)
        eave = x in (-1, width) or (four_sided and end)
        ridge = min(x_slope[x], z_slope[z]) == 1.0
        along_z = z_slope[z] < x_slope[x]
        if along_z:
            facing = "south" if z < (depth - 1) / 2 else "north"
        else:
            facing = "east" if x < (width - 1) / 2 else "west"

        # Keep adjacent courses face-connected, also for pitches above 45 degrees.
        bottom = min(heights.get((x + dx, z + dz), y)
                     for dx, dz in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
        for under_y in range(bottom, y):
            canvas.set_block(x, under_y, z, materials.pick("roof", x, under_y, z))
        # The high quarter of a hip corner points inward on both axes.
        stair_shape = {"shape": "straight"} if style == "hipped" else {}
        if style == "hipped" and x_slope[x] == z_slope[z] and not ridge:
            same_end = (x < (width - 1) / 2) == (z < (depth - 1) / 2)
            stair_shape["shape"] = "outer_right" if same_end else "outer_left"
        if eave or (end and not four_sided and not ridge):
            trim_y = -1 if eave else min(bottom, y - 1)
            canvas.set_block(x, trim_y, z, materials.pick(
                "roof_stair", x, trim_y, z, facing=facing, half="top", **stair_shape))
        if ridge:
            canvas.set_block(x, y, z, materials.pick("roof", x, y, z))
            role = "roof_slab"
            if style == "wizard_spire":
                role = "finial"
            elif style != "hipped" and z_inset[z] % 4 == 0:
                role = "ridge"
            canvas.set_block(x, y + 1, z, materials.pick(role, x, y + 1, z))
        elif style == "hipped" and not eave and bottom == y:
            # The high edge of the preceding stair continues as a flat course.
            canvas.set_block(x, y, z, materials.pick("roof_slab", x, y, z, type="top"))
        else:
            canvas.set_block(x, y, z, materials.pick(
                "roof_stair", x, y, z, facing=facing, half="bottom", **stair_shape))
    return canvas


def build_turf_roof(
    width: int, depth: int, rise: int | None = None, *,
    hip: Literal["none", "north", "south", "both"] = "none",
    turf: str = "minecraft:grass_block", timber: str = "minecraft:spruce_log",
    plants: tuple[str | None, ...] | list[str | None] = (
        None, None, None, "minecraft:short_grass", "minecraft:short_grass", "minecraft:tall_grass[half=lower]",
    ),
    seed: int = 0,
) -> VoxelCanvas:
    """Fit a planted roof to the wall footprint. The eaves rest at y=0.

    The ridge runs along Z. The timber verge extends one block on every side.
    Hip either end to turn the turf down over it. Each turf cell draws one
    planting choice. None leaves a gap and a lower half gets its matching top.
    """
    _dimension("width", width, 3)
    _dimension("depth", depth, 3)
    if rise is None:
        rise = max(1, (width - 1) // 4)
    _dimension("rise", rise, 1)
    if hip not in ("none", "north", "south", "both"):
        raise ValueError("hip must be none, north, south or both")
    if not isinstance(plants, (list, tuple)):
        raise ValueError("plants must be a sequence of blockstates and optional None gaps")
    plantings = []
    for plant in plants:
        if plant is None:
            plantings.append(())
            continue
        _, props = parse_blockstate(plant)
        if props.get("half") == "upper":
            raise ValueError("supply the lower half of a two-block plant")
        if props.get("half") == "lower":
            plantings.append((plant, with_properties(plant, half="upper")))
        else:
            plantings.append((plant,))

    canvas = VoxelCanvas()
    rng = random.Random(seed)
    run_x = (width - 1) // 2
    run_z = min(run_x, (depth - 1) // 2 if hip == "both" else depth - 1)
    heights = {}
    for x in range(-1, width + 1):
        for z in range(-1, depth + 1):
            inset = max(0, min(x, width - 1 - x))
            y = round(rise * inset / run_x)
            if hip in ("north", "both"):
                y = min(y, round(rise * max(z, 0) / run_z))
            if hip in ("south", "both"):
                y = min(y, round(rise * max(depth - 1 - z, 0) / run_z))
            heights[x, z] = y

    for (x, z), y in heights.items():
        end = z in (-1, depth)
        rafter = with_properties(timber, axis="x" if end else "z")
        # Join adjacent terraces by a face, leaving the loft open below them.
        bottom = min(heights.get((x + dx, z + dz), y) for dx, dz in
                     ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
        for level in range(bottom, y):
            canvas.set_block(x, level, z, rafter)
        if end or x in (-1, width):
            canvas.set_block(x, y, z, rafter)
            continue
        canvas.set_block(x, y, z, turf)
        if plantings:
            for offset, state in enumerate(rng.choice(plantings), 1):
                canvas.set_block(x, y + offset, z, state)
    return canvas


def _greek_stoa_order(c: VoxelCanvas, m: _Materials, x: int, z: int,
                      capital_y: int, outer: bool) -> None:
    """A broad outer Doric bearing and a slender inner shaft with paired scrolls."""
    last = int(outer)
    for dx in range(last + 1):
        for dz in range(last + 1):
            shaft = m.pick("column", x + dx, 3, z + dz)
            c.fill((x + dx, 3, z + dz), (x + dx, capital_y - 3, z + dz), shaft)
    c.fill((x, capital_y - 2, z), (x + last, capital_y - 2, z + last),
           m.pick("pigment_red", x, capital_y - 2, z))
    c.fill((x, capital_y - 1, z), (x + last, capital_y - 1, z + last),
           m.pick("capital", x, capital_y - 1, z))
    if outer:
        # The echinus flares into a thin square abacus on all four sides.
        for side, facing in ((-1, "east"), (2, "west")):
            c.fill((x + side, capital_y - 1, z), (x + side, capital_y - 1, z + 1),
                   m.pick("masonry_stair", x + side, capital_y - 1, z, facing=facing, half="top"))
        for side, facing in ((-1, "south"), (2, "north")):
            c.fill((x, capital_y - 1, z + side), (x + 1, capital_y - 1, z + side),
                   m.pick("masonry_stair", x, capital_y - 1, z + side, facing=facing, half="top"))
    else:
        c.fill((x - 1, 3, z), (x + 1, 3, z), m.pick("masonry_slab", x, 3, z, type="bottom"))
        c.set_block(x, 3, z, m.pick("trim", x, 3, z))
        for side, facing in ((-1, "east"), (1, "west")):
            c.set_block(x + side, capital_y - 1, z, m.pick(
                "masonry_stair", x + side, capital_y - 1, z, facing=facing, half="top"))
    radius = int(outer)
    c.fill((x - 1, capital_y, z - radius), (x + last + 1, capital_y, z + last + radius),
           m.pick("masonry_slab", x, capital_y, z, type="top"))
    c.fill((x, capital_y, z), (x + last, capital_y, z + last),
           m.pick("trim", x, capital_y, z))


def _greek_stoa_chamber(c: VoxelCanvas, m: _Materials, left: int, right: int,
                        front: int, top: int, index: int) -> None:
    """Give each bay a propped lintel, a two-wide passage and fittings at its sides."""
    door = (left + right) // 2
    for x in range(left, right + 1):
        c.fill((x, 3, 1), (x, top, 1), m.pick("wall", x, 5, 1))
        c.set_block(x, 3, 1, m.pick("plinth_cap", x, 3, 1))
        if x in (door, door + 1):
            c.set_block(x, 7, 1, "minecraft:iron_bars[east=true,west=true]")
            c.fill((x, 6, front), (x, top, front), m.pick("wall", x, 6, front))
        else:
            jamb = x in (door - 1, door + 2)
            c.fill((x, 3, front), (x, top, front), m.pick("column" if jamb else "wall", x, 4, front))
        if door - 1 <= x <= door + 2:
            c.set_block(x, 6, front, _with_beam_axis(m.pick("timber", x, 6, front), "x"))
        c.set_block(x, top - 1, front, m.pick("ochre", x, top - 1, front))
    for x in (left, right):
        c.fill((x, 3, 1), (x, top, front), m.pick("wall", x, 3, 2))

    # Stood against the partitions, each group leaves both door lanes clear.
    near, far = left + 1, right - 1
    use = index % 3
    if use == 0:  # Records office, archive shelves and a reading bench.
        c.fill((near, 3, 2), (near, 4, 3), "minecraft:bookshelf")
        c.set_block(far, 3, 3, "minecraft:lectern[facing=west,has_book=false]")
        c.set_block(near, 3, front - 1, "minecraft:oak_stairs[facing=west]")
    elif use == 1:  # Weigh house, bonded stock and scales on the counter.
        c.set_block(near, 3, 2, "minecraft:barrel[facing=east,open=false]")
        c.fill((far, 3, 2), (far, 3, 3), "minecraft:stripped_oak_log[axis=z]")
        c.set_block(far, 4, 3, "minecraft:light_weighted_pressure_plate[power=0]")
        c.set_block(near, 3, 3, "minecraft:smithing_table")
    else:  # Pottery and oil stall, with stock on both sides of the doorway.
        c.fill((near, 3, 2), (near, 3, 3), "minecraft:barrel[facing=east]")
        c.set_block(near, 4, 2, "minecraft:flower_pot")
        c.set_block(far, 3, 2, "minecraft:water_cauldron[level=3]")
        c.set_block(far, 3, 3, "minecraft:composter[level=2]")
    c.set_block(door, 5, 2, "minecraft:wall_torch[facing=south]")


def _greek_stoa_roof(c: VoxelCanvas, m: _Materials, length: int, front: int,
                     eave: int, stations: list[int]) -> None:
    """Lay a low two-sided tile roof above its gable infill and timber trusses."""
    for z in range(front + 1):
        run = min(z, front - z)
        height = eave + run // 3
        ridge = run == front // 2
        facing = "south" if z < front / 2 else "north"
        for x in range(length):
            if ridge or run % 3 == 2:
                tile = m.pick("roof", x, height, z)
            elif run % 3 == 0:
                tile = m.pick("roof_slab", x, height, z, type="bottom")
            else:
                tile = m.pick("roof_stair", x, height, z, facing=facing, half="bottom")
            c.set_block(x, height, z, tile)
            if ridge:
                c.set_block(x, height + 1, z, m.pick("roof_slab", x, height + 1, z, type="bottom"))
            if run and run % 3 == 0:
                c.set_block(x, height - 1, z, m.pick("roof", x, height - 1, z))
        for x in (1, length - 2):
            c.fill((x, eave - 2, z), (x, height - 1, z), m.pick("wall", x, eave, z))
            c.set_block(x, height - 1, z, m.pick("trim", x, height - 1, z))
        for x in stations:
            rafter = _with_beam_axis(m.pick("timber", x, height - 1, z), "z")
            c.set_block(x, height - 1, z, rafter)
            c.set_block(x, eave - 3, z, rafter)
            if ridge and height - 2 >= eave - 2:
                c.fill((x, eave - 2, z), (x, height - 2, z), _with_beam_axis(rafter, "y"))


def build_greek_stoa_colonnade(
    length: int = 61, depth: int = 23, *, bay_spacing: int = 8, column_height: int = 9,
    palette: PaletteSpec = "marble_acropolis", seed: int = 0,
) -> VoxelCanvas:
    """Face the agora along the +Z long front, with X=0..length-1, Z=0..depth-1.

    Three stair courses rise from Y=0 at Z=depth-1 to the stylobate at Y=2.
    Both covered aisles run along X, at Z=depth-8 and depth-14 (feet Y=3).
    Each front bay has a two-wide route through both orders to its rear chamber.
    """
    _dimension("length", length, 27)
    _dimension("depth", depth, 21)
    _dimension("bay_spacing", bay_spacing, 6)
    _dimension("column_height", column_height, 7)
    roles = load_palette("marble_acropolis")
    if palette != "marble_acropolis":
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    m = _Materials(roles, seed)
    c = VoxelCanvas()
    span = length - 7
    bays = min(span // 6, max(3, round(span / bay_spacing)))
    stations = [3 + round(i * span / bays) for i in range(bays + 1)]
    outer, inner, wall = depth - 5, depth - 11, depth - 16
    capital = 2 + column_height
    eave = capital + 4
    for z in range(depth):
        level = min(2, depth - 1 - z)
        for x in range(length):
            if level:
                c.fill((x, 0, z), (x, level - 1, z), m.pick("foundation", x, 0, z))
            if z >= depth - 3:
                paving = m.pick("masonry_stair", x, level, z, facing="north", half="bottom")
            else:
                role = "trim" if z in (inner - 2, outer - 2) or x in stations else "floor"
                paving = m.pick(role, x, level, z)
            c.set_block(x, level, z, paving)

    for x in stations:
        _greek_stoa_order(c, m, x, outer, capital, True)
        _greek_stoa_order(c, m, x, inner, capital, False)
    for index, (left, right) in enumerate(zip(stations, stations[1:])):
        _greek_stoa_chamber(c, m, left, right, wall, eave - 1, index)

    _greek_stoa_roof(c, m, length, depth - 3, eave, stations)
    triglyphs = set(stations) | {(left + right) // 2 for left, right in zip(stations, stations[1:])}
    for x in range(1, length - 1):
        for z in (inner, outer, outer + 1):
            for y in range(capital + 1, eave):
                stone = m.pick("trim", x, y, z) if z != inner else _with_beam_axis(m.pick("timber", x, y, z), "x")
                c.set_block(x, y, z, stone)
        role = "pigment_blue" if x in triglyphs else "frieze"
        c.set_block(x, capital + 2, outer + 1, m.pick(role, x, capital + 2, outer + 1))
        c.set_block(x, eave - 1, outer + 2, m.pick("masonry_slab", x, eave - 1, outer + 2, type="top"))
        if x in triglyphs:
            c.set_block(x, capital + 1, outer + 2, m.pick(
                "masonry_slab", x, capital + 1, outer + 2, type="top"))
    for x in stations:
        z = outer - 3
        c.set_block(x, capital, z, "minecraft:chain[axis=y]")
        c.set_block(x, capital - 1, z, _suspended_light(m.pick("light", x, capital - 1, z)))
    _academy_lighting(c, ((x, 6, z) for x in range(4, length - 3, 6)
                          for z in range(3, outer, 6)))
    return c


def build_capped_flue(
    height: int, *, shaft: str = "minecraft:cobblestone_wall", cap: str = "minecraft:campfire",
    shutter: str = "minecraft:spruce_trapdoor",
) -> VoxelCanvas:
    """Stand a flue on (0,0,0) with four upright trapdoors around its cap at y=height.

    The shaft occupies y=0..height-1. A campfire cap accepts an explicit lit
    state. Shutters retain their supplied properties except for facing and open.
    """
    _dimension("height", height, 1)
    shaft_name, shaft_props = parse_blockstate(shaft)
    if shaft_name.endswith("_wall"):
        wall = {"north": "none", "east": "none", "south": "none", "west": "none",
                "up": "true", "waterlogged": "false"}
        shaft = format_blockstate(shaft_name, wall | shaft_props)
    cap_name, cap_props = parse_blockstate(cap)
    if cap_name in ("minecraft:campfire", "minecraft:soul_campfire"):
        campfire = {"facing": "north", "lit": "true", "signal_fire": "false", "waterlogged": "false"}
        cap = format_blockstate(cap_name, campfire | cap_props)
    shutter_name, shutter_props = parse_blockstate(shutter)
    panel = {"half": "bottom", "powered": "false", "waterlogged": "false"} | shutter_props
    canvas = VoxelCanvas()
    canvas.fill((0, 0, 0), (0, height - 1, 0), shaft)
    canvas.set_block(0, height, 0, cap)
    # An open trapdoor occupies the face opposite its facing, next to the cap.
    for x, z, facing in ((0, -1, "north"), (1, 0, "east"), (0, 1, "south"), (-1, 0, "west")):
        state = format_blockstate(shutter_name, panel | {"open": "true", "facing": facing})
        canvas.set_block(x, height, z, state)
    return canvas


def build_corbel_cornice(
    length: int = 11, *, style: Literal["gothic", "medieval", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Mount the rear bearings at z=0 against a facade at z=-1.

    The run spans x=0..length-1. Wall feet begin at y=0, and a continuous
    bottom-slab lip at y=3 projects to z=2. Even lengths pair the middle bearings.
    """
    _dimension("length", length, 5)
    if style not in ("gothic", "medieval", "elven"):
        raise ValueError("style must be gothic, medieval or elven")
    materials = _carving_materials(style, palette, seed)
    canvas = VoxelCanvas()
    span = length - 1
    bays = max(2, round(span / 5))
    if length % 2 == 0 and bays % 2 == 0:
        bays += 1
    stations = [round(i * span / bays) for i in range(bays + 1)]
    bearings = set(stations)
    dentils = set()
    for left, right in zip(stations, stations[1:]):
        dentils.update(((left + right) // 2, (left + right + 1) // 2))

    def place(x, y, z, role, **properties):
        canvas.set_block(x, y, z, materials.pick(role, x, y, z, **properties))

    lip = "sill" if style == "medieval" else "masonry_slab"
    knee = "wood_stair" if style == "medieval" else "masonry_stair"
    stair = dict(half="top", shape="straight")
    panel = dict(facing="north", half="top", open="false", powered="false")
    for x in range(length):
        rail = _with_beam_axis(materials.pick("trim", x, 3, 0), "x")
        canvas.set_block(x, 3, 0, rail)
        for z in (1, 2):
            place(x, 3, z, lip, type="bottom")

        if x in bearings:
            wall = dict(north="tall", up="true",
                        west="tall" if x - 1 in bearings else "none",
                        east="tall" if x + 1 in bearings else "none")
            place(x, 0, 0, "masonry_wall", south="none", **wall)
            place(x, 1, 1, knee, facing="north", **stair)
            place(x, 2, 0, "trim")
            if style == "medieval":
                # The sawn end of each joist faces the street.
                for y, z, axis in ((1, 0, "y"), (2, 1, "z"), (2, 2, "z")):
                    state = _with_beam_axis(materials.pick("timber", x, y, z), axis)
                    canvas.set_block(x, y, z, state)
            else:
                place(x, 1, 0, "masonry_wall", south="tall", **wall)
                place(x, 2, 1, "accent")
                if style == "gothic":
                    place(x, 2, 2, "masonry_stair", facing="north", **stair)
                else:
                    place(x, 2, 2, "shutter", **panel)
            continue

        if x in dentils:
            place(x, 2, 1, "shutter", **panel)
        if style == "elven":
            # Flare sideways from the stem, tapering towards the open bay.
            west, east = x - 1 in bearings, x + 1 in bearings
            if west and east:
                # In one-block openings, spring from the more central bearing.
                west = x * 2 > span
                east = x * 2 < span
            if west or east:
                place(x, 2, 2, "masonry_stair", facing="west" if west else "east", **stair)
    return canvas


def build_ridge_crest(
    length: int, *, spacing: int = 2, rail: str = "minecraft:spruce_log[axis=z]",
    tooth: str = "minecraft:spruce_slab[type=bottom]",
) -> VoxelCanvas:
    """Run a continuous rail along +Z at x=y=0, with teeth one block above it.

    The first tooth sits at z=0 and each subsequent tooth is spacing blocks away.
    Rotate the complete module to align both the rail and its states to another ridge.
    """
    _dimension("length", length, 1)
    _dimension("spacing", spacing, 1)
    canvas = VoxelCanvas()
    canvas.fill((0, 0, 0), (0, 0, length - 1), rail)
    for z in range(0, length, spacing):
        canvas.set_block(0, 1, z, tooth)
    return canvas


def build_curved_city_wall(
    length: int = 21, height: int = 11, *, bend: int = 3, thickness: int = 5,
    palette: PaletteSpec = "castle_fortress", seed: int = 0,
) -> VoxelCanvas:
    """Build an X-running curtain with a battered foot and a covered slit gallery.

    The deck floor is y=height-1. The exterior shaft face starts and ends at
    z=0, bowing to z=-bend at midspan. For a face at z=f, the level walk
    spans z=f..f+thickness-2. Match the sockets at x=0,length-1
    to a tower landing, or paste the next run at x=length. The toe and
    parapet project two blocks outside the shaft. The inside toe projects one
    beyond the rear face. Merlon caps reach y=height+2.
    """
    _dimension("length", length, 13)
    _dimension("height", height, 8)
    _dimension("thickness", thickness, 4)
    span = length - 1
    if type(bend) is not int or abs(bend) > span // 4:
        raise ValueError("bend must be an integer with abs(bend) <= (length-1)//4")
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()

    def lay(x: int, y: int, z: int, role: str, **properties: str) -> None:
        canvas.set_block(x, y, z, materials.pick(role, x, y, z, **properties))

    # A cosine ease leaves both end sockets tangent to their common chord.
    # The bend limit keeps consecutive sections within one block of each other.
    sign = -1 if bend > 0 else 1
    faces = [sign * math.floor(abs(bend) * math.sin(math.pi * min(x, span - x) / span) ** 2 + 0.5)
             for x in range(length)]
    deck = height - 1
    batter = height // 4
    toe_top = max(1, batter // 2)
    gallery = max(batter + 1, deck // 2 - 1)
    bays = round(span / 6)
    bay_ends = [round(i * span / bays) for i in range(bays + 1)]
    piers = set(bay_ends)
    slits = {(a + b) // 2 for a, b in zip(bay_ends, bay_ends[1:])}
    bearings = piers | slits
    repeats = round((length - 2) / 4)
    merlons = {round(i * (length - 2) / repeats) + offset
               for i in range(repeats + 1) for offset in (0, 1)}
    rear_rail = set()
    for x, face in enumerate(faces):
        rear = face + thickness - 1
        for y in range(deck):
            # Close the hollow footing at its ends and carry a gallery floor
            # straight through the module, with eye-level slits to the field.
            outer = face - int(y <= batter) - int(y <= toe_top)
            inner = rear + int(y <= toe_top)
            if y in (0, gallery) or (x in (0, span) and y < gallery):
                for z in range(outer, inner + 1):
                    lay(x, y, z, "floor" if y == gallery else "foundation")
            else:
                role = "foundation" if y <= batter else "wall"
                lay(x, y, outer, role)
                lay(x, y, inner, role)
            if y in (toe_top, batter):
                lay(x, y, outer, "masonry_stair", facing="south", half="bottom", shape="straight")
                lay(x, y, outer + 1, "plinth_cap")
            if y == toe_top:
                lay(x, y, inner, "masonry_stair", facing="north", half="bottom", shape="straight")
                lay(x, y, inner - 1, "plinth_cap")

        if x in piers:
            for y in range(toe_top + 1, deck):
                lay(x, y, face - 1, "plinth_cap")
                if y <= batter:
                    lay(x, y, face - 2, "foundation")
            lay(x, batter + 1, face - 2, "masonry_stair", facing="south", half="bottom")
        if x in slits:
            for y in (gallery + 1, gallery + 2):
                canvas.set_block(x, y, face, "minecraft:air")
            lay(x, gallery + 3, face, "accent")

        # Splay each gallery opening to three blocks on its courtyard side.
        if x in slits or x - 1 in slits or x + 1 in slits:
            for y in (gallery + 1, gallery + 2):
                canvas.set_block(x, y, rear, "minecraft:air")
            if x in slits:
                canvas.set_block(x, gallery + 3, rear, "minecraft:air")
            else:
                facing = "east" if x - 1 in slits else "west"
                lay(x, gallery + 3, rear, "masonry_stair", facing=facing, half="top")

        neighbors = faces[max(0, x - 1):min(length, x + 2)]
        for z in range(face, rear + 1):
            lay(x, deck, z, "floor")
        rear_rail.add((x, rear))
        if face < max(neighbors):
            lay(x, deck, rear + 1, "plinth_cap")
            rear_rail.add((x, rear + 1))

        # Return the parapet around each raster step on the outside. This
        # makes the lip face-connected without closing the shaft at face-1.
        rim = face - 2
        outside_corner = int(face > min(neighbors))
        for z in range(rim - outside_corner, rim + 1):
            lay(x, deck, z, "plinth_cap")
            lay(x, deck + 1, z, "upper_wall")
            if x in merlons:
                lay(x, deck + 2, z, "upper_wall")
                lay(x, deck + 3, z, "masonry_slab", type="bottom")
        if x in bearings:
            lay(x, deck - 1, face - 1, "plinth_cap")
            lay(x, deck - 1, rim, "masonry_stair", facing="south", half="top", shape="straight")
            lay(x, deck, face - 1, "plinth_cap")
    _terrace_parapet(canvas, materials, deck + 1, rear_rail)
    return canvas


def build_battlements(
    length: int, *, merlon_width: int = 2, gap_width: int = 1,
    palette: PaletteSpec = "castle_fortress", seed: int = 0,
) -> VoxelCanvas:
    """Straight parapet running along X, with machicolation openings toward +Z.

    Paste y=0 at the top of a supporting wall. The wall face is z=0, the
    projecting parapet is z=2 and the gaps between its brackets are at z=1.
    The repeat begins with a merlon at x=0 and clips to the requested length.
    """
    _dimension("merlon_width", merlon_width, 1)
    _dimension("gap_width", gap_width, 1)
    _dimension("length", length, merlon_width + gap_width)
    canvas = VoxelCanvas()
    materials = _Materials(palette, seed)
    for x in range(length):
        canvas.set_block(x, 0, 0, materials.pick("wall", x, 0, 0))
        canvas.set_block(x, 1, 0, materials.pick("trim", x, 1, 0))
        canvas.set_block(x, 1, 2, materials.pick("trim", x, 1, 2))
        if x % (merlon_width + gap_width) >= merlon_width:
            continue
        canvas.set_block(x, 0, 1, materials.pick(
            "masonry_stair", x, 0, 1, facing="north", half="top"))
        canvas.set_block(x, 1, 1, materials.pick("wall", x, 1, 1))
        canvas.set_block(x, 2, 2, materials.pick("upper_wall", x, 2, 2))
        canvas.set_block(x, 3, 2, materials.pick("trim", x, 3, 2))
    return canvas


def _check_hatch(hatch, width: int, depth: int, margin: int) -> None:
    if hatch is None:
        return
    if (not isinstance(hatch, (list, tuple)) or len(hatch) != 2
            or any(type(coord) is not int for coord in hatch)):
        raise ValueError("hatch must be a pair of integer coordinates (x,z)")
    if not (margin <= hatch[0] < width - margin and margin <= hatch[1] < depth - margin):
        raise ValueError("hatch must lie inside the supporting walls")


def build_watch_gallery(
    width: int, depth: int, clearance: int = 3, *, palette: PaletteSpec = "castle_fortress",
    seed: int = 0, hatch: tuple[int, int] | list[int] | None = None,
) -> VoxelCanvas:
    """Lay a deck at y=0 spanning x=0..width-1 and z=0..depth-1.

    Four posts inset one block leave an open lookout at y=1..clearance. The
    timber plate joins their heads at clearance+1. A hatch at (x,z) leaves a
    clear vertical shaft inside the plate, at x=2..width-3 and z=2..depth-3.
    When pasting on a tower, reserve that same opening in the supporting floor.
    """
    _dimension("width", width, 5)
    _dimension("depth", depth, 5)
    _dimension("clearance", clearance, 2)
    _check_hatch(hatch, width, depth, 2)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    for x in range(width):
        for z in range(depth):
            canvas.set_block(x, 0, z, materials.pick("floor", x, 0, z))
    if hatch is not None:
        canvas.set_block(hatch[0], 0, hatch[1], "minecraft:air")

    top = clearance + 1
    for z in (1, depth - 2):
        for x in range(1, width - 1):
            canvas.set_block(x, top, z, materials.pick("timber", x, top, z, axis="x"))
        for x in (1, width - 2):
            for y in range(1, top):
                canvas.set_block(x, y, z, materials.pick("timber", x, y, z, axis="y"))
    for x in (1, width - 2):
        for z in range(2, depth - 2):
            canvas.set_block(x, top, z, materials.pick("timber", x, top, z, axis="z"))
    return canvas


def _with_beam_axis(state: str, axis: str) -> str:
    frame_id, props = parse_blockstate(state)
    block = frame_id.split(":", 1)[1]
    if ("axis" in props or block.endswith(("_log", "_wood", "_hyphae", "_pillar", "_froglight"))
            or block in {"basalt", "polished_basalt", "deepslate", "bone_block", "hay_block",
                         "bamboo_block", "stripped_bamboo_block", "crimson_stem", "warped_stem",
                         "stripped_crimson_stem", "stripped_warped_stem", "chain"}):
        return with_properties(state, axis=axis)
    return state


def build_open_tower_stage(
    width: int = 5, height: int = 6, *, bay_width: int = 4,
    frame: str = "minecraft:stripped_spruce_log", fence: str = "minecraft:spruce_fence",
    chain_length: int | None = None, pendant: str = "minecraft:gold_block",
) -> VoxelCanvas:
    """Seat a floorless frame on four bearings, centred at the origin.

    The posts stand at x,z = +/-floor(width/2). The south bay opens onto a deck
    at y=-1. Rails at y=0 and mullions spaced at most bay_width apart divide
    the other faces. Use fences, panes or bars for these four-way connections.
    The top plate at height-1 can suspend a one-cell pendant below its tie.
    Supply its hanging state if required. Seat a separate roof at y=height.
    """
    _dimension("width", width, 3)
    _dimension("height", height, 4)
    _dimension("bay_width", bay_width, 2)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the stage")
    if chain_length is not None:
        _dimension("chain_length", chain_length, 0)
        if chain_length > height - 4:
            raise ValueError("pendant must clear two blocks above the floor")

    canvas = VoxelCanvas()
    radius, top = width // 2, height - 1
    bays = math.ceil((width - 1) / bay_width)
    mullions = {round(i * (width - 1) / bays) - radius for i in range(1, bays)}
    post, x_beam, z_beam = (_with_beam_axis(frame, axis) for axis in "yxz")
    for side in (-radius, radius):
        canvas.fill((-radius, top, side), (radius, top, side), x_beam)
        canvas.fill((side, top, 1 - radius), (side, top, radius - 1), z_beam)
        for x in (-radius, radius):
            canvas.fill((x, 0, side), (x, top - 1, side), post)

    # Only the south bay is left entirely open. Each fence arm follows a
    # neighboring post, rail or mullion on that same course.
    uprights = mullions | {-radius, radius}
    for position in range(1 - radius, radius):
        courses = range(top) if position in mullions else (0,)
        for y in courses:
            lower = str(y == 0 or position - 1 in uprights).lower()
            upper = str(y == 0 or position + 1 in uprights).lower()
            canvas.set_block(position, y, -radius, with_properties(
                fence, west=lower, east=upper, north="false", south="false"))
            along_z = with_properties(fence, north=lower, south=upper, west="false", east="false")
            for side in (-radius, radius):
                canvas.set_block(side, y, position, along_z)
    if chain_length is not None:
        canvas.fill((-radius, top, 0), (radius, top, 0), x_beam)
        for offset in range(1, chain_length + 1):
            canvas.set_block(0, top - offset, 0, "minecraft:chain[axis=y]")
        canvas.set_block(0, top - chain_length - 1, 0, pendant)
    return canvas


def _glazing(state: str, *, east: bool, west: bool, north: bool, south: bool) -> str:
    name, props = parse_blockstate(state)
    if name.endswith(("_pane", ":iron_bars")):
        joins = {"east": east, "west": west, "north": north, "south": south}
        props.update({key: str(joined).lower() for key, joined in joins.items()})
    return format_blockstate(name, props)


def _santorini_shelf(c, m, width, north, south, tier, rise):
    """Cut a white stepped lane between the two horizontal building benches."""
    mid = width // 2
    level = tier * rise
    for z in range(north, south + 1):
        # Front corners turn in from the quay. The outer courses of the high
        # shelf expose dark rock while the cut facing the street is retained.
        setback = max(0, z - (south - 2))
        for x in range(setback, width - max(0, setback - 1)):
            lane = abs(x - mid) <= 2
            ascent = max(0, rise - (z - north)) if tier < 2 and lane else 0
            deck = level + ascent
            for y in range(deck):
                exposed = min(x, width - 1 - x) <= 2 and z < south - 1
                role = "volcanic" if exposed and y + 2 < level else "foundation"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            role = "volcanic_cap" if x in (0, width - 1) and z < south - 2 else "plinth_cap"
            state = m.pick(role, x, deck, z)
            if lane:
                state = (m.pick("trim", x, deck, z) if ascent == 0 else
                         "minecraft:smooth_quartz_stairs[facing=north,half=bottom,shape=straight]")
            c.set_block(x, deck, z, state)


def _santorini_dome(c, m, cx, deck, cz, radius, drum_height):
    """Open the roof beneath a windowed round drum and a hollow cobalt cap."""
    def disk(r):
        return {(dx, dz) for dx in range(-r, r + 1) for dz in range(-r, r + 1)
                if dx * dx + dz * dz <= (r + 0.25) ** 2}

    circle = disk(radius)
    adjacent = ((1, 0), (-1, 0), (0, 1), (0, -1))
    ring = {(dx, dz) for dx, dz in circle
            if any((dx + sx, dz + sz) not in circle for sx, sz in adjacent)}
    for dx, dz in circle:
        x, z = cx + dx, cz + dz
        if (dx, dz) not in ring:
            c.set_block(x, deck, z, "air")
            continue
        for h in range(1, drum_height + 1):
            state = m.pick("wall", x, deck + h, z)
            if h < drum_height and (dx == 0 or dz == 0):
                state = _glazing(m.pick("window"), east=dx == 0, west=dx == 0,
                                 north=dz == 0, south=dz == 0)
            c.set_block(x, deck + h, z, state)

    # The projecting first course shades the windows. Lay the exposed top
    # AND the vertical rim of each course so shoulders meet face to face.
    courses = [disk(round(math.sqrt(radius * radius - h * h))) for h in range(radius + 1)]
    courses[-1] = disk(1)
    for h, section in enumerate(courses):
        above = courses[h + 1] if h + 1 < len(courses) else set()
        for dx, dz in section:
            if ((dx, dz) not in above
                    or any((dx + sx, dz + sz) not in section for sx, sz in adjacent)
                    or any((dx + sx, dz + sz) not in above for sx, sz in adjacent)):
                x, y, z = cx + dx, deck + drum_height + 1 + h, cz + dz
                c.set_block(x, y, z, m.pick("dome", x, y, z))


def _santorini_pergola(c, m, west, east, deck, north, south, seed):
    """Chestnut trellis, shaded seats and flowering runners on one sunny edge."""
    timber = m.pick("timber")
    for x in (west, east):
        for z in (north, south):
            c.fill((x, deck + 1, z), (x, deck + 3, z), "minecraft:spruce_fence")
        c.fill((x, deck + 4, north), (x, deck + 4, south), _with_beam_axis(timber, "z"))
    for z in range(north, south + 1, 2):
        c.fill((west, deck + 4, z), (east, deck + 4, z), _with_beam_axis(timber, "x"))
    for z in range(north, south + 1):
        for dx in range(1 + int((z + seed) % 3 != 0)):
            x = west + dx
            state = m.pick("flowering_foliage" if (z + dx) % 3 else "foliage", x, deck + 5, z)
            c.set_block(x, deck + 5, z, _persistent_leaves(state))
        if (z + seed) % 3 == 0:
            c.set_block(west - 1, deck + 4, z, _persistent_leaves(m.pick("flowering_foliage")))
            c.set_block(west - 1, deck + 3, z, m.pick("blossom"))
    c.set_block(east, deck + 1, north + 1,
                "minecraft:spruce_stairs[facing=east,half=bottom,shape=straight]")


def _santorini_bellcote(c, m, right, roof, z):
    """A perforated chapel gable with two bronze bells under one white hood."""
    for dx in range(5):
        x = right - dx
        c.set_block(x, roof + 1, z, m.pick("trim"))
        if dx % 2 == 0:
            c.fill((x, roof + 2, z), (x, roof + 3, z), m.pick("wall", x, roof, z))
        else:
            c.set_block(x, roof + 3, z, "minecraft:bell[attachment=ceiling,facing=south]")
        c.set_block(x, roof + 4, z, m.pick("trim"))
        if 0 < dx < 4:
            c.set_block(x, roof + 5, z, "minecraft:smooth_quartz_slab[type=bottom]")


def _santorini_loggia(c, m, west, east, front, level, rise):
    """Reserve a sheltered front bay between the room door and the sea."""
    roof = level + rise
    inner = front - 2
    # The end wall turns back into a blue-edged recessed domestic door.
    for x in range(west + 1, east):
        c.fill((x, level + 1, inner), (x, roof - 1, inner), m.pick("wall", x, roof, inner))
    for h, half in ((1, "lower"), (2, "upper")):
        c.set_block(west + 2, level + h, inner, m.pick("door", facing="south", half=half))
    c.set_block(west + 2, level + 3, inner, m.pick("cobalt"))
    c.set_block(east - 2, level + 2, inner, _glazing(
        m.pick("window"), east=True, west=True, north=False, south=False))
    for x in range(west + 1, east):
        c.fill((x, level + 1, front), (x, roof - 1, front), "air")
    # Tall, shaded arches with tapered shoulders expose the view from a seat.
    middle = (west + east) // 2
    for pier in (west, middle, east):
        c.fill((pier, level + 1, front), (pier, roof - 1, front), m.pick("trim"))
        for side in (-1, 1):
            if west < pier + side < east:
                direction = "west" if side == 1 else "east"
                c.set_block(pier + side, roof - 1, front,
                            m.pick("roof_stair", facing=direction, half="top"))
    c.set_block(east - 1, level + 1, front - 1, "minecraft:spruce_stairs[facing=north]")


def _santorini_flowering_wall(c, m, x, level, z):
    """Train a bougainvillea from a terracotta pot across a sunlit facade."""
    c.set_block(x, level + 1, z, "minecraft:terracotta")
    c.set_block(x, level + 2, z, _persistent_leaves(m.pick("foliage")))
    for dx, h in ((0, 3), (0, 4), (1, 4), (2, 4), (2, 3), (3, 4), (3, 5)):
        c.set_block(x + dx, level + h, z, _persistent_leaves(m.pick("flowering_foliage")))
    for dx, h in ((1, 3), (3, 3)):
        c.set_block(x + dx, level + h, z, m.pick("blossom"))


def _santorini_room(c, m, west, east, north, front, level, rise, kind, door_x):
    roof = level + rise
    for x in range(west, east + 1):
        # A compressed semicircle gives the cave house its white barrel vault.
        u = (2 * x - west - east) / (east - west)
        extra = round(2 * math.sqrt(max(0.0, 1 - u * u))) if kind == "vault" else 0
        top = roof + extra
        for z in range(north, front + 1):
            c.set_block(x, level, z, m.pick("floor", x, level, z))
            if x in (west, east) or z in (north, front):
                for y in range(level + 1, top):
                    c.set_block(x, y, z, m.pick("wall", x, y, z))
            c.set_block(x, top, z, m.pick("roof", x, top, z))
            if kind == "vault" and (x in (west + 1, east - 1) or extra == 2):
                c.set_block(x, top - 1, z, m.pick("wall", x, top - 1, z))

    # Cobalt paint belongs to the recessed opening, leaving broad plaster
    # faces between openings. The outer reveal of the belvedere stays open.
    for dx in (-1, 1):
        c.fill((door_x + dx, level + 1, front), (door_x + dx, level + 3, front),
               m.pick("cobalt"))
    c.set_block(door_x, level + 3, front, m.pick("cobalt"))
    for h, half in ((1, "lower"), (2, "upper")):
        c.set_block(door_x, level + h, front,
                    m.pick("door", facing="south", half=half, hinge="left", open="false"))

    window_x = west + 2 if door_x > (west + east) / 2 else east - 2
    for x in (window_x - 1, window_x, window_x + 1):
        c.set_block(x, level + 1, front, m.pick("cobalt"))
        for h in range(2, 4 if x == window_x else 3):
            state = ("air" if kind == "belvedere" else
                     _glazing(m.pick("window"), east=True, west=True, north=False, south=False))
            c.set_block(x, level + h, front, state)
    outer_x = west if door_x > (west + east) / 2 else east
    for z in range(north + 2, front - 1, 4):
        for dz in (0, 1):
            state = ("air" if kind == "belvedere" else
                     _glazing(m.pick("window"), east=False, west=False, north=True, south=True))
            c.set_block(outer_x, level + 2, z + dz, state)
        if kind == "belvedere":
            c.set_block(outer_x, level + 3, z, "air")
    alley_x = east if outer_x == west else west
    niche_z = (north + front) // 2
    for z in (niche_z, niche_z + 1):
        c.set_block(alley_x, level + 1, z, m.pick("cobalt"))
        c.set_block(alley_x, level + 2, z, _glazing(
            m.pick("window"), east=False, west=False, north=True, south=True))
    facade_x = alley_x + (1 if alley_x == east else -1)
    if kind in ("flat", "cupola"):
        c.set_block(facade_x, level + 1, front - 1, "minecraft:terracotta")
        c.set_block(facade_x, level + 2, front - 1, "minecraft:potted_azalea_bush")
    # Furnish the quiet side of each house, clear of its entrance axis.
    inner_x = outer_x + (1 if outer_x == west else -1)
    c.set_block(inner_x, level + 1, north + 2, "minecraft:barrel[facing=up]")
    c.set_block(inner_x, level + 2, north + 2, "minecraft:potted_cactus")
    c.set_block(inner_x, level + 1, front - 2, "minecraft:spruce_stairs[facing=north]")
    c.set_block(door_x, level, north + 2, "minecraft:ochre_froglight[axis=y]")

    if kind in ("chapel", "cupola"):
        radius = min(4 if kind == "chapel" else 3, (east - west) // 2, (front - north) // 2)
        _santorini_dome(c, m, (west + east) // 2, roof, (north + front) // 2,
                        radius, 3 if kind == "chapel" else 2)
    if kind == "chapel":
        _santorini_bellcote(c, m, east, roof, front)
    if kind == "flat":
        # Leave the north side open: its roof is flush with the next street.
        for x in range(west, east + 1):
            c.set_block(x, roof + 1, front, "minecraft:smooth_quartz_slab[type=bottom]")
        for z in range(north + 1, front):
            for x in (west, east):
                c.set_block(x, roof + 1, z, "minecraft:smooth_quartz_slab[type=bottom]")
    if kind == "belvedere":
        _santorini_loggia(c, m, west, east, front, level, rise)
        for y in range(level + 1, roof + 1):
            c.set_block(west + 2, y, north + 1, "minecraft:ladder[facing=south]")


def build_santorini_cliff_cluster(
    width: int = 35, depth: int = 39, *, terrace_rise: int = 5,
    palette: PaletteSpec = "aegean_santorini", seed: int = 0,
) -> VoxelCanvas:
    """Three inhabited Cycladic benches face downhill toward +Z.

    Floor coordinates span x=0..width-1, z=0..depth-1. Enter at
    (width//2, 0, depth-1) and climb north to y=2*terrace_rise. Both banks
    have doors off each landing. The western flat roofs join the bench above.
    """
    _dimension("width", width, 29)
    _dimension("depth", depth, 33)
    _dimension("terrace_rise", terrace_rise, 4)
    if terrace_rise > 6:
        raise ValueError("terrace_rise must be between four and six blocks")
    roles = load_palette("aegean_santorini")
    if palette != "aegean_santorini":
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    m = _Materials(roles, seed)
    c = VoxelCanvas()
    mid = width // 2
    kinds = (("flat", "vault"), ("flat", "cupola"), ("chapel", "belvedere"))
    for tier, (west_kind, east_kind) in enumerate(kinds):
        north, south = (2 - tier) * depth // 3, (3 - tier) * depth // 3 - 1
        level = tier * terrace_rise
        _santorini_shelf(c, m, width, north, south, tier, terrace_rise)
        west, east = (2, 1, 3)[tier], mid - (4, 5, 4)[tier]
        west_front = south - (3, 2, 3)[tier]
        east_left, east_right = mid + (5, 4, 5)[tier], width - (4, 3, 2)[tier]
        east_front = south - (4, 4, 3)[tier]
        _santorini_room(c, m, west, east, north, west_front, level, terrace_rise,
                        west_kind, east - 2)
        _santorini_room(c, m, east_left, east_right, north + int(tier == 0), east_front,
                        level, terrace_rise, east_kind, east_left + 2)
        if tier == 0:
            _santorini_pergola(c, m, west + 2, east - 2, terrace_rise,
                               north + 2, west_front - 1, seed)
            _santorini_flowering_wall(c, m, west + 1, level, west_front + 1)
        if tier == 1:
            # The next street steps onto this roof and into a small open
            # summer kitchen. Its shade wall backs the stone workbench.
            deck = level + terrace_rise
            for x in range(west, west + 5):
                for z in range(north + 1, north + 5):
                    if x == west or z == north + 1 or (x == west + 4 and z == north + 4):
                        c.fill((x, deck + 1, z), (x, deck + 3, z), m.pick("wall", x, deck, z))
                    c.set_block(x, deck + 4, z, m.pick("roof", x, deck + 4, z))
            c.set_block(west + 1, deck + 1, north + 2, "minecraft:smoker[facing=south]")
            c.set_block(west + 1, deck + 5, north + 2, "minecraft:brick_wall[up=true]")
        if tier == 2:
            _santorini_pergola(c, m, east_left + 1, east_right - 1, level + terrace_rise,
                               north + 3, east_front - 1, seed + 1)

        # Low, broken parapets frame the view and preserve a passage from
        # the upper landing onto the western flat roof of the house below.
        for x in range(2, width - 2):
            if abs(x - mid) <= 3 or (tier and 4 <= x <= mid - 6):
                continue
            c.set_block(x, level + 1, south, "minecraft:smooth_quartz_slab[type=bottom]")
        if tier < 2:
            # White transverse vault; stepped shoulders rise toward a flat
            # crown. The high side clears the stair by at least three cells.
            for z in range(north + 2, north + 4):
                crown = level + terrace_rise + 3
                for dx in range(-3, 4):
                    x = mid + dx
                    soffit = (level + 1 if abs(dx) == 3 else
                              crown - 2 if abs(dx) == 2 else crown - 1 if abs(dx) == 1 else crown)
                    c.fill((x, soffit, z), (x, crown, z), m.pick("wall", x, crown, z))
                    if 0 < abs(dx) < 3:
                        c.set_block(x, soffit, z, m.pick(
                            "roof_stair", facing="west" if dx < 0 else "east", half="top"))
    return c


def build_jettied_tier(
    width: int, depth: int, clearance: int = 4, *, palette: PaletteSpec = "medieval_half_timber",
    seed: int = 0, hatch: tuple[int, int] | list[int] | None = None,
    bracket: str = "minecraft:spruce_stairs",
) -> VoxelCanvas:
    """Seat the y=0 deck on a shaft spanning x=0..width-1 and z=0..depth-1.

    Upside-down brackets at y=-1 carry the framed room one block past the
    shaft. A slab lip projects one more. Seat the roof at clearance+2.
    Reserve the same optional (x,z) hatch in the shaft floor below.
    """
    _dimension("width", width, 5)
    _dimension("depth", depth, 5)
    _dimension("clearance", clearance, 3)
    _check_hatch(hatch, width, depth, 1)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    for x in range(width):
        for z in range(depth):
            canvas.set_block(x, 0, z, materials.pick("floor", x, 0, z))
    if hatch is not None:
        canvas.set_block(hatch[0], 0, hatch[1], "minecraft:air")

    for length, turn, offset in ((width + 2, 0, (-1, 0, depth)),
                                 (depth + 2, 1, (-1, 0, -1)),
                                 (width + 2, 2, (width, 0, -1)),
                                 (depth + 2, 3, (width, 0, depth))):
        face = VoxelCanvas()
        bays = max(1, (length - 1) // 4)
        posts = [round(i * (length - 1) / bays) for i in range(bays + 1)]
        lights = {(left + right) // 2 for left, right in zip(posts, posts[1:])}
        for u in range(-1, length + 1):
            face.set_block(u, 0, 1, materials.pick("sill", u, 0, 1, type="top"))
        for u in range(length):
            if 0 < u < length - 1 and (u in posts or u in (1, length - 2)):
                face.set_block(u, -1, 0, with_properties(bracket, facing="north",
                                                         half="top", shape="straight"))
            for y in range(clearance + 2):
                if u in posts or y in (0, clearance + 1):
                    state = materials.pick("timber", u, y, 0, axis="y" if u in posts else "x")
                elif u in lights and 2 <= y < clearance:
                    # Set each narrow light into a boxed, one-block reveal.
                    for dx in (-1, 1):
                        face.set_block(u + dx, y, -1, materials.pick("timber", u + dx, y, -1, axis="y"))
                    pane = materials.pick("window", u, y, -1)
                    face.set_block(u, y, -1, _glazing(pane, east=True, west=True, north=False, south=False))
                    continue
                else:
                    state = materials.pick("upper_wall", u, y, 0)
                face.set_block(u, y, 0, state)
                if u in lights and y in (1, clearance):
                    face.set_block(u, y, -1, materials.pick("timber", u, y, -1, axis="x"))
        canvas.paste(face.rotate_y(turn), offset)
    return canvas


def build_lantern_crown(
    width: int = 5, height: int = 6, *, frame: str = "minecraft:purpur_pillar[axis=y]",
    glass: str = "minecraft:magenta_stained_glass_pane", coping: str = "minecraft:purpur_block",
    stair: str = "minecraft:purpur_stairs", lamp: str = "minecraft:sea_lantern",
) -> VoxelCanvas:
    """Seat a square lantern on the shaft centre at x=y=z=0, over a central hatch.

    The y=0 deck projects one block around the odd-width shaft. Corner piers
    meet the flat lid at y=height. The inset screen opens to +Z so a keeper
    can climb through the deck and step out under the suspended light.
    """
    _dimension("width", width, 5)
    _dimension("height", height, 4)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the service hatch")
    r = width // 2
    canvas = VoxelCanvas()
    canvas.fill((-r, 0, -r), (r, 0, r), coping)
    canvas.set_block(0, 0, 0, "minecraft:air")
    canvas.fill((-r, height, -r), (r, height, r), coping)
    for x in (-r, r):
        for z in (-r, r):
            canvas.fill((x, 1, z), (x, height - 1, z), frame)
    canvas.fill((0, max(3, height // 2), 0), (0, height - 1, 0), lamp)

    # Each cornice side includes one corner so the four runs meet once.
    edge = VoxelCanvas()
    for x in range(-r, r + 2):
        shape = "outer_left" if x == r + 1 else "straight"
        edge.set_block(x, 0, r + 1, with_properties(stair, facing="north", half="top", shape=shape))
    for turn in range(4):
        canvas.paste(edge.rotate_y(turn))

    screen = r - 1
    panes = []
    for x in range(-screen, screen + 1):
        for z in range(-screen, screen + 1):
            if max(abs(x), abs(z)) != screen:
                continue
            corner = abs(x) == abs(z)
            for y in range(1, height):
                if x == 0 and z == screen and y <= 2:
                    continue
                canvas.set_block(x, y, z, frame if corner else glass)
                if not corner:
                    panes.append((x, y, z))
    for x, y, z in panes:
        state = _glazing(glass, east=(x + 1, y, z) in canvas.blocks, west=(x - 1, y, z) in canvas.blocks,
                         north=(x, y, z - 1) in canvas.blocks, south=(x, y, z + 1) in canvas.blocks)
        canvas.set_block(x, y, z, state)
    return canvas


def _tower_section(
    radius: int, octagonal: bool,
) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
    """Return a horizontal footprint and the cells clear of its entire rim."""
    disk = set()
    diagonal_limit = math.floor((radius + 0.5) * math.sqrt(2))
    for x in range(-radius, radius + 1):
        if octagonal:
            half_span = min(radius, diagonal_limit - abs(x))
        else:
            half_span = math.floor(math.sqrt((radius + 0.5) ** 2 - x * x))
        disk.update((x, z) for z in range(-half_span, half_span + 1))
    # Eight neighbors keep the staircase corners of the shaft sealed and
    # face-connected, including the diagonals beside each cardinal slit.
    interior = {(x, z) for x, z in disk if all(
        (x + dx, z + dz) in disk for dx in (-1, 0, 1) for dz in (-1, 0, 1))}
    return disk, interior


def _chandelier_grille(canvas: VoxelCanvas, y: int, cells: set[tuple[int, int]],
                       bosses: set[tuple[int, int]], materials: _Materials, role: str) -> None:
    """Forge a flat grille. Solid bosses carry lamps, candles and the suspension."""
    for x, z in cells:
        if (x, z) in bosses:
            state = materials.pick(role, x, y, z)
        else:
            state = _glazing("minecraft:iron_bars[waterlogged=false]",
                             east=(x + 1, z) in cells, west=(x - 1, z) in cells,
                             north=(x, z - 1) in cells, south=(x, z + 1) in cells)
        canvas.set_block(x, y, z, state)


def _elven_chandelier(canvas: VoxelCanvas, drop: int, radius: int, materials: _Materials) -> None:
    whorl = 2 - drop
    timber = materials.pick("timber", 0, whorl, 0)
    upright = _with_beam_axis(timber, "y")
    canvas.set_block(0, 0, 0, upright)
    for y in range(whorl + 1, 0):
        stem = materials.pick("railing", 0, y, 0)
        if parse_blockstate(stem)[0].endswith("_fence"):
            stem = with_properties(stem, east="false", west="false", north="false", south="false")
        canvas.set_block(0, y, 0, stem)
    canvas.set_block(0, whorl, 0, upright)

    bend, sweep = max(1, radius // 2), radius // 2
    for turn in range(4):
        arm = VoxelCanvas()
        tip_y = whorl - 1 if turn % 2 == 0 else whorl
        arm.fill((1, whorl, 0), (bend, whorl, 0), _with_beam_axis(timber, "x"))
        if tip_y < whorl:
            arm.set_block(bend, tip_y, 0, upright)
        if sweep:
            arm.fill((bend, tip_y, 1), (bend, tip_y, sweep), _with_beam_axis(timber, "z"))
        if bend < radius:
            arm.fill((bend + 1, tip_y, sweep), (radius, tip_y, sweep), _with_beam_axis(timber, "x"))
        # Both fruit types hang from solid wood. Mature vines keep their length.
        fruit = "minecraft:cave_vines[age=25,berries=true]"
        if tip_y < whorl:
            fruit = _suspended_light(materials.pick("light", radius, tip_y - 1, sweep))
        arm.set_block(radius, tip_y - 1, sweep, fruit)
        leaf = materials.pick("foliage", radius, tip_y, turn)
        arm.set_block(radius, tip_y, sweep + 1, _persistent_leaves(leaf))
        if tip_y < whorl:
            blossom = materials.pick("flowering_foliage", radius, whorl, turn)
            arm.set_block(radius, whorl, max(1, sweep), _persistent_leaves(blossom))
        canvas.paste(arm.rotate_y(turn))


def build_chandelier(
    style: Literal["medieval_iron", "gothic_grand", "elven_natural"] = "medieval_iron", *,
    drop: int = 5, radius: int = 2, palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Hang from the single ceiling mount at (0,0,0). Paste it against the soffit.

    Arms reach +/-radius on both horizontal axes; the lowest light is at -drop.
    The Gothic upper candle tier fits at drop >= 5 and radius >= 2. Leave
    at least two blocks below the lowest light over a walkable floor.
    """
    if style not in ("medieval_iron", "gothic_grand", "elven_natural"):
        raise ValueError(f"Unknown chandelier style {style!r}")
    _dimension("drop", drop, 3)
    _dimension("radius", radius, 1)
    materials = _carving_materials(style, palette, seed)
    canvas = VoxelCanvas()
    if style == "elven_natural":
        _elven_chandelier(canvas, drop, radius, materials)
        return canvas

    arm_y = 1 - drop
    directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
    ends = {(dx * radius, dz * radius) for dx, dz in directions}
    canvas.fill((0, arm_y + 1, 0), (0, -1, 0), "minecraft:chain[axis=y,waterlogged=false]")
    mount_role = "timber" if style == "medieval_iron" else "accent"
    canvas.set_block(0, 0, 0, materials.pick(mount_role))
    if style == "medieval_iron":
        forged = {(dx * r, dz * r) for dx, dz in directions for r in range(radius + 1)}
        if radius >= 2:
            # Small wheels retain open square corners; larger hoops are bevelled.
            side = radius - radius // 3
            corners = [(radius, side), (side, radius), (-side, radius), (-radius, side),
                       (-radius, -side), (-side, -radius), (side, -radius), (radius, -side)]
            for start, end in zip(corners, corners[1:] + corners[:1]):
                forged.update(_octagon_edge(start, end))
        bosses = ends | {(0, 0)} if radius >= 2 else ends
        _chandelier_grille(canvas, arm_y, forged, bosses, materials, "timber")
        for x, z in ends:
            canvas.set_block(x, -drop, z, "minecraft:lantern[hanging=true,waterlogged=false]")
        return canvas

    canvas.set_block(0, arm_y, 0, materials.pick("accent", 0, arm_y, 0))
    canvas.set_block(0, -drop, 0, "minecraft:soul_lantern[hanging=true,waterlogged=false]")
    for (dx, dz), inward in zip(directions, ("west", "north", "east", "south")):
        axis = "x" if dx else "z"
        for r in range(1, radius):
            canvas.set_block(dx * r, arm_y, dz * r, f"minecraft:chain[axis={axis},waterlogged=false]")
        x, z = dx * radius, dz * radius
        # Inverted stairs give each candle cup a level, fully supporting top.
        canvas.set_block(x, arm_y, z, materials.pick("masonry_stair", x, arm_y, z,
                                                     facing=inward, half="top", shape="straight"))
        canvas.set_block(x, arm_y + 1, z, "minecraft:candle[candles=4,lit=true,waterlogged=false]")
    if drop >= 5 and radius >= 2:
        # Offset the upper lights into the gaps between the lower radial arms.
        reach, upper_y = radius // 2, arm_y + 2
        cells = {(x, 0) for x in range(-reach, reach + 1)}
        cells.update((x, z) for x in (-reach, reach) for z in range(-reach, reach + 1))
        capitals = {(x, z) for x in (-reach, reach) for z in (-reach, reach)}
        _chandelier_grille(canvas, upper_y, cells, capitals | {(0, 0)}, materials, "accent")
        for x, z in capitals:
            canvas.set_block(x, upper_y + 1, z, "minecraft:white_candle[candles=2,lit=true,waterlogged=false]")
    return canvas


def _rectangle_rim(width: int, depth: int, inset: int):
    """Yield one rectangular course, including each corner once."""
    east, south = width - 1 - inset, depth - 1 - inset
    for x in range(inset, east + 1):
        yield x, inset
        yield x, south
    for z in range(inset + 1, south):
        yield inset, z
        yield east, z


def build_palisade(
    width: int, depth: int, height: int = 4, *, corner_cut: int = 2, post_spacing: int = 5,
    gate_width: int = 3, palette: PaletteSpec = "medieval_half_timber", seed: int = 0,
) -> VoxelCanvas:
    """Fit a timber stockade to x=0..width-1 and z=0..depth-1, leaving the yard empty.

    Stone footings sit at y=0. Vertical posts rise to height and lower stacked
    timbers follow the wall. Corner cuts count blocks along each adjoining side.
    The south gate starts at x=(width-gate_width)//2. Its sill is at grade and
    its timber lintel at height. Paste on terrain that meets the sill.
    """
    _dimension("height", height, 3)
    _dimension("post_spacing", post_spacing, 2)
    _dimension("gate_width", gate_width, 1)
    _dimension("corner_cut", corner_cut, 0)
    _dimension("width", width, 2 * corner_cut + gate_width + 2)
    _dimension("depth", depth, 2 * corner_cut + 3)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    east, south = width - 1, depth - 1
    axes = {}
    posts = set()

    def add_run(points: list[tuple[int, int]]) -> None:
        span = len(points) - 1
        bays = math.ceil(span / post_spacing)
        posts.update(points[round(i * span / bays)] for i in range(bays + 1))
        for (x, z), (nx, _) in zip(points, points[1:]):
            axes[x, z] = "x" if x != nx else "z"
        axes[points[-1]] = "y"  # Each run ends on a post.

    for z in (0, south):
        add_run([(x, z) for x in range(corner_cut, width - corner_cut)])
    for x in (0, east):
        add_run([(x, z) for z in range(corner_cut, depth - corner_cut)])
    if corner_cut:
        # Each diagonal needs an elbow between successive stakes to seal the yard.
        corner = [(0, corner_cut)]
        for x in range(1, corner_cut + 1):
            corner.extend(((x, corner_cut - x + 1), (x, corner_cut - x)))
        for cx, dx in ((0, 1), (east, -1)):
            for cz, dz in ((0, 1), (south, -1)):
                add_run([(cx + dx * x, cz + dz * z) for x, z in corner])

    start = (width - gate_width) // 2
    stop = start + gate_width
    posts.update(((start - 1, south), (stop, south)))
    for (x, z), axis in axes.items():
        if z == south and start <= x < stop:
            canvas.set_block(x, 0, z, materials.pick("floor", x, 0, z))
            canvas.set_block(x, height, z, materials.pick("timber", x, height, z, axis="x"))
            continue
        canvas.set_block(x, 0, z, materials.pick("foundation", x, 0, z))
        if (x, z) in posts:
            canvas.set_block(x, 1, z, materials.pick("foundation", x, 1, z))
            base, top, axis = 2, height, "y"
        else:
            high_panel = materials.weather.noise(x, 0, z) >= 0.5
            base, top = 1, max(2, height - 2 + int(high_panel))
        for y in range(base, top + 1):
            canvas.set_block(x, y, z, materials.pick("timber", x, y, z, axis=axis))
    return canvas


def build_curtain_enclosure(
    width: int, depth: int, deck_height: int = 5, *, bastion_radius: int = 3,
    gate_width: int = 3, palette: PaletteSpec = "castle_fortress", seed: int = 0,
) -> VoxelCanvas:
    """Enclose a paved court with a south gate and four clipped corner bastions.

    The whole plan fits x=0..width-1, z=0..depth-1. The gate starts at
    x=(width-gate_width)//2. Across the court, a northbound stair climbs from
    grade (y=0) to the two-wide deck at deck_height. Each corner platform
    joins both wall walks. Its lower chamber opens diagonally onto the court.
    """
    _dimension("bastion_radius", bastion_radius, 3)
    _dimension("gate_width", gate_width, 1)
    _dimension("deck_height", deck_height, 4)
    radius = bastion_radius
    # Keep two jambs between the bastions and a landing below the stair.
    _dimension("width", width, 4 * radius + gate_width + 4)
    _dimension("depth", depth, max(4 * radius + 5, 2 * radius + deck_height + 5))
    stone = _Materials(palette, seed)
    canvas = VoxelCanvas()
    east, south = width - 1 - radius, depth - 1 - radius
    walk = set(_rectangle_rim(width, depth, radius))
    walk.update(_rectangle_rim(width, depth, radius + 1))
    walls, deck = set(walk), set(walk)
    posterns = set()
    section, inside = _tower_section(radius, octagonal=True)
    rim = section - inside
    outer_edge = {(u, v) for u, v in rim if any(
        (u + du, v + dv) not in section for du, dv in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
    for cx, inward_x in ((radius, 1), (east, -1)):
        for cz, inward_z in ((radius, 1), (south, -1)):
            footprint = {(cx + u, cz + v) for u, v in section}
            deck.update(footprint)
            walls.difference_update(footprint)
            walls.update((cx + u, cz + v) for u, v in rim)
            posterns.update((cx + u, cz + v) for u, v in rim
                           if u * inward_x > 0 and v * inward_z > 0 and abs(abs(u) - abs(v)) <= 1)
            for u, v in outer_edge:
                x, z = cx + u, cz + v
                if (x, z) in walk:
                    continue
                canvas.set_block(x, deck_height + 1, z, stone.pick("trim", x, deck_height + 1, z))
                if min(abs(u), abs(v)) % 3 != 1:
                    canvas.set_block(x, deck_height + 2, z, stone.pick("upper_wall", x, deck_height + 2, z))
                    canvas.set_block(x, deck_height + 3, z, stone.pick(
                        "masonry_slab", x, deck_height + 3, z, type="bottom"))

    start = (width - gate_width) // 2
    stop = start + gate_width
    gate = {(x, z) for x in range(start, stop) for z in (south - 1, south)}
    jambs = {(x, z) for x in (start - 1, stop) for z in (south - 1, south)}
    paving = {(x, z) for x in range(radius, east + 1) for z in range(radius, south + 1)}
    paving.update((x, z) for x in range(start, stop) for z in range(south + 1, depth))
    footing = walls - gate
    for x, z in paving | deck:
        role = "foundation" if (x, z) in footing else "floor"
        canvas.set_block(x, 0, z, stone.pick(role, x, 0, z))
    for x, z in deck:
        canvas.set_block(x, deck_height, z, stone.pick("floor", x, deck_height, z))
    lintel = min(4, deck_height - 1)
    for x, z in walls:
        for y in range(1, deck_height):
            if ((x, z) in gate and y < lintel) or ((x, z) in posterns and y <= 2):
                continue
            if (x, z) in jambs or ((x, z) in gate and y == lintel):
                state = stone.pick("trim", x, y, z)
            else:
                state = stone.gradient("foundation", "wall", x, y, z, 0, deck_height - 1)
            canvas.set_block(x, y, z, state)

    # Turn the projecting side of each straight parapet toward the exterior.
    spans = ((width, 0, 2 * radius + 1, south), (width, 2, east - radius - 1, radius),
             (depth, 1, radius, 2 * radius + 1), (depth, 3, east, south - radius - 1))
    for span, turns, x, z in spans:
        parapet = build_battlements(span - 4 * radius - 2, palette=stone.roles, seed=seed)
        canvas.paste(parapet.rotate_y(turns), (x, deck_height - 1, z))

    stair_width = min(2, gate_width)
    stair_start = (width - stair_width) // 2
    for y in range(1, deck_height + 1):
        z = radius + 2 + deck_height - y
        for x in range(stair_start, stair_start + stair_width):
            for support in range(1, y):
                canvas.set_block(x, support, z, stone.pick("wall", x, support, z))
            canvas.set_block(x, y, z, stone.pick("masonry_stair", x, y, z,
                                                 facing="north", half="bottom"))
    return canvas


def build_outer_arcade_wall(
    bays: int = 4, bay_width: int = 5, height: int = 9, *,
    style: Literal["gothic", "cloister", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Run a vaulted walk along +X between a slit wall (z=0) and court arches (z=6).

    The paving is at y=0 and the ridge at height-1. Paste the next run at
    x=bays*bay_width to share the last pier. Both ends open onto the aisle.
    """
    _dimension("bays", bays, 1)
    _dimension("bay_width", bay_width, 4)
    _dimension("height", height, 7)
    if style not in ("gothic", "cloister", "elven"):
        raise ValueError("style must be 'gothic', 'cloister' or 'elven'")
    materials = _carving_materials("medieval" if style == "cloister" else style, palette, seed)
    canvas = VoxelCanvas()
    crown = height - 2
    spring = max(3, crown - (3 if style == "cloister" else 4))
    half_span = bay_width // 2
    roof = "eave" if style == "elven" else "roof"

    def arch_level(inset: int, half: int) -> int:
        t = inset / half
        if style == "cloister":
            level = spring + round((crown - spring) * math.sqrt(t * (2 - t)))
            return min(crown - 1, level) if inset < half else crown
        if style == "gothic":
            lift = math.sqrt(t * (4 - t) / 3)
        else:
            lift = (t + 1 + (2 * t - 1) ** 3) / 3
        return spring + math.floor((crown - spring) * lift)

    transverse = [arch_level(min(z, 6 - z), 3) for z in range(7)]
    for x in range(bays * bay_width + 1):
        offset = x % bay_width
        inset = min(offset, bay_width - offset)
        arch = arch_level(inset, half_span)
        for z in range(7):
            floor_role = "plinth_cap" if inset == 0 else "floor"
            canvas.set_block(x, 0, z, materials.pick(floor_role, x, 0, z))
            depth_inset = min(z, 6 - z)
            # Intersect two barrel-shaped voids to form groins. The cloister
            # keeps a longitudinal barrel behind its rounded court arcade.
            level = transverse[z] if style == "cloister" else max(arch, transverse[z])
            diagonal = abs(3 * inset - half_span * depth_inset) <= max(3, half_span) // 2
            rib = inset == 0 or (style != "cloister" and diagonal)
            if z == 0:
                bottom = 1
            elif z == 6:
                bottom = 1 if inset == 0 else arch - 1
            else:
                bottom = level - int(rib)

            for y in range(bottom, crown):
                if z == 0:
                    if offset == half_span:
                        if y in (spring - 1, spring):
                            if style == "elven":
                                canvas.set_block(x, y, z, materials.pick("window", x, y, z))
                            continue
                        if y in (spring - 2, spring + 1):
                            canvas.set_block(x, y, z, materials.pick(
                                "masonry_stair", x, y, z, facing="south",
                                half="top" if y > spring else "bottom"))
                            continue
                    if inset and y > 1:
                        canvas.set_block(x, y, z, materials.gradient("wall", "upper_wall", x, y, z, 1, crown))
                        continue
                    role = "foundation" if y == 1 else "plinth_cap"
                elif z == 6 and inset == 0:
                    if y in (1, spring):
                        role = "plinth_cap"
                    elif y > spring:
                        role = "trim"
                    elif style == "elven":
                        role = "column"
                    else:
                        canvas.set_block(x, y, z, materials.pick("masonry_wall", x, y, z, north="low"))
                        continue
                elif y == bottom and (rib or z == 6):
                    if z == 6 and inset < half_span:
                        facing = "west" if offset < half_span else "east"
                    elif z != 6 and z != 3:
                        facing = "north" if z < 3 else "south"
                    else:
                        facing = None
                    if facing:
                        canvas.set_block(x, y, z, materials.pick(
                            "masonry_stair", x, y, z, facing=facing, half="top"))
                        continue
                    role = "accent" if z == 6 else "trim"
                else:
                    role = "upper_wall"
                canvas.set_block(x, y, z, materials.pick(role, x, y, z))

            if z in (0, 6):
                canvas.set_block(x, crown, z, materials.pick("masonry_slab", x, crown, z, type="bottom"))
            else:
                # Keep the masonry web continuous beneath the weathering surface.
                canvas.set_block(x, crown, z, materials.pick("upper_wall", x, crown, z))
                y = crown + 1
                if z in (1, 5):
                    state = materials.pick(roof + "_slab", x, y, z, type="bottom")
                elif z in (2, 4):
                    state = materials.pick(roof + "_stair", x, y, z,
                                           facing="south" if z == 2 else "north", half="bottom")
                else:
                    state = materials.pick(roof, x, y, z)
                canvas.set_block(x, y, z, state)
        if inset == 0:
            # Paired wall responds carry the transverse rib down to its foot.
            for z, facing in ((1, "north"), (5, "south")):
                for y in range(1, transverse[z] - 1):
                    if y == 1:
                        state = materials.pick("plinth_cap", x, y, z)
                    elif y == transverse[z] - 2:
                        state = materials.pick("accent", x, y, z)
                    else:
                        state = materials.pick("masonry_wall", x, y, z, **{facing: "low"})
                    canvas.set_block(x, y, z, state)
            if style == "elven":
                canvas.set_block(x, spring, 5, _persistent_leaves(materials.pick("planter", x, spring, 5)))
        if offset == half_span:
            canvas.set_block(x, crown - 1, 3, materials.pick("accent", x, crown - 1, 3))
            lamp = materials.pick("light", x, crown - 2, 3)
            canvas.set_block(x, crown - 2, 3, _suspended_light(lamp))
    return canvas


def _greek_villa_gallery(c: VoxelCanvas, m: _Materials, width: int, depth: int) -> None:
    """Lay four half-pitch tile roofs and carry the inner eaves on a peristyle."""
    # An odd bay count keeps the front door and its opposite on open sightlines.
    def colonnade(length: int) -> list[int]:
        span = length - 19
        bays = 2 * (span // 8) + 1
        return [9 + round(i * span / bays) for i in range(bays + 1)]

    for inset in range(10):
        rise = min(inset, 9 - inset)
        y = 5 + rise // 2
        for x, z in _rectangle_rim(width, depth, inset):
            if inset == 9:
                c.set_block(x, 4, z, m.pick("trim", x, 4, z))
            # A full backing beneath the raised half-courses closes the roof seam.
            if rise % 2 == 0:
                role = "ridge" if rise == 4 else "roof_slab"
                if rise > 0:
                    c.set_block(x, y - 1, z, m.pick("roof", x, y - 1, z))
                c.set_block(x, y, z, m.pick(role, x, y, z))
            else:
                c.set_block(x, y, z, m.pick("roof", x, y, z))
    for along_x, length, positions in ((True, depth, colonnade(width)),
                                       (False, width, colonnade(depth))):
        for side, sign in ((9, -1), (length - 10, 1)):
            for pos in positions:
                x, z = (pos, side) if along_x else (side, pos)
                c.fill((x, 1, z), (x, 2, z), m.pick("column", x, 2, z))
                c.set_block(x, 3, z, m.pick("capital", x, 3, z))
                c.set_block(x, 4, z, m.pick("metope", x, 4, z))
                for neighbor, facing in ((-1, "east" if along_x else "south"),
                                         (1, "west" if along_x else "north")):
                    if positions[0] < pos + neighbor < positions[-1]:
                        u, v = (x + neighbor, z) if along_x else (x, z + neighbor)
                        c.set_block(u, 3, v, m.pick("masonry_stair", u, 3, v, half="top", facing=facing))
                # Three projecting wooden rafter tails meet the stone architrave.
                for offset in range(1, 4):
                    u, v = (pos, side + sign * offset) if along_x else (side + sign * offset, pos)
                    c.set_block(u, 4, v, m.pick("timber", u, 4, v, axis="z" if along_x else "x"))


def _greek_villa_rooms(c: VoxelCanvas, m: _Materials, width: int, depth: int) -> None:
    """Fit the andron, sleeping room, kitchen, stores and street vestibule."""
    cx, cz = width // 2, depth // 2
    # Dividers close the four corners so each end chamber belongs to one wing.
    for z in (6, depth - 7):
        for left in (1, width - 7):
            c.fill((left, 1, z), (left + 5, 4, z), m.pick("wall", left, 2, z))
    for x in (cx - 3, cx + 3):
        c.fill((x, 1, depth - 7), (x, 4, depth - 2), m.pick("wall", x, 2, depth - 4))

    for z in (6, depth - 7, depth - 2):
        c.fill((cx - 1, 1, z), (cx + 1, 3, z), "minecraft:air")
    for x in (6, width - 7):
        c.fill((x, 1, cz - 1), (x, 3, cz + 1), "minecraft:air")
    for x in (9, width - 10):
        c.fill((x, 1, depth - 7), (x, 2, depth - 7), "minecraft:air")

    # Mosaic lozenges lie flush with the floor of the dining room.
    for x in range(cx - 3, cx + 4):
        for z in range(2, 6):
            role = "pigment_red" if z in (2, 5) or abs(x - cx) == 3 else "floor"
            if z in (3, 4) and abs(x - cx) == 1:
                role = "mosaic"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))
    # Dining couches face two low tables, leaving the center aisle clear.
    for x in (cx - 5, cx + 5):
        for dx in (-1, 0, 1):
            c.set_block(x + dx, 1, 2, "minecraft:spruce_stairs[facing=north,half=bottom]")
        c.set_block(x, 1, 4, "minecraft:spruce_slab[type=top]")
        c.set_block(x, 2, 4, "minecraft:flower_pot")
        c.set_block(x, 4, 2, m.pick("timber", x, 4, 2, axis="z"))
        c.set_block(x, 3, 2, "minecraft:lantern[hanging=true]")
    # Paired pillow/foot states keep these beds functional after rotating the villa.
    for z in (7, depth - 10):
        c.set_block(2, 1, z, "minecraft:white_bed[facing=north,part=head,occupied=false]")
        c.set_block(2, 1, z + 1, "minecraft:white_bed[facing=north,part=foot,occupied=false]")
        c.set_block(3, 1, z, "minecraft:barrel[facing=up]")
        c.set_block(3, 2, z, "minecraft:lantern[hanging=false]")
    for z, state in ((cz - 3, "minecraft:barrel[facing=west]"),
                     (cz - 2, "minecraft:smoker[facing=west]"),
                     (cz + 2, "minecraft:water_cauldron[level=3]"),
                     (cz + 3, "minecraft:crafting_table")):
        c.set_block(width - 3, 1, z, state)
    for x in (3, width - 4):
        for dx in (0, 1):
            furnishing = "minecraft:bookshelf" if x == 3 else "minecraft:barrel[facing=north]"
            c.set_block(x + dx, 1, depth - 3, furnishing)
        c.set_block(x, 2, depth - 3, "minecraft:lantern[hanging=false]")


def build_greek_peristyle_villa(
    width: int = 31, depth: int = 29, *, palette: PaletteSpec = "marble_acropolis", seed: int = 0,
) -> VoxelCanvas:
    """Build a south-entry household around an open impluvium and covered circuit.

    The eaves fit x=0..width-1, z=0..depth-1. Enter at x=width//2 at floor
    y=0. Four room fronts sit six blocks inside the eaves, with two clear
    gallery lanes before the columns at inset nine. Only the pool liner dips
    to y=-1. Both dimensions may be even. The tiled porch peaks at y=8.
    """
    _dimension("width", width, 27)
    _dimension("depth", depth, 27)
    roles = load_palette("marble_acropolis")
    if palette != "marble_acropolis":
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    m = _Materials(roles, seed)
    c = VoxelCanvas()
    cx, cz = width // 2, depth // 2
    pool_x = max(1, min(3, (width - 23) // 2))
    pool_z = max(1, min(2, (depth - 23) // 2))
    for x in range(width):
        for z in range(depth):
            dx, dz = abs(x - cx), abs(z - cz)
            if dx <= pool_x + 1 and dz <= pool_z + 1:
                role = "trim"
                c.set_block(x, -1, z, m.pick("mosaic" if (dx + dz) % 4 == 0 else "trim", x, -1, z))
                if dx <= pool_x and dz <= pool_z:
                    role = "water"
            elif min(x, width - 1 - x, z, depth - 1 - z) == 8:
                role = "pigment_red" if (x + z) % 4 == 0 else "plinth_cap"
            else:
                role = "floor"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))

    for inset in (1, 6):
        for x, z in _rectangle_rim(width, depth, inset):
            for y in range(1, 6):
                role = "plinth_cap" if y == 1 else "trim" if y == 5 else "wall"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            # High-set slits leave quiet street walls and put attention on the court.
            if inset == 1 and ((x in (1, width - 2) and abs(z - cz) % 7 in (3, 4))
                               or (z in (1, depth - 2) and abs(x - cx) % 8 in (4, 5))):
                along_x = z in (1, depth - 2)
                pane = _glazing(m.pick("window", x, 3, z), east=along_x, west=along_x,
                                north=not along_x, south=not along_x)
                c.set_block(x, 3, z, pane)
    _greek_villa_gallery(c, m, width, depth)
    _greek_villa_rooms(c, m, width, depth)
    for x, z in ((10, 10), (width - 11, depth - 11)):
        c.set_block(x, 1, z, "minecraft:terracotta")
        c.set_block(x, 2, z, m.pick("olive_foliage", x, 2, z))

    # The shallow entrance porch stands forward of the street wall; its small
    # pediment ties back into the first roof slope and marks only the vestibule.
    front = depth - 1
    for x in (cx - 3, cx + 3):
        c.fill((x, 1, front), (x, 2, front), m.pick("column", x, 2, front))
        c.set_block(x, 3, front, m.pick("capital", x, 3, front))
    c.fill((cx - 3, 4, front), (cx + 3, 4, front), m.pick("trim", cx, 4, front))
    for x in range(cx - 4, cx + 5):
        rise = (4 - abs(x - cx)) // 2
        for z in range(front - 2, front + 1):
            c.fill((x, 5, z), (x, 5 + rise, z), m.pick("tympanum", x, 5, z))
            c.set_block(x, 6 + rise, z, m.pick("roof_slab", x, 6 + rise, z, type="bottom"))
        if abs(x - cx) in (0, 3):
            c.set_block(x, 5, front, m.pick("pigment_blue", x, 5, front))
    return c


def build_cloister(
    width: int, depth: int, *, aisle_width: int = 2, bay_width: int = 5,
    height: int = 5, palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build a covered arcade around an unpaved, open-to-sky rectangular garth.

    The outside walls bound x=0..width-1 and z=0..depth-1. There are aisle_width
    clear cells between each wall and its court-facing piers. The inner eave
    sits at y=height. The south portal aligns with a middle arcade opening.
    Paste on level ground to carry the paths into the garden.
    """
    _dimension("aisle_width", aisle_width, 1)
    _dimension("bay_width", bay_width, 4)
    _dimension("height", height, 5)
    arcade = aisle_width + 1
    _dimension("width", width, 2 * arcade + 5)
    _dimension("depth", depth, 2 * arcade + 5)
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()

    def piers(length: int) -> list[int]:
        span = length - 1 - 2 * arcade
        count = max(1, min(span // 4, round(span / bay_width)))
        return [arcade + round(i * span / count) for i in range(count + 1)]

    x_piers, z_piers = piers(width), piers(depth)
    middle_bay = (len(x_piers) - 2) // 2
    left, right = x_piers[middle_bay:middle_bay + 2]
    # The middle of a bay has either one center cell or two.
    first = (left + right + 1) // 2 - 1
    last = (left + right) // 2 + 1
    for inset in range(arcade + 1):
        run = arcade - inset
        roof_y = height + run // 2
        for x, z in _rectangle_rim(width, depth, inset):
            canvas.set_block(x, 0, z, materials.pick("floor", x, 0, z))
            on_x_wall = x in (inset, width - 1 - inset)
            on_z_wall = z in (inset, depth - 1 - inset)
            if inset == 0:
                for y in range(1, roof_y):
                    if z == depth - 1 and first <= x <= last and y < height - 1:
                        continue
                    canvas.set_block(x, y, z, materials.gradient(
                        "wall", "upper_wall", x, y, z, 0, roof_y))
            if run % 2:
                facing = ("north" if z == inset else "south")
                shape = "straight"
                if on_x_wall:
                    facing = "west" if x == inset else "east"
                    if on_z_wall:
                        same_corner = (x == inset) == (z == inset)
                        shape = "inner_right" if same_corner else "inner_left"
                state = materials.pick("roof_stair", x, roof_y, z,
                                       facing=facing, half="bottom", shape=shape)
            else:
                if run:
                    canvas.set_block(x, roof_y - 1, z, materials.pick("roof", x, roof_y - 1, z))
                state = materials.pick("roof_slab", x, roof_y, z, type="bottom")
            canvas.set_block(x, roof_y, z, state)
            if inset == arcade - 1:
                axis = "x" if on_z_wall else "z"
                canvas.set_block(x, height - 1, z, materials.pick("timber", x, height - 1, z, axis=axis))

    for along_x, positions, length in ((True, x_piers, depth), (False, z_piers, width)):
        for side, outward in ((arcade, -1), (length - 1 - arcade, 1)):
            for pos in positions:
                for offset in range(1, arcade):
                    across = side + outward * offset
                    x, z = (pos, across) if along_x else (across, pos)
                    axis = "z" if along_x else "x"
                    canvas.set_block(x, height - 1, z, materials.pick("timber", x, height - 1, z, axis=axis))
            for left, right in zip(positions, positions[1:]):
                half = (right - left) // 2
                for pos in range(left, right + 1):
                    x, z = (pos, side) if along_x else (side, pos)
                    distance = min(pos - left, right - pos)
                    shoulder = height - 1 - half + distance
                    soffit = max(3, shoulder) if distance else 1
                    for y in range(soffit, height):
                        if distance and y == shoulder and distance < half:
                            directions = ("west", "east") if along_x else ("north", "south")
                            facing = directions[0] if pos - left < right - pos else directions[1]
                            state = materials.pick("masonry_stair", x, y, z, facing=facing, half="top")
                        else:
                            role = "trim" if y == soffit or not distance else "upper_wall"
                            state = materials.pick(role, x, y, z)
                        canvas.set_block(x, y, z, state)
    return canvas


# Use the same garden circuit in standalone cloisters and abbey compounds.
build_cloister_courtyard = build_cloister


def _toward_tower_axis(x: int, z: int) -> str:
    if abs(x) >= abs(z):
        return "west" if x >= 0 else "east"
    return "north" if z >= 0 else "south"


def build_semicircular_bastion(
    radius: int = 6, height: int = 13, *, parapet: bool = True,
    palette: PaletteSpec = "castle_fortress", seed: int = 0,
) -> VoxelCanvas:
    """Project a D-shaped bastion north from a curtain wall at z=0.

    The flat back is open. Align host floors with grade y=0, the slit gallery
    at max(3,height//2-2), or the fighting deck at height-1. Open the host
    parapet opposite x=-1..1. A ladder in the west return joins all three.
    Radius includes the battered foot and cornice. The optional curved
    parapet rises two courses above the deck, leaving the chord unobstructed.
    """
    _dimension("radius", radius, 4)
    _dimension("height", height, 8)
    if type(parapet) is not bool:
        raise ValueError("parapet must be a boolean")
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    outer, outer_interior = _tower_section(radius, False)
    shaft, shaft_interior = _tower_section(radius - 1, False)
    # Erode the complete disk first: clipping it first would wall off the chord.
    footprint = {(x, z) for x, z in outer if z <= 0}
    arc = footprint - outer_interior
    wall = {(x, z) for x, z in shaft - shaft_interior if z <= 0}
    overhang = footprint - shaft
    gallery_y = max(3, height // 2 - 2)
    slit_y = height // 2
    deck_y = height - 1

    # Squares pierced by the three sight lines from the gallery centre.
    # The oblique rays cross the inner reveal as well as the outer cheek.
    def sight_line(x: int, z: int) -> bool:
        return z < 0 and (x == 0 or abs(abs(x) + 2 * z) <= 1)

    for x, z in footprint:
        canvas.set_block(x, 0, z, materials.pick("foundation", x, 0, z))
        role = "plinth_cap" if (x, z) in arc else "floor"
        canvas.set_block(x, deck_y, z, materials.pick(role, x, deck_y, z))
    for x, z in shaft_interior:
        if z <= 0:
            canvas.set_block(x, gallery_y, z, materials.pick("floor", x, gallery_y, z))

    for x, z in wall:
        opening = sight_line(x, z)
        for y in range(1, deck_y):
            if opening and slit_y <= y <= slit_y + 1:
                continue
            if y == 1:
                state = materials.pick("foundation", x, y, z)
            elif y == gallery_y or (opening and y == slit_y - 1):
                state = materials.pick("plinth_cap", x, y, z)
            elif y == deck_y - 1 or (opening and y == slit_y + 2):
                state = materials.pick("trim", x, y, z)
            else:
                state = materials.gradient("wall", "upper_wall", x, y, z, 1, deck_y)
            canvas.set_block(x, y, z, state)

    # Count bays by arc length; both returns and the nose get a merlon and corbel.
    quarter_bays = max(1, round(math.pi * radius / 8))

    def merlon(x: int, z: int) -> bool:
        bay = math.atan2(abs(x), -z) * quarter_bays / (math.pi / 2)
        return abs(bay - round(bay)) <= 0.25

    for x, z in overhang:
        facing = _toward_tower_axis(x, z)
        canvas.set_block(x, 1, z, materials.pick(
            "masonry_stair", x, 1, z, facing=facing, half="bottom", shape="straight"))
        if merlon(x, z) and not (deck_y - 2 <= slit_y + 1 and sight_line(x, z)):
            canvas.set_block(x, deck_y - 2, z, materials.pick(
                "masonry_stair", x, deck_y - 2, z, facing=facing, half="top", shape="straight"))
        canvas.set_block(x, deck_y - 1, z, materials.pick("trim", x, deck_y - 1, z))
    if parapet:
        for x, z in arc:
            canvas.set_block(x, height, z, materials.pick("upper_wall", x, height, z))
            if merlon(x, z):
                canvas.set_block(x, height + 1, z, materials.pick("plinth_cap", x, height + 1, z))

    # Mount on an intact west jamb, clear of the three views. The smallest
    # chamber has room for the rungs only at the end of the open chord.
    seats = ((x, z) for x, z in shaft_interior if x < 0 and z < 0
             and (x - 1, z) in wall and not sight_line(x, z) and not sight_line(x - 1, z))
    ladder_x, ladder_z = min(seats, key=lambda p: (p[0], -p[1]), default=(2 - radius, 0))
    canvas.fill((ladder_x, 1, ladder_z), (ladder_x, deck_y, ladder_z),
                "minecraft:ladder[facing=east,waterlogged=false]")
    return canvas


def build_round_tower(
    radius: int, height: int, *, shape: Literal["round", "cylindrical", "octagonal"] = "round",
    roof_height: int | None = None, roof_style: Literal["conical", "spire"] = "conical",
    palette: PaletteSpec = "castle_fortress", seed: int = 0,
) -> VoxelCanvas:
    """Build a hollow tower centered on x=z=0 with a solid floor at y=0.

    Radius includes the plinth and crown. The shaft is one block narrower.
    A +Z doorway and cardinal arrow slits pierce the complete shell. The
    roof starts at y=height and its finial stands at y=height+roof_height.
    Shape accepts round/cylindrical and octagonal, the cap conical or spire.
    """
    _dimension("radius", radius, 3)
    _dimension("height", height, 8)
    if shape not in ("round", "cylindrical", "octagonal"):
        raise ValueError(f"Unknown tower shape {shape!r}")
    if roof_style not in ("conical", "spire"):
        raise ValueError(f"Unknown tower roof style {roof_style!r}")
    if roof_height is None:
        roof_height = radius + 2 if roof_style == "conical" else 2 * radius
    _dimension("roof_height", roof_height, 2)
    octagonal = shape == "octagonal"
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    outer, outer_interior = _tower_section(radius, octagonal)
    barrel, interior = _tower_section(radius - 1, octagonal)
    rim = barrel - interior
    flare = outer - interior
    for x, z in outer:
        canvas.set_block(x, 0, z, materials.pick("foundation", x, 0, z))
    for x, z in flare:
        if x == 0 and z > 0:
            continue
        if (x, z) in barrel:
            state = materials.pick("foundation", x, 1, z)
        else:
            state = materials.pick("masonry_stair", x, 1, z,
                                   facing=_toward_tower_axis(x, z), half="bottom")
        canvas.set_block(x, 1, z, state)

    slit_y = height // 2
    for y in range(2, height - 2):
        for x, z in rim:
            front = x == 0 and z > 0
            if front and y <= 3:
                continue
            if (slit_y <= y <= slit_y + 1 and (x == 0 or z == 0)
                    and not (front and slit_y <= 4)):
                continue
            state = materials.gradient("wall", "upper_wall", x, y, z, 1, height - 2)
            canvas.set_block(x, y, z, state)

    # Carry the portal to the outer face of the plinth, with dressed jambs
    # and a lintel over the three clear blocks of the entrance.
    for x in (-1, 1):
        for y in range(1, 4):
            canvas.set_block(x, y, radius, materials.pick("trim", x, y, radius))
    for x in range(-1, 2):
        canvas.set_block(x, 4, radius, materials.pick("trim", x, 4, radius))

    # Separate brackets leave visible recesses under the broad continuous crown.
    bracket_count = 8 * max(1, (radius + 2) // 5)
    bracket_angle = 2 * math.pi / bracket_count
    for x, z in outer - barrel:
        angle = math.atan2(z, x)
        from_bracket = abs((angle + bracket_angle / 2) % bracket_angle - bracket_angle / 2)
        if radius * from_bracket <= 0.65:
            if height - 3 in (slit_y, slit_y + 1) and (x == 0 or z == 0):
                continue
            canvas.set_block(x, height - 3, z, materials.pick(
                "masonry_stair", x, height - 3, z, facing=_toward_tower_axis(x, z), half="top"))
    for x, z in flare:
        canvas.set_block(x, height - 2, z, materials.pick("trim", x, height - 2, z))
        canvas.set_block(x, height - 1, z, materials.pick("upper_wall", x, height - 1, z))

    # Each roof course extends inward to support the next. Reuse sections
    # on vertical stretches and retain only the two adjacent sections.
    course, course_interior = outer, outer_interior
    course_radius = radius
    exponent = 1.0 if roof_style == "conical" else 1.65
    for level in range(roof_height):
        remaining = 1 - (level + 1) / roof_height
        next_radius = math.floor(radius * remaining ** exponent + 0.5)
        next_course, next_interior = course, course_interior
        if next_radius != course_radius:
            next_course, next_interior = _tower_section(next_radius, octagonal)
        y = height + level
        for x, z in course - next_interior:
            if level == 0 and (x, z) not in course_interior:
                state = materials.pick("roof_stair", x, y, z,
                                       facing=_toward_tower_axis(x, z), half="bottom")
            else:
                state = materials.pick("roof", x, y, z)
            canvas.set_block(x, y, z, state)
        course, course_interior, course_radius = next_course, next_interior, next_radius
    tip = height + roof_height
    canvas.set_block(0, tip, 0, materials.pick("finial", 0, tip, 0))
    return canvas


def _overlook_canopy(canvas: VoxelCanvas, width: int, depth: int,
                     style: str, materials: _Materials) -> None:
    """Cover the open deck with transverse ribs and a stepped, hollow vault."""
    half = (width - 1) // 2
    spring = 4
    rise = max(2, min(12, round(half * {"gothic": 0.9, "medieval": 0.55, "elven": 1.05}[style])))
    heights = []
    for inset in range(half + 1):
        t = inset / half
        if style == "medieval":
            arc = math.sqrt(t * (2 - t))  # Low, segmental cruck roof.
        elif style == "elven":
            arc = t + 0.14 * math.sin(math.tau * t)  # Roll the haunch into an ogee tip.
        else:
            arc = math.sqrt(t * (4 - t) / 3)  # Two-centred lancet.
        course = round(rise * arc)
        if inset < half and style == "gothic":
            course = min(rise - 1, course)  # Keep the keystone proud after quantization.
        heights.append(spring + course)

    span = depth - 3
    bays = math.ceil(span / 9)
    frames = {1 + round(span * i / bays) for i in range(bays + 1)}
    stair = "wood_stair" if style == "medieval" else "masonry_stair"
    post_role = {"gothic": "masonry_wall", "medieval": "timber", "elven": "column"}[style]
    for z in range(1, depth - 1):
        for x in range(width):
            inset = min(x, width - 1 - x)
            low, high = heights[max(0, inset - 1)], heights[inset]
            outward = "west" if x < width // 2 else "east"
            inward = "east" if outward == "west" else "west"
            if z in frames:
                if inset == 0:
                    foot_role = "timber" if style == "medieval" else "plinth_cap"
                    canvas.set_block(x, 1, z, materials.pick(foot_role, x, 1, z))
                    for y in range(2, spring):
                        canvas.set_block(x, y, z, materials.pick(post_role, x, y, z))
                # Carry one course across each change of slope. The timber or
                # carved soffit stands one course proud of the roof between ribs.
                for y in range(low, high + 1):
                    if y == low and high > low:
                        state = materials.pick(stair, x, y, z, half="top", facing=outward)
                    elif style == "medieval":
                        state = _with_beam_axis(materials.pick("timber", x, y, z),
                                                "y" if high > low else "x")
                    else:
                        state = materials.pick("accent" if inset == half else "trim", x, y, z)
                    canvas.set_block(x, y, z, state)
            else:
                for y in range(low + 1, high + 1):
                    canvas.set_block(x, y, z, materials.pick("roof", x, y, z))
            top = high + 1
            if inset < half and heights[inset + 1] > high:
                cap = materials.pick("roof_stair", x, top, z, half="bottom", facing=inward)
            else:
                cap = materials.pick("roof_slab", x, top, z, type="bottom")
            canvas.set_block(x, top, z, cap)


def build_scenic_overlook(
    width: int = 13, depth: int = 9, drop: int = 8, *,
    style: Literal["gothic", "medieval", "elven"] = "gothic", canopy: bool = False,
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Project a three-sided viewing terrace south from a cliff or curtain wall.

    Butt the open z=0 edge against the host with its floor flush at y=0. The
    deck occupies x=0..width-1 and z=0..depth-1. Its exposed corner lamps
    stand at y=2. The corbels run from y=-drop at the host to y=-1 at the
    outer beam. Optional arched ribs spring at y=4 inside the two end rows.
    """
    _dimension("width", width, 7)
    _dimension("depth", depth, 5)
    _dimension("drop", drop, 3)
    if style not in ("gothic", "medieval", "elven"):
        raise ValueError("style must be 'gothic', 'medieval' or 'elven'")
    if type(canopy) is not bool:
        raise ValueError("canopy must be a boolean")
    materials = _carving_materials(style, palette, seed)
    if style == "medieval" and "railing" not in materials.roles:
        materials.roles["railing"] = {load_fittings("medieval_half_timber")["railing"]: 1}
    if style == "elven" and canopy:
        # The Rivendell roof mixes copper and dark prismarine. Use the
        # surviving natural choices for the canopy, including borrowed roofs.
        for role in ("roof", "roof_stair", "roof_slab"):
            materials.roles[role] = {s: w for s, w in materials.roles[role].items()
                                     if _elven_carving_state(role, s)}
    canvas = VoxelCanvas()
    east, south = width - 1, depth - 1
    timber = style == "medieval"
    for x in range(width):
        for z in range(depth):
            rim = x in (0, east) or z == south
            role = "floor"
            if rim:
                role = "timber" if timber else "trim"
            elif x in (1, east - 1) or z == south - 1:
                role = "wall" if timber else "plinth_cap"
            state = materials.pick(role, x, 0, z)
            if timber and rim:
                state = _with_beam_axis(state, "x" if z == south else "z")
            canvas.set_block(x, 0, z, state)

    bays = math.ceil((width - 3) / 6)
    supports = {1 + round(i * (width - 3) / bays) for i in range(bays + 1)}
    for x in supports:
        last = 0
        for course in range(drop):
            y = course - drop
            t = course / (drop - 1)
            reach = round(south * (t if timber else t ** 1.5))
            root = materials.pick("timber" if timber else "foundation", x, y, 0)
            canvas.set_block(x, y, 0, root)
            for z in range(last, reach + 1):
                if z == reach and reach > last:
                    role = "wood_stair" if timber else "masonry_stair"
                    state = materials.pick(role, x, y, z, facing="north", half="top")
                elif timber:
                    state = _with_beam_axis(materials.pick("timber", x, y, z), "z")
                else:
                    state = materials.pick("trim" if z else "foundation", x, y, z)
                canvas.set_block(x, y, z, state)
            last = reach
        for z in range(depth):
            beam = materials.pick("timber" if timber else "plinth_cap", x, -1, z)
            canvas.set_block(x, -1, z, _with_beam_axis(beam, "z"))
    for x in range(width):
        if timber:
            fascia = _with_beam_axis(materials.pick("timber", x, -1, south), "x")
        elif x in supports:
            fascia = materials.pick("accent", x, -1, south)
        else:
            fascia = materials.pick("masonry_slab", x, -1, south, type="top")
        canvas.set_block(x, -1, south, fascia)

    rail = {(x, south) for x in range(width)} | {(x, z) for x in (0, east) for z in range(depth)}
    for x, z in rail:
        corner = x in (0, east) and z in (0, south)
        side_post = x in (0, east) and min(z, south - z) % 4 == 0
        if corner or side_post or (z == south and x in supports):
            role = "timber" if timber else "accent"
            state = materials.pick(role, x, 1, z)
        else:
            wall = style == "gothic"
            joined, open_end = ("low", "none") if wall else ("true", "false")
            arms = {direction: joined if neighbor in rail else open_end for direction, neighbor in (
                        ("north", (x, z - 1)), ("south", (x, z + 1)),
                        ("west", (x - 1, z)), ("east", (x + 1, z)))}
            if wall:
                state = materials.pick("masonry_wall", x, 1, z, up="false", **arms)
            else:
                state = materials.pick("railing", x, 1, z, **arms)
        canvas.set_block(x, 1, z, state)
    for x in (0, east):
        lamp = materials.pick("light", x, 2, south)
        block = parse_blockstate(lamp)[0]
        if block in ("minecraft:lantern", "minecraft:soul_lantern"):
            lamp = with_properties(lamp, hanging="false")
        elif block == "minecraft:end_rod":
            lamp = with_properties(lamp, facing="up")
        canvas.set_block(x, 2, south, lamp)
    if canopy:
        _overlook_canopy(canvas, width, depth, style, materials)
    return canvas


def _processional_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    if style == "elven":
        return _harbor_materials(style, palette, seed)
    if style == "gothic":
        return _carving_materials(style, palette, seed)
    raise ValueError("style must be 'gothic' or 'elven'")


def _processional_pier(c: VoxelCanvas, m: _Materials, x: int, z: int, height: int,
                       inward: int, style: str, terminal: bool, index: int) -> None:
    """Clustered shaft, carved capital, road-facing brazier and heraldic cloth."""
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            reach = abs(dx) + abs(dz)
            if reach <= 3:
                c.set_block(x + dx, 1, z + dz, m.pick("plinth_cap", x + dx, 1, z + dz))
            if reach <= 2 and max(abs(dx), abs(dz)) <= 1:
                c.set_block(x + dx, 2, z + dz, m.pick("accent", x + dx, 2, z + dz))
                c.set_block(x + dx, height, z + dz, m.pick("trim", x + dx, height, z + dz))

    shaft = "column" if "column" in m.roles else "upper_wall"
    c.fill((x, 3, z), (x, height - 1, z), m.pick(shaft, x, 3, z))
    for dx, dz, toward in ((1, 0, "west"), (-1, 0, "east"),
                            (0, 1, "north"), (0, -1, "south")):
        u, v = x + dx, z + dz
        for y in range(3, height):
            if y == height - 2:
                state = m.pick("accent", u, y, v)
            elif y == height - 1:
                state = m.pick("masonry_stair", u, y, v, facing=toward, half="top",
                               shape="straight")
            else:
                state = m.pick("masonry_wall", u, y, v, up="true", **{toward: "low"})
            c.set_block(u, y, v, state)
        # Splayed stone leaves under the projecting abacus.
        c.set_block(x + 2 * dx, height, z + 2 * dz, m.pick(
            "masonry_stair", x, height, z, facing=toward, half="top", shape="straight"))
    facing = "west" if inward == 1 else "east"
    c.set_block(x + inward, 3, z, m.pick("trim", x, 3, z))
    c.set_block(x + 2 * inward, 3, z, m.pick(
        "masonry_stair", x, 3, z, facing=facing, half="top", shape="straight"))
    lamp_x = x + 2 * inward
    if style == "elven":
        _retaining_post_light(c, m, lamp_x, 4, z)
    else:
        c.set_block(lamp_x, 4, z, "minecraft:campfire[facing=north,lit=true,signal_fire=false]")
    hues = ("cyan", "green") if style == "elven" else ("red", "purple")
    cloth = f"minecraft:{hues[index % 2]}_wool"
    motif = "minecraft:white_wool" if style == "elven" else "minecraft:yellow_wool"
    for dz in (-1, 1):
        bracket, front = height - 3, z + 2 * dz
        c.set_block(x, bracket, z + dz, m.pick("accent", x, bracket, z + dz))
        for dx in (-1, 0, 1):
            c.set_block(x + dx, bracket, front, m.pick(
                "masonry_slab", x + dx, bracket, front, type="bottom"))
            c.set_block(x + dx, bracket - 1, front, cloth)
            c.set_block(x + dx, bracket - 2, front, cloth if dx else motif)
            if dx:
                c.set_block(x + dx, bracket - 3, front, cloth)
    c.set_block(x, height + 3, z, m.pick("accent", x, height + 3, z))
    c.set_block(x, height + 4, z, m.pick("masonry_wall", x, height + 4, z, up="true"))
    if terminal:
        _retaining_post_light(c, m, x, height + 5, z)


def build_colossal_colonnade_avenue(
    width: int = 27, length: int = 65, *, bay_spacing: int = 9, column_height: int = 14,
    median: Literal["pool", "carpet"] = "pool", style: Literal["gothic", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """A level +Z approach lined with tall arcades and a pair of dry processional lanes.

    Thresholds occupy Z=0 and length-1 with paving at Y=0, X=0..width-1.
    The pool has a liner at Y=-1 and paved crossings. X=5..6 and the mirrored
    eastern lane stay open along the entire length in either median treatment.
    """
    _dimension("width", width, 21)
    _dimension("length", length, 19)
    _dimension("bay_spacing", bay_spacing, 7)
    _dimension("column_height", column_height, 9)
    if median not in ("pool", "carpet"):
        raise ValueError("median must be 'pool' or 'carpet'")
    m = _processional_materials(style, palette, seed)
    c = VoxelCanvas()
    # Equally distribute the remainder across the bays to keep both end piers whole.
    span = length - 5
    bays = min(span // 7, max(2, round(span / bay_spacing)))
    posts = [2 + round(i * span / bays) for i in range(bays + 1)]
    pools = max(1, (bays + 1) // 2)
    crossings = [2 + round(i * span / pools) for i in range(pools + 1)]
    near_crossing = {p + dz: abs(dz) for p in crossings for dz in range(-2, 3)}
    half_pool = min(4, 1 + (width - 19) // 4)
    left, right = (width - 1) // 2 - half_pool, width // 2 + half_pool
    for z in range(length):
        crossing = near_crossing.get(z, 3)
        inside = posts[0] < z < posts[-1] and crossing >= 2
        clip = int(crossing == 2)
        for x in range(width):
            edge = min(x, width - 1 - x)
            if median == "pool" and inside and left + clip <= x <= right - clip:
                liner = m.pick("foundation", x, -1, z)
                if x in (left + 1, right - 1) and z % 9 == 4:
                    liner = "minecraft:sea_lantern"
                c.set_block(x, -1, z, liner)
                c.set_block(x, 0, z, "minecraft:water[level=0]")
                continue
            if x in (left - 1, right + 1) or (crossing == 1 and left <= x <= right):
                role = "accent" if crossing == 0 else "trim"
            elif edge in (0, 4) or crossing == 0:
                role = "plinth_cap"
            else:
                role = "floor"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))
            if median == "carpet" and 1 < z < length - 2 and left <= x <= right:
                border = x in (left, right) or (crossing == 0 and left < x < right)
                dark, pale = ("cyan", "white") if style == "elven" else ("red", "yellow")
                c.set_block(x, 1, z, f"minecraft:{pale if border else dark}_carpet")

    for x, inward in ((2, 1), (width - 3, -1)):
        for index, z in enumerate(posts):
            _processional_pier(c, m, x, z, column_height, inward, style,
                               index in (0, bays), index)
        for start, end in zip(posts, posts[1:]):
            for z in range(start, end + 1):
                # The lower moulding rises from each capital to a pointed keystone.
                offset = min(z - start, end - z)
                fraction = 2 * offset / (end - start)
                arch = column_height - 2 + round(3 * fraction ** 0.8)
                for y in range(arch, column_height + 3):
                    role = "accent" if abs(start + end - 2 * z) <= 1 else "upper_wall"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
                c.set_block(x + inward, arch, z,
                            m.pick("masonry_slab", x, arch, z, type="top"))
                for u in (x - 1, x + 1):
                    c.set_block(u, column_height + 2, z,
                                m.pick("masonry_slab", u, column_height + 2, z, type="bottom"))
    return c


def _grand_stair_relief(c: VoxelCanvas, m: _Materials, width: int,
                        profile: list[tuple[int, bool]], newels: set[int]) -> None:
    """Recess a blind arch into the high retaining bays between paired lamp posts."""
    piers = sorted(newels)
    for start, end in zip(piers, piers[1:]):
        if profile[start][0] < 3 or end - start < 5:
            continue
        spring = max(2, profile[start][0] // 2 - 1)
        radius = (end - start - 2) / 2
        for z in range(start + 1, end):
            u = (z - (start + end) / 2) / radius
            arch = spring + round(min(radius, 4) * math.sqrt(max(0, 1 - u * u)))
            head = min(arch, profile[z][0] - 2)
            for face, backing in ((0, 1), (width - 1, width - 2)):
                if head < 2:
                    continue
                c.set_block(backing, 1, z, m.pick("foundation", backing, 1, z))
                for y in range(2, head + 1):
                    c.set_block(backing, y, z, m.pick("foundation", backing, y, z))
                    c.set_block(face, y, z, "minecraft:air")
                keystone = abs(2 * z - end - start) <= 1
                c.set_block(face, head + 1, z,
                            m.pick("accent" if keystone else "trim", face, head + 1, z))


def build_monumental_grand_staircase(
    width: int = 25, rise: int = 12, *, flight_rise: int = 4, landing_depth: int = 4,
    cascades: bool = True, style: Literal["gothic", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Broad south-rising stair flights between level terraces, with an open skyline.

    The entrance is at Z=0, floor Y=0. The exit floor is Y=rise. Each flight
    has at most flight_rise steps. Both ends and every break get landing_depth
    level rows, giving rise + (ceil(rise/flight_rise)+1)*landing_depth rows.
    X=3..width-4 stays open. The optional side rills have beds down to Y=-1.
    """
    _dimension("width", width, 13)
    _dimension("rise", rise, 2)
    _dimension("flight_rise", flight_rise, 1)
    _dimension("landing_depth", landing_depth, 2)
    if type(cascades) is not bool:
        raise ValueError("cascades must be a boolean")
    m = _processional_materials(style, palette, seed)
    c = VoxelCanvas()
    profile = [(0, False)] * landing_depth
    newels = {landing_depth // 2}
    for y in range(1, rise + 1):
        profile.append((y, True))
        if y % flight_rise == 0 or y == rise:
            newels.add(len(profile) + landing_depth // 2)
            profile.extend([(y, False)] * landing_depth)
    end = len(profile) - 1
    landing_inlay = {center + offset: abs(offset) for center in newels
                     for offset in range(-(landing_depth // 2), landing_depth // 2 + 1)}
    for z, (deck, step) in enumerate(profile):
        for x in range(width):
            edge = min(x, width - 1 - x)
            if (z == end or edge == 0) and deck > 0:
                # Retaining face and solid rear abutment enclose a hollow undercroft.
                for y in range(deck):
                    role = "foundation" if y < 2 else "wall"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
            if deck > 0:
                c.set_block(x, deck - 1, z, m.pick("foundation", x, deck - 1, z))
            if edge == 1 and cascades and 0 < z < end:
                c.set_block(x, deck - 1, z, m.pick("trim", x, deck - 1, z))
                drop = profile[z + 1][0] > deck
                c.set_block(x, deck, z, f"minecraft:water[level={8 if drop else 0}]")
                if drop:
                    c.set_block(x, deck + 1, z, "minecraft:water[level=1]")
                continue
            if step and edge >= 3:
                state = m.pick("masonry_stair", x, deck, z, facing="south",
                               half="bottom", shape="straight")
            else:
                across = min(abs(x - (width - 1) // 2), abs(x - width // 2))
                diamond = across + landing_inlay.get(z, landing_depth + 1)
                if not step and diamond == min(landing_depth // 2, 3):
                    role = "accent"
                elif edge == 3 or (not step and z in newels):
                    role = "trim"
                else:
                    role = "plinth_cap"
                state = m.pick(role, x, deck, z)
            c.set_block(x, deck, z, state)
            if edge == 0 or edge == 2 or (edge == 1 and z in (0, end)):
                # Full blocks contain the falling water even at the high side of a tread.
                c.set_block(x, deck + 1, z, m.pick("trim", x, deck + 1, z))
            if edge == 2 and z in newels:
                c.set_block(x, deck + 2, z, m.pick("accent", x, deck + 2, z))
                c.set_block(x, deck + 3, z, m.pick("masonry_wall", x, deck + 3, z, up="true"))
                if style == "elven":
                    _retaining_post_light(c, m, x, deck + 4, z)
                else:
                    c.set_block(x, deck + 4, z, "minecraft:torch")
            elif edge == 0:
                c.set_block(x, deck + 2, z, m.pick(
                    "masonry_wall", x, deck + 2, z, west="none", east="none", up="true",
                    north="low" if z else "none", south="low" if z < end else "none"))
    _grand_stair_relief(c, m, width, profile, newels)
    return c


def build_plaza_fountain(
    radius: int = 5, *, paving_width: int = 3,
    palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build an octagonal source pool with four carved spillways and a paved apron.

    The basin is centered at x=z=0. Its outer rim lies at radius, the street
    connections at radius+paving_width. Paste the y=0 paving flush with the
    street. The pool sits at y=1 and the upper bowl's source at (0,4,0).
    """
    _dimension("radius", radius, 3)
    _dimension("paving_width", paving_width, 1)
    stone = _Materials(palette, seed)
    canvas = VoxelCanvas()
    basin, pool = _tower_section(radius, True)
    rim = basin - pool
    if paving_width == 1:
        # Wrap each step of the diagonal rim. Two concentric rounded outlines
        # can leave neighboring paving stones touching only at their corners.
        paving = basin | {(x + dx, z + dz) for x, z in rim
                          for dx in (-1, 0, 1) for dz in (-1, 0, 1)}
        paving_interior = basin
    else:
        paving, paving_interior = _tower_section(radius + paving_width, True)

    # Sample weathering in a single octant so the eight inlaid rays match.
    for x, z in paving:
        minor, major = sorted((abs(x), abs(z)))
        ray = minor == 0 or minor == major
        border = (x, z) not in paving_interior
        role = "plinth_cap"
        if border and ray:
            role = "accent"
        elif border or ray:
            role = "foundation"
        canvas.set_block(x, 0, z, stone.pick(role, minor, 0, major))

    source = "minecraft:water[level=0]"
    for x, z in pool:
        canvas.set_block(x, 1, z, source)
    for x, z in rim:
        minor, major = sorted((abs(x), abs(z)))
        role = "accent" if minor == 0 or minor == major else "plinth_cap"
        canvas.set_block(x, 1, z, stone.pick(role, minor, 1, major))
        canvas.set_block(x, 2, z, stone.pick("masonry_slab", minor, 2, major, type="bottom"))

    # Inverted corbels carry a square bowl on the central pedestal. Its four
    # solid corners channel the water over the open sides into the bath.
    for y, role in ((1, "foundation"), (2, "accent"), (3, "plinth_cap")):
        canvas.set_block(0, y, 0, stone.pick(role, 0, y, 0))
    canvas.set_block(0, 4, 0, source)
    for x in (-1, 1):
        for z in (-1, 1):
            canvas.set_block(x, 3, z, stone.pick("masonry_slab", 1, 3, 1, type="top"))
            canvas.set_block(x, 4, z, stone.pick("accent", 1, 4, 1))
    for x, z in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        canvas.set_block(x, 2, z, stone.pick("masonry_stair", 0, 2, 1,
                                             facing=_toward_tower_axis(x, z), half="top"))
        canvas.set_block(x, 3, z, stone.pick("plinth_cap", 0, 3, 1))
        canvas.set_block(x, 4, z, "minecraft:water[level=1]")
        canvas.set_block(2 * x, 4, 2 * z, "minecraft:water[level=2]")
        for y in (2, 3):
            canvas.set_block(2 * x, y, 2 * z, "minecraft:water[level=8]")
    return canvas


def build_forked_bough(
    rise: int = 8, reach: int = 4, spread: int = 3, *, leaf_radius: int = 2,
    timber: str = "minecraft:oak_log", leaves: str = "minecraft:azalea_leaves",
) -> VoxelCanvas:
    """Grow from (0,0,0) to wood bearings at (reach,rise,+/-spread).

    The root bends back toward -X by min(2, reach//2) cells halfway up.
    A leaf radius of zero exposes the bearings for an eave at y=rise+1.
    Otherwise each tip carries a separate low crown, reaching y=rise+1.
    """
    _dimension("rise", rise, 4)
    _dimension("reach", reach, 2)
    _dimension("spread", spread, 1)
    _dimension("leaf_radius", leaf_radius, 0)
    if leaf_radius >= spread:
        raise ValueError("leaf_radius must be smaller than spread to separate the two crowns")

    canvas = VoxelCanvas()
    upright, along_x, along_z = (with_properties(timber, axis=axis) for axis in "yxz")
    fork_y = rise // 2
    inset = min(2, reach // 2)
    x, z = 0, 0
    for y in range(rise + 1):
        if y <= fork_y:
            next_x = -round(inset * y / fork_y)
            next_z = 0
        else:
            fraction = (y - fork_y) / (rise - fork_y)
            next_x = -inset + round((reach + inset) * fraction ** 1.5)
            next_z = max(1, round(spread * fraction))
        for side in (-1, 1):
            # Take one axis at a time so even long, shallow forks share faces.
            canvas.set_block(x, y, side * z, upright)
            dx = 1 if next_x >= x else -1
            for branch_x in range(x + dx, next_x + dx, dx):
                canvas.set_block(branch_x, y, side * z, along_x)
            for branch_z in range(z + 1, next_z + 1):
                canvas.set_block(next_x, y, side * branch_z, along_z)
        x, z = next_x, next_z

    if leaf_radius:
        foliage = with_properties(leaves, persistent="true")
        for tip_z in (-spread, spread):
            for dx in range(-leaf_radius, leaf_radius + 1):
                for dz in range(-leaf_radius + abs(dx), leaf_radius - abs(dx) + 1):
                    point = (reach + dx, rise, tip_z + dz)
                    if point not in canvas.blocks:
                        canvas.set_block(*point, foliage)
                    if abs(dx) + abs(dz) < leaf_radius:
                        canvas.set_block(point[0], rise + 1, point[2], foliage)
    return canvas


def build_draped_eave(
    width: int, *, drops: tuple[int, ...] | list[int] = (3, 1, 0, 2, 4, 1),
    clear_span: tuple[int, int] | list[int] | None = None,
    timber: str = "minecraft:pale_oak_log", leaves: str = "minecraft:pale_oak_leaves",
) -> VoxelCanvas:
    """Mount the X-running log at y=z=0. Persistent leaves project one block south.

    Moss lengths repeat from the left edge. Zero leaves a gap and an inclusive
    clear_span omits every strand below the beam over an entrance.
    """
    _dimension("width", width, 1)
    if (not isinstance(drops, (list, tuple)) or not drops
            or any(type(drop) is not int or drop < 0 for drop in drops)):
        raise ValueError("drops must be a nonempty sequence of nonnegative integer lengths")
    if clear_span is not None and (
        not isinstance(clear_span, (list, tuple)) or len(clear_span) != 2
        or any(type(x) is not int for x in clear_span)
        or not 0 <= clear_span[0] <= clear_span[1] < width
    ):
        raise ValueError("clear_span must be an inclusive pair of columns inside the eave")

    leaf_name, leaf_props = parse_blockstate(leaves)
    foliage = format_blockstate(leaf_name, {"waterlogged": "false"} | leaf_props
                                | {"distance": "1", "persistent": "true"})
    canvas = VoxelCanvas()
    canvas.fill((0, 0, 0), (width - 1, 0, 0), with_properties(timber, axis="x"))
    canvas.fill((0, 0, 1), (width - 1, 0, 1), foliage)
    for x in range(width):
        if clear_span is not None and clear_span[0] <= x <= clear_span[1]:
            continue
        length = drops[x % len(drops)]
        for level in range(1, length + 1):
            tip = "true" if level == length else "false"
            canvas.set_block(x, -level, 1, f"minecraft:pale_hanging_moss[tip={tip}]")
    return canvas


def build_flower_box(
    width: int, *, flowers: str | tuple[str, ...] | list[str] = ("minecraft:sweet_berry_bush[age=3]",),
    substrate: str = "minecraft:coarse_dirt", shutter: str = "minecraft:spruce_trapdoor",
) -> VoxelCanvas:
    """Lay soil from x=0 to width-1 at y=z=0 against a wall at z=-1.

    One-block plants repeat along the soil. Open trapdoors hug its front and ends.
    Choose a substrate that supports the supplied plants.
    """
    _dimension("width", width, 1)
    if isinstance(flowers, str):
        flowers = (flowers,)
    if not isinstance(flowers, (tuple, list)) or not flowers:
        raise ValueError("flowers must be a blockstate or a nonempty sequence of blockstates")
    frame, props = parse_blockstate(shutter)
    panel = {"half": "bottom", "powered": "false", "waterlogged": "false"} | props | {"open": "true"}
    canvas = VoxelCanvas()
    canvas.fill((0, 0, 0), (width - 1, 0, 0), substrate)
    canvas.fill((0, 0, 1), (width - 1, 0, 1), format_blockstate(frame, panel | {"facing": "south"}))
    for x, facing in ((-1, "west"), (width, "east")):
        canvas.set_block(x, 0, 0, format_blockstate(frame, panel | {"facing": facing}))
    for x in range(width):
        canvas.set_block(x, 1, 0, flowers[x % len(flowers)])
    return canvas


def build_four_sail_rotor(
    radius: int, blade_width: int = 2, *, axle_depth: int = 2,
    timber: str = "minecraft:stripped_oak_log", lattice: str = "minecraft:spruce_fence",
    cloth: str | None = "minecraft:white_wool",
) -> VoxelCanvas:
    """Centre a four-sail windmill at (0,0,0). Its axle runs back to z=-axle_depth.

    Blade width counts fence columns beside the single-block leading edge in XY.
    A width of zero gives bare spars. With cloth=None, log edges carry the lattice.
    Supply a log or wood for timber, a fence for lattice and a full block for cloth.
    """
    _dimension("radius", radius, 3)
    _dimension("blade_width", blade_width, 0)
    _dimension("axle_depth", axle_depth, 0)
    if blade_width > (radius + 1) // 2:
        raise ValueError("blade_width exceeds the widest row between the two tapered ends")

    canvas = VoxelCanvas()
    canvas.fill((0, 0, -axle_depth), (0, 0, 0), with_properties(timber, axis="z"))
    fence_cells = set()
    for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        spar = with_properties(timber, axis="x" if dx else "y")
        for r in range(1, radius + 1):
            x, y = r * dx, r * dy
            edge = cloth if blade_width and cloth is not None and r > 1 else spar
            canvas.set_block(x, y, 0, edge)
            # Rotate the wing a quarter-turn about Z from the preceding arm.
            span = min(blade_width, r, radius - r + 1)
            for side in range(1, span + 1):
                fence_cells.add((x - side * dy, y + side * dx, 0))

    fence, props = parse_blockstate(lattice)
    panel = {"waterlogged": "false"} | props | {"north": "false", "south": "false"}
    occupied = canvas.blocks.keys() | fence_cells
    for x, y, z in fence_cells:
        joins = {"east": "true" if (x + 1, y, z) in occupied else "false",
                 "west": "true" if (x - 1, y, z) in occupied else "false"}
        canvas.set_block(x, y, z, format_blockstate(fence, panel | joins))
    return canvas


def _townhouse_faces(plan: set[tuple[int, int]]):
    """Yield each exterior run once, with its south-facing module rotation."""
    for turn, (tx, tz, nx, nz) in enumerate(((1, 0, 0, 1), (0, 1, -1, 0),
                                              (-1, 0, 0, -1), (0, -1, 1, 0))):
        edge = {(x, z) for x, z in plan if (x + nx, z + nz) not in plan}
        for x, z in sorted(edge):
            if (x - tx, z - tz) in edge:
                continue
            length = 1
            while (x + length * tx, z + length * tz) in edge:
                length += 1
            yield x, z, length, turn


def _townhouse_face(length: int, floor: int, street: bool, frontage: str,
                    materials: _Materials, phase: int) -> VoxelCanvas:
    """Cut each reveal into the wall, then install its inner glazing and outside joinery."""
    face = VoxelCanvas()
    last = length - 1

    def place(x, y, z, role, **props):
        state = materials.pick(role, x + phase, floor + y, z)
        if "axis" in props:
            state = _with_beam_axis(state, props["axis"])
        elif props:
            if role != "sill" or parse_blockstate(state)[0].endswith("_slab"):
                state = with_properties(state, **props)
        face.set_block(x, y, z, state)

    bays = max(1, (last + 2) // 5)
    posts = sorted({round(i * last / bays) for i in range(bays + 1)})
    if street:
        posts = [0, 4, last]
    for x in range(length):
        for y in range(5):
            if x in posts or y in (0, 4):
                place(x, y, 0, "timber", axis="y" if x in posts else "x")
            else:
                place(x, y, 0, "upper_wall" if floor or y > 1 else "foundation")
        if floor:
            place(x, 0, 1, "sill", type="top")
            if x in posts:
                face.set_block(x, -1, 1, "spruce_stairs[facing=north,half=top]")

    for bay, (left, right) in enumerate(zip(posts, posts[1:])):
        if street and bay == 0:
            lower = materials.pick("door", 2 + phase, floor + 1, 0, half="lower", facing="south")
            face.set_block(2, 1, 0, lower)
            face.set_block(2, 2, 0, with_properties(lower, half="upper"))
            for x in (1, 3):
                place(x, 1, 0, "timber", axis="y")
                place(x, 2, 0, "timber", axis="y")
            place(2, 3, 0, "timber", axis="x")
            continue
        if right - left < 2:
            continue
        center = (left + right) // 2
        # The shop's wide service hatch has a counter. Housing has smaller lights.
        display = street and frontage != "home"
        if display:
            start, end = left + 1, right - 1
        else:
            start, end = center, center + (right - left >= 6)
        for x in range(start - 1, end + 2):
            for y in (1, 2, 3, 4):
                inside = start <= x <= end and y in (2, 3)
                if inside:
                    face.set_block(x, y, 0, "air")
                    if not display or y == 3:
                        raw = materials.pick("window", phase + x, floor + y, -1)
                        face.set_block(x, y, -1, _glazing(raw, east=True, west=True,
                                                         north=False, south=False))
                else:
                    place(x, y, -1, "timber", axis="x" if y in (1, 4) else "y")
        for x in range(start, end + 1):
            place(x, 1, 0, "sill", type="top")
            place(x, 1, 1, "sill", type="top")
        if right - left >= 4:
            for x in (start - 1, end + 1):
                for y in (2, 3):
                    place(x, y, 1, "shutter", facing="south", open="true")
        if floor and right - left >= 4 and bay % 2 == 0:
            panel = materials.pick("shutter", phase, floor, 1)
            herbs = ("minecraft:cornflower", "minecraft:oxeye_daisy") if phase % 2 else (
                "minecraft:poppy", "minecraft:dandelion")
            box = build_flower_box(end - start + 1, flowers=herbs, shutter=panel)
            face.paste(box, (start, 1, 1))
    return face


def _townhouse_roof(canvas: VoxelCanvas, materials: _Materials, plan: set[tuple[int, int]],
                    width: int, bar_end: int, left: int, right: int, front: int, eave: int,
                    eye: int, turret: tuple[int, int] | None) -> None:
    """Take the upper envelope of the four roofs before placing a single course."""
    surface = {}

    def offer(x, z, y, facing, ridge=False):
        if (x, z) not in surface or y > surface[x, z][0]:
            surface[x, z] = y, facing, ridge

    for x in range(-1, width + 1):
        for z in range(-1, bar_end + 2):
            rise = min(z + 1, bar_end + 1 - z)
            offer(x, z, eave + rise, "south" if 2 * z < bar_end else "north",
                  rise == (bar_end + 2) // 2)
    for z in range(bar_end // 2, front + 2):
        for x in range(left - 1, right + 2):
            rise = min(x - left + 1, right + 1 - x)
            offer(x, z, eave + rise, "east" if 2 * x < left + right else "west",
                  rise == (right - left + 2) // 2)

    # The dormer's glazed face and cheeks rise only above the original pitch.
    dormer_front = bar_end + 1
    for z in range(bar_end // 2 + 1, dormer_front + 1):
        for offset in range(-2, 3):
            x = eye + offset
            old = surface[x, z][0]
            y = eave + 4 - abs(offset)
            if z == dormer_front or abs(offset) == 1:
                for h in range(old + 1, y):
                    if not offset and h == eave + 2:
                        glass = materials.pick("window", x, h, z)
                        state = _glazing(glass, east=True, west=True, north=False, south=False)
                    else:
                        state = materials.pick("timber", x, h, z)
                    canvas.set_block(x, h, z, state)
            offer(x, z, y, "east" if offset < 0 else "west", not offset)
    if turret:
        cx, cz = turret
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                if abs(dx) + abs(dz) > 4:
                    continue
                r = max(abs(dx), abs(dz))
                if abs(dx) >= abs(dz):
                    facing = "east" if dx < 0 else "west"
                else:
                    facing = "south" if dz < 0 else "north"
                offer(cx + dx, cz + dz, eave + 7 - 2 * r, facing, not r)

    # Close only exterior gable ends. The intersecting volumes share open rafters.
    for x, z in plan:
        if all((x + dx, z + dz) in plan for dx, dz in ((0, 1), (1, 0), (0, -1), (-1, 0))):
            continue
        y = surface[x, z][0]
        for h in range(eave, y):
            timber = (h == eave or 2 * x == left + right or 2 * z == bar_end or
                      (z == front and min(x - left, right - x) == h - eave))
            if timber:
                axis = ("x" if z in (0, front, bar_end) else "z") if h == eave else "y"
                state = _with_beam_axis(materials.pick("timber", x, h, z), axis)
            else:
                state = materials.pick("upper_wall", x, h, z)
            canvas.set_block(x, h, z, state)
    for (x, z), (y, facing, ridge) in surface.items():
        neighbors = [surface.get((x + dx, z + dz)) for dx, dz in ((0, 1), (1, 0), (0, -1), (-1, 0))]
        bottom = min([y] + [n[0] for n in neighbors if n])
        for h in range(bottom, y):
            if (x, h, z) not in canvas.blocks:
                canvas.set_block(x, h, z, materials.pick("roof", x, h, z))
        if ridge:
            canvas.set_block(x, y, z, materials.pick("roof", x, y, z))
            canvas.set_block(x, y + 1, z, materials.pick("roof_slab", x, y + 1, z))
        else:
            canvas.set_block(x, y, z, materials.pick("roof_stair", x, y, z, facing=facing, half="bottom"))
        if None in neighbors and (x, bottom - 1, z) not in canvas.blocks:
            canvas.set_block(x, bottom - 1, z, materials.pick("roof_stair", x, bottom - 1, z,
                                                           facing=facing, half="top"))
    if turret:
        cx, cz = turret
        canvas.set_block(cx, eave + 9, cz, materials.pick("finial", cx, eave + 9, cz))
    # Open the dormer's central light well through the former wall and roof
    # into the rear loft. Its cheek walls and ridge remain above the opening.
    canvas.fill((eye, eave + 2, bar_end // 2), (eye, eave + 2, bar_end), "air")
    # The narrow gable has one light. Wider ones flank the kingpost. Locate the
    # opening under the built verge so its upside-down stairs cannot mask the glass.
    mid = (left + right) // 2
    lights = (mid - 1, mid + 1) if right - left >= 8 else (mid,)
    for x in lights:
        if (x, front + 1) in plan:
            continue
        for y in (eave + 2, eave + 1):
            if any((x, y, z) in canvas.blocks for z in range(front + 1, front + 5)):
                continue
            canvas.set_block(x, y, front, "air")
            glass = materials.pick("window_accent", x, y, front - 1)
            canvas.set_block(x, y, front - 1, _glazing(glass, east=True, west=True,
                                                       north=False, south=False))
            for h in (y - 1, y + 1):
                beam = materials.pick("timber", x, h, front - 1)
                canvas.set_block(x, h, front - 1, _with_beam_axis(beam, "x"))
            for jamb in (x - 1, x + 1):
                post = materials.pick("timber", jamb, y, front - 1)
                canvas.set_block(jamb, y, front - 1, _with_beam_axis(post, "y"))
            break


def build_frontage_cottage(width: int = 7, depth: int = 7, variant: int = 0) -> VoxelCanvas:
    """Narrow timber street house with its south door at (0,1,0) and its gable on the street."""
    _dimension("width", width, 3)
    _dimension("depth", depth, 4)
    if width % 2 == 0 or type(variant) is not int:
        raise ValueError("Expected an odd frontage width and an integer material variant")
    result = VoxelCanvas()
    half = width // 2
    wood, plaster, roof = (
        ("spruce", "white", "deepslate_tile"), ("dark_oak", "yellow", "brick"),
        ("spruce", "white", "spruce"), ("dark_oak", "light_gray", "brick"),
    )[variant % 4]
    result.fill((-half, 0, 1-depth), (half, 0, 0), f"{wood}_planks")
    for x in range(-half, half + 1):
        for z in range(1-depth, 1):
            boundary = abs(x) == half or z in (1-depth, 0)
            if boundary:
                for y in range(1, 4):
                    state = f"{plaster}_terracotta"
                    if (abs(x) == half and z in (1-depth, 0)) or y == 3:
                        axis = "y" if y < 3 else "x" if z in (1-depth, 0) else "z"
                        state = f"{wood}_log[axis={axis}]"
                    elif y == 2 and x == 0:
                        state = "glass"
                    result.set_block(x, y, z, state)
            roof_y = 4 + half - abs(x)
            if z in (1-depth, 0):
                result.fill((x, 4, z), (x, max(4, roof_y-1), z), f"{plaster}_terracotta")
            state = f"{wood}_planks"
            if x:
                facing = "east" if x < 0 else "west"
                state = f"{roof}_stairs[facing={facing},half=bottom,shape=straight,waterlogged=false]"
            result.set_block(x, roof_y, z, state)
    for y, name in ((1, "lower"), (2, "upper")):
        result.set_block(0, y, 0, f"{wood}_door[facing=south,half={name},hinge=left,open=false,powered=false]")
    return result


def build_organic_townhouse(
    variant: Literal["l_shape", "t_shape", "corner_jettied"] = "l_shape", *,
    width: int = 17, depth: int = 15, storeys: int = 2,
    frontage: Literal["home", "bakery", "bookshop"] = "home",
    palette: PaletteSpec = "medieval_half_timber", seed: int = 0,
) -> VoxelCanvas:
    """A furnished cross-wing house with a south entrance and a common rear stair.

    The ground footprint spans x=0..width-1, z=0..depth-1. Its wing is an
    odd 7–11 blocks wide, aligned west, centre or east. Enter two blocks east
    of the wing's west edge at y=1. Roofs, planters and shop canopies project
    from this footprint. The corner house jetties east and south around a
    capped oriel. Floors stand at y=0,5 and optionally 10. The first flight
    lands at (9,6,3), the return flight at (3,11,4).
    """
    if variant not in ("l_shape", "t_shape", "corner_jettied"):
        raise ValueError(f"Unknown townhouse variant {variant!r}")
    if frontage not in ("home", "bakery", "bookshop"):
        raise ValueError(f"Unknown townhouse frontage {frontage!r}")
    _dimension("width", width, 15)
    _dimension("depth", depth, 13)
    if type(storeys) is not int or storeys not in (2, 3):
        raise ValueError("storeys must be 2 or 3")
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()
    span = max(7, min(11, (width // 2) | 1))
    left = {"l_shape": 0, "t_shape": (width - span) // 2, "corner_jettied": width - span}[variant]
    right, front, bar_end = left + span - 1, depth - 1, depth // 2 + 1
    turret = (width, depth) if variant == "corner_jettied" else None
    hall = {(x, z) for x in range(width) for z in range(bar_end + 1)}
    for level in range(storeys):
        floor = level * 5
        jetty = int(bool(turret and level))
        wing_right, wing_front = right + jetty, front + jetty
        plan = hall | {(x, z) for x in range(left, wing_right + 1)
                       for z in range(bar_end // 2, wing_front + 1)}
        if jetty:
            cx, cz = turret
            plan.update((cx + dx, cz + dz) for dx in range(-2, 3) for dz in range(-2, 3)
                        if abs(dx) + abs(dz) <= 3)
        for x, z in sorted(plan):
            role = "floor" if floor or (x, z) in hall else "plinth_cap"
            if (x, floor, z) not in canvas.blocks:
                canvas.set_block(x, floor, z, materials.pick(role, x, floor, z))
        for x, z, length, turn in _townhouse_faces(plan):
            street = not level and turn == 0 and z == front
            face = _townhouse_face(length, floor, street, frontage, materials, x + 3 * z + turn)
            canvas.paste(face.rotate_y(turn), (x, floor, z))
        # Exposed transverse ties also carry lamps above the centre of each room.
        for x0, x1, z, lamp_x in ((0, width - 1, bar_end // 2, width - 4),
                                  (left, right, front - 3, (left + right) // 2)):
            y = floor + 5
            beam = _with_beam_axis(materials.pick("timber", x0, y, z), "x")
            canvas.fill((x0, y, z), (x1, y, z), beam)
            canvas.set_block(lamp_x, y - 1, z, materials.pick("light", lamp_x, y - 1, z))
        # Keep the left-hand entrance aisle and the landing clear of furniture.
        desk, nook = right - 2, front - 2
        if level:
            for z, part in ((nook, "foot"), (nook - 1, "head")):
                canvas.set_block(desk, floor + 1, z, f"red_bed[facing=north,part={part}]")
            canvas.set_block(desk - 1, floor + 1, nook - 1, "barrel[facing=up]")
            canvas.set_block(desk - 1, floor + 2, nook - 1, "lantern[hanging=false]")
        elif frontage == "bookshop":
            canvas.fill((desk, 1, nook - 2), (desk, 2, nook - 1), "bookshelf")
            canvas.set_block(desk - 1, 1, nook, "lectern[facing=west,has_book=false]")
        elif frontage == "bakery":
            canvas.set_block(desk, 1, nook, "smoker[facing=west,lit=false]")
            canvas.set_block(desk, 1, nook - 1, "barrel[facing=up]")
            canvas.set_block(desk, 2, nook - 1, "pumpkin")
            canvas.set_block(desk, 1, nook - 2, "crafting_table")
        else:
            canvas.set_block(desk, 1, nook - 1, "spruce_fence")
            canvas.set_block(desk, 2, nook - 1, "spruce_slab[type=bottom]")
            for z, facing in ((nook, "south"), (nook - 2, "north")):
                canvas.set_block(desk, 1, z, f"oak_stairs[facing={facing}]")
        # The transverse hall has its own working or reading nook by the hearth.
        corner_x, corner_z = width - 3, bar_end - 2
        if not level and frontage == "bakery":
            canvas.set_block(corner_x, 1, corner_z, "barrel[facing=up]")
            canvas.set_block(corner_x, 1, corner_z - 1, "hay_block[axis=y]")
        else:
            canvas.set_block(corner_x, floor + 1, corner_z, "bookshelf")
            canvas.set_block(corner_x, floor + 2, corner_z, "candle[candles=2,lit=true]")
            canvas.set_block(corner_x - 1, floor + 1, corner_z, "spruce_stairs[facing=west]")

    eye = width - 3 if not left else 2
    eave = 5 * storeys
    _townhouse_roof(canvas, materials, plan, width, bar_end, left, wing_right, wing_front, eave, eye, turret)
    # The hearth and breast share an axis with the smoking, shuttered chimney pot.
    hearth = width - 3
    for x in (hearth - 1, hearth + 1):
        canvas.fill((x, 1, 1), (x, 3, 1), "bricks")
    canvas.set_block(hearth, 1, 1, "campfire[lit=true,facing=south]")
    canvas.fill((hearth, 3, 1), (hearth, eave + 3, 1), "bricks")
    canvas.paste(build_capped_flue(2, shaft="brick_wall"), (hearth, eave + 4, 1))
    if turret:
        cx, cz = turret
        for dx, dz, facing, axis in ((1, 0, "west", "x"), (0, 1, "north", "z")):
            # Cantilever two crossed joists from the masonry corner to the oriel.
            beam = _with_beam_axis(materials.pick("timber", cx, 4, cz), axis)
            canvas.fill((cx - 1 - dx, 4, cz - 1 - dz), (cx - 1 + 2 * dx, 4, cz - 1 + 2 * dz), beam)
            canvas.set_block(cx - 1 + dx, 3, cz - 1 + dz, f"spruce_stairs[facing={facing},half=top]")

    for flight in range(storeys - 1):
        z, y0 = 3 + flight, flight * 5
        for step in range(5):
            x, y = (4 + step if not flight else 8 - step), y0 + step + 1
            # Open the well above higher treads; the first steps still fit under the deck.
            if step >= 1:
                canvas.set_block(x, y0 + 5, z, "air")
            canvas.fill((x, y + 1, z), (x, y + 3, z), "air")
            facing = "west" if flight else "east"
            canvas.set_block(x, y, z, f"spruce_stairs[facing={facing},half=bottom]")
            if y > y0 + 1:
                canvas.set_block(x, y - 1, z, "spruce_planks")
        # Keep a handrail on the open side of the well. The adjacent returning
        # flight in a three-storey house shares the same landing.
        rail_z = z + 1 if flight else z - 1
        for x in range(5, 8):
            rail = with_properties("spruce_fence", east=str(x < 7).lower(), west=str(x > 5).lower())
            canvas.set_block(x, y0 + 6, rail_z, rail)

    door_x = left + 2
    canvas.set_block(door_x, 0, front + 1, materials.pick("plinth_cap", door_x, 0, front + 1))
    canvas.set_block(door_x, 0, front + 2, materials.pick("masonry_stair", door_x, 0, front + 2,
                                                        facing="north", half="bottom"))
    if frontage != "home":
        for x in range(left + 3, right + 1):
            if frontage == "bakery":
                cloth = "yellow_wool" if (x - left) % 2 else "white_wool"
                canvas.set_block(x, 4, front + 1, cloth)
                canvas.set_block(x, 3, front + 2, cloth)
                canvas.set_block(x, 3, front + 1, cloth)
                carpet = "yellow_carpet" if (x - left) % 2 else "white_carpet"
                canvas.set_block(x, 3, front + 3, carpet)
                canvas.set_block(x, 2, front + 3, "spruce_slab[type=top]")
            else:
                canvas.set_block(x, 4, front + 1, "spruce_stairs[facing=north]")
                canvas.set_block(x, 3, front + 1, "spruce_planks")
                canvas.set_block(x, 3, front + 2, "spruce_slab[type=top]")
        for x in (left + 3, right):
            canvas.set_block(x, 2, front + 1, "spruce_stairs[facing=north,half=top]")
            if frontage == "bakery":
                canvas.set_block(x, 2, front + 2, "spruce_slab[type=top]")
    return canvas


def _inherited_fittings(palette: PaletteSpec, seed: int) -> _Materials:
    """Adapt the original kit roles when an older palette has no pavilion fittings."""
    materials = _Materials(palette, seed)
    inherited = {"column": "timber", "eave_stair": "roof_stair", "eave_slab": "roof_slab",
                 "foliage": "planter", "flowering_foliage": "planter"}
    if not (inherited.keys() | {"gilt", "railing", "hanging_light"}) <= materials.roles.keys():
        defaults = load_palette("elven_fantasy")
        for role, source in inherited.items():
            if source in materials.roles:
                defaults[role] = materials.roles[source]
        materials.roles = defaults | dict(materials.roles)
    return materials


def _elven_materials(palette: PaletteSpec, seed: int, *, legacy_lamps: bool = False) -> _Materials:
    """Keep the woodland profiles and light fittings when borrowing a palette."""
    woodland = load_palette("elven_fantasy")
    supplied = load_palette(palette) if isinstance(palette, str) else palette
    inherited = _inherited_fittings(supplied, seed)
    # Wood, pale stone and prismarine supply shape-correct fallbacks even if
    # every weighted choice in a borrowed role is metal.
    roles = {
        "roof": {"minecraft:dark_prismarine": 1},
        "roof_stair": {"minecraft:dark_prismarine_stairs": 1},
        "roof_slab": {"minecraft:dark_prismarine_slab": 1},
        "gilt": {"minecraft:chiseled_sandstone": 1},
        "hanging_light": {"minecraft:ochre_froglight": 1},
    }
    for source in (woodland, inherited.roles):
        for role, choices in source.items():
            natural = {state: weight for state, weight in choices.items()
                       if weight > 0 and _harbor_elven_state(role, state)}
            if natural:
                roles[role] = natural
    roles["lamp_support"] = roles["railing"]
    # The original arcade and gazebo specify suspended iron lanterns. An
    # edited mapping or another preset gets the natural lamp and timber stay.
    if legacy_lamps and supplied == woodland:
        roles["hanging_light"] = woodland["hanging_light"]
        roles["lamp_support"] = {"minecraft:chain[axis=y,waterlogged=false]": 1}
    return _Materials(roles, seed)


def _lay_elven_roof(
    canvas: VoxelCanvas, materials: _Materials, surface: dict[tuple[int, int], float],
    pale_edges: set[tuple[int, int]], dark_ribs: frozenset[tuple[int, int]] = frozenset(),
) -> None:
    """Tile a curved shell, closing the vertical joints between adjacent courses."""
    for (x, z), level in surface.items():
        west, east, north, south = (surface.get(point, level) for point in (
            (x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)))
        y = math.floor(level + 0.5)
        foot = math.floor(min(west, east, north, south, level) + 0.5)
        pale = (x, z) in pale_edges
        profile = "masonry" if pale else "roof"
        if (x, z) in dark_ribs:
            profile = "eave"
        for under in range(foot, y):
            role = "trim" if pale else "roof"
            canvas.set_block(x, under, z, materials.pick(role, x, under, z))
        dx, dz = east - west, south - north
        if max(abs(dx), abs(dz)) > 0.55:
            if abs(dx) >= abs(dz):
                facing = "east" if dx > 0 else "west"
            else:
                facing = "south" if dz > 0 else "north"
            state = materials.pick(f"{profile}_stair", x, y, z, facing=facing, half="bottom")
        else:
            state = materials.pick(f"{profile}_slab", x, y, z, type="bottom")
        canvas.set_block(x, y, z, state)


def build_elven_swooping_roof(
    width: int = 13, depth: int = 19, rise: int | None = None, *, overhang: int = 2,
    palette: PaletteSpec = "elven_fantasy", seed: int = 0,
) -> VoxelCanvas:
    """Cover x=0..width-1 and z=0..depth-1, with the ridge along Z.

    The outer tips project overhang cells on all four sides. The shadow fascia
    under the low eaves sits at y=-1; the two gilt ridge ends reach rise+3.
    An even width gets a two-course-wide saddle and single off-centre pins.
    """
    _dimension("width", width, 7)
    _dimension("depth", depth, 7)
    _dimension("overhang", overhang, 1)
    if rise is None:
        rise = (width + 1) // 2 + 2
    _dimension("rise", rise, 3)
    materials = _elven_materials(palette, seed)
    canvas = VoxelCanvas()
    front, back = -overhang, depth - 1 + overhang
    saddle = (width - 1) // 2
    surface, verges = {}, set()
    # Long halls admit daylight under a pair of lifted eaves between the end frames.
    brows = [(depth - 1) * fraction for fraction in (0.25, 0.75)] if depth >= 13 else []
    brow_span = min(4.0, depth / 7)
    for z in range(front, back + 1):
        from_end = min(z - front, back - z)
        curl = max(0.0, 1 - from_end / min((back - front) / 2, overhang + 3)) ** 2
        # The four corner leaves reach past the eaves in plan and lift in elevation.
        wing = 1 + round((overhang - 1) * curl)
        left, right = -wing, width - 1 + wing
        lift = max((max(0.0, 1 - ((z - center) / brow_span) ** 2) ** 2
                    for center in brows), default=0.0)
        for x in range(left, right + 1):
            t = min(x - left, right - x) / (saddle - left)
            rafter = rise * (0.15 * t + 0.85 * t ** 1.85)
            surface[x, z] = rafter + (2 * curl + 1.7 * lift) * (1 - t) ** 2 + curl * t ** 3
            if from_end == 0:
                verges.add((x, z))
    _lay_elven_roof(canvas, materials, surface, verges)

    for (x, z), level in surface.items():
        outer = (x - 1, z) not in surface or (x + 1, z) not in surface
        if outer or (x, z) in verges:
            y = math.floor(level + 0.5) - 1
            if z in (front, back):
                facing = "south" if z == front else "north"
            else:
                facing = "east" if x < saddle else "west"
            state = materials.pick("eave_stair", x, y, z, facing=facing, half="top")
            canvas.set_block(x, y, z, state)

    for z in range(front, back + 1):
        distance = min(z - front, back - z)
        y = math.floor(surface[saddle, z] + 0.5)
        if distance == 0:
            canvas.set_block(saddle, y, z, materials.pick("gilt", saddle, y, z))
            canvas.set_block(saddle, y + 1, z, materials.pick("masonry_wall", saddle, y + 1, z))
            canvas.set_block(saddle, y + 2, z, materials.pick("finial", saddle, y + 2, z))
        elif distance <= 2:
            canvas.set_block(saddle, y + 1, z, materials.pick("masonry_slab", saddle, y + 1, z))
        else:
            canvas.set_block(saddle, y, z, materials.pick("ridge", saddle, y, z))
    return canvas


def build_elven_colonnade(
    bays: int = 3, bay_width: int = 6, height: int = 9, *, draped: bool = False,
    palette: PaletteSpec = "elven_fantasy", seed: int = 0,
) -> VoxelCanvas:
    """Line up piers at (i*bay_width,0,0). The high bearings sit at height-1.

    Each arch opens across Z. Feet and carved capitals extend to z=±1. A
    lantern hangs behind each keystone on the -Z face. Optional swags hang
    on the +Z face, broken over the walking openings.
    Adjacent copies may share the end pier when pasted at x=bays*bay_width.
    """
    _dimension("bays", bays, 1)
    _dimension("bay_width", bay_width, 4)
    _dimension("height", height, 6)
    materials = _elven_materials(palette, seed, legacy_lamps=True)
    canvas = VoxelCanvas()
    spring, crown = max(3, height // 2), height - 1
    for pier in range(bays + 1):
        x = pier * bay_width
        for y in range(height):
            role = "column"
            if y == 0:
                role = "plinth_cap"
            elif y == spring or y == crown:
                role = "accent"
            canvas.set_block(x, y, 0, materials.pick(role, x, y, 0))
        for z, facing in ((-1, "south"), (1, "north")):
            canvas.set_block(x, 0, z, materials.pick("masonry_stair", x, 0, z, facing=facing))
            canvas.set_block(x, spring, z, materials.pick("masonry_stair", x, spring, z,
                                                          facing=facing, half="top"))
            canvas.set_block(x, spring + 1, z, materials.pick("masonry_slab", x, spring + 1, z))

    for bay in range(bays):
        last_y = spring
        for inset in range(1, bay_width // 2 + 1):
            t = inset / (bay_width // 2)
            y = spring + round((crown - spring) * (0.60 * math.sqrt(t) + 0.40 * t * t))
            for left, x in ((True, bay * bay_width + inset),
                            (False, (bay + 1) * bay_width - inset)):
                facing = "west" if left else "east"
                for under in range(last_y, y):
                    if under == last_y:
                        state = materials.pick("masonry_stair", x, under, 0, facing=facing, half="top")
                    else:
                        state = materials.pick("upper_wall", x, under, 0)
                    canvas.set_block(x, under, 0, state)
                role = "masonry_slab" if y == crown else "trim"
                canvas.set_block(x, y, 0, materials.pick(role, x, y, 0))
                if inset == 1:
                    canvas.set_block(x, y, 1, materials.pick("masonry_stair", x, y, 1,
                                                             facing=facing, half="top"))
                if draped and 2 * inset < bay_width:
                    role = "flowering_foliage" if (bay + inset + left) % 3 == 0 else "foliage"
                    canvas.set_block(x, y, 1, materials.pick(role, x, y, 1))
                    if inset == 1 and (bay + left) % 2 == 0:
                        canvas.set_block(x, y - 1, 1, "minecraft:pale_hanging_moss[tip=true]")
            last_y = y
        center = bay * bay_width + bay_width // 2
        # A bottom slab has a flush underside for the suspension. Short bays
        # suspend the lamp directly to preserve clearance through the arch.
        canvas.set_block(center, crown, -1, materials.pick("masonry_slab", center, crown, -1,
                                                           type="bottom"))
        lamp_y = crown - 1
        if height >= 8:
            canvas.set_block(center, lamp_y, -1, materials.pick("lamp_support", center, lamp_y, -1))
            lamp_y -= 1
        canvas.set_block(center, lamp_y, -1, _suspended_light(materials.pick("hanging_light", center, lamp_y, -1)))
    return canvas


def _octagon_edge(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    """Walk an octagon facet by shared faces along its inner soffit."""
    x, z = start
    points = [start]
    while (x, z) != end:
        dx = (end[0] > x) - (end[0] < x)
        dz = (end[1] > z) - (end[1] < z)
        steps = [(dx, 0), (0, dz)] if abs(x + dx) < abs(x) else [(0, dz), (dx, 0)]
        for step_x, step_z in steps:
            if step_x or step_z:
                x, z = x + step_x, z + step_z
                points.append((x, z))
    return points


def build_elven_gazebo(
    radius: int = 6, height: int = 8, *, roof_height: int | None = None,
    palette: PaletteSpec = "elven_fantasy", seed: int = 0,
) -> VoxelCanvas:
    """Build an eight-post pavilion on an octagonal floor centred at (0,0,0).

    All four cardinal axes connect to the floor at y=0 with two blocks of
    clear headroom. The roof projects one block beyond the floor radius.
    Its eaves begin at height; the central needle reaches height+roof_height+2.
    """
    _dimension("radius", radius, 4)
    _dimension("height", height, 6)
    if roof_height is None:
        roof_height = radius + 1
    _dimension("roof_height", roof_height, 3)
    materials = _elven_materials(palette, seed, legacy_lamps=True)
    canvas = VoxelCanvas()
    floor, _ = _tower_section(radius, True)
    for x, z in floor:
        edge = any(p not in floor for p in ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)))
        role = "plinth_cap" if edge else "floor"
        if abs(x) + abs(z) == radius - 1:
            role = "upper_wall"
        if x == z == 0:
            role = "accent"
        canvas.set_block(x, 0, z, materials.pick(role, x, 0, z))

    run = radius - 1
    shoulder = max(2, round(run * (math.sqrt(2) - 1)))
    posts = [(shoulder, -run), (run, -shoulder), (run, shoulder), (shoulder, run),
             (-shoulder, run), (-run, shoulder), (-run, -shoulder), (-shoulder, -run)]
    spring = max(3, height - max(3, height // 3))
    for x, z in posts:
        for y in range(1, height + 1):
            role = "column"
            if y == 1 or y == spring:
                role = "accent"
            canvas.set_block(x, y, z, materials.pick(role, x, y, z))
    for index, post in enumerate(posts):
        end = posts[(index + 1) % len(posts)]
        edge = _octagon_edge(post, end)
        half = max(1, (len(edge) - 1) // 2)
        # The cardinal arches carry the projecting brows. Shallower diagonal
        # ribs leave a sightline to the lantern between their supporting posts.
        base = height - 1 if post[0] != end[0] and post[1] != end[1] else spring
        levels = [base + round((height - base) * math.sqrt(min(i, len(edge) - 1 - i) / half))
                  for i in range(len(edge))]
        for i, (x, z) in enumerate(edge):
            y = levels[i]
            prev_i, next_i = max(0, i - 1), min(len(edge) - 1, i + 1)
            foot = min(levels[prev_i], levels[next_i], y)
            near_x, near_z = edge[prev_i if i <= half else next_i]
            facing = "west" if near_x < x else "east"
            if near_z != z:
                facing = "north" if near_z < z else "south"
            for under in range(foot, y):
                canvas.set_block(x, under, z, materials.pick("masonry_stair", x, under, z,
                                                             facing=facing, half="top"))
            canvas.set_block(x, y, z, materials.pick("masonry_slab", x, y, z, type="top"))

    # Each cardinal doorway has its own pale, lifted eyebrow. The eight roof
    # facets converge over an open volume, leaving the ribs visible from below.
    canopy = radius + 1
    roof, _ = _tower_section(canopy, True)
    diagonal = math.floor((canopy + 0.5) * math.sqrt(2))
    surface, brows = {}, set()
    for x, z in roof:
        major, minor = max(abs(x), abs(z)), min(abs(x), abs(z))
        radial = max(major / canopy, (major + minor) / diagonal)
        brow = max(0.0, 1 - minor / (shoulder + 1)) * max(0.0, 1 - (canopy - major) / 2)
        # Lift the perimeter over the diagonal ribs as well as the doorways.
        diagonal_lift = min(1.0, 2 * minor / max(1, major)) * max(0.0, (radial - 0.7) / 0.3)
        level = height + roof_height * (1 - radial) ** 1.60 + 1.7 * brow + 1.5 * diagonal_lift
        surface[x, z] = level
        if major == canopy and minor <= shoulder:
            brows.add((x, z))
    # Four narrow seams end at the pale eyebrows. Only their cap tiles change
    # material, so the copper field remains continuous beneath the bindings.
    ribs = frozenset((x, z) for x, z in roof
                     if (x == 0 or z == 0) and 2 <= max(abs(x), abs(z)) < canopy)
    _lay_elven_roof(canvas, materials, surface, brows, ribs)
    for x, z in posts:
        for y in range(height + 1, math.floor(surface[x, z] + 0.5)):
            if (x, y, z) not in canvas.blocks:
                canvas.set_block(x, y, z, materials.pick("timber", x, y, z))
    for (x, z), level in surface.items():
        at_edge = any(p not in roof for p in ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)))
        if at_edge:
            y = math.floor(level + 0.5) - 1
            canvas.set_block(x, y, z, materials.pick("eave_stair", x, y, z,
                                                     facing=_toward_tower_axis(x, z), half="top"))

    peak = height + roof_height
    canvas.set_block(0, peak, 0, materials.pick("gilt", 0, peak, 0))
    canvas.set_block(0, peak + 1, 0, materials.pick("masonry_wall", 0, peak + 1, 0))
    canvas.set_block(0, peak + 2, 0, materials.pick("finial", 0, peak + 2, 0))
    # Lower the light into the open bays where it can be seen below the near
    # eave. Even the smallest pavilion keeps two clear cells above the floor.
    lamp_y = max(3, (height - 1) // 2)
    for y in range(lamp_y + 1, peak):
        if (0, y, 0) not in canvas.blocks:
            canvas.set_block(0, y, 0, materials.pick("lamp_support", 0, y, 0))
    canvas.set_block(0, lamp_y, 0, _suspended_light(materials.pick("hanging_light", 0, lamp_y, 0)))
    return canvas


def build_elven_bridge(
    length: int = 23, width: int = 5, rise: int = 3, *, arch_depth: int = 5,
    palette: PaletteSpec = "elven_fantasy", seed: int = 0,
) -> VoxelCanvas:
    """Span +X from two level approaches at (0,0,0) and (length-1,0,0).

    Width is odd and includes the two parapets. The clear lane climbs stairs
    to y=rise and falls back to y=0. Two separate stone ribs spring from
    y=-arch_depth at the banks; the waterway between them stays open.
    """
    _dimension("length", length, 9)
    _dimension("width", width, 5)
    _dimension("rise", rise, 1)
    _dimension("arch_depth", arch_depth, 2)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the bridge aisle")
    if rise > (length - 1) // 4:
        raise ValueError("rise is too steep for the bridge approaches")
    materials = _elven_materials(palette, seed)
    canvas = VoxelCanvas()
    outer = width // 2
    deck, rib, parapet = [], [], []
    for x in range(length):
        inset = min(x, length - 1 - x)
        t = 2 * inset / (length - 1)
        y = round(rise * math.sin(t * math.pi / 2))
        deck.append(y)
        # The extrados is steep at either bank and nearly level at its key.
        curve = math.sqrt(t * (2 - t))
        rib.append(min(y - 1, -arch_depth + round((arch_depth + rise - 2) * curve)))
        parapet.append(y + 2 + int(inset <= 1))

    lamps = {1, length - 2}
    if length >= 29:
        lamps.add(length // 2)
    for x, y in enumerate(deck):
        inset = min(x, length - 1 - x)
        uphill = "east" if x < length // 2 else "west"
        towards_bank = x - 1 if x < length // 2 else x + 1
        stair = 0 <= towards_bank < length and deck[towards_bank] < y
        for z in range(-outer, outer + 1):
            if abs(z) == outer:
                state = materials.pick("trim", x, y, z)
            elif stair:
                state = materials.pick("masonry_stair", x, y, z, facing=uphill, half="bottom")
            else:
                role = "plinth_cap" if inset <= 1 else "floor"
                state = materials.pick(role, x, y, z)
            canvas.set_block(x, y, z, state)
            if inset == 0:
                for pier_y in range(-arch_depth, y):
                    role = "foundation" if pier_y < -arch_depth // 2 else "wall"
                    canvas.set_block(x, pier_y, z, materials.pick(role, x, pier_y, z))
            elif abs(z) < outer:
                # Face-connected stringers carry the steps, even at unit pitch.
                canvas.set_block(x, y - 1, z, materials.pick("eave_slab", x, y - 1, z, type="top"))
        for z in (-outer, outer):
            inner_foot = rib[x]
            lower_foot = min(inner_foot, rib[max(0, x - 1)], rib[min(length - 1, x + 1)])
            for stone_y in range(lower_foot, inner_foot + 1):
                facing = "west" if x < length // 2 else "east"
                state = materials.pick("masonry_stair", x, stone_y, z, facing=facing, half="top")
                if stone_y > lower_foot:
                    state = materials.pick("upper_wall", x, stone_y, z)
                canvas.set_block(x, stone_y, z, state)
            if inset <= 1 or inset % 4 == 0:
                for stone_y in range(inner_foot + 1, y):
                    canvas.set_block(x, stone_y, z, materials.pick("column", x, stone_y, z))

            # Adjacent fence runs meet at their actual levels on the stepped deck.
            # Place a continuous coping and overlap the changing-height rails.
            crest = parapet[x]
            for rail_y in range(y + 1, crest):
                joins = {}
                for direction, other in (("west", x - 1), ("east", x + 1)):
                    joins[direction] = "true" if (
                        0 <= other < length and deck[other] <= rail_y <= parapet[other]) else "false"
                canvas.set_block(x, rail_y, z, materials.pick("railing", x, rail_y, z, **joins))
            canvas.set_block(x, crest, z, materials.pick("masonry_slab", x, crest, z))
            if x in lamps:
                canvas.set_block(x, crest, z, materials.pick("accent", x, crest, z))
                canvas.set_block(x, crest + 1, z, materials.pick("hanging_light", x, crest + 1, z))
    return canvas


def build_monastery_chapter_house(
    radius: int = 7, height: int = 12, *, style: Literal["gothic", "abbey"] = "gothic",
    palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build an octagonal chapter house with a single-pier stone vault.

    Radius measures the cardinal wall faces. Height sets the eaves above
    the floor at y=0. Meet the three-wide south approach at z=radius+2.
    The roof rises radius+2 courses in Gothic work and radius in abbey work.
    Its lantern and finial add five courses above the roof.
    """
    _dimension("radius", radius, 5)
    _dimension("height", height, 8)
    if style not in ("gothic", "abbey"):
        raise ValueError("style must be 'gothic' or 'abbey'")
    gothic = style == "gothic"
    materials = _Materials(palette, seed)
    canvas = VoxelCanvas()

    def lay(x, y, z, role, **props):
        canvas.set_block(x, y, z, materials.pick(role, x, y, z, **props))

    floor, inner_skin = _tower_section(radius, True)
    directions = ((1, 0), (-1, 0), (0, 1), (0, -1))
    room = {(x, z) for x, z in inner_skin if all(
        (x + dx, z + dz) in inner_skin for dx in (-1, 0, 1) for dz in (-1, 0, 1))}
    diagonal = max(x + z for x, z in floor)
    shoulder = diagonal - radius
    sill, head = 3, height - (2 if gothic else 3)
    width = min(3, max(1, shoulder - 2))
    portal_head = min(7, height - 2)
    panes = set()
    for x, z in floor:
        major, minor = max(abs(x), abs(z)), min(abs(x), abs(z))
        floor_role = "floor" if (x, z) in room else "plinth_cap"
        if (x, z) in room and (minor == 0 or major == minor):
            floor_role = "trim"
        lay(x, 0, z, floor_role)
        if (x, z) in room:
            # Each stall has its raised back against the enclosing wall.
            if (abs(x) > 1 or z <= 0) and any(
                    (x + dx, z + dz) not in room for dx, dz in directions):
                lay(x, 1, z, "masonry_stair", facing=_toward_tower_axis(-x, -z), half="bottom")
            continue

        # At the bevels the outer skin is a staircase two diagonals deep.
        # Carve that entire skin so each light has a genuine exterior reveal.
        cardinal = minor * radius <= major * shoulder
        offset = minor if cardinal else major - minor
        half_width = width if cardinal else max(1, min(3, radius - 5))
        entry = cardinal and z > 0 and z == major
        back = (x, z) in inner_skin
        for y in range(1, height + 1):
            if entry and abs(x) <= 1 and y < portal_head - abs(x):
                continue
            oculus = (entry and gothic and height >= portal_head + 5
                      and abs(x) + abs(y - (height + portal_head) // 2) <= 1)
            reach = half_width - max(0, y - (head - half_width))
            # An odd diagonal course has no cell exactly on its centreline.
            if not cardinal:
                reach = max(1, reach)
            if oculus or (not entry and sill <= y <= head and offset <= reach):
                if back:
                    accent = (oculus and x == 0) or (gothic and y in (head, sill + 1))
                    role = "window_accent" if accent else "window"
                    lay(x, y, z, role)
                    panes.add((x, y, z))
                continue
            role = "upper_wall" if y > height // 2 else "wall"
            if y in (2, height) or (not entry and y == head + 1 and offset <= 1):
                role = "trim"
            if not entry and y == sill - 1 and offset <= half_width and not back:
                lay(x, y, z, "sill", type="top")
            else:
                lay(x, y, z, role)

    # The moulding follows the stepped head and leaves the portal open at grade.
    for x in range(-2, 3):
        for z in (radius + 1, radius + 2):
            lay(x, 0, z, "plinth_cap")
        if abs(x) == 2:
            for y in range(1, portal_head - 1):
                lay(x, y, radius + 1, "accent" if y in (1, portal_head - 2) else "trim")
        else:
            y = portal_head - abs(x)
            lay(x, y, radius + 1, "accent" if x == 0 else "trim")
            if x:
                lay(x, y - 1, radius + 1, "masonry_stair",
                    facing="east" if x > 0 else "west", half="top")

    # Eight radial spurs step down from each angle of the drum. Their
    # staggered outer heels are face-connected to the projecting shafts.
    def orbit(major, minor):
        return {(sx * a, sz * b) for sx in (-1, 1) for sz in (-1, 1)
                for a, b in ((major, minor), (minor, major))}

    for a, b, top in ((radius + 2, shoulder + 1, max(2, height // 3)),
                      (radius + 1, shoulder + 1, height // 2),
                      (radius + 1, shoulder, height - (1 if gothic else 3)),
                      (radius, shoulder, height)):
        for x, z in orbit(a, b):
            for y in range(top):
                role = "plinth_cap" if y <= 1 else "accent" if y == top - 2 else "wall"
                lay(x, y, z, role)
            lay(x, top, z, "masonry_stair", facing=_toward_tower_axis(x, z), half="bottom")

    # Spring the ribs from both the central capital and the wall responds.
    # Each midway crown carries a facet of the vault. The pale ribs descend
    # one course below the web so they remain legible from the floor.
    ribs = set()
    previous = 0
    for step in range(radius + 1):
        minor = round(step * shoulder / radius)
        ribs.update(orbit(step, minor))
        if minor != previous:
            ribs.update(orbit(step, previous))
        previous = minor
    rise = min(5, max(3, radius - 3))
    spring = height - rise
    web = {}
    for x, z in inner_skin:
        major, minor = max(abs(x), abs(z)), min(abs(x), abs(z))
        run = min(1, max(major / (radius - 1), (major + minor) / (diagonal - 2)))
        arc = math.sqrt(max(0, 1 - (2 * run - 1) ** 2))
        rib_y = spring + round(rise * arc)
        lunette = min(2, round(abs(minor - major * shoulder / radius) * run))
        web[x, z] = rib_y if (x, z) in ribs else rib_y + 1 + lunette
    for (x, z), y in web.items():
        low = min([y] + [web.get((x + dx, z + dz), y) for dx, dz in directions])
        # Preserve the recessed lights where peripheral webs meet the wall.
        for course in range(max(spring, low), y + 1):
            if (x, course, z) in panes:
                continue
            lay(x, course, z, "trim" if (x, z) in ribs else "upper_wall")
    for y in range(1, spring + 1):
        lay(0, y, 0, "accent" if y in (1, spring) else "trim")
    for x, z in directions:
        lay(x, spring - 1, z, "masonry_stair", facing=_toward_tower_axis(x, z), half="top")
        lay(x, spring, z, "accent")

    lamp_axis = max(1, (diagonal - 4) // 2 - 1)
    for x, z in orbit(lamp_axis, lamp_axis):
        soffit = next(y for y in range(spring, web[x, z] + 1) if (x, y, z) in canvas.blocks)
        canvas.set_block(x, soffit - 1, z, "minecraft:chain[axis=y,waterlogged=false]")
        canvas.set_block(x, soffit - 2, z, _suspended_light(materials.pick("light", x, soffit - 2, z)))

    # Shingle each slope down to its lowest neighbouring course. Flashed
    # risers close the shell between successive octagonal roof sections.
    canopy, _ = _tower_section(radius + 1, True)
    diagonal_eave = max(x + z for x, z in canopy)
    roof_rise = radius + (2 if gothic else 0)
    peak = height + roof_rise
    roof = {}
    for x, z in canopy:
        run = max(0, (max(abs(x), abs(z)) - 1) / radius,
                  (abs(x) + abs(z) - 2) / (diagonal_eave - 2))
        roof[x, z] = peak - round(roof_rise * run)
    for (x, z), y in roof.items():
        low = min([y] + [roof.get((x + dx, z + dz), height) for dx, dz in directions])
        for course in range(low, y):
            lay(x, course, z, "roof")
        if max(abs(x), abs(z)) <= 1:
            lay(x, y, z, "trim")
        else:
            lay(x, y, z, "roof_stair", facing=_toward_tower_axis(x, z), half="bottom")
    if gothic:
        for x, z in orbit(radius + 1, shoulder):
            lay(x, height, z, "accent")
            lay(x, height + 1, z, "masonry_wall")
            lay(x, height + 2, z, "finial")

    # A working lantern under a four-post cap makes an open silhouette.
    for x in (-1, 1):
        for z in (-1, 1):
            lay(x, peak + 1, z, "masonry_wall")
            lay(x, peak + 2, z, "masonry_wall")
    canvas.set_block(0, peak + 2, 0, _suspended_light(materials.pick("light", 0, peak + 2, 0)))
    for x in range(-1, 2):
        for z in range(-1, 2):
            lay(x, peak + 3, z, "roof_slab", type="bottom")
    lay(0, peak + 3, 0, "accent")
    lay(0, peak + 4, 0, "masonry_wall")
    lay(0, peak + 5, 0, "finial")
    for x, y, z in panes:
        state = canvas.get_block(x, y, z)
        canvas.set_block(x, y, z, _glazing(state, east=(x + 1, y, z) in canvas.blocks,
                                           west=(x - 1, y, z) in canvas.blocks,
                                           north=(x, y, z - 1) in canvas.blocks,
                                           south=(x, y, z + 1) in canvas.blocks))
    return canvas


def _hall_rib(canvas: VoxelCanvas, points: list[tuple[int, int, int]], state: str) -> None:
    """Join successive rib courses on shared faces, including diagonals in plan."""
    start, *rest = points
    x, y, z = start
    canvas.set_block(x, y, z, state)
    for nx, ny, nz in rest:
        canvas.fill((x, y, z), (x, ny, z), state)
        canvas.fill((x, ny, z), (nx, ny, z), state)
        canvas.fill((nx, ny, z), (nx, ny, nz), state)
        x, y, z = nx, ny, nz


def build_great_hall(
    width: int = 19, depth: int = 29, height: int = 16, *,
    style: Literal["guildhall", "palace", "abbey_refectory"] = "guildhall",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """South-facing double-height hall with an open central approach and a north dais.

    Width/depth measure the wall footprint from (0,0,0); height is the main
    ridge crest Y. The portal's three orders run from z=depth-1 to depth+1.
    Walk north at x=width//2 from y=1, up the stair at z=5 to y=2 at z=3.
    Guild hammerbeams bear short posts on cantilevered shoulders; palace
    diagonal stone ribs converge on bay bosses; refectory arches carry timber
    purlins above long tables. Visible fixtures precede any Creative lighting.
    """
    _dimension("width", width, 15)
    _dimension("depth", depth, 19)
    _dimension("height", height, 13)
    if style not in ("guildhall", "palace", "abbey_refectory"):
        raise ValueError(f"Unknown great hall style {style!r}")
    guild, palace = style == "guildhall", style == "palace"
    roles = load_palette("medieval_half_timber" if guild else "default_gothic")
    if palace:
        roles.update(upper_wall={"minecraft:calcite": 5, "minecraft:smooth_quartz": 2},
                     trim={"minecraft:smooth_sandstone": 1}, accent={"minecraft:chiseled_quartz_block": 1},
                     roof={"minecraft:deepslate_tiles": 1}, roof_stair={"minecraft:deepslate_tile_stairs": 1},
                     roof_slab={"minecraft:deepslate_tile_slab": 1})
    if palette is not None:
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    materials = _Materials(roles, seed)
    canvas = VoxelCanvas()
    east, south, center = width - 1, depth - 1, width // 2
    roof_style = "a_frame" if guild or palace else "steep_gothic"
    rise = min(height - 9, max(4, round(height * (0.43 if roof_style == "steep_gothic" else 0.38))))
    eave = height - rise - 1
    span = (width + 1) // 2

    def roof_y(x: int) -> int:
        return eave + _roof_course(roof_style, min(x + 1, width - x) / span, rise)

    def place(x: int, y: int, z: int, role: str, **props: str) -> None:
        canvas.set_block(x, y, z, materials.pick(role, x, y, z, **props))

    timber = materials.pick("timber")
    upright, beam, purlin = (_with_beam_axis(timber, axis) for axis in ("y", "x", "z"))
    stone = materials.pick("trim")
    bay_count = max(2, round((depth - 3) / 7))
    frames = [1 + round(i * (depth - 3) / bay_count) for i in range(bay_count + 1)]
    bays = [(a + b) // 2 for a, b in zip(frames, frames[1:])]
    hearth_z = bays[0]
    for x in range(width):
        for z in range(depth):
            role = "trim" if abs(x - center) == 2 and 4 < z < south else "floor"
            place(x, 0, z, role)
    for x, z in _rectangle_rim(width, depth, 0):
        top = roof_y(x) if z in (0, south) else eave
        for y in range(1, top + 1):
            role = "foundation" if y == 1 else "wall" if y <= 3 else "upper_wall"
            place(x, y, z, role)
        if z in (0, south):
            canvas.set_block(x, eave, z, beam if guild else stone)
            if guild and top > eave and (min(x, east - x) % 4 == 0 or x == center):
                canvas.fill((x, eave + 1, z), (x, top, z), upright)
    canvas.paste(build_pitched_roof(width, depth, rise, style=roof_style,
                                    palette=roles, seed=seed), (0, eave, 0))

    # Three face depths per clerestory. Its glazing replaces the host wall.
    window_style = "medieval_shuttered" if guild else "gothic_lancet"
    window_height = min(9, max(6, eave - 3))
    window_base = eave - window_height
    for z in bays:
        window = build_ornate_window(window_style, width=5, height=window_height,
                                     palette=roles, seed=seed + z)
        if z != hearth_z:
            canvas.paste(window.rotate_y(1), (0, window_base, z - 2))
        canvas.paste(window.rotate_y(3), (east, window_base, z + 2))
    for wall_x in (0, east):
        belt_y = window_base + 1
        canvas.fill((wall_x, belt_y, 0), (wall_x, belt_y, south), purlin if guild else stone)
    # The north lights rise above the high seat, with their own exterior sill.
    for dx in (-3, 0, 3):
        x = center + dx
        head = min(roof_y(x) - 1, eave + (2 if dx == 0 else 0))
        sill = max(4, window_base + 1)
        place(x, sill, -1, "sill", type="top")
        for y in range(sill + 1, head + 1):
            pane = _glazing(materials.pick("window_accent" if y == head else "window", x, y, 0),
                            east=True, west=True, north=False, south=False)
            canvas.set_block(x, y, 0, pane)
        place(x, head + 1, -1, "sill", type="bottom")
    portal_width = 9 if width < 23 else 11
    portal_height = min(eave + 1, 10)
    portal = build_carved_archway(portal_width, portal_height, 3, style="castle" if guild else "gothic",
                                  palette=roles, seed=seed)
    jamb_x = center - portal_width // 2
    for x in range(portal_width):
        # The rear arch defines the opening. Retain the wall in its spandrels.
        for py in range(portal_height):
            if (x, py, 0) in portal.blocks:
                break
            canvas.set_block(jamb_x + x, py + 1, south, "minecraft:air")
        for z in (depth, depth + 1):
            place(jamb_x + x, 0, z, "plinth_cap")
    canvas.paste(portal, (jamb_x, 1, south))
    for x in (jamb_x - 1, jamb_x + portal_width):
        color = "red" if guild else "blue" if palace else "white"
        canvas.fill((x, 4, south), (x, 5, south), f"minecraft:{color}_wool")
        place(x, 6, depth, "sill", type="top")
    # A stepped group of three leaded lights fills the gable above the portal.
    for x in range(center - 2, center + 3):
        for y in range(portal_height + 1, roof_y(x) - abs(center - x)):
            if (x - center) % 2 == 0:
                pane = _glazing(materials.pick("window_accent", x, y, south),
                                east=True, west=True, north=False, south=False)
                canvas.set_block(x, y, south, pane)

    spring = eave - 2
    def arch_y(x: int) -> int:
        t = min(x - 1, east - 1 - x) / (center - 1)
        return min(roof_y(x) - 2, spring + round((height - 3 - spring) * (1 - (1 - t) ** 1.7)))

    for x in {width // 4, center, east - width // 4}:
        canvas.fill((x, roof_y(x) - 1, 0), (x, roof_y(x) - 1, south), purlin)
    mounts = []
    for z in frames:
        for wall_x, inward in ((0, 1), (east, -1)):
            x = wall_x + inward
            canvas.fill((x, 1, z), (x, spring, z), upright if guild else stone)
            canvas.fill((wall_x - inward, 1, z), (wall_x - inward, eave - 1, z),
                        upright if guild else stone)
            for y in (1, 2, spring):
                place(wall_x - inward, y, z, "plinth_cap")
            if z in frames[1:-1]:
                # A small bracket beside the pier carries a low aisle lantern.
                lamp_y = max(3, window_base + 1)
                canvas.set_block(x, lamp_y + 1, z + 1, beam if guild else stone)
                canvas.set_block(x, lamp_y, z + 1, "minecraft:lantern[hanging=true]")
            if guild:
                # A curved knee beneath a short hammerbeam and a post above its tip.
                length = max(2, width // 6)
                tip = x + inward * length
                _hall_rib(canvas, [(x + inward * i, spring - 2 + round(2 * i / length), z)
                                   for i in range(length + 1)], beam)
                canvas.fill((x, spring, z), (tip, spring, z), beam)
                canvas.fill((tip, spring + 1, z), (tip, roof_y(tip) - 2, z), upright)
            else:
                for dx in (0, 1):
                    place(x + inward * dx, spring, z, "plinth_cap")
        if guild:
            _hall_rib(canvas, [(x, roof_y(x) - 2, z) for x in range(1, east)], beam)
            collar_x = max(3, width // 3)
            collar_y = roof_y(collar_x) - 2
            canvas.fill((collar_x, collar_y, z), (east - collar_x, collar_y, z), beam)
            mount_y = collar_y - 1
        else:
            _hall_rib(canvas, [(x, arch_y(x), z) for x in range(1, east)], stone)
            mount_y = arch_y(center) - 1
        if not palace and z in frames[1:-1:2]:
            mounts.append((mount_y, z))
    if palace:
        # Four independent diagonal ribs rise from bay piers to a shared boss.
        for i, (front, back) in enumerate(zip(frames, frames[1:])):
            mid = (front + back) // 2
            for outer in (front, back):
                for side in (1, east - 1):
                    steps = max(abs(center - side), abs(mid - outer))
                    path = []
                    for step in range(steps + 1):
                        t = step / steps
                        x = round(side + (center - side) * t)
                        path.append((x, arch_y(x), round(outer + (mid - outer) * t)))
                    _hall_rib(canvas, path, stone)
            place(center, arch_y(center), mid, "accent")
            if i % 2 == 0:
                mounts.append((arch_y(center) - 1, mid))
    for mount_y, z in mounts:
        fixture = build_chandelier("gothic_grand" if palace else "medieval_iron",
                                   drop=max(3, min(mount_y - 4, 7)), radius=2,
                                   palette=roles, seed=seed + z)
        canvas.paste(fixture, (center, mount_y, z))

    # A five-block hearth flanks the high table. Its cheeks bear the lintel
    # while the stepped smoke hood narrows through the west wall into a stack.
    for z in range(hearth_z - 2, hearth_z + 3):
        canvas.fill((-1, 1, z), (0, 4, z), "minecraft:bricks")
        place(1, 4, z, "plinth_cap")
        if abs(z - hearth_z) == 2:
            canvas.fill((1, 1, z), (1, 3, z), "minecraft:bricks")
        else:
            canvas.set_block(1, 1, z, "minecraft:campfire[facing=east,lit=true,signal_fire=false,waterlogged=false]")
            canvas.fill((-1, 5, z), (0, 5, z), "minecraft:bricks")
    canvas.fill((-1, 5, hearth_z), (-1, eave + 2, hearth_z), "minecraft:bricks")
    canvas.paste(build_capped_flue(1, shaft="minecraft:bricks", cap="minecraft:brick_wall"),
                 (-1, eave + 3, hearth_z))
    # The open axis leads past dining places to a raised high seat or reading stand.
    for x in range(2, east - 1):
        for z in range(1, 5):
            place(x, 1, z, "plinth_cap")
    for x in range(center - 2, center + 3):
        place(x, 1, 5, "masonry_stair", facing="north", half="bottom", shape="straight")
    seat = "minecraft:dark_oak_stairs[facing=north,half=bottom,shape=straight]"
    canvas.set_block(center, 2, 1, seat)
    if palace:
        for x in (center - 2, center + 2):
            canvas.fill((x, 2, 2), (x, 5, 2), "minecraft:quartz_pillar[axis=y]")
        canvas.fill((center - 2, 6, 0), (center + 2, 6, 2), "minecraft:blue_wool")
        canvas.fill((center, 3, 0), (center, 5, 0), "minecraft:blue_wool")
    else:
        canvas.set_block(center + 3, 2, 1, "minecraft:lectern[facing=south,has_book=false,powered=false]")
    if guild:
        # A crosswise council table leaves circulation along both ends of the dais.
        for x in range(center - 2, center + 3):
            table = "minecraft:dark_oak_slab[type=top]"
            if abs(x - center) == 2:
                table = f"minecraft:dark_oak_stairs[facing={'west' if x < center else 'east'},half=top]"
            canvas.set_block(x, 2, 2, table)
    for table_x in (width // 4, east - width // 4):
        for z in range(7, south - 3):
            if (guild or palace) and z in frames:
                continue
            # The downward step of each inverted stair bears the tabletop;
            # upper slabs between these trestles share the same serving height.
            if z % 4 == 0 or z in (7, south - 4) or z - 1 in frames or z + 1 in frames:
                facing = "north" if z % 2 else "south"
                table = f"minecraft:dark_oak_stairs[facing={facing},half=top]"
            else:
                table = "minecraft:dark_oak_slab[type=top]"
            canvas.set_block(table_x, 1, z, table)
            if z % 4 != 1:
                bench_x = table_x + (1 if table_x < center else -1)
                facing = "east" if table_x < center else "west"
                canvas.set_block(bench_x, 1, z, f"minecraft:spruce_stairs[facing={facing},half=bottom]")
            if z % 6 == 2:
                canvas.set_block(table_x, 2, z, "minecraft:candle[candles=3,lit=true,waterlogged=false]")

    if len(canvas.blocks) > 10_000:
        # Probe empty upper air under the roof between trusses. A Manhattan
        # upper bound below 8 even without occlusion identifies a dim pocket.
        emissive = {"lantern": 15, "soul_lantern": 10, "campfire": 15,
                    "sea_lantern": 15, "glowstone": 15, "shroomlight": 15, "end_rod": 14}
        sources = []
        for point, state in canvas.blocks.items():
            name, props = parse_blockstate(state)
            path = name.partition(":")[2]
            strength = emissive.get(path, 0)
            if path.endswith("candle") and props.get("lit") == "true":
                strength = 3 * int(props.get("candles", 1))
            if strength:
                sources.append((*point, strength))
        for z in bays:
            for x in range(3, east - 1, 6):
                for y in range(roof_y(x) - 1, spring - 1, -1):
                    if (x, y, z) in canvas.blocks:
                        continue
                    if all(level - abs(x - sx) - abs(y - sy) - abs(z - sz) < 8
                           for sx, sy, sz, level in sources):
                        canvas.set_block(x, y, z, "minecraft:light[level=13]")
                        sources.append((x, y, z, 13))
                    break
    return canvas


def _library_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    presets = {"medieval": "medieval_half_timber", "arcane": "arcane_wizard",
               "elven": "high_elven_rivendell"}
    defaults = load_palette(presets[style])
    wood = {"medieval": "spruce", "arcane": "dark_oak", "elven": "pale_oak"}[style]
    defaults.setdefault("wood_stair", {f"minecraft:{wood}_stairs": 1})
    defaults.setdefault("railing", {f"minecraft:{wood}_fence": 1})
    overrides = load_palette(palette) if isinstance(palette, str) else palette
    if style != "elven":
        return _Materials(defaults | dict(overrides or {}), seed)

    # The Rivendell preset itself mixes copper shingles with prismarine.
    # Filter both sources independently so an all-metal replacement can
    # fall back to the natural, shape-correct part of the original role.
    metal_parts = {"iron", "copper", "gold", "golden", "gilded", "netherite", "silver",
                   "steel", "brass", "bronze", "chain", "bell", "lightning", "trimmed"}
    forms = {"roof_stair": "_stairs", "wood_stair": "_stairs", "masonry_stair": "_stairs",
             "masonry_slab": "_slab", "roof_slab": "_slab", "railing": "_fence"}
    natural = {}
    for source in (defaults, overrides or {}):
        for role, choices in source.items():
            keep = {}
            for state, weight in choices.items():
                block = parse_blockstate(state)[0].split(":")[1]
                if (not metal_parts.isdisjoint(block.split("_"))
                        or not block.endswith(forms.get(role, ""))
                        or not _elven_carving_state(role, state)):
                    continue
                keep[state] = weight
            if any(weight > 0 for weight in keep.values()):
                natural[role] = keep
    return _Materials(natural, seed)


def _skybridge_tracery(canvas: VoxelCanvas, m: _Materials, left: int, right: int, z: int) -> None:
    """Twin open lancets and a pierced eye enclosed by a higher pointed arch."""
    middle = (left + right) // 2

    def arch(start: int, end: int, spring: int, rise: int) -> None:
        # The two arcs have an upright tangent close to either impost and
        # meet at an angle at the crown. Link successive soffits on a face.
        radius = (end - start) // 2
        heights = []
        for x in range(start, end + 1):
            t = min(x - start, end - x) / radius
            heights.append(spring + math.floor(rise * math.sqrt(t * (1.4 - 0.4 * t)) + 1e-9))
        for i, y in enumerate(heights):
            x = start + i
            below = min(heights[max(0, i - 1):i + 2])
            for level in range(below, y + 1):
                if level == below and below < y:
                    state = m.pick("masonry_stair", x, level, z, half="top",
                                   facing="west" if i < radius else "east", shape="straight")
                else:
                    state = m.pick("wall", x, level, z)
                canvas.set_block(x, level, z, state)

    arch(left, right, 6, 3)
    arch(left, middle, 3, 2)
    arch(middle, right, 3, 2)
    for y in (2, 3, 4):
        canvas.set_block(middle, y, z, m.pick("masonry_wall", middle, y, z))
    # Four curved corner stones leave a full, unglazed cell in the eye.
    for y in (5, 7):
        canvas.set_block(middle, y, z, m.pick("wall", middle, y, z))
        for dx in (-1, 1):
            x = middle + dx
            canvas.set_block(x, y, z, m.pick("masonry_stair", x, y, z,
                                             facing="west" if dx < 0 else "east",
                                             half="bottom" if y == 5 else "top", shape="straight"))
            canvas.set_block(x, 6, z, m.pick("masonry_wall", x, 6, z))


def build_flying_buttress_skybridge(
    span: int = 35, width: int = 7, drop: int = 11, *,
    style: Literal["gothic", "elven"] = "gothic",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Link two tower doorways with a level +X gallery and paired flying ribs.

    Mate floor blocks (0,0,0) and (span-1,0,0) to tower landings and clear
    at least z=-1..1, y=1..3 through each host wall. The two end bearings
    reach y=-drop. Pinnacles top out at y=11. The deck includes both side
    screens, with buttress mouldings projecting one block past each screen.
    """
    _dimension("span", span, 17)
    _dimension("width", width, 5)
    _dimension("drop", drop, 5)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the skybridge portals")
    if style not in ("gothic", "elven"):
        raise ValueError("style must be 'gothic' or 'elven'")
    m = _monument_stonework(style, palette, seed)
    canvas = VoxelCanvas()
    half = width // 2
    last = span - 1
    bays = max(2, (span - 3 + 5) // 10)
    piers = [1 + round(i * (span - 3) / bays) for i in range(bays + 1)]

    def stone(role: str, x: int, y: int, z: int, **properties: str) -> None:
        canvas.set_block(x, y, z, m.pick(role, x, y, z, **properties))

    def soffit(inset: int) -> int:
        # A tall spring at the wall turns progressively shallower towards
        # the meeting of the two half-arches beneath the centre of the walk.
        t = max(0.0, min(1.0, (inset - 1) / (last / 2 - 1)))
        return -drop + round((drop - 3) * math.sqrt(t * (1.6 - 0.6 * t)))

    for x in range(span):
        inset = min(x, last - x)
        low = soffit(inset)
        high = max(low + 1, soffit(inset + 1))
        for z in range(-half, half + 1):
            role = "plinth_cap" if abs(z) == half or x in piers else "floor"
            stone(role, x, 0, z)
            if inset < 2:
                stone("foundation", x, -1, z)
        for side in (-1, 1):
            z = side * half
            outside = z + side
            stone("masonry_slab", x, -1, z, type="top")
            stone("wall", x, 1, z)
            for y in range(low, high + 1):
                if y == low and soffit(inset + 1) > low:
                    stone("masonry_stair", x, y, z, facing="west" if x * 2 < last else "east",
                          half="top", shape="straight")
                else:
                    stone("wall" if y < high else "trim", x, y, z)
            if inset < 2:
                for y in range(-drop, 1):
                    for dz in (-side, 0, side):
                        stone("plinth_cap" if y in (-drop, -1) else "wall", x, y, z + dz)
            elif x in piers:
                for y in range(low + 1, 1):
                    stone("column", x, y, z)
                stone("masonry_stair", x, low, outside, half="top",
                      facing="north" if side > 0 else "south", shape="straight")

    for side in (-1, 1):
        z = side * half
        for left, right in zip(piers, piers[1:]):
            _skybridge_tracery(canvas, m, left, right, z)
        for i, x in enumerate(piers):
            end = i in (0, bays)
            outside = z + side
            for y in range(1, 9):
                role = "accent" if y in (1, 5) else "column"
                stone(role, x, y, z)
            for y in range(1, 4 if end else 3):
                stone("wall" if y == 1 else "masonry_wall", x, y, outside)
            stone("masonry_slab", x, 8, outside, type="top")
            stone("trim", x, 9, z)
            if end:
                stone("masonry_wall", x, 10, z)
            stone("finial", x, 11 if end else 10, z)

    # At the pier axes transverse stone ribs return into the soffit, with a
    # pendant boss under each intersection. The tower walls take the load.
    for x in sorted(set(piers[1:-1]) | {last // 2}):
        low = soffit(min(x, last - x))
        for z in range(-half, half + 1):
            reach = abs(z) / half
            y = -1 - round((-1 - low) * reach ** 2)
            outer = min(1.0, (abs(z) + 1) / half)
            lower = -1 - round((-1 - low) * outer ** 2)
            for level in range(lower, y + 1):
                stone("wall", x, level, z)
        stone("accent", x, -2, 0)

    portal = build_pointed_arch(width=width, height=10, depth=2, palette=m.roles, seed=seed)
    canvas.paste(portal.rotate_y(1), (1, 0, 0))
    canvas.paste(portal.rotate_y(3), (last - 1, 0, 0))
    for x in (0, last):
        canvas.set_block(x, 7, 0, _suspended_light(m.pick("light", x, 7, 0)))
    return canvas


def build_grand_library_wing(
    width: int = 17, depth: int = 23, height: int = 15, *, tiers: int = 2,
    style: Literal["medieval", "arcane", "elven"] = "medieval",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a gabled book hall with a street entrance and stacked reading galleries.

    Bounds are (0,0,0)..(width-1,height-1,depth-1); the south portal is at
    (width//2,1,depth-1). Tiers count mezzanines above the ground floor.
    Decks at y=4,8,... leave a full-height nave. The perimeter aisles run along
    x=2,width-3 and z=2,depth-3. At every floor except the top, start on x=4
    or 5 at z=depth//2+3 and climb four steps north. Step onto the top landing
    at z=depth//2-2, turn west to x=2, and return south to the next flight.
    Width >=15, depth >=17, tiers >=1, and height >=4*tiers+7; even spans work.
    """
    if style not in ("medieval", "arcane", "elven"):
        raise ValueError(f"Unknown library style {style!r}")
    _dimension("width", width, 15)
    _dimension("depth", depth, 17)
    _dimension("tiers", tiers, 1)
    _dimension("height", height, 4 * tiers + 7)
    mat = _library_materials(style, palette, seed)
    canvas = VoxelCanvas()
    cx, cz = width // 2, depth // 2
    start, end = cz + 3, cz - 2
    rise = min((width - 1) // 2, height - (4 * tiers + 3) - 2)
    eave = height - rise - 2
    profile = {"medieval": "a_frame", "arcane": "steep_gothic", "elven": "curved"}[style]
    skylight = {"medieval": "yellow", "arcane": "purple", "elven": "light_blue"}[style]
    roof_levels = [eave + _roof_course(profile, min(x, width - 1 - x) / ((width - 1) // 2), rise)
                   for x in range(width)]
    bays = max(2, (depth - 3) // 5)
    piers = [1 + i * (depth - 3) // bays for i in range(bays + 1)]

    def put(x: int, y: int, z: int, role: str, **props: str) -> None:
        canvas.set_block(x, y, z, mat.pick(role, x, y, z, **props))

    def beam(x: int, y: int, z: int, axis: str) -> None:
        canvas.set_block(x, y, z, _with_beam_axis(mat.pick("timber", x, y, z), axis))

    def glass(x: int, y: int, z: int, side: bool, accent: bool) -> None:
        pane = mat.pick("window_accent" if accent else "window", x, y, z)
        canvas.set_block(x, y, z, _glazing(pane, east=not side, west=not side,
                                           north=side, south=side))

    # External buttresses and hood moulds project one cell beyond the glazing.
    for x in range(width):
        for z in range(depth):
            put(x, 0, z, "foundation" if min(x, z, width - 1 - x, depth - 1 - z) < 2 else "floor")
    for x, outer in ((1, 0), (width - 2, width - 1)):
        for a, b in zip(piers, piers[1:]):
            for z in range(a + 1, b):
                inset = min(z - a, b - z)
                head = eave - 4 + (2 * inset - 1) * 3 // (b - a - 1)
                for y in range(1, eave + 1):
                    if 3 <= y <= head:
                        glass(x, y, z, True, y == head or (z == (a + b) // 2 and y % 4 == 0))
                    else:
                        put(x, y, z, "wall" if y < 3 else "upper_wall")
                put(outer, 2, z, "masonry_slab", type="top")
                put(outer, head + 1, z, "masonry_stair",
                    facing="south" if 2 * z < a + b else "north", half="bottom")
        for z in piers:
            for y in range(1, eave + 1):
                beam(x, y, z, "y")
                if y < eave:
                    put(outer, y, z, "foundation" if y < 3 else "trim")
            put(outer, eave, z, "masonry_slab", type="bottom")

    # The entrance and the much taller north reading window share an arch profile.
    for z, outer in ((1, 0), (depth - 2, depth - 1)):
        south = z != 1
        for x in range(1, width - 1):
            off = max(0, x - cx, width - 1 - cx - x)
            head = eave - 1 - off
            for y in range(1, eave + 1):
                if south and off <= 1 and y <= 4 - off:
                    continue
                if off <= 3 and (5 if south else 3) <= y <= head:
                    glass(x, y, z, False, y == head or (off == 0 and y % 3 == 0))
                elif off == 4 or x in (1, width - 2):
                    beam(x, y, z, "y")
                else:
                    put(x, y, z, "wall" if y <= 2 else "upper_wall")
            if south and off <= 2:
                first = 5 - off if off < 2 else 1
                for y in range(first, 6 - off):
                    put(x, y, outer, "trim")
            if off <= 3:
                put(x, head + 1, outer, "masonry_stair",
                    facing="east" if x < cx else "west", half="bottom")
            elif off == 4:
                for y in range(1, head + 3):
                    put(x, y, outer, "trim")

    # Stacks occupy the backed faces of the buttresses and grouped end-wall bays.
    for level in range(tiers + 1):
        y = 4 * level
        for x in (1, width - 2):
            for z in piers[1:-1]:
                canvas.fill((x, y + 1, z), (x, y + 3, z), "bookshelf")
        for z in (1, depth - 2):
            for x in range(2, width - 2):
                if min(x, width - 1 - x) >= cx - 2:
                    continue
                for shelf_y in range(y + 1, y + 3):
                    put(x, shelf_y, 0 if z == 1 else depth - 1, "upper_wall")
                    if x % 5 == 0:
                        put(x, shelf_y, z, "trim")
                    else:
                        canvas.set_block(x, shelf_y, z, "bookshelf")
        if level:
            for inset in (2, 3):
                for x, z in _rectangle_rim(width, depth, inset):
                    put(x, y, z, "floor")
            landings = (end, start) if level < tiers else (end,)
            rails = set(_rectangle_rim(width, depth, 3)) - {(3, z) for z in landings}
            for x, z in sorted(rails):
                joins = {direction: str(neighbor in rails).lower()
                         for direction, neighbor in (("east", (x + 1, z)), ("west", (x - 1, z)),
                                                     ("south", (x, z + 1)), ("north", (x, z - 1)))}
                put(x, y + 1, z, "railing", **joins)
            for landing in landings:
                for x in (4, 5):
                    put(x, y, landing, "floor")
        if level < tiers:
            for step in range(1, 5):
                for x in (4, 5):
                    put(x, y + step, start - step, "wood_stair", facing="north", half="bottom")
                # An outboard stringer ties the treads together while preserving
                # clearance over both lanes for the ascending player's head.
                put(6, y + step - 1, start - step, "trim")
                put(6, y + step, start - step, "trim")

    # Opposite the stairs, paired desks and lecterns leave the axial aisle open.
    desk_x = width - 6
    for z in (cz - 3, cz + 3):
        put(desk_x, 1, z, "masonry_slab", type="top")
        put(desk_x, 1, z + 1, "wood_stair", facing="south", half="top")
        put(desk_x + 1, 1, z, "wood_stair", facing="east", half="bottom")
        canvas.set_block(desk_x, 1, z - 1, "lectern[facing=west,has_book=false]")
        canvas.set_block(desk_x, 2, z + 1, "potted_fern" if style == "elven" else
                         "candle[candles=2,lit=true]")

    # Gable infill closes each stepped roof course; collars repeat the bay rhythm.
    roof = build_pitched_roof(width - 2, depth - 2, rise, style=profile,
                              palette=mat.roles, seed=seed)
    canvas.paste(roof, (1, eave, 1))
    for x in range(1, width - 1):
        top = roof_levels[x]
        for z in (1, depth - 2):
            for y in range(eave, top):
                if x in (cx, width - 1 - cx) or y == eave:
                    beam(x, y, z, "x" if y == eave else "y")
                else:
                    put(x, y, z, "upper_wall")
        for z in piers[1:-1]:
            beam(x, max(eave, top - 1), z, "x")
    for i, (a, b) in enumerate(zip(piers, piers[1:])):
        # A glazed strip between trusses lights the central book well from above.
        at = (a + b) // 2
        for x in range(cx - 2, cx + 3):
            # The shingles overlap at steep pitches. Glaze their entire section,
            # including the crest on each ridge column, so skylight reaches the desks.
            bottom = min(roof_levels[x - 1:x + 2])
            top = roof_levels[x] + int(x in (cx, width - 1 - cx))
            canvas.fill((x, bottom, at), (x, top, at), f"{skylight}_stained_glass")
        for x in (1, width - 2):
            # A recessed lamp in the stone sill lights each pair of stack bays.
            light = mat.pick("light", x, 2, at)
            if parse_blockstate(light)[0] in ("minecraft:lantern", "minecraft:soul_lantern"):
                light = with_properties(light, hanging="false")
            canvas.set_block(x, 2, at, light)
        if style == "elven":
            for x in (0, width - 1):
                canvas.set_block(x, 3, a + 1, _persistent_leaves(mat.pick("foliage", x, 3, a + 1)))
        if style == "arcane" and i == bays // 2:
            # Seat the orrery on its suspension, directly below the ridge glazing.
            for y in range(eave - 1, min(roof_levels[cx - 1:cx + 2])):
                canvas.set_block(cx, y, at, "chain[axis=y]")
            canvas.set_block(cx, eave - 2, at, "pearlescent_froglight")
            for x in (cx - 1, cx + 1):
                canvas.set_block(x, eave - 2, at, "amethyst_block")
    return canvas


def _belfry_roof(canvas: VoxelCanvas, materials: _Materials, width: int, eave: int,
                 height: int, style: str) -> None:
    """Lap the hollow spire courses across each setback so neighboring rings meet."""
    center, other = (width - 1) // 2, width // 2
    peak = height - 2
    previous_section = set()
    for y in range(peak, eave - 1, -1):
        t = (y - eave) / (peak - eave)
        if style == "civic":
            # A swept skirt, a short glazed drum and a pyramidal cap.
            fraction = max(0.32, (1 - t) ** 2) if t <= 0.68 else 1 - t
        elif style == "cathedral":
            fraction = (1 - t) ** 1.35
        else:
            fraction = 1 - t
        radius = round(center * fraction)
        section = set()
        for x in range(center - radius, other + radius + 1):
            dx = max(center - x, x - other, 0)
            for z in range(center - radius, other + radius + 1):
                dz = max(center - z, z - other, 0)
                if style == "cathedral" and dx + dz > round(1.45 * radius):
                    continue
                section.add((x, z))
        for x, z in section:
            if y > eave and all((x + dx, z + dz) in previous_section
                                for dx in (-1, 0, 1) for dz in (-1, 0, 1)):
                continue
            role = "roof"
            properties = {}
            if style == "civic" and 0.45 <= t <= 0.68 and (x == center or z == center):
                role = "window_accent"
            elif radius and (x, z) not in previous_section:
                # At each exposed shoulder the upper half-step points uphill.
                along_x = max(center - x, x - other)
                along_z = max(center - z, z - other)
                if along_x > along_z:
                    facing = "east" if x < center else "west"
                else:
                    facing = "south" if z < center else "north"
                shape = "straight"
                if along_x == along_z:
                    shape = "outer_left" if (x < center) == (z < center) else "outer_right"
                role = "roof_stair"
                properties = {"facing": facing, "half": "bottom", "shape": shape}
            elif radius and x in (center - radius, other + radius) and z in (center - radius, other + radius):
                role = "trim" if style == "cathedral" else "timber"
            state = materials.pick(role, x, y, z, **properties)
            if role == "window_accent":
                state = _glazing(state, east=x == center, west=x == center,
                                 north=z == center, south=z == center)
            canvas.set_block(x, y, z, state)
        previous_section = section

    canvas.set_block(center, height - 1, center, materials.pick("finial", center, height - 1, center))
    if style == "cathedral":
        for x in (1, width - 2):
            for z in (1, width - 2):
                top = min(eave + 3, peak - 1)
                for y in range(eave, top):
                    canvas.set_block(x, y, z, materials.pick("trim" if y == eave else "masonry_wall", x, y, z))
                canvas.set_block(x, top, z, materials.pick("finial", x, top, z))


def build_bell_tower_belfry(
    width: int = 9, height: int = 28, *, style: Literal["abbey", "cathedral", "civic"] = "abbey",
    palette: PaletteSpec = "default_gothic", seed: int = 0,
) -> VoxelCanvas:
    """Build a standalone square belfry in x,z=0..width-1 and y=0..height-1.

    Enter the centred south portal at feet y=1. The east-facing ladder at
    x=z=2 rises from y=1 through the ringing deck (y=9*height//20). Step east
    onto its landing. The bell hangs directly from the central timber tie.
    Abbey uses a square pyramidal spire, cathedral a faceted spire and corner pinnacles,
    civic a timber belfry and a glazed lantern over a swept skirt.
    """
    _dimension("width", width, 7)
    _dimension("height", height, 20)
    if style not in ("abbey", "cathedral", "civic"):
        raise ValueError("style must be abbey, cathedral or civic")
    materials = _Materials(palette, seed)
    canvas = build_plinth(width, width, 1, palette=palette, seed=seed)
    last = width - 1
    center, other = last // 2, width // 2
    deck = 9 * height // 20
    beam = deck + max(5, min(8, height // 5))
    for y in range(1, deck):
        for x, z in _rectangle_rim(width, width, 1):
            canvas.set_block(x, y, z, materials.gradient("foundation", "wall", x, y, z, 1, deck - 1))
    for x in range(1, last):
        for z in range(1, last):
            canvas.set_block(x, deck, z, materials.pick("floor", x, deck, z))

    # Model each elevation looking south. The four rotations preserve stair,
    # shutter and pane orientation even on an even-width footprint.
    offsets = ((0, 0, 0), (last, 0, 0), (last, 0, last), (0, 0, last))
    jamb_width = 2 if width >= 9 else 1
    stage_piers = {1, last - 1}
    if width >= 9:
        stage_piers.update((center, other))
    for turn, offset in enumerate(offsets):
        face = VoxelCanvas()
        for x in range(1, last):
            face.set_block(x, 1, last, materials.pick("foundation", x, 1, last))
            face.set_block(x, 2, last, materials.pick("masonry_stair", x, 2, last,
                                                      facing="north", half="bottom", shape="straight"))
            face.set_block(x, deck, last, materials.pick("masonry_slab", x, deck, last, type="top"))
            # L-shaped buttresses project from both faces of each corner.
            edge = min(x, last - x)
            if edge <= jamb_width:
                cap = deck - 2 if edge == 1 else max(3, deck // 2)
                for y in range(2, cap):
                    face.set_block(x, y, last, materials.pick("plinth_cap", x, y, last))
                face.set_block(x, cap, last, materials.pick("masonry_stair", x, cap, last,
                                                            facing="north", half="bottom", shape="straight"))

            for y in range(deck + 1, beam + 1):
                if x in stage_piers or y == beam:
                    if style == "civic":
                        state = _with_beam_axis(materials.pick("timber", x, y, last - 1),
                                                "x" if y == beam else "y")
                    else:
                        state = materials.pick("trim" if y == beam else "upper_wall", x, y, last - 1)
                elif y == beam - 1 and (x - 1 in stage_piers or x + 1 in stage_piers):
                    side = "west" if x - 1 in stage_piers else "east"
                    state = materials.pick("masonry_stair", x, y, last - 1,
                                           facing=side, half="top", shape="straight")
                elif (y - deck) % 2 == 0 and y < beam - 1:
                    state = materials.pick("shutter", x, y, last - 1,
                                           facing="north", open="false", half="top", powered="false")
                else:
                    continue
                face.set_block(x, y, last - 1, state)

        # The shaft lancet has a projecting sill and shoulder stones above the glazing.
        sill, apex = max(4, deck // 2 - 1), deck - 2
        for x in range(center - 1, other + 2):
            middle = center <= x <= other
            face.set_block(x, sill, last, materials.pick("sill", x, sill, last, type="top"))
            for y in range(sill + 1, apex + 1):
                if middle:
                    pane = materials.pick("window_accent" if y == apex else "window", x, y, last - 1)
                    state = _glazing(pane, east=True, west=True, north=False, south=False)
                elif y == apex - 1:
                    state = materials.pick("masonry_stair", x, y, last - 1,
                                           facing="west" if x < center else "east", half="top", shape="straight")
                elif y < apex - 1 and width >= 9:
                    state = _glazing(materials.pick("window", x, y, last - 1),
                                     east=True, west=True, north=False, south=False)
                else:
                    continue
                face.set_block(x, y, last - 1, state)
        canvas.paste(face.rotate_y(turn), offset)

    portal_half = 1 if width >= 9 else 0
    for x in range(center - portal_half, other + portal_half + 1):
        crown = 3 if center <= x <= other else 2
        canvas.fill((x, 1, last - 1), (x, crown, last), "minecraft:air")
        if crown == 2:
            canvas.set_block(x, 3, last, materials.pick("masonry_stair", x, 3, last,
                                                        facing="west" if x < center else "east", half="top"))
    for x in range(center, other + 1):
        canvas.set_block(x, 4, last, materials.pick("accent", x, 4, last))

    # The hatch remains open to the east; the final rung has its own backing
    # above the deck, letting the player step sideways at floor level.
    for y in range(1, deck + 2):
        canvas.set_block(1, y, 2, materials.pick("trim", 1, y, 2))
        canvas.set_block(2, y, 2, "minecraft:ladder[facing=east,waterlogged=false]")
    canvas.set_block(last - 2, 4, 2, materials.pick("trim", last - 2, 4, 2))
    canvas.set_block(last - 2, 3, 2, _suspended_light(materials.pick("light", last - 2, 3, 2)))
    for x in range(1, last):
        state = _with_beam_axis(materials.pick("timber", x, beam, center), "x")
        canvas.set_block(x, beam, center, state)
    canvas.set_block(center, beam - 1, center, "minecraft:bell[attachment=ceiling,facing=south,powered=false]")
    _belfry_roof(canvas, materials, width, beam + 1, height, style)
    return canvas


def _academy_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    if style not in ("arcane", "elven"):
        raise ValueError("style must be 'arcane' or 'elven'")
    materials = _library_materials(style, palette, seed)
    # The Rivendell preset's lightning rod is removed by the Elven filter.
    materials.roles.setdefault("finial", {"minecraft:pale_oak_fence": 1})
    return materials


def _academy_lighting(canvas: VoxelCanvas, candidates: Iterable[tuple[int, int, int]]) -> None:
    """Light dark upper-air samples after installing fixtures on a large canvas.

    Propagate fixture light along open cells and through glazing down to level 8.
    A lit room on the other side of an opaque ceiling cannot mask a dark loft.
    """
    if len(canvas.blocks) <= 10_000:
        return
    emission = {"lantern": 15, "soul_lantern": 10, "torch": 14, "wall_torch": 14,
                "soul_torch": 10, "soul_wall_torch": 10, "end_rod": 14,
                "sea_lantern": 15, "shroomlight": 15, "glowstone": 15,
                "ochre_froglight": 15, "verdant_froglight": 15, "pearlescent_froglight": 15}
    sources = {}
    transparent = {None}  # An absent canvas cell is air.
    for state in set(canvas.blocks.values()):
        name, props = parse_blockstate(state)
        block = name.removeprefix("minecraft:")
        strength = emission.get(block, 0)
        if block == "light":
            strength = int(props.get("level", 15))
        elif block in ("campfire", "soul_campfire") and props.get("lit", "true") == "true":
            strength = 10 if block == "soul_campfire" else 15
        elif block.endswith("candle") and props.get("lit") == "true":
            strength = 3 * int(props.get("candles", 1))
        if strength >= 8:
            sources[state] = strength
        if block in ("light", "glass", "glass_pane") or block.endswith(("_stained_glass", "_glass_pane")):
            transparent.add(state)

    levels = {p: sources[s] for p, s in canvas.blocks.items() if s in sources}

    def spread(queue):
        while queue:
            x, y, z = p = queue.popleft()
            level = levels[p] - 1
            if level < 8:
                continue
            for q in ((x - 1, y, z), (x + 1, y, z), (x, y - 1, z),
                      (x, y + 1, z), (x, y, z - 1), (x, y, z + 1)):
                if level > levels.get(q, 0) and canvas.blocks.get(q) in transparent:
                    levels[q] = level
                    queue.append(q)

    spread(deque(levels))
    for p in candidates:
        if p not in canvas.blocks and p not in levels:
            canvas.set_block(*p, "minecraft:light[level=13]")
            levels[p] = 13
            spread(deque([p]))


def _academy_tower_base(canvas: VoxelCanvas, m: _Materials, radius: int, height: int) -> None:
    """Octagonal masonry, buttressed window bays and a three-wide south porch."""
    ground, _ = _tower_section(radius, True)
    barrel, interior = _tower_section(radius - 1, True)
    for x, z in ground:
        role = "floor" if (x, z) in interior else "foundation"
        canvas.set_block(x, 0, z, m.pick(role, x, 0, z))

    flat_half = math.floor((radius - 0.5) * math.sqrt(2)) - radius + 1
    for x, z in barrel - interior:
        flat = max(abs(x), abs(z)) == radius - 1
        across = min(abs(x), abs(z))
        window_axis = abs(z) > abs(x)
        front = z == radius - 1 and abs(x) <= 1
        for y in range(1, height):
            if front and y <= 3:
                continue
            role = "wall"
            if y == 1:
                role = "foundation"
            elif y in (2, height - 1):
                role = "plinth_cap"
            # Stagger the south windows above the portal. Leave an intact
            # spandrel between vertically stacked lights on the taller shaft.
            phase = (y - (6 if front else 3)) % 9
            if (flat and y >= (6 if front else 3) and y < height - 2
                    and across <= min(1, flat_half - 1) and phase <= 3 - across):
                role = "window_accent" if phase == 3 else "window"
                state = _glazing(m.pick(role, x, y, z), east=window_axis, west=window_axis,
                                 north=not window_axis, south=not window_axis)
            else:
                state = m.pick(role, x, y, z)
            canvas.set_block(x, y, z, state)

    # Pairs of engaged piers turn the corners of each flat. Their broad
    # feet taper to narrower capitals immediately below the projecting deck.
    pier = max(2, flat_half)
    for turn in range(4):
        face = VoxelCanvas()
        for u in (-pier, pier):
            for y in range(1, height):
                if y == 2:
                    state = m.pick("masonry_stair", u, y, radius, facing="north", half="bottom")
                elif y in (1, height - 2, height - 1):
                    state = m.pick("plinth_cap", u, y, radius)
                else:
                    state = m.pick("masonry_wall", u, y, radius)
                face.set_block(u, y, radius, state)
        canvas.paste(face.rotate_y(turn))
    for x in range(-2, 3):
        for z in (radius, radius + 1):
            canvas.set_block(x, 0, z, m.pick("plinth_cap", x, 0, z))
        head = 5 - abs(x)
        for y in range(1 if abs(x) == 2 else head, head + 1):
            if abs(x) == 1:
                state = m.pick("masonry_stair", x, y, radius, half="top",
                               facing="west" if x < 0 else "east")
            else:
                state = m.pick("accent" if x == 0 else "trim", x, y, radius)
            canvas.set_block(x, y, radius, state)
        canvas.set_block(x, head, radius - 1, m.pick("trim", x, head, radius - 1))


def _academy_spiral(canvas: VoxelCanvas, m: _Materials, center_x: int, deck_y: int, *,
                    west_landing: bool = False) -> None:
    """Cantilever successive quarter-flights from a continuous timber newel."""
    loop = ([(x, 2) for x in (0, -1, -2)] + [(-2, z) for z in (1, 0, -1, -2)]
            + [(x, -2) for x in (-1, 0, 1, 2)] + [(2, z) for z in (-1, 0, 1, 2)]
            + [(1, 2)])
    facings = {(-1, 0): "west", (1, 0): "east", (0, -1): "north", (0, 1): "south"}
    canvas.fill((center_x, 1, 0), (center_x, deck_y - 1, 0), m.pick("timber", center_x, 1, 0))
    y = 0
    index = 0
    if west_landing:
        # End the observatory flight outboard of the instrument, even when
        # changing the height by just one tread. There are 12 rises per turn.
        index = loop.index((-2, -1))
        for _ in range((deck_y - 1) % 12):
            index = (index - 1) % len(loop)
            if all(abs(value) == 2 for value in loop[index]):
                index -= 1
    while y < deck_y:
        x, z = loop[index % len(loop)]
        nx, nz = loop[(index + 1) % len(loop)]
        corner = abs(x) == abs(z) == 2
        if not corner:
            y += 1
        px = center_x + x
        if 0 < deck_y - y <= 3:
            canvas.set_block(px, deck_y, z, "air")
        if not corner:
            # A cross-bearer returns to the newel wholly inside the stair
            # well. The first and last bearers seat in the two floor plates.
            by = y - 1
            bx, bz = (0, z) if abs(x) == 2 else (x, 0)
            beam = m.pick("timber", px, by, z)
            canvas.line((center_x, by, 0), (center_x + bx, by, bz),
                        _with_beam_axis(beam, "x" if bx else "z"))
            canvas.line((center_x + bx, by, bz), (px, by, z),
                        _with_beam_axis(beam, "x" if x != bx else "z"))
        if corner:
            state = m.pick("floor", px, y, z)
        else:
            state = m.pick("masonry_stair", px, y, z, facing=facings[nx - x, nz - z], half="bottom")
        canvas.set_block(px, y, z, state)
        index += 1


def _wizard_study(canvas: VoxelCanvas, m: _Materials, radius: int, y0: int) -> None:
    stage = radius + 1
    disk, inside = _tower_section(stage, True)
    lower, _ = _tower_section(radius - 1, True)
    bay = max(2, math.floor((stage + 0.5) * math.sqrt(2)) - stage)
    for x, z in disk:
        rim = (x, z) not in inside
        canvas.set_block(x, y0, z, m.pick("trim" if rim else "floor", x, y0, z))
        if (x, z) not in lower:
            facing = _toward_tower_axis(x, z)
            # Diagonal and axial console pairs leave dark pockets under the jetty.
            across = min(abs(x), abs(z))
            if across == 0 or abs(across - bay) <= 1 or abs(abs(x)-abs(z)) <= 1:
                canvas.set_block(x, y0 - 1, z, m.pick(
                    "masonry_stair", x, y0 - 1, z, facing=facing, half="top"))
        if not rim:
            continue
        window_axis = abs(z) > abs(x)
        across = min(abs(x), abs(z))
        flat = max(abs(x), abs(z)) == stage
        for dy in range(1, 7):
            y = y0 + dy
            if flat and across < bay and 2 <= dy <= 5 and across <= (5 - dy) * bay // 3:
                role = "window_accent" if (across == 0 and dy != 3) else "window"
                state = _glazing(m.pick(role, x, y, z), east=window_axis, west=window_axis,
                                 north=not window_axis, south=not window_axis)
            elif (dy in (1, 6) or (flat and across == bay)
                  or (not flat and abs(abs(x) - abs(z)) <= 1)
                  or (not flat and abs(abs(x) - abs(z)) == abs(7 - 2 * dy))):
                state = m.pick("timber", x, y, z)
                if dy in (1, 6):
                    state = _with_beam_axis(state, "x" if window_axis else "z")
            else:
                state = m.pick("upper_wall", x, y, z)
            canvas.set_block(x, y, z, state)

    # Full-width projecting window stools and an external drip mould.
    for turn in range(4):
        face = VoxelCanvas()
        for x in range(1 - bay, bay):
            face.set_block(x, y0 + 1, stage + 1, m.pick("sill", x, y0 + 1, stage + 1))
            cap_y = y0 + 6 - min(2, (3 * abs(x)) // bay)
            face.set_block(x, cap_y, stage + 1,
                           m.pick("masonry_slab", x, cap_y, stage + 1, type="top"))
        canvas.paste(face.rotate_y(turn))
    for x in range(2 - radius, radius - 1):
        for dy in range(1, 3 if abs(x) > 1 else 2):
            canvas.set_block(x, y0 + dy, 1 - radius, "bookshelf")
    canvas.set_block(1 - radius, y0 + 1, -1, "cartography_table")
    canvas.set_block(1 - radius, y0 + 1, 0, "lectern[facing=east,has_book=false,powered=false]")
    canvas.set_block(radius - 2, y0 + 1, 0, "enchanting_table")
    for side in (-1, 1):
        x = side * (radius - 2)
        canvas.set_block(x, y0 + 1, -2, m.pick("floor", x, y0 + 1, -2))
        canvas.set_block(x, y0 + 2, -2, "candle[candles=3,lit=true,waterlogged=false]")
    canvas.fill((-stage, y0 + 6, 0), (stage, y0 + 6, 0),
                _with_beam_axis(m.pick("timber"), "x"))
    canvas.set_block(0, y0 + 5, 0, _suspended_light(m.pick("light")))


def _wizard_spire(canvas: VoxelCanvas, m: _Materials, radius: int, eave: int, style: str) -> None:
    """Swept octagonal skirt, attenuated crooked cap and a mineral finial."""
    rise = radius * 2
    above_interior = set()
    for level in range(rise, -1, -1):
        t = level / rise
        r = round(radius * (1 - t) ** 1.5)
        shift = (int(t >= .53) + int(t >= .82), -int(t >= .69))
        disk, interior = _tower_section(r, True)
        y = eave + level
        for u, v in disk:
            x, z = u + shift[0], v + shift[1]
            if (x, z) in above_interior and (u, v) in interior:
                continue
            if level == 0 and (u, v) not in interior:
                state = m.pick("roof_stair", x, y, z, facing=_toward_tower_axis(u, v), half="bottom")
            elif level and r >= 2 and (u == 0 or v == 0) and (u, v) not in interior:
                state = m.pick("roof_stair", x, y, z, facing=_toward_tower_axis(u, v), half="bottom")
            elif level >= rise - 2:
                state = m.pick("accent" if level == rise - 1 else "trim", x, y, z)
            else:
                state = m.pick("roof", x, y, z)
            canvas.set_block(x, y, z, state)
        above_interior = {(u + shift[0], v + shift[1]) for u, v in interior}
    # Two narrow dormers pierce the long roof skirt. Extend their little
    # ridges back into the slope and give the glazed reveals full side cheeks.
    for turn in (0, 2):
        dormer = VoxelCanvas()
        for u in range(-2, 3):
            cap = 4 - abs(u)
            for level in range(1, cap):
                y = eave + level
                backing = round(radius * (1 - level / rise) ** 1.5)
                for z in range(backing - 1, radius):
                    if u == 0:
                        px, pz = (u, z) if turn == 0 else (-u, -z)
                        canvas.set_block(px, y, pz, "air")
                    else:
                        dormer.set_block(u, y, z, m.pick("timber", u, y, z))
                front = radius - 1
                if u == 0 and level > 1:
                    glass = m.pick("window_accent", u, y, front)
                    dormer.set_block(u, y, front, _glazing(glass, east=True, west=True,
                                                           north=False, south=False))
                else:
                    dormer.set_block(u, y, front, m.pick("timber", u, y, front))
            backing = round(radius * (1 - cap / rise) ** 1.5)
            for z in range(backing - 1, radius + 1):
                state = (m.pick("roof_slab", u, eave + cap, z, type="bottom") if u == 0 else
                         m.pick("wood_stair", u, eave + cap, z,
                                facing="east" if u < 0 else "west", half="bottom"))
                dormer.set_block(u, eave + cap, z, state)
        canvas.paste(dormer.rotate_y(turn))
    top = eave + rise
    canvas.set_block(2, top + 1, -1, m.pick("finial") if style == "elven" else "amethyst_block")
    canvas.set_block(2, top + 2, -1, "end_rod[facing=up]" if style == "elven" else "amethyst_cluster[facing=up]")


def build_wizard_tower(radius: int = 6, shaft_height: int = 14, *,
                       style: Literal["arcane", "elven"] = "arcane",
                       palette: PaletteSpec | None = None, seed: int = 0,
                       floating_decor: bool = False) -> VoxelCanvas:
    """South-entry octagonal tower, with a timber study at y=shaft_height.

    Start the spiral at (0,1,2). Reserve radius+2 for the eaves, radius+6
    east/west for the optional detached crystals. The tip leans east and north.
    """
    _dimension("radius", radius, 5)
    _dimension("shaft_height", shaft_height, 9)
    if type(floating_decor) is not bool:
        raise ValueError("floating_decor must be a boolean")
    m = _academy_materials(style, palette, seed)
    canvas = VoxelCanvas()
    _academy_tower_base(canvas, m, radius, shaft_height)
    _wizard_study(canvas, m, radius, shaft_height)
    _academy_spiral(canvas, m, 0, shaft_height)
    _wizard_spire(canvas, m, radius + 2, shaft_height + 7, style)
    # Light the winding shaft from brackets on alternating walls.
    for index, y in enumerate(range(4, shaft_height - 1, 5)):
        x = (-1 if index % 2 else 1) * (radius - 2)
        canvas.set_block(x, y, 0, m.pick("masonry_slab", x, y, 0, type="bottom"))
        canvas.set_block(x, y - 1, 0, _suspended_light(m.pick("light", x, y - 1, 0)))
    if floating_decor:
        for sign, lift in ((-1, 0), (1, 5)):
            x, y, z = sign * (radius + 5), shaft_height + 4 + lift, -sign * 2
            canvas.fill((x, y, z), (x, y + 1, z), "amethyst_block")
            canvas.set_block(x, y - 1, z, "amethyst_cluster[facing=down]")
            canvas.set_block(x, y + 2, z, "amethyst_cluster[facing=up]")
            canvas.set_block(x + sign, y, z, "amethyst_cluster[facing=east]" if sign > 0
                             else "amethyst_cluster[facing=west]")
    def interior_samples():
        for x in range(3 - radius, radius - 2, 4):
            for z in range(3 - radius, radius - 2, 4):
                if abs(x) + abs(z) <= radius:
                    for y in range(5, shaft_height + 6, 5):
                        yield x, y, z
        # Along the broad skirt, sample the enclosed loft. Above the first
        # eastward bend only a narrow hollow flue remains.
        for level in range(2, radius + 2, 4):
            yield 0, shaft_height + 7 + level, 0

    _academy_lighting(canvas, interior_samples())
    return canvas


def _observatory_shell(canvas: VoxelCanvas, m: _Materials, radius: int, spring: int,
                       style: str, palette: PaletteSpec | None) -> None:
    """Lap the shell inward and leave a three-block sky slit past the pole."""
    factory_copper = style == "arcane" and (palette is None or
                     isinstance(palette, Mapping) and "roof" not in palette)
    panel = "minecraft:waxed_oxidized_cut_copper"
    rib = "minecraft:waxed_weathered_cut_copper" if style == "arcane" else "minecraft:smooth_quartz"
    lip = "minecraft:waxed_exposed_cut_copper" if style == "arcane" else "minecraft:chiseled_quartz_block"
    above_inside = set()
    for level in range(radius, -1, -1):
        # Slice a hemisphere half a block above its mathematical equator:
        # the uppermost course consequently retains a small, open polar rim.
        ring_r = round((radius + 1) * math.sqrt(1 - (level / (radius + .5)) ** 2))
        disk, interior = _tower_section(ring_r, False)
        y = spring + level
        for x, z in disk:
            if (abs(x) <= 1 and z >= -1) or ((x, z) in above_inside and (x, z) in interior):
                continue
            if (abs(x) == 2 and z >= -2) or (z == -2 and abs(x) <= 2):
                state = lip
            elif x == 0 or z == 0 or abs(x) == abs(z):
                state = rib
            else:
                state = panel if factory_copper else m.pick("roof", x, y, z)
            canvas.set_block(x, y, z, state)
        above_inside = interior


def _observatory_instrument(canvas: VoxelCanvas, m: _Materials, y: int, style: str) -> None:
    """A meridian circle and equatorial ring around an inclined sighting tube."""
    ring = "minecraft:smooth_quartz" if style == "elven" else "minecraft:waxed_exposed_cut_copper"
    ring_slab = "minecraft:smooth_quartz_slab" if style == "elven" else "minecraft:waxed_exposed_cut_copper_slab"
    canvas.set_block(0, y + 1, 0, m.pick("trim"))
    canvas.set_block(0, y + 2, 0, m.pick("timber"))
    for sign in (-1, 1):
        # Seven stepped pieces describe each half of the standing ring.
        canvas.set_block(sign, y + 2, 0, with_properties(ring_slab, type="top"))
        canvas.set_block(sign, y + 3, 0, with_properties(ring_slab, type="bottom"))
        canvas.set_block(2*sign, y + 3, 0, ring)
        canvas.set_block(2*sign, y + 4, 0, _with_beam_axis(m.pick("timber"), "x"))
        canvas.set_block(2*sign, y + 5, 0, ring)
        canvas.set_block(sign, y + 5, 0, with_properties(ring_slab, type="top"))
        for x, z in ((2*sign, 1), (2*sign, -1), (sign, 1), (sign, -1)):
            canvas.set_block(x, y + 4, z, with_properties(ring_slab, type="top"))
    for x in (-1, 0, 1):
        canvas.set_block(x, y + 6, 0, with_properties(ring_slab, type="bottom"))
    for z in (-1, 1):
        canvas.set_block(0, y + 4, z, _with_beam_axis(m.pick("timber"), "z"))
    canvas.set_block(0, y + 3, -1, m.pick("trim"))
    canvas.set_block(0, y + 4, 0, "amethyst_block")
    canvas.set_block(0, y + 5, 1, ring)
    canvas.set_block(0, y + 5, 2, "end_rod[facing=south]" if style == "elven"
                     else "light_blue_stained_glass")


def build_observatory_dome(radius: int = 8, gallery_height: int = 7, *,
                           style: Literal["arcane", "elven"] = "arcane",
                           palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """South-entry drum and a stair to a star-chart floor at y=gallery_height.

    The open meridian extends over the south half of the dome past the pole.
    The crown is at y=gallery_height+3+radius. Reserve radius+2 in plan.
    """
    _dimension("radius", radius, 6)
    _dimension("gallery_height", gallery_height, 5)
    m = _academy_materials(style, palette, seed)
    canvas = VoxelCanvas()
    _academy_tower_base(canvas, m, radius, gallery_height)
    disk, inside = _tower_section(radius + 1, False)
    smaller, _ = _tower_section(radius - 1, True)
    drum = disk - inside
    y = gallery_height
    metal = style == "arcane"
    inlay = "minecraft:waxed_weathered_cut_copper" if metal else "minecraft:dark_prismarine"
    for x, z in disk:
        cardinal = (x == 0 or z == 0)
        diagonal = abs(x) == abs(z)
        if (x, z) in drum:
            floor = m.pick("trim", x, y, z)
        elif cardinal or diagonal:
            floor = inlay
        elif abs(math.hypot(x, z) - radius * .64) <= .45:
            floor = m.pick("accent", x, y, z)
        else:
            floor = m.pick("floor", x, y, z)
        canvas.set_block(x, y, z, floor)
        if (x, z) not in smaller and (cardinal or abs(abs(x) - abs(z)) <= 1):
            canvas.set_block(x, y - 1, z, m.pick(
                "masonry_stair", x, y - 1, z, facing=_toward_tower_axis(x, z), half="top"))
    # An open annular gallery separates the fixed masonry from the rotating shell.
    for x, z in drum:
        theta = math.atan2(z, x)
        pitch = math.pi / (4 * max(1, radius // 7))
        pier = abs((theta + pitch / 2) % pitch - pitch / 2) * radius < .7
        if pier:
            canvas.set_block(x, y + 1, z, m.pick("plinth_cap", x, y + 1, z))
            canvas.set_block(x, y + 2, z, m.pick("timber", x, y + 2, z))
        else:
            guard = m.pick("railing", x, y + 1, z)
            if parse_blockstate(guard)[0].endswith("_fence"):
                guard = with_properties(guard, **{
                    k: str((x+dx, z+dz) in drum).lower()
                    for k, dx, dz in (("east", 1, 0), ("west", -1, 0),
                                      ("north", 0, -1), ("south", 0, 1))})
            canvas.set_block(x, y + 1, z, guard)
    _observatory_shell(canvas, m, radius, y + 3, style, palette)
    # Project the running rail below the equator, clear of both shutters.
    eave, _ = _tower_section(radius + 2, False)
    for x, z in eave - disk:
        if abs(x) > 1 or z < -1:
            canvas.set_block(x, y + 3, z, m.pick("masonry_slab", x, y+3, z, type="bottom"))
    # Put the stair against the west side so the ground entrance and central
    # instrument remain on the open sightline from the south.
    _academy_spiral(canvas, m, 5 - radius, y, west_landing=True)
    _observatory_instrument(canvas, m, y, style)
    for sign in (-1, 1):
        x, z = sign * 2, 2-radius
        canvas.set_block(x, 1, z, "bookshelf")
        canvas.set_block(x, 2, z, m.pick("light") if style == "elven" else "lantern[hanging=false]")
        canvas.set_block(x, y + 1, z, "cartography_table" if sign > 0 else "bookshelf")
        canvas.set_block(x, y + 2, z, "candle[candles=2,lit=true,waterlogged=false]")
        # A star set into the gallery floor shines into the lower map room.
        canvas.set_block(radius - 3, y, sign * 3, "sea_lantern")
    _academy_lighting(canvas, ((x, b, z) for x in range(3-radius, radius-2, 4)
                              for z in range(3-radius, radius-2, 4)
                              if abs(x) + abs(z) <= radius and (abs(x) > 1 or z < -1)
                              for b in range(3, y+3+int(math.sqrt(max(0, radius**2-x*x-z*z))), 5)))
    return canvas


def _academy_classroom_frame(canvas: VoxelCanvas, mat: _Materials, width: int, depth: int,
                            eave: int, style: str, *, stone_piers: bool) -> list[int]:
    """Set the common floor, bay axes, recessed side windows and south portal."""
    cx = width // 2
    count = max(3, (depth - 3) // 5)
    bays = [1 + i * (depth - 3) // count for i in range(count + 1)]
    for x in range(width):
        for z in range(depth):
            outside = min(x, z, width - 1 - x, depth - 1 - z) <= 1
            role = "foundation" if outside else "floor"
            if not outside and abs(x - cx) == 1:
                role = "plinth_cap"
            canvas.set_block(x, 0, z, mat.pick(role, x, 0, z))

    for x, edge in ((1, 0), (width - 2, width - 1)):
        for a, b in zip(bays, bays[1:]):
            for z in range(a + 1, b):
                shoulder = min(z - a, b - z)
                head = min(eave - 1, eave - 3 + shoulder)
                for y in range(1, eave + 1):
                    if 3 <= y <= head:
                        accent = y == head or (y == 4 and z == (a + b) // 2)
                        glass = mat.pick("window_accent" if accent else "window", x, y, z)
                        block = _glazing(glass, east=False, west=False, north=True, south=True)
                    else:
                        block = mat.pick("wall" if y < 3 else "upper_wall", x, y, z)
                    canvas.set_block(x, y, z, block)
                canvas.set_block(edge, 2, z, mat.pick("sill", edge, 2, z, type="top"))
                if shoulder == 1:
                    if style == "elven":
                        canvas.set_block(edge, 3, z, _persistent_leaves(mat.pick("planter", edge, 3, z)))
                    else:
                        facing = "west" if edge == 0 else "east"
                        canvas.set_block(edge, 3, z, mat.pick("shutter", edge, 3, z, facing=facing))
        for z in bays:
            for y in range(1, eave + 1):
                state = mat.pick("trim" if stone_piers else "timber", x, y, z)
                canvas.set_block(x, y, z, state)
                if y <= 2 or y > eave - 3:
                    role = "foundation" if y <= 2 else "masonry_stair"
                    props = {} if y <= 2 else {"facing": "east" if edge == 0 else "west", "half": "top"}
                    canvas.set_block(edge, y, z, mat.pick(role, edge, y, z, **props))

    for z, edge in ((1, 0), (depth - 2, depth - 1)):
        south = bool(edge)
        for x in range(1, width - 1):
            offset = abs(x - cx)
            for y in range(1, eave + 1):
                if south and offset <= 1 and y <= 4 - offset:
                    continue
                if 1 < offset <= 4 and 3 <= y <= eave - abs(offset - 3) - 1:
                    glass = mat.pick("window" if y < eave - 2 else "window_accent", x, y, z)
                    block = _glazing(glass, east=True, west=True, north=False, south=False)
                else:
                    role = "trim" if offset == 5 else ("upper_wall" if y > 2 else "wall")
                    block = mat.pick(role, x, y, z)
                canvas.set_block(x, y, z, block)
        if south:
            for dx in range(-2, 3):
                x = cx + dx
                head = 5 - abs(dx)
                for y in range(1 if abs(dx) == 2 else head, head + 1):
                    canvas.set_block(x, y, edge, mat.pick("trim", x, y, edge))
                canvas.set_block(x, head + 1, edge, mat.pick(
                    "masonry_stair", x, head + 1, edge, facing="east" if dx < 0 else "west",
                    half="bottom") if dx else mat.pick("accent", x, head + 1, edge))
    return bays


def _academy_classroom_stairs(canvas: VoxelCanvas, mat: _Materials, x: int, foot_z: int,
                             direction: int, rise: int) -> None:
    """Connect two-wide treads by their risers. The level landing follows the last tread."""
    facing = "south" if direction == 1 else "north"
    for y in range(1, rise + 1):
        z = foot_z + direction * y
        for lane in (x, x + 1):
            canvas.set_block(lane, y - 1, z, mat.pick("timber", lane, y - 1, z))
            canvas.set_block(lane, y, z, mat.pick("wood_stair", lane, y, z,
                                                  facing=facing, half="bottom", shape="straight"))


def build_alchemist_workshop(
    width: int = 15, depth: int = 19, *, style: Literal["arcane", "elven"] = "arcane",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Make a glazed still-house with a north hearth and a reachable drying loft.

    Width >=13, depth >=17. The south portal is at (width//2,1,depth-1).
    Approach the western working counter at x=3,z=depth//2+1. On x=width-4,
    ascend north from grade at z=depth//3+6 to the y=5 loft at z=depth//3.
    The Elven still uses a contained spring, glass receiver and wooden herb racks.
    """
    _dimension("width", width, 13)
    _dimension("depth", depth, 17)
    mat = _academy_materials(style, palette, seed)
    canvas = VoxelCanvas()
    eave, cx, loft = 8, width // 2, depth // 3
    bays = _academy_classroom_frame(canvas, mat, width, depth, eave, style, stone_piers=False)
    profile = "curved" if style == "elven" else "steep_gothic"
    rise = min(8, (width - 1) // 2)
    roof = build_pitched_roof(width - 2, depth - 2, rise, style=profile,
                              palette=mat.roles, seed=seed)
    canvas.paste(roof, (1, eave, 1))
    roof_y = [eave + _roof_course(profile, min(x, width - 1 - x) / ((width - 1) // 2), rise)
              for x in range(width)]
    for x in range(1, width - 1):
        for z in (1, depth - 2):
            for y in range(eave, roof_y[x]):
                offset = abs(x - cx)
                if offset <= 1 and eave + 1 <= y <= min(eave + 3 - offset, roof_y[x] - 2):
                    glass = mat.pick("window_accent", x, y, z)
                    block = _glazing(glass, east=True, west=True, north=False, south=False)
                elif y == eave or x == cx:
                    block = _with_beam_axis(mat.pick("timber", x, y, z), "x" if y == eave else "y")
                else:
                    block = mat.pick("upper_wall", x, y, z)
                canvas.set_block(x, y, z, block)
        for z in bays[1:-1]:
            y = max(eave, roof_y[x] - 1)
            canvas.set_block(x, y, z, _with_beam_axis(mat.pick("timber", x, y, z), "x"))

    # A glazed west-facing dormer brings daylight directly to the ingredients counter.
    dormer_z = depth * 3 // 5
    for dz in range(-2, 3):
        z = dormer_z + dz
        top = eave + 4 - abs(dz)
        for x in range(1, cx):
            if roof_y[x] >= top:
                break
            for y in range(roof_y[x], top):
                if x == 1 or abs(dz) == 2:
                    if x == 1 and abs(dz) < 2 and y > eave:
                        block = _glazing(mat.pick("window", x, y, z), east=False, west=False,
                                         north=True, south=True)
                    else:
                        block = mat.pick("upper_wall", x, y, z)
                    canvas.set_block(x, y, z, block)
                elif y == roof_y[x]:
                    canvas.set_block(x, y, z, "air")
            canvas.set_block(x, top - 1, z, mat.pick("roof", x, top - 1, z))
            state = (mat.pick("roof_stair", x, top, z, facing="south" if dz < 0 else "north",
                              half="bottom") if dz else mat.pick("roof_slab", x, top, z, type="bottom"))
            canvas.set_block(x, top, z, state)

    for x in range(2, width - 2):
        for z in range(2, loft + 1):
            canvas.set_block(x, 5, z, mat.pick("floor", x, 5, z))
        if x not in (width - 4, width - 5):
            canvas.set_block(x, 6, loft, mat.pick("railing", x, 6, loft,
                                                 east=str(x < width - 6).lower(),
                                                 west=str(x > 2 and x != width - 3).lower()))
    _academy_classroom_stairs(canvas, mat, width - 5, loft + 6, -1, 5)

    # A hood takes the hearth up through the loft and out beside the main ridge.
    for x in (3, 5):
        canvas.fill((x, 1, 2), (x, 3, 2), mat.pick("trim", x, 2, 2))
    canvas.fill((3, 4, 2), (5, 4, 3), mat.pick("plinth_cap", 4, 4, 3))
    canvas.fill((4, 1, 2), (4, 4, 2), mat.pick("foundation", 4, 1, 2))
    cap_y = max(roof_y[3:6]) + 3
    flue = build_capped_flue(cap_y - 5, shaft=mat.pick("masonry_wall", 4, 5, 2),
                             shutter=mat.pick("shutter", 4, cap_y, 2))
    canvas.paste(flue, (4, 5, 2))
    if style == "arcane":
        canvas.set_block(4, 1, 3, "campfire[facing=south,lit=true]")
        canvas.set_block(4, 2, 3, "water_cauldron[level=3]")
    else:
        canvas.set_block(4, 1, 3, "ochre_froglight")
        for x, z in ((3, 3), (5, 3), (4, 2), (4, 4)):
            canvas.set_block(x, 2, z, mat.pick("trim", x, 2, z))
        canvas.set_block(4, 2, 3, "water[level=0]")
        canvas.set_block(5, 1, 4, mat.pick("masonry_stair", 5, 1, 4, facing="west", half="bottom"))

    counter_z = depth // 2 + 1
    herbs = ("potted_fern", "potted_crimson_fungus", "potted_flowering_azalea_bush")
    for z in range(max(5, counter_z - 2), depth - 3):
        canvas.set_block(2, 1, z, "barrel[facing=east]")
        if z in (counter_z, counter_z + 2):
            canvas.set_block(2, 2, z, "brewing_stand")
        elif style == "elven" and z == counter_z + 1:
            canvas.set_block(2, 2, z, "light_blue_stained_glass")
            canvas.set_block(2, 3, z, "end_rod[facing=up]")
        elif z % 2:
            canvas.set_block(2, 2, z, herbs[z % len(herbs)])
    for x in range(2, width - 3):
        if x in (3, 4, 5):
            continue
        canvas.set_block(x, 6, 2, "barrel[facing=south]")
        if x % 3 != 0:
            canvas.set_block(x, 7, 2, herbs[x % len(herbs)])
    # Individual tray brackets and the recipe stand face the working aisle.
    for z in range(counter_z - 2, depth - 3, 3):
        canvas.set_block(2, 4, z, mat.pick("masonry_slab", 2, 4, z, type="top"))
        canvas.set_block(2, 5, z, herbs[(z + 1) % len(herbs)])
    canvas.set_block(width - 4, 1, depth - 4, "lectern[facing=west]")
    sign_x = cx + 4
    canvas.set_block(sign_x, 6, depth - 1, _with_beam_axis(mat.pick("timber"), "z"))
    canvas.set_block(sign_x, 5, depth - 1, mat.pick("railing", sign_x, 5, depth - 1))
    canvas.set_block(sign_x, 4, depth - 1,
                     "cyan_stained_glass" if style == "elven" else "magenta_stained_glass")
    for z in bays[1:-1]:
        canvas.set_block(2, 7, z, mat.pick("trim", 2, 7, z))
        canvas.set_block(2, 6, z, _suspended_light(mat.pick("light", 2, 6, z)))
    for x in range(7, width - 5, 6):
        canvas.set_block(x, 4, loft, _suspended_light(mat.pick("light", x, 4, loft)))
    _academy_lighting(canvas, ((x, y, z) for x in range(3, width - 2, 6)
                              for z in range(3, depth - 2, 6)
                              for y in (3 if z <= loft else eave - 2, roof_y[x] - 3)))
    return canvas


def build_academy_lecture_hall(
    width: int = 23, depth: int = 27, *, style: Literal["arcane", "elven"] = "arcane",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a clerestory-lit teaching hall with banked seats around a north dais.

    Width >=19 and depth >=23. Enter at (width//2,1,depth-1). Follow the level
    central aisle to the dais at (width//2,2,5). The rear viewing gallery has
    floor y=6. Its east stair climbs south on x=width-5 and width-4, from
    grade at z=depth-13 to the level landing at z=depth-6.
    """
    _dimension("width", width, 19)
    _dimension("depth", depth, 23)
    mat = _academy_materials(style, palette, seed)
    canvas = VoxelCanvas()
    cx, eave = width // 2, 15
    piers = _academy_classroom_frame(canvas, mat, width, depth, 8, style, stone_piers=True)
    profile = "curved" if style == "elven" else "steep_gothic"
    nave_width = width - 10
    run = (nave_width + 1) // 2
    rise = min(9, run + 1)
    roof = build_pitched_roof(nave_width, depth - 2, rise, style=profile,
                              palette=mat.roles, seed=seed)
    canvas.paste(roof, (5, eave, 1))
    left, right = 5, width - 6

    # Low aisle roofs gather against the vertical, glazed clerestory.
    for inset in range(6):
        y = 8 + (inset + 1) // 2
        for x, facing in ((inset, "east"), (width - 1 - inset, "west")):
            for z in range(depth):
                bottom = y - 1
                back = "roof_stair" if inset == 0 else "roof"
                props = {"half": "top", "facing": facing} if inset == 0 else {}
                canvas.set_block(x, bottom, z, mat.pick(back, x, bottom, z, **props))
                canvas.set_block(x, y, z, mat.pick("roof_stair", x, y, z, half="bottom", facing=facing))
            for z in (1, depth - 2):
                for under in range(8, y - 1):
                    canvas.set_block(x, under, z, mat.pick("upper_wall", x, under, z))
    for x in (left, right):
        edge = x - 1 if x == left else x + 1
        inward = "east" if x == left else "west"
        for a, b in zip(piers, piers[1:]):
            for z in range(a + 1, b):
                shoulder = min(z - a, b - z)
                arch = min(10, 7 + shoulder)
                for y in range(arch, eave + 1):
                    if 12 <= y <= min(eave - 1, 12 + shoulder):
                        glass = mat.pick("window_accent" if y == 12 + shoulder else "window", x, y, z)
                        block = _glazing(glass, east=False, west=False, north=True, south=True)
                    else:
                        block = mat.pick("plinth_cap" if y == arch else "upper_wall", x, y, z)
                    canvas.set_block(x, y, z, block)
                if shoulder == 1:
                    canvas.set_block(x, arch - 1, z, mat.pick(
                        "masonry_stair", x, arch - 1, z, facing="north" if z == a + 1 else "south",
                        half="top"))
        for z in piers:
            for y in range(1, eave + 1):
                role = "plinth_cap" if y in (1, 6, 7, 11, eave) else "trim"
                canvas.set_block(x, y, z, mat.pick(role, x, y, z))
                if y >= 11:
                    canvas.set_block(edge, y, z, mat.pick(
                        "masonry_stair", edge, y, z, facing=inward, half="top") if y == eave else
                        mat.pick("plinth_cap", edge, y, z))

    # Three graduated lancets form a teaching window above each end of the room.
    for x in range(left, right + 1):
        offset = abs(x - cx)
        top = eave + _roof_course(profile, min(x - left + 1, right - x + 1) / run, rise)
        for z, edge in ((1, 0), (depth - 2, depth - 1)):
            for y in range(8, top):
                window_head = eave + 3 - offset
                if offset <= 3 and 10 <= y <= window_head and offset != 2:
                    glass = mat.pick("window_accent" if (x + y) % 4 == 0 else "window", x, y, z)
                    block = _glazing(glass, east=True, west=True, north=False, south=False)
                elif offset == 2 or y in (8, 9):
                    block = mat.pick("trim", x, y, z)
                else:
                    block = mat.pick("upper_wall", x, y, z)
                canvas.set_block(x, y, z, block)
            if x in (left, right):
                for y in range(1, top):
                    canvas.set_block(x, y, edge, mat.pick("plinth_cap", x, y, edge))
            elif offset <= 3:
                head = min(top - 2, eave + 4 - offset)
                canvas.set_block(x, head, edge, mat.pick(
                    "masonry_stair", x, head, edge, facing="east" if x < cx else "west", half="bottom"))
        for z in piers[1:-1]:
            canvas.set_block(x, top - 1, z, _with_beam_axis(mat.pick("timber", x, top - 1, z), "x"))

    # A broad demonstration platform, a teacher's lectern and angled specimen tables.
    radius = min(5, cx - 4)
    for x in range(cx - radius, cx + radius + 1):
        offset = abs(x - cx)
        for z in range(2, 7 if offset < radius else 6):
            canvas.set_block(x, 1, z, mat.pick("floor" if offset < radius else "plinth_cap", x, 1, z))
        if offset < radius:
            canvas.set_block(x, 1, 7, mat.pick("masonry_stair", x, 1, 7, facing="north", half="bottom"))
    canvas.set_block(cx, 2, 3, "lectern[facing=north]")
    for dx, specimen in ((-3, "amethyst_cluster[facing=up]"), (3, "potted_flowering_azalea_bush")):
        x = cx + dx
        canvas.set_block(x, 2, 3, mat.pick("masonry_slab", x, 2, 3, type="top"))
        canvas.set_block(x, 3, 3, specimen)
        canvas.set_block(x, 2, 2, "bookshelf")

    # Bench ends turn toward the demonstration. Two radial stepped aisles flank
    # the straight entrance aisle; every third course is a level seat terrace.
    rows = list(range(9, depth - 8, 3))
    for i, row in enumerate(rows):
        level = i * 4 // max(4, len(rows) - 1)
        previous = max(0, i - 1) * 4 // max(4, len(rows) - 1)
        for x in range(4, width - 5):
            offset = abs(x - cx)
            if offset < 2:
                continue
            bend = min(2, (offset - 2) // 3)
            center_z = row - bend
            for z in range(center_z - 1, center_z + 2):
                if level:
                    canvas.set_block(x, level, z, mat.pick("floor", x, level, z))
                    if level > 1 and (offset == 2 or x in (4, width - 6) or i == len(rows) - 1):
                        canvas.set_block(x, level - 1, z, mat.pick("wall", x, level - 1, z))
            if offset == 2:
                if level > previous:
                    z = center_z - 1
                    canvas.set_block(x, level, z, mat.pick("wood_stair", x, level, z,
                                                          facing="south", half="bottom"))
            elif (x not in (left, right) or center_z + 1 not in piers):
                z = center_z + 1
                canvas.set_block(x, level + 1, z, mat.pick("wood_stair", x, level + 1, z,
                                                          facing="south", half="bottom", shape="straight"))

    for x in range(2, width - 2):
        for z in range(depth - 6, depth - 2):
            canvas.set_block(x, 6, z, mat.pick("floor", x, 6, z))
        if x not in (width - 5, width - 4):
            canvas.set_block(x, 7, depth - 6, mat.pick("railing", x, 7, depth - 6,
                                                       east=str(x < width - 6).lower(),
                                                       west=str(x > 2 and x != width - 3).lower()))
    for x in (3, width - 4):
        canvas.fill((x, 1, depth - 5), (x, 5, depth - 5), mat.pick("timber", x, 3, depth - 5))
    _academy_classroom_stairs(canvas, mat, width - 5, depth - 13, 1, 6)
    for x in range(5, cx - 1, 3):
        canvas.set_block(x, 7, depth - 3, mat.pick("wood_stair", x, 7, depth - 3,
                                                  facing="south", half="bottom"))
    # Pendant brackets meet both piers; the middle chandelier hangs from a collar tie.
    for x in (left + 1, right - 1):
        for z in piers[1:-1]:
            canvas.set_block(x, 7, z, mat.pick("trim", x, 7, z))
            canvas.set_block(x, 6, z, _suspended_light(mat.pick("light", x, 6, z)))
    for i, z in enumerate(piers[1:-1]):
        for x in range(left, right + 1):
            canvas.set_block(x, eave, z, _with_beam_axis(mat.pick("timber", x, eave, z), "x"))
        if i % 2 == 0:
            chandelier = build_chandelier("elven_natural" if style == "elven" else "gothic_grand",
                                          drop=5, radius=2, palette=mat.roles, seed=seed + i)
            canvas.paste(chandelier, (cx, eave, z))
    roof_probe = {x: eave - 3 + _roof_course(profile, min(x - left + 1, right - x + 1) / run, rise)
                  for x in range(left + 1, right, 6)}
    _academy_lighting(canvas, ((x, y, z) for x, upper in roof_probe.items()
                              for z in range(3, depth - 2, 6) for y in (9, upper)))
    return canvas


def _fortress_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    if style == "elven":
        materials = _library_materials(style, palette, seed)
        materials.roles.setdefault("finial", {"minecraft:pale_oak_fence": 1})
        materials.roles.setdefault("fence_gate", {"minecraft:pale_oak_fence_gate": 1})
    elif style == "castle":
        materials = _carving_materials(style, palette, seed)
        materials.roles.setdefault("railing", {"minecraft:dark_oak_fence": 1})
    else:
        raise ValueError("style must be 'castle' or 'elven'")
    return materials


def _keep_octagon(cx: int, cz: int, radius: int) -> set[tuple[int, int]]:
    return {(cx + dx, cz + dz) for dx in range(-radius, radius + 1)
            for dz in range(-radius, radius + 1) if abs(dx) + abs(dz) <= radius + radius // 2}


def _keep_rim(plan: set[tuple[int, int]]) -> set[tuple[int, int]]:
    return {(x, z) for x, z in plan if any((x + dx, z + dz) not in plan
            for dx, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)))}


def _keep_corner(canvas: VoxelCanvas, m: _Materials, cx: int, cz: int, deck: int,
                 inward: int, height: int, spire: bool) -> None:
    """An entered guard chamber, with either a slate cap or a ladder to its fighting top."""
    shaft = _keep_octagon(cx, cz, 2)
    lip = _keep_octagon(cx, cz, 3)
    cap = deck + height
    for x, z in shaft:
        canvas.set_block(x, deck, z, m.pick("floor", x, deck, z))
    for x, z in _keep_rim(shaft):
        for y in range(deck + 1, cap):
            if x == cx and z == cz + 2 * inward and y <= deck + 2:
                continue
            if x == cx and z == cz - 2 * inward and y == deck + 2:
                continue
            role = "trim" if y == cap - 1 else "upper_wall"
            canvas.set_block(x, y, z, m.pick(role, x, y, z))
    for x, z in lip:
        canvas.set_block(x, cap, z, m.pick("trim", x, cap, z))
        if (x, z) not in shaft and (x == cx or z == cz):
            facing = _toward_tower_axis(x - cx, z - cz)
            canvas.set_block(x, cap - 1, z, m.pick("masonry_stair", x, cap - 1, z,
                                                   facing=facing, half="top", shape="straight"))
    canvas.set_block(cx, cap - 1, cz, _suspended_light(m.pick("light", cx, cap - 1, cz)))
    if spire:
        # Each stepped eave has a full seat below the next, steeper course.
        for step, radius in enumerate((3, 2, 2, 1, 1, 0)):
            y = cap + step + 1
            ring = _keep_octagon(cx, cz, radius)
            edge = _keep_rim(ring)
            for x, z in ring:
                if radius and (x, z) in edge:
                    facing = _toward_tower_axis(x - cx, z - cz)
                    state = m.pick("roof_stair", x, y, z, facing=facing, half="bottom", shape="straight")
                else:
                    state = m.pick("roof", x, y, z)
                canvas.set_block(x, y, z, state)
        canvas.set_block(cx, cap + 7, cz, m.pick("finial", cx, cap + 7, cz))
    else:
        for x, z in _keep_rim(lip):
            canvas.set_block(x, cap + 1, z, m.pick("wall", x, cap + 1, z))
            if x == cx or z == cz or (abs(x - cx) == 2 and abs(z - cz) == 2):
                canvas.set_block(x, cap + 2, z, m.pick("trim", x, cap + 2, z))
        # Keep a complete uninterrupted column of ashlar west of the ladder.
        for y in range(deck + 1, cap + 1):
            canvas.set_block(cx - 1, y, cz, "minecraft:ladder[facing=east,waterlogged=false]")


def _keep_facade(canvas: VoxelCanvas, m: _Materials, length: int, height: int,
                 storeys: int, exterior: str, face: int, style: str) -> None:
    """Dress one elevation. Across the crown, the outer parapet bridges empty drop slots."""
    step = 1 if exterior in ("south", "east") else -1
    horizontal = exterior in ("north", "south")
    opposite = {"north": "south", "south": "north", "east": "west", "west": "east"}[exterior]

    def point(u, y, projection=0):
        v = face + projection * step
        return (u, y, v) if horizontal else (v, y, u)

    def place(u, y, projection, role, **props):
        p = point(u, y, projection)
        canvas.set_block(*p, m.pick(role, *p, **props))

    mid, deck = length // 2, storeys * height
    # Space bays from the center outward so enlarging the keep preserves the central axis.
    piers = [u for u in range(6, length - 6) if (u - mid) % 5 == 2]
    slits = [u for u in range(6, length - 6) if (u - mid) % 5 == 0]
    for floor in range(storeys):
        base = floor * height
        for u in piers:
            if exterior == "south" and abs(u - mid) <= 3:
                continue
            for y in range(base + 1, base + height - 1):
                place(u, y, 1, "accent" if y == base + 2 else "trim")
            place(u, base + height - 1, 1, "masonry_stair", facing=opposite, half="bottom", shape="straight")
        for u in slits:
            if exterior == "south" and abs(u - mid) < 3:
                continue
            canvas.set_block(*point(u, base + 2), "minecraft:air")
            place(u, base + 3, 0, "masonry_stair", facing=opposite, half="top", shape="straight")
            place(u, base + 1, 1, "sill", type="top")
        if floor:
            for u in range(5, length - 5):
                if (u - mid) % 3 == 2:
                    place(u, base, 0, "trim")
                else:
                    place(u, base, 1, "masonry_slab", type="top")
        if exterior == "south" and floor:
            for u in (mid - 2, mid, mid + 2):
                for y in range(base + 2, base + height - 1):
                    role = "window_accent" if y == base + height - 2 else "window"
                    pane = _glazing(m.pick(role, *point(u, y)), east=True, west=True, north=False, south=False)
                    canvas.set_block(*point(u, y), pane)
                place(u, base + 1, 1, "sill", type="top")
            cloth = "cyan" if style == "elven" else "red"
            for u in (mid - 3, mid + 3):
                place(u, base + height - 1, 1, "timber")
                for drop, color in enumerate((cloth, "white", cloth), 2):
                    canvas.set_block(*point(u, base + height - drop, 1), f"minecraft:{color}_wool")
    for u in range(5, length - 5):
        place(u, deck, 2, "trim")
        place(u, deck + 1, 2, "upper_wall")
        if (u - mid) % 4 in (0, 1):
            place(u, deck + 2, 2, "wall")
            place(u, deck + 3, 2, "masonry_slab", type="bottom")
        if (u - mid) % 3 == 0:
            place(u, deck, 1, "plinth_cap")
            place(u, deck - 1, 1, "masonry_stair", facing=opposite, half="top", shape="straight")
    if exterior == "south":
        for u in range(mid - 2, mid + 3):
            for projection in (0, 1):
                if abs(u - mid) == 2:
                    for y in range(1, 5):
                        place(u, y, projection, "accent" if y == 3 else "trim")
                else:
                    for y in range(1, 4):
                        canvas.set_block(*point(u, y, projection), "minecraft:air")
                    if u == mid:
                        place(u, 4, projection, "accent")
                    else:
                        place(u, 4, projection, "masonry_stair", facing="east" if u < mid else "west",
                              half="top", shape="straight")


def _keep_rooms(canvas: VoxelCanvas, m: _Materials, width: int, depth: int,
                level: int, height: int, style: str) -> None:
    """Trestle boards and a smith's bench below, council board and bedchambers above."""
    base = level * height
    cx, cz = width // 2, depth // 2
    for z in range(5, depth - 4, 6):
        y = base + height - 1
        for x in range(3, width - 3):
            canvas.set_block(x, y, z, _with_beam_axis(m.pick("timber", x, y, z), "x"))
        for x, facing in ((3, "west"), (width - 4, "east")):
            canvas.set_block(x, y - 1, z, m.pick("wood_stair", x, y - 1, z, facing=facing, half="top", shape="straight"))
        for x in range(4 + (cx - 7) % 12, width - 4, 12):
            canvas.set_block(x, y - 1, z, _suspended_light(m.pick("light", x, y - 1, z)))
    if level < 2:
        table_x = cx + 3
        start, end = max(5, cz - 3), min(depth - 6, cz + 3)
        for z in range(start, end + 1):
            canvas.set_block(table_x, base + 2, z, m.pick("wood_stair", table_x, base + 2, z,
                                                         facing="west", half="top", shape="straight"))
            if z in (start, end):
                canvas.set_block(table_x, base + 1, z, m.pick("timber", table_x, base + 1, z))
            if (z - start) % 2 == 0:
                for dx, facing in ((-1, "west"), (1, "east")):
                    canvas.set_block(table_x + dx, base + 1, z, m.pick("wood_stair", table_x + dx, base + 1, z,
                                                                      facing=facing, half="bottom", shape="straight"))
        canvas.set_block(table_x, base + 3, cz, "minecraft:candle[candles=3,lit=true,waterlogged=false]")
    east = width - 4
    if level == 0:
        for z, state in ((cz - 2, "minecraft:barrel[facing=west,open=false]"),
                         (cz - 1, "minecraft:crafting_table"),
                         (cz + 1, "minecraft:smithing_table" if style == "castle" else "minecraft:crafting_table"),
                         (cz + 2, "minecraft:barrel[facing=west,open=false]")):
            canvas.set_block(east, 1, z, state)
        canvas.set_block(east, 2, cz + 1, "minecraft:grindstone[face=floor,facing=north]")
        canvas.set_block(east, 2, cz - 2, "minecraft:barrel[facing=west,open=false]")
    elif level == 1:
        canvas.set_block(east, base + 1, cz, "minecraft:lectern[facing=west,has_book=false,powered=false]")
        for dz in (-1, 1):
            canvas.set_block(east, base + 1, cz + dz, "minecraft:bookshelf")
    else:
        for z in range(5, depth - 4, 5):
            color = "cyan" if style == "elven" else "red"
            foot = f"minecraft:{color}_bed[facing=east,occupied=false,part=foot]"
            canvas.set_block(east - 1, base + 1, z, foot)
            canvas.set_block(east, base + 1, z, with_properties(foot, part="head"))
            canvas.set_block(east, base + 1, z + 1, "minecraft:barrel[facing=up,open=false]")


def build_castle_keep(width: int = 23, depth: int = 23, storeys: int = 3, *,
                      storey_height: int = 6, style: str = "castle",
                      palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Build a square donjon with four guard turrets and a roof accessible by stairs.

    The approach stands on Y=0 at the middle of the +Z edge. The north-central
    ground floor leaves space for a dungeon hatch. The roof is at storeys * storey_height.
    """
    _dimension("width", width, 19)
    _dimension("depth", depth, 19)
    _dimension("storeys", storeys, 1)
    _dimension("storey_height", storey_height, 5)
    if storey_height > depth - 10:
        raise ValueError("storey_height must leave both stair landings within the keep (depth - 10)")
    m = _fortress_materials(style, palette, seed)
    canvas = VoxelCanvas()
    cx, deck = width // 2, storeys * storey_height
    centers = [(3, 3), (width - 4, 3), (3, depth - 4), (width - 4, depth - 4)]
    plan = {(x, z) for x in range(2, width - 2) for z in range(2, depth - 2)}
    for x, z in centers:
        plan.update(_keep_octagon(x, z, 2))
    rim = _keep_rim(plan)
    # A hollow stepped plinth with a filled mounting strip under the future hatch.
    for y, inset in ((-3, 0), (-2, 1), (-1, 2)):
        for x, z in _rectangle_rim(width, depth, inset):
            canvas.set_block(x, y, z, m.pick("foundation", x, y, z))
        for x, z in _rectangle_rim(width, depth, inset + 1):
            canvas.set_block(x, y, z, m.pick("foundation", x, y, z))
        for x in range(cx - 1, cx + 2):
            for z in range(5, 13):
                canvas.set_block(x, y, z, m.pick("foundation", x, y, z))
        for x, z in centers:
            canvas.set_block(x, y, z, m.pick("foundation", x, y, z))
    for x in range(cx - 3, cx + 4):
        top = min(0, 1 - abs(x - cx))
        for z in (depth - 2, depth - 1):
            for y in range(-3, top + 1):
                canvas.set_block(x, y, z, m.pick("plinth_cap", x, y, z))
    for y in range(0, deck + 1):
        floor = y % storey_height == 0
        for x, z in plan if floor else rim:
            if (x, z) in rim:
                role = "plinth_cap" if floor else ("upper_wall" if y > deck // 2 else "wall")
            else:
                role = "floor"
            canvas.set_block(x, y, z, m.pick(role, x, y, z))
    for direction, span, face in (("south", width, depth - 3), ("north", width, 2),
                                   ("west", depth, 2), ("east", depth, width - 3)):
        _keep_facade(canvas, m, span, storey_height, storeys, direction, face, style)
    for i, (x, z) in enumerate(centers):
        _keep_corner(canvas, m, x, z, deck, 1 if z == 3 else -1,
                     (6, 4, 4, 4)[i], spire=i in (0, 3))
    for level in range(storeys):
        _keep_rooms(canvas, m, width, depth, level, storey_height, style)
    # Two adjacent straight flights share a landing. Alternate lanes so the
    # climbing player has headroom even when successive flights reverse direction.
    south = depth - 7
    north = south - storey_height + 1
    for level in range(storeys):
        base = level * storey_height
        northbound = level % 2 == 0
        lane = 5 if northbound else 3
        facing = "north" if northbound else "south"
        for rise in range(1, storey_height + 1):
            z = south - rise + 1 if northbound else north + rise - 1
            y = base + rise
            for x in (lane, lane + 1):
                for air_y in range(y + 1, y + 4):
                    canvas.set_block(x, air_y, z, "minecraft:air")
                canvas.set_block(x, y - 1, z, m.pick("timber", x, y - 1, z))
                canvas.set_block(x, y, z, m.pick("masonry_stair", x, y, z,
                                                facing=facing, half="bottom", shape="straight"))
        for z, y in ((south + 1, base if northbound else base + storey_height),
                     (north - 1, base + storey_height if northbound else base)):
            for x in range(3, 7):
                canvas.set_block(x, y, z, m.pick("floor", x, y, z))
                canvas.fill((x, y + 1, z), (x, y + 2, z), "minecraft:air")
    candidates = ((x, level * storey_height + 3, z) for level in range(storeys)
                  for x in range(4, width - 3, 4) for z in range(4, depth - 3, 4))
    _academy_lighting(canvas, candidates)
    return canvas


def _barbican_tower(canvas: VoxelCanvas, m: _Materials, x0: int, x1: int, depth: int,
                    *, east: bool, elven: bool) -> None:
    """A clipped shell with a through-gallery, backed ladder and projecting fighting top."""
    inner = x0 if east else x1
    lo, hi = (x0, x1 - 1) if east else (x0 + 1, x1)
    mid_x, mid_z = (x0 + x1) // 2, depth // 2
    top = 15 if east else 13
    shaft = {(x, z) for x in range(lo, hi + 1) for z in range(depth - 1)
             if min(x - lo, hi - x) + min(z, depth - 2 - z) >= 2}
    adjacent = ((1, 0), (-1, 0), (0, 1), (0, -1))
    shell = {(x, z) for x, z in shaft
             if any((x + dx, z + dz) not in shaft for dx, dz in adjacent)}
    for x, z in shaft:
        canvas.set_block(x, 7, z, m.pick("floor", x, 7, z))
    for x, z in shell:
        front = z in (0, depth - 2)
        outside = x == (hi if east else lo)
        slit = ((front and (x - mid_x) % 6 == 0) or (outside and (z - mid_z) % 6 == 0))
        for y in range(1, top):
            if x == inner and mid_z <= z <= mid_z + 1 and y in (1, 2, 3, 8, 9, 10):
                continue
            if not east and x == lo and z == 3 and y in (1, 2):
                continue
            if slit and y in (3, 4, 9, 10) and (x, z) != (mid_x, 0):
                state = _glazing(m.pick("window", x, y, z), east=front, west=front,
                                 north=outside, south=outside)
            elif y in (2, 7, top - 2):
                state = m.pick("plinth_cap", x, y, z)
            else:
                state = m.gradient("foundation", "upper_wall", x, y, z, 0, top - 1)
            canvas.set_block(x, y, z, state)

    # Front piers have broad toes, staggered shafts and a capital under the overhang.
    for x in {lo + 2, hi - 2}:
        for y in range(1, top):
            if y in (2, 7, top - 2):
                state = m.pick("masonry_stair", x, y, depth - 1, facing="north",
                               half="bottom" if y == 2 else "top")
            elif y in (1, top - 1):
                state = m.pick("trim", x, y, depth - 1)
            else:
                state = m.pick("masonry_wall", x, y, depth - 1)
            canvas.set_block(x, y, depth - 1, state)

    crown = {(x, z) for x in range(x0, x1 + 1) for z in range(depth)
             if min(x - x0, x1 - x) + min(z, depth - 1 - z) >= 2}
    for x, z in crown:
        rim = any((x + dx, z + dz) not in crown for dx, dz in adjacent)
        canvas.set_block(x, top, z, m.pick("plinth_cap" if rim else "floor", x, top, z))
        if not rim:
            continue
        if (x, z) not in shaft:
            facing = "north" if z >= depth - 3 else ("west" if east else "east")
            canvas.set_block(x, top - 1, z,
                             m.pick("masonry_stair", x, top - 1, z, facing=facing, half="top"))
        canvas.set_block(x, top + 1, z, m.pick("wall", x, top + 1, z))
        # Corner merlons turn with the octagon. The long sides leave staggered embrasures.
        corner = x not in (x0, x1) and z not in (0, depth - 1)
        along = x - x0 if z in (0, depth - 1) else z
        if corner or along % 4 in (0, 1):
            canvas.set_block(x, top + 2, z, m.pick("trim", x, top + 2, z))
            canvas.set_block(x, top + 3, z,
                             m.pick("masonry_slab", x, top + 3, z, type="bottom"))

    # The rear masonry backs all rungs, including both floor hatches.
    for y in range(1, top + 2):
        canvas.set_block(mid_x, y, 0, m.pick("wall", mid_x, y, 0))
        canvas.set_block(mid_x, y, 1, "minecraft:ladder[facing=south,waterlogged=false]")
    for y in (5, 11):
        for z in range(3, depth - 2, 7):
            x = lo + 1 if east else hi - 1
            canvas.set_block(x, y + 1, z, m.pick("masonry_slab", x, y + 1, z, type="bottom"))
            canvas.set_block(x, y, z, _suspended_light(m.pick("light", x, y, z)))

    if east:
        # A four-post watch roof leaves the rear hatch and perimeter walk in the open.
        for x in (mid_x - 1, mid_x + 1):
            for z in (mid_z - 1, mid_z + 1):
                canvas.fill((x, top + 1, z), (x, top + 4, z),
                            _with_beam_axis(m.pick("timber", x, top, z), "y"))
        for r in range(2, -1, -1):
            y = top + 7 - r
            for dx in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    x, z = mid_x + dx, mid_z + dz
                    if not r or max(abs(dx), abs(dz)) < r or abs(dx) == abs(dz):
                        state = m.pick("roof", x, y, z)
                    else:
                        side = ("west" if dx > 0 else "east") if abs(dx) == r else (
                            "north" if dz > 0 else "south")
                        state = m.pick("roof_stair", x, y, z, facing=side, half="bottom")
                    canvas.set_block(x, y, z, state)
        canvas.set_block(mid_x, top + 8, mid_z, m.pick("finial", mid_x, top + 8, mid_z))
    else:
        # A short forked pennon balances the higher watch roof across the portal.
        pole = m.pick("railing", mid_x, top, mid_z)
        canvas.fill((mid_x, top + 1, mid_z), (mid_x, top + 6, mid_z), pole)
        cloth = "minecraft:green_wool" if elven else "minecraft:red_wool"
        canvas.fill((mid_x + 1, top + 5, mid_z), (mid_x + 1, top + 6, mid_z), cloth)
        canvas.set_block(mid_x + 2, top + 6, mid_z, cloth)


def _barbican_vault(canvas: VoxelCanvas, m: _Materials, center: int, depth: int,
                    elven: bool) -> None:
    """Stepped barrel, raised draw grille in a rebated slot, and open fighting gallery."""
    slot, hole = depth - 3, depth // 2
    for z in range(depth):
        rib = z in (0, depth - 1) or z % 4 == 0
        for dx in range(-3, 4):
            if abs(dx) == 3 and z not in (0, depth - 1):
                continue
            x, head = center + dx, 7 - abs(dx)
            if dx == 0 and z == hole:
                continue
            for y in range(head, 8):
                role = "plinth_cap" if y == 7 else "upper_wall"
                if rib and y == head:
                    if dx and abs(dx) < 3:
                        state = m.pick("masonry_stair", x, y, z, half="top",
                                       facing="west" if dx < 0 else "east")
                    else:
                        state = m.pick("accent" if dx == 0 else "trim", x, y, z)
                else:
                    state = m.pick(role, x, y, z)
                canvas.set_block(x, y, z, state)
            if abs(dx) == 3:
                for y in range(1, head):
                    canvas.set_block(x, y, z, m.pick("trim", x, y, z))
        if z in (0, depth - 1):
            for dx in range(-3, 4):
                x = center + dx
                canvas.set_block(x, 8, z, m.pick("wall", x, 8, z))
                if dx % 3 == 0:
                    canvas.set_block(x, 9, z, m.pick("accent", x, 9, z))
                    canvas.set_block(x, 10, z, m.pick("masonry_slab", x, 10, z, type="bottom"))

    grille = m.pick("railing") if elven else "minecraft:iron_bars"
    for dx in range(-3, 4):
        x = center + dx
        if abs(dx) == 3:
            backing = x + (1 if dx > 0 else -1)
            for y in range(3, 8):
                canvas.set_block(x, y, slot, "minecraft:air")
                canvas.set_block(backing, y, slot, m.pick("trim", backing, y, slot))
            for z in (slot - 1, slot + 1):
                for y in range(3, 8):
                    canvas.set_block(x, y, z, m.pick("trim", x, y, z))
        for y in range(4 if dx % 2 == 0 else 5, 7):
            tooth = y == 4
            state = with_properties(grille, north="false", south="false",
                                    east=str(not tooth and dx < 3).lower(),
                                    west=str(not tooth and dx > -3).lower())
            canvas.set_block(x, y, slot, state)
        canvas.set_block(x, 7, slot, _with_beam_axis(m.pick("timber", x, 7, slot), "x"))
    # Side bearings carry the windlass, with two short falls to the raised grille.
    for dx in range(-2, 3):
        x = center + dx
        if abs(dx) == 2:
            canvas.set_block(x, 8, slot, m.pick("trim", x, 8, slot))
        elif dx:
            stay = m.pick("railing") if elven else "minecraft:chain[axis=y,waterlogged=false]"
            canvas.set_block(x, 8, slot, stay)
        axle = _with_beam_axis(m.pick("timber", x, 9, slot), "x")
        canvas.set_block(x, 9, slot, "minecraft:barrel[facing=east,open=false]" if dx == 0 else axle)


def build_drawbridge_barbican(
    width: int = 23, depth: int = 13, *, bridge_span: int = 8,
    drawbridge_open: bool = True, style: str = "castle",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Face south over a contained moat with a lowered or raised five-wide timber leaf.

    Body bounds are x=0..width-1 and z=0..depth-1. The paved passage, hinge
    and fixed south landing all have support at y=0. The far bank is at
    z=depth+bridge_span. Gallery floor y=7 opens over the middle of the vault.
    """
    _dimension("width", width, 19)
    _dimension("depth", depth, 9)
    _dimension("bridge_span", bridge_span, 4)
    if type(drawbridge_open) is not bool:
        raise ValueError("drawbridge_open must be a boolean")
    m = _fortress_materials(style, palette, seed)
    canvas = VoxelCanvas()
    center, far = width // 2, depth + bridge_span
    for x in range(width):
        for z in range(depth):
            # Narrow return stair from exterior grade to the west guard room.
            y = z - 3 if x == 0 and z < 3 else 0
            if x == 0 and z <= 3:
                for support in range(-4, y):
                    canvas.set_block(x, support, z, m.pick("foundation", x, support, z))
            canvas.set_block(x, y, z, m.pick("floor", x, y, z))
        for y in range(-4, 0):
            canvas.set_block(x, y, depth - 1, m.pick("foundation", x, y, depth - 1))
        for z in range(depth, far):
            canvas.set_block(x, -4, z, m.pick("foundation", x, -4, z))
            if x in (0, width - 1):
                canvas.set_block(x, -3, z, m.pick("plinth_cap", x, -3, z))
            else:
                canvas.set_block(x, -3, z, "minecraft:water[level=0]")
        # Stepped stone wings on the far bank lead up to a level carriage landing.
        bank_y = max(-3, min(0, 3 - abs(x - center)))
        for y in range(-4, bank_y):
            canvas.set_block(x, y, far, m.pick("foundation", x, y, far))
        canvas.set_block(x, bank_y, far, m.pick("plinth_cap", x, bank_y, far))
        if abs(x - center) == 3:
            # Keep the single-bank tread free by projecting the mooring bollard inward.
            for y in range(-3, 1):
                canvas.set_block(x, y, far - 1, m.pick("foundation", x, y, far - 1))
            canvas.set_block(x, 1, far - 1, m.pick("accent", x, 1, far - 1))
            lamp = m.pick("light", x, 2, far - 1)
            if parse_blockstate(lamp)[0] in ("minecraft:lantern", "minecraft:soul_lantern"):
                lamp = with_properties(lamp, hanging="false")
            canvas.set_block(x, 2, far - 1, lamp)

    elven = style == "elven"
    _barbican_tower(canvas, m, 0, center - 3, depth, east=False, elven=elven)
    _barbican_tower(canvas, m, center + 3, width - 1, depth, east=True, elven=elven)
    _barbican_vault(canvas, m, center, depth, elven)

    wood = parse_blockstate(m.pick("shutter"))[0].split(":")[1].removesuffix("_trapdoor")
    if wood not in _JOINERY_WOODS:
        wood = "pale_oak" if elven else "dark_oak"
    for step in range(bridge_span):
        for dx in range(-2, 3):
            x = center + dx
            y, z = (0, depth + step) if drawbridge_open else (step, depth)
            if abs(dx) == 2:
                state = _with_beam_axis(m.pick("timber", x, y, z), "z" if drawbridge_open else "y")
            elif step in (0, bridge_span - 1):
                state = _with_beam_axis(m.pick("timber", x, y, z), "x")
            else:
                state = f"minecraft:{wood}_planks"
            canvas.set_block(x, y, z, state)

    for x in (center - 2, center + 2):
        canvas.set_block(x, 7, depth - 1, _with_beam_axis(m.pick("timber", x, 7, depth - 1), "x"))
        if drawbridge_open:
            # Step down and outward from a sheave to its leaf tip, sharing block faces.
            previous = 7
            for step in range(bridge_span):
                z = depth + step
                height = 7 - round(6 * step / (bridge_span - 1))
                for y in range(height, previous + 1):
                    if elven:
                        state = with_properties(m.pick("railing", x, y, z), north=str(y == previous).lower(),
                                                south=str(y == height and step + 1 < bridge_span).lower())
                    else:
                        state = f"minecraft:chain[axis={'z' if y == previous else 'y'},waterlogged=false]"
                    canvas.set_block(x, y, z, state)
                previous = height
        else:
            # The hauled-in stays lie against the upper outside face of the upright leaf.
            stay = m.pick("railing") if elven else "minecraft:chain[axis=y,waterlogged=false]"
            canvas.fill((x, 7, depth - 1), (x, bridge_span - 1, depth - 1), stay)
            canvas.set_block(x, 7, depth - 1, _with_beam_axis(m.pick("timber"), "x"))

    samples = ((x, y, z) for x in range(2, width - 1, 4) for z in range(2, depth - 1, 4)
               for y, roof in ((4, 7), (10, 13 if x < center else 15))
               if (x, roof, z) in canvas.blocks)
    _academy_lighting(canvas, samples)
    return canvas


def _dungeon_cells(canvas: VoxelCanvas, mat: _Materials, width: int, piers: list[int],
                   elven: bool) -> None:
    """Fit each transverse vault with a grille, an operable door and a wall-side berth."""
    cx = width // 2
    for side in (-1, 1):
        front = cx + 4 * side
        outer = 1 if side < 0 else width - 2
        facing = "east" if side < 0 else "west"
        for bay, (a, b) in enumerate(zip(piers, piers[1:])):
            door_z = a + 3
            door = mat.pick("door", front, 1, door_z, facing=facing, hinge="left", open="false")
            for y, half in ((1, "lower"), (2, "upper")):
                canvas.set_block(front, y, door_z, with_properties(door, half=half))
            for z in range(a + 1, b):
                for y in range(1, 4):
                    if z == door_z:
                        if y == 3:
                            canvas.set_block(front, y, z, mat.pick("accent", front, y, z))
                        continue
                    lattice = mat.pick("railing", front, y, z) if elven else "minecraft:iron_bars"
                    canvas.set_block(front, y, z, with_properties(
                        lattice, east="false", west="false", waterlogged="false",
                        north=str(y == 3 or z - 1 != door_z).lower(),
                        south=str(y == 3 or z + 1 != door_z).lower()))

            color = ("green" if side < 0 else "brown") if elven else ("gray", "brown")[bay % 2]
            for z, part in ((a + 1, "head"), (a + 2, "foot")):
                canvas.set_block(outer, 1, z, f"minecraft:{color}_bed[facing=north,part={part}]")
            canvas.set_block(outer, 1, b - 1, mat.pick("masonry_slab", outer, 1, b - 1, type="top"))
            canvas.set_block(outer, 2, b - 1, "minecraft:potted_fern" if elven else "minecraft:flower_pot")
            if elven:
                # A tendril on the stone jamb shows through the wooden grille.
                for y in (2, 3):
                    canvas.set_block(front + side, y, a + 1, "minecraft:vine[north=true]")


def build_castle_dungeon(
    width: int = 17, depth: int = 27, *, stair_rise: int = 10, style: str = "castle",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Vaulted cell block with a three-wide north stair and a south guard post.

    Width >=15, depth >=19, 6<=stair_rise<=depth-6; x=0..width-1, z=0..depth-1.
    The corridor floor is y=0. Let c=width//2, r=stair_rise. Across x=c-1..c+1,
    z=r+1 is the flat toe, each north-facing tread at z=1..r has support y=r-z+1,
    and z=0 has a full flat landing at y=r. Dock the host at z=-1, support y=r.
    Cut the host through the three cells above each tread and landing. Ceiling
    and ribs reach at most y=7, the stair cheeks at x=c±2 reach at most max(7,r).
    For a buried paste, excavate the full interior before applying this sparse canvas.

    The gallery along x=c±3 reaches doors at x=c±4. The first pair is at z=3.
    Walk south past the stair toe to the ledger at (c-2,1,depth-4); the guard
    approaches it from (c-1,1,depth-4). A closed south service door is at x=c.
    """
    _dimension("width", width, 15)
    _dimension("depth", depth, 19)
    _dimension("stair_rise", stair_rise, 6)
    if stair_rise > depth - 6:
        raise ValueError("stair_rise must be <= depth - 6 to leave room for the guard post")
    mat = _fortress_materials(style, palette, seed)
    canvas = VoxelCanvas()
    cx, south = width // 2, depth - 1
    guard = depth - 7
    count = max(2, guard // 5)
    piers = [i * guard // count for i in range(count + 1)]
    frames = set(piers) | {south}
    # The wings have smaller transverse vaults; arch springers share the cell partitions.
    transverse = [0] * depth
    for a, b in zip(piers, piers[1:] + [south]):
        for z in range(a, b + 1):
            transverse[z] = 4 + min(2, z - a, b - z)

    def place(x: int, y: int, z: int, role: str, **properties: str) -> None:
        canvas.set_block(x, y, z, mat.pick(role, x, y, z, **properties))

    for z in range(depth):
        stair = max(0, stair_rise - max(z, 1) + 1)
        for x in range(width):
            offset = abs(x - cx)
            outer = x in (0, width - 1)
            boundary = outer or z in (0, south)
            place(x, 0, z, "foundation" if boundary else "trim" if offset == 3 else "floor")
            spring = 8 - max(1, offset) if offset <= 4 else transverse[z]
            vault = min(7, spring + 1)
            if offset == 4:
                vault = max(vault, transverse[z])
            # Keep three air blocks over the flight. The lowest rows remain covered.
            cut = offset <= 1 and z <= stair_rise
            for y in range(spring, vault + 1):
                if not (cut and y <= stair + 3):
                    place(x, y, z, "wall")
            partition = offset >= 4 and z in piers
            if boundary or partition:
                wall_top = stair if cut and z == 0 else spring - 1
                for y in range(1, wall_top + 1):
                    place(x, y, z, "foundation" if y <= 2 else "wall")
            if z in frames and offset <= 4:
                rib_y = spring - 1
                if offset == 4:
                    for y in range(1, spring + 1):
                        place(x, y, z, "accent" if y in (1, 3) else "trim")
                elif not (cut and rib_y <= stair + 3):
                    if offset in (2, 3):
                        place(x, rib_y, z, "masonry_stair", half="top",
                              facing="west" if x < cx else "east", shape="straight")
                    else:
                        place(x, rib_y, z, "accent" if x == cx else "trim")

        if z <= stair_rise:
            for x in range(cx - 1, cx + 2):
                place(x, stair - 1, z, "foundation")
                if z == 0:
                    place(x, stair, z, "plinth_cap")
                else:
                    place(x, stair, z, "masonry_stair", facing="north", half="bottom", shape="straight")
            for x in (cx - 2, cx + 2):
                cap = min(stair_rise, stair + 1)
                for y in range(1, cap + 1):
                    place(x, y, z, "plinth_cap" if y == cap else "foundation")
                if z % 5 == 2:
                    light = mat.pick("light", x, cap, z)
                    block = parse_blockstate(light)[0]
                    if block in ("minecraft:lantern", "minecraft:soul_lantern"):
                        light = with_properties(light, hanging="false")
                    elif block == "minecraft:end_rod":
                        light = with_properties(light, facing="up")
                    canvas.set_block(x, cap, z, light)

    _dungeon_cells(canvas, mat, width, piers, style == "elven")
    # Ledger, bench and supply cupboard are placed to the sides of the service aisle.
    desk_z = depth - 4
    canvas.set_block(cx - 2, 1, desk_z, "minecraft:lectern[facing=east,has_book=false]")
    canvas.set_block(cx - 3, 1, desk_z, "minecraft:barrel[facing=south]")
    canvas.set_block(cx - 3, 2, desk_z, "minecraft:flower_pot")
    place(cx - 3, 1, desk_z + 1, "wood_stair", facing="south", half="bottom", shape="straight")
    canvas.set_block(cx + 3, 1, south - 1, "minecraft:barrel[facing=north]")
    canvas.set_block(cx + 4, 1, south - 1, "minecraft:bookshelf")
    canvas.set_block(cx + 4, 2, south - 1, "minecraft:bookshelf")
    door = mat.pick("door", cx, 1, south, facing="south", open="false", hinge="right")
    for y, half in ((1, "lower"), (2, "upper")):
        canvas.set_block(cx, y, south, with_properties(door, half=half))
    place(cx, 3, south, "accent")

    # Short corbels project from the piers; all pendants leave the lateral aisles clear.
    for z in piers[1:] + [south - 1]:
        for x in (cx - 3, cx + 3):
            place(x, 4, z, "masonry_slab", type="bottom")
            canvas.set_block(x, 3, z, _suspended_light(mat.pick("light", x, 3, z)))
    _academy_lighting(canvas, ((x, 3, z) for x in range(2, width - 2, 4)
                              for z in range(2, depth - 2, 4)
                              if abs(x - cx) > 1 or z > stair_rise))
    return canvas


def _harbor_elven_state(role: str, state: str) -> bool:
    """Select natural harbor materials by block identity, wherever a palette puts them."""
    name, _ = parse_blockstate(state)
    namespace, block = name.split(":", 1)
    if namespace != "minecraft":
        return False
    if role in {"light", "hanging_light", "beacon_light"}:
        return block in _ELVEN_LIGHTS

    parts = set(block.split("_"))
    if (parts & {"iron", "copper", "gold", "golden", "gilded", "netherite", "silver", "steel",
                 "brass", "bronze", "metal", "trimmed", "ore", "chain", "anvil", "cauldron",
                 "bell", "rail", "lightning", "reinforced"}
            or block.endswith("_hanging_sign")):
        return False
    forms = {"railing": "_fence", "shutter": "_trapdoor",
             "door": "_door", "masonry_wall": "_wall", "sill": "_slab"}
    suffix = forms.get(role, "")
    if role.endswith("_stair"):
        suffix = "_stairs"
    elif role.endswith("_slab"):
        suffix = "_slab"
    if not block.endswith(suffix):
        return False
    # Brick, fabric and fired clay are useful when a colored awning, tile, or
    # daymark shares a role with ore or metal hardware in a borrowed preset.
    return (block in _ELVEN_LIGHTS or not _ELVEN_STONE_AND_WOOD.isdisjoint(parts)
            or bool(parts & {"brick", "bricks", "basalt", "purpur", "obsidian",
                             "sand", "clay", "mud", "resin", "concrete", "wool", "carpet",
                             "hay", "honeycomb", "bone", "coral", "mushroom"}))


def _harbor_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    """Overlay a port palette on the medieval or Rivendell construction roles."""
    if style not in ("medieval", "elven"):
        raise ValueError("style must be 'medieval' or 'elven'")
    elven = style == "elven"
    preset = load_palette("high_elven_rivendell" if elven else "medieval_half_timber")
    wood = "pale_oak" if elven else "spruce"
    fittings = {
        "wood_stair": f"{wood}_stairs", "wood_slab": f"{wood}_slab",
        "railing": f"{wood}_fence", "finial": f"{wood}_fence",
        "hanging_light": "sea_lantern" if elven else "lantern[hanging=true]",
        "daymark": "dark_prismarine" if elven else "red_terracotta",
        "beacon_light": "sea_lantern" if elven else "ochre_froglight",
    }
    roles = {role: {"minecraft:" + block: 1} for role, block in fittings.items()}
    overrides = load_palette(palette) if isinstance(palette, str) else palette
    # The Rivendell roof mixes copper and prismarine; its finial and lantern
    # roles are entirely metallic. Filter each layer before it replaces a role.
    for source in (preset, overrides or {}):
        for role, choices in source.items():
            if elven:
                choices = {state: weight for state, weight in choices.items()
                           if _harbor_elven_state(role, state)}
            if any(weight > 0 for weight in choices.values()):
                roles[role] = choices
    return _Materials(roles, seed)


def _lighthouse_spiral(canvas: VoxelCanvas, materials: _Materials, radius: int, deck: int) -> None:
    """Work back from a fixed upper landing, keeping the last flight's hatch clear."""
    q = 1 if radius == 5 else 2
    # The final landing faces the lamp room's south exit even in the smallest
    # cage, where the pedestal and hatch leave only one through aisle.
    loop = ([(-q, z) for z in range(q, -q, -1)] + [(x, -q) for x in range(-q, q)]
            + [(q, z) for z in range(-q, q)] + [(x, q) for x in range(q, -q, -1)])
    headings = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
    canvas.fill((0, 3, 0), (0, deck - 1, 0), _with_beam_axis(materials.pick("timber"), "y"))
    y = deck
    index = len(loop) - 1
    while y > 2:
        x, z = loop[index]
        nx, nz = loop[(index + 1) % len(loop)]
        corner = abs(x) == abs(z) == q
        if 0 < deck - y <= 3:
            canvas.set_block(x, deck, z, "air")
        if corner:
            # Each level turn has a solid landing beside the previous tread.
            canvas.set_block(x, y, z, materials.pick("floor", x, y, z))
        else:
            state = materials.pick("masonry_stair", x, y, z, facing=headings[nx - x, nz - z],
                                   half="bottom", shape="straight")
            canvas.set_block(x, y, z, state)
            if q > 1:
                # Return the stringer to the newel inside the well. No beam
                # crosses an earlier flight or sits in its two-cell headroom.
                bx, bz = (0, z) if abs(x) == q else (x, 0)
                timber = materials.pick("timber", x, y - 1, z)
                canvas.line((0, y - 1, 0), (bx, y - 1, bz), _with_beam_axis(timber, "x" if bx else "z"))
                canvas.line((bx, y - 1, bz), (x, y - 1, z), _with_beam_axis(timber, "x" if x != bx else "z"))
            y -= 1
        index = (index - 1) % len(loop)


def _lighthouse_lantern(canvas: VoxelCanvas, m: _Materials, radius: int, glass_r: int, deck: int) -> int:
    """A walk-in octagonal lamp room, annular gallery and hollow, hipped cupola."""
    outer_r = radius + 1
    glass_disk, inner = _tower_section(glass_r, True)
    glass_rim = glass_disk - inner
    outer, inner = _tower_section(outer_r, True)
    rail = outer - inner
    flat_end = math.floor((outer_r + .5) * math.sqrt(2)) - outer_r
    for x, z in outer:
        if (x, z) not in rail:
            role = "floor" if (x, z) in glass_disk else "plinth_cap"
            canvas.set_block(x, deck, z, m.pick(role, x, deck, z))
            continue
        canvas.set_block(x, deck, z, m.pick("masonry_slab", x, deck, z, type="top"))
        vertex = max(abs(x), abs(z)) == outer_r and min(abs(x), abs(z)) == flat_end
        if vertex:
            canvas.set_block(x, deck + 1, z, m.pick("plinth_cap", x, deck + 1, z))
            canvas.set_block(x, deck + 2, z, m.pick("masonry_slab", x, deck + 2, z, type="bottom"))
        else:
            state = m.pick("railing", x, deck + 1, z)
            joins = {side: str((x + dx, z + dz) in rail).lower()
                     for side, dx, dz in (("north", 0, -1), ("south", 0, 1), ("east", 1, 0), ("west", -1, 0))}
            canvas.set_block(x, deck + 1, z, with_properties(state, **joins))

    # Each console gains one block of projection per course. Its upper end
    # bears on a rail post; the spaces between brackets stay open to the sea.
    shaft, _ = _tower_section(radius - 2, True)
    spacing = math.pi / (4 * max(1, radius // 10))
    for projection in (1, 2, 3):
        y = deck - 4 + projection
        section, interior = _tower_section(radius - 2 + projection, True)
        for x, z in section - shaft:
            angle = math.atan2(z, x)
            distance = abs((angle - math.pi / 8 + spacing / 2) % spacing - spacing / 2)
            if distance * math.hypot(x, z) <= .76:
                if (x, z) in interior:
                    state = m.pick("plinth_cap", x, y, z)
                else:
                    state = m.pick("masonry_stair", x, y, z, facing=_toward_tower_axis(x, z), half="top")
                canvas.set_block(x, y, z, state)

    room_height = max(5, (radius + 3) // 2)
    flat_end = math.floor((glass_r + .5) * math.sqrt(2)) - glass_r
    for dy in range(1, room_height + 1):
        y = deck + dy
        screen = glass_rim - {(0, glass_r)} if dy <= 2 else glass_rim
        for x, z in screen:
            along = min(abs(x), abs(z))
            mullion = max(abs(x), abs(z)) == glass_r and along and (along == flat_end or along % 4 == 0)
            if dy in (1, room_height):
                role = "plinth_cap" if dy == 1 else "timber"
                state = m.pick(role, x, y, z)
                if dy == room_height:
                    state = _with_beam_axis(state, "x" if abs(z) > abs(x) else "z")
            elif mullion:
                state = _with_beam_axis(m.pick("timber", x, y, z), "y")
            else:
                state = _glazing(m.pick("window", x, y, z), east=(x + 1, z) in screen,
                                 west=(x - 1, z) in screen, north=(x, z - 1) in screen,
                                 south=(x, z + 1) in screen)
            canvas.set_block(x, y, z, state)

    # The lamp sits above the service aisle. Four glass prisms share its
    # luminous drum, which is visible through the clear center of every bay.
    canvas.set_block(0, deck + 1, 0, m.pick("plinth_cap", 0, deck + 1, 0))
    canvas.set_block(0, deck + 2, 0, m.pick("masonry_wall", 0, deck + 2, 0))
    for y in range(deck + 3, deck + room_height):
        canvas.set_block(0, y, 0, m.pick("beacon_light", 0, y, 0))
        for x, z in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            state = m.pick("window_accent", x, y, z)
            canvas.set_block(x, y, z, _glazing(state, east=x < 0, west=x > 0,
                                               north=z > 0, south=z < 0))
    canvas.set_block(0, deck + room_height, 0, m.pick("plinth_cap", 0, deck + room_height, 0))

    eave = deck + room_height + 1
    rise = max(4, glass_r + 1)
    above = set()
    above_interior = set()
    for dy in range(rise, -1, -1):
        if dy:
            t = (dy - 1) / (rise - 1)
            r = round(glass_r * math.sqrt(max(0, 1 - t * t)))
        else:
            r = glass_r + 1
        section, interior = _tower_section(r, True)
        y = eave + dy
        for x, z in section - above_interior:
            if r and (x, z) not in interior and (dy == 0 or (x, z) not in above):
                state = m.pick("roof_stair", x, y, z, facing=_toward_tower_axis(x, z),
                               half="top" if dy == 0 else "bottom")
            else:
                state = m.pick("roof", x, y, z)
            canvas.set_block(x, y, z, state)
        above, above_interior = section, interior
    tip = eave + rise + 1
    canvas.set_block(0, tip, 0, m.pick("finial", 0, tip, 0))
    return tip


def _inhabited_bridge_house(c: VoxelCanvas, m: _Materials, left: int, right: int,
                            side: int, half: int, bay: int) -> None:
    """A party-wall house. Local v runs from the street to the river."""
    center = (left + right) // 2
    eave = 9 + (bay + int(side > 0)) % 3
    inward, outward = ("north", "south") if side > 0 else ("south", "north")

    def place(x, y, v, role, **props):
        z = side * v
        c.set_block(x, y, z, m.pick(role, x, y, z, **props))

    def beam(x, y, v, axis):
        z = side * v
        c.set_block(x, y, z, _with_beam_axis(m.pick("timber", x, y, z), axis))

    for x in range(left, right + 1):
        peak = eave + min(x - left, right - x)
        for v in range(4, half + 2):
            ground = 5 <= v <= half
            if ground:
                place(x, 0, v, "floor")
            place(x, 5, v, "floor")
            if v in (4, half + 1):
                beam(x, 5, v, "x")
                if x in (left + 1, center, right - 1):
                    place(x, 4, v, "wood_stair", half="top",
                          facing=outward if v == 4 else inward)
            for y in range(1, peak):
                if y == 5 or (y < 5 and not ground):
                    continue
                front, back = (5, half) if y < 5 else (4, half + 1)
                if x not in (left, right) and v not in (front, back):
                    continue
                if (x in (left, right) or y in (4, eave - 1) or
                        (v in (front, back) and
                         (x == center or (y >= eave and y == peak - 1)))):
                    beam(x, y, v, "x" if y in (4, eave - 1) else "y")
                else:
                    place(x, y, v, "upper_wall" if y > 4 or bay % 3 else "wall")
        # Both eaves touch the neighboring roof at the shared party wall.
        for v in range(3, half + 3):
            if min(x - left, right - x) == (right - left) // 2:
                place(x, peak, v, "roof")
                place(x, peak + 1, v, "roof_slab", type="bottom")
            else:
                place(x, peak, v, "roof_stair", half="bottom",
                      facing="east" if x <= center else "west")
            if v in (3, half + 2):
                beam(x, peak - 1, v, "z")

    for v, facing in ((5, inward), (half, outward), (4, inward), (half + 1, outward)):
        upper = v in (4, half + 1)
        bottom = 7 if upper else 2
        openings = (center - 1, center + 1) if upper else (right - 2,)
        for x in openings:
            for y in (bottom, bottom + 1):
                glass = m.pick("window", x, y, side * v)
                c.set_block(x, y, side * v, _glazing(glass, east=True, west=True,
                                                       north=False, south=False))
            face_v = v + (1 if facing == outward else -1)
            place(x, bottom - 1, face_v, "sill", type="top")
        for x in (openings[0] - 1, openings[-1] + 1):
            place(x, bottom, face_v, "shutter", facing=facing, open="true")

    door = m.pick("door", left + 2, 1, side * 5, facing=inward, half="lower")
    c.set_block(left + 2, 1, side * 5, door)
    c.set_block(left + 2, 2, side * 5, with_properties(door, half="upper"))
    # Backed ladder through a loft hatch, a waterside bed and a working shop below.
    for y in range(1, 6):
        c.set_block(left + 1, y, side * (half - 1), "ladder[facing=east]")
    bed_x = right - 2
    for v, part in ((half - 2, "foot"), (half - 1, "head")):
        color = ("red", "blue", "green")[bay % 3]
        c.set_block(bed_x, 6, side * v, f"{color}_bed[facing={outward},part={part}]")
    c.set_block(right - 1, 1, side * (half - 1), "barrel[facing=up]")
    fitting = ("crafting_table", f"lectern[facing={inward}]", "cartography_table")[bay % 3]
    c.set_block(right - 2, 1, side * (half - 1), fitting)
    place(right - 1, 1, 7, "wood_stair", facing="east", half="bottom")
    for y in (4, eave - 1):
        v = half - 2
        beam(center, y + 1, v, "x")
        c.set_block(center, y, side * v, _suspended_light(m.pick("light", center, y, side*v)))
    # Tie the upper pendant back to the walls across the open rafters.
    for x in range(left, right + 1):
        beam(x, eave, half - 2, "x")


def _inhabited_bridge_gate(c: VoxelCanvas, m: _Materials) -> None:
    """Paired square watchtowers with climbable chambers and a linking wall-walk."""
    def stone(x, y, z, role, **props):
        c.set_block(x, y, z, m.pick(role, x, y, z, **props))

    for side in (-1, 1):
        for x in range(1, 8):
            for v in range(4, 11):
                z = side * v
                edge = x in (1, 7) or v in (4, 10)
                corner = x in (1, 7) and v in (4, 10)
                for y in range(1, 17):
                    if y in (9, 16):
                        stone(x, y, z, "plinth_cap")
                    elif edge:
                        quoin = corner and y % 3 != 0
                        stone(x, y, z, "plinth_cap" if quoin or y in (5, 14) else "foundation")
        for x in range(0, 9):
            for v in range(3, 12):
                if x not in (0, 8) and v not in (3, 11):
                    continue
                z = side * v
                stone(x, 16, z, "plinth_cap")
                stone(x, 17, z, "plinth_cap")
                if (x + v) % 2:
                    stone(x, 18, z, "plinth_cap")
                    stone(x, 19, z, "masonry_slab", type="bottom")
                if (x in (0, 8)) != (v in (3, 11)) and (x + v) % 2:
                    facing = ("east" if x == 0 else "west") if x in (0, 8) else (
                        "south" if z < -10 or 0 < z < 4 else "north")
                    stone(x, 15, z, "masonry_stair", facing=facing, half="top")
        for floor in (0, 9):
            for y in (floor + 1, floor + 2, floor + 3):
                c.set_block(4, y, side * 4, "air")
            for face in (1, 7):
                for y in (floor + 3, floor + 4):
                    glass = m.pick("window_accent", face, y, side * 7)
                    c.set_block(face, y, side * 7, _glazing(glass, north=True, south=True,
                                                            east=False, west=False))
            c.set_block(6, floor + 1, side * 8, "barrel[facing=up]")
            stone(3, floor + 3, side * 9, "light")
            stone(3, floor + 4, side * 9, "wood_slab", type="top")
        for y in range(1, 17):
            c.set_block(2, y, side * 9, "ladder[facing=east]")
        # A set-back stone lookout and dark hipped cap rise above the roof street.
        # Enter through the hatch on the outer gallery and its cut-away corner.
        for x in range(2, 7):
            for v in range(5, 10):
                if x not in (2, 6) and v not in (5, 9):
                    continue
                for y in range(17, 23):
                    if (x in (2, 3) and v == 9 and y <= 18) or (
                            (x == 4 or v == 7) and y in (19, 20)):
                        continue
                    stone(x, y, side*v, "plinth_cap" if y in (18, 21) else "foundation")
                if x == 4 or v == 7:
                    stone(x, 20, side*v, "wood_slab", type="top")
        crown = "citadel_crown" if "citadel_crown" in m.roles else "roof"
        for x in range(0, 9):
            for v in range(3, 12):
                ring = max(abs(4 - x), abs(7 - v))
                if ring <= 2:
                    stone(x, 23, side*v, "plinth_cap")
                y = 27 - ring
                stone(x, y, side*v, crown)
                if ring < 4:
                    stone(x, y - 1, side*v, crown)
        for y in range(28, 32):
            stone(4, y, side * 7, "finial")
        for dx, length in ((1, 3), (2, 2), (3, 1)):
            for dy in range(length):
                c.set_block(4 + dx, 31 - dy, side * 7,
                            "red_wool" if side < 0 else "yellow_wool")

    for x in range(2, 7):
        for z in range(-3, 4):
            intrados = 8 - max(0, abs(z) - 1)
            for y in range(intrados, 10):
                stone(x, y, z, "plinth_cap" if y == intrados else "foundation")
            if x in (2, 6):
                stone(x, 10, z, "plinth_cap")
                if z % 2 == 0:
                    stone(x, 11, z, "masonry_slab", type="bottom")


def build_inhabited_fortified_bridge(span: int = 63, width: int = 25, *,
                                    water_y: int = -8, seabed_y: int = -16,
                                    style: Literal["medieval", "elven"] = "medieval",
                                    palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Span a river along +X with two furnished rows of houses and a western gate.

    Land the road at x=0 and span-1, y=0, z=0. Its five central blocks have
    four blocks of headroom. Twin gate towers communicate at floor y=9. House
    thresholds face the lane at |z|=5, lofts sit at y=5. The center waterway
    runs along Z. At depths up to 12 the cutwaters reach the surveyed bed;
    in deep water only the two dry end seats carry the single barrel vault.
    Supply the host river and banks before placement. Width includes both rows.
    """
    _dimension("span", span, 37)
    _dimension("width", width, 21)
    if width % 2 == 0:
        raise ValueError("width must be odd to center the street")
    if type(water_y) is not int or water_y > -6:
        raise ValueError("water_y must be an integer at or below -6 for boat clearance")
    if type(seabed_y) is not int or seabed_y >= water_y:
        raise ValueError("seabed_y must be an integer below water_y")
    if palette is None and style == "medieval":
        palette = "arks_terracotta_city"
    m = _harbor_materials(style, palette, seed)
    c = VoxelCanvas()
    half = width // 2
    shallow = water_y - seabed_y <= 12
    arches = 2 * max(1, round((span / 19 - 1) / 2)) + 1 if shallow else 1
    seats = [2 + round(i * (span - 5) / arches) for i in range(arches + 1)]
    spring = water_y + 1
    for x in range(span):
        near = min(abs(x - seat) for seat in seats)
        bank = x <= 2 or x >= span - 3
        pier = shallow and near <= 1
        if bank or pier:
            bottom = seabed_y if shallow else spring
        else:
            left = max(seat for seat in seats if seat < x)
            right = min(seat for seat in seats if seat > x)
            rx = (right - left) / 2 - int(shallow)
            ratio = (x - (left + right) / 2) / rx
            bottom = spring + round((-2 - spring) * math.sqrt(max(0.0, 1 - ratio * ratio)))
        for z in range(-half, half + 1):
            for y in range(bottom, 0):
                if bank or pier or y == bottom or abs(z) == half:
                    role = "plinth_cap" if y == bottom or y == -1 else "foundation"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
            role = "plinth_cap" if abs(z) < 4 else "floor"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))
        for side in (-1, 1):
            lip = side * (half + 1)
            # A projecting band picks out each voussoir against the dark spandrels.
            ring = max(spring, bottom)
            for y in range(ring, min(0, ring + 2)):
                role = "plinth_cap" if x % 4 else "foundation"
                c.set_block(x, y, lip, m.pick(role, x, y, lip))
            if shallow and near <= 2:
                # A flared lowest course and triangular cutwaters at both noses.
                c.fill((x, seabed_y, -half - 1), (x, seabed_y, half + 1), m.pick("foundation"))
                nose = 2 if near == 0 else 1
                for n in range(1, nose + 1):
                    z = side * (half + n)
                    top = min(spring + 1, -2) if near < 2 else seabed_y
                    c.fill((x, seabed_y, z), (x, top, z), m.pick("foundation", x, top, z))
            if x < 10 or x >= span - 3:
                c.set_block(x, 1, side * half, m.pick("masonry_wall", x, 1, side * half,
                                                      east="low", west="low", up="false"))
    _inhabited_bridge_gate(c, m)
    end = span - 4
    count = max(2, round((end - 10) / 9))
    for side in (-1, 1):
        edges = [10 + round(i * (end - 10) / count) for i in range(count + 1)]
        # Adjacent banks have different street rhythms while sharing terminal walls.
        if side > 0:
            for i in range(1, count):
                if i % 2 and edges[i + 1] - edges[i] >= 9:
                    edges[i] += 1
        for bay, (left, right) in enumerate(zip(edges, edges[1:])):
            _inhabited_bridge_house(c, m, left, right, side, half, bay)
    return c


def build_harbor_lighthouse(radius: int = 6, shaft_height: int = 20, *,
                            style: Literal["medieval", "elven"] = "medieval",
                            palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Center a tapered daymarked lighthouse at x=z=0 with its entrance facing +Z.

    Flood the outside through y=1. The quay meets a dry approach at (0,3,radius+2)
    and the north tide steps reach y=0. A continuous spiral serves the gallery at
    floor y=shaft_height+2. Its four axial walking cells are one radius from center.
    """
    _dimension("radius", radius, 5)
    _dimension("shaft_height", shaft_height, 12)
    m = _harbor_materials(style, palette, seed)
    canvas = VoxelCanvas()
    deck = shaft_height + 2
    # Widen the compact cages by a block so the framed glass never intersects
    # a turning landing. Two dry courses of gallery still surround the lantern.
    glass_r = radius - (2 if radius < 7 else 3)
    first, second = (shaft_height + 2) // 3, (2 * shaft_height + 2) // 3
    bands = max(2, (shaft_height + 3) // 7)
    tiers = ((1, first - 1, radius), (first, second - 1, radius - 1), (second, shaft_height - 1, radius - 2))
    sections = {r: _tower_section(r, True) for r in range(radius - 2, radius + 3)}

    quay, inner = sections[radius + 2]
    for x, z in quay:
        if (x, z) not in inner:
            canvas.set_block(x, 0, z, m.pick("foundation", x, 0, z))
            canvas.set_block(x, 1, z, m.pick("foundation", x, 1, z))
        role = "floor" if (x, z) in sections[radius][1] else "plinth_cap"
        canvas.set_block(x, 2, z, m.pick(role, x, 2, z))
    # The inset quay stair gives a boat a landing at both low and high water.
    for z in (-radius - 2, -radius - 1):
        for x, y in ((-1, 0), (0, 1), (1, 2)):
            for clear in range(y + 1, 3):
                canvas.set_block(x, clear, z, "air")
            state = (m.pick("plinth_cap", x, y, z) if x == -1 else
                     m.pick("masonry_stair", x, y, z, facing="east", half="bottom", shape="straight"))
            canvas.set_block(x, y, z, state)
    for x in (-radius - 1, radius + 1):
        z = 2
        canvas.set_block(x, 3, z, m.pick("masonry_wall", x, 3, z))
        canvas.set_block(x, 4, z, m.pick("masonry_slab", x, 4, z, type="bottom"))

    for tier, (low, high, r) in enumerate(tiers):
        disc, inside = sections[r]
        rim = disc - inside
        for course in range(low, high + 1):
            y = 2 + course
            shoulder = tier < 2 and course == high
            faces = disc - sections[r - 1][1] if shoulder else rim
            role = "upper_wall"
            if course <= max(2, shaft_height // 9):
                role = "foundation"
            elif tier and course < low + bands:
                role = "daymark"
            for x, z in faces:
                if shoulder and (x, z) not in sections[r - 1][0]:
                    state = m.pick("masonry_stair", x, y, z, facing=_toward_tower_axis(x, z), half="bottom")
                else:
                    state = m.pick(role, x, y, z)
                canvas.set_block(x, y, z, state)

        # Recess opposing windows through the actual wall. Their hood and stool
        # project a block beyond the jambs. Openings alternate around the shaft.
        for index, station in enumerate(range(low + 1, high, 7)):
            pair = ((1, 0), (-1, 0)) if (tier + index) % 2 == 0 else ((0, 1), (0, -1))
            for dx, dz in pair:
                if dz == 1 and station <= 4:
                    continue
                bottom = station + 2
                last = min(high + 1, bottom + 2)
                for y in range(bottom, last + 1):
                    canvas.set_block(dx * r, y, dz * r, "air")
                    x, z = dx * (r - 1), dz * (r - 1)
                    state = _glazing(m.pick("window", x, y, z), east=bool(dz), west=bool(dz),
                                     north=bool(dx), south=bool(dx))
                    canvas.set_block(x, y, z, state)
                    for side in (-1, 1):
                        jx, jz = x + dz * side, z - dx * side
                        canvas.set_block(jx, y, jz, m.pick("plinth_cap", jx, y, jz))
                canvas.set_block(x, bottom - 1, z, m.pick("plinth_cap", x, bottom - 1, z))
                x, z = dx * (r + 1), dz * (r + 1)
                canvas.set_block(x, bottom - 1, z, m.pick("masonry_slab", x, bottom - 1, z, type="top"))
                canvas.set_block(x, last + 1, z, m.pick("masonry_stair", x, last + 1, z,
                                                       facing=_toward_tower_axis(x, z), half="top"))

    # A recessed keeper's door sits behind a chamfered arch on the quay.
    for x in (-2, 2):
        for y in range(3, 7):
            canvas.set_block(x, y, radius + 1, m.pick("plinth_cap", x, y, radius + 1))
    for x in (-1, 1):
        canvas.set_block(x, 6, radius + 1, m.pick("masonry_stair", x, 6, radius + 1,
                                                 half="top", facing="west" if x < 0 else "east"))
    canvas.set_block(0, 6, radius + 1, m.pick("upper_wall", 0, 6, radius + 1))
    canvas.set_block(0, 7, radius + 1, m.pick("masonry_slab", 0, 7, radius + 1, type="bottom"))
    door = m.pick("door", 0, 3, radius, facing="south", open="false", powered="false", hinge="right")
    for y, half in ((3, "lower"), (4, "upper")):
        canvas.set_block(0, y, radius, with_properties(door, half=half))
    canvas.set_block(1 - radius, 3, 1, "minecraft:barrel[facing=east,open=false]")
    canvas.set_block(radius - 1, 3, -1, "minecraft:cartography_table")

    tip = _lighthouse_lantern(canvas, m, radius, glass_r, deck)
    _lighthouse_spiral(canvas, m, radius, deck)
    for index, y in enumerate(range(6, deck - 2, 6)):
        r = radius - (y - 2 >= first) - (y - 2 >= second)
        x, z = (r - 1, 1) if index % 2 == 0 else (1 - r, -1)
        canvas.set_block(x, y, z, m.pick("masonry_slab", x, y, z, type="bottom"))
        canvas.set_block(x, y - 1, z, _suspended_light(m.pick("hanging_light", x, y - 1, z)))

    def interior_samples():
        for y in range(6, deck, 5):
            r = radius - (y - 2 >= first) - (y - 2 >= second)
            for x in range(1 - r, r, 4):
                for z in range(1 - r, r, 4):
                    if (x, z) in sections[r][1]:
                        yield x, y, z
        # The hollow cupola extends above the luminous drum on large builds.
        inside = _tower_section(glass_r, True)[1]
        for x in range(1 - glass_r, glass_r, 4):
            for z in range(1 - glass_r, glass_r, 4):
                if (x, z) in inside:
                    yield x, deck + 3, z
                    yield x, deck + max(5, (radius + 3) // 2), z
        for y in range(deck + max(5, (radius + 3) // 2) + 2, tip, 5):
            yield 0, y, 0

    _academy_lighting(canvas, interior_samples())
    return canvas


def _mill_facade(canvas: VoxelCanvas, m: _Materials, side: str, width: int, depth: int,
                 loft: int, eave: int) -> None:
    """Stone wheelhouse below the projecting posts and plaster of the grain loft."""
    across = side in ("north", "south")
    length = width if across else depth
    axis = "x" if across else "z"
    bays = max(2, round((length - 1) / 5))
    posts = [round(i * (length - 1) / bays) for i in range(bays + 1)]

    def point(u, y, inset=0):
        if side == "south":
            return u, y, depth - 1 - inset
        if side == "north":
            return u, y, inset
        if side == "east":
            return width - 1 - inset, y, u
        return inset, y, u

    def place(u, y, inset, role, **props):
        p = point(u, y, inset)
        canvas.set_block(*p, m.pick(role, *p, **props))

    def beam(u, y, direction):
        p = point(u, y)
        canvas.set_block(*p, _with_beam_axis(m.pick("timber", *p), direction))

    for a, b in zip(posts, posts[1:]):
        mid = (a + b) // 2
        for u in range(a, b + 1):
            post = u in (a, b)
            for y in range(1, eave + 1):
                if y <= 3:
                    if u == mid and y == 2:
                        p = point(u, y, 1)
                        pane = _glazing(m.pick("window", *p), east=across, west=across,
                                        north=not across, south=not across)
                        canvas.set_block(*p, pane)
                        place(u, 1, 1, "plinth_cap")
                        place(u, 1, 0, "masonry_slab", type="top")
                    else:
                        place(u, y, 0, "plinth_cap" if post and y % 2 else "foundation")
                    continue
                if post or y in (4, loft, eave):
                    beam(u, y, "y" if post else axis)
                if u not in (0, length - 1):
                    if u == mid and loft + 1 <= y <= eave - 2:
                        p = point(u, y, 1)
                        canvas.set_block(*p, _glazing(m.pick("window_accent" if y == eave - 2
                                                            else "window", *p),
                                                      east=across, west=across,
                                                      north=not across, south=not across))
                    else:
                        place(u, y, 1, "upper_wall")
            # Paired knee braces bear against the top plate either side of the taller window.
            shoulder = min(u - a, b - u)
            if 0 < shoulder <= 2 and u != mid:
                beam(u, eave - 3 + shoulder, axis)
            if u == mid:
                place(u, loft, 0, "sill", type="top")
            if abs(u - mid) == 1 and not post:
                place(u, loft + 1, 0, "shutter", facing=side, open="true")


def _mill_waterwheel(canvas: VoxelCanvas, m: _Materials, width: int, depth: int,
                     radius: int, style: str) -> None:
    """Two dark wooden rims bound buckets over an open race and an outboard bearing."""
    cy, cz = radius - 1, depth // 2
    inner, outer, bank = width + 1, width + 3, width + 6
    for z in range(depth):
        for x in range(width - 1, bank + 1):
            bed = -3 if inner <= x <= outer and abs(z - cz) <= radius else -2
            canvas.set_block(x, bed, z, m.pick("foundation", x, bed, z))
            if bed == -3:
                canvas.set_block(x, -2, z, "minecraft:water[level=0]")
        for x in range(width, bank):
            canvas.set_block(x, -1, z, "minecraft:water[level=0]")
        for x in (width - 1, bank):
            canvas.set_block(x, -1, z, m.pick("foundation", x, -1, z))
            canvas.set_block(x, 0, z, m.pick("plinth_cap", x, 0, z))

    # The two cheeks remain wood when the caller chooses stone pillars for the building.
    frame = m.pick("timber", outer, cy, cz)
    block = parse_blockstate(frame)[0].removeprefix("minecraft:")
    if block.removeprefix("stripped_").removesuffix("_log").removesuffix("_wood") not in _JOINERY_WOODS:
        frame = "minecraft:stripped_pale_oak_log" if style == "elven" else "minecraft:stripped_spruce_log"
    spokes = {axis: _with_beam_axis(frame, axis) for axis in "xyz"}
    wood = "birch" if style == "elven" else "oak"
    rim = "minecraft:dark_oak_planks"
    for x in (inner, outer):
        for u in range(-radius, radius + 1):
            canvas.set_block(x, cy + u, cz, spokes["y"])
            canvas.set_block(x, cy, cz + u, spokes["z"])
        for sy, sz in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            facing = "south" if sy == sz else "north"
            for i in range(1, math.ceil(radius / math.sqrt(2)) + 1):
                if math.hypot(i, i) > radius + 0.75:
                    break
                y, z = cy + sy * i, cz + sz * i
                # The riser shares a face with both diagonal timbers.
                canvas.set_block(x, y, z, spokes["z"])
                if i > 1:
                    half = "bottom" if sy > 0 else "top"
                    canvas.set_block(x, y - sy, z, f"{wood}_stairs[facing={facing},half={half}]")
        for dy in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                if abs(math.hypot(dy, dz) - radius) <= 0.75:
                    canvas.set_block(x, cy + dy, cz + dz, rim)

    # Flat boards span the cheeks. Each has a second seat one cell toward the axle.
    count = max(16, 8 * round(radius / 3))
    for i in range(count):
        angle = math.tau * i / count
        dy, dz = round(radius * math.cos(angle)), round(radius * math.sin(angle))
        iy, iz = dy, dz
        if abs(dy) > abs(dz):
            iy -= 1 if dy > 0 else -1
        else:
            iz -= 1 if dz > 0 else -1
        for y, z in ((cy + dy, cz + dz), (cy + iy, cz + iz)):
            state = (f"{wood}_slab[type={'top' if dy > 0 else 'bottom'},"
                     f"waterlogged={'true' if y == -1 else 'false'}]")
            canvas.set_block(inner + 1, y, z, state)

    for dz in (-1, 1):
        for y in range(1, cy - 1):
            canvas.set_block(bank, y, cz + dz, m.pick("foundation", bank, y, cz + dz)
                             if y == 1 else spokes["y"])
    for z in range(cz - 1, cz + 2):
        canvas.set_block(bank, cy - 1, z, spokes["z"])
    canvas.fill((width - 5, cy, cz), (bank, cy, cz), spokes["x"])


def _mill_cellar(canvas: VoxelCanvas, m: _Materials, depth: int) -> None:
    """A dry stone sack store with a west-backed ladder through the grinding floor."""
    north, south = depth - 10, depth - 3
    for x in range(4, 11):
        for z in range(north, south + 1):
            canvas.set_block(x, -4, z, m.pick("plinth_cap", x, -4, z))
            if x in (4, 10) or z in (north, south):
                for y in range(-3, 0):
                    canvas.set_block(x, y, z, m.pick("foundation", x, y, z))
    for y in range(-3, 1):
        canvas.set_block(5, y, depth - 5, "minecraft:ladder[facing=east]")
    for x in (6, 7, 8):
        canvas.set_block(x, -3, north + 1, "minecraft:barrel[facing=south,open=false]")
    canvas.set_block(6, -2, north + 1, "minecraft:hay_block[axis=z]")
    canvas.set_block(9, -3, south - 1, "minecraft:hay_block[axis=x]")
    canvas.set_block(8, -1, south - 1, _suspended_light(m.pick("light", 8, -1, south - 1)))


def _mill_stones(canvas: VoxelCanvas, m: _Materials, x: int, z: int, axle_y: int) -> None:
    """An upright pit wheel meshes with the spindle's crown beneath an offset grain chute."""
    loft = axle_y + 2
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            if abs(dx) + abs(dz) <= 3:
                canvas.set_block(x + dx, 1, z + dz, "minecraft:polished_andesite")
                canvas.set_block(x + dx, 2, z + dz, "minecraft:smooth_stone_slab[type=bottom]")
    for y in range(2, loft + 1):
        if y != axle_y:  # The horizontal axle already meets the spindle here.
            canvas.set_block(x, y, z, _with_beam_axis(m.pick("timber", x, y, z), "y"))

    # The vertical gear sits clear of the stone casing against the wheelhouse wall.
    gear_x = x + 3
    for dy, dz, axis in ((-1, 0, "y"), (1, 0, "y"), (0, -1, "z"), (0, 1, "z")):
        p = gear_x, axle_y + dy, z + dz
        canvas.set_block(*p, _with_beam_axis(m.pick("timber", *p), axis))
        tip = gear_x, axle_y + 2 * dy, z + 2 * dz
        canvas.set_block(*tip, m.pick("wood_slab", *tip, type="top" if dy < 0 else "bottom"))
    for dy in (-1, 1):
        for dz in (-1, 1):
            p = gear_x, axle_y + dy, z + dz
            canvas.set_block(*p, "minecraft:dark_oak_planks")
    for dx, dz in ((0, -1), (0, 1), (-1, 0), (1, 0), (2, 0)):
        p = x + dx, axle_y + 1, z + dz
        canvas.set_block(*p, m.pick("wood_slab", *p, type="bottom"))
    for dz in (-1, 1):
        p = x + 1, axle_y, z + dz
        canvas.set_block(*p, m.pick("railing", *p))

    # Grain bypasses the solid spindle through a separate hole in the loft boards.
    feed_x, feed_z = x - 1, z - 1
    canvas.set_block(feed_x, loft, feed_z, "minecraft:air")
    for dx, dz, facing in ((1, 0, "east"), (-1, 0, "west"), (0, 1, "south"), (0, -1, "north")):
        p = feed_x + dx, loft + 1, feed_z + dz
        canvas.set_block(*p, m.pick("wood_stair", *p, facing=facing, half="bottom"))
    canvas.set_block(feed_x, loft + 1, feed_z, "minecraft:composter[level=5]")
    for y in range(4, loft):
        for x_offset, facing in ((-1, "west"), (0, "east")):
            p = feed_x + x_offset, y, feed_z
            canvas.set_block(*p, m.pick("shutter", *p, facing=facing, open="true"))
    canvas.set_block(feed_x, 3, feed_z, m.pick("wood_stair", feed_x, 3, feed_z, facing="north", half="bottom"))
    canvas.set_block(feed_x, 3, z, m.pick("wood_slab", feed_x, 3, z, type="bottom"))


def build_waterwheel_mill(width: int = 17, depth: int = 19, *, wheel_radius: int = 5,
                          style: Literal["medieval", "elven"] = "medieval",
                          palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Build a timber grain mill with an east wheel, stone room and stair-served loft.

    The south door is at (width//2,1,depth-1). The race water at Y=-1 runs along Z,
    between the house at X=width-1 and the outer bank at X=width+6. The axle is at
    Y=wheel_radius-1, Z=depth//2. The loft stands two blocks above the axle. The dry
    cellar floor is at Y=-4 and its ladder passes through (5,0,depth-5).
    """
    _dimension("width", width, 15)
    _dimension("depth", depth, 15)
    _dimension("wheel_radius", wheel_radius, 4)
    if depth < 2 * wheel_radius + 5:
        raise ValueError("depth must leave at least two cells beyond each end of the wheel")
    m = _harbor_materials(style, palette, seed)
    canvas = VoxelCanvas()
    cx, cz = width // 2, depth // 2
    shaft_x, loft, foot_z = width - 5, wheel_radius + 1, depth - 4
    eave = loft + 4
    rise = (width + 1) // 2 - 1

    for x in range(width):
        for z in range(depth):
            rim = x in (0, width - 1) or z in (0, depth - 1)
            if rim:
                canvas.set_block(x, -1, z, m.pick("foundation", x, -1, z))
            canvas.set_block(x, 0, z, m.pick("plinth_cap" if rim else "floor", x, 0, z))
            if not (2 <= x <= 3 and foot_z - loft <= z < foot_z):
                canvas.set_block(x, loft, z, m.pick("floor", x, loft, z))
    for side in ("north", "south", "east", "west"):
        _mill_facade(canvas, m, side, width, depth, loft, eave)

    # Flush front and rear gables close against the tiled roof, with grain-room vents.
    def roof_height(x):
        return eave + _roof_course("a_frame", min(x + 1, width - x) / ((width + 1) // 2), rise)

    for z in (0, depth - 1):
        for x in range(1, width - 1):
            top = roof_height(x)
            for y in range(eave + 1, top + 1):
                if x == cx or y >= top - 1:
                    block = _with_beam_axis(m.pick("timber", x, y, z), "y" if x == cx else "x")
                elif abs(x - cx) in (1, 2) and eave + 2 <= y <= min(top - 2, eave + 4):
                    block = _glazing(m.pick("window", x, y, z), east=True, west=True, north=False, south=False)
                else:
                    block = m.pick("upper_wall", x, y, z)
                canvas.set_block(x, y, z, block)
    canvas.paste(build_pitched_roof(width, depth, rise, palette=m.roles, seed=seed), (0, eave, 0))
    # Set back only the projecting eave within the wheel's swept disk. The underlying
    # roof and east wall stay continuous, with a full air cell beside the inner cheek.
    for y in (eave - 1, eave):
        for z in range(cz - wheel_radius, cz + wheel_radius + 1):
            if math.hypot(y - (wheel_radius - 1), z - cz) <= wheel_radius + 0.75:
                canvas.set_block(width, y, z, "minecraft:air")

    # A two-wide stair runs north; its treads have timber risers and an open top landing.
    _academy_classroom_stairs(canvas, m, 2, foot_z, -1, loft)
    for z in range(foot_z - loft + 1, foot_z):
        canvas.set_block(4, loft + 1, z, m.pick("railing", 4, loft + 1, z, north="true", south="true"))
    for x in (2, 3):
        canvas.set_block(x, loft + 1, foot_z, m.pick("railing", x, loft + 1, foot_z, east="true", west="true"))

    _mill_cellar(canvas, m, depth)
    _mill_waterwheel(canvas, m, width, depth, wheel_radius, style)
    _mill_stones(canvas, m, shaft_x, cz, wheel_radius - 1)

    # Stow grain in the north bays. The miller can approach both the stones and the bin.
    for y in (1, loft + 1):
        for x in range(5, min(cx + 1, width - 7)):
            canvas.set_block(x, y, 2, "minecraft:hay_block[axis=x]")
            canvas.set_block(x, y, 3, "minecraft:barrel[facing=south,open=false]")
        canvas.set_block(5, y + 1, 2, "minecraft:hay_block[axis=z]")
        canvas.set_block(width - 3, y, depth - 3, "minecraft:barrel[facing=up,open=false]")
        canvas.set_block(width - 4, y, depth - 3, "minecraft:hay_block[axis=y]")
    canvas.set_block(width - 3, 1, 3, "minecraft:grindstone[face=floor,facing=west]")

    # Both doors open onto a clear centerline. A small projecting gable shelters the sack hoist.
    for bottom in (1, loft + 1):
        door = m.pick("door", cx, bottom, depth - 1, facing="south", hinge="right", open="false")
        for i, half in enumerate(("lower", "upper")):
            canvas.set_block(cx, bottom + i, depth - 2, "minecraft:air")
            canvas.set_block(cx, bottom + i, depth - 1, with_properties(door, half=half))
        for x in (cx - 1, cx + 1):
            for y in range(bottom, bottom + 2):
                canvas.set_block(x, y, depth - 1, m.pick("plinth_cap", x, y, depth - 1) if bottom == 1
                                 else _with_beam_axis(m.pick("timber", x, y, depth - 1), "y"))
        canvas.set_block(cx, bottom + 2, depth - 1, _with_beam_axis(m.pick("timber", cx, bottom + 2, depth - 1), "x"))
    for dx in range(-2, 3):
        x = cx + dx
        canvas.set_block(x, -3, depth + 2, m.pick("foundation", x, -3, depth + 2))
        canvas.set_block(x, -2, depth + 2, m.pick("masonry_stair", x, -2, depth + 2, facing="north", half="bottom"))
        canvas.set_block(x, -2, depth + 1, m.pick("foundation", x, -2, depth + 1))
        canvas.set_block(x, -1, depth + 1, m.pick("masonry_stair", x, -1, depth + 1, facing="north", half="bottom"))
        canvas.set_block(x, -1, depth, m.pick("foundation", x, -1, depth))
        canvas.set_block(x, 0, depth, m.pick("masonry_stair", x, 0, depth, facing="north", half="bottom"))
        canvas.set_block(x, loft, depth, m.pick("wood_slab", x, loft, depth, type="top"))
        if abs(dx) == 2:
            canvas.set_block(x, loft - 1, depth, m.pick("wood_stair", x, loft - 1, depth,
                                                       facing="north", half="top"))
            for y in range(loft + 1, loft + 4):
                canvas.set_block(x, y, depth, m.pick("railing", x, y, depth))
    for x in (cx - 3, cx + 3):
        canvas.set_block(x, -3, depth + 2, m.pick("plinth_cap", x, -3, depth + 2))
    hood = build_pitched_roof(5, 2, rise=2, palette=m.roles, seed=seed)
    canvas.paste(hood, (cx - 2, loft + 4, depth - 1))
    for z in range(depth - 1, depth + 3):
        canvas.set_block(cx, loft + 4, z, _with_beam_axis(m.pick("timber", cx, loft + 4, z), "z"))
    canvas.set_block(cx, loft + 3, depth + 2, "minecraft:barrel[facing=east,open=false]")
    canvas.set_block(cx, loft + 2, depth + 2, m.pick("railing", cx, loft + 2, depth + 2))

    # Loft ties carry pendants. The stone room has visible lights against the floor joists.
    for z in range(3, depth - 2, 7):
        for x in range(1, width - 1):
            canvas.set_block(x, eave - 1, z, _with_beam_axis(m.pick("timber", x, eave - 1, z), "x"))
        for y in range(eave, roof_height(cx)):
            canvas.set_block(cx, y, z, _with_beam_axis(m.pick("timber", cx, y, z), "y"))
        for x in {max(5, width // 3), min(width - 4, 2 * width // 3)}:
            canvas.set_block(x, eave - 2, z, _suspended_light(m.pick("light", x, eave - 2, z)))
        canvas.set_block(cx, loft - 1, z, _suspended_light(m.pick("light", cx, loft - 1, z)))
    _academy_lighting(canvas, ((x, y, z) for x in range(2, width - 2, 4)
                              for z in range(2, depth - 2, 4) for y in range(3, roof_height(x) - 1, 4)
                              if y != loft))
    return canvas


def _market_paving(canvas: VoxelCanvas, m: _Materials, width: int, depth: int) -> None:
    """Flush edge drains, cart tracks and an octagonal compass around the civic monument."""
    cx, cz = width // 2, depth // 2
    for x in range(width):
        for z in range(depth):
            dx, dz = abs(x - cx), abs(z - cz)
            major, minor = max(dx, dz), min(dx, dz)
            radius = max(major, (2 * (dx + dz) + 2) // 3)
            edge = min(x, z, width - x - 1, depth - z - 1)
            if radius == 6 or edge == 0 or (minor == 2 and radius > 6):
                state = m.pick("masonry_slab", x, 0, z, type="top")
            elif (minor == 0 and 4 <= major <= 8) or (minor == 1 and major == 7):
                state = m.pick("accent", x, 0, z)
            elif edge == 1 or radius == 5 or (x // 3 + z // 3) % 4 == 0:
                state = m.pick("foundation", x, 0, z)
            else:
                state = m.pick("plinth_cap", x, 0, z)
            canvas.set_block(x, 0, z, state)


def _market_stall(m: _Materials, trade: int, style: str) -> VoxelCanvas:
    """Seven-wide, front at +Z. A different fabric cut and stock mark each trade."""
    canvas = VoxelCanvas()
    fabrics = (("red", "white"), ("cyan", "light_gray"), ("yellow", "white"), ("green", "white"))
    if style == "elven":
        fabrics = (("purple", "white"), ("cyan", "light_blue"), ("blue", "white"), ("green", "lime"))
    dye, lining = fabrics[trade]
    # Cut each awning from the rear to the counter, with a high back or a central ridge.
    profile = ((5, 5, 5, 4, 4, 4), (4, 5, 5, 5, 4, 4),
               (5, 6, 6, 5, 5, 4), (5, 5, 6, 6, 5, 4))[trade]
    for x in (-3, 3):
        for z in (0, 4):
            canvas.set_block(x, 1, z, m.pick("masonry_wall", x, 1, z))
            canvas.set_block(x, 2, z, _with_beam_axis(m.pick("timber", x, 2, z), "y"))
            canvas.fill((x, 3, z), (x, profile[z] - 1, z), m.pick("railing", x, 3, z))
    for z in (0, 4):
        for x in range(-2, 3):
            canvas.set_block(x, profile[z] - 1, z, m.pick("wood_slab", x, 4, z, type="top"))

    for x in range(-3, 4):
        striped = (x + 3) % (3 if trade == 2 else 2) == 1
        color = lining if striped else dye
        wool = f"minecraft:{color}_wool"
        for z, y in enumerate(profile):
            canvas.set_block(x, y, z, wool)
            if z and profile[z - 1] != y:
                shoulder = z if y > profile[z - 1] else z - 1
                canvas.set_block(x, min(y, profile[z - 1]), shoulder, wool)
        if (x + trade) % 2 == 0:
            # The lower scallops end in individual strips instead of a solid fascia.
            canvas.set_block(x, profile[-1] - 1, 5, wool)
            canvas.set_block(x, profile[-1], 5, f"minecraft:{color}_carpet")
    canvas.set_block(1, profile[2] - 1, 2, _suspended_light(m.pick("hanging_light", 1, 4, 2)))

    for x in range(-2, 3):
        state = ("minecraft:barrel[facing=south]" if abs(x) == 2
                 else m.pick("wood_slab", x, 1, 4, type="top"))
        canvas.set_block(x, 1, 4, state)
    # A stock crate and two sample goods leave a face-to-face trading position.
    cargo, sample, second = (
        ("hay_block[axis=x]", "honeycomb_block", "yellow_candle[candles=3,lit=false]"),
        ("barrel[facing=north]", "dead_tube_coral_block", "sea_pickle[pickles=3,waterlogged=false]"),
        ("crafting_table", "blue_wool", "orange_carpet"),
        ("composter[level=6]", "pumpkin", "potted_fern"),
    )[trade]
    canvas.set_block(-2, 1, 1, "minecraft:" + cargo)
    canvas.set_block(-2, 2, 4, "minecraft:" + sample)
    canvas.set_block(1, 2, 4, "minecraft:" + second)
    # Display the trade's emblem above eye level on a bracket facing the main aisle.
    for z in (5, 6):
        canvas.set_block(-3, 3, z, m.pick("wood_slab", -3, 3, z, type="top"))
    canvas.set_block(-3, 4, 6, "minecraft:" + sample)
    # A block-built shopkeeper travels with the blocks through either schematic format.
    canvas.set_block(0, 1, 2, f"minecraft:{dye}_wool")
    canvas.set_block(0, 2, 2, "minecraft:terracotta")
    canvas.set_block(0, 2, 3, "minecraft:oak_button[face=wall,facing=south]")
    canvas.set_block(0, 3, 2, f"minecraft:{lining}_carpet")
    return canvas


def _market_well(canvas: VoxelCanvas, m: _Materials, cx: int, cz: int, style: str) -> None:
    """A curbed draw-well, turning windlass, suspended bucket and shingled hood."""
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            if abs(dx) + abs(dz) > 3:
                continue
            x, z = cx + dx, cz + dz
            rim = max(abs(dx), abs(dz)) == 2
            state = m.pick("plinth_cap", x, 1, z) if rim else "minecraft:water[level=0]"
            canvas.set_block(x, 1, z, state)
    for dx in (-2, 2):
        x = cx + dx
        canvas.fill((x, 2, cz), (x, 6, cz), _with_beam_axis(m.pick("timber", x, 2, cz), "y"))
        canvas.fill((x, 5, cz - 2), (x, 5, cz + 2), _with_beam_axis(m.pick("timber", x, 5, cz), "z"))
        for dz in (-1, 1):
            canvas.set_block(x, 4, cz + dz, m.pick("wood_stair", x, 4, cz + dz,
                             facing="north" if dz > 0 else "south", half="top", shape="straight"))
    canvas.fill((cx - 2, 4, cz), (cx + 2, 4, cz), _with_beam_axis(m.pick("timber", cx, 4, cz), "x"))
    cord = m.pick("railing", cx, 3, cz) if style == "elven" else "minecraft:chain[axis=y]"
    canvas.set_block(cx, 3, cz, cord)
    canvas.set_block(cx, 2, cz, "minecraft:barrel[facing=up]")
    canvas.set_block(cx + 3, 4, cz, "minecraft:oak_button[face=wall,facing=east]")
    canvas.fill((cx - 3, 6, cz), (cx + 3, 6, cz), _with_beam_axis(m.pick("timber", cx, 6, cz), "x"))
    for dx in range(-3, 4):
        x = cx + dx
        canvas.set_block(x, 7, cz, m.pick("roof_slab", x, 7, cz, type="bottom"))
        for dz in (-2, -1, 1, 2):
            z, y = cz + dz, 7 - abs(dz)
            if abs(dz) == 1:
                canvas.set_block(x, y - 1, z, m.pick("roof_slab", x, y - 1, z, type="top"))
            canvas.set_block(x, y, z, m.pick("roof_stair", x, y, z,
                             facing="south" if dz < 0 else "north", half="bottom", shape="straight"))
    for dz in (-2, 2):
        canvas.set_block(cx, 4, cz + dz, _suspended_light(m.pick("hanging_light", cx, 4, cz + dz)))


def _market_cross(canvas: VoxelCanvas, m: _Materials, cx: int, cz: int) -> None:
    """Four cardinal guild arms with pendants above a stepped preaching base."""
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            if abs(dx) + abs(dz) <= 3:
                x, z = cx + dx, cz + dz
                outer = max(abs(dx), abs(dz)) == 2
                state = (m.pick("masonry_slab", x, 1, z, type="bottom") if outer
                         else m.pick("plinth_cap", x, 1, z))
                canvas.set_block(x, 1, z, state)
    for y in range(2, 10):
        role = "accent" if y in (2, 6, 9) else "plinth_cap"
        canvas.set_block(cx, y, cz, m.pick(role, cx, y, cz))
    for dx, dz, toward in ((-1, 0, "east"), (1, 0, "west"), (0, -1, "south"), (0, 1, "north")):
        x, z = cx + dx, cz + dz
        canvas.set_block(x, 2, z, m.pick("masonry_stair", x, 2, z, facing=toward, half="bottom"))
        canvas.set_block(x, 6, z, m.pick("masonry_stair", x, 6, z, facing=toward, half="top"))
        canvas.set_block(x, 7, z, m.pick("plinth_cap", x, 7, z))
        x, z = x + dx, z + dz
        canvas.set_block(x, 7, z, m.pick("accent", x, 7, z))
        canvas.set_block(x, 8, z, m.pick("masonry_slab", x, 8, z, type="bottom"))
        canvas.set_block(x, 6, z, _suspended_light(m.pick("hanging_light", x, 6, z)))
    canvas.set_block(cx, 10, cz, m.pick("masonry_slab", cx, 10, cz, type="bottom"))


def _market_handcart(canvas: VoxelCanvas, m: _Materials, cz: int) -> None:
    """Two wheels on one axle, slatted load bed, cargo and a pair of draw shafts."""
    axle = cz - 5
    for x in range(1, 5):
        canvas.set_block(x, 1, axle, _with_beam_axis(m.pick("timber", x, 1, axle), "x"))
    for x, outward in ((0, "west"), (5, "east")):
        canvas.set_block(x, 1, axle, f"minecraft:oak_button[face=wall,facing={outward}]")
    for x in (2, 3):
        for z in range(axle - 1, axle + 2):
            canvas.set_block(x, 2, z, m.pick("wood_slab", x, 2, z, type="top"))
        canvas.set_block(x, 2, axle + 2, m.pick("railing", x, 2, axle + 2, north="true", south="true"))
        canvas.set_block(x, 2, axle + 3, m.pick("railing", x, 2, axle + 3, north="true"))
    for x, facing in ((1, "west"), (4, "east")):
        for z in range(axle - 1, axle + 2):
            canvas.set_block(x, 2, z, m.pick("shutter", x, 2, z, facing=facing, open="true"))
    canvas.set_block(2, 3, axle - 1, "minecraft:barrel[facing=north]")
    canvas.set_block(3, 3, axle, "minecraft:hay_block[axis=z]")


def _rowblock_storey(c: VoxelCanvas, m: _Materials, left: int, right: int, shop: int,
                     floor: int, unit: int, units: int, plaster: str) -> None:
    """One room enclosed by its two one-block party walls. Only the row ends get side lights."""
    front = shop + 3 if floor else shop
    mid = (left + right) // 2
    beam = _with_beam_axis(m.pick("timber", left, floor, front), "x")
    for z in range(front + 1):
        for x in range(left, right + 1):
            deck = beam if z in (0, front) and floor else m.pick("floor", x, floor, z)
            c.set_block(x, floor, z, deck)
    post = _with_beam_axis(m.pick("timber", left, floor + 1, front), "y")
    for y in range(floor + 1, floor + 5):
        for x in (left, right):
            end = x == left and unit == 0 or x == right and unit == units - 1
            for z in range(1, front):
                if end and z % 6 in (2, 3) and y - floor in (2, 3):
                    state = _glazing(m.pick("window", x, y, z), east=False, west=False,
                                     north=True, south=True)
                elif z % 6 == 0:
                    state = post
                else:
                    state = m.pick(plaster if floor else "wall", x, y, z)
                c.set_block(x, y, z, state)
        for z in (0, front):
            for x in range(left, right + 1):
                if x in (left, mid, right):
                    state = post
                elif y - floor in (2, 3) and left + 1 < x < right - 1:
                    role = "window_accent" if y - floor == 3 and (unit + x) % 4 == 0 else "window"
                    state = _glazing(m.pick(role, x, y, z), east=True, west=True,
                                     north=False, south=False)
                else:
                    state = m.pick(plaster if floor else "wall", x, y, z)
                c.set_block(x, y, z, state)
    if floor:
        # Paired windows sit between full-height posts. The projecting sill and
        # shutters catch the light in front of the plaster and inset glazing.
        for x in range(left + 1, right):
            z = front + 1
            if x in (left + 1, right - 1):
                c.set_block(x, floor + 2, z, m.pick("shutter", x, floor + 2, z,
                                                    facing="south", open="true"))
            elif x != mid:
                c.set_block(x, floor + 1, z, m.pick("sill", x, floor + 1, z, type="top"))
        for x in (left + 1, right - 1):
            c.set_block(x, floor, front + 1, m.pick("wood_stair", x, floor, front + 1,
                                                   facing="north", half="top"))
    else:
        entry = left + 2
        door = m.pick("door", entry, 1, front)
        for y, half in ((1, "lower"), (2, "upper")):
            c.set_block(entry, y, front, with_properties(door, facing="south", half=half,
                                                        hinge="left", open="false", powered="false"))
        # Join every arcade bay on the same pier line. The public can walk
        # across the whole frontage under the jettied upper floor.
        for x, dx, toward in ((left, 1, "west"), (right, -1, "east")):
            c.set_block(x, 1, front + 3, m.pick("plinth_cap", x, 1, front + 3))
            c.fill((x, 2, front + 3), (x, 4, front + 3), post)
            c.set_block(x + dx, 4, front + 3, m.pick("wood_stair", x + dx, 4, front + 3,
                                                     facing=toward, half="top"))
        c.fill((left + 1, 5, front + 3), (right - 1, 5, front + 3), beam)
        c.set_block(mid, 4, front + 3, _suspended_light(m.pick("hanging_light", mid, 4, front + 3)))


def _rowblock_roof(c: VoxelCanvas, m: _Materials, left: int, right: int, front: int,
                   eave: int, unit: int, units: int, plaster: str, tile: str) -> None:
    """Intersect a street-facing dormer with the transverse ridge of each eave-front house."""
    gabled = unit % 2 == 0
    mid = (left + right) // 2
    for x in range(left, right + 1):
        for z in range(-1, front + 2):
            a, b = (x - left, right - x) if gabled else (z + 1, front + 1 - z)
            main = eave + min(a, b)
            dormer = not gabled and abs(x - mid) <= 2 and z >= front - 4
            crest = eave + 4 - abs(x - mid)
            dormer = dormer and crest > main
            top = crest if dormer else main
            if dormer:
                peak, toward = x == mid, "east" if x < mid else "west"
            else:
                peak = abs(a - b) <= 1
                toward = ("east" if a < b else "west") if gabled else ("south" if a < b else "north")
            if (gabled and z in (0, front)) or (not gabled and x in (left, right) and 0 <= z <= front):
                for y in range(eave, main):
                    state = m.pick(plaster, x, y, z)
                    if gabled and x == mid:
                        state = _with_beam_axis(m.pick("timber", x, y, z), "y")
                    if gabled and abs(x - mid) == 1 and y == eave + 1:
                        state = _glazing(m.pick("window_accent", x, y, z), east=True, west=True,
                                         north=False, south=False)
                    if not gabled:
                        dz = abs(z - front // 2)
                        exposed_end = unit == 0 and x == left or unit == units - 1 and x == right
                        if y == eave or dz == 0 or dz == y - eave + 1:
                            state = _with_beam_axis(m.pick("timber", x, y, z), "z" if y == eave else "y")
                        elif exposed_end and dz in (1, 2) and y - eave in (2, 3):
                            state = _glazing(m.pick("window", x, y, z), east=False, west=False,
                                             north=True, south=True)
                    c.set_block(x, y, z, state)
            if dormer and (z == front or (abs(x - mid) == 2 and z < front)):
                for y in range(main, top):
                    state = m.pick(plaster, x, y, z)
                    if z == front and x == mid and y in (eave + 1, eave + 2):
                        state = _glazing(m.pick("window_accent", x, y, z), east=True, west=True,
                                         north=False, south=False)
                    c.set_block(x, y, z, state)
            # Shingle courses lap on the block below; this seals every diagonal
            # and makes the exposed bargeboards read as a continuous edge.
            if top > eave:
                c.set_block(x, top - 1, z, m.pick(tile, x, top - 1, z))
            if peak:
                state = m.pick(tile + "_slab", x, top, z, type="bottom")
            else:
                state = m.pick(tile + "_stair", x, top, z, facing=toward, half="bottom", shape="straight")
            c.set_block(x, top, z, state)
    # Chimney pots at intervals break the long rear roofline.
    if unit % 3 != 1:
        x, z = right - 2, 2
        top = eave + (min(x - left, right - x) if gabled else min(z + 1, front + 1 - z)) + 2
        c.fill((x, 1, z), (x, top, z), m.pick("wall", x, eave, z))
        c.set_block(x, top + 1, z, m.pick("masonry_slab", x, top + 1, z, type="top"))
        c.set_block(x, top + 2, z, "minecraft:flower_pot")


def _rowblock_rooms(c: VoxelCanvas, m: _Materials, left: int, right: int, shop: int,
                    storeys: int, trade: int) -> None:
    stock = ("honeycomb_block", "lectern[facing=west]", "crafting_table",
             "cartography_table", "bookshelf")
    c.set_block(right - 2, 1, shop - 2, "minecraft:" + stock[trade])
    c.set_block(right - 1, 1, shop - 3, "minecraft:barrel[facing=west]")
    for z in range(shop - 3, shop):
        c.set_block(right - 3, 1, z, m.pick("wood_slab", right - 3, 1, z, type="top"))
    c.set_block(right - 3, 2, shop - 2, "minecraft:potted_fern")
    mid = (left + right) // 2
    for level in range(storeys):
        floor = level * 5
        c.set_block(mid, floor + 4, shop - 1,
                    _suspended_light(m.pick("hanging_light", mid, floor + 4, shop - 1)))
        if level:
            x, z = right - 2, shop + 1
            dye = ("cyan", "orange", "red", "yellow", "green")[trade]
            bed = f"minecraft:{dye}_bed[facing=north,occupied=false,part=foot]"
            c.set_block(x, floor + 1, z, bed)
            c.set_block(x, floor + 1, z - 1, with_properties(bed, part="head"))
            c.set_block(x + 1, floor + 1, z - 1, "minecraft:bookshelf")
            c.set_block(x + 1, floor + 2, z - 1, "minecraft:candle[candles=2,lit=true]")
    for level in range(storeys - 1):
        floor = level * 5
        x, toward = (left + 1, "north") if level == 0 else (left + 2, "south")
        for step in range(5):
            y, z = floor + step + 1, 6 - step if level == 0 else 2 + step
            c.fill((x, y + 1, z), (x, y + 3, z), "air")
            if step:
                c.fill((x, floor + 1, z), (x, y - 1, z), m.pick("trim", x, y, z))
            c.set_block(x, y, z, m.pick("wood_stair", x, y, z, facing=toward, half="bottom"))


def _rowblock_streamers(c: VoxelCanvas, m: _Materials, x: int, arcade: int, trade: int, style: str) -> None:
    """Hang two pointed wool pennants on the cord from a jetty to its opposite mast."""
    outer = arcade + 7
    c.set_block(x, 1, outer, m.pick("plinth_cap", x, 1, outer))
    post = _with_beam_axis(m.pick("timber", x, 2, outer), "y")
    c.fill((x, 2, outer), (x, 7, outer), post)
    c.set_block(x, 8, outer, m.pick("wood_slab", x, 8, outer, type="bottom"))
    cord = (m.pick("railing", x, 7, outer, north="true", south="true")
            if style == "elven" else "minecraft:chain[axis=z]")
    c.fill((x, 7, arcade + 1), (x, 7, outer - 1), cord)
    dyes = ("red", "yellow", "cyan", "white", "orange")
    for i, offset in enumerate((1, 4)):
        z = arcade + offset
        cloth = f"minecraft:{dyes[(trade + 2 * i) % len(dyes)]}_wool"
        # A solid knot carries the cloth's weight; leave daylight between the tails.
        c.set_block(x, 7, z + 1, _with_beam_axis(m.pick("timber", x, 7, z + 1), "z"))
        c.fill((x, 6, z), (x, 6, z + 1), cloth)
        c.set_block(x, 5, z + 1 - i, cloth)


def build_party_wall_rowblock(
    units: int = 4, bay_width: int = 8, depth: int = 11, *, street_banners: bool = True,
    style: str = "medieval", palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Three to five furnished townhouses sharing walls at X=i*bay_width.

    Doors face south at (i*bay_width+2, 1, depth-1). The public arcade runs
    along X beneath the first floor, supported at Z=depth+2. Street centre is
    Z=depth+6 at deck Y=0. Bounds span X=0..units*bay_width, Z=-1..depth+9.
    Rows mix two and three storeys; upper decks at Y=5 and 10 are reached by
    stairs inside each house. Transverse roofs have a glazed street dormer.
    """
    if type(units) is not int or not 3 <= units <= 5:
        raise ValueError("units must be an integer from 3 to 5")
    _dimension("bay_width", bay_width, 7)
    _dimension("depth", depth, 9)
    if type(street_banners) is not bool:
        raise ValueError("street_banners must be a boolean")
    overrides = load_palette(palette) if isinstance(palette, str) else palette
    defaults = load_palette("arks_terracotta_city") if style == "medieval" else {}
    m = _harbor_materials(style, defaults | dict(overrides or {}), seed)
    c = VoxelCanvas()
    shop, arcade = depth - 1, depth + 2
    for x in range(units * bay_width + 1):
        for z in range(shop + 1, depth + 10):
            role = "plinth_cap" if z <= arcade or z == depth + 9 else "foundation"
            state = m.pick(role, x, 0, z)
            if z == arcade + 1:
                state = m.pick("masonry_slab", x, 0, z, type="top")
            c.set_block(x, 0, z, state)
    for unit in range(units):
        left, right = unit * bay_width, (unit + 1) * bay_width
        storeys = (3, 2, 2, 3, 2)[unit]
        plaster = "upper_wall"
        if (unit % 2 and "plaster_warm" in m.roles
                and not (overrides and "upper_wall" in overrides and "plaster_warm" not in overrides)):
            plaster = "plaster_warm"
        for level in range(storeys):
            _rowblock_storey(c, m, left, right, shop, level * 5, unit, units, plaster)
        eave = storeys * 5
        c.fill((left, eave, 0), (right, eave, arcade), m.pick("floor", left, eave, arcade))
        tile = ("roof_russet", "roof_orange")[unit % 2]
        if (not all(tile + form in m.roles for form in ("", "_slab", "_stair"))
                or (overrides and any("roof" + form in overrides and tile + form not in overrides
                                      for form in ("", "_slab", "_stair")))):
            tile = "roof"
        _rowblock_roof(c, m, left, right, arcade, eave, unit, units, plaster, tile)
        trade = (unit + seed) % 5
        _rowblock_rooms(c, m, left, right, shop, storeys, trade)
        if street_banners:
            _rowblock_streamers(c, m, right - 1, arcade, trade, style)
    return c


def build_market_square(
    width: int = 31, depth: int = 29, *, centerpiece: str = "well", style: str = "medieval",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Paved market with inward-facing merchants and a well, fountain or market cross.

    Roads meet the middle of each edge at Y=0. A three-wide ring around the
    centerpiece stays clear even at 25 by 25. North and south counters sit at
    Z=5 and depth-6. Wider sites gain extra bays on both sides of the axial street.
    """
    _dimension("width", width, 25)
    _dimension("depth", depth, 25)
    if centerpiece not in ("well", "fountain", "cross"):
        raise ValueError("centerpiece must be 'well', 'fountain' or 'cross'")
    m = _harbor_materials(style, palette, seed)
    canvas = VoxelCanvas()
    cx, cz = width // 2, depth // 2
    _market_paving(canvas, m, width, depth)
    if centerpiece == "well":
        _market_well(canvas, m, cx, cz, style)
    elif centerpiece == "cross":
        _market_cross(canvas, m, cx, cz)
    else:
        canvas.paste(build_plaza_fountain(3, paving_width=1, palette=m.roles, seed=seed), (cx, 0, cz))

    half = (width - 5) // 2
    bays = max(1, (half - 1) // 8)
    west = [1 + (2 * i + 1) * (half - 1) // (2 * bays) for i in range(bays)]
    centers = west + [width - 1 - x for x in reversed(west)]
    upper_air = []
    for row, z0 in enumerate((1, depth - 2)):
        for i, x in enumerate(centers):
            trade = (seed + row * len(centers) + i) % 4
            stall = _market_stall(m, trade, style)
            canvas.paste(stall.mirror_z() if row else stall, (x, 0, z0))
            for dx in (-2, 2):
                for dz in (1, 3):
                    roof = max(y for y in range(4, 7) if (dx, y, dz) in stall.blocks)
                    upper_air.append((x + dx, roof - 1, z0 + (-dz if row else dz)))
    _market_handcart(canvas, m, cz)
    # Stack casks beside a slatted shipping crate outside the east approach.
    crate_x, crate_z = width - 3, cz + 3
    canvas.set_block(crate_x, 1, crate_z, m.pick("floor", crate_x, 1, crate_z))
    for dx, dz, facing in ((0, -1, "north"), (-1, 0, "west"), (1, 0, "east")):
        x, z = crate_x + dx, crate_z + dz
        canvas.set_block(x, 1, z, m.pick("shutter", x, 1, z, facing=facing, open="true"))
    canvas.set_block(crate_x, 2, crate_z, m.pick("shutter", crate_x, 2, crate_z,
                                                facing="north", half="bottom", open="false"))
    for dx, dz, facing in ((3, 5, "west"), (4, 4, "up"), (3, 4, "up")):
        canvas.set_block(width - dx, 1, cz + dz, f"minecraft:barrel[facing={facing}]")
    canvas.set_block(width - 3, 2, cz + 4, "minecraft:barrel[facing=south]")
    if centerpiece == "well":
        upper_air.extend((cx + dx, 5, cz) for dx in (-1, 1))
    _academy_lighting(canvas, upper_air)
    return canvas


def _slope_house_frame(width: int, depth: int, turn: int, u: int, v: int) -> tuple[int, int]:
    """Map a south-facing cellar to its site, retaining the site's X/Z dimensions."""
    if turn == 1:
        return width - 1 - v, u
    if turn == 2:
        return width - 1 - u, depth - 1 - v
    if turn == 3:
        return v, depth - 1 - u
    return u, v


def _slope_house_apron(c, m, w, d, grade, lower, upper, solid):
    """Feather the exposed ground around the cut. Carry both doors out onto grade."""
    cx = w // 2
    surfaces = {}
    paths = {}
    planting = []
    for wall, direction, start in ((-1, -1, upper), (d - 1, 1, lower)):
        last = start
        for step in range(1, 6):
            z = wall + direction * step
            sheltered = step == 1 or (direction < 0 and step == 2)
            surface = last if sheltered else max(last - 1, min(last + 1, grade(cx, z)))
            for x in range(cx - 1, cx + 2):
                paths[x, z] = surface
            last = surface
        # Above a one-in-one grade a straight flight cannot catch the slope. Turn the
        # last landing along the contour, choosing the side that meets the ground first.
        if abs(last - grade(cx, z)) > 1:
            side = min((-1, 1), key=lambda sign: abs(grade(cx + 3 * sign, z) - last))
            for offset in range(2, w + 6):
                x = cx + side * offset
                target = grade(x, z)
                y = max(last - 1, min(last + 1, target))
                paths[x, z] = y
                last = y
                if y == target:
                    break

    # Wavy margins and sparse patches break the rectangular outline of the excavation.
    for x in range(-5, w + 5):
        for z in range(-6, d + 5):
            edge = max(0, -x, x - w + 1) + max(0, -z, z - d + 1)
            if edge <= 0:
                continue
            height = grade(x, z)
            # Sample thickness at the wall so every added ring joins the ring inside it.
            noise = m.weather.noise(min(max(0, x), w - 1), 0, min(max(0, z), d - 1))
            if (x, z) in paths:
                continue
            elif edge > 2 + round(2 * noise):
                continue
            else:
                # Keep external soil below the framing, blending cuts into natural grade.
                height = min(height, upper - 1 + max(0, edge - 1))
            surfaces[x, z] = height
    surfaces.update(paths)

    datum = min(lower, *surfaces.values()) - 1
    for (x, z), y in surfaces.items():
        around = [surfaces.get((x + dx, z + dz), y) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        foot = datum if solid else min(y - 1, *around)
        for j in range(foot, y):
            c.set_block(x, j, z, "minecraft:dirt" if j == y - 1 else m.pick("foundation", x, j, z))
        if (x, z) in paths:
            # Place each stair in the higher cell. Its low half faces the lower
            # neighbor, so both directions cross the grade change in half steps.
            facing = next((f for dx, dz, f in ((0, -1, "south"), (0, 1, "north"),
                                                 (-1, 0, "east"), (1, 0, "west"))
                           if paths.get((x + dx, z + dz), y) < y), None)
            top = (m.pick("masonry_stair", x, y, z, facing=facing, half="bottom")
                   if facing else m.pick("plinth_cap", x, y, z))
        else:
            n = m.weather.noise(x, y, z)
            top = ("minecraft:coarse_dirt" if n < .30 else "minecraft:moss_block" if n > .72
                   else "minecraft:grass_block")
        c.set_block(x, y, z, top)
        if ((x, z) not in paths and (abs(x - cx) > 3 or 0 <= z < d)
                and (17 * x + 23 * z) % 19 == 0 and top == "minecraft:grass_block"):
            planting.append((x, y + 1, z))
    return planting


def _slope_house_podium(c, m, w, d, grade, lower, upper, rear, solid):
    """Keep a full-height dry cellar below the downhill bays, and step the uphill footings."""
    bed = min(lower, *(grade(x, z) for x in (0, w - 1) for z in (0, d - 1))) - 1
    seats = {(x, z): min(upper - 1, lower + 2 * ((grade(x, z) - lower) // 2))
             for x in range(w) for z in range(rear)}
    for x in range(w):
        for z in range(d):
            ground = grade(x, z)
            if z >= rear:
                # Excavation stops against a masonry transverse retaining wall.
                c.set_block(x, lower, z, m.pick("plinth_cap", x, lower, z))
                if x not in (0, w - 1) and z not in (rear, d - 1):
                    if solid:
                        for y in range(bed, lower):
                            c.set_block(x, y, z, m.pick("foundation", x, y, z))
                    continue
                bottom = min(ground, lower) - 1
            else:
                # Hand-cut benches follow native grade in two-course masonry lifts.
                seat = seats[x, z]
                foot = min(seats.get((x + dx, z + dz), seat) for dx, dz in
                           ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
                if solid:
                    foot = min(foot, bed)
                for y in range(foot, seat + 1):
                    c.set_block(x, y, z, m.pick("foundation", x, y, z))
                if x not in (0, w - 1) and z != 0:
                    continue
                bottom = min(ground, seat) - 1
            for y in range(bottom, upper):
                cap = y == upper - 1 or (x in (0, w - 1) and z in (0, d - 1) and (y - lower) % 3 == 0)
                role = "plinth_cap" if cap else "foundation"
                c.set_block(x, y, z, m.pick(role, x, y, z))

    # Lower jambs and battered counterforts emerge from the hill. The toe, shoulder
    # and neck project two, one and zero blocks from the dry cellar wall.
    cx = w // 2
    posts = {0, w - 1, cx - 2, cx + 2, *range(4, w - 4, 7)}
    for x in sorted(posts):
        if abs(x - cx) <= 1:
            continue
        for projection in (1, 2):
            z = d - 1 + projection
            height = upper - 2 if projection == 1 else lower + max(1, (upper - lower) // 3)
            for y in range(min(grade(x, z), height) - 1, height):
                c.set_block(x, y, z, m.pick("foundation", x, y, z))
            c.set_block(x, height, z, m.pick("masonry_stair", x, height, z, facing="north", half="bottom"))
    # Narrow cellar lights sit well above the yard and below the projecting joists.
    for x in range(2, w - 2):
        if x not in posts and abs(x - cx) > 2 and (x - 2) % 4 == 0:
            c.set_block(x, upper - 2, d - 1, _glazing(m.pick("window", x, upper - 2, d),
                        east=True, west=True, north=False, south=False))


def _slope_house_shell(c, m, w, d, upper, seed):
    """Bracket the projecting floor, close both gables and carry their kingposts to the ridge."""
    c.paste(build_jettied_tier(w, d, clearance=4, bracket=m.pick("wood_stair"),
                               palette=m.roles, seed=seed), (0, upper, 0))
    span = w + 2
    rise = max(4, min(12, (span + 1) // 2))
    eave = upper + 6
    run = (span + 1) // 2
    for z in (-1, d):
        outer = z + (-1 if z < 0 else 1)
        for x in range(-1, w + 1):
            distance = min(x + 2, w + 1 - x)
            peak = _roof_course("a_frame", distance / run, rise)
            for h in range(peak):
                kingpost = x == (w - 1) // 2
                collar = h == 1 and peak > 3
                brace = h >= 2 and h == abs(x - (w - 1) // 2) // 2 + 1
                state = (_with_beam_axis(m.pick("timber", x, h, z), "y" if kingpost else "x")
                         if kingpost or collar or brace else m.pick("upper_wall", x, h, z))
                c.set_block(x, eave + h, z, state)
                if kingpost and h in (0, 1):
                    c.set_block(x, eave + h, outer, _with_beam_axis(m.pick("timber", x, h, z), "y"))
    c.paste(build_pitched_roof(span, d + 2, rise, palette=m.roles, seed=seed), (-1, eave, -1))
    # Cut a side-facing dormer into the tiles; stop its cheeks where the main roof rises through them.
    cz = d - 5
    brow = eave + 3
    cap = build_pitched_roof(5, 5, 3, palette=m.roles, seed=seed).rotate_y(3)
    for (dx, dy, dz), state in cap.blocks.items():
        x, z = w - 4 + dx, cz + 2 + dz
        roof_y = eave + _roof_course("a_frame", min(x + 2, w + 1 - x) / run, rise)
        if brow + dy >= roof_y:
            c.set_block(x, brow + dy, z, state)
    for x in range(w - 4, w + 1):
        roof_y = eave + _roof_course("a_frame", min(x + 2, w + 1 - x) / run, rise)
        for z in range(cz - 2, cz + 3):
            edge = abs(z - cz)
            if x != w and edge != 2:
                continue
            cap_y = brow + 3 - edge
            for y in range(roof_y, cap_y):
                if x == w and z == cz and y in (brow, brow + 1):
                    state = _glazing(m.pick("window", x, y, z), east=False, west=False, north=True, south=True)
                elif edge == 2 or y == brow - 1:
                    state = _with_beam_axis(m.pick("timber", x, y, z), "y" if edge == 2 else "z")
                else:
                    state = m.pick("upper_wall", x, y, z)
                c.set_block(x, y, z, state)
    box = build_flower_box(2, flowers=("minecraft:cornflower", "minecraft:oxeye_daisy"), shutter=m.pick("shutter"))
    c.paste(box, (1, upper + 1, d + 1))
    # One continuous hearth/flue on the flank, its cap visible above the lower roof pitch.
    hx, hz = w - 3, max(2, d // 3)
    cap_y = eave + _roof_course("a_frame", min(hx + 2, w + 1 - hx) / run, rise) + 3
    for y in range(upper + 1, cap_y):
        c.set_block(hx, y, hz, m.pick("plinth_cap", hx, y, hz))
    c.set_block(hx, cap_y, hz, m.pick("masonry_slab", hx, cap_y, hz, type="bottom"))
    c.set_block(hx - 1, upper + 1, hz, "minecraft:campfire[facing=west,lit=true]")
    for dz in (-1, 1):
        c.set_block(hx - 1, upper + 1, hz + dz, m.pick("masonry_stair", hx, upper, hz, facing="east"))
    c.set_block(hx - 1, upper + 2, hz, m.pick("masonry_stair", hx, upper, hz, facing="east", half="top"))
    return eave


def _slope_house_doors(c, m, w, d, lower, upper):
    cx = w // 2
    for floor, z, direction in ((upper, -1, -1), (lower, d - 1, 1)):
        facing = "north" if direction == -1 else "south"
        # The rear upper doorway passes through the entire depth of the recessed window reveal.
        for dz in (-1, 0, 1):
            c.fill((cx, floor + 1, z + dz), (cx, floor + 3, z + dz), "minecraft:air")
        for dx in (-1, 1):
            for y in (floor + 1, floor + 2):
                role = "timber" if floor == upper else "plinth_cap"
                c.set_block(cx + dx, y, z, m.pick(role, cx + dx, y, z))
        c.set_block(cx, floor, z, m.pick("plinth_cap", cx, floor, z))
        door = m.pick("door", cx, floor, z, facing=facing, half="lower")
        c.set_block(cx, floor + 1, z, door)
        c.set_block(cx, floor + 2, z, with_properties(door, half="upper"))
        lintel = (_with_beam_axis(m.pick("timber", cx, floor, z), "x") if floor == upper
                  else m.pick("plinth_cap", cx, floor, z))
        c.fill((cx - 1, floor + 3, z), (cx + 1, floor + 3, z), lintel)
    for dx in (-2, 2):
        x = cx + dx
        c.fill((x, upper, -3), (x, upper, -2), m.pick("plinth_cap", x, upper, -3))
        c.fill((x, upper + 1, -3), (x, upper + 3, -3), m.pick("railing", x, upper, -3))
        c.set_block(x, upper + 3, -2, m.pick("wood_stair", x, upper, -2, facing="south", half="top"))
    for x in range(cx - 2, cx + 3):
        c.set_block(x, upper + 4, -2, m.pick("roof", x, upper, -2))
        c.set_block(x, upper + 4, -3, m.pick("roof_stair", x, upper, -3, facing="south", half="bottom"))
    c.set_block(cx + 1, upper + 3, -2, _suspended_light(m.pick("hanging_light")))

def _slope_house_stair(c, m, w, d, lower, upper):
    """A winder with flat corners can make several turns on a steep site."""
    left, right = 2, min(w - 3, 10)
    near, far = d - 4, max(3, d - 8)
    route = ([(x, near) for x in range(left, right)] + [(right, z) for z in range(near, far, -1)]
             + [(x, far) for x in range(right, left, -1)] + [(left, z) for z in range(far, near)])
    corners = {(left, near), (right, near), (left, far), (right, far)}
    directions = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
    y = lower
    step = 0
    while y < upper:
        step += 1
        x, z = route[step % len(route)]
        last_x, last_z = route[(step - 1) % len(route)]
        direction = directions[x - last_x, z - last_z]
        if (x, z) in corners:
            tread = m.pick("floor", x, y, z)
        else:
            y += 1
            tread = m.pick("wood_stair", x, y, z, facing=direction, half="bottom")
        c.set_block(x, y - 1, z, m.pick("floor", x, y - 1, z))
        c.set_block(x, y, z, tread)
        c.fill((x, y + 1, z), (x, y + 3, z), "minecraft:air")


def build_slope_foundation_house(
    width: int = 15, depth: int = 17, *, slope_x: float = 0.0, slope_z: float = -0.4,
    height_field: Callable[[int, int], float] | Mapping[tuple[int, int], float] | None = None,
    style: str = "medieval", palette: PaletteSpec | None = None,
    seed: int = 0, backfill_solid: bool = False,
) -> VoxelCanvas:
    """Build on signed local grade, with a dry downhill cellar and an uphill timber entrance.

    The stone footprint occupies x=0..width-1 and z=0..depth-1. Surface heights
    are round(x*slope_x + z*slope_z), or finite heights supplied by a callable
    (x,z) or mapping keyed by (x,z). A sparse mapping falls back to the plane;
    beyond supplied bounds the apron can extend the edge height. Grade includes
    the surface block. The steepest opposing threshold drop selects the front.
    On level ground the cellar faces south. Threshold supports are at the lower
    grade and max(lower+4, upper grade+1). The upper frame jetties one block.
    """
    _dimension("width", width, 11)
    _dimension("depth", depth, 11)
    if type(backfill_solid) is not bool:
        raise ValueError("backfill_solid must be a boolean")
    for name, val in (("slope_x", slope_x), ("slope_z", slope_z)):
        if type(val) not in (int, float) or not math.isfinite(val):
            raise ValueError(f'{name} must be a finite number')
    if height_field is not None and not callable(height_field) and not isinstance(height_field, Mapping):
        raise ValueError("height_field must be a callable (x,z) or a mapping keyed by (x,z)")
    heights = {}

    def site(x, z):
        if (x, z) not in heights:
            value = slope_x * x + slope_z * z
            if callable(height_field):
                try:
                    value = height_field(x, z)
                except (KeyError, IndexError):
                    if 0 <= x < width and 0 <= z < depth:
                        raise
                    value = height_field(min(max(0, x), width - 1), min(max(0, z), depth - 1))
            elif height_field is not None:
                edge = min(max(0, x), width - 1), min(max(0, z), depth - 1)
                value = height_field.get((x, z), height_field.get(edge, value))
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f'height_field requires a finite number at {(x, z)}')
            heights[x, z] = round(value)
        return heights[x, z]

    falls = []
    for turn in range(4):
        cross, length = (depth, width) if turn % 2 else (width, depth)
        front = _slope_house_frame(width, depth, turn, cross // 2, length - 1)
        back = _slope_house_frame(width, depth, turn, cross // 2, 0)
        falls.append(site(*back) - site(*front))
    turn = max(range(4), key=falls.__getitem__)
    w, d = (depth, width) if turn % 2 else (width, depth)

    def grade(x, z):
        return site(*_slope_house_frame(width, depth, turn, x, z))

    lower = grade(w // 2, d - 1)
    upper = max(lower + 4, grade(w // 2, 0) + 1)
    rear = max(1, min(d // 3, max(3, d - 8) - 1))
    m = _harbor_materials(style, palette, seed)
    c = VoxelCanvas()
    planting = _slope_house_apron(c, m, w, d, grade, lower, upper, backfill_solid)
    _slope_house_podium(c, m, w, d, grade, lower, upper, rear, backfill_solid)
    eave = _slope_house_shell(c, m, w, d, upper, seed)
    _slope_house_doors(c, m, w, d, lower, upper)

    # Cellar stock, a writing desk and a bed occupy separate bays along the walls.
    for x in (1, 2, 3):
        c.set_block(x, lower + 1, rear + 1, "minecraft:barrel[facing=south]")
    c.set_block(1, lower + 2, rear + 1, "minecraft:barrel[facing=up]")
    for x in (1, 2):
        c.set_block(x, upper + 1, 2, m.pick("wood_slab", x, upper, 2, type="top"))
    c.set_block(1, upper + 2, 2, "minecraft:flower_pot")
    c.set_block(2, upper + 1, 3, m.pick("wood_stair", 2, upper, 3, facing="south"))
    for z, part in ((d - 3, "head"), (d - 4, "foot")):
        c.set_block(w - 2, upper + 1, z, f'minecraft:green_bed[facing=south,part={part}]')
    for y, z in ((lower + 1, rear + 1), (upper + 1, 2)):
        c.set_block(w - 2, y, z, m.pick("plinth_cap", w - 2, y, z))
        lamp = m.pick("light", w - 2, y, z)
        if parse_blockstate(lamp)[0] in ("minecraft:lantern", "minecraft:soul_lantern"):
            lamp = with_properties(lamp, hanging="false")
        c.set_block(w - 2, y + 1, z, lamp)
    # Transverse tie beams give the open roof a readable structural rhythm.
    for z in range(2, d - 1, 6):
        beam = _with_beam_axis(m.pick("timber", 0, eave - 1, z), "x")
        c.fill((-1, eave - 1, z), (w, eave - 1, z), beam)
    _slope_house_stair(c, m, w, d, lower, upper)
    for x, y, z in planting:
        if (x, y, z) not in c.blocks and c.get_block(x, y - 1, z) == "minecraft:grass_block":
            c.set_block(x, y, z, "minecraft:fern")
    _academy_lighting(c, ((x, y, z) for y in (lower + 2, upper + 3, eave + 1)
                          for z in range(rear + 1 if y == lower + 2 else 1, d - 1, 4)
                          for x in range(2, w - 1, 4)))
    if not turn:
        return c
    result = VoxelCanvas()
    dx, dz = _slope_house_frame(width, depth, turn, 0, 0)
    result.paste(c.rotate_y(turn), (dx, 0, dz))
    return result


def _retaining_arcade(canvas: VoxelCanvas, m: _Materials, faces: list[int],
                      crowns: list[int], piers: list[int]) -> list[tuple[int, int, int]]:
    """Set ashlar arch rings against recessed spandrels and alternate dry weep mouths."""
    pockets = []
    for bay, (left, right) in enumerate(zip(piers, piers[1:])):
        center = (left + right) // 2
        radius = (right - left - 2) / 2
        spring = max(2, min(crowns[left:right + 1]) - 6)
        rise = min(3, min(crowns[left:right + 1]) - spring - 2)
        heads = {}
        for x in range(left + 1, right):
            u = (x - (left + right) / 2) / radius
            heads[x] = spring + round(rise * math.sqrt(max(0.0, 1 - u * u)))
        for x, head in heads.items():
            face = faces[x]
            for y in range(2, head + 1):
                canvas.set_block(x, y, face, "minecraft:air")
                canvas.set_block(x, y, face - 1, m.pick("foundation", x, y, face - 1))
            # Preserve the joint between two voussoirs at different elevations.
            ring_top = max(heads.get(x - 1, head), heads.get(x + 1, head), head) + 1
            for y in range(head + 1, ring_top + 1):
                role = "accent" if x == center else "plinth_cap"
                canvas.set_block(x, y, face, m.pick(role, x, y, face))
            if x in (left + 1, right - 1):
                for y in range(2, spring + 1):
                    canvas.set_block(x, y, face, m.pick("plinth_cap", x, y, face))
                facing = "east" if x == left + 1 else "west"
                canvas.set_block(x, spring + 1, face + 1, m.pick(
                    "masonry_stair", x, spring + 1, face, facing=facing, half="top", shape="straight"))
            if x == center + 1:
                pockets.append((x, head, face))
        if bay % 2 == 0:
            # A recessed slot goes one course past the cobbled blind-arch backing.
            face = faces[center]
            canvas.set_block(center, 2, face - 1, "minecraft:air")
            canvas.set_block(center, 2, face - 2, "minecraft:cobbled_deepslate")
            canvas.set_block(center, 1, face - 2, m.pick("foundation", center, 1, face - 2))
            canvas.set_block(center, 1, face + 1, m.pick("masonry_slab", center, 1, face,
                                                       type="bottom"))
        else:
            # Creepers cling to the backing inside the shade of a blind arch.
            face = faces[center]
            for y in range(2, heads[center]):
                canvas.set_block(center, y, face, "minecraft:vine[north=true]")

    for x in piers:
        face, crown = faces[x], crowns[x]
        for y in range(crown):
            reach = 3 if y <= 1 else 2 if y < crown // 2 else 1
            for z in range(face + 1, face + reach + 1):
                role = "foundation" if y <= 1 else "plinth_cap"
                canvas.set_block(x, y, z, m.pick(role, x, y, z))
            if y in (2, crown // 2):
                canvas.set_block(x, y, face + reach + 1, m.pick(
                    "masonry_stair", x, y, face, facing="north", half="bottom", shape="straight"))
        canvas.set_block(x, crown - 1, face + 2, m.pick(
            "masonry_stair", x, crown - 1, face, facing="north", half="top", shape="straight"))
    return pockets


def _retaining_post_light(canvas: VoxelCanvas, m: _Materials, x: int, y: int, z: int) -> None:
    lamp = m.pick("light", x, y, z)
    name, _ = parse_blockstate(lamp)
    if name in ("minecraft:lantern", "minecraft:soul_lantern"):
        lamp = with_properties(lamp, hanging="false")
    elif name == "minecraft:end_rod":
        lamp = with_properties(lamp, facing="up")
    canvas.set_block(x, y, z, lamp)


def _retaining_switchback(canvas: VoxelCanvas, m: _Materials, faces: list[int], height: int,
                          front: int, backfill_solid: bool) -> list[tuple[int, int, int]]:
    """Fold two three-wide stone flights around one full-width, level turning platform."""
    half = height // 2
    turn = 6 + height - half
    toe = turn - half
    walks = {}
    guards = {}
    for x in range(toe - 3, turn):
        y = max(0, x - toe + 1)
        for z in range(front + 8, front + 11):
            walks[x, z] = y, "east" if y else ""
        for z in (front + 7, front + 11):
            guards[x, z] = y
    for x in range(3, turn):
        y = min(height, height + 6 - x)
        for z in range(front + 4, front + 7):
            walks[x, z] = y, "west" if x >= 6 else ""
        for z in (front + 3, front + 7):
            guards[x, z] = max(y, guards.get((x, z), 0))
    for x in range(turn, turn + 3):
        for z in range(front + 4, front + 11):
            walks[x, z] = half, ""
        for z in (front + 3, front + 11):
            guards[x, z] = half
    for z in range(front + 3, front + 12):
        guards[turn + 3, z] = half

    # The short north-going bridge occupies the gap between the return flight
    # and the curved bank. Its side openings let the original wall remain visible.
    for x in range(2, 7):
        for z in range(faces[x] + 1, front + 4):
            if 3 <= x <= 5:
                walks[x, z] = height, ""
                guards.pop((x, z), None)
            else:
                guards[x, z] = height
    for z in range(front + 3, front + 8):
        guards[2, z] = height

    pockets = []
    levels = {p: y for p, (y, _) in walks.items()} | guards
    for (x, z), y in levels.items():
        canvas.set_block(x, 0, z, m.pick("foundation", x, 0, z))
        bridge = 2 <= x <= 6 and faces[x] < z < front + 3
        if bridge:
            u = (2 * (z - faces[x]) / (front + 3 - faces[x])) - 1.0
            start = 2 + round((height - 3) * math.sqrt(max(0.0, 1.0 - u * u)))
            if x == 4 and start > 3:
                pockets.append((x, start - 1, z))
        elif backfill_solid:
            start = 1
        else:
            low = min(levels.get(p, -1) for p in (
                (x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)))
            start = max(1, min(y - 1, low + 1))
        for support_y in range(start, y):
            canvas.set_block(x, support_y, z, m.pick("foundation", x, support_y, z))
        direction = walks.get((x, z), (0, ""))[1]
        if direction:
            state = m.pick("masonry_stair", x, y, z, facing=direction, half="bottom", shape="straight")
        else:
            state = m.pick("plinth_cap", x, y, z)
        canvas.set_block(x, y, z, state)

    for (x, z), y in guards.items():
        arms = {side: "low" if p in guards else "none" for side, p in (
            ("west", (x - 1, z)), ("east", (x + 1, z)),
            ("north", (x, z - 1)), ("south", (x, z + 1)))}
        canvas.set_block(x, y + 1, z, m.pick("masonry_wall", x, y + 1, z, up="true", **arms))

    for x, y in ((toe - 3, 0), (turn + 3, half)):
        z = front + 11
        canvas.set_block(x, y + 1, z, m.pick("plinth_cap", x, y + 1, z))
        _retaining_post_light(canvas, m, x, y + 2, z)
    return pockets


def build_retaining_wall_terrace(
    length: int = 35, height: int = 9, *, bend: int = 3, terrace_depth: int = 8,
    backfill_solid: bool = False, style: str = "medieval", palette: PaletteSpec | None = None,
    seed: int = 0,
) -> VoxelCanvas:
    """Retain a south-facing curved bank with a stair, arched bays and a mossy parapet.

    The face at x has z=round(bend*(1-cos(2*pi*x/(length-1)))/2). The rear
    bank edge is terrace_depth-1 blocks north of that face. Two single-block
    shoulders raise the eastern crest. Join the west landing at x=3..5, y=height.
    With B=max(0,bend), the lower flight runs east at z=B+8..B+10, turns on
    three flat rows at x=6+ceil(height/2), then returns west at z=B+4..B+6.
    Approach the lower flight from the west at y=0. The upper landing turns north.
    """
    _dimension("length", length, 19)
    _dimension("height", height, 6)
    _dimension("terrace_depth", terrace_depth, 5)
    span = length - 1
    if type(bend) is not int or abs(bend) > span // 4:
        raise ValueError("bend must be an integer with abs(bend) <= (length-1)//4")
    if 9 + (height + 1) // 2 >= length:
        raise ValueError("length must accommodate both flights and the three-wide landing")
    if type(backfill_solid) is not bool:
        raise ValueError("backfill_solid must be a boolean")
    if style == "medieval":
        masonry = load_palette("castle_fortress")
        overrides = load_palette(palette) if isinstance(palette, str) else palette
        masonry.update(overrides or {})
        palette = masonry
    m = _harbor_materials(style, palette, seed)
    canvas = VoxelCanvas()
    faces = [round(bend * (1 - math.cos(2 * math.pi * x / span)) / 2) for x in range(length)]
    rises = {span * 3 // 5, span * 4 // 5}
    crowns = [height + sum(x >= step for step in rises) for x in range(length)]
    bay_count = max(2, span // 7)
    piers = [round(i * span / bay_count) for i in range(bay_count + 1)]
    rim = {}
    for x, (face, crown) in enumerate(zip(faces, crowns)):
        rear = face - terrace_depth + 1
        adjacent = faces[max(0, x - 1):min(length, x + 2)]
        for y in range(crown + 1):
            front = face + int(y <= 1) + int(y == 0)
            # Close the stepped strip's end walls, underside and the shoulders
            # where an adjoining strip of pavement is one block lower.
            if backfill_solid or x in (0, span) or y in (0, crown) or (x in rises and y == crown - 1):
                strip = range(rear, front + 1)
            else:
                strip = (rear, front - 1, front)
            for z in strip:
                if y == crown:
                    if x in rises and rear < z < face:
                        state = m.pick("masonry_stair", x, y, z, facing="east",
                                       half="bottom", shape="straight")
                    elif z <= face - 4 and not 3 <= x <= 5:
                        state = "minecraft:grass_block" if z < face - 4 else "minecraft:moss_block"
                    else:
                        state = m.pick("plinth_cap", x, y, z)
                else:
                    role = "foundation" if y <= 2 or z == rear else "wall"
                    state = m.pick(role, x, y, z)
                canvas.set_block(x, y, z, state)
        # Return a continuous cap and rail at every one-block change of contour.
        for z in range(face, max(adjacent) + 1):
            canvas.set_block(x, crown, z, m.pick("plinth_cap", x, crown, z))
            if not 3 <= x <= 5:
                rim[x, z] = crown
    pockets = _retaining_arcade(canvas, m, faces, crowns, piers)
    for (x, z), y in rim.items():
        arms = {side: "low" if p in rim else "none" for side, p in (
            ("west", (x - 1, z)), ("east", (x + 1, z)),
            ("north", (x, z - 1)), ("south", (x, z + 1)))}
        if x in piers:
            canvas.set_block(x, y + 1, z, m.pick("plinth_cap", x, y, z))
            if z == faces[x] and piers.index(x) % 2 == 0:
                _retaining_post_light(canvas, m, x, y + 2, z)
            else:
                canvas.set_block(x, y + 2, z, "minecraft:moss_carpet")
        elif (x + seed) % 9 in (4, 5):
            canvas.set_block(x, y + 1, z, format_blockstate("minecraft:mossy_stone_brick_wall",
                                                           {"up": "true", **arms}))
        else:
            canvas.set_block(x, y + 1, z, m.pick("masonry_wall", x, y, z, up="true", **arms))
    pockets.extend(_retaining_switchback(canvas, m, faces, height, max(0, bend), backfill_solid))
    _academy_lighting(canvas, pockets)
    return canvas


def _monument_stonework(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    if style == "elven":
        mat = _harbor_materials("elven", palette, seed)
    elif style in {"castle", "gothic", "medieval"}:
        mat = _carving_materials(style, palette, seed)
    else:
        raise ValueError("style must be 'castle', 'gothic', 'medieval' or 'elven'")
    mat.roles.setdefault("column", mat.roles["trim"])
    return mat


def _monument_arch_rise(dx: float, radius: float, rise: int, pointed: bool) -> int:
    """Sample the intrados of an ellipse or two arcs meeting in a lancet."""
    offset = 0.6 * radius if pointed else 0
    r2 = (radius + offset) ** 2
    relative = max(0.0, (r2 - (abs(dx) + offset) ** 2) / (r2 - offset ** 2))
    return math.ceil(rise * math.sqrt(relative) - 1e-9)


def _triumphal_vault(c: VoxelCanvas, m: _Materials, half: int, face: int,
                     radius: int, deck: int, pointed: bool) -> None:
    spring = round((deck - 3) * 0.53)
    rise = deck - 3 - spring
    for x in range(-half, half + 1):
        ax = abs(x)
        pier = ax > radius
        intrados = spring + _monument_arch_rise(x, radius + 0.5, rise, pointed)
        extrados = spring + _monument_arch_rise(x, radius + 2.5, rise + 2, pointed)
        next_soffit = spring + _monument_arch_rise(max(0, ax - 1), radius + 0.5, rise, pointed)
        for y in range(1 if pier else intrados, deck):
            ring = spring <= y < extrados and ax <= radius + 2
            joint = round(math.atan2(ax / (radius + 0.5),
                                     max(0, y - spring) / rise) * 2 * radius / math.pi)
            for z in range(-face, face + 1):
                if (abs(z) < face and ax not in {radius + 1, half}
                        and (pier or y > next_soffit)):
                    continue
                role = "foundation" if y < 3 else "wall"
                if ring and (abs(z) == face or y == intrados):
                    role = "plinth_cap" if joint % 3 == 1 else "trim"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            if not ring:
                continue
            for sign in (-1, 1):
                z = sign * (face + 1)
                role = "accent" if x == 0 else ("plinth_cap" if joint % 3 == 1 else "trim")
                c.set_block(x, y, z, m.pick(role, x, y, z))
                # Raised keystone and alternating wedge pairs on both archivolts.
                if x == 0 or joint % 3 == 0 and y > intrados:
                    c.set_block(x, y, z + sign, m.pick(role, x, y, z + sign))
                if y == intrados and 1 < ax <= radius:
                    c.set_block(x, y, z, m.pick("masonry_stair", x, y, z, half="top",
                                               facing="west" if x < 0 else "east"))

        # Transverse springing ribs articulate the barrel through its depth.
        if ax <= radius:
            for z in (0, -face + 1, face - 1):
                c.set_block(x, intrados - 1, z, m.pick("trim", x, intrados, z))
                if x:
                    c.set_block(x, intrados - 2, z, m.pick("masonry_stair", x, intrados, z,
                                                          half="top", facing="west" if x < 0 else "east"))


def _triumphal_pier(c: VoxelCanvas, m: _Materials, cx: int, face: int,
                    deck: int, half: int) -> None:
    """Pair a recessed trophy panel with two giant-order attached columns."""
    for sign in (-1, 1):
        front = sign * (face + 1)
        outer = front + sign
        for px in (cx - 2, cx + 2):
            for y in range(1, deck):
                base = y in (1, 2, 3, deck - 4, deck - 3, deck - 2)
                for x in range(max(-half, px - int(base)), min(half, px + int(base)) + 1):
                    role = "accent" if y in (3, deck - 3) and x == px else "plinth_cap"
                    if not base:
                        role = "column"
                    c.set_block(x, y, front, m.pick(role, x, y, front))
                    if x == px or base and y in (1, deck - 2):
                        c.set_block(x, y, outer, m.pick(role, x, y, outer))
                    if base and x == px and y in (1, deck - 2):
                        c.set_block(x, y, outer + sign, m.pick("masonry_slab", x, y, outer,
                                                              type="top" if y == deck - 2 else "bottom"))

        # A projecting blazon tapers to a point within the recess.
        panel = max(5, deck // 2 - 2)
        for dy, width in enumerate((0, 1, 1, 1, 0)):
            for x in range(cx - width, cx + width + 1):
                role = "accent" if x == cx else "roof"
                c.set_block(x, panel + dy, front, m.pick(role, x, panel + dy, front))
        c.set_block(cx, panel + 2, outer, m.pick("accent", cx, panel + 2, outer))
        c.set_block(cx, panel - 1, front, _suspended_light(m.pick("light", cx, panel, front)))
        # A secondary doorway enters the stair chamber in the base of each pier.
        for x in range(cx - 1, cx + 2):
            c.fill((x, 1, sign * face), (x, 3, sign * (face + 3)), "air")
        c.set_block(cx, 4, front, m.pick("accent", cx, 4, front))
        for x in (cx - 1, cx + 1):
            c.set_block(x, 4, front, m.pick("masonry_stair", x, 4, front, half="top",
                                           facing="west" if x < cx else "east"))

    # Turn a fixed upper landing towards the back of the loggia. Explicitly
    # copy its air cuts because paste() overlays occupied blocks only.
    flight = VoxelCanvas()
    flight.fill((-2, deck, -2), (2, deck, 2), m.pick("floor", cx, deck, 0))
    _academy_spiral(flight, m, 0, deck, west_landing=True)
    flight = flight.rotate_y()
    for x in range(-2, 3):
        for z in range(-2, 3):
            c.set_block(cx + x, deck, z, flight.get_block(x, deck, z))
    c.paste(flight, (cx, 0, 0))

    # Two pierced landings light the stair by day. Cut the actual side walls
    # so the landing and newel can be glimpsed through the arched openings.
    side = 1 if cx > 0 else -1
    for x in (side * half, side * (half // 2 + 1)):
        for sill in (4, deck - 7):
            for z in range(-face + 1, face):
                c.set_block(x, sill, z, m.pick("plinth_cap", x, sill, z))
            for z in (-1, 0, 1):
                c.fill((x, sill + 1, z), (x, sill + 3, z), "air")
                if z:
                    c.set_block(x, sill + 3, z, m.pick("masonry_stair", x, sill + 3, z,
                                half="top", facing="north" if z < 0 else "south"))
                else:
                    c.set_block(x, sill + 1, z, m.pick("masonry_wall", x, sill + 1, z))
            c.set_block(x, sill + 4, 0, m.pick("accent", x, sill + 4, 0))


def _triumphal_loggia(c: VoxelCanvas, m: _Materials, half: int, face: int,
                      deck: int, pointed: bool) -> None:
    beam = deck + 6
    bays = max(4, round((2 * half - 2) / 5))
    posts = [round(-half + 1 + i * (2 * half - 2) / bays) for i in range(bays + 1)]
    for x in range(-half, half + 1):
        for z in range(-face, face + 1):
            c.set_block(x, beam + 1, z, m.pick("roof", x, beam + 1, z))
        for sign in (-1, 1):
            z = sign * face
            post = min(abs(x - px) for px in posts)
            if post == 0:
                for y in range(deck + 1, beam + 1):
                    role = "accent" if y in (deck + 1, beam - 2) else "column"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
            else:
                c.set_block(x, deck + 1, z, m.pick("masonry_wall", x, deck + 1, z,
                                                  west="low", east="low", up="false"))
                if post == 1:
                    px = min(posts, key=lambda p: abs(p - x))
                    c.set_block(x, beam - 1, z, m.pick("masonry_stair", x, beam - 1, z,
                                half="top", facing="west" if px < x else "east"))
            c.set_block(x, beam, z, m.pick("plinth_cap", x, beam, z))
            c.set_block(x, beam, z + sign, m.pick("masonry_slab", x, beam, z, type="top"))
            if x in posts:
                c.set_block(x, beam - 1, z + sign, m.pick("masonry_stair", x, beam - 1, z,
                            half="top", facing="north" if sign > 0 else "south"))
    for x in (-half, half):
        for z in range(-face + 1, face):
            c.set_block(x, deck + 1, z, m.pick("masonry_wall", x, deck, z,
                                              north="low", south="low", up="false"))
    for left, right in zip(posts, posts[1:]):
        cx = (left + right) // 2
        c.set_block(cx, beam, 0, _suspended_light(m.pick("light", cx, beam, 0)))

    # A steep central pediment and four small acroteria break the level roofline.
    radius = half // 2
    for x in range(-radius, radius + 1):
        crown = beam + 2 + round(2 * (1 - abs(x) / radius))
        for z in range(-face, face + 1):
            for y in range(beam + 2, crown + 1):
                if abs(z) == face or y == crown:
                    c.set_block(x, y, z, m.pick("upper_wall" if abs(z) == face else "roof", x, y, z))
            if x:
                c.set_block(x, crown + 1, z, m.pick("roof_stair", x, crown + 1, z,
                                                    facing="west" if x > 0 else "east", half="bottom"))
            else:
                c.set_block(x, crown + 1, z, m.pick("roof", x, crown + 1, z))
    for sign in (-1, 1):
        z = sign * (face + 1)
        for dx, dy in ((-1, 0), (0, 0), (1, 0), (0, 1)):
            c.set_block(dx, beam + 2 + dy, z, m.pick("accent", dx, beam + 2 + dy, z))
        for x in (-half + 2, half - 2):
            z = sign * (face - 1)
            c.set_block(x, beam + 2, z, m.pick("plinth_cap", x, beam + 2, z))
            c.set_block(x, beam + 3, z, m.pick("accent", x, beam + 3, z))
            c.set_block(x, beam + 4, z, m.pick("masonry_wall", x, beam + 4, z))
            if pointed:
                c.set_block(x, beam + 5, z, m.pick("finial", x, beam + 5, z))


def build_monumental_triumphal_gate(width: int = 35, depth: int = 15, height: int = 36, *,
                                    style: str = "castle", palette: PaletteSpec | None = None,
                                    seed: int = 0) -> VoxelCanvas:
    """Two-faced ceremonial gate centered on X=Z=0, with a level +Z procession.

    Width and depth are odd overall dimensions; height counts the ground course.
    Paving is at Y=0. Both hollow piers have stairs from grade into the open
    loggia, whose floor is at height-12. Castle and medieval arches are round;
    Gothic and Elven archivolts meet in a pointed crown.
    """
    _dimension("width", width, 27)
    _dimension("depth", depth, 13)
    _dimension("height", height, 26)
    if width % 2 == 0 or depth % 2 == 0:
        raise ValueError("width and depth must be odd to center the gate")
    m = _monument_stonework(style, palette, seed)
    c = VoxelCanvas()
    half, edge, deck = width // 2, depth // 2, height - 12
    face = edge - 3
    radius = half // 2
    for x in range(-half, half + 1):
        for z in range(-edge, edge + 1):
            role = "plinth_cap" if abs(x) in (radius - 1, radius) or abs(z) == edge else "floor"
            # A lozenge inlaid in the processional pavement centers the vault.
            if abs(x) < radius - 1 and abs(x) + abs(z) in (2, min(radius - 2, edge - 1)):
                role = "trim"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))
            if abs(z) <= face + 1:
                c.set_block(x, deck, z, m.pick("plinth_cap", x, deck, z))
            elif abs(z) == face + 2:
                c.set_block(x, deck, z, m.pick("masonry_slab", x, deck, z, type="top"))
    pointed = style in ("gothic", "elven")
    _triumphal_vault(c, m, half, face, radius, deck, pointed)
    _triumphal_loggia(c, m, half, face, deck, pointed)
    center = (radius + 1 + half) // 2
    for cx in (-center, center):
        _triumphal_pier(c, m, cx, face, deck, half)
    c.set_block(0, deck - 6, 0, _suspended_light(m.pick("light", 0, deck - 6, 0)))
    c.set_block(0, deck - 5, 0, m.pick("accent", 0, deck - 5, 0))
    _academy_lighting(c, ((x, y, z) for x in range(-radius + 2, radius, 6)
                         for z in range(-face + 1, face, 6) for y in range(7, deck - 6, 6)))
    return c


def _aqueduct_arcade(c: VoxelCanvas, m: _Materials, length: int, pitch: int,
                     floor: int, deck: int, face: int, upper: bool, pointed: bool) -> None:
    """Run one continuous tier between pier axes; the second has half the pitch."""
    rise = max(2, (deck - floor) // 2 - 1)
    spring = deck - 2 - rise
    radius = pitch / 2 - (0.65 if upper else 1.25)
    for x in range(length + 1):
        dx = x % pitch - pitch / 2
        pier = abs(dx) >= radius
        intrados = spring + _monument_arch_rise(dx, radius, rise, pointed)
        extrados = spring + _monument_arch_rise(dx, radius + 1.6, rise + 2, pointed)
        next_soffit = spring + _monument_arch_rise(max(0, abs(dx) - 1), radius, rise, pointed)
        for y in range(floor if pier else intrados, deck + 1):
            ring = spring <= y < extrados
            for z in range(-face, face + 1):
                if (abs(z) < face and y not in (floor, deck) and not intrados <= y <= next_soffit
                        and not (pier and (x % pitch == 0 or abs(dx) < radius + 1))):
                    continue
                role = "upper_wall" if upper else "wall"
                if y <= floor + 1:
                    role = "foundation" if not upper else "plinth_cap"
                if y == deck or ring and y == intrados:
                    role = "plinth_cap"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            for sign in (-1, 1):
                lip = sign * (face + 1)
                if ring:
                    sector = round(math.atan2(abs(dx) / radius, max(0, y - spring) / rise)
                                   * pitch / math.pi)
                    role = "accent" if abs(dx) <= 0.5 else ("trim" if sector % 3 else "plinth_cap")
                    state = m.pick(role, x, y, lip)
                    if y == intrados and 1 < abs(dx) < radius:
                        state = m.pick("masonry_stair", x, y, lip, half="top",
                                       facing="west" if dx < 0 else "east")
                    c.set_block(x, y, lip, state)
                    if not upper and abs(dx) <= 0.5:
                        c.set_block(x, y, lip + sign, state)
                if y == deck:
                    c.set_block(x, y, lip, m.pick("masonry_slab", x, y, lip, type="top"))

        # Each projecting spur steps down to a wider toe and carries its springer.
        to_axis = pitch / 2 - abs(dx)
        if to_axis <= (1 if upper else 2):
            for y in range(floor, spring + 1):
                foot = y <= floor + (1 if upper else 2)
                capital = y in (spring - 1, spring)
                if to_axis > (1 if upper else 2) - (0 if foot or capital else 1):
                    continue
                if not pier and (foot or capital):
                    c.fill((x, y, -face), (x, y, face), m.pick("plinth_cap", x, y, 0))
                for sign in (-1, 1):
                    lip = sign * (face + 1)
                    role = "plinth_cap" if foot or capital else "column"
                    c.set_block(x, y, lip, m.pick(role, x, y, lip))
                    if not upper and (to_axis == 0 or to_axis == 1 and foot):
                        c.set_block(x, y, lip + sign, m.pick(role, x, y, lip + sign))
                    if capital and to_axis == 0 and y == spring:
                        c.set_block(x, y, lip, m.pick("accent", x, y, lip))


def build_colossal_aqueduct_span(bays: int = 4, bay_width: int = 14, height: int = 32, *,
                                 width: int = 9, style: str = "castle",
                                 palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Two-tier +X arcade with two smaller arches above each large lower arch.

    Length is bays*bay_width+1; piers are grounded at Y=0 on the bay axes.
    Seat piers on dry ground or a surveyed shallow bed. For deep water use one
    clear span with the end bearings on banks. The channel holds three rows of
    source water at height-2. Both ends have a full-height stop. To join runs,
    overlap terminal piers then open the shared stop only inside the lining.
    """
    _dimension("bays", bays, 1)
    _dimension("bay_width", bay_width, 10)
    _dimension("height", height, 24)
    _dimension("width", width, 7)
    if bay_width % 2 or width % 2 == 0:
        raise ValueError("bay_width must be even and width must be odd")
    m = _monument_stonework(style, palette, seed)
    c = VoxelCanvas()
    half = width // 2
    length = bays * bay_width
    channel = height - 2
    deck = round((height - 3) * 0.58)
    pointed = style in ("gothic", "elven")
    _aqueduct_arcade(c, m, length, bay_width, 0, deck, half - 2, False, pointed)
    _aqueduct_arcade(c, m, length, bay_width // 2, deck + 1, channel - 2,
                     max(1, half - 3), True, pointed)

    # The waterproof lining uses full cubes independent of finish overrides.
    lining = "minecraft:dark_prismarine" if style == "elven" else "minecraft:polished_andesite"
    for x in range(length + 1):
        for z in range(-half, half + 1):
            interior = abs(z) < 2 and 0 < x < length
            c.set_block(x, channel - 1, z, lining if abs(z) <= 2 else m.pick("plinth_cap", x, channel, z))
            if abs(z) <= 2:
                c.set_block(x, channel, z, "minecraft:water[level=0]" if interior else lining)
            if abs(z) == 2:
                c.set_block(x, channel + 1, z, m.pick("masonry_slab", x, channel + 1, z, type="bottom"))
            elif abs(z) == half:
                if x % (bay_width // 2) == 0:
                    c.set_block(x, channel, z, m.pick("accent", x, channel, z))
                    c.set_block(x, channel + 1, z, m.pick("masonry_slab", x, channel, z, type="bottom"))
                else:
                    c.set_block(x, channel, z, m.pick("masonry_wall", x, channel, z,
                                                     east="low", west="low", up="false"))
    # Lamps beneath the central keystones make the scale legible from the road.
    for x in range(bay_width // 2, length, bay_width):
        c.set_block(x, deck - 3, 0, _suspended_light(m.pick("light", x, deck - 3, 0)))
    return c


def _arch_bridge_banks(canvas: VoxelCanvas, m: _Materials, span: int, half: int,
                       rise: int, depth: int, seed: int, solid: bool) -> None:
    """Cut two sloping faces from inclined beds. Keep a level lane at both sockets."""
    base = -rise - 6
    toe = min(span // 4, 4 + rise // 3)
    for side in (0, 1):
        rng = random.Random(seed + 101 * side)
        shoulder = half + 3 + side
        ridge = rng.choice((-1, 1))
        heights = {}
        for d in range(-depth, toe + 1):  # d increases toward the gorge
            for z in range(-shoulder - 5, shoulder + 6):
                cross = abs(z) - half
                # A diagonally broken lip, a steep side facet and a shelving
                # return toward the road socket define the three banksides.
                back = max(0.0, -d - depth * 0.35)
                if -d + max(0, cross - 1) * 0.9 > depth:
                    continue
                shelf = min(0.5 + ridge*z/4, 1.3 - abs(z - ridge*3)/2.8)
                front = max(0.0, (d - shelf) * (rise + 4) / max(3, toe - 2))
                flank = max(0.0, abs(z - ridge) - half - 0.6 + 0.23*d)
                rear = back * max(0, cross) * (3.5 / depth)
                relief = max(front, flank * (rise + 4) / 6, rear)
                h = 1 - math.floor(relief + min(front, flank + rear) * 0.38)
                if abs(z) < half and d <= 0:
                    h = 0
                elif cross <= 0:
                    h = min(h, 0)
                if h >= base:
                    heights[d, z] = h

        # Fans at the cliff foot: irregular clusters of touching, grounded
        # boulders, with most of their volume buried in the surface.
        scree = set()
        for _ in range(5 + half // 2):
            cd = rng.randint(max(2, toe - 3), toe)
            cz = rng.randint(-shoulder, shoulder)
            radius = rng.choice((1, 2, 2, 3))
            for d in range(cd - radius, min(toe, cd + radius) + 1):
                for z in range(cz - radius, cz + radius + 1):
                    hump = radius + 1 - max(abs(d - cd), abs(z - cz)) - (
                        abs(d - cd) + abs(z - cz)) // 3
                    if hump < 1:
                        continue
                    h = base + hump
                    if h >= heights.get((d, z), base - 1):
                        heights[d, z] = h
                        scree.add((d, z))

        for (d, z), top in heights.items():
            x = span - 1 - d if side else d
            adjoining = min(heights.get((d + dx, z + dz), base)
                            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if d in (-2, -1) and abs(z) <= half:
                # Preserve the bedrock seat behind the abutment even when the
                # rest of the bank is a shell. Step its tail into the approach.
                adjoining = min(adjoining, -2 if d == -2 else -4)
            for y in range(base if solid else min(top, adjoining), top + 1):
                # Cut dipping bands across the whole face. A vein can be read
                # through successive facets instead of jumping between columns.
                bed = (y + (z * ridge + 2*d + 3*side) // 6) % 7
                state = ("minecraft:tuff" if bed < 2 else
                         "minecraft:andesite" if bed == 4 else "minecraft:stone")
                if y == top:
                    if (d, z) in scree:
                        state = "minecraft:cobblestone" if bed < 4 else "minecraft:andesite"
                    elif d <= 0 and abs(z) < half:
                        # Pavers trail into packed earth in staggered tongues.
                        lip = depth * (1 + (z + side) % 3) // 5
                        state = (m.pick("plinth_cap", x, y, z) if -d <= lip
                                 else "minecraft:coarse_dirt")
                    elif top >= -2 and d < 2:
                        state = "minecraft:grass_block" if bed < 5 else "minecraft:moss_block"
                    elif top >= base + 3 and bed < 2:
                        state = "minecraft:mossy_cobblestone"
                canvas.set_block(x, y, z, state)


def build_pinnacle_lake_bridge(
    span: int = 49, width: int = 7, *, water_depth: int = 8, deck_height: int = 8,
    style: str = "gothic", palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a level +X processional bridge with paired gables above the main arch.

    The floor runs from (0,deck_height,0) to (span-1,deck_height,0). Width
    includes the two rails. Paste with local Y=0 on the lake's top water row.
    Up to depth 12 the cutwaters flare at Y=-water_depth. In deeper water the
    single arch bears on three-block-long dry bank seats at the two ends;
    overlap those seats with the shore. The module contains no lake fill.
    """
    _dimension("span", span, 19)
    _dimension("width", width, 5)
    _dimension("deck_height", deck_height, 5)
    _dimension("water_depth", water_depth, 0)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the bridge aisle")
    m = _monument_stonework(style, palette, seed)
    m.roles.setdefault("needle_tip", {"minecraft:end_rod[facing=up]": 1})
    c = VoxelCanvas()
    half, middle = width // 2, (span - 1) // 2
    shallow = water_depth <= 12

    def lay(x, y, z, role, **props):
        c.set_block(x, y, z, m.pick(role, x, y, z, **props))

    # Give the central navigation bay more room than the flanking arches.
    bays = max(3, 2 * ((span - 3) // 30) + 1) if shallow else 1
    axes = [1]
    for i in range(1, bays + 1):
        axes.append(1 + round((span - 3) * (i + (0.5 if i > bays // 2 else 0)) / (bays + 0.5)))

    # Pointed cutwaters run down to the bed. Every immersed plan column widens
    # or holds its section toward the floor, including at the two pointed noses.
    for axis in axes:
        for y in range(-water_depth if shallow else 0, 2):
            flare = int(shallow and y == -water_depth)
            radius, reach = 1 + flare, half + 1 + flare
            for z in range(-reach, reach + 1):
                breadth = radius - int(abs(z) == reach)
                for x in range(max(0, axis - breadth), min(span - 1, axis + breadth) + 1):
                    lay(x, y, z, "plinth_cap" if flare else "foundation")

    bay = 0
    for x in range(span):
        if bay + 2 < len(axes) and x > axes[bay + 1]:
            bay += 1
        left, right = axes[bay:bay + 2]
        dx = x - (left + right) / 2
        radius = (right - left) / 2 - 1
        soffit = 1 + _monument_arch_rise(dx, radius, deck_height - 3, style in ("gothic", "elven"))
        for z in range(-half, half + 1):
            # A vaulted shell carries the paving. Finish both exposed spandrels.
            for y in range(soffit, deck_height):
                if abs(z) == half or y in (soffit, deck_height - 1) or x in (0, span - 1):
                    lay(x, y, z, "wall" if y == soffit else "plinth_cap")
            lay(x, deck_height, z, "trim" if abs(z) == half - 1 else "floor")
        for sign in (-1, 1):
            edge, face = sign * half, sign * (half + 1)
            # A bright arch moulding, a carved key, and a continuous dripcourse.
            for y in range(soffit, min(soffit + 2, deck_height)):
                lay(x, y, face, "accent" if abs(dx) <= 0.5 else "trim")
            if x in axes:
                for y in range(2, deck_height):
                    lay(x, y, face, "column" if y < deck_height - 2 else "accent")
                for dx_pier in (-1, 1):
                    lay(x + dx_pier, deck_height - 2, face, "masonry_stair",
                        facing="east" if dx_pier < 0 else "west", half="top")
            lay(x, deck_height, face, "masonry_slab", type="top")
            lay(x, deck_height + 1, edge, "masonry_wall", east="low", west="low", up="false")

    # Narrow the buttresses in four stages: stepped shoulders, a square shaft,
    # a stone wall shaft and a fine tip. Taller pairs mark the major bearings.
    intervals = max(2, round((span - 3) / 7))
    stations = [1 + round(i * (span - 3) / intervals) for i in range(intervals + 1)]
    for x in stations:
        if abs(x - middle) <= 5:
            continue
        major = min(abs(x - axis) for axis in axes) <= 1
        height = 7 if major else 5
        for sign in (-1, 1):
            edge, face = sign * half, sign * (half + 1)
            for dx in (-1, 1):
                lay(x + dx, deck_height + 1, face, "masonry_stair",
                    facing="east" if dx < 0 else "west", half="bottom")
                if major:
                    lay(x + dx, deck_height + 2, face, "wall")
                    lay(x + dx, deck_height + 3, face, "masonry_stair",
                        facing="east" if dx < 0 else "west", half="bottom")
            for dy in range(1, height + 1):
                role = "column" if dy <= height - 2 else "masonry_wall"
                if dy in (1, 3):
                    role = "accent"
                lay(x, deck_height + dy, face, role)
            lay(x, deck_height + height + 1, face, "needle_tip")
            lay(x, deck_height + 1, edge, "wall")
            lay(x, deck_height + 2, edge, "masonry_slab", type="bottom")
            # Outrigger beneath the shaft holds a lamp against the lake face.
            bracket = face + sign
            lay(x, deck_height, bracket, "masonry_slab", type="bottom")
            c.set_block(x, deck_height - 1, bracket, _suspended_light(m.pick("light", x, deck_height - 1, bracket)))

    # A gable in each parapet is readable in elevation from either shore.
    # The recessed tympanum, raised roundel and stepped coping occupy three
    # depths; the entire processional aisle stays open behind them.
    for sign in (-1, 1):
        edge, face = sign * half, sign * (half + 1)
        for dx in range(-5, 6):
            x = middle + dx
            roof = 8 - abs(dx)
            for dy in range(1, roof + 1):
                lay(x, deck_height + dy, edge, "wall")
            if dx:
                lay(x, deck_height + roof, face, "masonry_stair",
                    facing="east" if dx < 0 else "west", half="bottom")
            else:
                lay(x, deck_height + roof, face, "accent")
                lay(x, deck_height + roof + 1, face, "masonry_wall")
                lay(x, deck_height + roof + 2, face, "needle_tip")
            lay(x, deck_height + 1, face, "plinth_cap")
            for dy in range(-2, 3):
                r2 = dx * dx + dy * dy
                y = deck_height + 4 + dy
                if 4 <= r2 <= 5:
                    lay(x, y, face, "trim")
                    if abs(dy) == 2:
                        lay(x, y, face + sign, "masonry_slab", type="bottom" if dy > 0 else "top")
                    elif dy:
                        lay(x, y, face + sign, "masonry_stair", facing="east" if dx < 0 else "west",
                            half="bottom" if dy > 0 else "top")
                    else:
                        lay(x, y, face + sign, "accent")
                elif r2 <= 2:
                    if r2 == 0:
                        lay(x, y, face, "accent")
                    else:
                        c.set_block(x, y, edge, "minecraft:ochre_froglight[axis=z]")
                        lay(x, y, face, "window_accent")
    return c


def build_cliffside_arch_bridge(
    span: int = 27, width: int = 7, rise: int = 9, *, bank_depth: int = 8,
    style: str = "medieval", palette: PaletteSpec | None = None, seed: int = 0,
    backfill_solid: bool = False,
) -> VoxelCanvas:
    """Level +X masonry bridge with a through-vault between two rocky banks.

    The deck includes both parapets and covers x=0..span-1 around z=0.
    Its y=0 floor extends bank_depth farther at either end, where a road can
    join the clear aisle. The elliptical intrados rises from y=-rise-3 to -3.
    The watercourse runs along Z. Clear that opening before pasting on a host.
    """
    _dimension("span", span, 15)
    _dimension("width", width, 5)
    _dimension("rise", rise, 4)
    _dimension("bank_depth", bank_depth, 4)
    if width % 2 == 0:
        raise ValueError("width must be odd to centre the bridge aisle")
    m = _harbor_materials(style, palette, seed)
    elven = style == "elven"
    m.roles.setdefault("voussoir", {"minecraft:smooth_quartz" if elven else "minecraft:polished_diorite": 1})
    m.roles.setdefault("keystone", {"minecraft:chiseled_quartz_block" if elven else "minecraft:chiseled_stone_bricks": 1})
    canvas = VoxelCanvas()
    half = width // 2
    _arch_bridge_banks(canvas, m, span, half, rise, bank_depth, seed, backfill_solid)
    spring = -rise - 3
    center = (span - 1) / 2
    radius = center - 2
    thickness = 2

    def curve(offset: float, rx: float, ry: int) -> int:
        return spring + math.ceil(ry * math.sqrt(max(0.0, 1 - (offset/rx)**2)) - 1e-9)

    # Adjacent angular sectors partition the annulus into wedge-shaped stones.
    # A larger radius at the extrados produces a tapered joint, including at
    # the key. The complete lower course carries the barrel between the faces.
    sectors = 2 * max(3, round((radius + rise) / 5)) + 1
    for x in range(span):
        dx = x - center
        pier = abs(dx) >= radius
        bottom = spring - 3 if pier else curve(dx, radius, rise)
        outer_top = curve(dx, radius + thickness, rise + thickness)
        for y in range(bottom, 0):
            ring = spring <= y < outer_top or (pier and y == spring)
            joint = round(math.atan2(dx/radius, max(0, y - spring)/rise) * sectors/math.pi)
            role = "plinth_cap" if joint % 2 else "voussoir"
            if joint == 0 and ring:
                role = "keystone"
            for z in range(-half, half + 1):
                if (ring or backfill_solid or abs(z) == half or y in (bottom, -1)
                        or x in (0, span - 1)):
                    canvas.set_block(x, y, z, m.pick(role if ring else "foundation", x, y, z))
            if ring:
                for z in (-half-1, half+1):
                    state = m.pick(role, x, y, z)
                    if y == bottom and not pier and abs(dx) > 1:
                        toward = -1 if dx < 0 else 1
                        if curve(dx + toward, radius, rise) < bottom:
                            state = m.pick("masonry_stair", x, y, z, half="top",
                                           facing="west" if dx < 0 else "east")
                    canvas.set_block(x, y, z, state)
                    if role == "keystone" and abs(dx) <= 0.5:
                        canvas.set_block(x, y, z + (1 if z > 0 else -1), state)
        for z in range(-half, half + 1):
            canvas.set_block(x, 0, z, m.pick("plinth_cap", x, 0, z))
        for z in (-half-1, half+1):
            canvas.set_block(x, 0, z, m.pick("masonry_slab", x, 0, z, type="top"))

    # Low masonry rails with regularly spaced capped posts and standing lamps.
    bays = max(2, round((span - 1) / 5))
    posts = {round(i * (span - 1) / bays) for i in range(bays + 1)}
    lamp_x = {round(i * (span - 1) / bays) for i in range(0, bays + 1, 2)} | {span-1}

    def standing_lamp(x: int, y: int, z: int) -> None:
        state = m.pick("light", x, y, z)
        block = parse_blockstate(state)[0]
        if block in {"minecraft:lantern", "minecraft:soul_lantern"}:
            state = with_properties(state, hanging="false")
        elif block == "minecraft:end_rod":
            state = with_properties(state, facing="up")
        canvas.set_block(x, y, z, state)

    for z in (-half, half):
        for x in range(span):
            if x in posts:
                canvas.set_block(x, 1, z, m.pick("plinth_cap", x, 1, z))
                if x in lamp_x:
                    canvas.set_block(x, 2, z, m.pick("voussoir", x, 2, z))
                    standing_lamp(x, 3, z)
                else:
                    canvas.set_block(x, 2, z, m.pick("masonry_slab", x, 2, z, type="bottom"))
            else:
                canvas.set_block(x, 1, z, m.pick("masonry_wall", x, 1, z, east="low", west="low",
                                                  north="none", south="none", up="false"))
        direction = 1 if z > 0 else -1
        # Bracketed lamps at the haunches illuminate the exposed vault faces.
        for x in (4, span - 5):
            level = curve(x - center, radius, rise)
            lip = z + direction
            canvas.set_block(x, level, lip, m.pick("plinth_cap", x, level, lip))
            canvas.set_block(x, level + 1, lip, m.pick("keystone", x, level + 1, lip))
            lip += direction
            canvas.set_block(x, level + 1, lip, m.pick("masonry_slab", x, level + 1, lip, type="top"))
            standing_lamp(x, level + 2, lip)

    _academy_lighting(canvas, ((x, y, z) for x in range(4, span - 4, 5)
                               for z in range(-half + 1, half, 5)
                               for y in range(spring, curve(x-center, radius, rise) - 1, 5)))
    return canvas


def _cliff_pad(width, depth, polygon, footprint):
    if polygon is not None and footprint is not None:
        raise ValueError("supply polygon or footprint, not both")
    if polygon is None and footprint is None:
        _dimension("width", width, 1)
        _dimension("depth", depth, 1)
        return {(x, z) for x in range(width) for z in range(depth)}

    points = []
    for point in polygon if polygon is not None else footprint:
        if (not isinstance(point, (list, tuple)) or len(point) != 2
                or any(type(coord) is not int for coord in point)):
            raise ValueError("terrace coordinates must be integer (x,z) pairs")
        points.append(tuple(point))
    if not points:
        raise ValueError("the terrace footprint cannot be empty")
    if polygon is None:
        return set(points)

    # Scan integer cell centers. Include the boundary even on horizontal cuts.
    edges = list(zip(points, points[1:] + points[:1]))
    if not sum(x * w - u * z for (x, z), (u, w) in edges):
        raise ValueError("a simple terrace polygon must enclose area")
    pad = set()
    for z in range(min(v for _, v in points), max(v for _, v in points) + 1):
        crossings = []
        for (x0, z0), (x1, z1) in edges:
            if z0 == z1:
                if z == z0:
                    pad.update((x, z) for x in range(min(x0, x1), max(x0, x1) + 1))
                continue
            if min(z0, z1) <= z < max(z0, z1):
                crossings.append(x0 + (z - z0) * (x1 - x0) / (z1 - z0))
        crossings.sort()
        for lo, hi in zip(crossings[::2], crossings[1::2]):
            pad.update((x, z) for x in range(math.ceil(lo), math.floor(hi) + 1))
    return pad | set(points)


def _cliff_materials(style, palette, seed):
    if style not in ("medieval", "elven"):
        raise ValueError("style must be 'medieval' or 'elven'")
    elven = style == "elven"
    roles = {
        "rock": {"minecraft:stone": 4, "minecraft:andesite": 3},
        "lower_rock": {"minecraft:tuff": 4, "minecraft:deepslate": 2},
        "stratum": {"minecraft:diorite" if elven else "minecraft:andesite": 4,
                    "minecraft:calcite" if elven else "minecraft:light_gray_terracotta": 1},
        "scree": {"minecraft:cobblestone": 3, "minecraft:andesite": 3, "minecraft:tuff": 2},
        "ledge": {"minecraft:moss_block": 4, "minecraft:mossy_cobblestone": 2},
        "cap": {"minecraft:grass_block": 4, "minecraft:moss_block": 1},
        "timber": {"minecraft:pale_oak_log" if elven else "minecraft:oak_log": 1},
        "foliage": {"minecraft:oak_leaves": 2, "minecraft:azalea_leaves": 3},
    }
    overrides = load_palette(palette) if isinstance(palette, str) else palette
    earth = {"minecraft:grass_block", "minecraft:dirt", "minecraft:coarse_dirt",
             "minecraft:rooted_dirt", "minecraft:podzol", "minecraft:gravel"}
    for role, choices in (overrides or {}).items():
        if role not in roles:
            continue
        choices = {s: w for s, w in choices.items() if (
            not elven or parse_blockstate(s)[0] in earth or _harbor_elven_state(role, s))}
        if role == "foliage":
            choices = {s: w for s, w in choices.items() if parse_blockstate(s)[0].endswith("_leaves")}
        if role == "timber":
            choices = {s: w for s, w in choices.items()
                       if parse_blockstate(s)[0].endswith(("_log", "_wood", "_stem", "_hyphae"))}
        if any(w > 0 for w in choices.values()):
            roles[role] = choices
    return _Materials(roles, seed)


def _cliff_layers(pad, height, seed, rng):
    """Sample parallel rock joints, dipping shelves and scree fans at each altitude."""
    from heapq import heappop, heappush

    axes = ((1, 0), (-1, 0), (0, 1), (0, -1))
    rim = {p for p in pad if any((p[0] + dx, p[1] + dz) not in pad for dx, dz in axes)}
    distance = {}
    queue = [(0, x, z) for x, z in sorted(rim)]
    apron = min(9, 2 + height * .34)
    # Fixed-cost chamfer distance grows outward along the actual contour, even
    # around a reentrant corner. A thin mask with far-apart islands stays sparse.
    steps = [(dx, dz, 5) for dx, dz in axes] + [
        (dx, dz, 7) for dx in (-1, 1) for dz in (-1, 1)]
    limit = math.ceil((13 + apron) * 5)
    while queue:
        d, x, z = heappop(queue)
        if d > distance.get((x, z), 0):
            continue
        for dx, dz, cost in steps:
            p, nd = (x + dx, z + dz), d + cost
            if nd <= limit and p not in pad and nd < distance.get(p, limit + 1):
                distance[p] = nd
                heappush(queue, (nd, *p))

    knuckle = min(5, max(2, height // 4))
    layers = [set() for _ in range(height + knuckle + 1)]
    long_wave = WeatheringPalette(seed + 37, 13)
    grain = WeatheringPalette(seed - 17, 5)
    angle = rng.uniform(.45, 1.15)
    cx, cz = math.cos(angle), math.sin(angle)
    shift = rng.uniform(0, 17)
    fields = {}
    for (x, z), fifths in distance.items():
        d = fifths / 5
        broad = long_wave.noise(x, 0, z)
        fine = grain.noise(x, 0, z)
        # Intersect two families of joints. Piecewise linear shoulders give
        # each rib a planar face, while the bedding turns gently across the site.
        strike = (cx * x + cz * z + shift + 4 * broad) / 12
        joint = (-cz * x + cx * z + 3 * fine) / 18
        rib = 2 * abs(strike - round(strike))
        spur = 2 * abs(joint - round(joint))
        shoulder = .9 + 2.7 * broad + 3.2 * rib + 1.3 * spur
        bed_y = height * (.32 + .40 * broad + .16 * (spur - .5))
        tilt = .14 * (cx * x + cz * z) + 2.6 * broad + .6 * fine
        fields[x, z] = (tilt, fine, d)
        for y in range(height + 1):
            h = y / height
            talus = apron * (.65 + .6 * spur + .55 * fine) * max(0, 1 - h / .46) ** 1.5
            # A projection ABOVE a recessed joint leaves genuine open air under a lip.
            lip = max(0, 1 - abs(y - bed_y) / max(1.3, height * .15))
            crest = max(0, (h - .72) / .28) * (2.0 + 1.1 * (1 - rib))
            bedding_lip = lip * (1.6 + 3.3 * rib) * min(1.2, .2 + 1.6 * spur)
            rake = (h - .5) * 2.6 * (fine - .5)
            reach = shoulder + talus + bedding_lip + rake - crest
            if d <= reach:
                layers[y].add((x, z))
        # Broken brows rise outside the reserved building floor.
        tor = knuckle * max(0, 2.9 * (rib - .42)) * (.4 + broad)
        for dy in range(1, knuckle + 1):
            if dy <= tor and d <= shoulder - (2.0 + 1.1 * (1 - rib)) - .8 * dy:
                layers[height + dy].add((x, z))

    # Narrow isolated grid tips can fall across a diagonal crack. Each
    # projecting shelf must have a face-connected bearing at its own level.
    bearings = {(x + dx, z + dz) for x, z in rim for dx, dz in axes} - pad
    for y in range(1, height + 1):
        level = layers[y]
        linked = bearings & level
        stack = list(linked)
        while stack:
            x, z = stack.pop()
            for dx, dz in axes:
                q = (x + dx, z + dz)
                if q in level and q not in linked:
                    linked.add(q)
                    stack.append(q)
        layers[y] = linked
    for y in range(height + 1, len(layers)):
        layers[y].intersection_update(layers[y - 1])

    # Broken angular boulders collect in small groups on the lowest scree apron.
    toe = sorted(layers[0] - layers[1])
    rng.shuffle(toe)
    camps = []
    for x, z in toe:
        if len(camps) >= max(2, len(rim) // 13):
            break
        if any((x - a) ** 2 + (z - b) ** 2 < 33 for a, b in camps):
            continue
        camps.append((x, z))
        for ox, oz, radius in ((0, 0, rng.choice((2, 3))), (rng.choice((-3, 3)), 1, 1)):
            for ry in range(radius):
                for dx in range(-radius, radius + 1):
                    for dz in range(-radius, radius + 1):
                        p = (x + ox + dx, z + oz + dz)
                        if (p not in pad and abs(dx + ry // 2) + 1.3 * abs(dz) + 1.2 * ry
                                <= radius + .55):
                            layers[ry].add(p)
    return rim, layers, fields


def _cliff_plant(canvas, pad, tops, ledges, lips, m, rng):
    """Place trees by their complete crown clearance. Roots touch a soil ledge."""
    sites = sorted(ledges)
    rng.shuffle(sites)
    planted = []
    quota = max(1, min(len(sites) // 26, math.isqrt(len(sites)) // 4))
    for x, y, z in sites:
        if len(planted) >= quota:
            break
        if any((x - a) ** 2 + (z - b) ** 2 < 85 for a, b in planted):
            continue
        rise, reach = rng.randint(4, 6), rng.choice((2, 3))
        timber, leaf = m.pick("timber", x, y, z), _persistent_leaves(m.pick("foliage", x, y, z))
        tree = build_forked_bough(rise, reach, 2, leaf_radius=0, timber=timber)
        # Two joined, asymmetric leaf pads and a lower windward spray.
        for bx, by, bz, radius in ((reach, rise, 2, 3), (reach - 1, rise, -2, 2),
                                    (-1, rise - 2, 0, 2)):
            for dy in (-1, 0, 1):
                for dx in range(-radius, radius + 1):
                    for dz in range(-radius, radius + 1):
                        p = (bx + dx, by + dy, bz + dz)
                        if dx * dx + 1.4 * dz * dz + 3 * dy * dy <= radius * radius and p not in tree.blocks:
                            tree.set_block(*p, leaf)
        tree = tree.rotate_y(rng.randrange(4))
        if any((x + dx, z + dz) in pad or y + 1 + dy <= tops.get((x + dx, z + dz), -1)
               for dx, dy, dz in tree.blocks):
            continue
        canvas.paste(tree, (x, y + 1, z))
        canvas.set_block(x, y, z, "minecraft:rooted_dirt")
        planted.append((x, z))

    shrubs = []
    for x, y, z in sites:
        if len(shrubs) >= max(2, len(sites) // 27):
            break
        if any((x - a) ** 2 + (z - b) ** 2 < 18 for a, b in shrubs + planted):
            continue
        leaf = _persistent_leaves(m.pick("foliage", x, y, z))
        canvas.set_block(x, y + 1, z, leaf)
        if rng.randrange(3):
            canvas.set_block(x, y + 2, z, leaf)
        for dx, dz in rng.sample(((1, 0), (-1, 0), (0, 1), (0, -1)), 2):
            p = (x + dx, z + dz)
            if p not in pad and tops.get(p, -1) <= y:
                canvas.set_block(p[0], y + 1, p[1], leaf)
        shrubs.append((x, z))
    # Glow berries grow from the soffit and light the shaded rock recess.
    lips.sort()
    rng.shuffle(lips)
    for x, y, z in lips[:max(1, len(lips) // 35)]:
        if (x, y - 1, z) not in canvas.blocks:
            canvas.set_block(x, y - 1, z, "minecraft:cave_vines[berries=true]")


def build_organic_cliff_skirt(
    width: int = 27, depth: int = 21, height: int = 12, *,
    polygon: Iterable[tuple[int, int]] | None = None,
    footprint: Iterable[tuple[int, int]] | None = None, backfill_solid: bool = False,
    vegetation: bool = True, style: Literal["medieval", "elven"] = "medieval",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Wrap a terrace in jointed rock with overhanging beds, moss ledges and a talus toe.

    Grade is y=0. Every requested pad cell has a clear floor at y=height.
    Its default rectangle starts at (0,0). Supply a simple ordered XZ polygon,
    inclusive of its edges, or a mask of individual XZ cells in host coordinates.
    The irregular toe and planted crowns project beyond the pad. Clip approach
    corridors before joining a bridge or quay. The default shell retains the base
    and all exposures. Rock, lower_rock, stratum, scree, ledge, cap, timber and
    foliage are independent palette roles (lowercase). Set vegetation=False for
    bare ledges. Both backfill modes have identical outer surfaces.
    """
    _dimension("height", height, 4)
    if type(backfill_solid) is not bool or type(vegetation) is not bool:
        raise ValueError("backfill_solid and vegetation must be booleans")
    pad = _cliff_pad(width, depth, polygon, footprint)
    m = _cliff_materials(style, palette, seed)
    rng = random.Random(seed)
    rim, layers, fields = _cliff_layers(pad, height, seed, rng)
    tops = {p: height for p in pad}
    for y, level in enumerate(layers):
        tops.update(dict.fromkeys(level, y))
    canvas = VoxelCanvas()
    hearts = m.pick("rock")
    ledges, lips = [], []
    axes = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for y, level in enumerate(layers):
        active = level
        if y <= height:
            active = level | (pad if y in (0, height) or backfill_solid else rim)
        below = layers[y - 1] if y > 0 else set()
        above = layers[y + 1] if y + 1 < len(layers) else set()
        for x, z in active:
            p = (x, z)
            if p in pad and 0 < y < height and p not in rim:
                if backfill_solid:
                    canvas.set_block(x, y, z, hearts)
                continue
            sky = y == tops[p]
            if y and not sky:
                # A two-cell return around each change of contour joins diagonal
                # stair steps through their shared elbow without filling the core.
                if all(q in pad and y < height or q in level and q in above and q in below
                       for q in (p, *((x + dx, z + dz) for dx, dz in axes))):
                    if backfill_solid:
                        canvas.set_block(x, y, z, hearts)
                    continue
            tilt, moisture, d = fields.get(p, (0, .5, 0))
            bedding = (y + tilt) % 8
            if sky and p in pad:
                role = "cap"
            elif sky and y <= height and d > 0 and moisture > .57 + .09 * (.24 < y / height < .84):
                role = "ledge"
                ledges.append((x, y, z))
            elif y < 3 and d > 4:
                role = "scree"
            elif bedding < 1.5:
                role = "stratum"
            elif y < height * .35 or 2.0 < bedding < 3.2:
                role = "lower_rock"
            else:
                role = "rock"
            canvas.set_block(x, y, z, m.pick(role, x, y, z))
            if p not in pad and y >= 3 and p not in below and p not in layers[y - 2]:
                lips.append((x, y, z))
    if vegetation:
        _cliff_plant(canvas, pad, tops, ledges, lips, m, rng)
    return canvas


def build_natural_riverbank_quay(
    length: int = 33, bank_depth: int = 8, channel_width: int = 7, *,
    water_y: int = 0, style: str = "medieval", palette: PaletteSpec | None = None,
    seed: int = 0, backfill_solid: bool = False,
) -> VoxelCanvas:
    """Seat a stone quay in a graded riverbank with a piled timber landing.

    The river follows X=0..length-1, on the +Z side of the bank. W=water_y
    is the top water block. The three-wide approach at X=length//2 comes
    from Z=-bank_depth at floor W+3. Three north-facing stair rows descend
    through Z=-2..0 to the landing at Z=1..2, floor W. Z=4..channel_width
    is continuous open water. Overlap the last water row with the host river.
    The sealed bed stops at W-4. Clear terrain above the new bank before paste.
    """
    _dimension("length", length, 23)
    _dimension("bank_depth", bank_depth, 6)
    _dimension("channel_width", channel_width, 5)
    if type(water_y) is not int or type(backfill_solid) is not bool:
        raise ValueError("water_y must be an integer and backfill_solid must be a boolean")
    m = _harbor_materials(style, palette, seed)
    canvas = VoxelCanvas()
    rng = random.Random(seed)
    center = length // 2
    wing = min(9, max(5, length // 4))
    bottom = water_y - 4
    phase = rng.uniform(0, 2 * math.pi)
    levels, paving, rock = {}, set(), set()
    rock_centers = []
    for a, b in ((1, center - wing - 1), (center + wing + 1, length - 2)):
        for x in range(a + 1, b, 9):
            rock_centers.append((x, rng.choice((-2, -1, 0)), rng.choice((1.5, 2.3))))
    for x in range(length):
        offset = abs(x - center)
        # Bars advance into the river at the bends and expose a longer gravel shelf.
        shore = 1.15 * math.sin(x * 0.24 + phase) + 0.65 * math.cos(x * 0.51 - phase)
        wing_drop = max(0, offset - wing + 2)
        for z in range(-bank_depth, channel_width + 1):
            h = max(-3, min(4, math.floor((shore - z) * 0.55 + 0.35)))
            if x not in (0, length - 1) and offset > wing and -5 <= z <= 2:
                for rx, rz, radius in rock_centers:
                    profile = ((x - rx) / radius) ** 2 + ((z - rz) / 1.65) ** 2
                    if profile < 1:
                        h += 2 if profile < 0.45 else 1
                        rock.add((x, z))
                        break
            if (offset <= 1 and z <= 0) or (offset <= wing and -5 <= z <= -wing_drop):
                h = 3 - wing_drop
                if offset <= 1:
                    h = 3 - max(0, z + 2)
                paving.add((x, z))
            elif offset <= 4 and 1 <= z <= 3:
                h = -2  # Dredged berth under and immediately in front of the staging.
            levels[x, z] = water_y + h

    soil = "minecraft:dirt"
    stone = "minecraft:stone"
    moss = "minecraft:moss_block"
    water = "minecraft:water[level=0]"
    for (x, z), y in levels.items():
        is_quay = (x, z) in paving
        noise = m.weather.noise(x, 0, z)
        if is_quay:
            if abs(x - center) <= 1 and -2 <= z <= 0:
                surface = m.pick("masonry_stair", x, y - water_y, z, facing="north",
                                 half="bottom", shape="straight", waterlogged="false")
            else:
                surface = m.pick("plinth_cap", x, y - water_y, z)
        elif (x, z) in rock:
            surface = "minecraft:mossy_cobblestone" if noise > 0.5 else "minecraft:andesite"
        elif y < water_y:
            surface = "minecraft:clay" if noise < 0.37 else "minecraft:gravel"
        elif y == water_y:
            surface = "minecraft:gravel" if noise < 0.34 else "minecraft:mud"
        elif y == water_y + 1:
            surface = "minecraft:coarse_dirt" if noise < 0.48 else moss
        else:
            surface = moss if noise > 0.66 else "minecraft:grass_block"

        neighbors = ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1))
        lowest = min(levels.get(q, bottom) for q in neighbors)
        # Every exposed cap shares a face with the next contour. Gravel rests on
        # solid stone, including above the hollow interior of the bank.
        first = bottom + 1 if backfill_solid else max(bottom + 1, min(lowest, y - 1))
        canvas.set_block(x, bottom, z, stone)
        for yy in range(first, y):
            if is_quay:
                state = m.pick("foundation", x, yy - water_y, z)
            else:
                state = soil if yy > water_y and (x, z) not in rock else stone
            canvas.set_block(x, yy, z, state)
        canvas.set_block(x, y, z, surface)
        if y < water_y:
            canvas.fill((x, y + 1, z), (x, water_y, z), water)

    # The landing ties into the bottom riser. Its front beam spans between two
    # driven fender piles; those logs run all the way down into the dredged bed.
    for x in range(center - 4, center + 5):
        canvas.set_block(x, water_y, 1, m.pick("floor", x, 0, 1))
        canvas.set_block(x, water_y, 2, _with_beam_axis(m.pick("timber", x, 0, 2), "x"))
    for x in (center - 4, center + 4):
        canvas.fill((x, levels[x, 2], 2), (x, water_y + 1, 2),
                    _with_beam_axis(m.pick("timber", x, 1, 2), "y"))
        canvas.set_block(x, water_y + 2, 2, m.pick("wood_slab", x, 2, 2, type="bottom"))

    for x in (center - 3, center + 3):
        cap = levels[x, -1]
        canvas.set_block(x, cap + 1, -1, m.pick("masonry_wall", x, 4, -1, up="true"))
        light = m.pick("hanging_light", x, 5, -1)
        name = parse_blockstate(light)[0]
        if name in ("minecraft:lantern", "minecraft:soul_lantern"):
            light = with_properties(light, hanging="false")
        elif name == "minecraft:end_rod":
            light = with_properties(light, facing="up")
        canvas.set_block(x, cap + 2, -1, light)
    cargo = "minecraft:barrel[facing=up]" if style == "medieval" else "minecraft:composter[level=3]"
    for x, z in ((center - 4, -4), (center - 3, -4), (center + 4, -3)):
        canvas.set_block(x, levels[x, z] + 1, z, cargo)

    # Sugar cane survives a block update only on suitable soil beside water at
    # soil level. Plant small meanders on both wings and ferns farther uphill.
    wet_lips = {}
    for (x, z), y in levels.items():
        if abs(x - center) <= wing or (x, z) in rock:
            continue
        if y == water_y and canvas.get_block(x, y, z + 1) == water:
            wet_lips[x] = z
        elif y > water_y and z < 1 and rng.random() < 0.12:
            canvas.set_block(x, y + 1, z, "minecraft:fern")
    for a, b in ((0, center - wing), (center + wing + 1, length)):
        lips = [x for x in range(a, b) if x in wet_lips]
        for i, x in enumerate(lips):
            if (i + 1) % 7 not in (1, 2, 4):
                continue
            z = wet_lips[x]
            canvas.set_block(x, water_y, z, "minecraft:mud")
            canvas.fill((x, water_y + 1, z), (x, water_y + rng.choice((1, 2, 3)), z),
                        "minecraft:sugar_cane[age=0]")
    return canvas


def _sky_island_bedrock(canvas: VoxelCanvas, radius: int, depth: int, rz: int,
                        seed: int, solid: bool) -> dict[tuple[int, int], int]:
    """Survey each column's underside, then close its exposed faces and turf cap."""
    floor = {}
    phase = random.Random(seed).random() * math.tau
    stone_field = WeatheringPalette(seed, scale=max(3.5, radius / 4))
    keel_x, keel_z = round(-0.14 * radius), round(-0.12 * rz)
    for x in range(-radius, radius + 1):
        for z in range(-rz, rz + 1):
            u, v = x / radius, z / rz
            angle = math.atan2(v, u)
            # A clipped octagon with broken shoulders. Hold the two bridge
            # bearings fixed so an assembly can join them without surveying.
            outline = max(abs(u), abs(v), (abs(u) + abs(v)) / 1.46)
            lip = 0.95 + 0.045 * math.cos(3 * angle + phase) + 0.035 * math.sin(7 * angle - phase)
            if outline > lip and abs(x) > 2:
                continue
            ku = (x - keel_x) / radius
            kv = (z - keel_z) / rz
            ray = math.atan2(kv, ku)
            # Five facets descend at different pitches toward an off-axis keel.
            # Depth falls off sharply at the keel but flattens into the rim.
            distance = math.hypot(ku, kv) * (1 + 0.13 * math.cos(5 * ray + 0.45))
            shoulder = max(0.0, 1 - distance) ** 1.48
            thickness = 1 + round((depth - 1) * shoulder)
            floor[x, z] = -thickness

    for (x, z), bottom in floor.items():
        patch = stone_field.noise(x, 0, z)
        canvas.set_block(x, 0, z, "grass_block[snowy=false]" if patch < 0.59 else "moss_block")
        # A step exposes every intermediate block between adjacent lower
        # surfaces. Close the ceiling as well, including the hollow variant.
        exposed = max(floor.get((x + dx, z + dz), 0)
                      for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        top = -1 if solid else min(-1, max(bottom, exposed))
        for y in range(bottom, top + 1):
            if y == -1:
                state = "rooted_dirt" if patch > 0.43 else "mossy_cobblestone"
            elif -y > depth * (0.54 + 0.15 * patch):
                state = "deepslate" if patch < 0.58 else "cobbled_deepslate"
            elif (y + round(x * 0.16 + patch * 3)) % 8 in (0, 1):
                state = "andesite" if patch < 0.62 else "calcite"
            else:
                state = "tuff" if patch < 0.48 else "stone"
            canvas.set_block(x, y, z, state)

    # Cut the purple vein into the real south face at each level. Retaining
    # its dark reveals avoids making the stone taper look like a straight pole.
    for y in range(-depth + 1, -max(1, round(depth * 0.54))):
        face = max((z for z in range(-rz, rz + 1) if (keel_x, y, z) in canvas.blocks),
                   default=None)
        if face is not None:
            canvas.set_block(keel_x, y, face - 1, "amethyst_block")
            canvas.set_block(keel_x, y, face, "magenta_stained_glass")
    return floor


def _sky_island_roots(canvas: VoxelCanvas, floor: dict, radius: int, rz: int,
                      depth: int, seed: int) -> None:
    rng = random.Random(seed + 73)
    sites = max(10, round(radius * 0.86))
    for i in range(sites):
        angle = (i + rng.uniform(-0.22, 0.22)) * math.tau / sites
        x, z = round(0.84 * radius * math.cos(angle)), round(0.84 * rz * math.sin(angle))
        if (x, z) not in floor:
            continue
        anchor = floor[x, z]
        length = min(depth + anchor - 1, max(2, round(depth * rng.uniform(0.20, 0.44))))
        if length < 2:
            continue
        if i % 3 == 1:
            canvas.set_block(x, anchor, z, "dripstone_block")
            for step in range(1, length + 1):
                shape = ("tip" if step == length else "frustum" if step == length - 1 else
                         "base" if step == 1 else "middle")
                canvas.set_block(x, anchor - step, z,
                                 f"pointed_dripstone[vertical_direction=down,thickness={shape},waterlogged=false]")
        else:
            # Each bent root turns at the same Y before continuing downward.
            # Shared faces keep the fork and its much thinner tip attached.
            dx = (1 if x >= 0 else -1) if abs(math.cos(angle)) >= 0.65 else 0
            dz = 0 if dx else (1 if z >= 0 else -1)
            canvas.set_block(x, anchor, z, "rooted_dirt")
            for step in range(1, length):
                y = anchor - step
                canvas.set_block(x, y, z, "dark_oak_wood[axis=y]")
                if step == length // 2:
                    if length >= 5:
                        canvas.set_block(x - dz, y, z + dx, "dark_oak_wood[axis=y]")
                        canvas.set_block(x - dz, y - 1, z + dx, "hanging_roots[waterlogged=false]")
                    x, z = x + dx, z + dz
                    canvas.set_block(x, y, z, "dark_oak_wood[axis=x]" if dx else "dark_oak_wood[axis=z]")
            canvas.set_block(x, anchor - length, z, "hanging_roots[waterlogged=false]")


def _sky_island_court(canvas: VoxelCanvas, m: _Materials, radius: int, rz: int) -> None:
    """An open eight-sided court, a planted upper ring and a side chapel lamp."""
    r = max(3, min(9, round(radius * 0.32)))
    facet = max(2, round(0.42 * r))
    plan, inside = _tower_section(r, True)
    for x, z in plan:
        canvas.set_block(x, 0, z, m.pick("floor" if (x, z) in inside else "plinth_cap", x, 0, z))
    for z in range(-rz, rz + 1):
        for x in (-1, 0, 1):
            role = "floor" if x else "plinth_cap"
            canvas.set_block(x, 0, z, m.pick(role, x, 0, z))
    posts = [(facet, -r), (r, -facet), (r, facet), (facet, r),
             (-facet, r), (-r, facet), (-r, -facet), (-facet, -r)]
    eave = max(4, min(7, r + 1))
    for index, (x, z) in enumerate(posts):
        for y in range(1, eave + 1):
            role = "column" if 1 < y < eave - 1 else "plinth_cap"
            canvas.set_block(x, y, z, m.pick(role, x, y, z))
        edge = _octagon_edge((x, z), posts[(index + 1) % 8])
        for j, (ex, ez) in enumerate(edge):
            canvas.set_block(ex, eave, ez, m.pick("masonry_slab", ex, eave, ez, type="top"))
            if j == 1 or j == len(edge) - 2:
                canvas.set_block(ex, eave - 1, ez, m.pick("masonry_slab", ex, eave - 1, ez, type="top"))
            if index in (0, 1, 5, 6):
                role = "flowering_foliage" if (j + index) % 4 == 1 else "foliage"
                canvas.set_block(ex, eave + 1, ez, _persistent_leaves(m.pick(role, ex, eave + 1, ez)))
    for x in (-r, r):
        facing = "west" if x < 0 else "east"
        for z in (-1, 1):
            canvas.set_block(x, 1, z, m.pick("masonry_stair", x, 1, z, facing=facing, half="bottom"))
    # Put the tall lantern on the west side, in view from both axial landings.
    canvas.set_block(-r, 1, 0, m.pick("plinth_cap", -r, 1, 0))
    canvas.set_block(-r, 2, 0, "amethyst_block")
    canvas.set_block(-r, 3, 0, m.pick("light", -r, 3, 0))
    canvas.set_block(-r, eave + 1, 0, m.pick("plinth_cap", -r, eave + 1, 0))
    for dy in (2, 3):
        canvas.set_block(-r, eave + dy, 0, "magenta_stained_glass")
    canvas.set_block(-r, eave + 4, 0, m.pick("masonry_slab", -r, eave + 4, 0, type="bottom"))


def build_floating_sky_island(radius: int = 17, depth: int = 18, *, sanctuary: bool = True,
                              floating_decor: bool = False, backfill_solid: bool = False,
                              palette: PaletteSpec = "celestial_sky_garden", seed: int = 0) -> VoxelCanvas:
    """Float a closed rock shell below a level grass cap with an eastern spring.

    The supporting cap is at Y=0; its two three-wide landings are centred at
    (0,0,±round(0.82*radius)). The keel bottoms at -depth. Disable sanctuary
    for a clear building site. Optional separate drifting shards require
    allow_floating_decor=True during validation.
    """
    _dimension("radius", radius, 9)
    _dimension("depth", depth, 6)
    for name, flag in (("sanctuary", sanctuary), ("floating_decor", floating_decor),
                       ("backfill_solid", backfill_solid)):
        if type(flag) is not bool:
            raise ValueError(f"{name} must be a boolean")
    rz = round(0.82 * radius)
    canvas = VoxelCanvas()
    m = _inherited_fittings(palette, seed)
    floor = _sky_island_bedrock(canvas, radius, depth, rz, seed, backfill_solid)
    _sky_island_roots(canvas, floor, radius, rz, depth, seed)
    if sanctuary:
        _sky_island_court(canvas, m, radius, rz)

    # Sink the head pool into the turf. Each reach has a sealed bed and
    # solid side banks until its last cell spills outside the eastern lip.
    cz = max(2, round(0.23 * rz))
    width = min(3, 1 + radius // 12)
    rims = [max(x for x in range(radius + 1) if (x, cz + stripe) in floor)
            for stripe in range(width)]
    rim = max(rims)
    spring = min(rim - 1, max(4, rim - 6, round(radius * 0.75)))
    for stripe in range(-1, width + 1):
        z = cz + stripe
        if stripe in (-1, width):
            for x in range(spring, rim + 1):
                if (x, z) not in floor:
                    canvas.set_block(x, 0, z, "moss_block")
            # The two source pockets widen the upstream end of the flume.
            if all((spring + dx, z + dz) in floor for dx, dz in
                   ((0, 0), (-1, 0), (1, 0), (0, 1), (0, -1))):
                canvas.set_block(spring, -1, z, "clay")
                canvas.set_block(spring, 0, z, "water[level=0]")
            continue
        for x in range(spring, rim + 1):
            canvas.set_block(x, -1, z, "clay" if x == spring else "mossy_cobblestone")
            canvas.set_block(x, 0, z, f"water[level={min(7, x - spring)}]")
        fall = max(3, round(depth * (0.87 - 0.1 * stripe)))
        canvas.fill((rim + 1, -fall, z), (rim + 1, 0, z), "water[level=8]")
    if sanctuary:
        # The source wells out of a pale seam and turns into the channel.
        # A moss shoulder and flowering ledge hide its straight upstream end.
        if (spring - 1, cz - 1) in floor:
            canvas.set_block(spring - 1, -1, cz - 1, "clay")
            canvas.set_block(spring - 1, 0, cz - 1, "water[level=0]")
        for dx, dz, stone in ((-2, -1, "calcite"), (-2, 0, "moss_block"), (-1, -2, "andesite")):
            x, z = spring + dx, cz + dz
            if canvas.get_block(x, 0, z) in ("minecraft:grass_block[snowy=false]", "minecraft:moss_block"):
                canvas.set_block(x, 1, z, stone)
                if stone == "moss_block":
                    canvas.set_block(x, 2, z, "flowering_azalea")
        # Low thickets gather at the margins in groups. Keep the spring,
        # the pale processional floor and the view through the arcade open.
        for i, (u, v) in enumerate(((-0.72, -0.34), (0.60, -0.61), (-0.64, 0.56),
                                    (0.44, 0.72), (-0.83, 0.12))):
            cx, cz = round(radius * u), round(rz * v)
            for dx, dz in ((0, 0), (0, 1), (1, 0), (-1, 0), (1, -1), (2, -1)):
                x, z = cx + dx, cz + dz
                if (x, z) not in floor or abs(x) < 3 or canvas.get_block(x, 0, z) not in (
                        "minecraft:grass_block[snowy=false]", "minecraft:moss_block"):
                    continue
                if (dx, dz) == (2, -1):
                    canvas.set_block(x, 1, z, "allium" if i % 2 else "azure_bluet")
                else:
                    role = "flowering_foliage" if (i + dz) % 3 == 0 else "foliage"
                    canvas.set_block(x, 1, z, _persistent_leaves(m.pick(role, x, 1, z)))
                    if dx == dz == 0 and i in (0, 2):
                        canvas.set_block(x, 2, z, _persistent_leaves(m.pick("flowering_foliage", x, 2, z)))
    if floating_decor:
        # Stay above the keel datum and beyond the full skirt: all three
        # clusters remain independently visible to the face-connectivity test.
        shards = ((-radius - 5, -1, rz // 3), (radius + 5, -2, -rz // 3),
                  (-radius // 3, -1, -rz - 5))
        for index, (x, y, z) in enumerate(shards):
            canvas.set_block(x, y, z, "moss_block" if index != 1 else "amethyst_block")
            for dx, dz in ((-1, 0), (0, 1), (1, 0)):
                canvas.set_block(x + dx, y, z + dz, "tuff")
            if index == 0:
                canvas.set_block(x, y, z - 1, "grass_block[snowy=false]")
                canvas.set_block(x + 1, y, z - 1, "moss_block")
                canvas.set_block(x, y + 1, z, "flowering_azalea")
            elif index == 2:
                canvas.set_block(x + 1, y - 1, z, "amethyst_block")
                canvas.set_block(x + 1, y - 1, z - 1, "small_amethyst_bud[facing=north,waterlogged=false]")
            canvas.set_block(x, y - 1, z, "cobbled_deepslate")
            canvas.set_block(x, y - 2, z, "small_amethyst_bud[facing=down,waterlogged=false]")
    return canvas


def _citadel_spire(c: VoxelCanvas, m: _Materials, radius: int, eave: int, rise: int) -> None:
    """Shape the slate skirt, pinched neck and little lantern knop as connected courses."""
    def skirt(dy: int) -> int:
        t = dy / rise
        # The splayed eave draws in quickly. Halfway up, a short bulb breaks
        # the rake before the upper needle and its two single-width finials.
        if t < 0.55:
            return max(1, round(radius * (1 - t / 0.73) ** 1.25))
        if t < 0.64:
            return 2
        return 1 if t < 0.81 else 0

    above = set()
    for dy in range(rise, -1, -1):
        r = skirt(dy)
        plan, inside = _tower_section(r, True)
        y = eave + dy
        for x, z in plan - (inside & above):
            cardinal = min(abs(x), abs(z)) == 0
            if dy == 0 or (r > 2 and (x, z) not in inside and skirt(dy + 1) < r):
                state = m.pick("roof_stair", x, y, z, facing=_toward_tower_axis(x, z),
                               half="bottom", shape="straight")
            elif cardinal and r >= 2:
                state = m.pick("spire_dark", x, y, z)
            else:
                state = m.pick("roof", x, y, z)
            if r == 2 and dy / rise > 0.50 and cardinal and (x, z) not in inside:
                state = m.pick("gilt", x, y, z)
            c.set_block(x, y, z, state)
        above = inside
    c.set_block(0, eave + rise + 1, 0, m.pick("finial", 0, eave + rise + 1, 0))
    c.set_block(0, eave + rise + 2, 0, "minecraft:end_rod[facing=up]")


def _citadel_drum(m: _Materials, radius: int, deck: int, *, principal: bool) -> VoxelCanvas:
    """Occupied stair drum, annular floors, open lookout and two corbelled oriels."""
    c = VoxelCanvas()
    disk, inside = _tower_section(radius, True)
    collar, _ = _tower_section(radius + 1, True)
    for x, z in disk:
        c.set_block(x, 0, z, m.pick("floor", x, 0, z))
    for y in range(1, deck):
        for x, z in disk - inside:
            across = min(abs(x), abs(z))
            flat = max(abs(x), abs(z)) == radius
            phase = (y - 3) % 8
            if flat and across <= 1 and y >= 3 and phase < 4 - across:
                across_x = abs(z) == radius
                role = "window_accent" if phase == 3 else "window"
                state = _glazing(m.pick(role, x, y, z), east=across_x, west=across_x,
                                 north=not across_x, south=not across_x)
            else:
                role = "plinth_cap" if y in (1, 2, deck - 1) or y % 8 == 0 else "wall"
                state = m.pick(role, x, y, z)
            c.set_block(x, y, z, state)
        if y % 8 == 0:
            for x, z in inside:
                if max(abs(x), abs(z)) > 2:
                    c.set_block(x, y, z, m.pick("floor", x, y, z))
    for quarter in range(4):
        face = VoxelCanvas()
        # Slim vertical shafts meet corbels, with a collar round their bases.
        for u in (-2, 2):
            for y in range(2, deck):
                role = "trim" if y in (2, deck - 1) or y % 8 == 0 else "masonry_wall"
                face.set_block(u, y, radius + 1, m.pick(role, u, y, radius + 1))
        c.paste(face.rotate_y(quarter))
    for x, z in collar:
        c.set_block(x, deck, z, m.pick("plinth_cap" if (x, z) not in inside else "floor", x, deck, z))
        if (x, z) not in disk and (abs(x) + abs(z)) % 2 == 0:
            c.set_block(x, deck - 1, z, m.pick("masonry_stair", x, deck - 1, z,
                        facing=_toward_tower_axis(x, z), half="top", shape="straight"))

    belfry = 7 if principal else 6
    for x, z in disk - inside:
        across = min(abs(x), abs(z))
        flat = max(abs(x), abs(z)) == radius
        for y in range(1, belfry):
            if flat and across <= 1 and y < belfry - 1 - across:
                continue
            role = "trim" if y == belfry - 1 or y == 1 else "upper_wall"
            c.set_block(x, deck + y, z, m.pick(role, x, deck + y, z))
    for x, z in collar:
        c.set_block(x, deck + belfry, z, m.pick("trim", x, deck + belfry, z))
    c.set_block(0, deck + belfry - 1, 0, "minecraft:bell[attachment=ceiling,facing=south]")
    # The square well stays open through intermediate landings. Only the last
    # flight needs its own hatch cut through the full lookout floor.
    _academy_spiral(c, m, 0, deck)
    for y in range(5, deck - 1, 8):
        x = -radius + 1
        c.set_block(x, y + 1, 0, m.pick("masonry_slab", x, y + 1, 0, type="top"))
        c.set_block(x, y, 0, _suspended_light(m.pick("light", x, y, 0)))
    if principal:
        for sx, sz in ((-1, 1), (1, -1)):
            _needle_turretlet(c, m, radius, deck - (2 if sz == 1 else 0), sx, sz)
    _citadel_spire(c, m, radius + 2, deck + belfry + 1, 3 * radius + (4 if principal else 2))
    return c


def _citadel_dormer(m: _Materials) -> VoxelCanvas:
    """A small roof light with closed cheeks returning into the main slope."""
    c = VoxelCanvas()
    for x in range(-2, 3):
        head = 5 - abs(x)
        for z in range(-4, 1):
            if z == 0 or abs(x) == 2:
                for y in range(head):
                    role = "upper_wall" if abs(x) == 2 or z else "spire_dark"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
            if z == 0 and abs(x) <= 1:
                for y in range(1, head - 1):
                    c.set_block(x, y, z, _glazing(m.pick("window", x, y, z),
                                east=True, west=True, north=False, south=False))
            role = "masonry_stair" if z == 0 else "roof_stair"
            state = (m.pick("trim", x, head, z) if x == 0
                     else m.pick(role, x, head, z, facing="east" if x < 0 else "west", half="bottom"))
            c.set_block(x, head, z, state)
            c.set_block(x, head - 1, z, m.pick("spire_dark", x, head - 1, z))
    return c


def _citadel_hall(c: VoxelCanvas, m: _Materials, mid: int, half: int, front: int, seed: int) -> None:
    left, right, back = mid - half, mid + half, 14
    width = 2 * half + 1
    for x in range(left, right + 1):
        for z in range(back, front + 1):
            edge = x in (left, right) or z in (back, front)
            for y in (0, 8):
                role = "plinth_cap" if edge else "floor"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            if edge:
                for y in range(1, 18):
                    role = "plinth_cap" if y in (1, 7, 8, 16) else ("upper_wall" if y > 8 else "wall")
                    c.set_block(x, y, z, m.pick(role, x, y, z))
    rise = half + 1
    roof = build_pitched_roof(width, front - back + 1, rise, style="steep_gothic",
                              palette=m.roles, seed=seed)
    c.paste(roof, (left, 17, back))
    for x in range(left + 1, right):
        course = _roof_course("steep_gothic", (half + 1 - abs(x - mid)) / (half + 1), rise)
        for y in range(18, 18 + course):
            c.set_block(x, y, back, m.pick("upper_wall", x, y, back))
    gable = build_gothic_tracery_gable(width, 14 + rise, palette=m.roles, seed=seed)
    c.paste(gable, (left, 8, front))
    # Hollow the backing in the portal throat before adding the recessed
    # archivolts. The approach paving runs through all four facade planes.
    c.fill((mid - 2, 1, front), (mid + 2, 6, front), "air")
    c.paste(build_carved_archway(11, 8, 4, palette=m.roles, seed=seed), (mid - 5, 1, front))
    for x in range(mid - 6, mid + 7):
        for z in range(front + 1, front + 7):
            c.set_block(x, 0, z, m.pick("plinth_cap" if abs(x-mid) == 6 else "floor", x, 0, z))
    window = build_ornate_window(width=5, height=8, palette=m.roles, seed=seed)
    for z in range(back + 5, front - 1, 7):
        c.paste(window.rotate_y(1), (left, 9, z - 2))
        c.paste(window.rotate_y(3), (right, 9, z + 2))
        if z > back + 5:
            dormer = _citadel_dormer(m)
            c.paste(dormer.rotate_y(1), (left + 2, 19, z))
            c.paste(dormer.rotate_y(3), (right - 2, 19, z))
        # Tied trusses carry a candle wheel clear of the central runner.
        for side in (-1, 1):
            rib = [(mid + side * (half - inset), 15 + min(inset, half - 2), z)
                   for inset in range(half + 1)]
            _hall_rib(c, rib, m.pick("timber", mid, 18, z, axis="x"))
        y = 15 + half - 2
        c.paste(build_chandelier("gothic_grand", drop=4, radius=2, palette=m.roles, seed=seed),
                (mid, y - 1, z))
    for x in (mid - half + 2, mid + half - 6):
        c.paste(build_ornate_window(width=5, height=6, palette=m.roles, seed=seed),
                (x, 1, front))
    # Lower guard/refectory benches, upper council dais and archive niches.
    for z in range(back + 7, front - 2, 6):
        for dx in (-4, 4):
            x = mid + dx
            c.fill((x, 1, z), (x, 1, z + 2), "minecraft:dark_oak_slab[type=top]")
            for zz in (z, z + 2):
                c.set_block(x + (1 if dx > 0 else -1), 1, zz,
                            "minecraft:spruce_stairs[facing=" + ("east" if dx < 0 else "west") + "]")
            c.set_block(x, 2, z + 1, "minecraft:candle[candles=3,lit=true]")
            c.set_block(x, 7, z, _suspended_light(m.pick("light", x, 7, z)))
    for x in range(mid - 2, mid + 3):
        for z in range(back + 1, back + 5):
            c.set_block(x, 9, z, m.pick("trim", x, 9, z))
        c.set_block(x, 9, back + 5, m.pick("masonry_stair", x, 9, back + 5, facing="north"))
    c.set_block(mid, 10, back + 2, "minecraft:dark_oak_stairs[facing=north]")
    c.fill((mid - 1, 10, back + 1), (mid + 1, 12, back + 1), "minecraft:dark_oak_planks")
    c.set_block(mid, 12, back + 1, m.pick("gilt", mid, 12, back + 1))
    # A glass triplet frames the throne. Each light has its own point;
    # colonnettes advance one block into the hall and carry the canopy.
    for dx in range(-4, 5):
        x = mid + dx
        head = 23 - abs(dx)
        c.set_block(x, 13, back + 1, m.pick("masonry_slab", x, 13, back + 1, type="top"))
        if abs(dx) == 4:
            c.fill((x, 10, back + 1), (x, head, back + 1), m.pick("trim", x, head, back + 1))
            c.set_block(x, 16, back + 2, m.pick("masonry_slab", x, 16, back + 2, type="top"))
            c.fill((x, 13, back + 2), (x, 15, back + 2), "minecraft:red_wool")
            continue
        for y in range(14, head + 1):
            if y == head or (abs(dx) == 1 and y <= head - 2):
                state = m.pick("upper_wall", x, y, back)
                c.set_block(x, y, back + 1, m.pick("masonry_wall", x, y, back + 1))
            elif y == head - 1 or (dx == 0 and y == 16):
                state = "minecraft:yellow_stained_glass"
            else:
                state = "minecraft:blue_stained_glass" if dx % 2 else "minecraft:cyan_stained_glass"
            c.set_block(x, y, back, state)
    for dx in (-2, 2):
        x = mid + dx
        c.fill((x, 10, back + 2), (x, 13, back + 2), m.pick("masonry_wall", x, 12, back + 2))
        c.set_block(x, 14, back + 2, m.pick("gilt", x, 14, back + 2))
    for dx in range(-2, 3):
        x = mid + dx
        y = 16 - abs(dx)
        c.set_block(x, y, back + 2, m.pick("masonry_stair", x, y, back + 2,
                    facing="east" if dx < 0 else "west", half="bottom"))
        c.set_block(x, y - 1, back + 2, m.pick("spire_dark", x, y - 1, back + 2))
    for z in range(back + 6, front):
        c.set_block(mid, 8, z, "minecraft:red_terracotta")
    for z in range(back + 7, front - 3, 6):
        c.fill((right - 1, 9, z), (right - 1, 11, z + 1), "minecraft:bookshelf")
        c.set_block(right - 2, 9, z, "minecraft:lectern[facing=west]")
        for dx in (-3, 3):
            x = mid + dx
            c.fill((x, 9, z), (x, 9, z + 2), "minecraft:dark_oak_stairs[facing="
                   + ("west" if dx < 0 else "east") + "]")
            c.set_block(x, 10, z, "minecraft:dark_oak_slab[type=bottom]")
    # Broad flight along the west aisle, with a real opening for the head of
    # each ascending player, including the riser immediately before the hatch.
    for rise in range(1, 9):
        z = front - 2 - rise
        for x in (left + 5, left + 6):
            c.fill((x, rise + 1, z), (x, rise + 3, z), "air")
            c.set_block(x, rise - 1, z, m.pick("timber", x, rise - 1, z, axis="x"))
            c.set_block(x, rise, z, m.pick("masonry_stair", x, rise, z, facing="north"))


def _citadel_loggia(c: VoxelCanvas, m: _Materials, left: int, right: int,
                    north: int, south: int, seed: int) -> None:
    """Transverse gallery with a walled end gable above a two-storey open arcade."""
    middle = (north + south) // 2
    half = (south - north) // 2
    south = middle + half
    north = middle - half
    for x in range(left, right + 1):
        for z in range(north, south + 1):
            for y in (0, 8):
                c.set_block(x, y, z, m.pick("floor", x, y, z))
            if x == right or z in (north, south):
                for y in range(1, 16):
                    c.set_block(x, y, z, m.pick("plinth_cap" if y in (1, 7, 8, 15) else "wall", x, y, z))
    # Open two light wells in the east-facing wall. Each has its own jambs,
    # a pointed intrados and a slightly projecting dressed sill.
    for center in (middle - max(2, half // 2), middle + max(2, half // 2)):
        for base in (0, 8):
            for dz in range(-2, 3):
                z = center + dz
                head = base + 6 - abs(dz)
                c.fill((right, base + 2, z), (right, head - 1, z), "air")
                c.set_block(right, head, z, m.pick("trim", right, head, z))
                c.set_block(right + 1, base + 1, z, m.pick("masonry_slab", right, base, z, type="top"))
    for y in (0, 8):
        for z in (middle, north + 2):
            c.fill((left - 2, y + 1, z - 1), (left + 2, y + 3, z + 1), "air")
    light = build_ornate_window(width=5, height=7, palette=m.roles, seed=seed)
    for base in (1, 9):
        c.paste(light, ((left + right) // 2 - 2, base, south))
    rise = min(9, half + 1)
    roof = build_pitched_roof(half * 2 + 1, right - left + 1, rise,
                              style="steep_gothic", palette=m.roles, seed=seed)
    c.paste(roof.rotate_y(3), (left, 16, south))
    for z in range(north, south + 1):
        top = 16 + _roof_course("steep_gothic", (half + 1 - abs(z-middle)) / (half + 1), rise)
        for y in range(16, top + 1):
            c.set_block(right, y, z, m.pick("spire_dark" if abs(z-middle) < half - 1 else "trim", right, y, z))
        c.set_block(right + 1, top, z, m.pick("masonry_stair", right + 1, top, z,
                    facing="south" if z < middle else "north", half="bottom"))
    for dz in range(-3, 4):
        for dy in range(-3, 4):
            length = abs(dy) + abs(dz)
            if length > 3:
                continue
            role = "upper_wall" if length == 3 else ("gilt" if length == 0 else "window_accent")
            x = right + (1 if length in (0, 3) else 0)
            state = m.pick(role, x, 18 + dy, middle + dz)
            c.set_block(x, 18 + dy, middle + dz, _glazing(state, north=True, south=True, east=False, west=False))


def _citadel_corner_oriel(c: VoxelCanvas, m: _Materials, wall: int, cz: int) -> None:
    """Corbel the east corner out from the upper council floor, keeping the street below clear."""
    cx, floor = wall + 2, 8
    for d in range(4):
        end = wall + d + 1
        y = floor - 4 + d
        for z in range(cz - 1, cz + 2):
            c.fill((wall, y, z), (end - 1, y, z), m.pick("trim", end, y, z))
            c.set_block(end, y, z, m.pick("masonry_stair", end, y, z, facing="west", half="top"))
    disk, inside = _tower_section(2, True)
    for x, z in disk:
        px, pz = cx + x, cz + z
        c.set_block(px, floor, pz, m.pick("plinth_cap", px, floor, pz))
        if (x, z) in inside:
            continue
        for y in range(floor + 1, 19):
            if y in range(11, 16) and ((x == 2 and z == 0) or (x == 0 and abs(z) == 2)):
                state = _glazing(m.pick("window", px, y, pz), east=x == 0, west=x == 0,
                                 north=z == 0, south=z == 0)
            else:
                role = "trim" if y in (10, 17, 18) else "upper_wall"
                state = m.pick(role, px, y, pz)
            c.set_block(px, y, pz, state)
    c.fill((wall - 1, floor + 1, cz), (cx, floor + 3, cz), "air")
    _needle_roof(c, m, cx, cz, 19, 3, 11, pale=False)


def build_fantasy_citadel_castle(
    width: int = 43, depth: int = 49, tower_height: int = 36, *,
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """South-entry palace with three walkable drums and a two-storey eastern loggia.

    Enter at (width//2-2,1,depth-1). Hall floors are Y=0 and 8. In the
    default castle the west stair rises north from (13,1,39) to (13,8,32).
    The main lookout floor is at (13,36,14) and the needle tops out at Y=68.
    Width and depth reserve the site. The attached roofs have their own setbacks.
    """
    _dimension("width", width, 41)
    _dimension("depth", depth, 41)
    _dimension("tower_height", tower_height, 28)
    roles = load_palette("celestial_sky_garden")
    if palette is not None:
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    roles.setdefault("spire_dark", roles["eave"])
    roles.setdefault("spire_light", roles["upper_wall"])
    roles.setdefault("gable_recess", {"minecraft:polished_blackstone": 1})
    roles.setdefault("gable_drip", {"minecraft:polished_blackstone_bricks": 1})
    roles.setdefault("gable_rib", roles["upper_wall"])
    roles.setdefault("gable_coping", roles["upper_wall"])
    m = _Materials(roles, seed)
    c = VoxelCanvas()
    mid, half, front = width // 2 - 2, max(11, (width - 20) // 2), depth - 7
    left, right = mid - half, mid + half
    _citadel_hall(c, m, mid, half, front, seed)
    _citadel_loggia(c, m, right, width - 4, 17, depth - 13, seed)
    _citadel_corner_oriel(c, m, right, front - 1)
    towers = ((left + 5, 10, 6, tower_height, "south"),
              (width - 8, 14, 5, tower_height - 7, "south"),
              (max(6, left - 2), depth - 13, 4, tower_height - 12, "east"))
    for i, (cx, cz, radius, deck, gate) in enumerate(towers):
        tower = _citadel_drum(m, radius, deck, principal=i == 0)
        # Remove intersecting hall walls, roof and floors from the stairwell.
        # The complete new drum then provides the new floor and roof bearings.
        disk, _ = _tower_section(radius, True)
        for x, z in disk:
            c.fill((cx + x, 1, cz + z), (cx + x, deck + 8, cz + z), "air")
        c.paste(tower, (cx, 0, cz))
        for y in (0, 8):
            if gate == "east":
                c.fill((cx + radius - 1, y + 1, cz - 1), (cx + radius + 2, y + 3, cz + 1), "air")
            else:
                c.fill((cx - 1, y + 1, cz + radius - 1), (cx + 1, y + 3, cz + radius + 2), "air")
    candidates = ((x, y, z) for y in (4, 12) for x in range(left + 2, width - 4, 5)
                  for z in range(17, front, 5))
    _academy_lighting(c, candidates)
    return c


def _garden_arcade(c: VoxelCanvas, m: _Materials, a: int, b: int, fixed: int,
                   floor: int, deck: int, *, along_x: bool, face: int) -> None:
    """An open gallery with spaced pilasters, springers and rounded arch rings."""
    def put(u, y, d, state):
        x, z = (u, fixed + d) if along_x else (fixed + d, u)
        c.set_block(x, y, z, state)

    bays = max(1, (b - a + 4) // 8)
    piers = [a + round((b - a) * i / bays) for i in range(bays + 1)]
    for p in piers:
        for y in range(floor + 1, deck):
            state = m.pick("column", p, y, fixed)
            if y in (floor + 1, deck - 3):
                state = "minecraft:chiseled_sandstone"
            for d in (0, -face):
                put(p, y, d, state)
        for shoulder in (p - 1, p + 1):
            if a <= shoulder <= b:
                put(shoulder, deck - 3, 0, m.pick("masonry_slab", p, deck, fixed, type="top"))
    for left, right in zip(piers, piers[1:]):
        radius = (right - left) / 2
        spring = floor + max(2, deck - floor - 5)
        for u in range(left + 1, right):
            distance = abs(u - (right + left) / 2) / radius
            opening = spring + round((deck - 2 - spring) * math.sqrt(1 - distance ** 2))
            for y in range(opening + 1, deck):
                put(u, y, 0, m.pick("plinth_cap", u, y, fixed))
                put(u, y, -face, m.pick("wall", u, y, fixed))
            if u in (left + 1, right - 1):
                put(u, opening, 0, m.pick("masonry_slab", u, opening, fixed, type="top"))
        mid = (left + right) // 2
        put(mid, deck - 1, 0, "minecraft:chiseled_sandstone")
        put(mid, deck - 1, -face, "minecraft:ochre_froglight")


def _garden_tree(c: VoxelCanvas, m: _Materials, rng: random.Random, x: int,
                 y: int, z: int, form: str) -> None:
    """Build date palms, wind-pruned flowering crowns and narrow evergreens."""
    set_ = c.set_block
    def leaf(dx, dy, dz, species):
        if c.get_block(x + dx, y + dy, z + dz) == "minecraft:air":
            set_(x + dx, y + dy, z + dz, _persistent_leaves(species))

    trunk = "minecraft:jungle_log" if form == "palm" else "minecraft:oak_log"
    h = rng.randrange(5, 8) if form != "spire" else rng.randrange(7, 10)
    c.fill((x, y + 1, z), (x, y + h, z), trunk + "[axis=y]")
    if form == "palm":
        # A raised shoulder followed by drooping tips keeps clear air under a frond.
        green = "minecraft:jungle_leaves"
        for dx, dz in ((1, 0), (0, -1), (-1, 0), (0, 1),
                       (1, 1), (-1, 1), (1, -1), (-1, -1)):
            reach = rng.randrange(3, 5) if not (dx and dz) else rng.randrange(2, 4)
            ox = 0
            oy = h + 1
            for k in range(1, reach + 1):
                xx, zz = dx*k, dz*k
                yy = h + 1 - max(0, k - 2)
                leaf(ox, oy, zz, green)
                leaf(xx, oy, zz, green)
                leaf(xx, yy, zz, green)
                ox, oy = xx, yy
        leaf(0, h + 1, 0, green)
        leaf(0, h + 2, 0, green)
        return
    if form == "spire":
        for k in range(2, h + 3):
            radius = 2 if 3 <= k < h - 1 else 1 if k <= h else 0
            for dx in range(-radius, radius + 1):
                for dz in range(-radius, radius + 1):
                    if dx*dx + dz*dz <= radius*radius + (k % 2):
                        leaf(dx, k, dz, "minecraft:spruce_leaves")
        return
    # Overlapping branch pads and a lower skirt leave openings through the crown.
    green = m.pick("foliage", x, y, z)
    bloom = m.pick("flowering_foliage", x, y, z)
    branches = [(0, h + 1, 0, 2)]
    for dx, dz in ((1, 0), (0, -1), (-1, 0), (0, 1)):
        reach = rng.choice((1, 2, 2))
        stem_y = h - rng.choice((1, 2))
        for k in range(1, reach + 1):
            set_(x + dx*k, y + stem_y, z + dz*k, trunk + ("[axis=x]" if dx else "[axis=z]"))
        set_(x + dx*reach, y + stem_y + 1, z + dz*reach, trunk + "[axis=y]")
        branches.append((dx*reach, stem_y + 2, dz*reach, rng.choice((2, 2, 3))))
    for bx, by, bz, radius in branches:
        for dy in range(-1, 2):
            r = radius - abs(dy)
            for dx in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    if dx*dx + dz*dz <= r*r + 1:
                        species = bloom if (form == "flower" and (dy >= 0 or rng.random() < .4)) else green
                        leaf(bx+dx, by+dy, bz+dz, species)


def _garden_pavilion(c: VoxelCanvas, m: _Materials, x: int, y: int, z: int) -> None:
    """An open, flat-roofed summit kiosk with a lapis-and-gold mosaic frieze."""
    top = y + 7
    for dz in (-3, 3):
        _garden_arcade(c, m, x - 3, x + 3, z + dz, y, top,
                       along_x=True, face=1 if dz > 0 else -1)
    for dx in (-3, 3):
        _garden_arcade(c, m, z - 3, z + 3, x + dx, y, top,
                       along_x=False, face=1 if dx > 0 else -1)
    for dx in range(-4, 5):
        for dz in range(-4, 5):
            d = max(abs(dx), abs(dz))
            if d == 4:
                state = m.pick("masonry_slab", x + dx, top, z + dz, type="top")
                c.set_block(x + dx, top, z + dz, state)
            else:
                c.set_block(x + dx, top, z + dz, m.pick("coping", x, y, z))
                if d == 3:
                    pos = dx if abs(dz) == 3 else dz
                    state = (m.pick("coping") if abs(pos) == 3 else
                             m.pick("gilt") if pos == 0 else
                             m.pick("inlay") if abs(pos) == 2 else "minecraft:cyan_glazed_terracotta")
                    c.set_block(x + dx, top + 1, z + dz, state)
                    c.set_block(x + dx, top + 2, z + dz, m.pick("masonry_slab", type="bottom"))
                elif d == 2:
                    c.set_block(x + dx, top + 1, z + dz, m.pick("coping"))
                    if dx * dz in (-4, 4):
                        c.set_block(x + dx, top + 2, z + dz, "minecraft:chiseled_sandstone")
    c.set_block(x, top - 1, z, "minecraft:lantern[hanging=true]")


def build_hanging_gardens_terrace(
    width: int = 73, tiers: int = 3, rise: int = 8, *,
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """A northward climb through planted terraces and double stepped watercourses.

    The south entrance is (0,0,0). Tier i (1-based) has front Z equal to
    -(rise+2) - (i-1)*(rise+8) and floor Y=i*rise. Its central seven-wide
    stair reaches that front from the south. The upper floor extends 15
    blocks farther north to an open exit. Width is odd and at least 55.
    """
    _dimension("width", width, 55)
    _dimension("tiers", tiers, 2)
    _dimension("rise", rise, 7)
    if width % 2 == 0 or tiers > 5 or rise > 12:
        raise ValueError("Gardens need odd width, 2–5 tiers and a rise of 7–12.")
    roles = load_palette("celestial_sky_garden")
    if palette is not None:
        roles.update(load_palette(palette) if isinstance(palette, str) else palette)
    m = _Materials(roles, seed)
    rng = random.Random(seed)
    c = VoxelCanvas()
    put = c.set_block
    half = width // 2
    inset = min(7, (half - 19) // (tiers - 1))
    pitch = rise + 8
    fronts = [-rise - 2 - i*pitch for i in range(tiers)]
    rear = fronts[-1] - 15
    c.fill((-half, 0, rear), (half, 0, 0), m.pick("floor"))

    def paving(x, y, z):
        if abs(x) in (3, 12):
            return m.pick("coping", x, y, z)
        if abs(x) <= 2 and (z % 8 == 0 or abs(x) == 2):
            return "minecraft:cut_sandstone"
        return m.pick("floor", x, y, z)

    def plant_bed(left, right, back, front, y, tree_z, form):
        if left > right or back > front:
            return
        for x in range(left, right + 1):
            for z in range(back, front + 1):
                dx, dz = min(x-left, right-x), min(z-back, front-z)
                if dx == dz == 0:
                    continue
                if min(dx, dz) == 0:
                    put(x, y, z, "minecraft:cut_sandstone")
                else:
                    put(x, y, z, "minecraft:moss_block" if (x+z) % 4 else "minecraft:grass_block")
                    if min(dx, dz) == 1 and rng.random() < .35:
                        put(x, y + 1, z, rng.choice(("minecraft:fern", "minecraft:azalea",
                            "minecraft:flowering_azalea", "minecraft:allium", "minecraft:azure_bluet")))
        if form:
            _garden_tree(c, m, rng, int((left + right)/2), y, tree_z, form)

    def fringes(x, y, z, dx, dz, length):
        # The soil lip touches each pendant. Cave vines age from an attached
        # underside, including where the growing tip hangs over an open arch.
        x, z = x + dx, z + dz
        put(x, y, z, m.pick("coping", x, y, z))
        put(x, y + 1, z, _persistent_leaves(m.pick("foliage", x, y, z)))
        for j in range(1, length + 1):
            state = ("minecraft:cave_vines[berries=true]" if j == length else
                     "minecraft:cave_vines_plant[berries=false]")
            put(x, y - j, z, state)

    trees = ("flower", "green", "palm", "spire", "flower", "palm")
    for i, front in enumerate(fronts):
        w, y0, y = half - i*inset, i*rise, (i+1)*rise
        for x in range(-w, w+1):
            for z in range(rear, front + 1):
                state = m.pick("coping", x, y, z) if abs(x) == w or z in (rear, front) else paving(x, y, z)
                put(x, y, z, state)
        # The side galleries are set a block in from the footprint, leaving a
        # projecting cornice. The same void continues through the rear face.
        for face in (-1, 1):
            _garden_arcade(c, m, rear+1, front-1, face*(w-1), y0, y,
                           along_x=False, face=face)
        for z, face in ((front-1, 1), (rear+1, -1)):
            _garden_arcade(c, m, -w+1, w-1, z, y0, y, along_x=True, face=face)
        # Stacked intermediate aisles carry the upper galleries over the open undercroft.
        for sx in range(-w + 8, w-5, 9):
            if abs(sx) < 6:
                continue
            for sz in range(rear+8, front-4, 9):
                c.fill((sx, y0+1, sz), (sx, y-1, sz), m.pick("column", sx, y, sz))
                for d in (-1, 1):
                    put(sx+d, y-1, sz, m.pick("masonry_slab", sx, y, sz, type="top"))
                put(sx, y-1, sz+1, "minecraft:ochre_froglight")
        # A front planting apron is reachable from a bridge over each rill.
        for side in (-1, 1):
            count = max(1, (w-11)//10)
            for j in range(count):
                lo = 12 + (w-12)*j//count
                hi = 12 + (w-12)*(j+1)//count - 1
                if i == j == 0:
                    lo = min(hi-2, 19)
                left, right = sorted((side*lo, side*hi))
                form = trees[(2*i+j+(side>0)) % len(trees)]
                if i == j == 0 and hi < 25:
                    form = "spire"
                if i == tiers - 1:
                    form = "palm" if side < 0 else "flower"
                plant_bed(left, right, front-7, front-1, y, front-rng.choice((3, 4, 5)), form)
            for ax in range(12, w-1):
                x = side*ax
                if ax % 7 in (2, 3):
                    fringes(x, y, front, 0, 1, 1 + (ax+i) % min(5, rise-2))
                elif ax % 7 != 6:
                    put(x, y+1, front, _persistent_leaves(m.pick("foliage", x, y, front)))
            if i < tiers - 1:
                # Set-back edges expose long side terraces between the galleries.
                for j, z in enumerate(range(front-13, rear+3, -9)):
                    left, right = sorted((side*(w-inset+1), side*(w-1)))
                    form = ("palm" if inset == 7 and j % 3 == 1 else "spire") if inset >= 5 else None
                    plant_bed(left, right, max(rear+1, z-3), z+3, y, z, form)
                for z in range(rear+2, front-3):
                    if z % 9 in (1, 2, 3):
                        fringes(side*(w-1), y, z, side, 0, 1 + (z+i) % 4)
                    elif z % 9 != 0:
                        put(side*w, y+1, z, _persistent_leaves(m.pick("foliage", side*w, y, z)))
        if i == tiers-1:
            for side in (-1, 1):
                _garden_pavilion(c, m, side*(w-6), y, rear+5)

    # The floor profile also drives the two side channels. An extra water cell
    # can fall vertically where two risers share a short horizontal pool.
    main_h, wet_h = {}, {}
    for z in range(rear, 1):
        main_h[z] = sum(min(rise, max(0, f+rise-z)) for f in fronts)
        step = main_h[z] % rise
        tier_index = main_h[z] // rise
        wet_h[z] = tier_index*rise + (step//2)*2 + 1
    water = m.pick("water")
    top = tiers * rise
    for z in range(rear, 1):
        h = main_h[z]
        on_flight = any(f <= z < f+rise for f in fronts)
        for x in range(-4, 5):
            if on_flight:
                tread = m.pick("masonry_stair", x, h, z, facing="north", half="bottom", shape="straight")
                put(x, h, z, tread if abs(x) <= 3 else m.pick("plinth_cap", x, h, z))
                if abs(x) == 4:
                    c.fill((x, max(0, h-2), z), (x, h, z), m.pick("wall", x, h, z))
                elif h >= 1:
                    put(x, h-1, z, m.pick("wall", x, h, z))
            else:
                put(x, h, z, paving(x, h, z))
        if z < rear+4:
            continue
        lo = wet_h[z]
        hi = max(lo, wet_h.get(z-1, lo))
        end_wall = z in (rear+4, 0)
        for side in (-1, 1):
            for ax in range(6, 11):
                x = side*ax
                put(x, lo-1, z, "minecraft:prismarine_bricks")
                if ax in (6, 10) or end_wall:
                    for yy in range(lo, hi+1):
                        put(x, yy, z, m.pick("coping", x, yy, z))
                else:
                    for yy in range(lo, hi+1):
                        put(x, yy, z, water if hi == lo else "minecraft:water[level=8]")
            if z == rear+4:
                put(side*8, top+2, z, "minecraft:chiseled_sandstone")

    for front in fronts:
        y = main_h[front]
        for side in (-1, 1):
            for z in range(front-6, front-3):
                for ax in range(5, 12):
                    x = side*ax
                    if ax in (5, 6, 10, 11):
                        uphill = (side == 1) == (ax <= 6)
                        stair_y = y + (2 if ax in (6, 10) else 1)
                        put(x, stair_y, z, m.pick("masonry_stair", x, y, z,
                            facing="east" if uphill else "west", half="bottom", shape="straight"))
                    else:
                        put(x, y+2, z, m.pick("plinth_cap", x, y, z))
                if z != front-5:
                    for ax in (6, 10):
                        put(side*ax, y+3, z, m.pick("masonry_slab", type="bottom"))

    # A single vine arbor frames the upper cascade and the skyline from the
    # first landing. Its broad opening preserves the seven-block viewing axis.
    arbor_z, arbor_top = fronts[0]-7, rise+8
    _garden_arcade(c, m, -5, 5, arbor_z, rise, arbor_top, along_x=True, face=1)
    for x in range(-5, 6):
        put(x, arbor_top, arbor_z, m.pick("coping", x, arbor_top, arbor_z))
        put(x, arbor_top, arbor_z-1, "minecraft:cut_sandstone")
        if abs(x) >= 4:
            put(x, arbor_top+1, arbor_z, _persistent_leaves(m.pick("flowering_foliage", x, arbor_top, arbor_z)))
            fringes(x, arbor_top, arbor_z, 0, 1, 1 if abs(x) == 4 else 3)

    # The low forecourt has four sunken parterres with hedge knots; its
    # straight cross aisle leads into the shaded arcade at street level.
    for side in (-1, 1):
        for a, b in ((13, (half+12)//2-1), ((half+12)//2+2, half-1)):
            left, right = sorted((a*side, b*side))
            plant_bed(left, right, fronts[0]+3, -1, 0, -5, None)
            for x in range(left+1,right):
                for z in range(fronts[0]+4,-1):
                    dist = abs(2*x-left-right) + abs(2*z-fronts[0]-2)
                    if 2 <= dist <= 4:
                        put(x, 1, z, _persistent_leaves(m.pick("foliage", x, 1, z)))

    # A second, more distant colonnade frames oblique views from the edge of
    # the first terrace; the dripping outer edges leave the axial arch open.
    for side in (-1, 1):
        low, high = sorted((side*11, side*(half-2)))
        z = fronts[0]-8
        _garden_arcade(c, m, low, high, z, rise, arbor_top, along_x=True, face=1)
        for x in range(low,high+1):
            put(x, arbor_top, z, m.pick("coping", x, arbor_top, z))
            if abs(x) % 8 in (1, 2, 3):
                fringes(x, arbor_top, z, 0, 1, 1 + abs(x)%3)

        # Pier-supported viewing bays give the gardener a place to stand in
        # front of the nearest trees, with clear diagonal views over the water.
        left, right = sorted((side*12, side*19))
        front = fronts[0]
        _garden_arcade(c, m, left, right, front+4, 0, rise, along_x=True, face=1)
        for x in range(left, right+1):
            for z in range(front, front+6):
                put(x, rise, z, paving(x, rise, z))
                for yy in (rise+1, rise+2):
                    c.set_block(x, yy, z, "minecraft:air")
        for x in range(left,right+1):
            put(x, rise+1, front+5, m.pick("masonry_slab", type="bottom"))
            if x in (left, right):
                put(x, rise+1, front+5, "minecraft:chiseled_sandstone")
                put(x, rise+2, front+5, "minecraft:lantern[hanging=false]")

    _academy_lighting(c, ((x, y+2, z) for y, front in zip(range(0, top, rise), fronts)
                         for x in range(-half+3, half-2, 6) for z in range(rear+4, front-1, 6)
                         if (x, y+rise, z) in c.blocks))
    return c


def _cottage_materials(fey: bool, palette: PaletteSpec | None, seed: int) -> _Materials:
    supplied = load_palette(palette) if isinstance(palette, str) else palette or {}
    if fey:
        roles = load_palette("enchanted_feywood")
        # The beams need an axial block, the planter needs persistent leaves, and
        # the cut-outs must still be windows and a paired door after a palette swap.
        post = ("_log", "_wood", "_hyphae", "_stem")
        solid = (*post, "_planks", "stone", "basalt", "prismarine", "andesite", "diorite",
                 "granite", "bricks", "tiles", "deepslate", "tuff", "terracotta", "concrete",
                 "wool", "obsidian", "calcite", "moss_block", "purpur_block", "amethyst_block")
        shapes = {"foundation": solid, "trim": solid, "upper_wall": solid, "roof": solid,
                  "floor": solid, "timber": post, "window": ("glass", "glass_pane"),
                  "window_accent": ("glass", "glass_pane"), "planter": ("_leaves",),
                  "sill": ("_slab",), "door": ("_door",), "light": ("",), "hanging_light": ("",)}
        for role, suffixes in shapes.items():
            valid = {state: weight for state, weight in supplied.get(role, {}).items()
                     if _harbor_elven_state(role, state) and parse_blockstate(state)[0].endswith(suffixes)}
            if any(weight > 0 for weight in valid.values()):
                roles[role] = valid
        roles["pendant_support"] = {"minecraft:pale_oak_fence": 1}
        roles["counter_light"] = roles["light"]
    else:
        roles = load_palette("medieval_half_timber")
        roles.update(roof={"minecraft:purple_terracotta": 4, "minecraft:purple_concrete": 2,
                           "minecraft:amethyst_block": 3},
                     window={"minecraft:light_blue_stained_glass_pane": 1},
                     window_accent={"minecraft:yellow_stained_glass_pane": 1},
                     hanging_light={"minecraft:lantern[hanging=true]": 1},
                     counter_light={"minecraft:lantern": 1},
                     pendant_support={"minecraft:chain[axis=y]": 1})
        roles.update(supplied)
    return _Materials(roles, seed)


def _cottage_roof_course(x, z, west, east, north, south):
    """A sagging ridge with unequal swept ends and a long south-facing skirt."""
    t = (x - west) / (east - west)
    centre = .42
    u = (centre - t) / centre if t < centre else (t - centre) / (1 - centre)
    sweep = (3.5 if t < centre else 6.5) * u ** 1.8
    ridge_z = round((north + south) / 2 - 1.5 - 1.6 * t)
    run = ridge_z - north if z < ridge_z else south - ridge_z
    slope = max(0., 1 - abs(z - ridge_z) / run)
    return 10 + round(sweep + 6.5 * slope ** 1.55), ridge_z


def _cottage_shell(c, m, left, right, back, front):
    west, east, north, south = left - 2, right + 2, back - 2, front + 3
    for x in range(left, right + 1):
        for z in range(back, front + 2):
            edge = x in (left, right)
            if z <= front:
                wall = edge or z in (back, front)
                c.set_block(x, 0, z, m.pick("foundation" if wall else "floor", x, 0, z))
                if wall:
                    for y in range(1, 5):
                        post = edge and z in (back, front) or (not edge and x % 5 == 0)
                        role = "timber" if post else ("foundation" if y < 3 else "upper_wall")
                        c.set_block(x, y, z, m.pick(role, x, y, z))
            edge_face = z in (back, front + 1)
            c.set_block(x, 5, z, _with_beam_axis(m.pick("timber", x, 5, z),
                                                   "x" if edge_face else "z")
                        if edge or edge_face else m.pick("floor", x, 5, z))
            if not (edge or edge_face):
                continue
            cap, _ = _cottage_roof_course(x, z, west, east, north, south)
            s = z - back if edge else x - left
            for y in range(6, cap):
                at_post = (edge and edge_face) or s % 5 == 0
                window = s % 5 in (2, 3) and (7 <= y <= 8 or (edge and 12 <= y <= 13))
                if window:
                    state = _glazing(m.pick("window", x, y, z), east=not edge, west=not edge,
                                     north=edge, south=edge)
                elif at_post or y == 10 or (y >= cap - 2 and s % 5 in (1, 4)):
                    state = _with_beam_axis(m.pick("timber", x, y, z),
                                            ("z" if edge else "x") if y == 10 else "y")
                else:
                    state = m.pick("upper_wall", x, y, z)
                c.set_block(x, y, z, state)
            if edge_face and not edge and s % 5 in (2, 3):
                out_z = z + (1 if z > 0 else -1)
                c.set_block(x, 6, out_z, m.pick("sill", x, 6, out_z))
                if s % 5 == 2:
                    c.set_block(x, 7, out_z, "potted_azure_bluet")

    for x in range(west, east + 1):
        for z in range(north, south + 1):
            cap, ridge = _cottage_roof_course(x, z, west, east, north, south)
            neighbors = [_cottage_roof_course(nx, nz, west, east, north, south)[0]
                         for nx, nz in ((x-1,z), (x+1,z), (x,z-1), (x,z+1))
                         if west <= nx <= east and north <= nz <= south]
            binding = x in (west, east) or z in (north, south, ridge)
            for y in range(min(neighbors + [cap]), cap + 1):
                state = (m.pick("trim", x, y, z) if binding
                         else m.pick("roof", x, y, z))
                c.set_block(x, y, z, state)
            if z == ridge:
                c.set_block(x, cap + 1, z, "dark_oak_slab[type=bottom]")
            elif not binding and (x * 13 + z * 3) % 23 == 0:
                c.set_block(x, cap + 1, z, "small_amethyst_bud[facing=up]")
            elif z in (south, north):
                c.set_block(x, cap - 1, z, m.pick("sill", x, cap - 1, z))
    # A little upturned beam and pendant mark both gable tips.
    for x, dx in ((west, -1), (east, 1)):
        _, ridge = _cottage_roof_course(x, 0, west, east, north, south)
        y, _ = _cottage_roof_course(x, ridge, west, east, north, south)
        c.fill((x, y+1, ridge), (x+dx, y+1, ridge), "dark_oak_log[axis=x]")
        c.set_block(x+dx, y+2, ridge, "dark_oak_fence")
        c.set_block(x+dx, y, ridge, m.pick("pendant_support", x+dx, y, ridge))
        c.set_block(x+dx, y-1, ridge, _suspended_light(m.pick("hanging_light", x+dx, y-1, ridge)))


def _cottage_oriel(c, m, right):
    """Bracket a clipped east-facing oriel a full three blocks out from the loft."""
    for z in (-2, 2):
        for dx in (1, 2, 3):
            c.set_block(right + dx, 1 + dx, z, "spruce_stairs[facing=west,half=top]")
            c.set_block(right + dx, 2 + dx, z, "stripped_spruce_log[axis=x]")
    for dx in range(4):
        x = right + dx
        radius = 2 if dx == 3 else 3
        for z in range(-radius, radius + 1):
            c.set_block(x, 5, z, m.pick("floor", x, 5, z))
            if dx == 0 and abs(z) < 3:
                c.fill((x, 6, z), (x, 9, z), "air")
            elif dx == 3 or abs(z) == radius or (dx == 2 and abs(z) == 2):
                for y in range(6, 10):
                    if y in (7, 8) and ((dx == 3 and abs(z) < radius)
                                        or (dx == 1 and abs(z) == radius)):
                        state = _glazing(m.pick("window_accent", x,y,z), east=dx != 3,
                                         west=dx != 3, north=dx == 3, south=dx == 3)
                    else:
                        state = m.pick("timber" if y == 9 or abs(z) >= radius-1 else "upper_wall", x,y,z)
                    c.set_block(x,y,z,state)
            cap = 12 - abs(z)
            c.fill((x, min(10, cap), z), (x, cap, z), m.pick("trim", x,cap,z))
            c.set_block(x, cap+1, z, m.pick("roof", x,cap+1,z))
    c.set_block(right+2, 6, 0, "lectern[facing=west]")
    c.set_block(right+2, 6, -1, "spruce_stairs[facing=north]")
    for z in (-1,0,1):
        c.set_block(right+4,6,z, m.pick("sill",right+4,6,z))
        c.set_block(right+4,7,z, ("potted_blue_orchid" if z == 0
                                  else _persistent_leaves(m.pick("planter",right+4,7,z))))


def _cottage_hearth(c, m, left):
    """Root the hooked flue in the hearth. Collar courses keep the bore visible."""
    z = -2
    for x in range(left, left+4):
        for dz in range(-2, 3):
            c.set_block(x, 0, z+dz, m.pick("foundation", x, 0, z+dz))
    c.set_block(left+1, 1, z, "campfire[facing=east,lit=true]")
    for dz in (-1, 1):
        c.fill((left,1,z+dz), (left+2,3,z+dz), "bricks")
    c.fill((left,3,z-1), (left+2,3,z+1), "polished_granite")
    for y in range(4, 25):
        if y < 8:
            dx = 1 - (y-4)//2
        elif y < 15:
            dx = -1 - (y-8)//2
        elif y < 20:
            dx = -4
        else:
            dx = -4 + (y-20)//2
        cx = left + dx
        collar = y in (7, 15, 22, 24)
        radius = 2 if collar else 1
        for xx in range(-radius, radius+1):
            for zz in range(-radius, radius+1):
                if xx == zz == 0:
                    c.set_block(cx, y, z, "air")
                    continue
                if collar and abs(xx) == abs(zz) == 2:
                    continue
                state = ("polished_granite_slab[type=top]" if collar and max(abs(xx), abs(zz)) == 2
                         else ("granite" if (xx+3*zz+y) % 7 < 2 else "bricks"))
                c.set_block(cx+xx,y,z+zz,state)
    for xx, zz in ((-1,-1), (1,-1), (-1,1), (1,1)):
        c.set_block(cx+xx,25,z+zz,"brick_wall")


def _cottage_rooms(c, m, left, right, back, front, fey):
    for y, half in ((1, "lower"), (2, "upper")):
        c.set_block(0, y, front, m.pick("door", 0,y,front, facing="south",half=half,hinge="left"))
    for x in (-1, 1):
        c.fill((x,1,front), (x,3,front), m.pick("timber",x,2,front))
    for x in range(-2,3):
        c.set_block(x, 4 if abs(x) < 2 else 3, front, "dark_oak_stairs[facing=north,half=top]")
    for x in (left+2, right-2):
        for y in (2,3):
            c.set_block(x,y,front, _glazing(m.pick("window_accent",x,y,front), east=True,west=True,
                                            north=False,south=False))
    # The east staircase starts two blocks behind the threshold and opens into the oriel loft.
    for i in range(5):
        z, y = front-2-i, 1+i
        for x in (right-3, right-2):
            c.fill((x,5,z), (x,7,z), "air")
            c.set_block(x,y-1,z, "stripped_spruce_log[axis=x]")
            c.set_block(x,y,z,"spruce_stairs[facing=north,half=bottom]")
        c.set_block(right-4,6,z, "spruce_fence[north=true,south=true]")
    for x in range(left+2, min(2, right-4)):
        c.set_block(x,1,back+1, "barrel[facing=south]" if x % 3 else "bookshelf")
        vessel = "potted_crimson_fungus" if fey else "brewing_stand"
        c.set_block(x,2,back+1, (vessel, "potted_fern", m.pick("counter_light",x,2,back+1))[x % 3])
    c.set_block(left+1,1,back+2, "decorated_pot" if fey else "water_cauldron[level=3]")
    c.set_block(left+2,1,front-2, "crafting_table")
    c.set_block(left+3,1,front-2, "spruce_stairs[facing=west]")
    c.set_block(1,1,0,"purple_carpet")
    c.set_block(0,1,0,"purple_carpet")
    bed_x = left+3
    for z, part in ((back+2, "head"), (back+3, "foot")):
        c.set_block(bed_x,6,z, f"purple_bed[facing=north,part={part}]")
    c.set_block(bed_x+1,6,back+2,"barrel[facing=south]")
    c.set_block(bed_x+1,7,back+2,"candle[candles=2,lit=true]")
    for x in (-1, 0, 1):
        c.fill((x,6,back+1),(x,7,back+1),"bookshelf")
    c.set_block(0,6,back+3,"enchanting_table")
    for y, x, z in ((4,0,1), (9,left+1,front-2)):
        c.set_block(x,y,z,_suspended_light(m.pick("hanging_light", x,y,z)))
        if y == 9:
            c.fill((left,y+1,z),(x,y+1,z),"dark_oak_log[axis=x]")


def _cottage_garden(c, m, left, right, front, seed):
    rng = random.Random(seed)
    for z in range(front+1, front+7):
        for x in (-1, 0, 1):
            c.set_block(x,0,z, "gravel" if (z+x) % 5 == 0 else "cobblestone")
    # The arched porch roof cuts across the saddle instead of duplicating its axis.
    for x in range(-4,5):
        for z in range(front, front+5):
            cap = 5 + (4-abs(x))//2 + int(z == front+4)
            c.set_block(x, cap, z, m.pick("trim" if abs(x) == 4 or z == front+4 else "roof",x,cap,z))
            c.set_block(x, cap-1, z, m.pick("trim",x,cap-1,z))
    for x in (-3,3):
        c.fill((x,0,front+3),(x,4,front+3),"stripped_spruce_log[axis=y]")
        c.set_block(x,5,front+3,"spruce_stairs[facing=north,half=top]")
        c.set_block(x,4,front+4,_suspended_light(m.pick("hanging_light",x,4,front+4)))
    for cx,cz,kind,height in ((left-1,front+2,"red",3), (right,front+3,"brown",2),
                              (left+3,front+4,"brown",1)):
        for xx in range(-2,3):
            for zz in range(-2,3):
                if xx*xx+zz*zz > 6 or abs(cx+xx) < 2:
                    continue
                x,z = cx+xx,cz+zz
                c.set_block(x,0,z,"podzol" if rng.randrange(4)==0 else "moss_block")
                if z != front+1 and rng.randrange(4)==0 and abs(xx)+abs(zz) > 1:
                    plant = rng.choice(("azalea","fern","lily_of_the_valley","red_mushroom"))
                    if plant == "red_mushroom":
                        c.set_block(x,0,z,"podzol")
                    c.set_block(x,1,z,plant)
        c.fill((cx,1,cz),(cx,height,cz),"mushroom_stem")
        for xx,zz in ((0,0),(-1,0),(1,0),(0,1),(0,-1)):
            c.set_block(cx+xx,height+1,cz+zz,kind+"_mushroom_block")
        c.set_block(cx,height+2,cz,kind+"_mushroom_block")
        if height == 3:
            c.set_block(cx,height,cz+1,"shroomlight")
    for x in (left+1,right-1):
        for y in range(6,10):
            c.set_block(x,y,front+2, _persistent_leaves(m.pick("planter",x,y,front+2)))
        c.set_block(x+1,9,front+2, _persistent_leaves(m.pick("planter",x+1,9,front+2)))
        c.set_block(x,5,front+2,"cave_vines_plant[berries=false]")
        c.set_block(x,4,front+2,"cave_vines[berries=true]")


def build_whimsical_fantasy_cottage(
    width: int = 15, depth: int = 15, *, style: Literal["wizard", "fey"] | None = None,
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a two-storey wizard cottage with a swept saddle roof and a working loft.

    Wall dimensions are at least 13 x 13. The south door stands at (0,1,depth//2).
    From two blocks north of it, ascend north along x=width//2-3 to loft level y=5.
    Leave six blocks around the wall footprint for the flue, oriel, porch and gardens.
    The default wizard roof is purple. The named enchanted_feywood palette selects
    the metal-free fey style automatically. Use style="fey" with a custom mapping.
    """
    _dimension("width", width, 13)
    _dimension("depth", depth, 13)
    if style not in (None, "wizard", "fey"):
        raise ValueError("style must be 'wizard' or 'fey'")
    fey = style == "fey" or (style is None and palette == "enchanted_feywood")
    m = _cottage_materials(fey, palette, seed)
    right, front = width//2, depth//2
    left, back = right-width+1, front-depth+1
    c = VoxelCanvas()
    _cottage_shell(c, m, left, right, back, front)
    _cottage_oriel(c, m, right)
    _cottage_hearth(c, m, left)
    _cottage_rooms(c, m, left, right, back, front, fey)
    _cottage_garden(c, m, left, right, front, seed)
    return c


def _world_tree_materials(palette: PaletteSpec | None, seed: int) -> _Materials:
    roles = load_palette("enchanted_feywood")
    supplied = load_palette(palette) if isinstance(palette, str) else palette or {}
    forms = {"bark": ("_wood", "_log", "_hyphae", "_stem"),
             "root": ("_wood", "_log", "_hyphae", "_stem"),
             "timber": ("_wood", "_log", "_hyphae", "_stem"),
             "canopy": ("_leaves",), "flowering_foliage": ("_leaves",),
             "floor": ("_planks",), "railing": ("_fence",), "wood_stair": ("_stairs",)}
    for role, suffixes in forms.items():
        valid = {state: weight for state, weight in supplied.get(role, {}).items()
                 if _harbor_elven_state(role, state) and parse_blockstate(state)[0].endswith(suffixes)}
        if any(weight > 0 for weight in valid.values()):
            roles[role] = valid
    lights = {state: weight for state, weight in supplied.get("light", {}).items()
              if _harbor_elven_state("light", state) and parse_blockstate(state)[0] != "minecraft:end_rod"}
    if any(weight > 0 for weight in lights.values()):
        roles["light"] = lights
    return _Materials(roles, seed)


def _world_tree_limb(c: VoxelCanvas, start, elbow, end, thick: float, thin: float,
                     bark: str) -> None:
    """Rasterize one tapered quadratic bough. Overlapping sections share faces."""
    steps = max(3, math.ceil(2 * (math.dist(start, elbow) + math.dist(elbow, end))))
    axes = {axis: _with_beam_axis(bark, axis) for axis in "xyz"}
    for step in range(steps + 1):
        t = step / steps
        p = [(1-t)**2*a + 2*(1-t)*t*b + t*t*d for a, b, d in zip(start, elbow, end)]
        tangent = [(1-t)*(b-a) + t*(d-b) for a, b, d in zip(start, elbow, end)]
        axis = max(range(3), key=lambda index: abs(tangent[index]))
        radius = thick + (thin-thick)*t
        cx, cy, cz = p
        for x in range(math.ceil(cx-radius), math.floor(cx+radius) + 1):
            for z in range(math.ceil(cz-radius), math.floor(cz+radius) + 1):
                chord = radius**2 - (x-cx)**2 - (z-cz)**2
                if chord >= 0:
                    half = math.sqrt(chord)
                    for y in range(max(0, math.ceil(cy-half)), math.floor(cy+half) + 1):
                        c.set_block(x, y, z, axes["xyz"[axis]])


def _world_tree_crown(c: VoxelCanvas, m: _Materials, tip, width: int, depth: int,
                      rise: int, rng: random.Random) -> None:
    """Scallop the clump margin and hang berry strands from real leaf undersides."""
    cx, cy, cz = tip
    phase = rng.uniform(0, 2*math.pi)
    leaves = _persistent_leaves(m.pick("canopy", cx, cy, cz))
    blossoms = _persistent_leaves(m.pick("flowering_foliage", cx, cy, cz))
    undersides = []
    for dx in range(-width-1, width+2):
        for dz in range(-depth-1, depth+2):
            angle = math.atan2(dz/depth, dx/width)
            edge = 1 + 0.11*math.sin(3*angle+phase) + 0.06*math.cos(5*angle-phase)
            q = ((dx/width)**2 + (dz/depth)**2) / edge**2
            if q >= 1:
                continue
            cap = math.sqrt(1-q)
            drift = round(0.15*dx + 0.6*math.sin(dz*0.8+phase))
            x, z = cx+dx, cz+dz
            underside = cy + drift - round(cap*rise*0.57)
            for y in range(underside, cy+drift+round(cap*rise)+1):
                if (x, y, z) not in c.blocks:
                    bloom = q > 0.4 and math.sin(0.55*dx + 0.3*dz + phase) > 0.86
                    c.set_block(x, y, z, blossoms if bloom else leaves)
            if 0.5 < q < 0.93:
                undersides.append((x, underside, z))
    for x, y, z in rng.sample(undersides, min(len(undersides), max(2, width//2))):
        for down in range(1, rng.randint(3, 7)):
            if (x, y-down, z) in c.blocks:
                break
            c.set_block(x, y-down, z, "minecraft:cave_vines[age=25,berries=true]")
            if down > 1:
                c.set_block(x, y-down+1, z, "minecraft:cave_vines_plant[berries=false]")


def _world_tree_grove(c: VoxelCanvas, m: _Materials, radius: int, height: int,
                      spread: int, rng: random.Random) -> None:
    phase = rng.uniform(-0.4, 0.4)
    # A hollow bole fits the switch of each flight. Five helical bark ridges
    # wind up its *outer surface*, preserving a stable and usable central well.
    for y in range(height+6):
        t = y / height
        cx, cz = 1.1*math.sin(t*4.7), 0.8*math.sin(t*6 + phase)
        extent = radius + 5
        for x in range(-extent, extent+1):
            for z in range(-extent, extent+1):
                angle = math.atan2(z-cz, x-cx)
                fold = (0.5 + 0.5*math.cos(5*angle - 6.4*t + phase))**2
                outer = max(5.4, radius*(1-0.19*t)) + (1.0+radius*0.18)*fold
                outer += 2.1 * max(0, 1-y/8) + 0.46*math.sin(3*angle+3*t)
                distance = math.hypot(x-cx, z-cz)
                if outer-1.85 <= distance <= outer:
                    bark = m.pick("bark", round(5*angle), y//5, round(4*fold))
                    c.set_block(x, y, z, with_properties(bark, axis="y"))
                if y == 0 and distance <= outer:
                    c.set_block(x, 0, z, m.pick("floor", x, 0, z))
    for i in range(9):
        angle = math.tau*(i+0.13)/9 + phase
        # Splay the two foreground roots around the entrance, so the doorside
        # ribs read as separate buttresses when viewed from the forest floor.
        if 0.96 < angle < 1.9:
            angle = 0.96 if angle < 1.35 else 1.9
        dx, dz = math.cos(angle), math.sin(angle)
        length = radius*rng.uniform(1.9, 2.9)
        bend = rng.uniform(-4, 4)
        tip = (length*dx-bend*dz, 0, length*dz+bend*dx)
        bark = m.pick("root", i*5, 0, i)
        _world_tree_limb(c, (dx*(radius-1), 7+i%4, dz*(radius-1)),
                         (dx*(radius+2)-bend*dz, 0, dz*(radius+2)+bend*dx),
                         tip, 2.5, 1.05, bark)
    # Lower radial leaders carry a high tier of crowns. Shorter leaders fork
    # upward between them, producing several distinct skylines through the tree.
    for i in range(10):
        angle = math.tau*i/10 + phase + rng.uniform(-0.13, 0.13)
        dx, dz = math.cos(angle), math.sin(angle)
        tall = i % 2 == 0
        reach = spread*rng.uniform(0.36, 0.63) if tall else spread*rng.uniform(0.77, 0.99)
        fork_y = height - (rng.randint(1, 5) if tall else rng.randint(7, 13))
        tip_y = height + (rng.randint(7, 12) if tall else rng.randint(0, 5))
        bend = rng.uniform(-4, 4)
        base = (dx*(radius-2), fork_y, dz*(radius-2))
        elbow = (dx*reach*0.48-bend*dz, tip_y-9, dz*reach*0.48+bend*dx)
        tip = (round(dx*reach), tip_y, round(dz*reach))
        bark = m.pick("bark", *tip)
        _world_tree_limb(c, base, elbow, tip, 2.6 if tall else 2.2, 1.0, bark)
        clump = max(4, round(spread*rng.uniform(0.23, 0.32)))
        _world_tree_crown(c, m, tip, clump, clump-1, max(2, clump//2), rng)
        side = rng.choice((-1, 1))
        fork = (round(dx*reach*0.64-dz*bend*0.4), tip_y-5, round(dz*reach*0.64+dx*bend*0.4))
        spur = (round(tip[0]-dx*3-side*dz*6), tip_y+rng.randint(-1, 2),
                round(tip[2]-dz*3+side*dx*6))
        _world_tree_limb(c, fork, (spur[0], fork[1]+1, spur[2]), spur, 1.7, 1.0, bark)
        _world_tree_crown(c, m, spur, max(3, clump-2), max(3, clump-1), 3, rng)


def _world_tree_gallery(c: VoxelCanvas, m: _Materials, radius: int, spread: int,
                        y: int, corner, outward, tier: int, rng: random.Random) -> None:
    """A trunk balcony and an outlying reading bower joined by a railed timber span."""
    dx, dz = outward
    sx, sz = -dz, dx
    offset = 2*(sx*corner[0]+sz*corner[1])
    def plan(run, side=0):
        return (dx*run+sx*(offset+side), dz*run+sz*(offset+side))
    def at(run, level, side=0):
        x, z = plan(run, side)
        return (x, level, z)

    end = spread + (tier%2)*2
    branch = m.pick("root", *at(end, y-1))
    _world_tree_limb(c, at(3, max(2, y-13)), at(end-2, y-10, -3), at(end+1, y-1),
                     2.4, 1.4, branch)
    _world_tree_limb(c, at(end-5, y-6, -2), at(end-2, y-4, 3), at(end+1, y-1, 3),
                     1.4, 1.0, branch)
    # One living fork curls outside the bower; its leaf shade is offset from
    # the axial lamp and reading desk. The opposite side remains open to sky.
    shade = at(end-1, y+6, 5)
    _world_tree_limb(c, at(end-4, y-5, -1), at(end+1, y-2, 7), shade, 1.7, 1.05, branch)
    _world_tree_crown(c, m, shade, 4+tier%2, 4, 2, rng)
    tip = at(end+3, y+7, 3)
    _world_tree_limb(c, at(end, y+1, 5), at(end+4, y+3, 5), tip, 1.2, 1.0, branch)
    _world_tree_crown(c, m, tip, 3, 3, 2, rng)

    # Inside the bole, use just the two cells already belonging to the flat
    # corner. Broadening the opening earlier would cut across the next flight.
    inner_side = sx*corner[0]+sz*corner[1]
    for run in range(2, radius+1):
        for side in (0, inner_side):
            x, z = plan(run, side)
            c.fill((x, y+1, z), (x, y+3, z), "air")
            c.set_block(x, y, z, m.pick("floor", x, y, z))
    for run in range(5, radius-1):
        for side in (-inner_side, 2*inner_side):
            x, z = plan(run, side)
            if (x,y+1,z) not in c.blocks:
                c.set_block(x, y, z, m.pick("floor", x, y, z))
                c.set_block(x, y+1, z, m.pick("railing", x, y, z,
                                               east=str(bool(dx)).lower(), west=str(bool(dx)).lower(),
                                               north=str(bool(dz)).lower(), south=str(bool(dz)).lower()))
    deck = set()
    for run in range(radius-1, end+5):
        inner_width = max(0, 4-abs(run-(radius+2))//2) if run < radius+6 else 0
        outer_width = max(0, 5-max(0, abs(run-end)-1))
        half = max(2, inner_width, outer_width)
        for side in range(-half, half+1):
            deck.add((run, side))
    for run, side in sorted(deck):
        x, z = plan(run, side)
        c.fill((x, y+1, z), (x, y+4, z), "air")
        c.set_block(x, y, z, m.pick("floor", x, y, z))
    rails = {(r, s) for r, s in deck if r >= radius+1 and
             any((r+dr, s+ds) not in deck for dr in (-1,0,1) for ds in (-1,0,1))}
    rail_points = {plan(r, s) for r, s in rails}
    dirs = {"east": (1,0), "west": (-1,0), "north": (0,-1), "south": (0,1)}
    for run, side in sorted(rails):
        x, z = plan(run, side)
        joins = {key: str((x+vx, z+vz) in rail_points or (x+vx, y+1, z+vz) in c.blocks).lower()
                 for key, (vx, vz) in dirs.items()}
        c.set_block(x, y+1, z, m.pick("railing", x, y, z, **joins))
        # Timber stringers run below the deck rim; no struts cross the headway.
        c.set_block(x, y-1, z, with_properties(branch, axis="x" if dx else "z"))

    timber = m.pick("timber", *at(end, y+1))
    for run in (end-2, end+2):
        for sign in (-1, 1):
            c.fill(at(run, y+1, 3*sign), at(run, y+3, 3*sign), with_properties(timber, axis="y"))
            for step in range(3):
                side = (3-step)*sign
                c.fill(at(run, y+3+step, side), at(run, y+4+step, side), timber)
        c.fill(at(run, y+6, -1), at(run, y+6, 1), timber)
    c.fill(at(end-2, y+6), at(end+2, y+6), with_properties(timber, axis="x" if dx else "z"))
    c.set_block(*at(end, y+5), m.pick("light", *at(end, y+5)))
    if tier == 2:
        c.set_block(*at(end+2, y+1, 2), "minecraft:lectern")
    else:
        c.set_block(*at(end+2, y+1, 2), "minecraft:chiseled_bookshelf")
    c.set_block(*at(end+2, y+1, -2), "minecraft:bookshelf" if tier == 1 else "minecraft:moss_block")
    if tier != 1:
        c.set_block(*at(end+2, y+2, -2), "minecraft:flowering_azalea")


def build_world_tree_sanctuary(trunk_radius: int = 7, trunk_height: int = 32,
                               canopy_radius: int = 23, *, palette: PaletteSpec | None = None,
                               seed: int = 0) -> VoxelCanvas:
    """Grow a hollow Fey world tree with a two-wide spiral and three occupied canopy decks.

    The +Z root door meets (2,0,trunk_radius+5). Each quarter-turn has a 2x2
    level landing. The last landing is at trunk_height, below the forked crown.
    Reserve crown oversail beyond canopy_radius and build the surrounding ground at Y=0.
    """
    _dimension("trunk_radius", trunk_radius, 6)
    _dimension("trunk_height", trunk_height, 24)
    _dimension("canopy_radius", canopy_radius, trunk_radius+12)
    c = VoxelCanvas()
    m = _world_tree_materials(palette, seed)
    rng = random.Random(seed)
    _world_tree_grove(c, m, trunk_radius, trunk_height, canopy_radius, rng)

    corners = ((1,1), (-1,1), (-1,-1), (1,-1))
    faces = {(-1,0): "west", (0,-1): "north", (1,0): "east", (0,1): "south"}
    flights = math.ceil(trunk_height/3)
    exits = (round(0.38*flights), round(0.67*flights), flights)
    used_directions = set()
    doorways = {(2,0,4), (3,0,4)}
    for tier in (2, 1, 0):
        quarter = exits[tier]
        sx, sz = corners[quarter%4]
        options = ((0,sz), (sx,0)) if quarter%4 in (0,2) else ((sx,0), (0,sz))
        side = next((d for d in options if d not in used_directions), options[0])
        used_directions.add(side)
        doorways.update((sx * (4 if side[0] else w), min(3*quarter, trunk_height),
                         sz * (4 if side[1] else w)) for w in (2,3))
        _world_tree_gallery(c, m, trunk_radius, canopy_radius, min(3*quarter, trunk_height),
                            (sx,sz), side, tier, rng)

    # Open the south entry and carve the full stairwell after growing all roots
    # and branches. Keep exterior galleries seated against the undisturbed bark.
    c.fill((-3,1,-3), (3,trunk_height+3,3), "air")
    c.fill((1,1,4), (3,4,3*trunk_radius+3), "air")
    for x in range(1, 4):
        for z in range(3, trunk_radius+6):
            c.set_block(x, 0, z, m.pick("floor", x, 0, z))
    # Carry the threshold beyond the two outermost *overlapping* buttresses.
    # Their toes wander independently with the seed and otherwise can leave
    # an unsupported interruption between the wooden sill and the forest.
    west_toes = {z for x,y,z in c.blocks if x < 1 and y in (1,2)}
    east_toes = {z for x,y,z in c.blocks if x > 3 and y in (1,2)}
    z = trunk_radius+5
    while z in west_toes and z in east_toes:
        z += 1
    for step_z in range(trunk_radius+6, z+2):
        for x in range(1,4):
            c.set_block(x, 0, step_z, "minecraft:mossy_stone_bricks")
    portal_z = trunk_radius+3
    for sign in (-1,1):
        x = 2+3*sign
        c.set_block(x, 0, portal_z, "minecraft:mossy_stone_bricks")
        c.fill((x,1,portal_z), (x,3,portal_z), "minecraft:stripped_birch_wood[axis=y]")
        c.set_block(x, 2, portal_z+1, m.pick("light", x, 2, portal_z))
        for step in range(3):
            x = 2+(3-step)*sign
            c.fill((x,3+step,portal_z), (x,4+step,portal_z), "minecraft:stripped_birch_wood[axis=y]")
        c.set_block(2+sign, 6, portal_z+1, _persistent_leaves(m.pick("flowering_foliage")))
    c.fill((1,6,portal_z), (3,6,portal_z), "minecraft:stripped_birch_wood[axis=x]")
    c.set_block(2, 6, portal_z+1, "minecraft:amethyst_block")

    # The central living newel is also the bearing for each tread's crossbeam.
    c.fill((-1,1,-1), (1,trunk_height,1), with_properties(m.pick("bark"), axis="y"))
    balustrade = set()
    for quarter in range(flights+1):
        sx, sz = corners[quarter%4]
        base = min(3*quarter, trunk_height)
        for wx in (2,3):
            for wz in (2,3):
                x, z = wx*sx, wz*sz
                c.set_block(x, base, z, m.pick("floor", x, base, z))
        balustrade.update((u*sx,base,v*sz) for u,v in ((2,4),(3,4),(4,4),(4,3),(4,2)))
        if quarter == flights:
            break
        nx, nz = corners[(quarter+1)%4]
        dx, dz = (nx-sx)//2, (nz-sz)//2
        for step in range(1, 4):
            y = min(trunk_height, base+step)
            balustrade.add((2*sx+dx*step if dx else 4*sx, y,
                            2*sz+dz*step if dz else 4*sz))
            for width in (2,3):
                x = (2*sx+dx*step) if dx else width*sx
                z = (2*sz+dz*step) if dz else width*sz
                bx, bz = (x, sz) if dx else (sx, z)
                c.fill((bx,y-1,bz), (x,y-1,z),
                       m.pick("timber", x, y, z, axis="z" if dx else "x"))
                state = (m.pick("wood_stair", x, y, z, half="bottom", facing=faces[dx,dz])
                         if base+step <= trunk_height else m.pick("floor", x, y, z))
                c.set_block(x, y, z, state)
        c.set_block(sx, base+2, sz, m.pick("light", sx, base+2, sz))
    balustrade.difference_update(doorways)
    for x, y, z in sorted(balustrade):
        c.set_block(x, y, z, m.pick("floor", x, y, z))
        joins = {face: str(any((x+dx, y+dy, z+dz) in balustrade
                               for dy in (-1,0,1))).lower()
                 for (dx,dz), face in faces.items()}
        c.set_block(x, y+1, z, m.pick("railing", x, y+1, z, **joins))
    # Apertures cut through the angled shell and drooping leaves. Shear off
    # bark chips and vine tips whose parent bough was cut completely through.
    loose = set(c.blocks)
    rooted = [p for p in loose if p[1] == 0]
    loose.difference_update(rooted)
    while rooted:
        x, y, z = rooted.pop()
        for p in ((x-1,y,z),(x+1,y,z),(x,y-1,z),(x,y+1,z),(x,y,z-1),(x,y,z+1)):
            if p in loose:
                loose.remove(p)
                rooted.append(p)
    for p in loose:
        del c.blocks[p]
    return c


def build_underwater_atlantis_dome(radius: int = 19, dome_height: int = 15, *,
                                  water_y: int | None = None, seed: int = 0) -> VoxelCanvas:
    """Build a dry ribbed rotunda, north gallery and enclosed surface stair.

    Finished floor blocks are at Y=1. The drum springs at Y=8 and the vault
    crowns at 8+dome_height. The stair tower is centered on (0, -radius-7)
    in plan, and the surface landing blocks are at water_y+1. Its north door
    is closed. Use (0, 2, 4) as the interior flood seed. When placing in an
    existing ocean, dewater the enclosed air or paste with air included.
    """
    _dimension("radius", radius, 12)
    _dimension("dome_height", dome_height, 8)
    crown = 8 + dome_height
    water_y = crown + 4 if water_y is None else water_y
    _dimension("water_y", water_y, crown + 1)
    rng = random.Random(seed)
    canvas = VoxelCanvas()
    put = canvas.set_block
    brick, dark, green = "prismarine_bricks", "dark_prismarine", "prismarine"
    pearl, gold, lamp = "smooth_quartz", "waxed_cut_copper", "sea_lantern"
    tower_z, deck = -radius - 7, water_y + 1
    sector = math.tau / 12

    # One connected envelope: merged column heights remove internal end walls.
    # Each abrupt height transition gets every missing vertical face, including
    # the steep lower rim of the dome and the gallery-to-tower shoulders.
    roof = {}
    for x in range(-radius, radius + 1):
        for z in range(-radius, radius + 1):
            r = math.hypot(x, z)
            if r <= radius + .24:
                roof[x, z] = 8 + round(dome_height * math.sqrt(max(0., 1 - (r / radius)**2)))
    for z in range(tower_z, -radius + 3):
        for x in range(-3, 4):
            roof[x, z] = max(roof.get((x, z), 0), 6)
    for x in range(-5, 6):
        for v in range(-5, 6):
            roof[x, tower_z + v] = deck + 6

    for (x, z), top in roof.items():
        r = math.hypot(x, z)
        a = math.atan2(z, x)
        phase = (a % sector) - sector / 2
        rib_width = abs(math.sin(phase)) * r
        tower = abs(x) <= 5 and abs(z - tower_z) <= 5
        gallery = z < -radius + 2 and abs(x) <= 3
        put(x, 0, z, dark)
        compass = abs(math.sin(4*a))
        floor = "quartz_bricks" if min(abs(x), abs(z)) <= 1 or tower or gallery else brick
        if not tower and not gallery:
            if abs(r - (radius - 3)) < .62 or abs(r - radius*.42) < .56:
                floor = gold if rib_width < 1.1 else dark
            elif r < radius * .65 and compass * r < (radius*.65-r)*.46:
                floor = pearl if math.sin(4*a) >= 0 else lamp
            elif (x-z) % 5 == 0 and r > radius*.62:
                floor = green
        put(x, 1, z, floor)
        neighbors = (roof.get((x+dx, z+dz), 0) for dx, dz in ((-1,0),(1,0),(0,-1),(0,1)))
        bottom = max(2, min(top, min(neighbors)))
        for y in range(bottom, top + 1):
            if tower:
                corner = (abs(x) >= 4 and abs(z-tower_z) >= 4)
                if y in (3, 8, deck-1, deck+5, top) or corner:
                    state = dark if y in (3, deck-1, top) else brick
                elif (abs(x) <= 2 or abs(z-tower_z) <= 2) and y % 6 != 2:
                    state = "light_blue_stained_glass"
                else:
                    state = pearl if corner else green
            elif gallery:
                state = dark if y == 6 else brick if y == 2 or z % 3 == 0 else "glass"
            elif y < 8:
                state = dark if y == 2 else brick if y == 7 or rib_width < 1.3 else "glass"
            else:
                # A pale lancet in each inter-rib bay comes to a point partway up the roof.
                u = min(1., abs(phase) / (sector / 2))
                arch_y = 9 + dome_height * .52 * u**.65
                if r < 2.1 or rib_width <= .76 or y == 8:
                    state = dark if r <= 2.1 or rib_width < .38 else brick
                elif abs(y - arch_y) < .67 and r > radius * .5:
                    state = pearl
                else:
                    state = "cyan_stained_glass" if u < .34 else "light_blue_stained_glass"
            put(x, y, z, state)

    # Twelve splayed piers carry the meridians; each outer prong leans back
    # over a small open arch. The wet floor, shell and bearings share faces.
    for i in range(12):
        angle = (i + .5) * sector
        ux, uz = math.cos(angle), math.sin(angle)
        def radial(distance, tangent, y, state):
            x, z = round(ux*distance - uz*tangent), round(uz*distance + ux*tangent)
            px, pz = round(ux*(distance-1) - uz*tangent), round(uz*(distance-1) + ux*tangent)
            # An oblique rib may intersect the shaft or gallery on smaller domes.
            # Preserve the merged pressure shell, the gallery and its stair landings.
            for xx in (x,px) if x != px and z != pz else (x,):
                if abs(xx) <= 5 and abs(z-tower_z) <= 5:
                    continue
                if abs(xx) <= 3 and z < -radius+2 and y <= 6:
                    continue
                put(xx, y, z, state)
        for y in range(0, 13):
            for d in range(-1, 6):
                web = y < 3 or d <= 0 or (d >= 3 and y <= 9) or 10 <= y + max(d, 0)//2 <= 12
                if not web or (y >= 8 and d == 5):
                    continue
                breadth = 1 if y <= 3 or d <= 0 or (d == 4 and y < 8) else 0
                for t in range(-breadth, breadth + 1):
                    state = dark if y in (0, 3, 10) else brick
                    if d >= 3 and t == 0 and y in (5, 8, 11):
                        state = lamp if y != 8 else gold
                    radial(radius+d, t, y, state)
        for y, state in ((10,dark),(11,lamp),(12,pearl),(13,"prismarine_wall")):
            radial(radius+4, 0, y, state)

    # Octagonal armillary on a dry plinth. The two hoops meet the spindle.
    for x in range(-2, 3):
        for z in range(-2, 3):
            if abs(x)+abs(z) <= 3:
                put(x, 2, z, dark if abs(x)+abs(z) > 1 else pearl)
    canvas.fill((0, 3, 0), (0, 7, 0), "quartz_pillar[axis=y]")
    for y, width in ((4,1),(5,2),(6,2),(7,1)):
        for sign in (-1, 1):
            for t in range(1 if y in (5,6) else 0, width+1):
                put(sign*t, y, 0, gold)
                put(0, y, sign*t, brick)
    put(0, 6, 0, lamp)
    put(0, 8, 0, lamp)
    # Emissive bearings at the spring illuminate the ambulatory and the open
    # armillary floor. Seats face the compass from four recessed diagonal bays.
    for sx in (-1, 1):
        for sz in (-1, 1):
            q = round((radius-3.8) / math.sqrt(2))
            canvas.fill((sx*q, 2, sz*q), (sx*q, 6, sz*q), "quartz_pillar[axis=y]")
            put(sx*q, 4, sz*q, lamp)
            facing = "south" if sz > 0 else "north"
            for n in (-1, 0, 1):
                put(sx*q+n, 2, sz*(q-2), f"dark_prismarine_stairs[facing={facing}]")
            put(sx*(q-2), 2, sz*q, rng.choice(("bookshelf","chiseled_quartz_block","cartography_table")))

    # A square helical stair has four level corner landings per circuit. All
    # other treads face uphill and rest on a lower block. The deck keeps the
    # final three treads open to provide standing and jumping headroom.
    loop = ([(i,3) for i in range(0,4)] + [(3,i) for i in range(2,-4,-1)] +
            [(i,-3) for i in range(2,-4,-1)] + [(-3,i) for i in range(-2,4)] +
            [(i,3) for i in range(-2,0)])
    directions = {(1,0):"east",(-1,0):"west",(0,1):"south",(0,-1):"north"}
    tread_y, step, recent = 1, 0, {}
    while tread_y < deck:
        x, v = loop[step % len(loop)]
        nx, nv = loop[(step+1) % len(loop)]
        corner = abs(x) == abs(v) == 3
        tread_y += int(not corner)
        facing = directions[nx-x, nv-v]
        put(x, tread_y-1, tower_z+v, brick)
        put(x, tread_y, tower_z+v, pearl if corner else f"prismarine_brick_stairs[facing={facing}]")
        recent[x, v] = tread_y
        step += 1
    for x in range(-4, 5):
        for v in range(-4, 5):
            if not deck-3 <= recent.get((x,v), -99) < deck:
                put(x, deck, tower_z+v, "quartz_bricks")
    for y in range(2, deck):
        put(0, y, tower_z, lamp if y % 5 == 0 else "quartz_pillar[axis=y]")
    for half, y in (("lower",deck+1),("upper",deck+2)):
        put(0, y, tower_z-5, f"warped_door[facing=north,half={half},hinge=left,open=false,powered=false]")
    canvas.fill((-3, deck, tower_z-8), (3, deck, tower_z-6), "prismarine_bricks")
    for sx in (-3, 3):
        put(sx, deck+1, tower_z-8, lamp)
    for y in range(deck+7, deck+11):
        span = deck+10-y
        for x in range(-span, span+1):
            for v in range(-span, span+1):
                put(x, y, tower_z+v, brick if y % 2 else dark)
    put(0, deck+11, tower_z, lamp)
    return canvas


# Nordic halls, shrines and the fjord waterfront.


def _mead_dragon(c, m, cx, end, inward, crown):
    """Carve an upturned neck, an open jaw and a swept-back ear from the ridge."""
    facing = "north" if inward == 1 else "south"
    back = "south" if inward == 1 else "north"

    def carve(u, y, role, dx=0, **properties):
        z = end + inward * u
        c.set_block(cx + dx, crown + y, z,
                    m.pick(role, cx + dx, crown + y, z, **properties))

    # The throat shares faces with the keel. A one-block gap separates the lips.
    for u, bottom, top in ((4, -1, 1), (3, 0, 3), (2, 2, 4)):
        for y in range(bottom, top + 1):
            carve(u, y, "carving")
    carve(1, 2, "carving_slab", type="top")
    carve(1, 4, "carving")
    carve(0, 4, "carving_stair", facing=back, half="bottom", shape="straight")
    carve(3, 4, "carving_stair", facing=back, half="bottom", shape="straight")
    carve(3, 5, "carving_slab", type="bottom")
    for dx, side in ((-1, "west"), (1, "east")):
        c.set_block(cx + dx, crown + 3, end + 2 * inward,
                    f"minecraft:stone_button[face=wall,facing={side},powered=false]")
        carve(3, 2, "carving_stair", dx, facing=facing, half="top", shape="straight")


def _mead_envelope(c, m, width, length, frames, roof_y, taper, seed):
    cx, cz = width // 2, length // 2
    rear = length - 5

    def lay(x, y, z, role, **props):
        c.set_block(x, y, z, m.pick(role, x, y, z, **props))

    for z in range(4, rear + 1):
        west, east = 2 + taper(z), width - 3 - taper(z)
        for x in range(west, east + 1):
            lay(x, 0, z, "foundation" if x in (west, east) or z in (4, rear) else "floor")
        for x in (west, east):
            for y in range(1, roof_y(x, z)):
                lay(x, y, z, "wall")
        if z in (4, rear):
            for x in range(west, east + 1):
                for y in range(1, roof_y(x, z)):
                    if z == 4 and abs(x - cx) <= 1 and y <= 3:
                        continue
                    lay(x, y, z, "wall")
            # A small amber lozenge sits between stepped, crossing bargeboards.
            window_y = roof_y(cx, z) - 4
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    distance = abs(dx) + abs(dy)
                    if distance <= 2:
                        lay(cx + dx, window_y + dy, z,
                            "amber_glass" if distance < 2 else "carving")
            c.fill((west, 5, z), (east, 5, z), _with_beam_axis(m.pick("beam"), "x"))
        # A clear view between the exterior posts keeps these bays inhabited.
        if any(z == (a + b) // 2 for a, b in zip(frames, frames[1:])):
            for x in (west, east):
                for dz in (0, 1):
                    lay(x, 3, z + dz, "amber_glass")

    for z in frames:
        west, east = 2 + taper(z), width - 3 - taper(z)
        for x, inward in ((west, 1), (east, -1)):
            c.fill((x, 1, z), (x, roof_y(x, z) - 1, z),
                   _with_beam_axis(m.pick("timber", x, 1, z), "y"))
            # A low knee and rising curved rib carry the purlins. Keep the
            # central three fire columns clear when a truss falls over them.
            last_y = roof_y(x, z) - 2
            for rafter_x in range(x, cx + inward, inward):
                if rafter_x == cx and abs(z - cz) <= 1:
                    break
                y = roof_y(rafter_x, z) - 2
                c.fill((rafter_x, last_y, z), (rafter_x, y, z),
                       _with_beam_axis(m.pick("beam", rafter_x, y, z), "x"))
                last_y = y
            lay(x + inward, 4, z, "carving_stair",
                facing="west" if inward == 1 else "east", half="top", shape="straight")

    for z in range(3, rear + 2):
        inset = taper(z)
        edge = z in (3, rear + 1)
        for x in range(inset, width - inset):
            y = roof_y(x, z)
            inward = 1 if x < cx else -1
            facing = "east" if inward == 1 else "west"
            if x == cx:
                if abs(z - cz) > 1:
                    c.set_block(x, y, z, _with_beam_axis(m.pick("carving", x, y, z), "z"))
                    lay(x, y + 1, z, "carving_slab", type="bottom")
                continue
            # Fill underneath each riser back to the adjacent outboard course.
            # This closes the two-block steps near the keel without a solid attic.
            outer_x = x - inward
            base_y = roof_y(outer_x, z) if inset <= outer_x < width - inset else y
            for uy in range(min(y - 1, base_y), y):
                lay(x, uy, z, "carving" if edge or x in (inset, width - inset - 1) else "roof")
            if edge:
                lay(x, y, z, "carving_stair", facing=facing, half="bottom", shape="straight")
            elif ("roof_snow" in m.roles and abs(x - cx) > 2 and (x + seed) % 4 in (0, 1)
                  and (z + x // 3 + seed) % 13 < 9):
                lay(x, y, z, "roof")
                lay(x, y + 1, z, "roof_snow")
            else:
                lay(x, y, z, "roof_stair", facing=facing, half="bottom", shape="straight")

    # Side shutters screen the wind. The narrow skylight above the fire stays
    # open down the middle, even when the snow pack uses solid shingle courses.
    for z in range(cz - 2, cz + 3):
        for dx, side in ((-1, "west"), (1, "east")):
            x = cx + dx
            for y in range(roof_y(x, z), roof_y(cx, z) + 1):
                lay(x, y, z, "carving")
            if abs(z - cz) == 2:
                lay(x, roof_y(cx, z) + 1, z, "carving")
            else:
                c.set_block(x, roof_y(cx, z) + 1, z,
                            f"minecraft:spruce_trapdoor[facing={side},half=bottom,open=true,powered=false,waterlogged=false]")
            lay(x, roof_y(cx, z) + 2, z, "carving_slab", type="bottom")
    for end, inward in ((0, 1), (length - 1, -1)):
        _mead_dragon(c, m, cx, end, inward, roof_y(cx, end + 3 * inward))


def _mead_furnish(c, m, width, length, frames, taper, seed):
    cx, cz = width // 2, length // 2
    step_z = length - 10

    def lay(x, y, z, role, **props):
        c.set_block(x, y, z, m.pick(role, x, y, z, **props))

    # Raised banquet end and a central carved high seat. Two open wings allow
    # the jarl's platform to be reached directly from either hearth passage.
    for z in range(step_z + 1, length - 5):
        for x in range(3 + taper(z), width - 3 - taper(z)):
            lay(x, 1, z, "floor")
    for x in range(cx - 3, cx + 4):
        lay(x, 1, step_z, "carving_stair", facing="south", half="bottom", shape="straight")
    chair_z = length - 7
    for dx in (-1, 0, 1):
        lay(cx + dx, 2, chair_z + 1, "carving")
        lay(cx + dx, 3, chair_z + 1, "carving")
        if dx:
            lay(cx + dx, 2, chair_z, "carving_slab", type="top")
            lay(cx + dx, 4, chair_z + 1, "carving_stair",
                facing="west" if dx == 1 else "east", half="bottom", shape="straight")
    lay(cx, 4, chair_z + 1, "shield_red")
    lay(cx, 2, chair_z, "carving_stair", facing="south", half="bottom", shape="straight")

    for z in range(cz - 2, cz + 3):
        for x in range(cx - 1, cx + 2):
            if x == cx and abs(z - cz) <= 1:
                lay(x, 0, z, "hearth_fire", lit="true", signal_fire="false", waterlogged="false")
            elif x == cx:
                # Flush end curbs keep the sunken fire visible from the portal.
                lay(x, 0, z, "masonry_slab", type="top")
            else:
                lay(x, 0, z, "hearth")
                lay(x, 1, z, "masonry_slab", type="bottom")

    for side in (-1, 1):
        x = cx + 4 * side
        for z in range(7, step_z - 1):
            if (z - 7) % 6 >= 4:
                continue
            lay(x, 1, z, "carving_slab", type="top")
            if (z - 7) % 6 in (0, 3):
                lay(x, 1, z, "carving_stair", half="top", facing="north" if (z - 7) % 6 else "south",
                    shape="straight")
                if (z - 7) % 6 == 0:
                    light = m.pick("light", x, 2, z)
                    block = parse_blockstate(light)[0]
                    if block in ("minecraft:lantern", "minecraft:soul_lantern"):
                        light = with_properties(light, hanging="false")
                    elif block == "minecraft:end_rod":
                        light = with_properties(light, facing="up")
                    c.set_block(x, 2, z, light)
                else:
                    c.set_block(x, 2, z, "minecraft:flower_pot")
            for dx in (-1, 1):
                lay(x + dx, 1, z, "carving_stair", facing="west" if dx < 0 else "east",
                    half="bottom", shape="straight")
        storage_x = cx + 4 * side
        c.set_block(storage_x, 1, 5, "minecraft:barrel[facing=north,open=false]")
        c.set_block(storage_x, 2, 5, "minecraft:barrel[facing=north,open=false]")

        # Ship shields sit in front of the standing timbers. Their 3x3
        # clipped outline and projecting stud read both in plan and elevation.
        for index, z in enumerate(frames[1:-1]):
            post_x = 2 + taper(z) if side < 0 else width - 3 - taper(z)
            face_x = post_x + side
            role = "shield_red" if (index + seed + (side == 1)) % 2 == 0 else "shield_blue"
            for dy, dz in ((-1, 0), (0, -1), (0, 1), (1, 0)):
                lay(face_x, 2 + dy, z + dz, role)
            lay(face_x, 2, z, "shield_boss")
            c.set_block(face_x + side, 2, z,
                        f"minecraft:stone_button[face=wall,facing={'west' if side < 0 else 'east'},powered=false]")


def build_nordic_mead_hall(width: int = 19, length: int = 33,
                           palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Jarl's longhouse. The full envelope is width by length, with its mouth at north.

    At (width//2, 0, 0) the apron meets exterior grade. Walk through the portal
    at z=4 and follow either side of the sunken hearth to the raised south dais.
    """
    _dimension("width", width, 17)
    _dimension("length", length, 25)
    c = VoxelCanvas()
    m = _Materials(_nordic_roles("nordic_fjord_hearth", palette), seed)
    cx, cz = width // 2, length // 2
    rear = length - 5
    n_bays = max(3, round((rear - 4) / 5))
    frames = [4 + round(i * (rear - 4) / n_bays) for i in range(n_bays + 1)]
    rise = max(6, round((width - 1) * .46))

    def taper(z):
        return int(min(z, length - 1 - z) <= 6)

    def roof_y(x, z):
        inset = taper(z)
        span = (cx if x < cx else width - 1 - cx) - inset
        course = max(0, 1 - abs(x - cx) / span)
        end_lift = max(0, 9 - min(z, length - 1 - z)) / 6
        return 5 + round(rise * course ** 1.55 + (1 + course) * end_lift ** 1.5)

    _mead_envelope(c, m, width, length, frames, roof_y, taper, seed)
    _mead_furnish(c, m, width, length, frames, taper, seed)
    # The lower entrance gable gives the huge triangular end a human scale.
    for z in range(5):
        radius = 2 if z == 0 else 3
        for x in range(cx - radius, cx + radius + 1):
            c.set_block(x, 0, z, m.pick("foundation", x, 0, z))
    for z in range(1, 4):
        for dx in range(-4, 5):
            y = 4 + (4 - abs(dx))
            x = cx + dx
            c.set_block(x, y - 1, z, m.pick("carving" if z == 1 else "roof", x, y - 1, z))
            if dx:
                c.set_block(x, y, z, m.pick("carving_stair" if z == 1 else "roof_stair", x, y, z,
                                            facing="east" if dx < 0 else "west", half="bottom", shape="straight"))
            else:
                c.set_block(x, y, z, _with_beam_axis(m.pick("carving", x, y, z), "z"))
    for dx in (-3, 3):
        x = cx + dx
        c.fill((x, 1, 1), (x, 4, 1), _with_beam_axis(m.pick("timber", x, 1, 1), "y"))
        c.set_block(x, 3, 2, _suspended_light(m.pick("light", x, 3, 2)))
    c.metadata = {"entrance": (cx, 1, 4), "approach": (cx, 1, 0),
                  "hearth": (cx, 0, cz), "smoke_opening": (cx, roof_y(cx, cz), cz),
                  "dais": (cx, 2, length - 9)}
    return c


def _stave_hip(c, m, west, east, north, south, eave, courses):
    """Lay an open collar of shingles around the rising timber wall."""
    for x in range(west, east + 1):
        for z in range(north, south + 1):
            distances = (x - west, east - x, z - north, south - z)
            course = min(distances)
            if course > courses:
                continue
            y = eave + course
            facing = ("east", "west", "south", "north")[distances.index(course)]
            c.set_block(x, y - 1, z, m.pick("trim" if course == 0 else "roof", x, y - 1, z))
            c.set_block(x, y, z, m.pick("roof_stair", x, y, z, facing=facing, half="bottom"))


def _stave_gable(c, m, west, east, north, south, eave, *, filled=True):
    """Return the ridge elevation. A second shingle closes the steep two-block risers."""
    run = (east - west) // 2
    for x in range(west, east + 1):
        d = min(x - west, east - x)
        rise = d + (d + 1) // 3
        y = eave + rise
        face = "east" if x < (west + east) / 2 else "west"
        for z in range(north, south + 1):
            verge = z in (north, south)
            for yy in range(y - 1 - int(d > 0 and d % 3 == 2), y):
                c.set_block(x, yy, z, m.pick("carving" if verge else "roof", x, yy, z))
            if d == run:
                c.set_block(x, y, z, m.pick("roof_slab", x, y, z, type="bottom"))
            else:
                c.set_block(x, y, z, m.pick("roof_stair", x, y, z, facing=face, half="bottom"))
        if filled and rise > 1:
            for gable_z in (north + 1, south - 1):
                c.fill((x, eave - 1, gable_z), (x, y - 2, gable_z),
                       m.pick("wall", x, eave, gable_z))
    return eave + run + (run + 1) // 3


def _stave_horn(c, m, cx, ridge_y, z, outward):
    """Upturned ridge end with a solid neck, projecting muzzle and swept-back ear."""
    facing = "north" if outward == -1 else "south"
    c.set_block(cx, ridge_y, z, _with_beam_axis(m.pick("beam", cx, ridge_y, z), "z"))
    tip = z + outward
    c.set_block(cx, ridge_y, tip, m.pick("carving_stair", cx, ridge_y, tip,
                                          facing=facing, half="bottom"))
    c.set_block(cx, ridge_y + 1, tip, m.pick("carving", cx, ridge_y + 1, tip))
    c.set_block(cx, ridge_y + 1, tip + outward,
                m.pick("carving_slab", cx, ridge_y + 1, tip + outward, type="top"))
    c.set_block(cx, ridge_y + 2, tip, m.pick("finial", cx, ridge_y + 2, tip))


def _stave_bays(start, end, pitch):
    count = max(1, round((end - start) / pitch))
    return [start + round(i * (end - start) / count) for i in range(count + 1)]


def _stave_sanctuary(c, m, width, length, nave_bays):
    cx = width // 2
    candle = "minecraft:candle[candles=3,lit=true,waterlogged=false]"
    for z in range(10, length - 11, 3):
        for x in (*range(6, cx - 1), *range(cx + 2, width - 6)):
            if c.get_block(x, 2, z) == "minecraft:air":
                c.set_block(x, 2, z, m.pick("carving_stair", x, 2, z,
                                             facing="north", half="bottom"))
    altar_z = length - 9
    for x in range(cx - 2, cx + 3):
        c.set_block(x, 2, altar_z, m.pick("carving", x, 2, altar_z))
        c.set_block(x, 3, altar_z, m.pick("carving_slab", x, 3, altar_z, type="top"))
    for x in (cx - 2, cx + 2):
        c.set_block(x, 4, altar_z, candle)
    c.set_block(cx, 4, altar_z, "minecraft:white_carpet")
    c.set_block(cx + 3, 2, altar_z - 1, "minecraft:lectern[facing=north,has_book=false]")
    # High chancel glazing and a timber cross terminate the processional axis.
    panel_z = length - 7
    for dx in range(-2, 3):
        for y in range(4, 8):
            if abs(dx) + abs(y - 5) <= 3:
                c.set_block(cx + dx, y, panel_z, m.pick("amber_glass", cx + dx, y, panel_z))
    c.fill((cx, 4, panel_z - 1), (cx, 8, panel_z - 1), _with_beam_axis(m.pick("beam"), "y"))
    c.fill((cx - 1, 7, panel_z - 1), (cx + 1, 7, panel_z - 1), _with_beam_axis(m.pick("beam"), "x"))
    for z in nave_bays[1:-1]:
        for x, direction in ((7, 1), (width - 8, -1)):
            c.set_block(x + direction, 6, z, m.pick("carving_slab", x, 6, z, type="top"))
            c.set_block(x + direction, 7, z, candle)
    # The ring of candles is suspended from a tie spanning the central nave.
    cz = nave_bays[len(nave_bays) // 2]
    c.fill((cx, 10, cz), (cx, 13, cz), "minecraft:chain[axis=y,waterlogged=false]")
    c.fill((cx - 2, 9, cz), (cx + 2, 9, cz), _with_beam_axis(m.pick("beam"), "x"))
    c.fill((cx, 9, cz - 1), (cx, 9, cz + 1), _with_beam_axis(m.pick("beam"), "z"))
    for x, z in ((cx - 2, cz), (cx + 2, cz), (cx, cz - 1), (cx, cz + 1)):
        c.set_block(x, 10, z, candle)


def build_nordic_stave_church(width: int = 23, length: int = 31,
                              palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """North-facing stave church with a walk-around gallery, raised nave and ridge belfry.

    The outer envelope is width × length, including the porch step and carved
    ridge ends. Enter at (width // 2, 1, 0), then walk at foot level Y=2.
    Width must be at least 21 blocks and length at least 27.
    """
    _dimension("width", width, 21)
    _dimension("length", length, 27)
    m = _Materials(_nordic_roles("glacial_stave_winter", palette), seed)
    c = VoxelCanvas()
    cx, cz = width // 2, length // 2
    north, south = 7, length - 7

    # The covered gallery and its two projecting porches share the nave sill.
    for z in range(1, length - 1):
        west, east = (1, width - 2) if 4 <= z <= length - 4 else (cx - 3, cx + 3)
        for x in range(west, east + 1):
            c.set_block(x, 0, z, m.pick("foundation", x, 0, z))
            c.set_block(x, 1, z, m.pick("carving" if x in (cx - 1, cx + 1) else "floor", x, 1, z))
    for z, facing in ((0, "south"), (length - 1, "north")):
        landing = 1 if z == 0 else length - 2
        for x in range(cx - 2, cx + 3):
            c.set_block(x, 0, z, m.pick("masonry_stair", x, 0, z, facing=facing, half="bottom"))
            c.set_block(x, 1, landing, m.pick("masonry_stair", x, 1, landing, facing=facing, half="bottom"))

    # The outer row is open between stone shoes and deep overhead brackets.
    arcade_x = _stave_bays(1, width - 2, 4)
    arcade_z = _stave_bays(4, length - 4, 4)
    for x in (1, width - 2):
        c.fill((x, 5, 4), (x, 5, length - 4), _with_beam_axis(m.pick("beam"), "z"))
        for z in arcade_z:
            c.set_block(x, 1, z, m.pick("plinth_cap", x, 1, z))
            c.fill((x, 2, z), (x, 5, z), _with_beam_axis(m.pick("timber", x, 2, z), "y"))
            for dz, face in ((-1, "south"), (1, "north")):
                if 4 < z + dz < length - 4:
                    c.set_block(x, 4, z + dz, m.pick("carving_stair", x, 4, z, facing=face, half="top"))
    for z in (4, length - 4):
        c.fill((1, 5, z), (width - 2, 5, z), _with_beam_axis(m.pick("beam"), "x"))
        for x in arcade_x[1:-1]:
            if abs(x - cx) >= 3:
                c.fill((x, 2, z), (x, 5, z), _with_beam_axis(m.pick("timber", x, 2, z), "y"))

    for z in (north, south):
        for x in range(4, width - 4):
            c.fill((x, 2, z), (x, 10, z), m.pick("wall", x, 5, z))
        c.fill((4, 9, z), (width - 5, 9, z), _with_beam_axis(m.pick("beam"), "x"))
    wall_bays = _stave_bays(north, south, 5)
    for x in (4, width - 5):
        for z in range(north, south + 1):
            c.fill((x, 2, z), (x, 10, z), m.pick("wall", x, 4, z))
        c.fill((x, 9, north), (x, 9, south), _with_beam_axis(m.pick("beam"), "z"))
        for start, end in zip(wall_bays, wall_bays[1:]):
            c.fill((x, 2, start), (x, 9, start), _with_beam_axis(m.pick("timber", x, 2, start), "y"))
            window_z = (start + end) // 2
            c.fill((x, 4, window_z), (x, 5, window_z), m.pick("amber_glass", x, 4, window_z))
        c.fill((x, 2, south), (x, 9, south), _with_beam_axis(m.pick("timber", x, 2, south), "y"))
        # Side portals let the aisle and perimeter ambulatory share a route.
        c.fill((x, 2, cz), (x, 4, cz), "minecraft:air")
    for z in (north, south):
        door = m.pick("door", cx, 2, z, facing="north" if z == north else "south")
        for y, half in ((2, "lower"), (3, "upper")):
            c.set_block(cx, y, z, with_properties(door, half=half, open="false"))
        for x in (cx - 1, cx + 1):
            c.fill((x, 2, z), (x, 5, z), m.pick("carving", x, 3, z))
        c.set_block(cx, 5, z, m.pick("amber_glass", cx, 5, z))

    _stave_hip(c, m, 0, width - 1, north - 4, south + 4, 5, 4)
    _stave_hip(c, m, 3, width - 4, north - 1, south + 1, 10, 4)
    # The four corners and intermediate staves rise unbroken through the lower roofs.
    nave_bays = _stave_bays(north + 3, south - 3, 5)
    for x in (7, width - 8):
        for z in range(nave_bays[0], nave_bays[-1] + 1):
            c.fill((x, 14, z), (x, 17, z), m.pick("wall", x, 15, z))
        for start, end in zip(nave_bays, nave_bays[1:]):
            for z in range(start + 1, end):
                c.set_block(x, 15, z, m.pick("amber_glass", x, 15, z))
        c.fill((x, 16, nave_bays[0]), (x, 16, nave_bays[-1]), _with_beam_axis(m.pick("beam"), "z"))
        for z in nave_bays:
            c.fill((x, 2, z), (x, 17, z), _with_beam_axis(m.pick("timber", x, 2, z), "y"))
            c.set_block(x, 2, z, m.pick("plinth_cap", x, 2, z))
        facing, inward = ("east", 1) if x == 7 else ("west", -1)
        for z in nave_bays[1:-1]:
            c.set_block(x + inward, 15, z, with_properties("minecraft:wall_torch", facing=facing))
    for z in nave_bays[1:-1]:
        c.fill((8, 14, z), (width - 9, 14, z), _with_beam_axis(m.pick("beam"), "x"))
    for z in (nave_bays[0], nave_bays[-1]):
        c.fill((8, 14, z), (width - 9, 17, z), m.pick("wall", cx, 15, z))
        c.fill((cx - 1, 15, z), (cx + 1, 15, z), m.pick("amber_glass", cx, 15, z))

    for face_z, outward, end in ((2, -1, north), (length - 3, 1, south)):
        for x in (cx - 3, cx + 3):
            c.fill((x, 2, face_z), (x, 5, face_z), _with_beam_axis(m.pick("timber", x, 2, face_z), "y"))
            c.fill((x, 5, face_z), (x, 5, end), _with_beam_axis(m.pick("beam"), "z"))
        c.fill((cx - 3, 5, face_z), (cx + 3, 5, face_z), _with_beam_axis(m.pick("beam"), "x"))
        for x in (cx - 2, cx + 2):
            c.set_block(x, 4, face_z, _suspended_light(m.pick("light", x, 4, face_z)))
        porch_peak = _stave_gable(c, m, cx - 4, cx + 4, min(face_z, end), max(face_z, end), 6)
        _stave_horn(c, m, cx, porch_peak, face_z, outward)
        for dx in (-1, 1):
            c.line((cx + 2 * dx, 6, face_z), (cx - dx, 9, face_z), m.pick("carving", cx, 7, face_z))
        c.set_block(cx, 7, face_z + (-outward), m.pick("amber_glass", cx, 7, face_z))

    # Transverse portals interrupt the long gallery eaves. Their posts stay
    # outside the walking lane; the short ridge dies into the higher roof.
    for outer_x, turn, facing in ((1, 3, "east"), (width - 2, 1, "west")):
        inward = 1 if facing == "east" else -1
        eave_x = outer_x + inward
        for z in range(cz - 1, cz + 2):
            c.set_block(outer_x - inward, 0, z, m.pick("masonry_stair", outer_x, 0, z, facing=facing))
            c.set_block(outer_x, 1, z, m.pick("masonry_stair", outer_x, 1, z, facing=facing))
            c.fill((outer_x, 2, z), (outer_x, 3, z), "minecraft:air")
        for z in (cz - 2, cz + 2):
            c.fill((outer_x, 2, z), (outer_x, 5, z), _with_beam_axis(m.pick("timber", outer_x, 2, z), "y"))
        c.fill((outer_x, 5, cz - 2), (outer_x, 5, cz + 2), _with_beam_axis(m.pick("beam"), "z"))
        porch = VoxelCanvas()
        porch_peak = _stave_gable(porch, m, -3, 3, 0, 4, 6)
        _stave_horn(porch, m, 0, porch_peak, 0, -1)
        porch.set_block(0, 7, 1, m.pick("amber_glass", eave_x, 7, cz))
        c.paste(porch.rotate_y(turn), (eave_x, 0, cz))

    roof_n, roof_s = nave_bays[0] - 1, nave_bays[-1] + 1
    peak = _stave_gable(c, m, 6, width - 7, roof_n, roof_s, 17)
    for z, outward in ((roof_n, -1), (roof_s, 1)):
        _stave_horn(c, m, cx, peak, z, outward)
        for dx in (-1, 1):
            c.line((cx - 2 * dx, peak - 5, z), (cx + dx, peak - 2, z),
                   m.pick("carving", cx, peak - 4, z))
    # A small open bell stage perches astride the ridge on four embedded staves.
    for x in (cx - 1, cx + 1):
        for z in (cz - 2, cz + 2):
            c.fill((x, peak - 2, z), (x, peak + 3, z), _with_beam_axis(m.pick("timber", x, peak, z), "y"))
        c.fill((x, peak + 3, cz - 2), (x, peak + 3, cz + 2), _with_beam_axis(m.pick("beam"), "z"))
    c.fill((cx - 1, peak + 3, cz), (cx + 1, peak + 3, cz), _with_beam_axis(m.pick("beam"), "x"))
    c.set_block(cx, peak + 2, cz, "minecraft:bell[attachment=ceiling,facing=north,powered=false]")
    crown = _stave_gable(c, m, cx - 2, cx + 2, cz - 3, cz + 3, peak + 4)
    for z, outward in ((cz - 3, -1), (cz + 3, 1)):
        _stave_horn(c, m, cx, crown, z, outward)
    _stave_sanctuary(c, m, width, length, nave_bays)
    return c


def _fjord_dock_supports(c, m, h, west, east, length, depth, stations):
    """Masonry shoes below individual piles, or shallow double-log floats."""
    head = length + 5
    piles = {(x, z) for z in stations for x in (west + 1, east - 1, h + 3)}
    piles.update((h + 3, z) for z in range(2, head, 5))
    piles.update((x, head) for x in (h, h + 5, h + 9, h + 14))
    if depth <= 12:
        for x, z in sorted(piles):
            c.fill((x, -depth, z), (x, min(0, 1 - depth), z),
                   m.pick("foundation", x, -depth, z))
            c.fill((x, min(1, 2 - depth), z), (x, 0, z), m.pick("timber", x, 0, z))
    else:
        # Longitudinal side floats and a broad floating head share a shallow draft.
        for x, end in ((west + 1, stations[-1]), (east - 1, stations[-1]), (h + 3, head)):
            c.fill((x, -1, 1), (x, 0, end), _with_beam_axis(m.pick("beam", x, 0, 1), "z"))
        for z in (head - 1, head + 1):
            c.fill((h, -1, z), (h + 14, 0, z), _with_beam_axis(m.pick("beam", h, 0, z), "x"))
    for x, z in sorted(piles):
        c.set_block(x, 0, z, m.pick("timber", x, 0, z))


def _fjord_shed(c, m, west, east, end, stations):
    """Open boat slip with end trusses, bracketed galleries and shingled eaves."""
    for z in stations:
        for x, inward in ((west + 1, 1), (east - 1, -1)):
            c.fill((x, 2, z), (x, 5, z), m.pick("timber", x, 2, z))
            c.set_block(x + inward, 4, z, m.pick("carving_stair", x, 4, z,
                        facing="west" if inward == 1 else "east", half="top"))
        c.fill((west, 5, z), (east, 5, z), _with_beam_axis(m.pick("beam", 0, 5, z), "x"))
        c.fill((west + 1, 0, z), (west + 2, 0, z), _with_beam_axis(m.pick("beam", west, 0, z), "x"))
        c.fill((east - 2, 0, z), (east + 1, 0, z), _with_beam_axis(m.pick("beam", east, 0, z), "x"))
    for x in (west + 1, east - 1):
        c.fill((x, 5, 1), (x, 5, end - 1), _with_beam_axis(m.pick("beam", x, 5, 1), "z"))

    for x in range(west - 1, east + 2):
        inset = min(x - west + 1, east + 1 - x)
        height = 5 + (3 * inset + 1) // 4
        slope = "east" if x <= (west + east) // 2 else "west"
        for z in range(1, end + 1):
            gable = z in (1, end)
            c.set_block(x, height - 1, z, m.pick("beam" if gable else "roof", x, height, z))
            if inset == min(1 - west, east + 1):
                c.set_block(x, height, z, _with_beam_axis(m.pick("beam", x, height, z), "z"))
                c.set_block(x, height + 1, z, m.pick("ridge", x, height + 1, z))
            else:
                c.set_block(x, height, z, m.pick("carving_stair" if gable else "roof_stair",
                            x, height, z, facing=slope))
        if inset > 1:
            for z in (stations[0], stations[-1]):
                y = height - 1
                if x % 3 == 0:
                    c.fill((x, 6, z), (x, max(6, y), z), m.pick("timber", x, 6, z))
    ridge_y = 5 + (3 * min(1 - west, east + 1) + 1) // 4
    for z in (1, end):
        # Crossed gable tips sit outside the roof and meet the ridge at their heel.
        c.fill((-1, ridge_y + 1, z), (1, ridge_y + 1, z), m.pick("carving", 0, ridge_y, z))
        for side, facing in ((-1, "east"), (1, "west")):
            c.set_block(side, ridge_y + 2, z,
                        m.pick("carving_stair", side, ridge_y + 2, z, facing=facing))
    middle = stations[len(stations) // 2]
    c.set_block(west + 2, 4, middle, _suspended_light(m.pick("light", west, 4, middle)))
    c.set_block(west + 1, 2, 4, "minecraft:barrel[facing=east]")
    c.set_block(west + 1, 2, 5, "minecraft:barrel[facing=up]")
    c.set_block(east - 2, 2, 4, "minecraft:hay_block[axis=x]")


def _fjord_ship_sail(c, m, cx, mid):
    """A braced square yard at a slight angle with a convex, scalloped cloth belly."""
    c.fill((cx, 1, mid), (cx, 13, mid), m.pick("timber", cx, 1, mid))
    c.set_block(cx, 13, mid - 1, m.pick("sail_stripe", cx, 13, mid - 1))
    c.set_block(cx, 13, mid - 2, m.pick("sail_stripe", cx, 13, mid - 2))
    cloth = {}
    for dx in range(-4, 5):
        stagger = round(dx / 4)
        yard_z = mid + stagger
        x = cx + dx
        c.set_block(x, 12, yard_z, _with_beam_axis(m.pick("beam", x, 12, yard_z), "x"))
        if dx > -4:
            c.set_block(x, 12, mid + round((dx - 1) / 4), _with_beam_axis(m.pick("beam", x, 12, yard_z), "x"))
        for y in range(6 + (abs(dx) <= 1), 12):
            wind = math.sin(math.pi * (12 - y) / 7) * (1 - (dx / 4.5) ** 2)
            z = yard_z + round(2.5 * wind)
            cloth[dx, y] = z
            role = "sail_stripe" if ((dx + 4) // 2) % 2 == 0 else "sail"
            cloth_state = m.pick(role, x, y, z)
            # Give the folded cloth face-adjacent seams at every digital bend.
            neighbor = cloth.get((dx - 1, y), z)
            c.fill((x, y, neighbor), (x, y, z), cloth_state)
    for (dx, y), z in cloth.items():
        x = cx + dx
        above = cloth.get((dx, y + 1), mid + round(dx / 4))
        role = "sail_stripe" if ((dx + 4) // 2) % 2 == 0 else "sail"
        c.fill((x, y, z), (x, y, above), m.pick(role, x, y, z))


def _fjord_drakkar(c, m, h, length):
    cx, mid = h + 10, (length + 4) // 2
    stern, bow = 3, length + 1
    gangway = mid - 3
    for z in range(stern, bow + 1):
        fraction = (z - stern) / (bow - stern)
        beam = round(3 * math.sin(math.pi * fraction) ** 0.8)
        sheer = round(2 * abs(2 * fraction - 1) ** 3)
        narrow = max(0, beam - 1)
        c.set_block(cx, sheer - 1, z, _with_beam_axis(m.pick("beam", cx, sheer - 1, z), "z"))
        c.fill((cx - narrow, sheer, z), (cx + narrow, sheer, z), m.pick("trim", cx, sheer, z))
        c.fill((cx - beam, 1 + sheer, z), (cx + beam, 1 + sheer, z), m.pick("wall", cx, 1, z))
        for sign, facing in ((-1, "west"), (1, "east")):
            x = cx + sign * beam
            crown = 2 + sheer
            is_shield = beam == 3 and z % 2 == mid % 2 and (sign == 1 or z != gangway)
            if is_shield:
                role = "shield_red" if ((z - mid) // 2) % 2 == 0 else "shield_blue"
                c.set_block(x, crown, z, m.pick(role, x, crown, z))
                c.set_block(x + sign, crown, z,
                            f"minecraft:stone_button[face=wall,facing={facing},powered=false]")
            else:
                c.set_block(x, crown, z, m.pick("carving_slab", x, crown, z))
        if beam >= 2 and z % 4 == mid % 4 and z != mid:
            c.fill((cx - beam + 1, 2, z), (cx + beam - 1, 2, z),
                   m.pick("carving_slab", cx, 2, z))

    for end, sign, facing in ((stern, -1, "north"), (bow, 1, "south")):
        c.fill((cx, 2, end), (cx, 5, end), _with_beam_axis(m.pick("beam", cx, 3, end), "y"))
        c.fill((cx, 5, end + sign), (cx, 7 if sign == 1 else 6, end + sign),
               m.pick("carving", cx, 5, end))
        y_top = 7 if sign == 1 else 6
        c.set_block(cx, y_top, end + 2 * sign,
                    m.pick("carving_stair", cx, y_top, end, facing=facing, half="top"))
        if sign == 1:
            c.set_block(cx, 8, end + sign, m.pick("carving_stair", cx, 8, end, facing="south"))
            for side, eye in ((-1, "west"), (1, "east")):
                c.set_block(cx + side, 7, end + sign,
                            f"minecraft:polished_blackstone_button[face=wall,facing={eye}]")
        # Taut forestay/backstay. Horizontal links turn down into the next course.
        last = 12
        for z in range(mid + sign, end, sign):
            y = 12 - round(7 * abs(z - mid) / abs(end - mid))
            c.set_block(cx, last, z, "minecraft:chain[axis=z]")
            if last != y:
                c.fill((cx, y, z), (cx, last - 1, z), "minecraft:chain[axis=y]")
            last = y
    _fjord_ship_sail(c, m, cx, mid)

    # Short boarding bridge and two mooring lines keep the ship attached to the quay.
    c.fill((h + 3, 1, gangway), (cx - 3, 1, gangway + 1), m.pick("floor", h, 1, gangway))
    for z in (gangway, gangway + 1):
        c.set_block(cx - 3, 2, z, m.pick("carving_stair", cx, 2, z, facing="east"))
        c.set_block(cx - 4, 2, z, "minecraft:air")
    for z in (stern + 3, bow - 3):
        beam = round(3 * math.sin(math.pi * (z - stern) / (bow - stern)) ** 0.8)
        c.fill((h + 3, 2, z), (cx - beam - 1, 2, z), "minecraft:chain[axis=x]")
        c.set_block(h + 3, 2, z, m.pick("timber", h + 3, 2, z))


def build_viking_fjord_boathouse(
    width: int = 13, length: int = 23, water_depth: int = 6,
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Build a roofed slip, L-headed quay and moored striped-sail Drakkar.

    Align shore at Z=0 and the top water block at Y=0, with +Z seaward.
    For h=width//2 the quay runs (h+1,1,0)..(h+1,1,length+5), then east to
    (h+12,1,length+5). These are deck blocks with feet at Y=2. Keep the berth
    clear within X=-h-1..h+14, Z=0..length+6. Piles reach Y=-water_depth
    through depth 12. Deeper berths use floats drawing one block below Y=0.
    """
    _dimension("width", width, 9)
    _dimension("length", length, 17)
    _dimension("water_depth", water_depth, 1)
    c = VoxelCanvas()
    m = _Materials(_nordic_roles("nordic_fjord_hearth", palette), seed)
    h = width // 2
    west, east = -h, width - 1 - h
    end = length - 3
    head = length + 5
    bays = max(2, round((end - 3) / 5))
    stations = [2 + round((end - 3) * i / bays) for i in range(bays + 1)]
    _fjord_dock_supports(c, m, h, west, east, length, water_depth, stations)
    for z in range(head + 2):
        if z <= 2:
            intervals = [(west, h + 3)]
        elif z <= end:
            intervals = [(west, west + 2), (east - 2, h + 3)]
        elif z < head - 1:
            intervals = [(h - 1, h + 3)]
        else:
            intervals = [(h - 1, h + 14)]
        for left, right in intervals:
            for x in range(left, right + 1):
                c.set_block(x, 1, z, m.pick("floor", x, 1, z))
    _fjord_shed(c, m, west, east, end, stations)
    # A low boarding step and two hay bundles leave the longitudinal walk free.
    for z in range(3, 6):
        c.set_block(h + 3, 0, z, _with_beam_axis(m.pick("beam", h + 3, 0, z), "z"))
        sill = m.pick("sill", h + 4, 0, z)
        if parse_blockstate(sill)[0].endswith("_slab"):
            sill = with_properties(sill, type="top")
        c.set_block(h + 4, 0, z, sill)
    c.set_block(h - 1, 2, end + 2, "minecraft:hay_block[axis=z]")
    c.set_block(h - 1, 2, end + 3, "minecraft:barrel[facing=east]")
    for x in range(h - 1, h + 15):
        z = head + 1
        c.set_block(x, 0, z, _with_beam_axis(m.pick("beam", x, 0, z), "x"))
        if (x - h + 1) % 5 == 0 or x == h + 14:
            c.set_block(x, 2, z, m.pick("timber", x, 2, z))
            _retaining_post_light(c, m, x, 3, z)
        else:
            c.set_block(x, 2, z, _nordic_rail(m.pick("rail", x, 2, z), "east", "west"))
    _fjord_drakkar(c, m, h, length)
    return c


def _nordic_rail(state: str, *neighbors: str) -> str:
    """Join a fence, pane or masonry rail to the adjoining guard posts."""
    block, _ = parse_blockstate(state)
    directions = ("north", "east", "south", "west")
    if block.endswith("_wall"):
        straight = set(neighbors) in ({"east", "west"}, {"north", "south"})
        arms = {side: "low" if side in neighbors else "none" for side in directions}
        return with_properties(state, up="false" if straight else "true", **arms)
    if block.endswith(("_fence", "_pane")) or block == "minecraft:iron_bars":
        return with_properties(state, **{side: str(side in neighbors).lower() for side in directions})
    return state


def build_nordic_palisade_gatehouse(
    width: int = 31, depth: int = 13, palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Twin five-block timber watches with a north-facing through road and patrol gallery.

    The y=0 road runs through x=width//2 for the full depth. The gallery floor
    is at y=7. Both rear ladders face south at z=depth//2+3. Their x coordinates
    are (width-1)//2-7 and its reflection across the road. Patrol either way
    between them on z=depth//2±1. Palisade ends meet adjoining walls at z=depth//2.
    """
    _dimension("width", width, 25)
    _dimension("depth", depth, 11)
    m = _Materials(_nordic_roles("nordic_fjord_hearth", palette), seed)
    c = VoxelCanvas()
    mid = depth // 2
    left = (width - 1) // 2 - 7
    right = width - 1 - left
    front, back = mid - 2, mid + 2
    deck = 7

    def place(role, x, y, z, **properties):
        c.set_block(x, y, z, m.pick(role, x, y, z, **properties))

    def beam(x, y, z, axis):
        c.set_block(x, y, z, _with_beam_axis(m.pick("beam", x, y, z), axis))

    def rail(x, z, *neighbors):
        c.set_block(x, deck + 1, z, _nordic_rail(m.pick("rail", x, deck + 1, z), *neighbors))

    # A continuous cobbled threshold turns into the rear guard apron.
    for z in range(depth):
        apron = z >= back + 1
        for x in range(left if apron else left + 3, right + 1 if apron else right - 2):
            place("foundation", x, 0, z)

    for cx, inward in ((left, 1), (right, -1)):
        inner = cx + 2 * inward
        outer = cx - 2 * inward
        for x in range(cx - 3, cx + 4):
            for z in range(front - 1, back + 2):
                dx, dz = abs(x - cx), abs(z - mid)
                if dx + dz > 5:
                    continue
                place("foundation", x, 0, z)
                if max(dx, dz) == 3:
                    if (x == inner + inward and z == mid) or (x == cx and z == back + 1):
                        continue
                    facing = ("east" if x < cx else "west") if dx == 3 else (
                        "south" if z < mid else "north")
                    place("masonry_stair", x, 1, z, facing=facing, half="bottom", shape="straight")
                elif max(dx, dz) == 2:
                    if x == inner and z == mid:
                        continue
                    place("plinth_cap", x, 1, z)

        # Set the front boarding back from the posts to make a recessed slit.
        # The doorway faces the road; the rear post backs every ladder rung.
        for x in range(cx - 2, cx + 3):
            for z in range(front, back + 1):
                dx, dz = abs(x - cx), abs(z - mid)
                if dx == 2 and dz == 2:
                    for y in range(2, deck + 4):
                        beam(x, y, z, "y")
                elif dx == 2 or z in (front + 1, back):
                    for y in range(1, deck - 1):
                        if x == inner and z == mid and y <= 2:
                            continue
                        if x == cx and z == front + 1 and y in (4, 5):
                            continue
                        place("wall", x, y, z)
        for y in range(1, deck + 1):
            beam(cx, y, back, "y")
            c.set_block(cx, y, back + 1, "ladder[facing=south,waterlogged=false]")
        for y in (3, deck - 1, deck + 4):
            for x in range(cx - 2, cx + 3):
                for z in (front, back):
                    beam(x, y, z, "x")
            for z in range(front + 1, back):
                for x in (cx - 2, cx + 2):
                    beam(x, y, z, "z")
        c.set_block(cx - inward, 1, mid + 1, "barrel[facing=north,open=false]")
        place("carving_stair", cx - inward, 1, mid, facing="north", half="bottom", shape="straight")
        for x in range(cx - 2, cx + 3):
            for z in range(front, back + 1):
                place("floor", x, deck, z)
        for z in range(front + 1, back):
            rail(outer, z, "north", "south")
        for x in range(cx - 1, cx + 2):
            rail(x, front, "east", "west")
            if x != cx:
                rail(x, back, "east" if x > cx else "west")

        # Stave roof with bark-edged gables, a raised ridge and turned end horns.
        for x in range(cx - 3, cx + 4):
            course = 3 - abs(x - cx)
            y = deck + 4 + course
            facing = "east" if x < cx else "west"
            for z in range(front - 1, back + 2):
                if x == cx:
                    beam(x, y, z, "z")
                    place("roof_slab", x, y + 1, z, type="bottom")
                else:
                    gable = z in (front - 1, back + 1)
                    place("carving_stair" if gable else "roof_stair", x, y, z,
                          facing=facing, half="bottom", shape="straight")
                if course > 0:
                    place("roof", x, y - 1, z)
        for z, facing in ((front - 2, "south"), (back + 2, "north")):
            beam(cx, deck + 7, z, "z")
            place("carving_stair", cx, deck + 8, z, facing=facing, half="bottom", shape="straight")
            place("finial", cx, deck + 9, z)
        c.set_block(cx, deck + 3, front, _suspended_light(m.pick("light", cx, deck + 3, front)))
        beam(outer, deck, front - 1, "z")
        for y in (deck - 1, deck - 2):
            place("shield_red" if inward > 0 else "shield_blue", outer, y, front - 1)

        # Cut stakes continue outwards from each watch. A full-width log steps
        # down to a stripped neck and a narrow tip; two girts tie the back faces.
        for offset in range(1, left - 1):
            x = outer - inward * offset
            shoulder = (4, 3, 4, 5, 3)[(offset - 1) % 5]
            place("foundation", x, 0, mid)
            for y in range(1, shoulder + 1):
                beam(x, y, mid, "y")
            place("timber", x, shoulder + 1, mid)
            place("finial", x, shoulder + 2, mid)
            for y in (2, 3):
                beam(x, y, mid + 1, "x")

        # The fire is clear of the roof. A concealed hay core sustains the
        # high smoke signal even after Minecraft updates its blockstate.
        bx, bz = cx - inward, front - 2
        place("foundation", bx, 0, bz)
        c.set_block(bx, 1, bz, "hay_block[axis=y]")
        for dx, dz, facing in ((-1, 0, "east"), (1, 0, "west"),
                               (0, -1, "south"), (0, 1, "north")):
            place("foundation", bx + dx, 0, bz + dz)
            place("masonry_stair", bx + dx, 1, bz + dz,
                  facing=facing, half="bottom", shape="straight")
        c.set_block(bx, 2, bz, "campfire[facing=north,lit=true,signal_fire=true,waterlogged=false]")

    # Paired girders carry the span. Corbels rise in three steps at each
    # bearing, while the middle of the threshold keeps five full blocks clear.
    for x in range(left + 3, right - 2):
        for z in range(front, back + 1):
            place("floor", x, deck, z)
        for z in (front, back):
            beam(x, deck - 1, z, "x")
            rail(x, z, "east", "west")
            reach = min(x - left - 2, right - 2 - x)
            if reach <= 3:
                for y in range(deck - 4 + reach, deck - 1):
                    beam(x, y, z, "x")
                facing = "west" if x < width // 2 else "east"
                place("carving_stair", x, deck - 5 + reach, z,
                      facing=facing, half="top", shape="straight")
    for z in range(front - 1, back + 2):
        beam(width // 2, deck - 1, z, "z")
    return c


def _nordic_sod_level(x: int, width: int) -> int:
    run = min(x, width - 1 - x)
    return 4 + (3 * run + 2) // 4


def _nordic_sod_roof(c, m, width, length, seed):
    """Plank soffit, continuous earth backing, living sod and windblown drifts."""
    mid = width // 2
    winter = WeatheringPalette(seed + 283, scale=3.4)
    for x in range(width):
        y = _nordic_sod_level(x, width)
        for z in range(1, length):
            end = z in (1, length - 1)
            margin = x in (0, width - 1)
            if end:
                direction = "east" if x < mid else "west"
                c.set_block(x, y - 1, z, m.pick("roof_stair", x, y, z,
                                                 facing=direction, half="top"))
                c.set_block(x, y, z, _with_beam_axis(m.pick("beam", x, y, z), "z"))
                c.set_block(x, y + 1, z, m.pick("carving_slab", x, y + 1, z))
            elif margin:
                c.set_block(x, y - 1, z, m.pick("roof_slab", x, y - 1, z, type="top"))
                c.set_block(x, y, z, _with_beam_axis(m.pick("beam", x, y, z), "z"))
            else:
                c.set_block(x, y - 2, z, m.pick("roof", x, y - 2, z))
                c.set_block(x, y - 1, z, "minecraft:rooted_dirt")
                wind = winter.noise(x, 2, z)
                lee = 0.16 if x > mid else 0
                drift = wind + lee + 0.11 * math.cos((z - length // 2) * 0.48)
                sod = m.pick("turf", x, y, z)
                if drift > 0.70 and sod.split("[")[0] == "minecraft:grass_block":
                    sod = with_properties(sod, snowy="true")
                c.set_block(x, y, z, sod)
                if drift > 0.70:
                    layers = min(4, 1 + int((drift - 0.7) * 10))
                    c.set_block(x, y + 1, z, with_properties(m.pick("snow_layer"), layers=str(layers)))
                elif wind < 0.42:
                    c.set_block(x, y + 1, z, "minecraft:moss_carpet")


def _nordic_sod_gable(c, m, width, length, front):
    mid = width // 2
    wall_z, rake_z, outward = (3, 1, -1) if front else (length - 3, length - 1, 1)
    porch_z = wall_z + outward
    crown = _nordic_sod_level(mid, width)
    for x in range(2, width - 2):
        top = _nordic_sod_level(x, width) - 2
        for y in range(1, top + 1):
            role = "foundation" if y == 1 else "wall" if y < 4 else "upper_wall"
            c.set_block(x, y, wall_z, m.pick(role, x, y, wall_z))
        if abs(x - mid) == 2 or x in (2, width - 3):
            c.fill((x, 2, wall_z), (x, top, wall_z), m.pick("timber", x, 2, wall_z))
        if abs(x - mid) == 2:
            c.set_block(x, 1, porch_z, m.pick("plinth_cap", x, 1, porch_z))
            c.fill((x, 2, porch_z), (x, 4, porch_z), m.pick("timber", x, 2, porch_z))
    c.fill((mid - 2, 4, porch_z), (mid + 2, 4, porch_z),
           _with_beam_axis(m.pick("beam", mid, 4, porch_z), "x"))
    if front:
        c.fill((mid - 1, 1, wall_z), (mid + 1, 3, wall_z), "minecraft:air")
        for side, hinge in ((-1, "left"), (1, "right")):
            x = mid + side
            for y, half in ((1, "lower"), (2, "upper")):
                c.set_block(x, y, wall_z, m.pick("door", x, y, wall_z, facing="north",
                                                 open="true", hinge=hinge, half=half))
            c.set_block(x, 3, wall_z, m.pick("carving_stair", x, 3, wall_z,
                                             facing="west" if side == -1 else "east", half="top"))
        c.set_block(mid - 2, 3, rake_z, _suspended_light(m.pick("light", mid - 2, 3, rake_z)))
        c.set_block(mid - 2, 4, rake_z, m.pick("carving_slab", type="bottom"))
    else:
        c.fill((mid - 1, 2, wall_z), (mid + 1, 3, wall_z), m.pick("amber_glass"))
        c.fill((mid - 1, 1, porch_z), (mid + 1, 1, porch_z), m.pick("sill"))
    for x in (mid - 1, mid + 1):
        if _nordic_sod_level(x, width) - 2 >= 5:
            c.set_block(x, 5, wall_z, m.pick("amber_glass"))
            c.set_block(x, 5, porch_z, m.pick("rail"))
    c.fill((mid, 5, wall_z), (mid, crown - 2, wall_z), m.pick("timber"))
    # A dark through-tenon crosses the lighter fork. The noses turn out
    # toward the eaves, with daylight below the projecting last stair.
    c.fill((mid, crown, rake_z), (mid, crown + 1, rake_z),
           _with_beam_axis(m.pick("beam"), "z"))
    for sign, facing in ((-1, "west"), (1, "east")):
        cheek, nose = mid + sign, mid + 2 * sign
        c.set_block(cheek, crown + 1, rake_z, m.pick("carving_stair", facing=facing))
        c.set_block(cheek, crown + 2, rake_z, m.pick("carving_stair", facing=facing, half="top"))
        c.set_block(nose, crown + 2, rake_z, m.pick("carving"))
        c.set_block(nose, crown + 3, rake_z, m.pick("carving_stair", facing=facing))
        c.set_block(mid + 3 * sign, crown + 3, rake_z,
                    m.pick("carving_slab", type="bottom"))


def _nordic_sod_bays(c, m, width, length, smithy):
    front, rear = 3, length - 3
    bays = max(2, (rear - front + 2) // 4)
    posts = [front + round(i * (rear - front) / bays) for i in range(bays + 1)]
    for x, sign, facing in ((2, -1, "west"), (width - 3, 1, "east")):
        outside = x + sign
        for z in range(front, rear + 1):
            c.set_block(x, 1, z, m.pick("foundation", x, 1, z))
            c.fill((x, 2, z), (x, 3, z), m.pick("wall", x, 2, z))
            c.set_block(x, 4, z, _with_beam_axis(m.pick("beam", x, 4, z), "z"))
        for z in posts:
            c.fill((x, 2, z), (x, 4, z), m.pick("timber", x, 2, z))
            c.set_block(outside, 0, z, m.pick("foundation", outside, 0, z))
            c.set_block(outside, 1, z, m.pick("masonry_stair", x, 1, z,
                                              facing="east" if sign < 0 else "west"))
            c.set_block(outside, 3, z, m.pick("carving_stair", x, 3, z,
                                              half="top", facing=facing))
            c.set_block(outside, 4, z, _with_beam_axis(m.pick("beam", x, 4, z), "x"))
        for start, end in zip(posts, posts[1:]):
            z = (start + end) // 2
            service_hatch = smithy and sign == 1 and start == posts[0]
            glass = "minecraft:air" if service_hatch else m.pick("amber_glass")
            c.set_block(x, 2, z, glass)
            c.set_block(x, 3, z, glass)
            c.set_block(outside, 1, z, m.pick("sill"))
            if end - start >= 4:
                c.set_block(x, 2, z + 1, glass)
                c.set_block(outside, 1, z + 1, m.pick("sill"))
                c.set_block(outside, 3, z + 1, m.pick("shutter", facing=facing, open="true"))
    for z in posts[1:-1]:
        c.fill((2, 4, z), (width - 3, 4, z), _with_beam_axis(m.pick("beam", 2, 4, z), "x"))
        for x in (3, width - 4):
            c.set_block(x, 3, z, m.pick("carving_stair", x, 3, z, half="top",
                                        facing="west" if x == 3 else "east"))


def _nordic_sod_hearth(c, m, width, length, smithy):
    x, z = width - 4, length // 2 + 1
    roof = _nordic_sod_level(x, width)
    c.fill((x, 0, z - 1), (x + 1, 0, z + 1), m.pick("hearth"))
    c.fill((x + 1, 1, z - 1), (x + 1, 4, z + 1), m.pick("hearth"))
    for jamb in (z - 1, z + 1):
        c.set_block(x, 1, jamb, m.pick("hearth", x, 1, jamb))
        c.set_block(x, 2, jamb, m.pick("masonry_stair", x, 2, jamb, facing="east", half="top"))
        c.set_block(x - 1, 3, jamb, m.pick("masonry_stair", x, 3, jamb, facing="east", half="top"))
    fire = m.pick("hearth_fire", x, 1, z)
    if parse_blockstate(fire)[0] in {"minecraft:campfire", "minecraft:soul_campfire"}:
        if smithy:
            c.set_block(x, 0, z, "minecraft:hay_block[axis=y]")
        fire = with_properties(fire, facing="west", lit="true", signal_fire=str(smithy).lower())
    c.set_block(x, 1, z, fire)
    # The bore passes through the roof deck, earth backing and winter cover.
    # Corbel the hood around that opening and leave the coping open to sky.
    c.fill((x, 2, z), (x, roof + 4, z), "minecraft:air")
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            if dx == dz == 0:
                continue
            sx, sz = x + dx, z + dz
            for y in range(4, roof + 3):
                c.set_block(sx, y, sz, m.pick("hearth", sx, y, sz))
            c.set_block(sx, roof + 3, sz, m.pick("masonry_slab", sx, roof + 3, sz))
    if smithy:
        c.set_block(x, 1, z - 2, "minecraft:blast_furnace[facing=west,lit=true]")


def build_nordic_turf_house(width: int = 13, length: int = 19, smithy: bool = True,
                            palette: PaletteSpec | None = None, seed: int = 0) -> VoxelCanvas:
    """Low sod cottage or smithy. North entrance at (width//2, 1, 0), deck at y=0."""
    _dimension("width", width, 11)
    _dimension("length", length, 15)
    if type(smithy) is not bool:
        raise ValueError("smithy must be a boolean")
    c = VoxelCanvas()
    m = _Materials(_nordic_roles("nordic_fjord_hearth", palette), seed)
    mid = width // 2
    for x in range(2, width - 2):
        for z in range(2, length - 2):
            role = "foundation" if x in (2, width - 3) or z in (2, length - 3) else "floor"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))
    for x in range(mid - 2, mid + 3):
        for z in range(3):
            c.set_block(x, 0, z, m.pick("plinth_cap", x, 0, z))
    _nordic_sod_roof(c, m, width, length, seed)
    _nordic_sod_bays(c, m, width, length, smithy)
    _nordic_sod_gable(c, m, width, length, front=True)
    _nordic_sod_gable(c, m, width, length, front=False)
    _nordic_sod_hearth(c, m, width, length, smithy)
    c.set_block(3, 1, length - 4, "minecraft:barrel[facing=north,open=false]")
    if smithy:
        c.set_block(3, 1, 5, "minecraft:smithing_table")
        c.set_block(3, 1, 6, "minecraft:grindstone[face=floor,facing=east]")
        c.set_block(width - 4, 1, 4, "minecraft:anvil[facing=north]")
        c.set_block(width - 4, 1, 5, "minecraft:water_cauldron[level=3]")
        c.set_block(3, 1, length - 5, "minecraft:crafting_table")
        c.set_block(width - 4, 1, length - 4, "minecraft:barrel[facing=west,open=false]")
    else:
        for dz, part in ((0, "foot"), (1, "head")):
            c.set_block(3, 1, length - 6 + dz, f"minecraft:red_bed[facing=south,occupied=false,part={part}]")
        c.set_block(3, 1, 5, m.pick("carving_stair", facing="north"))
        c.set_block(3, 1, 6, m.pick("rail"))
        c.set_block(3, 2, 6, m.pick("carving_slab"))
        c.set_block(3, 1, 7, m.pick("carving_stair", facing="south"))
        c.set_block(width - 4, 1, 5, "minecraft:crafting_table")
        c.set_block(width - 4, 1, length - 4, "minecraft:barrel[facing=west,open=false]")
    # A rear wall sconce lights the sleeping / storage end below the ties.
    c.set_block(mid, 4, length - 4, m.pick("carving_slab", type="bottom"))
    c.set_block(mid, 3, length - 4, _suspended_light(m.pick("light", mid, 3, length - 4)))
    return c


def _norse_standing_stone(c: VoxelCanvas, m: _Materials, x: int, z: int,
                          sideways: bool, crown: tuple[int, ...], glyph: tuple[str, ...]) -> None:
    """Cut one inscription through both skins down to its continuous mineral seam."""
    half = len(crown) // 2
    marks = {(column - len(row) // 2, 2 + row_y)
             for row_y, row in enumerate(reversed(glyph))
             for column, cell in enumerate(row) if cell == "#"}
    for index, height in enumerate(crown):
        u = index - half
        for v in (-1, 0, 1):
            xx, zz = (x + v, z + u) if sideways else (x + u, z + v)
            # Rough sockets, independent of snow depth at the edge of the clearing.
            c.set_block(xx, 0, zz, m.pick("foundation", xx, 0, zz))
            top = height - int(v != 0 and abs(u) == half)
            for y in range(1, top + 1):
                if (u, y) in marks:
                    if v == 0:
                        c.set_block(xx, y, zz, m.pick("ice", xx, y, zz))
                    continue
                if y == 1:
                    state = m.pick("foundation", xx, y, zz)
                elif abs(u) == half:
                    state = "basalt[axis=y]"
                elif y == top and v == 0:
                    state = "deepslate[axis=x]" if sideways else "deepslate[axis=z]"
                else:
                    state = "polished_basalt[axis=y]" if (u + half) % 2 else "smooth_basalt"
                c.set_block(xx, y, zz, state)
            if (u, top) not in marks and (v == 0 or u % 2 == 0):
                c.set_block(xx, top + 1, zz, m.pick("snow_layer", xx, top, zz))


def _norse_snow_spruce(c: VoxelCanvas, rng: random.Random, x: int, z: int, height: int,
                       radius: int, ring: int, snow: str) -> None:
    """Stagger the tips of successive whorls and lay drifts on exposed needles."""
    leaves = "spruce_leaves[persistent=true,distance=1]"
    c.fill((x, 1, z), (x, height - 1, z), "spruce_log[axis=y]")
    needles = set()
    directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
    for tier, y in enumerate(range(3, height - 1, 3)):
        reach = min(3, max(1, (height - y + 1) // 3))
        for i, (dx, dz) in enumerate(directions):
            length = max(1, reach - int((i + tier) % 4 == 1))
            turn = rng.choice((-1, 1))
            for step in range(1, length + 1):
                xx, zz = x + step * dx, z + step * dz
                needles.add((xx, y, zz))
                if step < length:
                    needles.add((xx - dz * turn, y, zz + dx * turn))
                    if step == 1:
                        needles.add((xx, y + 1, zz))
                elif length >= 2:
                    needles.add((xx, y - 1, zz))
    for dx, dz in directions:
        needles.add((x + dx, height - 1, z + dz))
    needles.update(((x, height, z), (x, height + 1, z)))
    visible = set()
    for xx, y, zz in sorted(needles):
        if not (0 <= xx <= 2 * radius and 0 <= zz <= 2 * radius):
            continue
        # Keep the front of each carved stone open even at the smallest radius.
        if math.hypot(xx - radius, zz - radius) < ring + 1 and (xx, zz) != (x, z):
            continue
        if c.get_block(xx, y, zz) == "minecraft:air":
            c.set_block(xx, y, zz, leaves)
            visible.add((xx, y, zz))
    for xx, y, zz in sorted(visible):
        if c.get_block(xx, y + 1, zz) == "minecraft:air" and (
                (xx, zz) == (x, z) or rng.randrange(4) != 0):
            c.set_block(xx, y + 1, zz, snow)


def build_norse_runestone_sanctum(radius: int = 11, palette: PaletteSpec | None = None,
                                  seed: int = 0) -> VoxelCanvas:
    """Seven glacier-cut stones around a soul brazier, with a north-facing approach.

    The floor is at Y=0. Enter at (radius, 1, 0) and circle the brazier on the
    level square three blocks from its centre. Radius is at least nine blocks.
    """
    _dimension("radius", radius, 9)
    m = _Materials(_nordic_roles("glacial_stave_winter", palette), seed)
    rng = random.Random(seed)
    c = VoxelCanvas()
    ring = max(7, radius - 3)
    tree_x, tree_z = round(radius * .74), round(radius * .72)
    trees = ((-tree_x, tree_z, 12), (tree_x, tree_z + 1, 10),
             (-min(radius - 1, tree_x + 1), -round(radius * .5), 7))
    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            x, z = radius + dx, radius + dz
            distance = math.hypot(dx, dz)
            angle = math.atan2(dz, dx)
            bank = radius + .48 * math.sin(5 * angle) + .35 * math.sin(3 * angle + .6)
            under_tree = any((dx - tx) ** 2 + (dz - tz) ** 2 <= 6 for tx, tz, _ in trees)
            entry = abs(dx) <= 2 and dz < 0
            if distance > bank and not (under_tree or entry):
                continue
            if under_tree:
                floor = "podzol"
            elif (entry and abs(dx) == 2) or abs(distance - (ring - 2)) < .5:
                floor = "polished_deepslate"
            elif distance < ring - 1 or entry:
                floor = m.pick("foundation", x, 0, z)
            else:
                floor = "coarse_dirt" if rng.randrange(5) == 0 else "snow_block"
            c.set_block(x, 0, z, floor)
            if distance >= ring and not entry and rng.randrange(3) == 0:
                c.set_block(x, 1, z, m.pick("snow_layer", x, 1, z))

    # The front stones are low enough to let the taller rear oath stone read
    # on entry. Each crown has its own broken contour and each stave a new cut.
    gate_x, gate_z = round(.63 * ring), -round(.84 * ring)
    back_x, back_z = round(.78 * ring), round(.66 * ring)
    stones = (
        (-gate_x, gate_z, False, (3, 6, 7, 6, 4), ("#..", "##.", ".#.", ".#.")),
        (gate_x, gate_z, False, (4, 6, 6, 5, 3), ("..#", ".##", ".#.", ".#.")),
        (-ring, -1, True, (3, 6, 8, 7, 5), ("..#", ".##", ".#.", "##.", ".#.")),
        (ring, 0, True, (5, 8, 8, 7, 3), ("#..", "##.", ".#.", ".##", "..#")),
        (-back_x, back_z, False, (5, 8, 9, 8, 4), ("..#", ".##", "##.", ".#.", ".##", ".#.")),
        (back_x, back_z, False, (4, 7, 8, 8, 5), ("#..", "##.", ".##", "..#", ".##", ".#.")),
        (0, ring, False, (4, 8, 10, 11, 10, 8, 5),
         ("..#..", "#.#.#", "#####", "..#..", "..##.", "..#..", "..#..")),
    )
    for dx, dz, sideways, crown, glyph in stones:
        _norse_standing_stone(c, m, radius + dx, radius + dz, sideways, crown, glyph)

    # A low chamfered foot, an ice lens at each compass point, and a raised
    # iron-dark lip leave room for a complete two-block-high ambulatory.
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            x, z = radius + dx, radius + dz
            if abs(dx) + abs(dz) <= 3:
                c.set_block(x, 1, z, "deepslate_tiles")
            if abs(dx) <= 1 and abs(dz) <= 1:
                c.set_block(x, 2, z, "blue_ice" if abs(dx) + abs(dz) == 1 else "polished_blackstone")
    for dx, dz, facing in ((1, 0, "east"), (-1, 0, "west"),
                            (0, -1, "north"), (0, 1, "south")):
        lip = "polished_blackstone_slab[type=bottom]" if dz < 0 else f"polished_blackstone_stairs[facing={facing}]"
        c.set_block(radius + dx, 3, radius + dz, lip)
    c.set_block(radius, 3, radius, "soul_campfire[facing=north,lit=true]")
    for dx, dz, height in trees:
        _norse_snow_spruce(c, rng, radius + dx, radius + dz, height, radius, ring,
                           m.pick("snow_layer", dx, height, dz))
    return c


# Architectural staircases


def _stair_palette(style: str, palette: PaletteSpec | None) -> dict:
    """Use the architectural style's masonry, timber and light fittings."""
    if style not in _CARVING_PRESETS:
        raise ValueError(f"Unknown architectural stair style {style!r}")
    if style.startswith("elven"):
        # Filter both the Rivendell base and borrowed materials by block and shape.
        return _harbor_materials("elven", palette, 0).roles
    return _carving_materials(style, palette, 0).roles


def _stair_footing_beds(dest, feet, foundation_y):
    """Survey the full depth per column when the chosen datum passes through air."""
    if __package__:
        from .validator import _architecture_shape
    else:
        from validator import _architecture_shape
    module_base = min(y for y, _ in feet.values())
    host_base = min((y for _, y, _ in dest.blocks), default=module_base)
    beds = {}
    probe = {}
    for (x, z), (toe, _) in feet.items():
        limit = toe - 1 if dest.blocks else toe
        if foundation_y is not None:
            limit = min(foundation_y, limit)
            if _architecture_shape(dest.blocks.get((x, limit, z))) == "full":
                beds[x, z] = limit
                continue
        probe[x, z] = limit
    if probe:
        for (x, y, z), state in dest.blocks.items():
            column = x, z
            limit = probe.get(column)
            if limit is not None and y <= limit and _architecture_shape(state) == "full":
                beds[column] = min(y, beds.get(column, y))
        for column, limit in probe.items():
            beds.setdefault(column, min(host_base, limit))
    return beds


def paste_architectural_staircase(
    dest: VoxelCanvas, stair: VoxelCanvas, offset: tuple[int, int, int] = (0, 0, 0), *,
    foundation_y: int | None = None, turns: int = 0,
) -> dict:
    """Carve a stair's swept volume, seat its lowest bearings, then place its blocks.

    Offset and the returned supports, named ports and ordered routes use host block
    coordinates. Positive quarter turns follow VoxelCanvas.rotate_y. foundation_y
    is a surveyed solid bearing elevation, inclusive. Where it crosses air, or
    when omitted, survey the full depth of that host column. A column outside the
    terrain receives a plinth to the host base. Preserve existing solid rock and
    the open passage between stacked flights. The result records world-space
    stair_footings as (x,z) -> (bed_y,toe_y) for subsequent section checks.
    """
    if dest is stair:
        raise ValueError("The staircase and destination must be separate canvases")
    if type(turns) is not int or (foundation_y is not None and type(foundation_y) is not int):
        raise ValueError("turns and a supplied foundation_y must be integers")
    if len(offset) != 3 or any(type(value) is not int for value in offset):
        raise ValueError("offset must contain three integer block coordinates")
    ox, oy, oz = offset
    turns %= 4

    def world(pos):
        x, y, z = pos
        if turns == 1:
            x, z = -z, x
        elif turns == 2:
            x, z = -x, -z
        elif turns == 3:
            x, z = z, -x
        return x + ox, y + oy, z + oz

    supports = {world(point) for point in stair.stair_supports}
    if not supports:
        raise ValueError("A staircase must declare its walkable supports")
    route = [world(point) for point in stair.stair_route]
    ports = {name: world(point) for name, point in stair.stair_ports.items()}
    routes = {name: [world(point) for point in path] for name, path in
              getattr(stair, "stair_routes", {"main": stair.stair_route}).items()}
    envelope = {(x, y + step, z) for x, y, z in supports for step in range(1, 5)}
    envelope.update(world(point) for point in getattr(stair, "stair_clearance", ()))
    module = stair.rotate_y(turns) if turns else stair
    feet = {}
    for (x, y, z), state in module.blocks.items():
        column = x + ox, z + oz
        height = y + oy
        if column not in feet or height < feet[column][0]:
            feet[column] = height, state
    # Plan all placement metadata before modifying the host. Each footing follows
    # its own lowest course, rather than a single rectangular footprint.
    if __package__:
        from .validator import _architecture_shape, _stair_bearing
    else:
        from validator import _architecture_shape, _stair_bearing
    beds = _stair_footing_beds(dest, feet, foundation_y)
    for point in envelope:
        dest.blocks.pop(point, None)
    count = 0
    footings = {}
    for (x, z), (bottom, state) in feet.items():
        if not _stair_bearing(state):
            continue
        bed = beds[x, z]
        if any((x, y, z) in envelope for y in range(bed, bottom)):
            # A bridge over a declared open shaft bears laterally into its piers.
            continue
        footings[x, z] = bed, bottom
        # A slab may cap a pier, but a stack of top slabs has a half-block
        # gap at every course. The buried footing itself uses full masonry.
        core = state if _architecture_shape(state) == "full" else "minecraft:stone_bricks"
        for y in range(bed, bottom):
            point = x, y, z
            if _architecture_shape(dest.blocks.get(point)) != "full":
                dest.set_block(x, y, z, core)
                count += 1
    dest.paste(module, offset)
    if not hasattr(dest, "stair_foundations"):
        dest.stair_foundations = {}
    dest.stair_foundations.update({p: footings[p[0], p[2]] for p in supports
                                  if (p[0], p[2]) in footings})
    return {"stair_supports": supports, "stair_ports": ports, "stair_route": route,
            "stair_routes": routes, "stair_footings": footings, "seated_blocks": count}


def _turn_flights(rise: int, flight_rise: int) -> list[int]:
    """Balance the flights so no leftover one- or two-step flight precedes a landing."""
    _dimension("rise", rise, 8)
    if type(flight_rise) is not int or not 4 <= flight_rise <= 6:
        raise ValueError("flight_rise must be an integer from 4 to 6")
    least = max(2, (rise + 5) // 6)
    count = max(least, min(rise // 4, (rise + flight_rise // 2) // flight_rise))
    base, extra = divmod(rise, count)
    return [base + int(index < extra) for index in range(count)]


def _turn_rows(flights: list[int], start_y: int, landing_depth: int) -> list[tuple[int, bool]]:
    rows = []
    y = start_y
    for index, height in enumerate(flights):
        if index:
            rows.extend([(y, False)] * landing_depth)
        for _ in range(height):
            y += 1
            rows.append((y, True))
    return rows


def _turn_balustrade(c: VoxelCanvas, m: _Materials, deck: dict, mouths: set,
                     lamps: set, clearance: set, timber: bool) -> None:
    """Seat each parapet to grade. Add the corner block between perpendicular sides."""
    neighbours = {"west": (-1, 0), "east": (1, 0), "north": (0, -1), "south": (0, 1)}
    rim = {}
    for x, z in deck:
        for dx, dz in neighbours.values():
            key = x + dx, z + dz
            if key not in deck and key not in mouths:
                rim[key] = max(rim.get(key, 0), deck[x, z][0])
    corners = {}
    for (x, z), (y, _, _) in deck.items():
        for dx in (-1, 1):
            for dz in (-1, 1):
                key = x + dx, z + dz
                if (key not in deck and key not in mouths and key not in rim and
                        (x + dx, z) in rim and (x, z + dz) in rim):
                    corners[key] = y
    rim.update(corners)
    for (x, z), floor in rim.items():
        for y in range(-1, floor + 1):
            if y == floor:
                role = "trim"
            elif y < 2 or timber:
                role = "foundation"
            elif (x, z) in lamps:
                role = "upper_wall"
            else:
                role = "wall"
            c.set_block(x, y, z, m.pick(role, x, y, z))
        clearance.update((x, floor + dy, z) for dy in range(1, 5))
        if (x, z) in lamps:
            if timber:
                post = _with_beam_axis(m.pick("timber", x, floor + 1, z), "y")
                c.fill((x, floor + 1, z), (x, floor + 2, z), post)
            else:
                c.set_block(x, floor + 1, z, m.pick("accent", x, floor + 1, z))
                c.set_block(x, floor + 2, z, m.pick("masonry_wall", x, floor + 2, z, up="true"))
            _retaining_post_light(c, m, x, floor + 3, z)
        else:
            attached, detached = ("true", "false") if timber else ("low", "none")
            arms = {side: attached if rim.get((x + dx, z + dz), -1) >= floor else detached
                    for side, (dx, dz) in neighbours.items()}
            if timber:
                guard = m.pick("railing", x, floor + 1, z, **arms)
            else:
                guard = m.pick("masonry_wall", x, floor + 1, z, up="true", **arms)
            c.set_block(x, floor + 1, z, guard)


def _turn_staircase(width: int, rise: int, flight_rise: int, landing_depth: int,
                    switchback: bool, style: str, palette: PaletteSpec | None, seed: int) -> VoxelCanvas:
    _dimension("width", width, 3)
    _dimension("landing_depth", landing_depth, 2)
    flights = _turn_flights(rise, flight_rise)
    split = (len(flights) + 1) // 2
    half_y = sum(flights[:split])
    lower = [(0, False)] * landing_depth + _turn_rows(flights[:split], 0, landing_depth)
    upper = _turn_rows(flights[split:], half_y, landing_depth) + [(rise, False)] * landing_depth
    mid = (width - 1) // 2
    turn_z = len(lower)
    gap = max(3, width // 2 + 1)
    upper_x = width + gap
    turn_depth = max(width, landing_depth) if switchback else width
    turn_width = upper_x + width if switchback else width
    cross_z = turn_z + (turn_depth - 1) // 2
    deck, route, lamps = {}, [], set()

    def flight(rows: list[tuple[int, bool]], facing: str) -> None:
        for index, (y, is_stair) in enumerate(rows):
            # Paired standards mark just one row of each level platform.
            prior_flat = index > 0 and not rows[index - 1][1]
            for lane in range(-1, width + 1):
                if facing == "south":
                    x, z = lane, index
                elif facing == "north":
                    x, z = upper_x + lane, turn_z - 1 - index
                else:
                    x, z = width + index, turn_z + lane
                if lane in (-1, width):
                    if not is_stair and not prior_flat:
                        lamps.add((x, z))
                    continue
                role = "trim" if lane in (0, width - 1) else "plinth_cap"
                deck[x, z] = (y, facing if is_stair else "", role)
                if lane == mid:
                    route.append((x, y, z))

    flight(lower, "south")
    for x in range(turn_width):
        for dz in range(turn_depth):
            # Pave a lozenge at each direction change. Its stones lie flush with the floor.
            distance = abs(x - mid) + abs(turn_z + dz - cross_z)
            if switchback:
                distance = min(distance, abs(x - upper_x - mid) + abs(turn_z + dz - cross_z))
            role = "accent" if distance == max(1, mid - 1) else "plinth_cap"
            deck[x, turn_z + dz] = half_y, "", role
    route.extend((mid, half_y, z) for z in range(turn_z, cross_z + 1))
    last_turn_x = upper_x + mid if switchback else width - 1
    route.extend((x, half_y, cross_z) for x in range(mid + 1, last_turn_x + 1))
    if switchback:
        route.extend((last_turn_x, half_y, z) for z in range(cross_z - 1, turn_z - 1, -1))
    flight(upper, "north" if switchback else "east")
    lamps.update({(-1, turn_z + turn_depth), (turn_width - 1, turn_z + turn_depth)})

    # Leave both docking faces completely open, including the corners outside their jambs.
    mouths = {(x, -1) for x in range(-1, width + 1)}
    end_x, _, end_z = route[-1]
    if switchback:
        mouths.update((x, end_z - 1) for x in range(upper_x - 1, upper_x + width + 1))
    else:
        mouths.update((end_x + 1, z) for z in range(turn_z - 1, turn_z + width + 1))
    m = _Materials(_stair_palette(style, palette), seed)
    timber = not switchback and style.startswith("medieval")
    if timber:
        m.roles.setdefault("railing", {"minecraft:spruce_fence": 1})
    tread_role = "wood_stair" if timber else "masonry_stair"
    c = VoxelCanvas()
    for (x, z), (y, facing, role) in deck.items():
        c.fill((x, -1, z), (x, y - 1, z), m.pick("foundation", x, -1, z))
        if facing:
            state = m.pick(tread_role, x, y, z, facing=facing, half="bottom", shape="straight",
                           waterlogged="false")
        else:
            face = "floor" if timber and role == "plinth_cap" else role
            state = m.pick(face, x, y, z)
        c.set_block(x, y, z, state)
    clearance = set()
    _turn_balustrade(c, m, deck, mouths, lamps, clearance, timber)
    if switchback:
        # A paved slot between the independently retained arms remains open on a hillside.
        for x in range(width + 1, upper_x - 1):
            for z in range(max(0, end_z), turn_z):
                c.set_block(x, -1, z, m.pick("foundation", x, -1, z))
                c.set_block(x, 0, z, m.pick("trim", x, 0, z))
                clearance.update((x, y, z) for y in range(1, rise + 5))
    c.stair_supports = {(x, y, z) for (x, z), (y, _, _) in deck.items()}
    c.stair_route = route
    c.stair_ports = {"entry": route[0], "exit": route[-1]}
    c.stair_clearance = clearance
    return c


def build_l_turn_staircase(
    width: int = 7, rise: int = 10, *, flight_rise: int = 5, landing_depth: int = 3,
    style: str = "gothic", palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Climb south then east through a width-square landing. Both thresholds are flat.

    The medieval styles use wooden treads, boarded landings, timber newels
    and fence rails above a solid masonry bed. Width counts clear lanes. The
    entrance spans X=0..width-1 at Z=0, Y=0. At larger rises each arm gets
    intermediate landings so every flight rises 4–6 blocks. stair_ports gives
    the entrance and exit center floor blocks for connecting host paths.
    """
    return _turn_staircase(width, rise, flight_rise, landing_depth, False, style, palette, seed)


def build_u_switchback_staircase(
    width: int = 7, rise: int = 10, *, flight_rise: int = 5, landing_depth: int = 3,
    style: str = "gothic", palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Climb south and return north around a paved open well on two retained arms.

    The entrance spans X=0..width-1 at Z=0, Y=0. The return arm starts at
    X=width+max(3,width//2+1). The turn is at least one clear flight width
    deep. The top threshold's Z depends on the distribution of 4–6-block
    flights. Read its center floor block from stair_ports["exit"].
    """
    return _turn_staircase(width, rise, flight_rise, landing_depth, True, style, palette, seed)


def _imperial_axial_gallery(c, m, level, rear, half, elven, clearance):
    """A three-deep passable arch, a backlit quatrefoil and two carved buttresses."""
    pale = "smooth_quartz" if elven else "smooth_sandstone"
    pale_stair = pale + "_stairs"
    dark = "dark_prismarine" if elven else "red_nether_bricks"
    glass = "cyan_stained_glass" if elven else "red_stained_glass"
    face = rear - 1
    for x in range(-half, half + 1):
        d = abs(x)
        crown = level + max(4, 12 - d)
        # A thick diaphragm holds the oculus. Walk under its centered vault.
        head = level + (7 if d == 0 else 6) if d <= 1 else level + 1
        for z in range(rear - 3, rear):
            for y in range(0, crown):
                if level < y < head:
                    clearance.add((x, y, z))
                elif y != level or d > 1:
                    role = "foundation" if y < level - 1 else "wall"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
            c.set_block(x, crown, z, pale)
        if d <= 1:
            c.set_block(x, head, face, pale if d == 0 else with_properties(
                pale_stair, facing="west" if x < 0 else "east", half="top"))
        if 2 <= d <= 3:
            for y in range(level + 1, level + 6):
                state = m.pick("masonry_wall", x, y, face, up="true") if d == 2 else dark
                c.set_block(x, y, face, state)
            c.set_block(x, level + 1, face, pale)
            c.set_block(x, level + 5, face, pale)
            c.set_block(x, level + 6, face, with_properties(
                pale_stair, facing="west" if x < 0 else "east", half="top"))
        if d == half - 1:
            for y in range(level + 1, crown + 2):
                c.set_block(x, y, face, pale if y in (level + 1, crown, crown + 1) else dark)
            c.set_block(x, crown + 2, face, m.pick("masonry_wall", x, crown, face, up="true"))
            c.set_block(x, crown + 3, face, with_properties(pale + "_slab", type="bottom"))
        c.set_block(x, crown + 1, face - 1, with_properties(pale + "_slab", type="bottom"))

    cy = level + 8
    for x in range(-2, 3):
        for dy in range(-2, 3):
            r = abs(x) + abs(dy)
            if r > 2:
                continue
            state = pale if r == 2 else (glass if r == 1 else "yellow_stained_glass")
            c.set_block(x, cy + dy, face, state)
            if r <= 1:
                c.set_block(x, cy + dy, face - 1, "glowstone")
                c.set_block(x, cy + dy, face - 2, glass)


def _imperial_wing_portal(c, m, x, zc, half, level, elven, clearance):
    """A transverse arcade with paired responds, an open arch and projecting caps."""
    cream = "smooth_quartz" if elven else "smooth_sandstone"
    dark = "dark_prismarine" if elven else "polished_blackstone_bricks"
    for dz in range(-half - 1, half + 2):
        z = zc + dz
        side = abs(dz) == half + 1
        outward = "north" if dz < 0 else "south"
        spring = level + 5 + min(2, half - abs(dz) + 1)
        for dx in (-1, 0, 1):
            if side:
                for dy in range(1, 7):
                    state = cream if dy in (1, 5) else m.pick("masonry_wall", x+dx, dy, z, up="true")
                    c.set_block(x + dx, level + dy, z, state)
                c.set_block(x + dx, level + 6, z, dark)
            else:
                clearance.update((x + dx, y, z) for y in range(level + 1, spring))
                state = cream if dz == 0 else with_properties(cream + "_stairs", facing=outward, half="top")
                c.set_block(x + dx, spring, z, state)
                c.set_block(x + dx, spring + 1, z, dark)
            if dx == 0:
                top = level + 7 if side else spring + 2
                c.set_block(x, top, z, with_properties(cream + "_slab", type="bottom"))
        if side:
            c.set_block(x, level + 7, z, m.pick("accent", x, level + 7, z))
            c.set_block(x, level + 8, z, m.pick("masonry_wall", x, level + 8, z, up="true"))


def build_grand_imperial_staircase(
    width: int = 9, flight_rise: int = 5, *, landing_depth: int = 7, wing_width: int = 5,
    style: str = "gothic", palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Northbound ceremonial stair splitting west/east above a broad, level landing.

    Widths and landing depth are odd dimensions. The landing is at least seven
    rows deep to leave three-block aisles around its crystal pedestal. Each flight
    rises 4–6 blocks. The entrance is (0,0,0). The two exits sit at Y=2*flight_rise.
    Behind the stair landing a third, level gallery passes through the rose portal.
    """
    _dimension("width", width, 7)
    _dimension("wing_width", wing_width, 3)
    _dimension("landing_depth", landing_depth, wing_width + 2)
    if not all(n % 2 for n in (width, wing_width, landing_depth)) or wing_width >= width:
        raise ValueError("width, wing_width and landing_depth must be odd; wing_width must be narrower than width")
    if type(flight_rise) is not int or not 4 <= flight_rise <= 6:
        raise ValueError("flight_rise must be an integer from 4 to 6")
    m = _Materials(_stair_palette(style, palette), seed)
    c = VoxelCanvas()
    r, h, wh = flight_rise, width // 2, wing_width // 2
    landing_half = h + 2
    front = -r - 2
    rear = front - max(7, landing_depth) + 1
    zc = (front + rear) // 2
    exit_x = landing_half + r + 5
    elven = style.startswith("elven")
    runner = "dark_prismarine" if elven else "red_nether_bricks"
    runner_stair = "dark_prismarine_stairs" if elven else "red_nether_brick_stairs"
    cream = "smooth_quartz" if elven else "smooth_sandstone"
    clearance = set()
    floors = {}

    for z in range(0, front, -1):
        level = max(0, -z - 1)
        for x in range(-h, h + 1):
            floors[x, z] = (level, "north" if level else None, abs(x))
    for x in range(-landing_half, landing_half + 1):
        for z in range(rear, front + 1):
            # Quartered inlay at the fork joins the runner of each stair.
            band = min(abs(x), abs(z - zc))
            if max(abs(x), abs(z - zc)) <= 2:
                band = 2 if abs(x) + abs(z - zc) in (0, 2) else 0
            floors[x, z] = (r, None, band)
    for x in (-1, 0, 1):
        for z in range(rear - 3, rear):
            floors[x, z] = (r, None, abs(x))
    for sign, direction in ((-1, "west"), (1, "east")):
        for d in range(1, r + 6):
            x = sign * (landing_half + d)
            for dz in range(-wh, wh + 1):
                floors[x, zc + dz] = (r + min(d, r), direction if d <= r else None, abs(dz))

    # Store the exposed edges before fitting the guards. The opens at the
    # thresholds leave their whole width available for continuation.
    edges = {}
    for (x, z), (y, facing, band) in floors.items():
        if y > 0:
            c.fill((x, 0, z), (x, y - 1, z), m.pick("foundation", x, 0, z))
        if facing:
            state = runner_stair if band <= 1 else (cream + "_stairs" if band == 2 else m.pick("masonry_stair", x, y, z))
            state = with_properties(state, facing=facing, half="bottom", shape="straight")
        else:
            state = runner if band <= 1 else (cream if band == 2 else m.pick("plinth_cap", x, y, z))
        c.set_block(x, y, z, state)
        for dx, dz in ((-1,0), (1,0), (0,-1), (0,1)):
            nx, nz = x + dx, z + dz
            if (nx, nz) in floors or nz > 0 or abs(nx) > exit_x or nz < rear:
                continue
            if (nx, nz) not in edges or y > edges[nx, nz][0]:
                edges[nx, nz] = (y, facing)

    post_pairs = {(sx * (h + 1), 0) for sx in (-1, 1)}
    for sx in (-1, 1):
        for sz in (-1, 1):
            for d in (landing_half + 1, exit_x):
                post_pairs.add((sx * d, zc + sz * (wh + 1)))
    for (x, z), (y, facing) in edges.items():
        for below in range(y):
            c.set_block(x, below, z, m.pick("foundation" if below < 2 else "wall", x, below, z))
        c.set_block(x, y, z, cream)
        if (x, z) in post_pairs:
            c.set_block(x, y + 1, z, m.pick("accent", x, y, z))
            c.set_block(x, y + 2, z, "ochre_froglight" if elven else "lantern[hanging=false]")
        elif facing:
            c.set_block(x, y + 1, z, with_properties(cream + "_stairs", facing=facing, half="bottom"))
        else:
            arms = [name for dx, dz, name in ((-1,0,"west"), (1,0,"east"), (0,-1,"north"), (0,1,"south"))
                    if (x + dx, z + dz) in edges]
            c.set_block(x, y + 1, z, _nordic_rail(m.pick("masonry_wall", x, y, z), *arms))

    # The wing faces expose deep, dark arches between solid piers. Each
    # pocket stays in the cheek wall, outside the solid load path of a tread.
    for sign in (-1, 1):
        for side in (-1, 1):
            z = zc + side * (wh + 1)
            for dx in range(1, r + 5):
                x = sign * (landing_half + dx)
                pier = (dx - 1) % 5
                if pier == 0:
                    continue
                head = min(edges[x, z][0] - 1, 3 + min(pier, 5 - pier))
                for y in range(2, head):
                    c.set_block(x, y, z, "air")
                    clearance.add((x, y, z))
                voussoir = cream if pier in (2, 3) else with_properties(
                    cream + "_stairs", facing="west" if (pier == 1) == (sign > 0) else "east", half="top")
                c.set_block(x, head, z, voussoir)
        _imperial_wing_portal(c, m, sign * (exit_x - 2), zc, wh, 2*r, elven, clearance)
    _imperial_axial_gallery(c, m, r, rear, landing_half, elven, clearance)
    # The central medallion carries a foot, a recessed shaft and a luminous
    # capital. Its natural crystal sits on a full upper face. Keep the entire
    # surrounding inlay flush so the fork and the axial gallery share its aisles.
    c.set_block(0, r + 1, zc, "chiseled_quartz_block" if elven else "chiseled_sandstone")
    c.set_block(0, r + 2, zc, m.pick("masonry_wall", 0, r + 2, zc, up="true",
                north="none", south="none", east="none", west="none"))
    c.set_block(0, r + 3, zc, "pearlescent_froglight[axis=y]" if elven else "ochre_froglight[axis=y]")
    c.set_block(0, r + 4, zc, "amethyst_cluster[facing=up,waterlogged=false]")
    clearance.update((0, y, zc) for y in range(r + 5, r + 9))
    for x, z in [(x, z) for x, y, z in c.blocks if y == 0]:
        c.set_block(x, -1, z, m.pick("foundation", x, -1, z))

    fork_z = zc + 2
    trunk = [(0, floors[0, z][0], z) for z in range(0, fork_z - 1, -1)]
    c.stair_routes = {}
    for name, sign in (("left", -1), ("right", 1)):
        turn = [(sign, r, fork_z), (2 * sign, r, fork_z), (2 * sign, r, zc + 1)]
        wing = [(sign * d, floors[sign * d, zc][0], zc) for d in range(2, exit_x + 1)]
        c.stair_routes[name] = trunk + turn + wing
    c.stair_route = c.stair_routes["left"]
    c.stair_ports = {"entry": trunk[0], "left": (-exit_x, 2*r, zc), "right": (exit_x, 2*r, zc)}
    c.stair_supports = {(x, data[0], z) for (x, z), data in floors.items() if (x, z) != (0, zc)}
    c.stair_clearance = clearance - c.blocks.keys()
    return c


def build_curved_hillside_stairway(
    width: int = 7, rise: int = 15, length: int = 45, *, bend: int = 6,
    landing_every: int = 5, downhill_side: Literal["east", "west", "both"] = "east",
    style: str = "medieval",
    palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Rise along +Z on an S-curve between floor blocks (0,0,0) and (0,rise,length-1).

    Width measures the clear treads between curbs. Negative bend mirrors the
    contour. Select the exposed flank in local coordinates before rotating the
    module. Paste with paste_architectural_staircase to fit existing ground.
    """
    _dimension("width", width, 3)
    _dimension("rise", rise, 1)
    _dimension("length", length, 7)
    if type(bend) is not int:
        raise ValueError("bend must be an integer")
    if type(landing_every) is not int or not 4 <= landing_every <= 6:
        raise ValueError("landing_every must be 4, 5 or 6")
    if downhill_side not in {"east", "west", "both"}:
        raise ValueError("downhill_side must be 'east', 'west' or 'both'")

    # Balance the flights where possible, so e.g. 16 blocks become 5/6/5
    # rather than three full flights followed by a single riser.
    flights = max(1, round(rise / landing_every))
    if rise >= 8:
        flights = max(math.ceil(rise / 6), min(rise // 4, flights))
    stops = ({landing_every} if rise == 7 else
             {round(i * rise / flights) for i in range(1, flights)})
    spare = length - (6 + rise + 4 * len(stops))
    if spare < 0:
        raise ValueError("length must allow a row per rise, both aprons and four rows per landing")
    centers = [round(bend * math.sin(math.tau * z / (length - 1))) for z in range(length)]
    if any(abs(b - a) > width // 2 for a, b in zip(centers, centers[1:])):
        raise ValueError("length is too short for the selected bend and clear width")

    # Each row records support Y, whether it is a rising tread, and belvedere
    # flare. Flat rows are full blocks: each stair's high half meets its paving.
    rows = [(0, False, 0)] * 3
    stations = {1}
    for level in range(1, rise + 1):
        rows.append((level, True, 0))
        flats = level * spare // rise - (level - 1) * spare // rise
        rows.extend([(level, False, 0)] * flats)
        if level in stops:
            stations.add(len(rows) + 1)
            rows.extend((level, False, flare) for flare in (1, 2, 2, 1))
    rows.extend([(rise, False, 0)] * 3)
    stations.add(length - 2)

    m = _Materials(_stair_palette(style, palette), seed)
    supplied = load_palette(palette) if isinstance(palette, str) else palette
    elven = style.startswith("elven")
    use_palette_lamp = any(weight > 0 and (not elven or _harbor_elven_state("light", state))
                           for state, weight in (supplied or {}).get("light", {}).items())
    c = VoxelCanvas()
    c.stair_supports = set()
    c.stair_route = []
    c.stair_ports = {"entry": (0, 0, 0), "exit": (0, rise, length - 1)}
    c.stair_clearance = set()
    left, right = (width - 1) // 2, width // 2

    for z, ((level, rising, flare), center) in enumerate(zip(rows, centers)):
        xmin, xmax = center - left - flare, center + right + flare
        for x in range(xmin, xmax + 1):
            c.set_block(x, level - 1, z, m.pick("foundation", x, level - 1, z))
            if rising:
                state = m.pick("masonry_stair", x, level, z, facing="south",
                               half="bottom", shape="straight", waterlogged="false")
            else:
                # Longitudinal stone margins frame a lozenge in each belvedere.
                margin = x in (xmin, xmax)
                inlay = flare and abs(x - center) == flare - 1
                role = "accent" if inlay else ("foundation" if margin else "plinth_cap")
                state = m.pick(role, x, level, z)
            c.set_block(x, level, z, state)
            c.stair_supports.add((x, level, z))

        # A battered cheek follows each edge. Its pilasters reach farther into
        # the slope at their foot; small recessed bays remain visible below the coping.
        for sign, edge in ((-1, xmin - 1), (1, xmax + 1)):
            station = z in stations
            pier = station or z % 7 in (2, 3)
            for y in range(level - 3, level + 1):
                role = "plinth_cap" if y == level else "foundation"
                c.set_block(edge, y, z, m.pick(role, edge, y, z))
            c.set_block(edge, level + 1, z,
                        m.pick("masonry_slab", edge, level + 1, z, type="bottom"))
            if pier:
                shoulder = edge + sign
                for y in range(level - 3, level):
                    c.set_block(shoulder, y, z, m.pick("foundation", shoulder, y, z))
                c.set_block(shoulder, level, z,
                            m.pick("masonry_stair", shoulder, level, z,
                                   facing="east" if sign < 0 else "west", half="bottom",
                                   shape="straight", waterlogged="false"))
                toe = shoulder + sign
                c.set_block(toe, level - 3, z, m.pick("foundation", toe, level - 3, z))
                c.set_block(toe, level - 2, z,
                            m.pick("masonry_slab", toe, level - 2, z, type="bottom"))
            # Excavate the cheek at cut banks to keep the coping and fixtures visible.
            c.stair_clearance.update((edge, y, z) for y in range(level + 1, level + 5))
            if station:
                c.set_block(edge, level + 1, z, m.pick("plinth_cap", edge, level + 1, z))
                c.set_block(edge, level + 2, z, m.pick("masonry_wall", edge, level + 2, z))
                if use_palette_lamp:
                    lamp = m.pick("light", edge, level + 3, z)
                else:
                    lamp = "minecraft:ochre_froglight" if elven else "minecraft:lantern"
                if parse_blockstate(lamp)[0] in ("minecraft:lantern", "minecraft:soul_lantern"):
                    lamp = with_properties(lamp, hanging="false", waterlogged="false")
                c.set_block(edge, level + 3, z, lamp)
                if parse_blockstate(lamp)[0].removeprefix("minecraft:") in _ELVEN_LIGHTS - {"end_rod"}:
                    c.set_block(edge, level + 4, z,
                                m.pick("masonry_slab", edge, level + 4, z, type="bottom"))

        c.stair_route.append((center, level, z))
        if z + 1 < length:
            # Make the lateral adjustment on this row, then enter every riser
            # through its south-facing stair's low (north) side.
            dx = centers[z + 1] - center
            sign = 1 if dx > 0 else -1
            c.stair_route.extend((center + sign * i, level, z) for i in range(1, abs(dx) + 1))

    # A diagonal string of walls has diagonal holes in Minecraft. Jog along the
    # outside of the narrower row to meet the next edge face-to-face. Landings
    # can flare more than one cell; all elbows remain outside their clear floor.
    for side, sign, radius in (("west", -1, left), ("east", 1, right)):
        if downhill_side not in (side, "both"):
            continue
        edges = [center + sign * (radius + flare + 1)
                 for center, (_, _, flare) in zip(centers, rows)]
        guard = {(edge, z) for z, edge in enumerate(edges)}
        for z, (prev, edge) in enumerate(zip(edges, edges[1:]), 1):
            elbow_z = z - 1 if sign * (edge - prev) > 0 else z
            guard.update((x, elbow_z) for x in range(min(prev, edge), max(prev, edge) + 1))
        for x, z in sorted(guard):
            y = rows[z][0]
            if x != edges[z]:
                for yy in range(y - 2, y + 1):
                    c.set_block(x, yy, z, m.pick("foundation", x, yy, z))
                c.stair_clearance.update((x, yy, z) for yy in range(y + 1, y + 5))
            if z in stations and x == edges[z]:
                continue  # The full plinth of this lamp is a balustrade newel.
            arms = {face: "low" if (x + dx, z + dz) in guard else "none"
                    for face, dx, dz in (("north", 0, -1), ("south", 0, 1),
                                         ("west", -1, 0), ("east", 1, 0))}
            straight = ((arms["north"] == arms["south"] == "low" and
                         arms["east"] == arms["west"] == "none") or
                        (arms["east"] == arms["west"] == "low" and
                         arms["north"] == arms["south"] == "none"))
            c.set_block(x, y + 1, z, m.pick("masonry_wall", x, y + 1, z, **arms,
                                            up="false" if straight else "true", waterlogged="false"))
    return c


def _stair_quarter(x: int, z: int, turn: int) -> tuple[int, int]:
    """Rotate the southeast start and its northbound flight around the open well."""
    return ((x, z), (z, -x), (-x, -z), (-z, x))[turn % 4]


def _spiral_stair_cage(c, m, radius, edge, rise):
    """Ashlar drum with bonded corner piers, battered feet and an open crown."""
    for side in range(4):
        for t in range(-edge, edge + 1):
            x, z = _stair_quarter(t, edge, side)
            for y in range(rise + 6):
                role = "foundation" if y < 2 else "wall"
                if y in (2, rise + 4):
                    role = "trim"
                c.set_block(x, y, z, m.pick(role, x, y, z))
            c.set_block(x, rise + 6, z, m.pick("masonry_slab", x, rise + 6, z, type="bottom"))
            if abs(t) not in (edge, radius - 1):
                continue
            # The buttress's two-block toe recedes to a shaft above the plinth.
            for depth in (1, 2):
                x, z = _stair_quarter(t, edge + depth, side)
                top = rise + 6 if depth == 1 else 2
                for y in range(-1, top + 1):
                    role = "foundation" if y < 2 else "upper_wall"
                    if y in (2, rise + 3, rise + 5):
                        role = "accent"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
                if depth == 1:
                    c.set_block(x, top + 1, z, m.pick("masonry_wall", x, top + 1, z, up="true"))
                    c.set_block(x, top + 2, z, m.pick("masonry_slab", x, top + 2, z, type="bottom"))


def _spiral_stair_lancet(c, m, side, edge, center, sill, clearance):
    """Three lights at a stair's eye level, framed by a stepped pointed hood."""
    for offset in range(-2, 3):
        t = center + offset
        head = sill + 5 - abs(offset)
        for depth in (0, 1):
            x, z = _stair_quarter(t, edge + depth, side)
            for y in range(sill, head + 1):
                frame = y in (sill, head) or abs(offset) == 2
                if frame:
                    role = "accent" if offset == 0 and y == head else "trim"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
                else:
                    c.set_block(x, y, z, "minecraft:air")
                    clearance.add((x, y, z))


def _spiral_stair_portal(c, m, edge, radius, width, sign, side, deck, clearance):
    """A full-width vestibule with jambs, voussoirs and a raised central key."""
    for lane in range(-1, width + 1):
        t = sign * (radius + lane)
        inset = min(lane, width - 1 - lane)
        head = deck + 5 + min(2, max(0, inset))
        for depth in (0, 1, 2):
            x, z = _stair_quarter(t, edge + depth, side)
            if inset < 0:
                for y in range(-1, head + 1):
                    role = "accent" if y in (deck + 1, deck + 4) else "trim"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
                continue
            for y in range(deck + 1, head):
                c.set_block(x, y, z, "minecraft:air")
                clearance.add((x, y, z))
            role = "accent" if inset == (width - 1) // 2 else "trim"
            c.set_block(x, head, z, m.pick(role, x, head, z))
            if depth != 1:
                c.set_block(x, head + 1, z, m.pick("masonry_slab", x, head + 1, z, type="bottom"))


def build_spiral_stone_staircase(
    radius: int = 6, rise: int = 16, *, width: int = 3, flight_rise: int = 4,
    style: str = "gothic", palette: PaletteSpec | None = None, seed: int = 0,
) -> VoxelCanvas:
    """Wind stone flights around a skylit square well, with full-width corner landings.

    Radius measures from the origin to the innermost tread. Start on the south
    face, climb north, west, south, east in sequence and exit through the wall
    in the last flight's direction. Each flight climbs 4–6 blocks, so total rise
    must be 4–6 or at least 8. Supports in
    stair_ports, stair_route and stair_supports are floor block coordinates.
    The default port floors are (7,0,11) and (11,16,7). Paste using
    paste_architectural_staircase to clear the shaft and seat the outer piers.
    """
    _dimension("radius", radius, 4)
    _dimension("width", width, 3)
    _dimension("rise", rise, 4)
    if type(flight_rise) is not int or not 4 <= flight_rise <= 6:
        raise ValueError("flight_rise must be an integer from 4 to 6")
    if rise == 7:
        raise ValueError("rise must be 4–6 or at least 8 for landings every 4–6 blocks")
    flights = [rise] if rise <= 6 else _turn_flights(rise, flight_rise)
    m = _Materials(_stair_palette(style, palette), seed)
    c = VoxelCanvas()
    center = radius + (width - 1) // 2
    edge = radius + width
    run = 2 * radius - 1
    clearance, guard = set(), set()
    surfaces, route, landings = {}, [], []
    windows = {}
    centers = (-(radius // 2), radius // 2) if radius >= 6 else (0,)
    for x in range(-edge, edge + 1):
        for z in range(-edge, edge + 1):
            c.set_block(x, -1, z, m.pick("foundation", x, -1, z))
            mosaic = abs(x) + abs(z) in (0, radius - 2) and max(abs(x), abs(z)) < radius - 1
            c.set_block(x, 0, z, m.pick("accent" if mosaic else "floor", x, 0, z))
    _spiral_stair_cage(c, m, radius, edge, rise)

    def surface(x, y, z, facing=None):
        surfaces.setdefault((x, z), {})[y] = facing

    def station(x, y, z, side):
        px, pz = _stair_quarter(x, z, side)
        route.append((px, y, pz))

    for z in range(edge + 2, center - 1, -1):
        station(center, 0, z, 0)
    floor = 0
    for turn in range(len(flights) + 1):
        cx, cz = _stair_quarter(center, center, turn)
        landings.append((cx, floor, cz))
        for x in range(radius, edge):
            for z in range(radius, edge):
                px, pz = _stair_quarter(x, z, turn)
                surface(px, floor, pz)
        if turn == len(flights):
            break
        climb = flights[turn]
        facing = ("north", "west", "south", "east")[turn % 4]
        def height(z):
            row = min(run, max(0, radius - z))
            return floor + (row * climb + run // 2) // run
        # Lancets follow the ascent. For a tall coil each return gets new windows.
        for window in centers:
            windows.setdefault(((turn + 1) % 4, -window), []).append(height(window) + 1)
        for z in range(center - 1, -center - 1, -1):
            y = height(z)
            station(center, y, z, turn)
            if abs(z) >= radius:
                continue
            for x in range(radius, edge):
                px, pz = _stair_quarter(x, z, turn)
                surface(px, y, pz, facing if y > height(z + 1) else None)
            px, pz = _stair_quarter(radius - 1, z, turn)
            guard.add((px, y, pz))
        floor += climb
    last = len(flights) - 1
    for z in range(-center - 1, -edge - 3, -1):
        station(center, rise, z, last)
    # Close the side where another winding would start. The first flight may
    # lie directly below this final landing on a multi-storey stair.
    for z in range(1 - edge, 1 - radius):
        px, pz = _stair_quarter(radius - 1, z, last)
        guard.add((px, rise, pz))

    for side in range(4):
        for center_t in centers:
            sills = windows.get((side, center_t), [1])
            # The clerestory brings light into the high side of the well even
            # when a short stair only occupies two faces of the enclosure.
            upper_sill = max(2, rise - 1)
            if min(abs(sill - upper_sill) for sill in sills) >= 7:
                sills.append(upper_sill)
            for sill in sills:
                _spiral_stair_lancet(c, m, side, edge, center_t, sill, clearance)

    portals = ((1, 0, 0), (-1, last + 2, rise))
    for sign, side, deck in portals:
        for x in range(radius, edge):
            for z in range(edge, edge + 3):
                px, pz = _stair_quarter(sign * x, z, side)
                surface(px, deck, pz)
        _spiral_stair_portal(c, m, edge, radius, width, sign, side, deck, clearance)

    for (x, z), levels in surfaces.items():
        for i, (y, facing) in enumerate(sorted(levels.items())):
            # Only the first winding grows down to grade. Later returns have a
            # bonded two-course soffit above the air reserved for the lower flight.
            for by in range(-1 if i == 0 else y - 2, y):
                c.set_block(x, by, z, m.pick("foundation" if by < 1 else "wall", x, by, z))
            if facing:
                state = m.pick("masonry_stair", x, y, z, facing=facing, half="bottom", shape="straight")
            else:
                state = m.pick("plinth_cap", x, y, z)
            c.set_block(x, y, z, state)
    for x, y, z in sorted(guard, key=lambda p: p[1]):
        # The inner fascia is bonded to the tread bed and bears the carved rail.
        for by in (y - 1, y):
            c.set_block(x, by, z, m.pick("trim", x, by, z))
        if abs(x) == abs(z) == radius - 1:
            c.set_block(x, y + 1, z, m.pick("accent", x, y + 1, z))
            _retaining_post_light(c, m, x, y + 2, z)
        else:
            c.set_block(x, y + 1, z, m.pick("masonry_wall", x, y + 1, z, up="true",
                        east="low" if abs(z) == radius - 1 else "none",
                        west="low" if abs(z) == radius - 1 else "none",
                        north="low" if abs(x) == radius - 1 else "none",
                        south="low" if abs(x) == radius - 1 else "none"))

    supports = {(x, y, z) for (x, z), levels in surfaces.items() for y in levels}
    for x, y, z in supports:
        for dy in range(1, 5):
            c.set_block(x, y + dy, z, "minecraft:air")
            clearance.add((x, y + dy, z))
    # A sparse paste cannot cut stone already in the hollow. Reserve the well,
    # windows and empty rooms down to the finished mosaic floor.
    clearance.update((x, y, z) for x in range(-edge, edge + 1)
                     for z in range(-edge, edge + 1) for y in range(1, rise + 9)
                     if (x, y, z) not in c.blocks)
    c.stair_clearance = clearance.difference(c.blocks)
    c.stair_supports = supports
    c.stair_route = route
    c.stair_ports = {"entry": route[0], "exit": route[-1]}
    c.stair_landings = landings
    return c


class _MountainMaterials(_Materials):
    """Weathered face stone, primary structural fill and a calibrated recess ramp."""

    def __init__(self, roles, seed):
        super().__init__(roles, seed)
        self.primary = {role: max(choices, key=choices.get) for role, choices in roles.items()}
        # Preserve the state of axis-oriented building stone. The colour table
        # measures base IDs, while placements and custom palettes carry states.
        masonry = {state for role in ("shadow", "rock", "foundation", "plinth", "plinth_cap",
                                      "trim", "wall", "upper_wall")
                   for state, weight in roles[role].items() if weight > 0}
        values = {state: BLOCK_COLORS[state.partition("[")[0]]["value"] for state in masonry
                  if BLOCK_COLORS.get(state.partition("[")[0], {}).get("paintable")}
        self.shades = {}
        for choices in roles.values():
            for state in choices:
                swatch = BLOCK_COLORS.get(state.partition("[")[0])
                if not swatch or not swatch["paintable"]:
                    continue
                value = swatch["value"]
                darker = [stone for stone in values if values[stone] < value]
                options = [state, *sorted(darker)]
                for depth, factor in enumerate((0.84, 0.69, 0.51, 0.36), start=1):
                    target = value * factor
                    self.shades[state, depth] = min(
                        options, key=lambda stone: abs(values.get(stone, value) - target))
        # The colour-theory contact pass operates on unsuffixed paintable IDs.
        ids = {stone.partition("[")[0] for stone in values}
        self.recess_ramp = sorted(ids, key=lambda bid: (BLOCK_COLORS[bid]["value"], bid))

    def one(self, role: str) -> str:
        return self.primary[role]

    def pick(self, role: str, x: int = 0, y: int = 0, z: int = 0, **properties: str) -> str:
        if len(self.roles[role]) > 1:
            return super().pick(role, x, y, z, **properties)
        state = self.primary[role]
        return with_properties(state, **properties) if properties else state


def _mountain_materials(style: str, palette: PaletteSpec | None, seed: int) -> _MountainMaterials:
    """Share solid geology across the three orders. Filter each Elven palette layer."""
    if style not in ("gondor", "greek", "elven"):
        raise ValueError("style must be 'gondor', 'greek' or 'elven'")
    roles = load_palette("gondor_white_city")
    overlays = []
    if style == "greek":
        roles["rock"] = {"minecraft:andesite": 5, "minecraft:diorite": 3, "minecraft:tuff": 1}
        roles["plinth"] = {"minecraft:andesite": 5, "minecraft:polished_diorite": 4}
        overlays.append(load_palette("marble_acropolis"))
    elif style == "elven":
        roles["light"] = {"minecraft:sea_lantern": 1}
        overlays.append(load_palette("high_elven_rivendell"))
    if palette is not None:
        overlays.append(load_palette(palette) if isinstance(palette, str) else palette)
    for source in overlays:
        for role, choices in source.items():
            if style == "elven":
                choices = {state: weight for state, weight in choices.items()
                           if _harbor_elven_state(role, state) or
                           (role == "water" and parse_blockstate(state)[0] == "minecraft:water")}
            if any(weight > 0 for weight in choices.values()):
                roles[role] = choices
    return _MountainMaterials(roles, seed)


def _mountain_ao(m: _MountainMaterials, role: str, x: int, y: int, z: int, depth: int) -> str:
    """Shade a known reveal by its real inset in blocks, capped at four courses."""
    stone = m.pick(role, x, y, z)
    return m.shades.get((stone, min(4, depth)), stone)


def _mountain_ring_bearing(radius: int, arc_degrees: float, tier_index: int,
                           gate_angle: float, gate_half: float) -> float:
    """Return the gate bearing in degrees, keeping its jambs inside a partial arc."""
    stagger = min(32.0, arc_degrees / 5)
    if tier_index > 1:
        gate_angle += stagger if tier_index % 2 == 0 else -stagger
    if arc_degrees == 360:
        return (gate_angle + 180) % 360 - 180
    jamb_margin = math.degrees(math.asin(min(1.0, (gate_half + 2.5) / radius)))
    limit = max(0.0, arc_degrees / 2 - jamb_margin)
    return max(-limit, min(limit, gate_angle))


def _mountain_ring_arch(offset: float, half: float, spring: int, rise: int,
                        pointed: bool) -> int:
    """Last open course under a semicircular or two-centred pointed arch."""
    if offset > half:
        return 0
    t = offset / half
    section = (1.5 * 1.5 - (t + 0.5) ** 2) / 2 if pointed else 1 - t * t
    return spring + math.floor(rise * math.sqrt(max(0.0, section)) + 0.1)


def build_tiered_mountain_ring_wall(
    radius: int = 36, arc_degrees: float = 180, wall_height: int = 16, *,
    tier_index: int = 1, gate_angle: float = 0.0, with_rock_backing: bool = True,
    style: str = "gondor", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Build one concentric curtain about (0,0), open at the back for arcs <360°.

    The middle shaft faces radius R. Its toe and lower buttresses project
    four blocks; each buttress steps back twice before the cornice. The wall
    walk floor is at y=wall_height, r=R-2. Backing reaches inward to R-13
    (R-7 on small radii) and rises toward the centre. Paste successive rings
    on higher bases. All angles run from +Z toward +X. The gate's road at y=0
    crosses the whole segment on a straight radial line with 4+ clear blocks.
    Tier 1 uses gate_angle. Even tiers add min(32°,arc_degrees/5), and odd
    tiers above 1 subtract it. Partial arcs clamp the result inside the ends.
    """
    _dimension("radius", radius, 12)
    _dimension("wall_height", wall_height, 8)
    _dimension("tier_index", tier_index, 1)
    if (type(arc_degrees) not in (int, float) or not math.isfinite(arc_degrees)
            or not 0 < arc_degrees <= 360):
        raise ValueError("arc_degrees must be a finite angle in (0, 360]")
    if type(gate_angle) not in (int, float) or not math.isfinite(gate_angle):
        raise ValueError("gate_angle must be a finite angle in degrees")
    arc = math.radians(arc_degrees)
    arc_length = radius * arc
    if arc_length < 12:
        raise ValueError("the arc must span at least 12 blocks at the curtain face")
    if type(with_rock_backing) is not bool:
        raise ValueError("with_rock_backing must be a boolean")

    c = VoxelCanvas()
    m = _mountain_materials(style, palette, seed)
    deck = wall_height
    gate_half = 3.55 if deck >= 12 else 2.65
    spring = max(4, min(6, deck // 3))
    rise = min(6, deck - spring - 2, round(gate_half + 0.5))
    bearing = math.radians(_mountain_ring_bearing(radius, arc_degrees, tier_index,
                                                gate_angle, gate_half))
    tangent_x, tangent_z = math.cos(bearing), -math.sin(bearing)
    depth = min(13, max(7, radius - 8))
    back_edge = radius - (depth if with_rock_backing else 4)
    sill = max(2, deck // 4)
    pitch = arc_length / max(1, round(arc_length / 11))
    rock_core, masonry_core = m.one("rock"), m.one("plinth")
    pointed = style == "elven"
    outer_limit = radius + 4
    # An annulus sampled on the integer lattice gives solid mitres even at
    # diagonal bearings. A projected straight bore keeps its width at both lips.
    for x in range(-outer_limit, outer_limit + 1):
        for z in range(-outer_limit, outer_limit + 1):
            r = math.hypot(x, z)
            dr = r - radius
            if r < back_edge - 0.72 or dr > 4.72:
                continue
            angle = math.atan2(x, z)
            if abs(angle) > arc / 2 + 1e-10:
                continue
            u = abs(x * tangent_x + z * tangent_z)
            forward = z * tangent_x - x * tangent_z > 0
            gate = forward and u <= gate_half + 3.0
            throat = _mountain_ring_arch(u, gate_half, spring, rise, pointed) if gate else 0
            hood = _mountain_ring_arch(u, gate_half + 1.75, spring + 1,
                                      rise + 1, pointed) if gate else 0
            if dr < -4.55 and with_rock_backing:
                # A long shallow ramp climbs behind the masonry. Its stone
                # strata change course independently of the dressed curtain.
                climb = min(1.0, max(0.0, (-dr - 4.55) / (depth - 4.55)))
                ripple = math.sin(angle * radius / 5 + seed % 17) * math.sin(math.pi * climb)
                top = round(deck * (0.62 + 0.38 * climb) + ripple)
                if gate:
                    top = max(top, hood + 1)
                cut_face = r <= back_edge + 0.8 or (arc_degrees < 360
                           and r * (arc / 2 - abs(angle)) < 1.4)
                for y in range(top + 1):
                    if 1 <= y <= throat:
                        continue
                    if throat and y == 0:
                        state = m.pick("floor", x, y, z)
                    elif gate and throat < y <= hood:
                        state = _mountain_ao(m, "trim", x, y, z, 2)
                    elif y >= top - 1 or cut_face:
                        state = m.pick("rock", x, y, z)
                    else:
                        state = rock_core
                    c.set_block(x, y, z, state)
                continue

            along = (angle + arc / 2) * radius
            bay = abs((along + pitch / 2) % pitch - pitch / 2)
            pier = bay < 1.3 and not gate
            slit = bay > pitch / 2 - 0.68 and not gate
            merlon = (along + 1.0) % (pitch / 3) < pitch / 6
            guard_pier = gate and gate_half + 0.4 <= u <= gate_half + 2.9
            for y in range(deck + 4):
                if 1 <= y <= throat:
                    continue
                if y > deck:
                    # Each crenel is seated on the continuous outer parapet.
                    if dr < -0.72 or dr > (2.0 if guard_pier else 0.85):
                        continue
                    if y == deck + 2 and not (merlon or guard_pier):
                        continue
                    if y == deck + 3 and not guard_pier:
                        continue
                    state = m.pick("trim" if y >= deck + 2 else "wall", x, y, z)
                else:
                    face = 0.55
                    if y <= 1:
                        face = 4.55
                    elif y <= sill:
                        face = 2.55 if y < sill else 1.55
                    elif y >= deck - 1:
                        face = 1.55
                    if pier:
                        if y <= (sill + deck) // 2:
                            face = 4.55
                        elif y < deck - 3:
                            face = 3.55
                        else:
                            face = max(face, 1.55)
                    if guard_pier or (hood and throat < y <= hood):
                        face = max(face, 3.05)
                    if slit and sill + 2 <= y <= deck - 4:
                        face = -1.45
                    if dr > face and not (y == 0 and throat):
                        continue
                    if (y == 0 and throat) or (y == deck and dr < -0.72):
                        state = m.pick("floor", x, y, z)
                    elif gate and throat < y <= hood:
                        recession = 1 if dr >= 1.5 else 2 if dr >= -0.5 else 3
                        state = _mountain_ao(m, "trim", x, y, z, recession)
                    elif dr < -2.8 and dr > -4.1 and 1 < y < deck - 1 and not gate:
                        state = masonry_core
                    elif slit and face < 0 and dr >= face - 1.35:
                        state = _mountain_ao(m, "wall", x, y, z, 4)
                    elif y <= sill:
                        state = _mountain_ao(m, "plinth", x, y, z, int(y <= 1))
                    elif y in (sill + 1, deck - 1, deck) or guard_pier and dr > 1.3:
                        state = m.pick("trim", x, y, z)
                    else:
                        state = m.pick("wall", x, y, z)
                c.set_block(x, y, z, state)
    return c


def _mountain_prow_keel(c, m, length, width, height, tower_z, tower_radius):
    """Build the through-rock section, with flared buttress feet below its pale wall."""
    core = m.one("rock")
    tree_z = length // 2
    font_z = length * 2 // 3
    court_radius = min(5, width // 4, length // 8)
    forecourt_end = max(font_z + 2, length * 3 // 4)
    for z in range(length):
        t = z / (length - 1)
        taper = 1 - 0.16 * t - 0.84 * t * t
        deck = height - min(height // 5, max(0, z - forecourt_end + 3) // 4)
        for sign, limit in ((-1, width // 2), (1, (width - 1) // 2)):
            rim = round((limit - min(2, max(0, (limit - 7) // 2))) * taper)
            if z <= tower_z + tower_radius + 1:
                rim = max(rim, min(limit, tower_radius + 2))
            # Long downward-splaying facets break the broad flank into rock ribs.
            phase = 0.55 if sign < 0 else 0
            for y in range(deck + 1):
                depth = 1 - y / deck
                crest = (1 + math.cos(math.tau * (z + depth * 1.9 + phase) / 8.5)) / 2
                flare = (0.6 + 2.2 * crest**2) * depth * (1 - t**3)
                extent = min(limit, rim + round(flare))
                if z == length - 1:
                    extent = 0
                for off in range(0 if sign < 0 else 1, extent + 1):
                    x = sign * off
                    if y == deck:
                        # Green quarters are divided by four pale paths; a second
                        # line of dark paving follows the point of the bastion.
                        distance = math.hypot(x, z - tree_z)
                        if 1.3 < distance < court_radius and x and z != tree_z:
                            state = "minecraft:moss_block"
                        elif (abs(distance - court_radius) < 0.55
                              or off == rim - 2 and z > font_z + 2):
                            state = m.pick("trim", x, y, z)
                        else:
                            state = m.pick("floor", x, y, z)
                    elif off < extent - 1 and z not in (0, length - 1):
                        state = core
                    elif y == deck - 1:
                        state = m.pick("upper_wall", x, y, z)
                    elif y >= deck - max(3, min(7, height // 7)):
                        rib = z % 5 == 0 or extent == 0
                        state = _mountain_ao(m, "column" if rib else "wall", x, y, z,
                                             0 if rib else int(y == deck - 2))
                    elif y == deck - max(3, min(7, height // 7)) - 1:
                        state = m.pick("plinth", x, y, z)
                    else:
                        shade = int(crest < 0.22) + int(y < height // 10)
                        state = _mountain_ao(m, "rock", x, y, z, shade)
                    c.set_block(x, y, z, state)
            if z > 1 and rim >= 2:
                x = sign * rim
                if z % 6 == 0 and rim >= 3:
                    c.set_block(x, deck + 1, z, m.pick("upper_wall", x, deck + 1, z))
                    c.set_block(x, deck + 2, z, m.pick("masonry_slab", x, deck + 2, z,
                                                       type="bottom"))
                else:
                    c.set_block(x, deck + 1, z, m.pick("masonry_slab", x, deck + 1, z,
                                                       type="bottom"))


def _mountain_white_tower(c, m, zc, deck, radius, height):
    """Recess the lancets between bundled shafts, then open the high lantern to sky."""
    belt = height // 3
    belfry = height * 3 // 5
    eaves = height - max(5, height // 5)
    upper = max(2, radius - 1)
    for h in range(1, eaves + 1):
        y = deck + h
        r = radius if h <= belt else upper
        balcony = h in (belt, belfry)
        plan = _keep_octagon(0, zc, r + int(balcony))
        rim = _keep_rim(plan)
        if balcony or h == eaves:
            for x, z in plan:
                if (x, z) != (0, zc) or h == eaves:
                    role = "upper_wall" if (x, z) in rim else "floor"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
            if balcony:
                for x, z in rim:
                    c.set_block(x, y + 1, z, m.pick("masonry_slab", x, y, z, type="bottom"))
            continue
        for x, z in rim:
            dz = z - zc
            across = min(abs(x), abs(dz))
            if dz == r and (across == 0 and h <= 4 or across <= 1 and h <= 3):
                continue
            if h > belfry:
                # Slender piers carry four open arches and a deep crown cornice.
                span = min(2, max(0, r - 2))
                if across <= span and (h < eaves - 1 or across == 0):
                    continue
            elif across == 0:
                if 3 <= h <= belt - 2 or belt + 2 <= h <= belfry - 2:
                    continue
                if dz == r and h == belt + 1:
                    continue
            role = "column" if across == max(1, r // 2) else "upper_wall"
            if h in (2, belt - 1, belfry - 1):
                role = "trim"
            c.set_block(x, y, z, m.pick(role, x, y, z))
        if h == 1 or h == 2:
            for x in (-2, 2):
                c.set_block(x, y, zc + radius, m.pick("column", x, y, zc + radius))
    # A central newel provides the back face for every rung, including the
    # holes deliberately left through both balcony floors.
    for y in range(deck + 1, deck + eaves):
        c.set_block(-1, y, zc, m.pick("column", -1, y, zc))
        c.set_block(0, y, zc, "minecraft:ladder[facing=east,waterlogged=false]")
    for h in range(eaves + 1, height - 2):
        y = deck + h
        r = max(1, math.ceil(upper * (height - 2 - h) / (height - 2 - eaves)))
        for x, z in _keep_octagon(0, zc, r):
            role = "upper_wall" if x == 0 or z == zc else "roof"
            c.set_block(x, y, z, m.pick(role, x, y, z))
    # Four separated corner needles give the lantern a crown in silhouette.
    corner = max(1, upper * 2 // 3)
    for x in (-corner, corner):
        for dz in (-corner, corner):
            z = zc + dz
            c.set_block(x, deck + eaves + 1, z, m.pick("column", x, deck + eaves + 1, z))
            c.set_block(x, deck + eaves + 2, z, "minecraft:diorite_wall[up=true]")
            c.set_block(x, deck + eaves + 3, z, "minecraft:end_rod[facing=up]")
    c.set_block(0, deck + height - 2, zc, m.pick("column", 0, deck + height - 2, zc))
    c.set_block(0, deck + height - 1, zc, "minecraft:diorite_wall[up=true]")
    c.set_block(0, deck + height, zc, "minecraft:end_rod[facing=up]")


def _mountain_white_tree(c, m, z, deck, spread):
    """Leave daylight between the unequal branches of the pale courtyard tree."""
    bark = m.pick("white_bark", 0, deck, z)
    c.fill((0, deck + 1, z), (0, deck + 3, z), _with_beam_axis(bark, "y"))
    leaders = [
        ((0, 2, 0), (0, 5, 0), (1, 7, -1)),
        ((0, 3, 0), (-spread, 3, 0), (-spread, 6, 1)),
        ((0, 4, 0), (2, 4, 1), (spread, 7, 1)),
        ((0, 4, 0), (-1, 5, -2), (-2, 7, -2)),
        ((1, 5, 0), (2, 6, -1), (2, 8, -2)),
        ((-spread + 1, 4, 0), (-spread + 1, 5, -1), (-spread, 6, -1)),
        ((spread - 1, 5, 1), (spread - 1, 6, 2), (spread - 1, 7, 2)),
    ]
    for i, leader in enumerate(leaders):
        start, elbow, tip = [(dx, deck + dy, z + dz) for dx, dy, dz in leader]
        _world_tree_limb(c, start, elbow, tip, 0.95, 0.77, bark)
        x, y, tz = tip
        c.set_block(x, y + 1, tz, "minecraft:pale_oak_fence")
        if i in (0, 2, 3):
            c.set_block(x, y + 2, tz, "minecraft:pale_oak_leaves[persistent=true]")


def build_mountain_prow_citadel(length: int = 42, width: int = 20, height: int = 52,
                                *, tower_height: int = 34, style: str = "gondor",
                                seed: int = 0, palette: PaletteSpec | None = None) -> VoxelCanvas:
    """A solid south-pointing stone keel under the court, White Tree and White Tower.

    Butt the broad rear (z=0) into the host rock. The arrival court is paved at
    y=height, the tree is at (0,height,length//2) and the peak is at
    y=height+tower_height. The final quarter of the ridge steps down to the point.
    Width is the maximum cross-section, including both rock buttress feet.
    """
    _dimension("length", length, 24)
    _dimension("width", width, 13)
    _dimension("height", height, 8)
    _dimension("tower_height", tower_height, 18)
    m = _mountain_materials(style, palette, seed)
    c = VoxelCanvas()
    radius = max(3, min(6, (width - 5) // 2, tower_height // 8, (length // 2 - 3) // 2))
    tower_z = max(radius + 1, length // 6)
    _mountain_prow_keel(c, m, length, width, height, tower_z, radius)
    _mountain_white_tower(c, m, tower_z, height, radius, tower_height)
    _mountain_white_tree(c, m, length // 2, height, min(5, max(3, width // 5)))

    # Two contained basins share a column. The upper lip rests on a four-way
    # corbel so its visible source cannot flood the engraved plaza paving.
    font_z = length * 2 // 3
    for x, z in _keep_octagon(0, font_z, 2):
        if max(abs(x), abs(z - font_z)) <= 1:
            c.set_block(x, height - 1, z, m.pick("floor", x, height - 1, z))
            c.set_block(x, height, z, m.one("water"))
        else:
            c.set_block(x, height, z, m.pick("upper_wall", x, height, z))
    c.set_block(0, height, font_z, m.pick("column", 0, height, font_z))
    c.set_block(0, height + 1, font_z, m.pick("column", 0, height + 1, font_z))
    for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        z = font_z + dz
        c.set_block(dx, height + 1, z, m.pick("masonry_slab", dx, height + 1, z, type="top"))
        c.set_block(dx, height + 2, z, m.pick("upper_wall", dx, height + 2, z))
    c.set_block(0, height + 2, font_z, m.one("water"))
    return c


def _mountain_gate_cliff(c: VoxelCanvas, m: _Materials, west: int, east: int,
                         height: int, depth: int, seed: int) -> None:
    """Two oblique rock shoulders meet in a saddle above the rear of the passage."""
    rng = random.Random(seed)
    half = (east - west) / 2
    ridges = [(side * half * rng.uniform(.40, .82), depth * rng.uniform(.08, .42),
               rng.uniform(.46, .60), rng.uniform(-.44, .44)) for side in (-1, 1)]
    phase = rng.uniform(-math.pi, math.pi)
    for z in range(depth):
        approach = z / (depth - 1)
        for x in range(west, east + 1):
            spur = max(peak - .46 * abs(x - cx - (z - cz) * lean) / half
                       - .74 * abs(z - cz) / depth for cx, cz, peak, lean in ridges)
            joint = math.sin(.72 * x + .31 * z + phase)
            surface = round(height * (.31 - .30 * approach + max(0, spur))
                            + 1.4 * joint + .8 * math.sin(.29 * x - .73 * z))
            top = min(height - 3, max(0, surface))
            for y in range(top + 1):
                # Tilt the bedding across the rock face and keep its bands several
                # blocks apart. The ridge cuts through the beds at different heights.
                bed = (y + math.floor(.23 * x - .11 * z + .8 * joint)) % 9
                role = "plinth" if bed in (0, 1) else "rock"
                c.set_block(x, y, z, m.pick(role, x, y, z))


def _mountain_gate_profile(z: int, depth: int, bore: int, flare: int) -> tuple[int, int]:
    order = max(0, z - (depth - 5))
    return bore + round(flare * order / 4), order


def _mountain_gate_vault(c: VoxelCanvas, m: _Materials, bore: int, flare: int,
                         spring: int, rise: int, depth: int) -> None:
    """Cut the bore, then build the contiguous jamb, vault bed and five jamb orders."""
    for z in range(depth):
        radius, order = _mountain_gate_profile(z, depth, bore, flare)
        rib = z == 0 or (depth - 5 - z) % 6 == 0
        shade = 4 - order if z >= depth - 5 else (1 if rib else 3)
        for x in range(-radius - 2, radius + 3):
            ax = abs(x)
            inside = ax <= radius
            soffit = spring + _monument_arch_rise(ax, radius + .45, rise + order, True)
            # As the intrados steps up towards the axis, a wedge must cover the
            # vertical return as well as the horizontal face of the vault.
            inner_neighbor = spring + _monument_arch_rise(max(0, ax - 1), radius + .45,
                                                          rise + order, True)
            extrados = max(soffit + 1, inner_neighbor + 1) if ax <= radius + 1 else spring + 1
            floor_role = "trim" if ax == radius or (z in (0, depth-1) and ax <= radius) else "floor"
            c.set_block(x, 0, z, m.pick(floor_role if inside else "plinth", x, 0, z))
            if inside:
                c.fill((x, 1, z), (x, soffit - 1, z), "air")
            lower = soffit if inside else 1
            for y in range(lower, extrados + 1):
                if not inside and y < min(3, spring):
                    role = "plinth"
                elif ax == radius + 2:
                    role = "rock" if order == 0 else "wall"
                elif order or rib:
                    role = "column" if ax == radius + 1 and y < spring - 1 else "trim"
                else:
                    role = "wall"
                state = _mountain_ao(m, role, x, y, z, shade)
                c.set_block(x, y, z, state)
        if z < depth - 5 and (depth - 6 - z) % 6 == 2:
            for sign in (-1, 1):
                c.set_block(sign * (radius + 1), spring, z, "minecraft:ochre_froglight[axis=y]")
    # A crown stone and its two adjoining voussoirs break the continuous hood.
    z = depth - 1
    radius = bore + flare
    for x in (-1, 0, 1):
        head = spring + _monument_arch_rise(x, radius + .45, rise + 4, True)
        c.set_block(x, head + 1, z, m.pick("accent" if x == 0 else "trim", x, head + 1, z))


def _mountain_gate_bastion(c: VoxelCanvas, m: _Materials, cx: int, radius: int,
                           height: int, depth: int, bore: int, flare: int) -> None:
    """An engaged octagonal drum carries a corbelled fighting platform and pennon."""
    cz = depth - radius - 2
    deck = height - 3
    plinth = max(2, height // 7)
    cordon = max(plinth + 2, deck * 2 // 3)
    for y in range(deck + 1):
        out = radius + int(y <= plinth or y in (cordon, deck - 1, deck))
        cut = max(1, out // 2)
        for dx in range(-out, out + 1):
            for dz in range(-out, out + 1):
                if abs(dx) + abs(dz) > 2 * out - cut:
                    continue
                x, z = cx + dx, cz + dz
                opening, _ = _mountain_gate_profile(z, depth, bore, flare)
                if abs(x) <= opening and y:
                    # The arch is already seated here, including its rock backing.
                    continue
                edge = (max(abs(dx), abs(dz)) == out or abs(dx) + abs(dz) == 2 * out - cut)
                if y in (plinth, cordon, deck) or (y == deck - 1 and edge):
                    role = "trim"
                elif y < plinth:
                    role = "plinth"
                elif edge and abs(dx) + abs(dz) == 2 * out - cut and dx * dz:
                    role = "column"
                else:
                    role = "wall"
                c.set_block(x, y, z, m.pick(role, x, y, z))
                if y == deck and edge:
                    c.set_block(x, deck + 1, z, m.pick("wall", x, deck + 1, z))
                    if dx * dz == 0 or abs(dx) + abs(dz) == 2 * out - cut:
                        c.set_block(x, deck + 2, z, m.pick("trim", x, deck + 2, z))

    # Deep slits have stone backs, including on the side facing the mountain.
    sign = 1 if cx > 0 else -1
    for nx, nz in ((0, 1), (sign, 0)):
        x, z = cx + radius * nx, cz + radius * nz
        opening, _ = _mountain_gate_profile(z, depth, bore, flare)
        if abs(x) <= opening + 1:
            continue
        for sill in sorted({plinth + 1, deck - 4}):
            for y in range(sill + 1, min(sill + 4, deck - 1)):
                if y == cordon:
                    continue
                c.set_block(x, y, z, "air")
                c.set_block(x - nx, y, z - nz, _mountain_ao(m, "rock", x, y, z, 4))
    # The full-block hanging standard reads at city scale. Its fork and stripe
    # sit against the drum, independently of textures for banner block entities.
    z = depth - 1
    top = min(cordon - 1, deck - 4)
    bottom = max(plinth + 1, top - max(2, height // 6))
    pole = [x for x in range(cx - 1, cx + 2) if abs(x) > bore + flare]
    for x in pole:
        c.set_block(x, top + 1, z - 1, m.pick("wall", x, top + 1, z - 1))
        c.set_block(x, top + 1, z, _with_beam_axis(m.pick("bark", x, top + 1, z), "x"))
        for y in range(bottom, top + 1):
            if len(pole) == 3 and x == cx and y == bottom:
                continue
            role = "trim" if len(pole) == 3 and x == cx and y == top - 1 else "cloth"
            c.set_block(x, y, z, m.pick(role, x, y, z))


def build_rock_cut_mountain_gatehouse(width: int = 25, height: int = 30, depth: int = 18, *,
                                      style: str = "gondor", seed: int = 0,
                                      palette: PaletteSpec | None = None) -> VoxelCanvas:
    """A southeast-lit rock gate with four splayed reveals and two engaged bastions.

    The level floor is Y=0. The approach enters at (0,0,depth-1), and the rear
    exit meets the host at (0,0,0). Clear the host passage before pasting.
    Dimensions include the rock shoulders, the front standards and the merlons.
    """
    _dimension("width", width, 15)
    _dimension("height", height, 14)
    _dimension("depth", depth, 8)
    m = _mountain_materials(style, palette, seed)
    c = VoxelCanvas()
    west = -(width // 2)
    east = west + width - 1
    half = min(-west, east)
    bore = max(2, min(7, (width - 7) // 5, height // 6))
    tower_r = max(1, min(4, (width + 3) // 11, (depth - 3) // 2))
    tower_x = half - tower_r - 1
    flare = min(4, max(1, tower_x - bore - 1))
    spring = max(4, round(.21 * height))
    rise = max(2, round(.18 * height))
    _mountain_gate_cliff(c, m, west, east, height, depth, seed)
    _mountain_gate_vault(c, m, bore, flare, spring, rise, depth)
    for cx in (-tower_x, tower_x):
        _mountain_gate_bastion(c, m, cx, tower_r, height, depth, bore, flare)
    if m.recess_ramp:
        reveal = bore + flare + 2
        bounds = ((-reveal, 2, depth - 3), (reveal, height - 1, depth - 1))
        apply_recess_ambient_occlusion(c, bounds, overhang_depth=4, gradient=m.recess_ramp)
    return c


def _acropolis_rockwork(c, m, width, depth, height, seed):
    """Seat a clipped limestone enceinte in a wider, irregularly bedded crag."""
    west, east, south = -(width // 2), (width - 1) // 2, depth - 1
    corner = max(3, min(7, min(width, depth) // 8))
    toe = min(13, 3 + height * .32)
    margin = math.ceil(toe) + 3
    phase = random.Random(seed).uniform(0, math.tau)
    core = m.one("rock")
    rng = random.Random(seed + 413)

    # An oblong Voronoi stone measures about seven by three blocks. The same
    # nearest two stones govern its tint and its bevel on successive wall faces.
    far = width + depth + margin * 3
    centers = {(u, v): (u + rng.uniform(.2, .8), v + rng.uniform(.16, .84))
               for u in range(-far // 7 - 3, far // 7 + 5)
               for v in range(-2, height // 3 + 4)}
    joints = {}

    def masonry(along, y):
        key = (along, y)
        if key not in joints:
            a, b = along / 7, y / 3
            u, v = math.floor(a), math.floor(b)
            near = []
            for i in range(u - 1, u + 2):
                for j in range(v - 1, v + 2):
                    cx, cy = centers[i, j]
                    near.append(((cx - a) ** 2 + (cy - b) ** 2, i, j))
            first, second = sorted(near)[:2]
            error, i, j = first
            grout = second[0] - error
            role = "plinth" if (i + 3 * j) % 6 == 0 else "wall"
            joints[key] = (_mountain_ao(m, role, i * 11, j * 5, 4, int(grout < .19)),
                           grout < .075)
        return joints[key]

    for x in range(west - margin, east + margin + 1):
        for z in range(-margin, depth + margin):
            dx, dz = max(west - x, x - east), max(-z, z - south)
            edge = max(dx, dz, (dx + dz + corner) / math.sqrt(2))
            along = x + (0 if z < south / 2 else depth // 3) if dz >= dx else (
                z + (0 if x < 0 else width // 3))
            rib = .5 + .5 * math.cos(along * .38 + 1.3 * math.sin(along * .14 + phase))
            shoulder = .5 + .5 * math.sin(along * .13 + phase)
            spring = max(2, round(height * (.48 + .12 * shoulder + .07 * rib)))
            if edge <= -2:
                c.fill((x, 0, z), (x, height - 1, z), core)
            else:
                for y in range(height):
                    t = (height - 1 - y) / max(1, height - 1)
                    batter = .20 + (height - 1 - y) * .14
                    dip = .12 * along + 1.7 * shoulder
                    bed = (y - dip) % 6.8
                    relief = (toe * t ** 1.35 * (.51 + .40 * rib + .25 * shoulder)
                              + (1.3 if bed < 1.2 else .25) * t)
                    stone = y < spring
                    reach = max(batter, relief) if stone else batter
                    if edge > reach:
                        continue
                    if edge < reach - 1.65:
                        state = core
                    elif stone:
                        # Soft bedding recedes beneath a more resistant band.
                        recess = int(1.2 <= bed < 2.4) + int(rib < .18)
                        role = "plinth" if bed < 1.2 and y >= 2 else "rock"
                        state = _mountain_ao(m, role, x, y, z, recess)
                    else:
                        state, joint = masonry(along, y)
                        if joint and edge > reach - .68 and y < height - 2:
                            continue
                    c.set_block(x, y, z, state)
            if edge <= 0:
                # Two continuous courses cap the retaining wall. Lay a thin
                # running border around the court and a meander up the sacred axis.
                if edge > -2:
                    c.set_block(x, height - 1, z, m.pick("plinth", x, height - 1, z))
                band = abs(x)
                key = band in (4, 6) and (z + (3 if band == 4 else 0)) % 8 <= 4
                key |= band == 5 and z % 4 == 0
                role = "trim" if edge > -1 or key else "floor"
                c.set_block(x, height, z, m.pick(role, x, height, z))


def _acropolis_sacred_way(c, m, width, depth, height):
    """Descend south in five-riser flights, widening the treads at either end."""
    half = max(3, min(9, width // 6))
    rows = []
    for y in range(height, 0, -1):
        rows.append((y, True))
        if (height - y + 1) % 5 == 0 and y > 1:
            rows.extend(((y - 1, False), (y - 1, False)))
    rows.append((0, False))
    tread = "minecraft:smooth_quartz_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]"
    coping = "minecraft:smooth_quartz_slab[type=bottom,waterlogged=false]"
    for index, (y, step) in enumerate(rows):
        z = depth + index
        distance = min(index, len(rows) - 1 - index)
        span = half + max(0, 2 - distance // 2)
        for x in range(-span - 1, span + 2):
            cheek = abs(x) > span
            # Remove any knuckle of the lower cliff within the stair clearance.
            for above in range(y + 1, height + 1):
                if (x, above, z) in c.blocks:
                    c.set_block(x, above, z, "air")
            if y > 0:
                if cheek:
                    for level in range(y):
                        role = "wall" if (level // 2 + z // 5) % 4 else "plinth"
                        joint = (z + 3 * (level // 2)) % 7 == 0
                        c.set_block(x, level, z, _mountain_ao(m, role, x, level, z, int(joint)))
                else:
                    c.fill((x, 0, z), (x, y - 1, z), m.one("plinth"))
            if cheek:
                c.set_block(x, y, z, m.pick("trim", x, y, z))
                c.set_block(x, y + 1, z, coping)
                if not step and (index == len(rows) - 1 or rows[index - 1][1]):
                    c.set_block(x, y + 1, z, m.pick("accent", x, y + 1, z))
                    c.set_block(x, y + 2, z, coping)
            else:
                c.set_block(x, y, z, tread if step else m.pick("floor", x, y, z))


def _acropolis_gate(c, m, width, depth, height, style, seed):
    """Build a double-ended Doric gateway and its lower north- and south-lit wings."""
    half = min((width - 3) // 2, max(12, round(width * .34)))
    run = min(15, 9 + depth // 12)
    w, d = 2 * half + 7, run + 6
    local = VoxelCanvas()
    roles = load_palette("marble_acropolis")
    for role in ("wall", "trim", "roof", "column", "floor"):
        roles[role] = m.roles[role]
    roles["capital"] = roles["relief"] = m.roles["accent"]
    roles["metope"] = m.roles["wall"]
    # Reuse the temple's column taper, triglyph rhythm, pedimental relief and
    # half-course rake. Kallipolis' red frieze sits between two pale cornices.
    roles["pigment_blue"] = roles["pigment_red"]
    if style == "elven":
        roles["pigment_blue"] = {"minecraft:cyan_terracotta": 1}
        roles["roof_slab"] = {"minecraft:prismarine_brick_slab": 1}
    order = _Materials(roles, seed)
    abacus = 2 + max(7, min(16, round(half * .65)))
    mid, outer = half + 3, half - 3
    pairs = max(2, 1 + (outer - 3) // 5)
    inner = 3 if outer < 9 else 4
    side = [inner + round((outer - inner) * i / (pairs - 1)) for i in range(pairs)]
    posts = [mid - pos for pos in reversed(side)] + [mid + pos for pos in side]
    stations = [6, d - 7]
    for z, outward in zip(stations, (-1, 1)):
        for x in posts:
            _greek_temple_column(local, order, x, z, abacus, "doric", True)
        _greek_temple_frieze(local, order, posts, z, outward, True, abacus, "doric")
    for x, outward in ((posts[0], -1), (posts[-1], 1)):
        _greek_temple_frieze(local, order, stations, x, outward, False, abacus, "doric")
    for x in range(3, w - 3):
        for z in range(3, d - 3):
            rim = x in (3, w - 4) or z in (3, d - 4)
            if rim:
                local.set_block(x, abacus + 4, z, order.pick("trim", x, abacus + 4, z))
            elif (x - mid) % 4 == 0 or (z - 4) % 4 == 0:
                local.set_block(x, abacus + 3, z, order.pick("trim", x, abacus + 3, z))
            if not rim:
                local.set_block(x, abacus + 4, z, order.pick("wall", x, abacus + 4, z))
    _greek_temple_roof(local, order, w, d, abacus + 5)
    back = depth - run
    c.paste(local, (-mid, height - 2, back - 3))

    # Pinakotheke-like side wings turn the colonnade around the court. Leave
    # the rear wall open at the end bay so each little gallery has two exits.
    outer_edge = (width - 1) // 2 - 2
    if outer_edge - half < 5:
        return
    for sign in (-1, 1):
        rear, front = back + 1, depth - (3 if sign < 0 else 4)
        eave = height + max(5, abacus - 5)
        for u in range(half - 1, outer_edge + 1):
            x = sign * u
            for z in range(rear, front + 1):
                if z == rear + 1 and half + 1 <= u < outer_edge - 1:
                    c.fill((x, height + 1, z), (x, eave - 1, z), m.pick("wall", x, height + 1, z))
                if u == outer_edge - 1 and z in (rear + 1, front - 1):
                    c.fill((x, height + 1, z), (x, eave - 1, z), m.pick("column", x, height + 1, z))
                    c.set_block(x, eave - 1, z, m.pick("accent", x, eave - 1, z))
                if z in (rear, front) or u == outer_edge:
                    c.set_block(x, eave, z, m.pick("trim", x, eave, z))
                y = eave + 1 + (outer_edge - u) // 4
                c.set_block(x, y - 1, z, m.pick("trim", x, y - 1, z))
                c.set_block(x, y, z, m.pick("roof", x, y, z))


def build_greek_acropolis_terrace(
    width: int = 54, depth: int = 44, cliff_height: int = 28, *,
    with_propylaea: bool = True, style: str = "greek", seed: int = 0,
    palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Raise a marble precinct above a jointed, battered wall and a talus foot.

    The clipped summit occupies x=-(width//2)..(width-1)//2, z=0..depth-1
    at y=cliff_height. Walk along x=0 through both colonnades to the court.
    Its south stair starts at grade y=0, z=depth+cliff_height+
    2*((cliff_height-1)//5). The bedrock apron extends outside the summit.
    Omit the Propylaea to reserve the entire paved platform for other modules.
    """
    _dimension("width", width, 23)
    _dimension("depth", depth, 20)
    _dimension("cliff_height", cliff_height, 6)
    if type(with_propylaea) is not bool:
        raise ValueError("with_propylaea must be a boolean")
    m = _mountain_materials(style, palette, seed)
    c = VoxelCanvas()
    _acropolis_rockwork(c, m, width, depth, cliff_height, seed)
    _acropolis_sacred_way(c, m, width, depth, cliff_height)
    if with_propylaea:
        _acropolis_gate(c, m, width, depth, cliff_height, style, seed)
    return c


def _cliff_gallery_column(c, m, x, axis_z, floor, spring, length, upper, elven):
    """Stand a fluted drum on a square plinth and splay its capital into the arch."""
    arms = ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            u, v = x + dx, axis_z + dz
            c.set_block(u, floor + 1, v, m.pick("plinth", u, floor + 1, v))
            c.set_block(u, spring, v, m.pick("trim", u, spring, v))
    for y in range(floor + 2, spring):
        role = "trim" if y == spring - 1 else "column"
        for dx, dz in arms:
            u, v = x + dx, axis_z + dz
            c.set_block(u, y, v, m.pick(role, u, y, v))
    # Low, inward-facing shoulders under the abacus. On upper floors the
    # volutes return to the facade plane and show as two carved square ends.
    stair = "prismarine_brick_stairs" if elven else "smooth_quartz_stairs"
    for sign, facing in ((-1, "east"), (1, "west")):
        u = x + sign * 2
        if 0 < u < length - 1:
            c.set_block(u, spring - 1, axis_z,
                        f"minecraft:{stair}[facing={facing},half=top,shape=straight]")
            c.set_block(u, spring, axis_z, m.pick("trim", u, spring, axis_z))
            if upper:
                c.set_block(u, spring, axis_z + 1, m.pick("accent", u, spring, axis_z + 1))


def build_cliff_carved_colonnade_gallery(
    length: int = 36, height: int = 14, depth: int = 9, *, tiers: int = 2,
    style: str = "gondor", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Cut a tiered arcade into a four-block rock backing, facing +Z.

    X=0..length-1 and Z=0..depth-1. Each tier owns exactly `height` courses.
    Floor Y=tier*height, roof Y=(tier+1)*height-1. The longitudinal walk at
    Z=4 connects all front bays behind the columns; both end returns are solid.
    Excavate the host up to the front apron before pasting the occupied cells.
    """
    _dimension("length", length, 10)
    _dimension("height", height, 9)
    _dimension("depth", depth, 8)
    _dimension("tiers", tiers, 1)
    m = _mountain_materials(style, palette, seed)
    c = VoxelCanvas()
    front = depth - 1
    span = length - 3
    bays = max(1, span // 7)
    stations = [1 + round(i * span / bays) for i in range(bays + 1)]
    elven = style == "elven"
    rock = m.one("rock")
    top = tiers * height - 1
    c.fill((0, 0, 0), (length - 1, top, 3), rock)
    for x in (0, length - 1):
        c.fill((x, 0, 4), (x, top, front), rock)

    for tier in range(tiers):
        floor = tier * height
        roof = floor + height - 1
        spring = floor + max(5, round((height - 1) * 0.54))
        crown = roof - 2
        for x in range(length):
            for z in range(4, depth):
                role = "trim" if z == front or x in stations else "floor"
                c.set_block(x, floor, z, m.pick(role, x, floor, z))
                role = "trim" if z == front else "rock"
                c.set_block(x, roof, z, m.pick(role, x, roof, z))
            for y in range(floor + 1, roof):
                role = "plinth" if y <= floor + 2 else "wall"
                c.set_block(x, y, 3, _mountain_ao(m, role, x, y, 3, 4))

        for index, (left, right) in enumerate(zip(stations, stations[1:])):
            mid = (left + right) / 2
            radius = (right - left) / 2 - 1
            # The stepped intrados continues through the whole rock cut.
            # A projecting ring at the mouth makes its recessed spandrel visible.
            for x in range(left, right + 1):
                dx = abs(x - mid)
                soffit = spring + _monument_arch_rise(dx, radius, crown - spring, elven)
                for z in range(4, front):
                    shade = min(4, front - z)
                    for y in range(soffit, roof):
                        role = "wall" if y == soffit or z == front - 1 else "rock"
                        c.set_block(x, y, z, _mountain_ao(m, role, x, y, z, shade))
                # Close vertical risers between successive samples of the ring.
                inner_dx = max(0, dx - 1)
                next_soffit = spring + _monument_arch_rise(inner_dx, radius, crown - spring, elven)
                for y in range(soffit, min(roof - 1, next_soffit) + 1):
                    role = "accent" if dx < 1 else "trim"
                    c.set_block(x, y, front, m.pick(role, x, y, front))
                if dx < 1 or x in (left, right):
                    c.set_block(x, roof - 1, front, m.pick("trim", x, roof - 1, front))

            # An engaged rear arch mould and an inset lamp can be seen from the
            # valley through each opening. The light sits flush with solid rock.
            lamp_x = (left + right) // 2
            lamp_y = spring - 2
            lamp = "sea_lantern" if elven else "ochre_froglight"
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                u, y = lamp_x + dx, lamp_y + dy
                c.set_block(u, y, 3, _mountain_ao(m, "accent", u, y, 3, 2))
            c.set_block(lamp_x, lamp_y, 3, f"minecraft:{lamp}")
            if (tier + index) % 2 == 0:
                c.set_block(lamp_x, lamp_y + 2, 3, m.pick("trim", lamp_x, lamp_y + 2, 3))
        for x in stations:
            _cliff_gallery_column(c, m, x, front - 1, floor, spring, length, tier % 2, elven)
    if m.recess_ramp:
        apply_recess_ambient_occlusion(c, ((0, 1, front - 1), (length - 1, top, front)),
                                       overhang_depth=4, gradient=m.recess_ramp)
    return c


def _mountain_turn_gate(c, m, left, width, north, level):
    """A transverse masonry barrel across the hairpin's two-block median."""
    center = left + (width - 1) / 2
    arch_rise = max(2, min(6, width // 2))
    for x in range(left - 1, left + width + 1):
        edge = min(x - left, left + width - 1 - x)
        # Stepped elliptical intrados. The springers stand beyond the clear lanes.
        fraction = min(1, abs(x - center) / max(.5, (width - 1) / 2))
        head = level + 5 + round(arch_rise * math.sqrt(1 - fraction ** 2))
        for z in range(north - 1, north + 3):
            rib = z in (north - 1, north + 2)
            if edge < 0 and not rib:
                for y in range(head):
                    role = "plinth" if y <= level + 1 else "column"
                    c.set_block(x, y, z, m.pick(role, x, y, z))
                c.set_block(x, level + 3, z, m.pick("accent", x, level + 3, z))
            # The projecting archivolts are carried back to the jamb by the barrel.
            seat = head if edge >= 0 else level + 5 + int(rib)
            roof = level + 7 + arch_rise
            for y in range(seat, roof + 1):
                if y == roof:
                    role = "trim" if rib else "roof"
                elif y <= seat + 1:
                    role = "accent" if rib and abs(x - center) < 1 else "trim" if rib else "wall"
                else:
                    role = "wall" if rib else "plinth"
                c.set_block(x, y, z, _mountain_ao(m, role, x, y, z, int(not rib and y == seat)))
            # The valley-facing frieze crowns the arch with paired merlons.
            if rib and (edge in (-1, 0) or (x - left + (width + 1) // 2) % 5 in (0, 1)):
                c.set_block(x, roof + 1, z, m.pick("wall", x, roof + 1, z))
                c.set_block(x, roof + 2, z, m.pick("masonry_slab", x, roof + 2, z, type="bottom"))
    for x in (left - 1, left + width):
        for z in (north, north + 1):
            c.set_block(x, level + 4, z, "minecraft:ochre_froglight[axis=y]")


def _mountain_switchback_walls(c, m, deck, width, run, flights, turns):
    """Valley scarp and cliff rockface, with two-step retaining walls between arms."""
    pitch = width + 2
    north = -(flights - 1) * pitch

    def shaft(x, z, cap, role, shadow=0):
        for y in range(cap + 1):
            state = _mountain_ao(m, "plinth" if y < 2 else role, x, y, z, shadow)
            c.set_block(x, y, z, state)

    def parapet(x, z, grade, along):
        shaft(x, z, grade, "wall")
        c.set_block(x, grade, z, m.pick("trim", x, grade, z))
        c.set_block(x, grade + 1, z, m.pick("wall", x, grade + 1, z))
        if along % 5 in (0, 1):
            c.set_block(x, grade + 2, z, m.pick("trim", x, grade + 2, z))

    for x in range(-width, run + width):
        valley = deck[x, width - 1][0]
        parapet(x, width, valley, x)
        # Successive setbacks and blind, darker panels articulate the outward scarp.
        for depth in range(1, 4):
            buttress = x % 7 in (0, 1)
            cap = valley - (depth - 1) * 4 - (0 if buttress else 3)
            if cap >= 0:
                z = width + depth
                shaft(x, z, cap, "plinth" if depth > 1 else "wall", int(not buttress))
                c.set_block(x, cap, z, m.pick("trim" if buttress else "plinth", x, cap, z))
        back = deck[x, north][0]
        # Chisel a ledge into successive courses of rock behind the upper road.
        for depth in range(1, 4):
            z = north - depth
            pilaster = x % 7 in (0, 1) and depth == 1
            cap = back + (3 if pilaster else 1) + depth + int((x // 4) % 3 == 1)
            shaft(x, z, cap, "column" if pilaster else "rock", int(depth == 1 and not pilaster))
            if pilaster:
                c.set_block(x, cap, z, m.pick("trim", x, cap, z))
        for index in range(flights - 1):
            lower_north = -index * pitch
            if (x, lower_north - 1) in deck:
                continue  # The two road strips join at this end.
            low, high = deck[x, lower_north][0], deck[x, lower_north - 3][0]
            parapet(x, lower_north - 2, high, x)
            # A projecting toe with a recessed field beneath the upper curtain.
            pier = x % 6 in (0, 1)
            toe = max(low + 1, high - (2 if pier else 5))
            shaft(x, lower_north - 1, toe, "column" if pier else "wall", int(not pier))
            c.set_block(x, toe, lower_north - 1, m.pick("trim", x, toe, lower_north - 1))

    for edge, dx in ((-width, -1), (run + width - 1, 1)):
        for z in range(north, width):
            # Keep each full-width docking face open to its adjoining road.
            if (edge == -width and 0 <= z < width or
                    edge == (-width if flights % 2 == 0 else run + width - 1)
                    and north <= z < north + width):
                continue
            if (edge, z) in deck:
                grade = deck[edge, z][0]
            else:
                # Seal the exposed two-cell end of an intermediate retaining wall.
                grade = max(deck[edge, zz][0] for zz in range(z - 2, z + 3)
                            if (edge, zz) in deck)
            parapet(edge + dx, z, grade, z)
            if z % 6 in (0, 1):
                cap = max(0, grade - 1)
                shaft(edge + 2 * dx, z, cap, "column")
                c.set_block(edge + 2 * dx, cap, z, m.pick("trim", edge + 2 * dx, cap, z))
    for left, gate_z, level in turns:
        _mountain_turn_gate(c, m, left, width, gate_z, level)


def build_mountain_switchback_rampart(
    width: int = 9, rise: int = 20, *, flights: int = 2, cliff_side: str = "north",
    style: str = "gondor", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Climb a fortified mountainside on parallel traverses joined by vaulted hairpins.

    Width counts clear road lanes. For a north cliff the entry lies at
    (-width, 0, (width-1)//2), and the first traverse climbs east. Upper
    traverses lie successively north, spaced width+2 apart. The two thresholds,
    ordered route, all walkable supports and vaulted turn centers are available in
    stair_ports, stair_route, stair_supports and turning_landings in local coordinates.
    """
    _dimension("width", width, 3)
    _dimension("rise", rise, 2)
    _dimension("flights", flights, 2)
    if flights > rise:
        raise ValueError("each switchback flight needs at least one block of rise")
    sides = ("north", "east", "south", "west")
    if cliff_side not in sides:
        raise ValueError("cliff_side must be north, east, south or west")
    m = _mountain_materials(style, palette, seed)
    run = 2 * ((rise + flights - 1) // flights)
    pitch = width + 2
    mid = (width - 1) // 2
    deck, route, turns, landings = {}, [], [], []
    level = 0
    for i in range(flights):
        north = -pitch * i
        east = i % 2 == 0
        climb = rise // flights + int(i < rise % flights)
        for x in range(-width, run + width):
            distance = x if east else run - 1 - x
            steps = max(0, min(climb, (distance + 2) // 2))
            stair = 0 <= distance < 2 * climb and distance % 2 == 0
            for lane in range(width):
                z = north + lane
                role = "trim" if lane in (0, width - 1) else "floor"
                deck[x, z] = level + steps, ("east" if east else "west") if stair else "", role
        # A centerline follows each arm and crosses the median through its vaulted gate.
        left = run if east else -width
        start = (-width if east else run + width - 1) if i == 0 else (mid - width if east else run + mid)
        end = left + mid if i < flights - 1 else (run + width - 1 if east else -width)
        sign = 1 if east else -1
        for x in range(start if i == 0 else start + sign, end + sign, sign):
            route.append((x, deck[x, north + mid][0], north + mid))
        level += climb
        if i < flights - 1:
            for x in range(left, left + width):
                for z in (north - 2, north - 1):
                    role = "accent" if abs(x - left - mid) <= 1 else "trim"
                    deck[x, z] = level, "", role
            turns.append((left, north - 2, level))
            landings.append((end, level, north - 1))
            route.extend((end, level, z) for z in range(north + mid - 1, north - pitch + mid - 1, -1))

    c = VoxelCanvas()
    for (x, z), (y, facing, role) in deck.items():
        if y:
            c.fill((x, 0, z), (x, y - 1, z), m.pick("rock", x, 0, z))
        if facing:
            state = m.pick("masonry_stair", x, y, z, facing=facing, half="bottom",
                           shape="straight", waterlogged="false")
        else:
            state = m.pick(role, x, y, z)
        c.set_block(x, y, z, state)
    _mountain_switchback_walls(c, m, deck, width, run, flights, turns)
    rotation = sides.index(cliff_side)
    if rotation:
        c = c.rotate_y(rotation)

    def orient(point):
        x, y, z = point
        rx, rz = _stair_quarter(x, z, -rotation)
        return rx, y, rz

    c.stair_supports = {orient((x, row[0], z)) for (x, z), row in deck.items()}
    c.stair_route = [orient(p) for p in route]
    c.stair_ports = {"entry": c.stair_route[0], "exit": c.stair_route[-1]}
    c.turning_landings = [orient(p) for p in landings]
    return c


def _advanced_roof_materials(style: str, palette: PaletteSpec | None, seed: int) -> _Materials:
    """Supply matching structural shapes and keep the Elven roof and its fittings metal-free."""
    presets = {"medieval": None, "gothic": "default_gothic", "fantasy": "arcane_wizard",
               "elven": None}
    if style not in presets:
        raise ValueError("style must be 'medieval', 'gothic', 'fantasy' or 'elven'")
    elven = style == "elven"
    m = _harbor_materials("elven" if elven else "medieval", presets[style], seed)
    if style == "gothic":
        for role, block in (("roof", "deepslate_tiles"), ("roof_stair", "deepslate_tile_stairs"),
                            ("roof_slab", "deepslate_tile_slab")):
            m.roles[role] = {f"minecraft:{block}": 1}
    if style == "fantasy":
        for role, form in (("wood_stair", "stairs"), ("wood_slab", "slab"), ("railing", "fence")):
            m.roles[role] = {f"minecraft:dark_oak_{form}": 1}
    if palette is None:
        return m

    if __package__:
        from .validator import _architecture_shape
    else:
        from validator import _architecture_shape
    forms = {"shutter": "_trapdoor", "door": "_door", "railing": "_fence",
             "masonry_wall": "_wall", "sill": "_slab"}
    solid = {"foundation", "plinth_cap", "wall", "upper_wall", "roof", "trim", "floor", "timber"}
    overrides = load_palette(palette) if isinstance(palette, str) else palette
    for role, choices in overrides.items():
        if role not in m.roles:
            continue
        suffix = "_stairs" if role.endswith("_stair") else "_slab" if role.endswith("_slab") else forms.get(role, "")
        keep = {}
        for state, weight in choices.items():
            block = parse_blockstate(state)[0]
            if (not block.startswith("minecraft:") or block in {"minecraft:chest", "minecraft:trapped_chest"}
                    or not block.endswith(suffix) or elven and not _harbor_elven_state(role, state)):
                continue
            if role in solid and _architecture_shape(state) != "full":
                continue
            if role in {"window", "window_accent"} and not block.endswith(("glass", "glass_pane")):
                continue
            keep[state] = weight
        if any(weight > 0 for weight in keep.values()):
            m.roles[role] = keep
    return m


def _diagonal_house_plan(run, cross, length):
    """Rasterize a centered rectangle bounded by |run*z-x| and |run*x+z|."""
    plan = set()
    z_limit = (run * cross + length) // (run * run + 1)
    for z in range(-z_limit, z_limit + 1):
        left = max(run * z - cross, -((length + z) // run))
        right = min(run * z + cross, (length - z) // run)
        plan.update((x, z) for x in range(left, right + 1))
    return plan


def _diagonal_house_roof(canvas, m, run, cross, length, plate, shell):
    """Close every pitch with full decking, including behind half-block shingles."""
    norm = math.hypot(run, 1)
    verge = math.ceil(1.5 * norm)
    roof = _diagonal_house_plan(run, cross + verge, length + verge)
    peak = plate + math.ceil(cross / norm) + 1
    crest = (run + 1) // 2
    halves = {(x, z): 2 * peak - round(2 * max(0, abs(run * z - x) - crest) / norm)
              for x, z in roof}

    # Continue the walls into both gables. No hidden horizontal attic lid.
    for x, z in shell:
        u = run * z - x
        for y in range(plate, halves[x, z] // 2):
            kingpost = abs(u) <= crest
            brace = abs(abs(u) / norm - (y - plate) * 1.25) < 0.68
            if y == plate or kingpost or brace:
                state = _with_beam_axis(m.pick("timber", x, y, z),
                                        "z" if y == plate else "y")
            else:
                state = m.pick("upper_wall", x, y, z)
            canvas.set_block(x, y, z, state)

    for (x, z), half_height in halves.items():
        y = half_height // 2
        u, v = run * z - x, run * x + z
        sign = 1 if u > 0 else -1
        # Break each diagonal stair course into the same cardinal cadence as its run.
        face_x = (x - z) % (run + 1) == 0
        facing = (("east" if sign > 0 else "west") if face_x
                  else ("north" if sign > 0 else "south"))
        deck = m.pick("roof", x, y - 1, z)
        canvas.set_block(x, y - 1, z, deck)
        adjacent = [halves.get((x + dx, z + dz)) for dx, dz in
                    ((1, 0), (-1, 0), (0, 1), (0, -1))]
        if any(n is not None and n // 2 < y for n in adjacent):
            canvas.set_block(x, y - 2, z, m.pick("roof", x, y - 2, z))
        if abs(u) <= crest:
            canvas.set_block(x, y, z, m.pick("roof", x, y, z))
            canvas.set_block(x, y + 1, z, m.pick("roof_slab", x, y + 1, z, type="bottom"))
        elif half_height % 2:
            canvas.set_block(x, y, z, m.pick("roof_stair", x, y, z, half="bottom",
                                             shape="straight", facing=facing))
        else:
            canvas.set_block(x, y, z, m.pick("roof_slab", x, y, z, type="bottom"))
        if None in adjacent:
            if abs(v) > length:
                # The bargeboard follows the rake past the timbered gable face.
                under = _with_beam_axis(m.pick("timber", x, y - 2, z), "z")
            else:
                under = m.pick("wood_stair", x, y - 2, z, half="top", facing=facing)
            canvas.set_block(x, y - 2, z, under)


def _diagonal_house_window(c, m, anchor, normal, base):
    """Glaze a one-block-deep reveal and return its frame around the inside of the cut."""
    x, z = anchor
    nx, nz = normal
    ix, iz = x - nx, z - nz
    tangent = "z" if nx else "x"
    for y in (base + 2, base + 3):
        c.set_block(x, y, z, "air")
        state = _glazing(m.pick("window", ix, y, iz), east=bool(nz), west=bool(nz),
                         north=bool(nx), south=bool(nx))
        c.set_block(ix, y, iz, state)
        for sign in (-1, 1):
            jx, jz = ix + sign * nz, iz + sign * nx
            c.set_block(jx, y, jz, _with_beam_axis(m.pick("timber", jx, y, jz), "y"))
    for y in (base + 1, base + 4):
        c.set_block(ix, y, iz, _with_beam_axis(m.pick("timber", ix, y, iz), tangent))
    sill = m.pick("sill", x, base + 1, z)
    if parse_blockstate(sill)[0].endswith("_slab"):
        sill = with_properties(sill, type="top")
    c.set_block(x, base + 1, z, sill)


def _diagonal_house_portal(c, m, anchor):
    x, z = anchor
    for dx in (-2, -1, 0, 1, 2):
        c.fill((x + dx, 2, z), (x + dx, 4, z), "air")
        c.set_block(x + dx, 0, z, m.pick("foundation", x + dx, 0, z))
        state = m.pick("plinth_cap", x + dx, 1, z) if dx < 2 else m.pick(
            "masonry_stair", x + dx, 1, z, facing="west", half="bottom")
        c.set_block(x + dx, 1, z, state)
    for side in (-1, 1):
        for y in range(1, 6):
            role = "plinth_cap" if y == 1 else "timber"
            c.set_block(x, y, z + side, _with_beam_axis(m.pick(role, x, y, z + side), "y"))
        c.set_block(x, 0, z + side, m.pick("foundation", x, 0, z + side))
    c.set_block(x, 5, z, _with_beam_axis(m.pick("timber", x, 5, z), "z"))
    door = m.pick("door", x, 2, z, facing="east", half="lower", open="false")
    c.set_block(x, 2, z, door)
    c.set_block(x, 3, z, with_properties(door, half="upper"))


def _diagonal_house_joinery(c, m, shell, plan, run, cross, length, floors):
    """Use the outward cardinal face of each raster step for the bay's opening."""
    norm = math.hypot(run, 1)
    for gable, sign in ((True, 1), (True, -1), (False, 1), (False, -1)):
        nx, nz = (sign, 0) if gable else (0, sign)
        radius = cross if gable else length
        stations = []
        for x, z in shell:
            u, v = run * z - x, run * x + z
            across, outward = (u, v) if gable else (v, u)
            if (sign * outward > (length if gable else cross) - run and
                    (x + nx, z + nz) not in plan):
                stations.append((across, x, z))

        def nearest(target):
            _, x, z = min(stations, key=lambda p: (abs(p[0] - target), p))
            return x, z

        count = max(1, round(2 * radius / (norm * 5)))
        targets = [radius * ((2 * i + 1) / count - 1) for i in range(count)]
        door_face = gable and sign == 1
        for storey in range(floors):
            base = 1 + 5 * storey
            # Break selected outside elbows with paired corbels and half-height lips.
            # The continuous timber plate behind them still closes the diagonal wall.
            inward = ("west" if nx > 0 else "east") if nx else ("north" if nz > 0 else "south")
            for post in range(1, count):
                x, z = nearest(radius * (2 * post / count - 1))
                x, z = x + nx, z + nz
                if door_face and not storey:
                    continue
                c.set_block(x, base + 4, z, m.pick("wood_stair", x, base + 4, z,
                                                  facing=inward, half="top"))
                c.set_block(x, base + 5, z, m.pick("wood_slab", x, base + 5, z, type="bottom"))
            for target in targets:
                if door_face and not storey and abs(target) < 3 * norm:
                    continue
                _diagonal_house_window(c, m, nearest(target), (nx, nz), base)
        if door_face:
            portal = nearest(0)
    _diagonal_house_portal(c, m, portal)


def _diagonal_house_stairs(c, m, floors):
    """Stack five-riser flights with a common return aisle beside the open well."""
    # Small plans sometimes place a recessed window jamb on the preferred landing.
    # The central aisle has space to shift the whole flight without cutting any jamb.
    z = next((row for row in (-1, 0, 1)
              if all((x, y, row) not in c.blocks for x in range(-3, 4)
                     for y in (2, 3, 4, 5, 7, 8, 9, 10))), 0)
    for storey in range(floors - 1):
        base = 1 + 5 * storey
        for x in range(-2, 3):
            y = base + x + 3
            c.fill((x, y + 1, z), (x, y + 3, z), "air")
            c.set_block(x, y - 1, z, m.pick("floor", x, y - 1, z))
            c.set_block(x, y, z, m.pick("wood_stair", x, y, z, facing="east", half="bottom"))
        # Cap the far rim of the well while leaving both ends and the return aisle open.
        for x in (-1, 0, 1):
            c.set_block(x, base + 6, z - 1, m.pick("railing", x, base + 6, z - 1))


def _diagonal_house_lights(c, m, run, interior, floors):
    """Stand the room lights on timber within the rear bay, clear of the stair well."""
    for storey in range(floors):
        base = 1 + 5 * storey
        candidates = [(run * x + z, abs(run * z - x), x, z) for x, z in interior
                      if abs(z) >= 3 and all((x, base + h, z) not in c.blocks for h in (1, 2, 3))]
        if candidates:
            _, _, x, z = min(candidates)
            c.set_block(x, base + 1, z, m.pick("trim", x, base + 1, z))
            state = m.pick("light", x, base + 2, z)
            name = parse_blockstate(state)[0]
            if name in ("minecraft:lantern", "minecraft:soul_lantern"):
                state = with_properties(state, hanging="false")
            elif name == "minecraft:end_rod":
                state = with_properties(state, facing="up")
            c.set_block(x, base + 2, z, state)


def build_diagonal_half_timber_house(
    span: int = 13, depth: int = 11, floors: int = 2, *, angle_mode: str = "45deg",
    style: str = "medieval", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Build a centered half-timber house with a stepped diagonal ridge along +X,+Z.

    Span and depth are measured across and along the ridge, respectively. The
    masonry bed is at Y=0. Finished floors are at Y=1,6,... and the positive
    gable opens east. The form works on both 1:1 and shallower 2:1 grids.
    """
    _dimension("span", span, 9)
    _dimension("depth", depth, 9)
    _dimension("floors", floors, 1)
    ratios = {"45deg": 1, "26.5deg": 2}
    if angle_mode not in ratios:
        raise ValueError("angle_mode must be '45deg' (1:1) or '26.5deg' (2:1)")
    run = ratios[angle_mode]
    m = _advanced_roof_materials(style, palette, seed)
    scale = math.hypot(run, 1)
    cross, length = math.floor(span * scale / 2), math.floor(depth * scale / 2)
    plan = _diagonal_house_plan(run, cross, length)
    shell = {(x, z) for x, z in plan
             if abs(run * z - x) > cross - run - 1 or abs(run * x + z) > length - run - 1}
    c = VoxelCanvas()
    for x, z in plan:
        c.set_block(x, 0, z, m.pick("foundation", x, 0, z))
        u, v = run * z - x, run * x + z
        gable = length - abs(v) < cross - abs(u)
        a, radius = (u, cross) if gable else (v, length)
        bays = max(1, round(2 * radius / (scale * 5)))
        bay_pos = (a + radius) * bays / (2 * radius)
        post = abs(bay_pos - round(bay_pos)) * (2 * radius / bays) < 0.56 * scale
        for level in range(floors):
            base = 1 + 5 * level
            if (x, z) not in shell:
                c.set_block(x, base, z, m.pick("floor", x, base, z))
                continue
            beam_axis = "z" if gable else "x"
            footing = (m.pick("plinth_cap", x, base, z) if level == 0 else
                       _with_beam_axis(m.pick("timber", x, base, z), beam_axis))
            c.set_block(x, base, z, footing)
            for h in range(1, 5):
                brace = abs(bay_pos % 1 - (h - 0.5) / 4) * (2 * radius / bays) < 0.56 * scale
                if post or h == 4 or brace:
                    state = _with_beam_axis(m.pick("timber", x, base + h, z),
                                            beam_axis if h == 4 else "y")
                else:
                    state = m.pick("upper_wall", x, base + h, z)
                c.set_block(x, base + h, z, state)
    _diagonal_house_roof(c, m, run, cross, length, 1 + 5 * floors, shell)
    _diagonal_house_joinery(c, m, shell, plan, run, cross, length, floors)
    _diagonal_house_stairs(c, m, floors)
    _diagonal_house_lights(c, m, run, plan - shell, floors)
    return c


def _corner_house_station(x, z, radius, bend, sine, cosine):
    """Return distance along the bent frontage and distance on its local normal."""
    side_x = abs(x)
    tangent = side_x * cosine - z * sine
    if tangent > 0:
        station = radius * bend + tangent
        normal = side_x * sine + z * cosine
    else:
        station = radius * math.atan2(side_x, z)
        normal = math.hypot(x, z)
    return math.copysign(station, x), normal


def _corner_house_rim(plan):
    # The diagonal neighbors give a continuous wall where the curve changes grid rows.
    return {(x, z) for x, z in plan if any(
        (x + dx, z + dz) not in plan for dx in (-1, 0, 1) for dz in (-1, 0, 1))}


def _corner_house_facing(dx, dz):
    if abs(dx) > abs(dz):
        return "east" if dx > 0 else "west"
    return "south" if dz > 0 else "north"


def _corner_house_enclosure(c, m, stations, plan, rim, radius, end, bay, y0, turret):
    """Frame the street bays, octagonal oriel, back wall and hipped wing ends."""
    for x, z in sorted(rim):
        s, r = stations[x, z]
        angle = math.atan2(x, z)
        axis = "x" if abs(math.cos(angle)) >= abs(math.sin(angle)) else "z"
        # Along a wing end, the window and its framing run across the building.
        station = s
        if abs(s) > end - 1.2:
            station = r - (radius - 4)
            axis = "z" if axis == "x" else "x"
        distance = abs(station - round(station / bay) * bay)
        is_oriel = (x, z) in turret and z >= radius
        if is_oriel:
            # Each of the three principal facets has a light and two corner posts.
            front = z == radius + 3
            axis = "x" if front else "z"
            window = x == 0 if front else abs(x) == 2 and z == radius + 1
            post = not window
        else:
            window = distance < 1.05
            post = distance >= bay / 2 - 0.59

        for dy in range(6):
            y = y0 + dy
            brace = (not is_oriel and y0 and 1 <= dy <= 2
                     and abs(distance - 0.8 * dy) < 0.44)
            if y == 0:
                state = m.pick("foundation", x, y, z)
            elif dy == 0 or post or brace:
                state = _with_beam_axis(m.pick("timber", x, y, z), axis if dy == 0 else "y")
            elif window and dy in (2, 3, 4):
                raw = m.pick("window_accent" if dy == 4 else "window", x, y, z)
                state = _glazing(raw, east=(x + 1, z) in rim, west=(x - 1, z) in rim,
                                 south=(x, z + 1) in rim, north=(x, z - 1) in rim)
            else:
                role = "upper_wall" if y0 else ("plinth_cap" if dy == 1 else "wall")
                state = m.pick(role, x, y, z)
            c.set_block(x, y, z, state)
        if y0 and (is_oriel or r >= radius - 1.4):
            # The sill and open shutter occupy the street side of the frame.
            nx, nz = (x, z - radius - 1) if is_oriel else (x, z)
            facing = _corner_house_facing(nx, nz)
            off_x, off_z = {"east": (1, 0), "west": (-1, 0), "north": (0, -1),
                            "south": (0, 1)}[facing]
            px, pz = x + off_x, z + off_z
            if window and (px, pz) not in plan:
                c.set_block(px, y0 + 1, pz, m.pick("wood_slab", px, y0 + 1, pz, type="top"))
            elif is_oriel and z == radius + 3 and (px, pz) not in plan:
                for h in (y0 + 2, y0 + 3):
                    c.set_block(px, h, pz, m.pick("shutter", px, h, pz, open="true", facing=facing))


def _corner_house_arcade(c, m, stations, outer, radius, end, bay):
    """Cut the colonnade to the same arc stations as the timber frame above it."""
    for x, z in sorted(outer):
        station, normal = stations[x, z]
        if normal < radius - 1.38:
            continue
        dx = (station + end) % bay
        pier_distance = min(dx, bay - dx)
        if pier_distance < 0.65:
            for y in range(1, 6):
                role = "foundation" if y in (1, 5) else "plinth_cap"
                c.set_block(x, y, z, m.pick(role, x, y, z))
        else:
            half_bay = bay / 2
            u = min(1, (half_bay - pier_distance) / (half_bay - 0.55))
            soffit = 3 + math.floor(2.7 * math.sqrt(1 - u * u))
            angle = math.atan2(x, z)
            sign = 1 if dx < half_bay else -1
            inward = _corner_house_facing(-sign * math.cos(angle), sign * math.sin(angle))
            for y in range(soffit, 6):
                if y == soffit and pier_distance < half_bay - 0.6:
                    raw = m.pick("masonry_stair", x, y, z, facing=inward, half="top")
                else:
                    raw = m.pick("plinth_cap", x, y, z)
                c.set_block(x, y, z, raw)

    # Two stone brackets spring from the central arch shoulders. Their tips carry
    # the projecting window seat, leaving the shop entrance beneath it clear.
    for x in (-2, 2):
        for extension in (1, 2):
            y, z = 3 + extension, radius + extension
            c.set_block(x, y, z, m.pick("masonry_stair", x, y, z, facing="north", half="top"))
    door_z = radius - 3
    c.fill((0, 1, door_z - 1), (0, 3, door_z + 1), "air")
    door = m.pick("door", 0, 1, door_z, half="lower", facing="south", open="false")
    c.set_block(0, 1, door_z, door)
    c.set_block(0, 2, door_z, with_properties(door, half="upper"))
    c.set_block(0, 4, door_z, _with_beam_axis(m.pick("timber", 0, 4, door_z), "x"))


def _corner_house_stair(c, m, radius, floors):
    # The adjacent return flights share a two-cell landing. Cut the headroom
    # from the upper deck before placing the final tread into its opening.
    back, front = radius - 6, radius - 5
    for level in range(floors - 1):
        base = level * 6
        for x, step, z, facing in ((-1, 1, back, "east"), (0, 2, back, "east"),
                                   (1, 3, back, "east"), (1, 4, front, "west"),
                                   (0, 5, front, "west"), (-1, 6, front, "west")):
            y = base + step
            c.fill((x, y + 1, z), (x, y + 3, z), "air")
            c.set_block(x, y, z, m.pick("wood_stair", x, y, z, facing=facing, half="bottom"))
            c.set_block(x, y - 1, z, m.pick("trim", x, y - 1, z))
        for z in (back, front):
            c.fill((2, base + 4, z), (2, base + 6, z), "air")
            c.set_block(2, base + 3, z, m.pick("floor", 2, base + 3, z))
            c.set_block(2, base + 2, z, m.pick("timber", 2, base + 2, z))


def _corner_house_roof(c, m, stations, upper_rim, radius, end, bend, eave, style):
    """Join the curved hipped roof and radial oriel cap as one flashed skin."""
    pitched = {"gothic": 1.45, "elven": 1.05}.get(style, 1.20)
    cone_pitch = pitched + 0.55
    surface = {}
    for (x, z), (s, r) in stations.items():
        outer, inner, end_inset = radius + 1.5 - r, r - (radius - 9.5), end + 1.5 - abs(s)
        depth = min(outer, inner, end_inset)
        height = -1
        if depth >= 0:
            angle = max(-bend, min(bend, math.atan2(x, z)))
            if depth == end_inset:
                sign = 1 if s < 0 else -1
                dx, dz = sign * math.cos(angle), -sign * math.sin(angle)
            else:
                sign = -1 if outer < inner else 1
                dx, dz = sign * math.sin(angle), sign * math.cos(angle)
            height = pitched * depth
            facing = _corner_house_facing(dx, dz)
            crest = abs(outer - inner) < 1.0 and end_inset >= min(outer, inner)
        oz = z - radius - 1
        octagonal = max(abs(x), abs(oz), (abs(x) + abs(oz)) / math.sqrt(2))
        if octagonal <= 3.65:
            cone = 0.8 + cone_pitch * (3.65 - octagonal)
            if cone >= height:
                height = cone
                facing = _corner_house_facing(-x, -oz)
                crest = x == oz == 0
        if height >= 0:
            surface[x, z] = eave + math.floor(height), height % 1, facing, crest

    for (x, z), (y, fraction, facing, crest) in surface.items():
        adjacent = [surface[n][0] for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))
                    if n in surface]
        bottom = min([y] + adjacent) - 1
        if (x, z) in upper_rim:
            for h in range(eave, bottom):
                c.set_block(x, h, z, m.pick("trim", x, h, z))
        for h in range(bottom, y):
            c.set_block(x, h, z, m.pick("roof", x, h, z))
        if crest or fraction < 0.24:
            state = m.pick("roof_slab", x, y, z, type="bottom")
        else:
            state = m.pick("roof_stair", x, y, z, facing=facing, half="bottom")
        c.set_block(x, y, z, state)
    apex_z = radius + 1
    apex = surface[0, apex_z][0]
    c.set_block(0, apex, apex_z, m.pick("roof", 0, apex, apex_z))
    c.set_block(0, apex + 1, apex_z, m.pick("ridge", 0, apex + 1, apex_z))
    c.set_block(0, apex + 2, apex_z, m.pick("finial", 0, apex + 2, apex_z))


def build_curved_corner_townhouse(
    radius: int = 11, floors: int = 3, *, arc_degrees: float = 90,
    style: str = "medieval", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Bend two tangent wings around a street corner with a cantilevered oriel.

    The center of curvature is (0,0) in X/Z. The central door faces south at
    (0,1,radius-3). The ground arcade follows the outer radius. Six-block
    storeys contain connected turning stairs. Use radius >= 9, floors >= 2,
    and a 45–180 degree bend between the tangent wings.
    """
    _dimension("radius", radius, 9)
    _dimension("floors", floors, 2)
    if type(arc_degrees) not in (int, float) or not 45 <= arc_degrees <= 180:
        raise ValueError("arc_degrees must be a number between 45 and 180")
    m = _advanced_roof_materials(style, palette, seed)
    c = VoxelCanvas()
    bend = math.radians(arc_degrees / 2)
    sine, cosine = math.sin(bend), math.cos(bend)
    end = radius * bend + 5
    bays = 2 * max(1, round((2 * end / 5.6 - 1) / 2)) + 1
    bay = 2 * end / bays
    limit = radius + 8
    stations = {(x, z): _corner_house_station(x, z, radius, bend, sine, cosine)
                for x in range(-limit, limit + 1) for z in range(-8, radius + 6)}
    main = {p for p, (s, r) in stations.items()
            if abs(s) <= end + 0.45 and radius - 8.45 <= r <= radius + 0.45}
    shop = {p for p in main if stations[p][1] <= radius - 2.55}
    turret = {(x, radius + 1 + dz) for x in range(-2, 3) for dz in range(-2, 3)
              if abs(x) + abs(dz) <= 3}
    upper = main | turret
    upper_rim = _corner_house_rim(upper)
    pavement = {p for p, (s, r) in stations.items()
                if abs(s) <= end + 0.45 and radius - 8.45 <= r <= radius + 1.45}
    for x, z in sorted(pavement):
        role = "foundation" if (x, z) in shop else "plinth_cap"
        c.set_block(x, 0, z, m.pick(role, x, 0, z))
    _corner_house_enclosure(c, m, stations, shop, _corner_house_rim(shop), radius, end, bay, 0, set())
    _corner_house_arcade(c, m, stations, _corner_house_rim(main), radius, end, bay)
    for level in range(1, floors):
        y = 6 * level
        for x, z in sorted(upper):
            c.set_block(x, y, z, m.pick("floor", x, y, z))
        _corner_house_enclosure(c, m, stations, upper, upper_rim, radius, end, bay, y, turret)
        lamp = m.pick("light", 0, y - 1, radius + 1)
        c.set_block(0, y - 1, radius + 1, _suspended_light(lamp))
    _corner_house_roof(c, m, stations, upper_rim, radius, end, bend, floors * 6, style)
    _corner_house_stair(c, m, radius, floors)
    return c


def _mansard_elevation(c, m, span, height, origin, tangent, normal, *, street=False):
    """Build the rusticated base, tall glazed bays and projecting eave bed."""
    ox, oz = origin
    tx, tz = tangent
    nx, nz = normal
    bays = max(1, (span - 2) // 5)
    centers = [round((span - 1) * (2 * bay + 1) / (2 * bays)) for bay in range(bays)]
    if street:
        centers = [mid for mid in centers if abs(mid - span // 2) >= 4]
    facing = {(0, 1): "south", (0, -1): "north", (1, 0): "east", (-1, 0): "west"}[normal]
    inward = {"south": "north", "north": "south", "east": "west", "west": "east"}[facing]
    half = int(span >= 15)
    for u in range(span):
        x, z = ox + tx * u, oz + tz * u
        distance = min((abs(u - mid) for mid in centers), default=span)
        edge = min(u, span - 1 - u)
        for y in range(1, height + 1):
            role = "wall" if y < height // 2 else "upper_wall"
            if y == 1 or y == height - 1:
                role = "plinth_cap"
            elif edge <= (y // 2) % 2:
                role = "trim"
            window_head = height - 2 - int(distance > 0)
            if distance <= half and 3 <= y <= window_head:
                role = "window_accent" if y == window_head else "window"
                state = _glazing(m.pick(role, x, y, z), east=bool(tx), west=bool(tx),
                                 north=bool(tz), south=bool(tz))
            else:
                state = m.pick(role, x, y, z)
            c.set_block(x, y, z, state)

        # The sill returns to the wall. Each alternating corner course touches
        # its projecting quoin, and each dentil bears against the eave bed.
        xx, zz = x + nx, z + nz
        if distance <= half:
            c.set_block(xx, 2, zz, m.pick("masonry_slab", xx, 2, zz, type="top"))
        if edge == 0:
            for y in range(1, height - 1, 2):
                c.set_block(xx, y, zz, m.pick("plinth_cap", xx, y, zz))
        if u % 3 == 0 or edge == 0:
            c.set_block(xx, height - 1, zz,
                        m.pick("masonry_stair", xx, height - 1, zz, facing=inward, half="top"))
        c.set_block(xx, height, zz, m.pick("trim", xx, height, zz))


def _mansard_portico(c, m, cx, depth, height):
    """A recessed south door beneath a columned loggia and its triangular pediment."""
    door_z, columns_z = depth - 2, depth + 2
    beam = max(4, min(9, height - 3))
    for x in range(cx - 3, cx + 4):
        for z in range(depth - 1, columns_z + 2):
            role = "foundation" if abs(x - cx) == 3 or z == columns_z + 1 else "floor"
            c.set_block(x, 0, z, m.pick(role, x, 0, z))
    for dx in (-1, 0, 1):
        x = cx + dx
        for y in range(1, 5):
            c.set_block(x, y, depth - 1, "minecraft:air")
            c.set_block(x, y, door_z, m.pick("trim", x, y, door_z))
        c.set_block(x, 0, door_z, m.pick("floor", x, 0, door_z))
    door = m.pick("door", cx, 1, door_z)
    for y, half in ((1, "lower"), (2, "upper")):
        c.set_block(cx, y, door_z, with_properties(door, facing="south", half=half,
                                                  hinge="left", open="false", powered="false"))
    c.set_block(cx, 3, door_z, _glazing(m.pick("window_accent", cx, 3, door_z), east=True,
                                       west=True, north=False, south=False))
    for x in (cx - 2, cx + 2):
        for z in (depth, depth + 1):
            c.set_block(x, 1, z, m.pick("plinth_cap", x, 1, z))
            c.set_block(x, 2, z, m.pick("masonry_wall", x, 2, z))
        for z in (depth - 1, columns_z):
            for y in range(1, beam):
                role = "plinth_cap" if y in (1, beam - 1) else "masonry_wall"
                c.set_block(x, y, z, m.pick(role, x, y, z))
    for dx in range(-3, 4):
        x = cx + dx
        top = beam + max(0, 2 - abs(dx))
        for z in range(depth - 1, columns_z + 1):
            c.set_block(x, beam, z, m.pick("trim", x, beam, z))
            for y in range(beam + 1, top + 1):
                c.set_block(x, y, z, m.pick("upper_wall", x, y, z))
            y = top + 1
            if abs(dx) in (1, 2):
                face = "east" if dx < 0 else "west"
                state = m.pick("masonry_stair", x, y, z, facing=face, half="bottom")
            else:
                state = m.pick("masonry_slab", x, y, z, type="bottom")
            c.set_block(x, y, z, state)
        if abs(dx) >= 2:
            c.set_block(x, beam, columns_z + 1,
                        m.pick("masonry_slab", x, beam, columns_z + 1, type="top"))
    c.set_block(cx, beam - 1, depth, _suspended_light(m.pick("light", cx, beam - 1, depth)))


def _mansard_attic_stair(c, m, width, depth, height):
    """Turn below the attic along the room's edges and cut three blocks over each tread."""
    west, east, north, south = 2, width - 3, 2, depth - 3
    path = ([(west, z) for z in range(south, north - 1, -1)]
            + [(x, north) for x in range(west + 1, east + 1)]
            + [(east, z) for z in range(north + 1, south + 1)]
            + [(x, south) for x in range(east - 1, west, -1)])
    facing = {(0, -1): "north", (1, 0): "east", (0, 1): "south", (-1, 0): "west"}
    index, level = 0, 1
    while level <= height:
        x, z = path[index % len(path)]
        previous = path[(index - 1) % len(path)]
        following = path[(index + 1) % len(path)]
        direction = following[0] - x, following[1] - z
        landing = index > 0 and direction != (x - previous[0], z - previous[1])
        y = level - int(landing)
        if height - 3 <= y < height:
            c.set_block(x, height, z, "minecraft:air")
        if landing:
            c.set_block(x, y, z, m.pick("floor", x, y, z))
        else:
            c.set_block(x, y, z, m.pick("wood_stair", x, y, z, facing=facing[direction],
                                        half="bottom", shape="straight"))
            level += 1
        c.set_block(x, y - 1, z, m.pick("timber", x, y - 1, z))
        index += 1


def _mansard_cover(c, m, width, depth, eave):
    """Rise two blocks per lower inset and half a block per upper inset on all four hips."""
    short = min(width, depth)
    lower = max(2, min(4, (short + 1) // 5))
    upper = min(4, 2 * (((short + 1) // 2 - lower - 1) // 2))

    def top_half(t):
        return 2 * (eave + 1) + 4 * min(t, lower) + min(max(t - lower, 0), upper)

    for x in range(-1, width + 1):
        for z in range(-1, depth + 1):
            distances = (x + 1, width - x, z + 1, depth - z)
            t = min(distances)
            top = top_half(t)
            high, low = (top - 1) // 2, (top_half(max(0, t - 1)) - 1) // 2
            # Start at the neighboring course's top voxel to seal steep risers.
            for y in range(low, high + 1):
                role = "roof"
                if t == lower and y == high:
                    role = "trim"
                state = m.pick(role, x, y, z)
                if y == high and top % 2:
                    state = m.pick("roof_slab", x, y, z, type="bottom")
                c.set_block(x, y, z, state)
    rim = lower + upper
    xmin, xmax, zmin, zmax = rim - 1, width - rim, rim - 1, depth - rim
    crest = top_half(rim) // 2
    for x in range(xmin, xmax + 1):
        for z in range(zmin, zmax + 1):
            if x not in (xmin, xmax) and z not in (zmin, zmax):
                continue
            corner = x in (xmin, xmax) and z in (zmin, zmax)
            role = "plinth_cap" if corner else "roof_slab"
            state = m.pick(role, x, crest, z)
            c.set_block(x, crest, z, state if corner else with_properties(state, type="bottom"))
            if corner:
                c.set_block(x, crest + 1, z, m.pick("finial", x, crest + 1, z))


def _mansard_dormer(c, m, origin, normal, eave):
    """Glaze the front, cut the attic sightline and tie both cheeks and hood into the skirt."""
    ox, oz = origin
    nx, nz = normal
    tx, tz = abs(nz), abs(nx)

    def point(u, v):
        return ox + tx * u - nx * v, oz + tz * u - nz * v

    for v in range(3):
        for u in (-1, 0, 1):
            x, z = point(u, v)
            c.set_block(x, eave, z, m.pick("floor", x, eave, z))
            for h in range(1, 5):
                y = eave + h
                if u:
                    role = "trim" if v == 0 else "upper_wall"
                    state = m.pick(role, x, y, z)
                elif v == 0 and h in (2, 3):
                    role = "window_accent" if h == 3 else "window"
                    state = _glazing(m.pick(role, x, y, z), east=bool(tx), west=bool(tx),
                                     north=bool(tz), south=bool(tz))
                elif v == 0:
                    state = m.pick("trim", x, y, z)
                else:
                    state = "minecraft:air"
                c.set_block(x, y, z, state)
    for u in (-1, 0, 1):
        x, z = point(u, -1)
        c.set_block(x, eave + 1, z, m.pick("masonry_slab", x, eave + 1, z, type="top"))
    # At v=2 the ridge backing meets intact sheathing in the neighboring
    # v=3 column. Extending the gable past that joint would foul the attic.
    for v in range(-1, 3):
        for u in range(-2, 3):
            x, z = point(u, v)
            y = eave + 5 - abs(u)
            if u:
                inward = ("east" if tx else "south") if u < 0 else ("west" if tx else "north")
                role = "masonry_stair" if v == -1 else "roof_stair"
                state = m.pick(role, x, y, z, facing=inward, half="bottom", shape="straight")
            else:
                state = m.pick("masonry_slab" if v == -1 else "roof_slab", x, y, z, type="bottom")
            c.set_block(x, y, z, state)
            if v >= 0 or u == 0:
                if c.get_block(x, y - 1, z) == "minecraft:air":
                    c.set_block(x, y - 1, z, m.pick("roof", x, y - 1, z))


def build_mansard_roof_pavilion(
    width: int = 19, depth: int = 15, wall_height: int = 10, *, with_dormers: bool = True,
    style: str = "gothic", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """French pavilion with a four-sided double-pitch roof and a south-facing pedimented portico.

    The footprint is 0..width-1 by 0..depth-1. The roof projects one block and
    the portico reaches z=depth+3. A stair from the southwest rises into the attic.
    """
    _dimension("width", width, 11)
    _dimension("depth", depth, 11)
    _dimension("wall_height", wall_height, 6)
    if not isinstance(with_dormers, bool):
        raise ValueError("with_dormers must be a boolean")
    m = _advanced_roof_materials(style, palette, seed)
    c = VoxelCanvas()
    for x in range(-1, width + 1):
        for z in range(-1, depth + 1):
            inside = 0 < x < width - 1 and 0 < z < depth - 1
            c.set_block(x, 0, z, m.pick("floor" if inside else "foundation", x, 0, z))
            if inside:
                c.set_block(x, wall_height, z, m.pick("floor", x, wall_height, z))
    _mansard_elevation(c, m, width, wall_height, (0, 0), (1, 0), (0, -1))
    _mansard_elevation(c, m, width, wall_height, (0, depth - 1), (1, 0), (0, 1), street=True)
    _mansard_elevation(c, m, depth, wall_height, (0, 0), (0, 1), (-1, 0))
    _mansard_elevation(c, m, depth, wall_height, (width - 1, 0), (0, 1), (1, 0))
    _mansard_portico(c, m, width // 2, depth, wall_height)
    for x in (width // 3, width - 1 - width // 3):
        y, z = wall_height - 1, depth // 2
        c.set_block(x, y, z, _suspended_light(m.pick("light", x, y, z)))
    _mansard_attic_stair(c, m, width, depth, wall_height)
    eave = wall_height + 1
    _mansard_cover(c, m, width, depth, eave)
    if with_dormers:
        for span, normals in ((width, ((0, -1), (0, 1))), (depth, ((-1, 0), (1, 0)))):
            centers = [span // 2]
            if span >= (15 if normals[0][1] else 19):
                centers = [span // 4, span - 1 - span // 4]
            for mid in centers:
                for nx, nz in normals:
                    origin = (mid, -1 if nz < 0 else depth) if nz else (-1 if nx < 0 else width, mid)
                    _mansard_dormer(c, m, origin, (nx, nz), eave)
    return c


def _gambrel_section(width, eave):
    """Eave-to-ridge stations. The lower rafters rise 2:1, the upper ones 1:2."""
    run = (width + 1) // 2
    knee = max(2, round(run / 3))
    def half_rise(d):
        return 4 * min(d, knee) + max(0, d - knee)

    section = {}
    for x in range(-1, width + 1):
        inset = min(x + 1, width - x)
        height = half_rise(inset)
        deck = eave + half_rise(max(0, inset - 1)) // 2 - 1
        section[x] = (deck, eave + height // 2, height % 2)
    return knee, section


def _gambrel_roof(c, m, width, depth, section, knee, frames):
    """Close the long knee joints and expose the principal rafters under the deck."""
    mid = (width - 1) / 2
    for x, (deck, top, half) in section.items():
        inset = min(x + 1, width - x)
        facing = "east" if x < mid else "west"
        # The hood's central shingles cantilever progressively beyond the main verge.
        verge = depth + max(0, 2 - int(abs(x - mid)) // 2)
        for z in range(-1, verge + 1):
            for y in range(deck, top + 1):
                state = m.pick("roof", x, y, z)
                if y == top and inset < knee:
                    state = m.pick("roof_stair", x, y, z, facing=facing, half="bottom",
                                   shape="straight")
                c.set_block(x, y, z, state)
            if half or abs(x - mid) <= 0.5:
                c.set_block(x, top + 1, z, m.pick("roof_slab", x, top + 1, z, type="bottom"))
            if z in (-1, verge) or z in frames:
                c.set_block(x, deck - 1, z, _with_beam_axis(m.pick("timber", x, deck - 1, z), "x"))
        if inset in (0, knee) or abs(x - mid) <= 0.5:
            for z in range(-1, verge + 1):
                c.set_block(x, deck - 1, z, _with_beam_axis(m.pick("timber", x, deck - 1, z), "z"))

    cx = (width - 1) // 2
    # On a narrow roof move the collar one station inboard for loft headroom.
    collar = max(section[knee - 1][0] - 1, section[-1][1] + 2)
    left = next(x for x in range(knee - 1, cx + 1) if section[x][0] - 1 >= collar)
    right = width - 1 - left
    for z in frames[1:-1]:
        for x in range(left, right + 1):
            c.set_block(x, collar, z, _with_beam_axis(m.pick("timber", x, collar, z), "x"))
        for y in range(collar + 1, section[cx][0]):
            c.set_block(cx, y, z, _with_beam_axis(m.pick("timber", cx, y, z), "y"))
        # Paired struts spring from the collar into the shallow crown rafters.
        for side in (-1, 1):
            previous = collar
            for offset in range(1, cx - left + 1):
                x = cx + side * offset
                soffit = section[x][0] - 1
                top = min(collar + offset, soffit)
                for y in range(min(previous, top), max(previous, top) + 1):
                    c.set_block(x, y, z, _with_beam_axis(m.pick("timber", x, y, z), "x"))
                if top == soffit:
                    break
                previous = top


def _gambrel_loft(c, m, width, depth, loft, frames):
    """A rear storage floor narrows to a guarded loading gallery above the cart aisle."""
    cx = (width - 1) // 2
    rear_end = max(5, depth // 2)
    for z in range(1, depth + 2):
        for x in range(1, width - 1):
            if z <= rear_end or abs(x - cx) <= 2:
                c.set_block(x, loft, z, m.pick("floor", x, loft, z))
                if z in frames or z in (rear_end, depth + 1):
                    c.set_block(x, loft - 1, z, _with_beam_axis(m.pick("timber", x, loft - 1, z), "x"))
                if z == rear_end and abs(x - cx) > 2:
                    c.set_block(x, loft + 1, z, m.pick("railing", x, loft + 1, z,
                                                       east="true", west="true"))
                if z > rear_end and z != depth - 1 and abs(x - cx) == 2:
                    c.set_block(x, loft + 1, z, m.pick("railing", x, loft + 1, z,
                                                       north="true", south="true"))

    # Two stair strings start at the open end of the rear floor. The cut follows
    # the incline to preserve usable decking over the foot of the stair.
    for y in range(2, loft + 1):
        z = 3 + loft - y
        for x in (2, 3):
            for clear_y in range(y + 1, y + 4):
                c.set_block(x, clear_y, z, "air")
            c.set_block(x, y - 1, z, m.pick("floor", x, y - 1, z))
            c.set_block(x, y, z, m.pick("wood_stair", x, y, z, facing="north",
                                       half="bottom", shape="straight"))
        if y >= loft - 3 and z <= rear_end:
            for x in (1, 4):
                c.set_block(x, loft + 1, z, m.pick("railing", x, loft + 1, z,
                                                   north="true", south="true"))
    for x in (2, 3):
        c.fill((x, loft + 1, 2), (x, loft + 3, 2), "air")


def _gambrel_hoist(c, m, cx, depth, loft, crest):
    """A projecting loading door, pulley beam and slung timber hook below the hood."""
    front = depth - 1
    for x in range(cx - 2, cx + 3):
        for y in range(loft + 1, loft + 5):
            if abs(x - cx) == 2 or y == loft + 4:
                c.set_block(x, y, front, _with_beam_axis(m.pick("timber", x, y, front),
                                                         "x" if y == loft + 4 else "y"))
            else:
                c.set_block(x, y, front, "air")
        # The open leaves sit against the facade on either side of the loading hatch.
        if abs(x - cx) == 2:
            for y in range(loft + 1, loft + 4):
                c.set_block(x, y, depth, m.pick("shutter", x, y, depth, facing="south",
                                               half="bottom", open="true"))
            bracket = max(4, loft - 2)
            c.set_block(x, bracket, depth, m.pick("wood_stair", x, bracket, depth,
                                                 facing="north", half="top", shape="straight"))
    boom = crest - 3
    for z in range(front - 2, depth + 4):
        c.set_block(cx, boom, z, _with_beam_axis(m.pick("timber", cx, boom, z), "z"))
    for z in (front, depth + 1):
        for y in range(boom + 1, crest):
            c.set_block(cx, y, z, _with_beam_axis(m.pick("timber", cx, y, z), "y"))
    tip = depth + 3
    for y in range(loft + 3, boom):
        c.set_block(cx, y, tip, m.pick("railing", cx, y, tip))
    c.set_block(cx, loft + 2, tip, m.pick("wood_stair", cx, loft + 2, tip,
                                         facing="east", half="bottom", shape="straight"))


def build_gambrel_guild_barn(
    width: int = 17, depth: int = 23, wall_height: int = 8, *,
    style: str = "medieval", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Timber guild barn with a two-pitch roof, occupied hayloft and south loading hood.

    The walls span x=0..width-1, z=0..depth-1 on a solid plinth at y=0. Enter the
    south gable at y=2 and climb the two-wide northbound stair on the west side.
    The eaves project one block. The timber hoist reaches z=depth+3.
    """
    _dimension("width", width, 11)
    _dimension("depth", depth, 13)
    _dimension("wall_height", wall_height, 6)
    m = _advanced_roof_materials(style, palette, seed)
    c = VoxelCanvas()
    cx, front, eave = (width - 1) // 2, depth - 1, wall_height + 1
    loft = min(7, max(5, wall_height - 1))
    frames = _stave_bays(0, front, 5)
    knee, section = _gambrel_section(width, eave)
    for x in range(width):
        for z in range(depth):
            edge = x in (0, width - 1) or z in (0, front)
            c.set_block(x, 0, z, m.pick("foundation", x, 0, z))
            c.set_block(x, 1, z, m.pick("plinth_cap" if edge else "floor", x, 1, z))
            if not edge:
                continue
            end = z in (0, front)
            limit = section[x][0] if end else eave
            for y in range(2, limit + 1):
                post = (x in (0, width - 1) and z in frames or end and
                        (x in (0, width - 1, cx - 2, cx + 2) or x == cx and y > loft + 3))
                rail = y in (loft, eave - 1)
                if post or rail:
                    axis = "y" if post else ("x" if end else "z")
                    state = _with_beam_axis(m.pick("timber", x, y, z), axis)
                else:
                    state = m.pick("upper_wall" if y > loft else "wall", x, y, z)
                c.set_block(x, y, z, state)

    for a, b in zip(frames, frames[1:]):
        z = (a + b) // 2
        for x, out in ((0, -1), (width - 1, 1)):
            for y in (3, 4):
                for zz in (z, z + 1):
                    state = _glazing(m.pick("window", x, y, zz), north=True, south=True,
                                     east=False, west=False)
                    c.set_block(x, y, zz, state)
            for zz in (z, z + 1):
                c.set_block(x + out, 2, zz, m.pick("wood_slab", x + out, 2, zz, type="top"))
            face = "west" if out < 0 else "east"
            for zz in (z - 1, z + 2):
                c.set_block(x + out, 3, zz, m.pick("shutter", x + out, 3, zz,
                                                   facing=face, half="bottom", open="true"))
    for z in frames[1:-1]:
        for x, inward in ((0, 1), (width - 1, -1)):
            c.set_block(x + inward, loft - 2, z,
                        _with_beam_axis(m.pick("timber", x, loft - 2, z), "x"))
        c.set_block(width - 2, loft - 3, z, _suspended_light(m.pick("light", width - 2, loft - 3, z)))

    _gambrel_roof(c, m, width, depth, section, knee, frames)
    _gambrel_loft(c, m, width, depth, loft, frames)
    _gambrel_hoist(c, m, cx, depth, loft, section[cx][1])
    # A paired wicket opens onto the central cart aisle under the loading gallery.
    for x, hinge in ((cx, "left"), (cx + 1, "right")):
        door = m.pick("door", x, 2, front, facing="south", hinge=hinge, half="lower", open="false")
        c.set_block(x, 2, front, door)
        c.set_block(x, 3, front, with_properties(door, half="upper"))
        c.set_block(x, 4, front, _glazing(m.pick("window_accent", x, 4, front),
                                         east=True, west=True, north=False, south=False))
    for x in range(cx - 1, cx + 3):
        for z in range(depth, depth + 3):
            c.set_block(x, 0, z, m.pick("foundation", x, 0, z))
        c.set_block(x, 1, depth, m.pick("plinth_cap", x, 1, depth))
        c.set_block(x, 1, depth + 1, m.pick("masonry_stair", x, 1, depth + 1,
                                            facing="north", half="bottom", shape="straight"))
    return c


def _swoop_roof_levels(width, depth, eave, flare):
    """Draft both convex-up rafters in half blocks; bend the whole end frame."""
    levels = {}
    run = (width - 1) // 2 + 1
    for z in range(-2, depth + 2):
        end = min(z + 2, depth + 1 - z)
        curl = max(0.0, 1 - end / min(5, (depth + 3) / 2)) ** 2
        for x in range(-2, width + 2):
            inset = min(x + 2, width + 1 - x)
            t = max(0, inset - 1) / run
            rise = run * (0.25 * t + 1.4 * t ** 2.7)
            lip = 1 if inset == 0 else 0
            lift = flare * curl * (0.35 + 0.65 * t * t)
            levels[x, z] = 2 * (eave + 1) + round(2 * (rise + lip + lift))
    return levels


def _swoop_tower_shell(c, m, width, depth, eave, deck, levels):
    cx, cz = (width - 1) // 2, (depth - 1) // 2
    newel = cx - 1
    stair = VoxelCanvas()
    for x in range(width):
        for z in range(depth):
            x_end, z_end = x in (0, width - 1), z in (0, depth - 1)
            rim = x_end or z_end
            c.set_block(x, 0, z, m.pick("foundation" if rim else "floor", x, 0, z))
            if not rim:
                floor = m.pick("floor", x, deck, z)
                if abs(x - newel) <= 2 and abs(z - cz) <= 2:
                    stair.set_block(x - newel, deck, z - cz, floor)
                else:
                    c.set_block(x, deck, z, floor)
                continue
            # Run the gable and side plates all the way up to the curved skin.
            along, span = (x, width) if z_end else (z, depth)
            bay = min(along, span - 1 - along)
            center = (span - 1) // 2
            for y in range(1, (levels[x, z] - 1) // 2 + 1):
                role = "wall" if y < deck // 2 else "upper_wall"
                if y == 1:
                    role = "foundation"
                elif y in (2, deck, eave - 1):
                    role = "plinth_cap" if y == 2 else "trim"
                elif bay in (0, 1) or (along == center and y < eave):
                    role = "timber"
                # Tall twin lights around a blank central bay on each face.
                distance = abs(bay - max(2, span // 4))
                if (distance <= 1 and bay >= 2 and abs(along - center) > 1
                        and 3 <= y <= min(deck - 1, 6) - distance):
                    role = "window_accent" if distance == 0 and y >= 5 else "window"
                if z_end and abs(x - cx) <= 1 and eave + 1 <= y <= eave + 5 - 2 * abs(x - cx):
                    role = "window_accent" if x == cx else "window"
                state = m.pick(role, x, y, z)
                if role in ("window", "window_accent"):
                    state = _glazing(state, east=z_end, west=z_end, north=x_end, south=x_end)
                c.set_block(x, y, z, state)
    _academy_spiral(stair, m, 0, deck)
    c.paste(stair, (newel, 0, cz))
    for z in (2, depth - 3):
        x = width - 3
        c.set_block(x, deck - 1, z, _suspended_light(m.pick("light", x, deck - 1, z)))

    door = m.pick("door", cx, 1, depth - 1)
    for y, half in ((1, "lower"), (2, "upper")):
        c.set_block(cx, y, depth - 1, with_properties(
            door, half=half, facing="south", hinge="left", open="false", powered="false"))
    for x in range(cx - 1, cx + 2):
        for z in (depth, depth + 1):
            c.set_block(x, 0, z, m.pick("plinth_cap", x, 0, z))
        y = 4 - abs(x - cx)
        if x == cx:
            state = m.pick("trim", x, y, depth)
        else:
            state = m.pick("masonry_stair", x, y, depth, half="top",
                           facing="west" if x < cx else "east", shape="straight")
        c.set_block(x, y, depth, state)
    # Each corbel steps out from a shaft corner to the curled eave.
    for x, facing in ((-1, "east"), (width, "west")):
        for z in (0, cz, depth - 1):
            for y in range(eave - 2, (levels[x, z] - 1) // 2):
                state = (m.pick("wood_stair", x, y, z, facing=facing, half="top", shape="straight")
                         if y == eave - 2 else m.pick("timber", x, y, z))
                c.set_block(x, y, z, state)


def _swoop_dormer(c, m, width, depth, eave, levels):
    """Flash a clipped turret into the east slope and open its lit drum to the loft."""
    cx, cz = width - 3, (depth - 1) // 2
    collar = eave + 5
    drum = {(dx, dz) for dx in range(-2, 3) for dz in range(-2, 3) if abs(dx) + abs(dz) <= 3}
    sides = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for dx, dz in sorted(drum):
        x, z = cx + dx, cz + dz
        roof_y = (levels[x, z] - 1) // 2
        rim = any((dx + a, dz + b) not in drum for a, b in sides)
        if not rim:
            if roof_y < collar:
                # Open the sheathing only inside the enclosed curb.
                for y in range(eave, roof_y + 1):
                    c.set_block(x, y, z, "air")
            continue
        # At the uphill cheek, continue below the glazing to meet the
        # adjacent lower roof course even where the inner roof was removed.
        foot = min((levels[x + a, z + b] - 1) // 2 for a, b in sides)
        for y in range(min(foot, roof_y), collar + 1):
            role = "trim" if y == collar else "upper_wall"
            if dx and dz:
                role = "timber" if y < collar else "trim"
            elif y >= collar - 2 and y < collar:
                role = "window_accent" if y == collar - 1 else "window"
            state = m.pick(role, x, y, z)
            if role.startswith("window"):
                state = _glazing(state, east=bool(dz), west=bool(dz),
                                 north=bool(dx), south=bool(dx))
            c.set_block(x, y, z, state)
    cap = {}
    for dx in range(-3, 4):
        for dz in range(-3, 4):
            if abs(dx) + abs(dz) <= 4:
                radius = max(abs(dx), abs(dz), (abs(dx) + abs(dz)) / 1.5)
                rise = 1 if radius > 2 else 2 if radius > 1 else 4 if radius else 6
                cap[cx + dx, cz + dz] = collar + rise
    for (x, z), y in cap.items():
        foot = min(cap.get((x + a, z + b), y) for a, b in sides)
        dx, dz = x - cx, z - cz
        for course in range(min(foot, y), y + 1):
            if course <= (levels[x, z] - 1) // 2 and (dx, dz) not in drum:
                continue
            role = "roof" if course > collar + 1 else "roof_slab"
            state = m.pick(role, x, course, z)
            if role == "roof_slab":
                state = with_properties(state, type="top")
            c.set_block(x, course, z, state)
    c.set_block(cx, collar + 7, cz, m.pick("finial", cx, collar + 7, cz))


def build_fantasy_swoop_roof_tower(width: int = 15, depth: int = 15, wall_height: int = 12,
                                   *, ridge_flare: int = 4, style: str = "fantasy", seed: int = 0,
                                   palette: PaletteSpec | None = None) -> VoxelCanvas:
    """Climb the south-entry tower to a dormered loft below a swept Z-axis ridge.

    Walls span x=0..width-1, z=0..depth-1. The eaves project two blocks.
    ridge_flare lifts the ends of the ridge in blocks. At zero, the crest
    runs level and the cross-section retains its upturned outer lips.
    """
    _dimension("width", width, 9)
    _dimension("depth", depth, 9)
    _dimension("wall_height", wall_height, 7)
    _dimension("ridge_flare", ridge_flare, 0)
    m = _advanced_roof_materials(style, palette, seed)
    c = VoxelCanvas()
    eave = wall_height + 1
    levels = _swoop_roof_levels(width, depth, eave, ridge_flare)
    _swoop_tower_shell(c, m, width, depth, eave, wall_height - 2, levels)
    center = (width - 1) // 2
    for (x, z), height in levels.items():
        y = (height - 1) // 2
        neighbor = min(levels.get((x + dx, z + dz), height)
                       for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        foot = (min(height, neighbor) - 1) // 2
        verge = z in (-2, depth + 1)
        for by in range(foot, y + 1):
            state = m.pick("trim" if verge else "roof", x, by, z)
            if by == y and height % 2:
                state = m.pick("masonry_slab" if verge else "roof_slab", x, by, z, type="bottom")
            elif by == y and not verge and x not in (center, width - 1 - center):
                # Reverse the stair at each upturned lip so its back meets the tip.
                uphill = "east" if x < center else "west"
                if x in (-2, width + 1):
                    uphill = "west" if x < center else "east"
                state = m.pick("roof_stair", x, by, z, facing=uphill, half="bottom", shape="straight")
            c.set_block(x, by, z, state)
        if verge:
            # A separate undercut timber bargeboard follows each arched end
            # frame, with the deep gable wall two blocks behind its nose.
            facing = "east" if x < center else "west"
            c.set_block(x, foot - 1, z, m.pick("wood_stair", x, foot - 1, z,
                                              facing=facing, half="top", shape="straight"))
        if x == center:
            # Full backing below the coping seals the ridge even for fence
            # and wall palettes. A crest laid on a slab needs a full bearing.
            c.set_block(x, y, z, m.pick("trim", x, y, z))
            neighbors = [name for step, name in ((-1, "north"), (1, "south"))
                         if (level := levels.get((x, z + step))) is not None and (level - 1) // 2 == y]
            c.set_block(x, y + 1, z, _nordic_rail(m.pick("ridge", x, y + 1, z), *neighbors))
            if verge:
                c.set_block(x, y + 2, z, m.pick("finial", x, y + 2, z))
    _swoop_dormer(c, m, width, depth, eave, levels)
    return c


def _onion_rotunda_drum(canvas, materials, radius, height, neck):
    disk, interior = _tower_section(radius, False)
    rim = disk - interior
    platform, _ = _tower_section(radius + 1, False)
    platform.update((x, z) for x in range(-2, 3) for z in range(radius, radius + 4))
    for x, z in platform:
        distance = math.hypot(x, z)
        ring = abs(distance - radius * .56) <= .44
        spoke = x == 0 or z == 0 or abs(x) == abs(z)
        role = "floor"
        if (x, z) not in interior:
            role = "foundation"
        elif ring or (spoke and distance < radius * .56):
            role = "plinth_cap"
        canvas.set_block(x, 0, z, materials.pick(role, x, 0, z))

    # Seven glazed arches and an open south portal share the same window bays.
    half_window = min(3, max(1, radius // 4))
    gate_head = max(4, min(8, height - 5))
    for x, z in rim:
        bay_offset = min(abs(x), abs(z), abs(abs(x) - abs(z)) / math.sqrt(2))
        crown = height - 4 - round((bay_offset / half_window) ** 2)
        porch = z > 0 and abs(x) <= 1 and z > abs(x)
        arch = gate_head + int(x == 0)
        for y in range(1, height - 2):
            if porch and y <= arch:
                continue
            if not porch and bay_offset <= half_window and 3 <= y <= crown:
                role = "window_accent" if y == crown else "window"
                state = _glazing(materials.pick(role, x, y, z),
                                 east=(x + 1, z) in rim, west=(x - 1, z) in rim,
                                 north=(x, z - 1) in rim, south=(x, z + 1) in rim)
            else:
                role = "wall"
                if y == 1:
                    role = "foundation"
                elif y == 2 or y == height - 3 or (porch and y == arch + 1):
                    role = "plinth_cap"
                state = materials.pick(role, x, y, z)
            canvas.set_block(x, y, z, state)

    # Deep jambs turn the curved wall onto a flat outer face. Its arch opens
    # directly onto the paved approach beyond the engaged column bases.
    front = radius + 1
    for x in range(-2, 3):
        start = 1 if abs(x) == 2 else gate_head + 1 + int(x == 0)
        for y in range(start, gate_head + 3):
            role = "wall" if abs(x) == 2 and 1 < y < gate_head else "plinth_cap"
            canvas.set_block(x, y, front, materials.pick(role, x, y, front))

    # Piers stand halfway between the bays. The shafts tighten between the
    # broad base moulding and the slab abacus under the encircling cornice.
    for bay in range(8):
        angle = (bay + .5) * math.tau / 8
        x = round((radius + .65) * math.cos(angle))
        z = round((radius + .65) * math.sin(angle))
        for y in range(1, height - 2):
            if y in (1, height - 3):
                state = materials.pick("plinth_cap", x, y, z)
            else:
                state = materials.pick("masonry_wall", x, y, z, up="true")
            canvas.set_block(x, y, z, state)
        dx = 1 if x > 0 else -1
        dz = 1 if z > 0 else -1
        for a, b in ((x + dx, z), (x, z + dz)):
            canvas.set_block(a, 0, b, materials.pick("foundation", a, 0, b))
            for y, slab_half in ((1, "bottom"), (height - 3, "top")):
                canvas.set_block(a, y, b, materials.pick("masonry_slab", a, y, b, type=slab_half))

    for x, z in ((0, 1 - radius), (radius - 1, 0), (1 - radius, 0)):
        canvas.set_block(x, 4, z, materials.pick("masonry_slab", x, 4, z, type="bottom"))
        canvas.set_block(x, 3, z, _suspended_light(materials.pick("light", x, 3, z)))

    # Only the space between drum and springing ring is roofed. The oculus
    # stays fully open from the mosaic floor to the inside of the dome.
    cornice, _ = _tower_section(radius + 1, False)
    neck_disk, neck_inner = _tower_section(neck, False)
    for x, z in cornice - neck_inner:
        y = height - 2
        canvas.set_block(x, y, z, materials.pick("plinth_cap", x, y, z))
    for y in (height - 1, height):
        for x, z in neck_disk - neck_inner:
            role = "upper_wall" if y == height - 1 else "trim"
            canvas.set_block(x, y, z, materials.pick(role, x, y, z))


def _onion_section(radius):
    """Leave the eight radial seams slightly proud of their shingled panels."""
    disk, interior = _tower_section(radius, False)
    removed = set()
    for x, z in disk - interior:
        seam = min(abs(x), abs(z), abs(abs(x) - abs(z)) / math.sqrt(2))
        flute = min(.82, seam * .40)
        if math.hypot(x, z) + flute > radius + .5:
            removed.add((x, z))
    disk.difference_update(removed)
    for x, z in removed:
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                interior.discard((x + dx, z + dz))
    return disk, interior


def build_onion_dome_rotunda(
    radius: int = 10, wall_height: int = 12, *, dome_height: int = 16,
    style: str = "fantasy", seed: int = 0, palette: PaletteSpec | None = None,
) -> VoxelCanvas:
    """Build a round lantern hall beneath an eight-ribbed hollow lotus dome.

    Radius measures to the drum face. A three-wide south arch at z=radius
    meets the interior on the y=0 floor. The roof starts at wall_height+1
    and closes at wall_height+dome_height. Its lantern rises four more blocks.
    """
    _dimension("radius", radius, 6)
    _dimension("wall_height", wall_height, 7)
    _dimension("dome_height", dome_height, 8)
    materials = _advanced_roof_materials(style, palette, seed)
    canvas = VoxelCanvas()
    neck = round(.78 * radius)
    belly = max(neck + 2, round(1.20 * radius))
    _onion_rotunda_drum(canvas, materials, radius, wall_height, neck)

    radii = []
    for layer in range(dome_height):
        t = layer / (dome_height - 1)
        if t <= .32:
            r = neck + (belly - neck) * math.sin(math.pi * .5 * t / .32)
        else:
            u = (t - .32) / .68
            r = belly * (1 - u * u * (3 - 2 * u))
        radii.append(max(1, round(r)) if layer < dome_height - 1 else 0)

    # Span the entire exposed shelf in the larger of two adjoining courses.
    # The smaller course's rim lies over solid bearing on expansions and
    # contractions, including where a shallow shoulder crosses several cells.
    profiles = {r: _onion_section(r) for r in set(radii)}
    for i, r in enumerate(radii):
        y = wall_height + i + 1
        disk, _ = profiles[r]
        below = radii[i - 1] if i else r
        above = radii[i + 1] if i + 1 < dome_height else 0
        _, clear = profiles[min(r, below, above)]
        for x, z in disk - clear:
            axial = x == 0 or z == 0
            diagonal = abs(abs(x) - abs(z)) <= 1
            role = "trim" if axial or diagonal else "roof"
            canvas.set_block(x, y, z, materials.pick(role, x, y, z))

    # Four eave slivers bracket the lamp between a foot and an overhanging cap.
    crown = wall_height + dome_height
    for dy, role in ((1, "trim"), (2, "light"), (3, "trim"), (4, "finial")):
        canvas.set_block(0, crown + dy, 0, materials.pick(role, 0, crown + dy, 0))
    for x, z in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        for dy, half in ((1, "bottom"), (3, "top")):
            y = crown + dy
            canvas.set_block(x, y, z, materials.pick("roof_slab", x, y, z, type=half))
    return canvas
