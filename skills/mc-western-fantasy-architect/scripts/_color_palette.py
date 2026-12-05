"""Offline swatches and hue-shifted architectural ramps for Minecraft Java.

RGB is the mean visible-texel sRGB of the 1.21.4 block's upright side sprite
(all animation frames). Glazing uses its visible pigment, without a backdrop.
Noise is the standard deviation of 8-bit Rec.709 luma divided by 50, clipped
to [0, 1]. Scores below 0.20 are quiet, below 0.45 moderate, otherwise busy.
HSV uses hue in degrees and saturation/value in [0, 1]. A neutral swatch has
hue zero by convention and warmth zero. Warmth projects saturation onto a
35-degree orange axis (opposite 215-degree blue), producing a signed score.
The independent 'value' field is relative luminance Y of the linearized swatch.
Only stable, opaque full cubes are candidates for facade paint.
"""

from __future__ import annotations

import colorsys
import math
from bisect import bisect_left
from collections.abc import Sequence


# Java block ID, mean sRGB and texture noise. Shared unobstructed side samples
# have identical measurements across uses, including the waxed copper forms.
_SWATCHES = {
    "stone": """
        stone 7e7e7e 0.216
        smooth_stone 9f9f9f 0.360
        stone_bricks 7a7a7a 0.370
        cracked_stone_bricks 767676 0.373
        chiseled_stone_bricks 787778 0.445
        mossy_stone_bricks 737969 0.352
        mossy_cobblestone 6e765f 0.461
        cobblestone 807f80 0.588
        andesite 888889 0.320
        polished_andesite 848786 0.421
        granite 956756 0.421
        polished_granite 9a6b59 0.429
        diorite bdbcbd 0.694
        polished_diorite c1c1c3 0.671
        deepslate 505053 0.424
        cobbled_deepslate 4d4d51 0.418
        polished_deepslate 484949 0.403
        deepslate_bricks 474747 0.441
        cracked_deepslate_bricks 414141 0.452
        deepslate_tiles 373737 0.297
        cracked_deepslate_tiles 353535 0.294
        chiseled_deepslate 363637 0.318
        tuff 6c6d67 0.406
        blackstone 2a2429 0.315
        polished_blackstone 353139 0.296
        polished_blackstone_bricks 302b32 0.336
        cracked_polished_blackstone_bricks 2c262c 0.364
        chiseled_polished_blackstone 363139 0.390
        basalt 49494e 0.324
        polished_basalt 59585c 0.472
        smooth_basalt 49484e 0.336
        calcite dfe0dd 0.385
        sandstone d8cb9c 0.352
        smooth_sandstone e0d6aa 0.117
        cut_sandstone dacea0 0.308
        chiseled_sandstone d8cb9b 0.372
        red_sandstone bb631d 0.284
        smooth_red_sandstone b5621f 0.116
        cut_red_sandstone bd6620 0.247
        chiseled_red_sandstone b7611c 0.303
        quartz_block ece6df 0.113
        quartz_pillar ece7e0 0.138
        quartz_bricks ebe5de 0.136
        smooth_quartz ede6e0 0.060
        chiseled_quartz_block e8e3da 0.148
        bone_block e5e2d0 0.091
        end_stone dcdf9e 0.355
        end_stone_bricks dae0a2 0.479
        nether_bricks 2c161a 0.162
        red_nether_bricks 460709 0.211
        amethyst_block 8662bf 0.621
        purpur_block aa7eaa 0.366
        purpur_pillar ac82ac 0.406
        packed_mud 8e6b50 0.210
        mud_bricks 89684f 0.347
    """,
    "prismarine": """
        dark_prismarine 345c4c 0.389
        prismarine 639c97 0.581
        prismarine_bricks 63ac9e 0.440
    """,
    "clay": """
        bricks 976253 0.448
        terracotta 985e44 0.031
        clay a1a6b3 0.133
        white_terracotta d2b2a1 0.045
        light_gray_terracotta 876b62 0.031
        gray_terracotta 3a2a24 0.021
        black_terracotta 251710 0.019
        brown_terracotta 4d3324 0.029
        red_terracotta 8f3d2f 0.043
        orange_terracotta a25426 0.043
        yellow_terracotta ba8523 0.045
        lime_terracotta 687635 0.042
        green_terracotta 4c532a 0.027
        cyan_terracotta 575b5b 0.038
        light_blue_terracotta 716d8a 0.028
        blue_terracotta 4a3c5b 0.029
        purple_terracotta 764656 0.043
        magenta_terracotta 96586d 0.044
        pink_terracotta a24e4f 0.045
    """,
    "copper": """
        waxed_cut_copper bf6b51 0.394
        waxed_exposed_cut_copper 9b7a65 0.314
        waxed_weathered_cut_copper 6d916c 0.381
        waxed_oxidized_cut_copper 509a7e 0.502
        waxed_copper_block c06c50 0.360
        waxed_exposed_copper a17e68 0.265
        waxed_weathered_copper 6c996e 0.332
        waxed_oxidized_copper 52a385 0.432
    """,
    "ironwork": """
        iron_bars 898b88 0.651
        iron_trapdoor cbcaca 0.238
        iron_door c4c3c3 0.494
        chain 333a4a 0.269
    """,
    "metal": """
        iron_block dcdcdc 0.359
        gold_block f6d03e 0.488
    """,
    "light": """
        lantern 6a5b54 0.981
        soul_lantern 486373 1.000
        glowstone ac8354 1.000
        shroomlight f19347 0.849
        sea_lantern acc8be 0.903
        ochre_froglight f5e9b6 0.488
        verdant_froglight d3ebd0 0.523
        pearlescent_froglight ece1e5 0.572
    """,
    "glass": """
        glass b0d6db 0.455
        tinted_glass 2c272e 0.186
        white_stained_glass ffffff 0.000
        light_gray_stained_glass 999999 0.000
        gray_stained_glass 4c4c4c 0.000
        black_stained_glass 191919 0.000
        brown_stained_glass 664c33 0.000
        red_stained_glass 993333 0.000
        orange_stained_glass d87f33 0.000
        yellow_stained_glass e5e533 0.000
        lime_stained_glass 7fcc19 0.000
        green_stained_glass 667f33 0.000
        cyan_stained_glass 4c7f99 0.000
        light_blue_stained_glass 6699d8 0.000
        blue_stained_glass 334cb2 0.000
        purple_stained_glass 7f3fb2 0.000
        magenta_stained_glass b24cd8 0.000
        pink_stained_glass f27fa5 0.000
    """,
    "foliage": """
        moss_block 596e2d 0.306
        azalea_leaves 5a732c 0.449
        flowering_azalea_leaves 646f3d 0.461
    """,
    "timber": """
        oak_planks a2834f 0.496
        spruce_planks 735531 0.284
        birch_planks c0af79 0.406
        dark_oak_planks 432b14 0.202
        acacia_planks a85a32 0.261
        jungle_planks a07351 0.474
        mangrove_planks 763631 0.286
        warped_planks 2b6963 0.500
        crimson_planks 653147 0.281
        oak_log 6d5533 0.427
        spruce_log 3b2611 0.193
        dark_oak_log 3c2f1a 0.182
        birch_log d9d7d2 1.000
        acacia_log 676157 0.284
        jungle_log 554419 0.260
        mangrove_log 544329 0.204
        stripped_oak_log b19056 0.247
        stripped_spruce_log 745a34 0.120
        stripped_dark_oak_log 493924 0.096
        stripped_birch_log c5b076 0.219
        stripped_acacia_log af5d3c 0.097
        stripped_jungle_log ab8555 0.158
        stripped_mangrove_log 783630 0.099
    """,
    "mineral": """
        packed_ice 8eb4fa 0.233
        blue_ice 74a8fd 0.199
        snow_block f9fefe 0.039
    """,
    "concrete": """
        white_concrete cfd5d6 0.016
        light_gray_concrete 7d7d73 0.015
        gray_concrete 373a3e 0.011
        black_concrete 080a0f 0.020
        brown_concrete 603c20 0.011
        red_concrete 8e2121 0.017
        orange_concrete e06101 0.018
        yellow_concrete f1af15 0.019
        lime_concrete 5ea918 0.020
        green_concrete 495b24 0.013
        cyan_concrete 157788 0.013
        light_blue_concrete 2489c7 0.017
        blue_concrete 2d2f8f 0.012
        purple_concrete 64209c 0.013
        magenta_concrete a9309f 0.019
        pink_concrete d6658f 0.017
    """,
    "wool": """
        white_wool eaeced 0.249
        light_gray_wool 8e8e87 0.193
        gray_wool 3f4448 0.123
        black_wool 15151a 0.152
        brown_wool 724829 0.157
        red_wool a12723 0.127
        orange_wool f17614 0.243
        yellow_wool f9c628 0.206
        lime_wool 70b91a 0.189
        green_wool 556e1c 0.189
        cyan_wool 158a91 0.162
        light_blue_wool 3aafd9 0.317
        blue_wool 35399d 0.150
        purple_wool 7a2aad 0.202
        magenta_wool be45b4 0.258
        pink_wool ee8dac 0.372
    """,
}


