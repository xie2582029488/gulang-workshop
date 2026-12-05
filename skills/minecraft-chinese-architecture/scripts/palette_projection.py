"""Compare block counts with six-direction, first-hit orthographic samples.

Input is a dense Y,Z,X NPZ with a string palette and an X,Y,Z origin.
Results describe block IDs seen by model-space rays. No lighting or color pass.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

import block_geometry
import block_palette
from voxel_model import vector3


# Observer position controls depth order. Screen dimensions retain NPZ order.
VIEWS = {"north": (1, False), "south": (1, True),
         "west": (2, False), "east": (2, True),
         "up": (0, True), "down": (0, False)}
XYZ_IN_NPZ = (1, 2, 0)
CENTERS = np.arange(16) + 0.5
STATIC_SHAPES = {"full", "log", "pillar", "slab", "stairs", "trapdoor", "door",
                 "fence", "wall", "fence_gate", "button", "carpet", "pane", "pressure_plate"}


def texture_status(stats):
    if not stats:
        return "missing_texture"
    if stats.get("animated"):
        return "animated_texture"
    if stats.get("has_transparent_pixels"):
        return "texture_alpha"
    return None


def option_mask(option, view, textures, reasons):
    mask = np.zeros((16, 16), dtype=np.uint8)
    if "static_model_incomplete_or_special_renderer" in option["flags"]:
        reasons.add("special_or_incomplete_model")
        return mask + 2
    depth_axis = VIEWS[view][0]
    a, b = [axis for i, axis in enumerate(XYZ_IN_NPZ) if i != depth_axis]
    for element in option["elements"]:
        lo, hi = np.array(element["bounds"])
        if np.any(lo < -1e-6) or np.any(hi > 16 + 1e-6):
            reasons.add("model_extends_outside_owner_cell")
            return np.full_like(mask, 2)
        region = np.ix_((CENTERS >= lo[a]) & (CENTERS < hi[a]),
                        (CENTERS >= lo[b]) & (CENTERS < hi[b]))
        if element["geometry"] != "axis_aligned_box":
            reasons.add("non_box_geometry")
            # Unsupported surfaces may have zero thickness or oblique normals.
            return np.full_like(mask, 2)
        for face in element["faces"].values():
            if face["world_face"] != view:
                continue
            reason = textures.get(face["texture_id"], "missing_texture")
            if reason:
                reasons.add(reason)
            # Any uncertain overlapping face conservatively marks that footprint.
            mask[region] = np.maximum(mask[region], 2 if reason else 1)
    return mask


def state_mask(ident, view, model, shape, textures, reasons):
    if ident in block_geometry.AIR:
        return np.zeros((16, 16), dtype=np.uint8)
    if model is None:
        reason = "state_not_in_java_catalogue"
    elif "fluid_surface_excluded" in model["flags"]:
        reason = "fluid_or_waterlogged"
    elif model["defaulted_properties"]:
        reason = "unspecified_state_properties"
    elif shape not in STATIC_SHAPES or not model["groups"]:
        reason = "unsupported_shape_or_renderer"
    else:
        combined = np.zeros((16, 16), dtype=np.uint8)
        for group in model["groups"]:
            options = [option_mask(opt, view, textures, reasons) for opt in group["alternatives"]]
            merged = options[0].copy()
            for option in options[1:]:
                if np.any(merged != option):
                    reasons.add("weighted_geometry_or_opacity_differs")
                    merged[merged != option] = 2
            combined = np.maximum(combined, merged)
        return combined
    reasons.add(reason)
    return np.full((16, 16), 2, dtype=np.uint8)


def first_hits(blocks, patterns, view):
    axis, reverse = VIEWS[view]
    layers = np.moveaxis(blocks, axis, 0)
    if reverse:
        layers = layers[::-1]
    _, height, width = layers.shape
    step = max(1, 2048 // width)
    occupied = np.any(patterns != 0, axis=(1, 2))
    totals = np.zeros(2 * len(patterns) + 1, dtype=np.int64)
    for y in range(0, height, step):
        strip = layers[:, y:y + step]
        labels = np.zeros((strip.shape[1] * width, 16, 16), dtype=np.int32)
        full = np.zeros(len(labels), dtype=bool)
        for layer in strip:
            ids = layer.ravel()
            idx = np.flatnonzero(occupied[ids] & ~full)
            if not len(idx):
                continue
            current = labels[idx]
            np.copyto(current, patterns[ids[idx]], where=current == 0)
            labels[idx] = current
            full[idx] = current.all(axis=(1, 2))
        # Codes are 0 (background), +(palette index + 1), or its negative.
        totals += np.bincount(labels.ravel() + len(patterns), minlength=len(totals))
    n = len(patterns)
    return totals[n + 1:], totals[:n][::-1], int(totals[n])


def sorted_counts(counts):
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def aggregate(ids, counts):
    result = Counter()
    for ident, count in zip(ids, counts):
        if count and ident not in block_geometry.AIR:
            result[ident] += int(count)
    return sorted_counts(result)


def analyze(path, views, db=None):
    with np.load(path, allow_pickle=False) as source:
        blocks, palette = source["blocks"], source["palette"]
        origin = vector3(source["origin"], "origin").tolist()
    if (blocks.ndim != 3 or not all(blocks.shape) or blocks.dtype.kind not in "iu"
            or palette.ndim != 1 or palette.dtype.kind != "U" or not len(palette)
            or int(blocks.min()) < 0 or int(blocks.max()) >= len(palette)):
        raise ValueError("Expected a dense integer Y,Z,X array indexing a string palette")
    states = [state if ":" in state else "minecraft:" + state for state in palette.tolist()]
    ids = [state.split("[", 1)[0] for state in states]
    counts = np.zeros(len(states), dtype=np.int64)
    for start in range(0, blocks.size, 1_000_000):
        chunk = blocks.flat[start:start + 1_000_000].astype(np.intp, copy=False)
        counts += np.bincount(chunk, minlength=len(states))
    models = {}
    with block_palette._connect(db) as conn:
        shapes = dict(conn.execute("SELECT block_id,shape FROM blocks"))
        textures = {key: texture_status(json.loads(data)) for key, data in
                    conn.execute("SELECT texture_id,statistics FROM textures")}
    for i in np.flatnonzero(counts):
        if ids[i] in shapes and ids[i] not in block_geometry.AIR:
            models[i] = block_geometry.inspect_geometry(states[i], db_path=db)
    inventory = aggregate(ids, counts)
    report = {"schema": "palette-projection/1", "catalog_version": "Java 1.20.1",
              "source_npz": str(Path(path).resolve()), "origin_xyz": origin,
              "dimensions_xyz": [blocks.shape[2], blocks.shape[0], blocks.shape[1]],
              "samples_per_block_face": 256, "nonair_blocks": sum(inventory.values()),
              "nonair_blocks_by_id": inventory,
              "measure": "First covered ray on a 16x16 center grid per cell face, grouped by block ID. "
                         "Fractions use known plus uncertain samples, omitting background. "
                         "Non-static shapes and unknown renderers use the owning cell as an uncertainty "
                         "bound; no geometry or effects outside owning cells are estimated.",
              "views": {}, "state_uncertainty_reasons": {}}
    for view in views:
        patterns = np.zeros((len(states), 16, 16), dtype=np.int32)
        for i in np.flatnonzero(counts):
            reasons = set()
            mask = state_mask(ids[i], view, models.get(i), shapes.get(ids[i]), textures, reasons)
            patterns[i][mask == 1] = i + 1
            patterns[i][mask == 2] = -(i + 1)
            if reasons:
                flags = report["state_uncertainty_reasons"].setdefault(states[i], {})
                flags[view] = sorted(reasons)
        known, unknown, background = first_hits(blocks, patterns, view)
        materials = aggregate(ids, known)
        envelope = int(known.sum() + unknown.sum())
        report["views"][view] = {
            "frame_samples": envelope + background, "background_samples": background,
            "candidate_footprint_samples": envelope, "known_samples": int(known.sum()),
            "uncertain_samples": int(unknown.sum()),
            "uncertain_fraction_of_footprint": float(unknown.sum() / envelope) if envelope else None,
            "known_samples_by_block_id": materials,
            "known_fraction_of_footprint_by_block_id": {k: v / envelope for k, v in materials.items()},
            "first_uncertain_owner_samples_by_block_id": aggregate(ids, unknown)}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("npz", type=Path)
    parser.add_argument("--views", nargs="+", choices=list(VIEWS), default=list(VIEWS),
                        help="Observer positions (north looks toward +Z, up looks down)")
    parser.add_argument("--db", help="Override the packaged Java 1.20.1 SQLite catalogue")
    parser.add_argument("--out", type=Path, help="Write report as UTF-8 JSON instead of stdout")
    args = parser.parse_args()
    result = json.dumps(analyze(args.npz, args.views, args.db), ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)


if __name__ == "__main__":
    main()
