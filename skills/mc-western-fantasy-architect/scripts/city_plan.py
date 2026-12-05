"""Block-coordinate masterplans. Polygons follow voxel edges, X east and Z south."""

import math
import random
from bisect import bisect_right
from itertools import groupby
from statistics import median


# Each ordered district names a specific landform and its finished surface level.
_DISTRICTS = {
    "concentric_ring": (("outer_fields", 2), ("outer_ward", 6), ("middle_ward", 18), ("crown_terrace", 32)),
    "tidal_pyramid": (("tidal_flats", 0), ("strand", 5), ("pilgrim_quarter", 17), ("abbey_mount", 33)),
    "river_peninsula": (("oxbow", 0), ("outer_meadows", 3), ("neck_market", 7), ("river_ward", 11), ("prow", 19)),
    "gorge_fortress": (("gorge_water", 0), ("rim_shelf", 17), ("west_bailey", 28), ("east_keep", 37)),
    "canal_republic": (("canals", 0), ("boat_yards", 2), ("merchant_islands", 4), ("civic_island", 7)),
    "star_citadel": (("glacis", 3), ("moat", 0), ("bastions", 10), ("inner_ward", 14), ("command_court", 19)),
    "acropolis_lower_town": (("lower_town", 4), ("stoa_quarter", 8), ("hillside", 17), ("sanctuary", 31)),
    "ridge_pass": (("valley_lakes", 0), ("lake_steps", 8), ("pass_villages", 18), ("ridge_crest", 29)),
}


def _ridge(x):
    return .40 * math.sin(2.4 * (x + .1)) + .32 * x


def _gorge(z):
    return .10 * math.sin(2.8 * z) + .08 * z


def _canal(z):
    return .33 * math.sin(2.8 * z + .3)


def _river(x):
    return .12 * math.sin((x + .7) * 2)


def _star_radius(angle):
    # Exact ray/edge intersection of a regular ten-vertex bastioned enceinte.
    step = math.pi / 5
    sector, within = divmod((angle + math.pi / 2) % math.tau, step)
    inner, outer = (.98, .61) if int(sector) % 2 == 0 else (.61, .98)
    return inner * outer * math.sin(step) / (outer * math.sin(step - within) + inner * math.sin(within))


def _district_and_open_space(style, x, z):
    """Survey a cell centre in normalized coordinates [-1, 1]."""
    if style == "concentric_ring":
        r = math.hypot(x, z)
        zone = 3 if r <= .37 else 2 if r <= .72 else 1 if r <= 1.01 else 0
        return zone, "plaza" if .28 < r < .45 or .62 < r < .82 else None
    if style == "tidal_pyramid":
        r = math.hypot((x + .04) / .95, (z + .10) / .88)
        if r > 1 + .055 * math.sin(3 * math.atan2(z + .10, x + .04)):
            if abs(x + .08) < .055 and z > .50:
                return 1, None  # exposed causeway continues south across the flats
            return 0, "water"
        summit = math.hypot((x + .08) / .82, (z + .40) / .94)
        return (3 if summit < .32 else 2 if summit < .70 else 1), None
    if style == "river_peninsula":
        bend = math.hypot((x + .55) / 1.34, (z - _river(x)) / .65)
        if .87 < bend < 1.52:
            return 0, "water"
        if bend >= 1.52:
            return 1, None
        return (4 if x > .16 else 3 if x > -.43 else 2), None
    if style == "gorge_fortress":
        run = x - _gorge(z)
        if abs(run) < .29 + .035 * math.cos(3 * z):
            return 0, "water"
        return (1 if abs(run) < .57 else 2 if run < 0 else 3), None
    if style == "canal_republic":
        if abs(x - _canal(z)) < .18 or any(abs(z - cross - .06 * x) < .065 for cross in (-.56, .06, .63)):
            return 0, "water"
        return (3 if x > _canal(z) and -.55 < z < .1 else 2 if z < .59 else 1), None
    if style == "star_citadel":
        r = math.hypot(x, z)
        wall = r / _star_radius(math.atan2(z, x))
        if 1 < wall < 1.51:
            return 1, "water"
        zone = 0 if wall >= 1.51 else 4 if r < .28 else 3 if wall < .67 else 2
        return zone, "plaza" if .30 < r < .41 else None
    if style == "acropolis_lower_town":
        hill = math.hypot((x + .48) / .53, (z + .45) / .47)
        agora = -.29 < x < .48 and .11 < z < .78
        stoa = -.01 < x < .90 and -.75 < z < -.20
        palestra = -.92 < x < -.46 and .19 < z < .97
        zone = 3 if hill < .67 else 2 if hill < 1.20 else 1 if z < .1 else 0
        return zone, "plaza" if agora or stoa or palestra else None
    run = z - _ridge(x)
    if abs(run) > .65:
        return 0, "water"
    return (3 if abs(run) < .17 else 2 if abs(run) < .45 else 1), None


