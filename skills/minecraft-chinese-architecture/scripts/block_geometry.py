"""Inspect Java 1.20.1 static block model geometry using the packaged palette.

The local axes are +X east, +Y up, +Z south, in sixteenths of a block.
Multipart groups coexist. A weighted list within a group chooses one model.
Point probes test closed element bounds before face culling or texture alpha.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sqlite3

import numpy as np

import block_palette as palette


CENTER = np.array([8.0, 8.0, 8.0])
TOLERANCE = 1e-7
AIR = {"minecraft:air", "minecraft:void_air", "minecraft:cave_air"}
FLUID = {"minecraft:water", "minecraft:lava", "minecraft:bubble_column"}


def _numbers(values):
    """Round output only. Preserve fractional vertices, including chain planes."""
    values = np.asarray(values, dtype=float).round(8)
    return np.where(values == 0, 0.0, values).tolist()


def _groups(blockstate, props):
    if "variants" in blockstate:
        for key, options in blockstate["variants"].items():
            when = dict(item.split("=", 1) for item in key.split(",") if item)
            if palette._matches(when, props):
                yield when, options
    else:
        for part in blockstate.get("multipart", []):
            when = part.get("when", {})
            if palette._matches(when, props):
                yield when, part["apply"]


def _element(element, model, outer, points):
    low, high = np.array([element["from"], element["to"]], dtype=float)
    rotation = element.get("rotation")
    linear = np.eye(3)
    origin = CENTER
    if rotation:
        axis, angle = rotation["axis"], rotation["angle"]
        origin = np.asarray(rotation["origin"], dtype=float)
        linear = palette._rotation(axis, angle)
        if rotation.get("rescale"):
            # FaceBakery expands the axes perpendicular to the rotation axis.
            scale = np.full(3, 1.0 / np.cos(np.deg2rad(angle)))
            scale["xyz".index(axis)] = 1
            linear = np.diag(scale) @ linear

    matrix = outer @ linear
    offset = CENTER + outer @ (origin - CENTER - linear @ origin)
    corners = np.array(list(itertools.product(*zip(low, high))))
    vertices = corners @ matrix.T + offset
    extent = np.array([vertices.min(axis=0), vertices.max(axis=0)])
    inverse = np.linalg.inv(matrix)
    local_points = (points - offset) @ inverse.T
    hits = np.all((local_points >= low - TOLERANCE) &
                  (local_points <= high + TOLERANCE), axis=1)

    faces = {}
    for face, data in element.get("faces", {}).items():
        normal = inverse.T @ palette.NORMALS[face]
        normal /= np.linalg.norm(normal)
        direction = next((name for name, axis in palette.NORMALS.items()
                          if np.allclose(normal, axis, atol=TOLERANCE)), "angled")
        texture, _ = palette._resolve_texture(data["texture"], model["textures"])
        faces[face] = {"world_face": direction, "normal": _numbers(normal),
                       "texture_id": texture}

    dimension = int(np.count_nonzero(high - low > TOLERANCE))
    axis_aligned = all(np.count_nonzero(abs(column) > TOLERANCE) == 1
                       for column in matrix.T)
    geometry = ["point", "line", "plane",
                "axis_aligned_box" if axis_aligned else "oriented_box"][dimension]
    return {
        "geometry": geometry,
        "bounds": _numbers(extent),
        "vertices": _numbers(vertices),
        "model_from": element["from"], "model_to": element["to"],
        "element_rotation": rotation,
        "faces": faces,
    }, hits


def _option(option, total_weight, catalog, points, ident):
    model_id = palette._resource(option["model"])
    model = catalog.model(model_id)
    x, y = option.get("x", 0), option.get("y", 0)
    if x % 90 or y % 90:
        raise ValueError(f"Unsupported blockstate rotation {x}, {y} for {model_id}")
    outer = palette._rotation("y", -y) @ palette._rotation("x", -x)
    elements = []
    hits = np.zeros(len(points), dtype=bool)
    for element in model["elements"]:
        if element.get("faces"):
            record, found = _element(element, model, outer, points)
            elements.append(record)
            hits |= found
    flags = list(model.get("flags", []))
    known = not flags and (bool(elements) or ident in AIR)
    if not known:
        flags.append("static_model_incomplete_or_special_renderer")
    if any(e["geometry"] != "axis_aligned_box" for e in elements):
        flags.append("bounding_box_encloses_plane_or_oriented_geometry")
    weight = option.get("weight", 1)
    return {
        "model": model_id, "inheritance": model.get("inheritance", []),
        "state_rotation": {"x": x, "y": y, "uvlock": option.get("uvlock", False)},
        "weight": weight, "total_weight": total_weight, "elements": elements,
        "point_hits": hits.tolist() if known else [None] * len(points),
        "flags": flags,
    }


def inspect_geometry(state, *, db_path=None, points=(), require_complete=False):
    """Return static model alternatives, transformed elements, faces and probes.

    Each group is additive. Within each group only one alternative is selected.
    Missing properties use registry defaults unless require_complete is true.
    """
    ident, overrides = palette._parse_id(state)
    points = np.asarray(points, dtype=float)
    if points.size == 0:
        points = np.empty((0, 3))
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("Expected finite probe points as a list of [X, Y, Z]")

    with palette._connect(db_path) as conn:
        meta = {key: json.loads(value) for key, value in conn.execute(
            "SELECT key,value FROM meta WHERE key IN "
            "('minecraft_version','schema','asset_fingerprint')")}
        if meta.get("minecraft_version") != "1.20.1" or meta.get("schema") != "block-palette/1":
            raise ValueError("Expected the Java 1.20.1 block-palette/1 catalogue")
        row = conn.execute(
            "SELECT allowed,defaults,blockstate FROM blocks WHERE block_id=?", (ident,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown 1.20.1 block: {ident}")
        allowed, defaults, blockstate = (json.loads(v) for v in row)
        props = palette._state(ident, allowed, defaults, overrides)
        defaulted = sorted(set(props) - set(overrides))
        if require_complete and defaulted:
            raise ValueError("Missing state properties: " + ", ".join(defaulted))
        catalog = palette._Catalog(conn)
        groups = []
        for when, options in _groups(blockstate, props):
            options = options if isinstance(options, list) else [options]
            total_weight = sum(option.get("weight", 1) for option in options)
            alternatives = [_option(o, total_weight, catalog, points, ident) for o in options]
            groups.append({"when": when, "alternatives": alternatives})

    flags = {flag for group in groups for alt in group["alternatives"] for flag in alt["flags"]}
    empty_multipart = not groups and "multipart" in blockstate
    if not groups and not empty_multipart:
        flags.add("no_matching_static_model")
    if any(len(g["alternatives"]) > 1 for g in groups):
        flags.add("weighted_alternatives_choose_one_per_group")
    if ident in FLUID or props.get("waterlogged") == "true":
        flags.add("fluid_surface_excluded")
    if empty_multipart:
        flags.add("no_multipart_components_selected")
    if set(props) & {"east", "south", "north", "west", "shape", "in_wall"}:
        flags.add("neighbor_dependent_properties_taken_as_supplied")

    probes = []
    for i, point in enumerate(points):
        votes = [[alt["point_hits"][i] for alt in group["alternatives"]] for group in groups]
        if any(v and all(hit is True for hit in v) for v in votes):
            result = "guaranteed"
        elif any(True in v for v in votes):
            result = "possible"
        elif any(None in v for v in votes) or (not groups and not empty_multipart):
            result = "unknown"
        else:
            result = "outside"
        probes.append({"point": _numbers(point), "static_element_hit": result})
    return {
        "schema": "block-geometry/1", "source": meta,
        "state": palette._state_text(ident, props), "properties": props,
        "defaulted_properties": defaulted,
        "coordinate_system": "Local model units 0..16; +X east, +Y up, +Z south.",
        "scope": ("Pre-alpha static model elements in the supplied state. Bounds are envelopes. "
                  "Point probes include element boundaries. Texture cutouts, neighbor face culling, "
                  "position offsets, fluids, block entity rendering, collision and placement rules "
                  "require separate evidence."),
        "selection": "All matched groups coexist; choose one weighted alternative in each group.",
        "groups": groups, "probes": probes, "flags": sorted(flags),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", help="Example: minecraft:oak_log[axis=x]")
    parser.add_argument("--db", help="Alternate path to the packaged 1.20.1 palette database")
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--point", type=float, nargs=3, action="append", default=[],
                        metavar=("X", "Y", "Z"), help="Repeat for additional probe points")
    args = parser.parse_args()
    try:
        report = inspect_geometry(args.state, db_path=args.db, points=args.point,
                                  require_complete=args.require_complete)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