def _linear(channel):
    scaled = channel / 255
    return scaled / 12.92 if scaled <= 0.04045 else ((scaled + 0.055) / 1.055) ** 2.4


def _colors():
    colors = {}
    for family, entries in _SWATCHES.items():
        for line in entries.strip().splitlines():
            name, hex_color, noise = line.split()
            rgb = tuple(bytes.fromhex(hex_color))
            h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            value = sum(k * _linear(c) for k, c in zip((0.2126, 0.7152, 0.0722), rgb))
            hue = h * 360
            noise = float(noise)
            noise_class = "quiet" if noise < 0.20 else "moderate" if noise < 0.45 else "busy"
            colors["minecraft:" + name] = {
                "rgb": rgb, "hsv": (hue, s, v), "hue": hue, "value": value,
                "warmth": math.cos(math.radians(hue - 35)) * s,
                "texture_noise": noise, "texture_noise_class": noise_class, "family": family,
                "metal": family in {"metal", "copper", "ironwork"} or name in {"lantern", "soul_lantern"},
                "paintable": (family not in {"light", "glass", "foliage", "mineral", "ironwork"}
                              and not name.startswith("chiseled_")
                              and not name.endswith(("_log", "_wood", "_pillar", "_stem", "_hyphae"))),
                "emissive": family == "light",
            }
    return colors