def _arc(radius, angles, cx=0, cz=0, xscale=1, zscale=1):
    return [(cx + xscale * radius * math.cos(a), cz + zscale * radius * math.sin(a)) for a in angles]


def _site(style):
    """Hero, gate, secondary lane and candidate domestic frontages for each landform."""
    if style == "concentric_ring":
        lots = []
        for radius, count in ((.19, 8), (.54, 22), (.91, 34)):
            lots.extend(_arc(radius, [math.tau * (i + .32) / count for i in range(count)]))
        return (0, 0), (0, .98), _arc(.49, [i * math.pi / 16 for i in range(33)]), lots
    if style == "tidal_pyramid":
        # A rising pilgrim lane wraps the summit; cottages follow the outside of the turns.
        angles = [i * math.pi / 16 for i in range(50)]
        lane = [(-.08 + (.77 - .011 * i) * math.cos(a),
                 -.40 + (.73 - .010 * i) * math.sin(a) + (.30 - .005 * i)) for i, a in enumerate(angles)]
        lots = [(-.08 + (.88 - .011 * i) * math.cos(a),
                 -.40 + (.82 - .010 * i) * math.sin(a) + (.34 - .006 * i)) for i, a in enumerate(angles)]
        return (-.08, -.40), (-.08, .98), lane, lots
    if style == "river_peninsula":
        lane = [(x, _river(x) + .18 * math.cos(x * 1.8)) for x in (-.98, -.74, -.53, -.26, 0, .23, .40)]
        lots = []
        for i in range(11):
            x = -.93 + i * .135
            for offset in (-.73, -.40, .46, .75):
                bank = .55 * math.sqrt(max(0, 1 - ((x + .55) / 1.18) ** 2))
                lots.append((x, _river(x) + offset * bank))
        return (.39, .04), (-.98, -.06), lane, lots
    if style == "gorge_fortress":
        lane = [(_gorge(z) - .50 - .045 * math.cos(4 * z), z) for z in (-.98, -.72, -.48, -.2, .13, .40, .66, .98)]
        lots = [(_gorge(z) + off + .027 * math.sin(5 * z + off), z)
                for z in [-.88 + i * .15 for i in range(13)] for off in (-.85, -.66, -.40, .42, .66, .84)]
        return (.69, -.68), (-.95, .06), lane, lots
    if style == "canal_republic":
        lane = [(_canal(z) - .24, z) for z in [-.96 + i * .12 for i in range(17)]]
        lots = [(x, z + .06 * x) for z in (-.85, -.72, -.36, -.18, .27, .46, .81, .93)
                for x in [-.91 + i * .15 for i in range(13)]]
        return (.55, -.33), (.55, .98), lane, lots
    if style == "star_citadel":
        angles = [-math.pi / 2 + i * math.pi / 5 for i in range(11)]
        lane = [(.71 * _star_radius(a) * math.cos(a), .71 * _star_radius(a) * math.sin(a)) for a in angles]
        lots = []
        for i in range(5):
            a = -math.pi / 2 + i * math.tau / 5
            for radius, spread in ((.21, .32), (.48, .30), (.61, .23), (.82, .09), (.56, .53)):
                lots.extend(_arc(radius, [a - spread, a + spread]))
        return (0, 0), (0, .98), lane, lots
    if style == "acropolis_lower_town":
        lane = [(-.88, .94), (-.36, .93), (-.36, .42), (-.40, .07), (-.75, -.06), (-.86, -.29), (-.74, -.51)]
        lots = [(x, z + .032 * math.sin(4 * x + z)) for z in [-.91 + i * .145 for i in range(14)]
                for x in [-.91 + i * .15 for i in range(13)]]
        return (-.48, -.45), (.87, .97), lane, lots
    lane = [(x, _ridge(x) + .26 + .07 * math.sin(6 * x)) for x in [-.95 + i * .10 for i in range(20)]]
    lots = [(x, _ridge(x) + off + .025 * math.cos(4 * x)) for x in [-.93 + i * .13 for i in range(15)]
            for off in (-.53, -.31, -.04, .42, .55)]
    return (.60, _ridge(.60)), (-.98, -.64), lane, lots


