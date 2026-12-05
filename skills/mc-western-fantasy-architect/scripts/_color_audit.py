"""Facade colour measurements on sparse world-coordinate blocks. All shares are 0..1."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from functools import lru_cache
import math

if __package__:
    from ._color_palette import BLOCK_COLORS
else:
    try:
        from _color_palette import BLOCK_COLORS
    except ModuleNotFoundError as exc:
        if exc.name != "_color_palette":
            raise
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        _spec = spec_from_file_location("_color_palette", Path(__file__).with_name("_color_palette.py"))
        _palette = module_from_spec(_spec)
        _spec.loader.exec_module(_palette)
        BLOCK_COLORS = _palette.BLOCK_COLORS


_NORMALS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_ABSENT = {"minecraft:" + s for s in ("air", "cave_air", "void_air", "light", "structure_void")}
_ROLE_RANGES = ((.43, .77), (.16, .43), (.025, .20))
_EMISSIVE = {"minecraft:" + s for s in ("glowstone", "sea_lantern", "shroomlight", "lantern",
                                        "soul_lantern", "ochre_froglight", "verdant_froglight",
                                        "pearlescent_froglight")}
_ISSUES = {
    "coverage": ("insufficient_coverage", "Supply a visible wall with measured palette materials."),
    "value_spread": ("flat_values", "Separate large shadow and light masses in grayscale."),
    "grounding": ("ungrounded_value_gradient", "Lower the value of the plinth relative to its own upper wall."),
    "composition": ("unbalanced_color_areas", "Group the field, structural contrast and focal colours near 60/30/10."),
    "speckle": ("high_contrast_speckle", "Join isolated high-contrast blocks into deliberate runs or patches."),
    "hue_shift": ("missing_hue_shift", "Give the darkest and lightest wall colours distinct temperatures."),
}


def _box(bounds):
    if bounds is None:
        return None
    if isinstance(bounds, Mapping):
        bounds = bounds["min"], bounds["max"]
    if len(bounds) == 6:
        bounds = bounds[:3], bounds[3:]
    if len(bounds) != 2 or any(len(p) != 3 for p in bounds):
        raise ValueError("bounds must contain two XYZ corners or six coordinates")
    if any(type(v) is not int for p in bounds for v in p):
        raise ValueError("bounds must use integer block coordinates")
    return tuple(map(min, *bounds)), tuple(map(max, *bounds))


@lru_cache(maxsize=8192)
def _block_id(state):
    name = state.split("[", 1)[0]
    return name if ":" in name else "minecraft:" + name


@lru_cache(maxsize=2048)
def _material(name):
    """Use an actual full-block texture family for ordinary shaped masonry/timber."""
    if name in BLOCK_COLORS:
        return name
    # Applying wax keeps exactly the same copper texture. The calibrated ramp
    # uses waxed blocks so that the value hierarchy survives weathering.
    if name.startswith("minecraft:") and "copper" in name and ":waxed_" not in name:
        return _material(name.replace("minecraft:", "minecraft:waxed_", 1))
    for suffix in ("_stairs", "_slab", "_wall", "_fence_gate", "_fence",
                   "_trapdoor", "_door", "_pane"):
        if name.endswith(suffix):
            stem = name[:-len(suffix)]
            for candidate in (stem, stem + "s", stem + "_block", stem + "_planks"):
                if candidate in BLOCK_COLORS:
                    return candidate
            break
    return None


def _visible_faces(blocks, bounds):
    """Project horizontal faces against real occupancy, including open courtyards.

    A clear sightline along a face normal or daylight reaching the air just
    outside an eave qualifies. Restrict measurement only after indexing the
    whole grid, so cropping a solid cannot introduce a cut face.
    """
    occupied = {p: _block_id(state) for p, state in blocks.items() if _block_id(state) not in _ABSENT}
    tops, limits_x, limits_z = {}, {}, {}
    for x, y, z in occupied:
        tops[x, z] = max(tops.get((x, z), y), y)
        for limits, key, coordinate in ((limits_x, (y, z), x), (limits_z, (x, y), z)):
            if key not in limits:
                limits[key] = [coordinate, coordinate]
            else:
                ends = limits[key]
                if coordinate < ends[0]:
                    ends[0] = coordinate
                elif coordinate > ends[1]:
                    ends[1] = coordinate

    # Keep elevations separate: neighbours in the image of a north face run
    # east/west. Depth is retained so a sealed interior and distant aligned
    # buildings cannot lend one another a plinth or coherent strokes.
    elevations = [dict() for _ in _NORMALS]
    for (x, y, z), material in occupied.items():
        if bounds and not all(a <= v <= b for a, v, b in zip(bounds[0], (x, y, z), bounds[1])):
            continue
        for i, (dx, dz) in enumerate(_NORMALS):
            if (x + dx, y, z + dz) in occupied:
                continue
            if dx:
                u, depth, ends = z, x, limits_x[y, z]
            else:
                u, depth, ends = x, z, limits_z[x, y]
            exterior = depth == ends[i % 2]
            if not exterior:
                for step in range(1, 5):
                    px, pz = x + dx * step, z + dz * step
                    if (px, y, pz) in occupied:
                        break
                    if tops.get((px, pz), y - 1) < y:
                        exterior = True
                        break
            if exterior:
                elevations[i][u, y, depth] = material
    return elevations


def _strips(elevation):
    """Follow the same upright surface up steps/trim at most one block deep."""
    remaining = set(elevation)
    while remaining:
        start = remaining.pop()
        stack, strip = [start], [start]
        vertical = False
        while stack:
            u, y, depth = stack.pop()
            for ny in (y - 1, y + 1):
                if (u, ny, depth) in elevation:
                    vertical = True
                for nd in (depth, depth - 1, depth + 1):
                    p = u, ny, nd
                    if p in remaining:
                        remaining.remove(p)
                        stack.append(p)
                        strip.append(p)
        if vertical and len(strip) >= 3 and max(p[1] for p in strip) - min(p[1] for p in strip) >= 2:
            yield strip


@lru_cache(maxsize=2048)
def _lab(material):
    """D65 CIELAB / 100; L* gives perceptually scaled grayscale contrast."""
    meta = BLOCK_COLORS[material]
    r, g, b = (v / 255 for v in meta["rgb"])
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (r, g, b))

    def f(t):
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29

    xx = f((.4124564 * r + .3575761 * g + .1804375 * b) / .95047)
    yy = f(meta["value"])
    zz = f((.0193339 * r + .1191920 * g + .9503041 * b) / 1.08883)
    return 1.16 * yy - .16, 5 * (xx - yy), 2 * (yy - zz)


def _grounding(strip, measured):
    lo = min(y for _, y, _ in strip)
    hi = max(y for _, y, _ in strip)
    end = max(1, math.ceil((hi - lo + 1) * .25))
    lower = [measured[p] for p in strip if p in measured and p[1] < lo + end]
    upper = [measured[p] for p in strip if p in measured and p[1] > hi - end]
    if lower and upper:
        return (sum(_lab(m)[0] for m in lower) / len(lower),
                sum(_lab(m)[0] for m in upper) / len(upper),
                min(len(lower), len(upper)))
    return None


@lru_cache(maxsize=8192)
def _strong_edge(a, b):
    ca, cb = _lab(a), _lab(b)
    # High-contrast chromatic dots can disappear in grayscale.
    return abs(ca[0] - cb[0]) >= .16 or math.dist(ca, cb) >= .28


def _speckles(measured, orientation):
    tested, count, samples = 0, 0, []
    cross = ((-1, 0), (1, 0), (0, -1), (0, 1))
    for (u, y, d), mat in measured.items():
        neighbors = [measured.get((u + du, y + dy, d)) for du, dy in cross]
        # Require a covered, planar cross; an opening or a silhouette is not
        # paint noise. A continuous one-cell stroke keeps two similar neighbours.
        if None in neighbors:
            continue
        tested += 1
        similar = [step for step, n in zip(cross, neighbors) if not _strong_edge(mat, n)]
        if len(similar) >= 2:
            continue
        if similar:
            # The end of a narrow window, a painted stroke or a bent molding
            # can have three unlike neighbours. Follow its remaining neighbour
            # one face farther to distinguish the stroke from an isolated pair.
            du, dy = similar[0]
            next_faces = ((u + 2 * du, y + 2 * dy, d),
                          (u + du + dy, y + dy + du, d), (u + du - dy, y + dy - du, d))
            if any(p in measured and not _strong_edge(mat, measured[p]) for p in next_faces):
                continue
        count += 1
        p = (d, y, u) if orientation < 2 else (u, y, d)
        samples.append(p)
    return tested, count, sorted(samples)[:8]


def _fit_groups(seed, names, colors, counts):
    centers = [colors[m] for m in seed]
    previous = None
    for _ in range(64):
        clusters = [[] for _ in centers]
        for m in names:
            nearest = min(range(len(centers)), key=lambda k: math.dist(colors[m], centers[k]))
            clusters[nearest].append(m)
        # A fixed order for centers and materials makes both equidistant
        # assignments and equal-error partitions independent of map iteration.
        partition = tuple(sorted(tuple(group) for group in clusters if group))
        if partition == previous:
            break
        previous = partition
        centers = []
        for group in partition:
            area = sum(counts[m] for m in group)
            centers.append(tuple(sum(counts[m] * colors[m][i] for m in group) / area
                                 for i in range(3)))
    error = math.fsum(counts[m] * math.dist(colors[m], center) ** 2
                      for group, center in zip(partition, centers) for m in group)
    return error, partition


def _groups(counts):
    """Fit visible area in Lab space, independent of which material ranks first."""
    if not counts:
        return []
    names = sorted(counts)
    colors = {m: _lab(m) for m in names}
    distances = {m: {n: math.dist(colors[m], colors[n]) ** 2 for n in names} for m in names}
    seeds = set()
    for start in names:
        seed = [start]
        nearest = distances[start].copy()
        for _ in range(2):
            candidates = [m for m in names if nearest[m] >= .065 ** 2]
            if not candidates:
                break
            choice = max(candidates, key=lambda m: counts[m] * nearest[m])
            seed.append(choice)
            nearest = {m: min(nearest[m], distances[choice][m]) for m in names}
        seeds.add(tuple(sorted(seed)))
    # Try every material as a starting point, once per distinct set of centers.
    # Minimize actual area-weighted colour error. The target role proportions
    # are assessed only after fitting and have no influence on this selection.
    _, groups = min(_fit_groups(seed, names, colors, counts) for seed in sorted(seeds))
    return [list(group) for group in sorted(groups, key=lambda group: -sum(counts[m] for m in group))]


def _quantile(ordered, counts, fraction):
    threshold = fraction * sum(counts.values())
    accumulated = 0
    for m in ordered:
        accumulated += counts[m]
        if accumulated >= threshold:
            return m


def _tail(ordered, counts, fraction):
    """Weighted temperature and chroma of one end of the value distribution."""
    size = sum(counts.values()) * fraction
    left = size
    warmth = ab_a = ab_b = 0.
    for m in ordered:
        take = min(left, counts[m])
        warmth += take * BLOCK_COLORS[m]["warmth"]
        _, a, b = _lab(m)
        ab_a += take * a
        ab_b += take * b
        left -= take
        if left <= 0:
            break
    return (warmth / size, ab_a / size, ab_b / size) if size else (0., 0., 0.)


def audit_color_hierarchy(grid, *, bounds=None, allow_monochrome=False):
    """Measure exposed vertical facades, including court walls, in an inclusive XYZ box.

    Accepts a VoxelCanvas or mapping from XYZ to blockstate. Defaults to all
    walls. The whole grid governs occlusion even for a bounded review. Surface
    shapes are approximated as blocks. Palette colours model diffuse material,
    independent of biome, illumination, shaders or glass transmission.

    Coverage requires 70% mapped face area. Grayscale needs 0.18 between
    the 5th/95th percentiles of normalized L*. Plinths should sit at least
    0.045 below their own upper walls, weighting by the smaller measured area
    in each pair of endpoint quarters. Three area-weighted CIELAB groups
    estimate field/frame/accent. A majority of emitters or vivid pigment
    (C* >= 60) in the dominant group fails the calm field check. The report
    gives each group's representative, mean lightness, chroma and grain for
    inspection. Identifying a pier, cornice or narrative focal point requires
    visual review. Over 8% high-contrast isolated faces indicates speckle.
    Warm/cool temperature may run either direction. An explicit monochrome
    brief waives only the temperature check.
    """
    blocks = grid if isinstance(grid, Mapping) else grid.blocks
    bounds = _box(bounds)
    counts, unknown = Counter(), Counter()
    levels, examples = [], []
    eligible = noisy = visible = 0
    for i, elevation in enumerate(_visible_faces(blocks, bounds)):
        measured = {}
        for strip in _strips(elevation):
            visible += len(strip)
            for p in strip:
                name = elevation[p]
                material = _material(name)
                if material is None:
                    unknown[name] += 1
                else:
                    measured[p] = material
                    counts[material] += 1
            pair = _grounding(strip, measured)
            if pair:
                levels.append(pair)
        tested, count, points = _speckles(measured, i)
        eligible += tested
        noisy += count
        examples.extend(points)

    known = sum(counts.values())
    coverage = known / visible if visible else 0.
    ordered = sorted(counts, key=lambda m: (_lab(m)[0], m))
    lo = _quantile(ordered, counts, .05)
    hi = _quantile(ordered, counts, .95)
    lower = _lab(lo)[0] if lo else 0.
    upper = _lab(hi)[0] if hi else 0.
    paired_area = sum(area for _, _, area in levels)
    foundation = math.fsum(low * area for low, _, area in levels) / paired_area if paired_area else 0.
    upper_wall = math.fsum(high * area for _, high, area in levels) / paired_area if paired_area else 0.
    roles = {}
    for name, group in zip(("field", "structure", "accent"), _groups(counts)):
        area = sum(counts[m] for m in group)
        lightness = sum(_lab(m)[0] * counts[m] for m in group) / area
        chroma = {m: math.hypot(*_lab(m)[1:]) for m in group}
        # Indicate a dominant field of intrinsically vivid pigment or lamps.
        # Texture grain is reported independently: a repeated texture need
        # not disrupt the quiet field when viewed from architectural distance.
        salient = sum(counts[m] for m in group if chroma[m] >= .60 or m in _EMISSIVE) / area
        roles[name] = {"share": round(area / known, 5), "materials": group,
                       "representative": max(group, key=counts.get),
                       "mean_lightness": round(lightness, 5),
                       "mean_chroma": round(sum(chroma[m] * counts[m] for m in group) / area, 5),
                       "mean_texture_noise": round(sum(BLOCK_COLORS[m]["texture_noise"] * counts[m]
                                                       for m in group) / area, 5),
                       "vivid_or_emissive_share": round(salient, 5)}
    balanced = len(roles) == 3 and all(a <= role["share"] <= b
                                        for role, (a, b) in zip(roles.values(), _ROLE_RANGES))
    calm_field = bool(roles) and roles["field"]["vivid_or_emissive_share"] <= .50
    rate = noisy / eligible if eligible else 0.
    shadow, highlight = _tail(ordered, counts, .15), _tail(reversed(ordered), counts, .15)
    delta = highlight[0] - shadow[0]
    # Near-neutral stone can play either endpoint, but stronger colours both on
    # the same side of the temperature axis do not establish a warm/cool pair.
    changed = (abs(delta) >= .085 and min(shadow[0], highlight[0]) <= .05
               and max(shadow[0], highlight[0]) >= -.05
               and math.dist(shadow[1:], highlight[1:]) >= .045)
    direction = ("cool_to_warm" if delta > 0 else "warm_to_cool") if changed else "none"
    metrics = {
        "coverage": {"ok": bool(visible) and coverage >= .70, "known_share": round(coverage, 5),
                     "unknown_materials": dict(sorted(unknown.items()))},
        "value_spread": {"ok": upper - lower >= .18, "p05_lightness": round(lower, 5),
                         "p95_lightness": round(upper, 5), "spread": round(upper - lower, 5)},
        "grounding": {"ok": bool(levels) and upper_wall - foundation >= .045,
                      "paired_strips": len(levels), "paired_endpoint_area": paired_area,
                      "plinth_lightness": round(foundation, 5),
                      "upper_lightness": round(upper_wall, 5), "difference": round(upper_wall - foundation, 5)},
        "composition": {"ok": balanced and calm_field, "target_shares": [.6, .3, .1],
                        "area_balance_ok": balanced, "calm_field": calm_field, "roles": roles},
        "speckle": {"ok": rate <= .08, "tested_faces": eligible, "isolated_faces": noisy,
                    "rate": round(rate, 5), "samples": [list(p) for p in sorted(set(examples))[:8]]},
        "hue_shift": {"ok": changed or (bool(known) and bool(allow_monochrome)),
                      "monochrome_exemption": bool(known and allow_monochrome and not changed),
                      "direction": direction, "shadow_warmth": round(shadow[0], 5),
                      "highlight_warmth": round(highlight[0], 5), "warmth_difference": round(delta, 5)},
    }
    issues = [{"issue": _ISSUES[k][0], "metric": k, "guidance": _ISSUES[k][1]}
              for k, v in metrics.items() if not v["ok"]]
    return {"ok": not issues, "issues": issues, "metrics": metrics,
            "sample": {"bounds": [list(p) for p in bounds] if bounds else None,
                       "visible_faces": visible, "known_faces": known,
                       "material_counts": dict(sorted(counts.items()))}}