BLOCK_COLORS = _colors()

# Guides are ordered in measured luminance. Separate guides for both lighting
# directions keep warm shadows dark when the user asks for a cool highlight.
_GUIDES = {
    "terracotta": (
        "blue_terracotta purple_terracotta bricks white_terracotta smooth_sandstone",
        "gray_terracotta red_terracotta light_gray_terracotta purpur_block clay",
    ),
    "gothic": (
        "polished_blackstone dark_prismarine waxed_weathered_cut_copper polished_diorite bone_block",
        "nether_bricks gray_terracotta dark_prismarine waxed_oxidized_cut_copper prismarine_bricks",
    ),
    "modern": (
        "gray_concrete cyan_terracotta light_gray_concrete white_terracotta quartz_block",
        "gray_terracotta brown_terracotta granite clay white_concrete",
    ),
    "elven": (
        "dark_prismarine prismarine prismarine_bricks cut_sandstone bone_block",
        "dark_oak_planks spruce_planks mossy_stone_bricks prismarine prismarine_bricks",
    ),
}
_ALIASES = {
    "warm_terracotta_hue_shift": "terracotta", "warm_terracotta": "terracotta",
    "twilight_prismarine_gothic": "gothic", "default_gothic": "gothic", "prismarine": "gothic",
    "bauhaus_hue_shifted_modern": "modern", "bauhaus": "modern",
    "high_elven_rivendell": "elven", "elven_fantasy": "elven", "wood_elf": "elven",
    "elven_natural": "elven", "elven_ogee": "elven", "rivendell": "elven",
}
_FAMILIES = {
    "terracotta": {"clay", "stone", "copper", "timber"},
    "gothic": {"stone", "prismarine", "copper", "clay", "timber"},
    "modern": {"stone", "concrete", "clay", "metal"},
    "elven": {"stone", "prismarine", "timber", "clay"},
}
_MAX_PARTNER_GAP = 0.075
# Hand-match the signature bands' architectural grain to the surrounding
# masonry. The same value and metal filters also apply to these suggestions.
_TEXTURE_PAIRS = {
    "blue_terracotta": ("polished_blackstone", "crimson_planks"),
    "purple_terracotta": ("crimson_planks", "magenta_terracotta"),
    "bricks": ("terracotta", "granite"),
    "white_terracotta": ("diorite", "birch_planks"),
    "smooth_sandstone": ("cut_sandstone", "calcite"),
    "polished_blackstone": ("blue_terracotta", "polished_blackstone_bricks"),
    "dark_prismarine": ("warped_planks", "cyan_terracotta"),
    "waxed_cut_copper": ("polished_granite", "smooth_red_sandstone"),
    "waxed_weathered_cut_copper": ("waxed_weathered_copper", "prismarine"),
    "polished_diorite": ("diorite", "white_terracotta"),
    "bone_block": ("calcite", "quartz_bricks"),
    "gray_concrete": ("polished_blackstone_bricks", "deepslate_tiles"),
    "cyan_terracotta": ("polished_basalt", "deepslate"),
    "light_gray_concrete": ("stone_bricks", "polished_andesite"),
    "quartz_block": ("calcite", "bone_block"),
    "prismarine": ("prismarine_bricks", "waxed_oxidized_cut_copper"),
    "prismarine_bricks": ("prismarine", "clay"),
    "cut_sandstone": ("smooth_sandstone", "sandstone"),
}