def _merged_rects(grid, x_edges, z_edges):
    """Merge equal horizontal runs vertically; emitted half-open rectangles never overlap."""
    active = {}
    for row, values in enumerate(grid):
        current = {}
        column = 0
        for label, run in groupby(values):
            end = column + sum(1 for _ in run)
            key = (label, x_edges[column], x_edges[end])
            current[key] = active.pop(key, z_edges[row])
            column = end
        for (label, x0, x1), z0 in active.items():
            yield label, (x0, z0, x1, z_edges[row])
        active = current
    for (label, x0, x1), z0 in active.items():
        yield label, (x0, z0, x1, z_edges[-1])


def _polygon(rect):
    x0, z0, x1, z1 = rect
    return [[x0, z0], [x1, z0], [x1, z1], [x0, z1]]


def _intersects_path(rect, path):
    # Clip each segment against the lot expanded by the ribbon half-width.
    # Square ends also keep the outside edges of turns and landings clear.
    pad = path["width"] / 2
    points = path["polyline"]
    for a, b in zip(points, points[1:]):
        enter, leave = 0., 1.
        for axis in range(2):
            lo, hi = rect[axis] - pad, rect[axis + 2] + pad
            start, change = a[axis], b[axis] - a[axis]
            if change == 0:
                if not lo <= start <= hi:
                    break
            else:
                t1, t2 = (lo - start) / change, (hi - start) / change
                enter, leave = max(enter, min(t1, t2)), min(leave, max(t1, t2))
                if enter > leave:
                    break
        else:
            return True
    return False