def _block_id(name):
    if not isinstance(name, str):
        raise ValueError("Anchors must be vanilla block IDs")
    block = name if ":" in name else "minecraft:" + name
    if block not in BLOCK_COLORS or not BLOCK_COLORS[block]["paintable"]:
        raise ValueError(f"Unknown or unsuitable opaque architectural swatch {name!r}")
    return block


def _distance(rgb, other):
    # Weight green and red more heavily than blue, with a separate luminance
    # constraint at selection time. Inputs are sRGB bytes, so this also avoids
    # collapsing the near-black end as a linear-RGB distance would do.
    return sum(k * ((a - b) / 255) ** 2
               for k, a, b in zip((0.3, 0.5, 0.2), rgb, other))


def _lightness(y):
    """CIE L* of a relative luminance under the reference white."""
    return 116 * y ** (1 / 3) - 16 if y > 216 / 24389 else (24389 / 27) * y


def _guide(style_or_anchors, shadow_shift, highlight_shift, allow_metal):
    style = None
    if isinstance(style_or_anchors, str):
        key = style_or_anchors.lower().strip().replace("-", "_").replace(" ", "_")
        style = _ALIASES.get(key, key)
        if style not in _GUIDES:
            raise ValueError(f"Unknown gradient style {style_or_anchors!r}. "
                             f"Choose {', '.join(_GUIDES)} or supply a sequence of block IDs")
        shadow = _GUIDES[style][shadow_shift == "warm"].split()
        highlight = _GUIDES[style][highlight_shift == "cool"].split()
        # Both halves meet on the shadow guide's middle material.
        anchors = [_block_id(name) for name in shadow[:3] + highlight[3:]]
        anchors = sorted(set(anchors), key=lambda b: (BLOCK_COLORS[b]["value"], b))
    else:
        if not isinstance(style_or_anchors, Sequence) or len(style_or_anchors) < 2:
            raise ValueError("Supply at least two dark-to-light anchor IDs")
        anchors = [_block_id(name) for name in style_or_anchors]
        if any(BLOCK_COLORS[a]["value"] >= BLOCK_COLORS[b]["value"]
               for a, b in zip(anchors, anchors[1:])):
            raise ValueError("Anchor blocks must have strictly increasing relative luminance")

    pool = [block for block, color in BLOCK_COLORS.items() if color["paintable"]
            and (not color["metal"] or (allow_metal and style != "elven"))
            and (style is None or color["family"] in _FAMILIES[style])]
    allowed = [set(pool)] * len(anchors)
    if style is None:
        for i, opposite, shift in ((0, -1, shadow_shift), (-1, 0, highlight_shift)):
            sign = 1 if shift == "warm" else -1
            # A neutral specified by the artist is already relatively cool
            # against honey sandstone (or warm against a blue-green highlight).
            relative = shadow_shift != highlight_shift and sign * BLOCK_COLORS[anchors[opposite]]["warmth"] < -0.04
            threshold = -0.005 if relative and abs(BLOCK_COLORS[anchors[i]]["warmth"]) < 0.005 else 0.005
            allowed[i] = {b for b in pool if sign * BLOCK_COLORS[b]["warmth"] >= threshold}
    if all(a in choices for a, choices in zip(anchors, allowed)):
        return anchors, pool
    # Fix compatible anchors. Fit all copper/temperature replacements together
    # so that several nearby patinas cannot quantize to the same lighter stone.
    targets = [(BLOCK_COLORS[a]["rgb"], {a} if a in choices else choices)
               for a, choices in zip(anchors, allowed)]
    return _ordered_match(targets, pool), pool


def _ordered_match(targets, pool):
    """Minimum colour error for a path subject to strictly rising luminance."""
    ordered = sorted(pool, key=lambda b: (BLOCK_COLORS[b]["value"], b))
    values = [BLOCK_COLORS[b]["value"] for b in ordered]
    # Least-squares quantization of this specific piecewise sRGB path. A prefix
    # minimum gives the best strictly darker predecessor in O(steps * swatches).
    parents = []
    costs = []
    darker = [bisect_left(values, value) - 1 for value in values]
    for rgb, allowed in targets:
        local = [_distance(rgb, BLOCK_COLORS[block]["rgb"]) if allowed is None or block in allowed
                 else math.inf for block in ordered]
        if costs:
            best = 0
            prefix = []
            for j, cost in enumerate(costs):
                if cost < costs[best]:
                    best = j
                prefix.append(best)
            previous = [prefix[j] if j >= 0 else -1 for j in darker]
            local = [cost + (costs[j] if j >= 0 else math.inf) for cost, j in zip(local, previous)]
            parents.append(previous)
        costs = local
    index = min(range(len(costs)), key=costs.__getitem__)
    if not math.isfinite(costs[index]):
        raise ValueError("No increasing luminance path between the allowed anchor materials")
    selected = [ordered[index]]
    for previous in reversed(parents):
        index = previous[index]
        selected.append(ordered[index])
    return list(reversed(selected))


def _resample(anchors, pool, steps):
    if len(anchors) == steps:
        return anchors.copy()
    if steps == 2:
        return [anchors[0], anchors[-1]]
    lo, hi = (BLOCK_COLORS[b]["value"] for b in (anchors[0], anchors[-1]))
    interior = [b for b in pool if lo < BLOCK_COLORS[b]["value"] < hi]
    capacity = len({BLOCK_COLORS[b]["value"] for b in interior}) + 2
    if steps > capacity:
        raise ValueError(f"Only {capacity} distinct luminances in this anchor range")
    targets = []
    for i in range(1, steps - 1):
        t = i * (len(anchors) - 1) / (steps - 1)
        left = int(t)
        a, b = (BLOCK_COLORS[s]["rgb"] for s in anchors[left:left + 2])
        rgb = tuple(c + (d - c) * (t - left) for c, d in zip(a, b))
        targets.append((rgb, None))
    return [anchors[0], *_ordered_match(targets, interior), anchors[-1]]


def _partners(primary, pool):
    color = BLOCK_COLORS[primary]
    lightness = _lightness(color["value"])
    choices = []
    preferred = _TEXTURE_PAIRS.get(primary.removeprefix("minecraft:"), ())
    for block in pool:
        other = BLOCK_COLORS[block]
        gap = abs(color["value"] - other["value"])
        # Ten CIE L* units further bound the visually steep near-black end.
        if (block == primary or gap > _MAX_PARTNER_GAP
                or abs(lightness - _lightness(other["value"])) > 10):
            continue
        if (color["rgb"], color["texture_noise"]) == (other["rgb"], other["texture_noise"]):
            continue
        # Favor close color and some visible surface grain change at that value.
        grain = abs(other["texture_noise"] - color["texture_noise"])
        score = (_distance(color["rgb"], other["rgb"]) + 2 * gap ** 2
                 + 0.035 * max(0, 0.18 - grain))
        name = block.removeprefix("minecraft:")
        priority = preferred.index(name) if name in preferred else len(preferred)
        choices.append((priority, score, block))
    if not choices:
        raise ValueError(f"No distinct texture partner within {_MAX_PARTNER_GAP} luminance of {primary}")
    return [block for _, _, block in sorted(choices)[:2]]


def build_hue_shifted_gradient(style_or_anchors, steps=5, *, shadow_shift="cool",
                               highlight_shift="warm", allow_metal=True):
    """Return dark-to-light bands with a primary and up to two near-value partners.

    Pass a signature style or a sequence of opaque block IDs in rising luminance.
    Endpoints shift to nearby eligible materials if their temperature conflicts
    with the requested lighting. Elven styles always exclude metal throughout.
    Bands contain 'primary', 'partners' and the primary's measured metadata.
    """
    if type(steps) is not int or steps < 2:
        raise ValueError("steps must be an integer of at least two")
    if shadow_shift not in ("cool", "warm") or highlight_shift not in ("cool", "warm"):
        raise ValueError("Choose 'cool' or 'warm' for each temperature shift")
    if type(allow_metal) is not bool:
        raise ValueError("allow_metal must be a boolean")
    anchors, pool = _guide(style_or_anchors, shadow_shift, highlight_shift, allow_metal)
    return [{"primary": block, "partners": _partners(block, pool), **BLOCK_COLORS[block]}
            for block in _resample(anchors, pool, steps)]