def generate_city_plan(archetype, *, width=320, depth=320, seed=0):
    """Survey one of eight medieval sites, using integer block coordinates.

    Width and depth are at least 64. Polygon vertices describe block edges;
    a plot rect is [x0,z0,x1,z1] with exclusive upper edges. base_y is the
    floor block elevation. Heights measure from that floor and omit terrain.
    Water/plaza reservations partition their true occupied area even under a
    bridge or causeway sightline. Secondary lane ribbons also exclude houses.
    """
    if not isinstance(archetype, str) or archetype not in _DISTRICTS:
        raise ValueError("archetype must be one of " + ", ".join(_DISTRICTS))
    for name, n in (("width", width), ("depth", depth)):
        if type(n) is not int or n < 64:
            raise ValueError(f"{name} must be an integer >= 64")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    rng = random.Random(seed)
    districts = _DISTRICTS[archetype]

    # A bounded survey mesh keeps large sites cheap. The last band of blocks
    # is retained at odd sizes; area uses the actual, possibly unequal cells.
    def edges(n):
        count = min(n, 96)
        return [i * n // count for i in range(count + 1)]

    xs, zs = edges(width), edges(depth)
    survey = [[_district_and_open_space(archetype, (x0 + x1) / width - 1, (z0 + z1) / depth - 1)
               for x0, x1 in zip(xs, xs[1:])] for z0, z1 in zip(zs, zs[1:])]
    zone_grid = [[cell[0] for cell in row] for row in survey]
    open_grid = [[cell[1] for cell in row] for row in survey]
    zone_shapes = [[] for _ in districts]
    for index, rect in _merged_rects(zone_grid, xs, zs):
        zone_shapes[index].append(_polygon(rect))
    open_spaces = []
    areas = {"water": 0, "plaza": 0}
    for kind, rect in _merged_rects(open_grid, xs, zs):
        if kind:
            area = (rect[2] - rect[0]) * (rect[3] - rect[1])
            areas[kind] += area
            open_spaces.append({"kind": kind, "polygon": _polygon(rect), "area": area})

    def point(xz):
        return [min(n - 1, max(0, int((v + 1) * n / 2))) for v, n in zip(xz, (width, depth))]

    hero, gate, winding_lane, candidates = _site(archetype)
    hero_anchor = point(hero)
    scale = min(width, depth)
    # At city scale the full 27-block boulevard fits between the first houses.
    # Keep a single-block centreline at other scales, with a 55-block upper limit.
    vista_width = max(5, min(55, round(27 * scale / 320)))
    if vista_width % 2 == 0:
        vista_width += 1
    vista = {"id": "gate_to_monument", "polyline": [point(gate), hero_anchor], "width": vista_width}
    lane = {"id": "district_lane", "polyline": [point(p) for p in winding_lane], "width": max(2, scale // 65)}
    occupied = []
    plots = []

    def reserve_lot(anchor, desired_width, desired_depth, kind):
        x, z = anchor
        index, reservation = survey[bisect_right(zs, z) - 1][bisect_right(xs, x) - 1]
        if reservation:
            return
        for fraction in (1., .80, .63, .48):
            w, d = max(3, round(desired_width * fraction)), max(3, round(desired_depth * fraction))
            x0, z0 = x - w // 2, z - d // 2
            x1, z1 = x0 + w, z0 + d
            if not (0 <= x0 < x1 <= width and 0 <= z0 < z1 <= depth):
                continue
            rect = [x0, z0, x1, z1]
            if any(x0 <= rx1 and rx0 <= x1 and z0 <= rz1 and rz0 <= z1 for rx0, rz0, rx1, rz1 in occupied):
                continue
            if kind == "residential" and any(_intersects_path(rect, route) for route in (vista, lane)):
                continue
            xx = range(bisect_right(xs, x0) - 1, bisect_right(xs, x1 - 1))
            zz = range(bisect_right(zs, z0) - 1, bisect_right(zs, z1 - 1))
            if any(survey[j][i] != (index, None) for j in zz for i in xx):
                continue
            zone, base_y = districts[index]
            height = 42 if kind == "hero" else rng.randint(11, 16)
            plot_id = "hero" if kind == "hero" else f"house_{len(plots):03d}"
            plots.append({"id": plot_id, "kind": kind, "zone": zone, "anchor": anchor, "rect": rect,
                          "base_y": base_y, "recommended_height": height})
            occupied.append(rect)
            return

    reserve_lot(hero_anchor, round(width * .112), round(depth * .105), "hero")
    for x, z in candidates:
        x, z = x + rng.uniform(-.020, .020), z + rng.uniform(-.020, .020)
        if -1 < x < 1 and -1 < z < 1:
            reserve_lot(point((x, z)), width * rng.uniform(.038, .065), depth * rng.uniform(.037, .058), "residential")
    total_open = sum(areas.values())
    open_ratio = total_open / (width * depth)
    home_heights = [p["recommended_height"] for p in plots if p["kind"] == "residential"]
    median_home_height = median(home_heights)
    hero_height = plots[0]["recommended_height"]
    zones = [{"id": k, "name": k.replace("_", " "), "base_y": y, "polygons": shape}
             for (k, y), shape in zip(districts, zone_shapes)]
    bands = [{"name": k, "elevation": y, "polygons": shape} for (k, y), shape in zip(districts, zone_shapes)]
    return {"archetype": archetype, "width": width, "depth": depth, "seed": seed,
            "zones": zones, "terrain_bands": bands, "vistas": [vista], "lanes": [lane],
            "plots": plots, "hero_plot_id": "hero", "hero_anchor": hero_anchor,
            "negative_space": open_spaces, "negative_space_area": total_open, "negative_space_ratio": open_ratio,
            "metrics": {"water_area": areas["water"], "plaza_area": areas["plaza"],
                        "negative_space_ratio": open_ratio, "residential_count": len(home_heights),
                        "player_height": 2, "hero_to_player": hero_height / 2,
                        "median_residential_height": median_home_height,
                        "hero_to_median_residence": hero_height / median_home_height,
                        "hero_to_tallest_residence": hero_height / max(home_heights),
                        "hero_to_shortest_residence": hero_height / min(home_heights)}}
