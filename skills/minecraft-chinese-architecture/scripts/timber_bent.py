"""Lay out a bracketless, symmetric raised-beam frame with equal purlin steps.

X runs along the ridge, Z across a bent. Bay widths and purlin steps are
distances between one-cell member axes. Supply integer purlin TOP elevations,
eave through ridge. Each base occupies Y=0; the post begins at Y=1.
The two equal eave projections follow the first roof segment. This scale
uses square timbers, narrowing transverse beams and half-step exposed rafters.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from itertools import accumulate
from pathlib import Path
from tempfile import TemporaryDirectory

from block_state import normalize_state
from voxel_model import Model


def rounded_ratio(numerator, denominator):
    """Nearest integer, ties toward the higher physical elevation/coordinate."""
    return (2 * numerator + denominator) // (2 * denominator)


def write_stages(folder, bays, step, tops, overhang, spacing, wood):
    """Write four cumulative NPZ models to an empty destination; all share XYZ bounds."""
    if not bays or any(span < 2 for span in bays):
        raise ValueError("Specify at least one bay of two or more blocks between axes")
    if step < 2 or overhang < 0 or spacing < 2:
        raise ValueError("Step and minimum rafter spacing must be >=2; overhang must be >=0")
    if len(tops) < 2 or tops[0] < 4:
        raise ValueError("Give at least eave and ridge elevations, starting at Y>=4")
    rises = [b - a for a, b in zip(tops, tops[1:])]
    if any(not 1 <= rise <= step for rise in rises):
        raise ValueError("Each purlin step must rise by 1 block or more, up to a 1:1 slope")
    if any(rise < 2 for rise in rises[:-1]):
        raise ValueError("Intermediate beam tiers need a rise >=2 for a visible short post")

    axes = list(accumulate(bays, initial=0))
    half_depth = step * len(rises)
    depth = 2 * half_depth

    def rafter_level(distance):
        # Height in half-blocks. Extend the eave segment beyond the front/rear post.
        band = max(0, min(distance // step, len(rises) - 1))
        offset = distance - band * step
        return 2 * tops[band] + rounded_ratio(2 * rises[band] * offset, step)

    if rafter_level(-overhang) < 2:
        raise ValueError("Projected eave drops below the top of the base; revise the section")
    model = Model((0, 0, -overhang), (axes[-1], tops[-1], depth + overhang))
    along_x, upright, along_z = [normalize_state(f"stripped_{wood}_log[axis={a}]") for a in "xyz"]
    bottom, top = [normalize_state(f"{wood}_slab[type={t}]") for t in ("bottom", "top")]
    stair = {direction: normalize_state(f"{wood}_stairs[facing={direction},half=bottom,shape=straight]")
             for direction in ("north", "south")}
    base = normalize_state("polished_andesite")
    lanes = {0}
    for start, width in zip(axes, bays):
        divisions = max(1, width // spacing)
        lanes.update(start + rounded_ratio(i * width, divisions) for i in range(1, divisions + 1))

    dest = Path(folder)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError(f"Choose a new or empty output directory: {dest}")
    with TemporaryDirectory(dir=dest.parent) as scratch:
        stages = Path(scratch)
        for x in axes:
            for z in (0, depth):
                model.set(x, 0, z, base)
                model.box((x, 1, z), (x, tops[0] - 3, z), upright)
        model.save(stages / "01-posts.npz")

        for x in axes:
            for tier, purlin_top in enumerate(tops[:-1]):
                left = tier * step
                right = depth - left
                beam_y = purlin_top - 2
                if tier:
                    for z in (left, right):
                        model.box((x, tops[tier - 1] - 1, z), (x, beam_y - 1, z), upright)
                model.box((x, beam_y, left), (x, beam_y, right), along_z)
            model.box((x, tops[-2] - 1, half_depth), (x, tops[-1] - 2, half_depth), upright)
        model.save(stages / "02-cross-frames.npz")

        for i, purlin_top in enumerate([*tops, *reversed(tops[:-1])]):
            y, z = purlin_top - 1, i * step
            model.box((0, y, z), (axes[-1], y, z), along_x)
        model.save(stages / "03-purlins.npz")

        for x in sorted(lanes):
            for end_z, inward, facing in ((0, 1, "south"), (depth, -1, "north")):
                for distance in range(-overhang, half_depth):
                    z = end_z + inward * distance
                    start = rafter_level(distance)
                    end = rafter_level(distance + 1)
                    # Bridge every adjoining half-level. At a whole-block
                    # boundary two slabs meet vertically; a straight stair
                    # joins bottom to top within a voxel with its high end inward.
                    for y in range(start // 2, end // 2 + 1):
                        lower = start <= 2 * y <= end
                        upper = start <= 2 * y + 1 <= end
                        state = stair[facing] if lower and upper else (bottom if lower else top)
                        model.set(x, y, z, state)
            model.set(x, tops[-1], half_depth, bottom)
        model.save(stages / "04-rafters.npz")

        # Exclusive publication protects another run using the same directory.
        # Roll back only our own new links if a later stage cannot be published.
        dest.mkdir(exist_ok=True)
        with ExitStack() as rollback:
            for path in sorted(stages.glob("*.npz")):
                target = dest / path.name
                target.hardlink_to(path)
                rollback.callback(target.unlink)
            rollback.pop_all()
    return axes, sorted(lanes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New or empty directory for cumulative NPZ stages")
    parser.add_argument("--bays", nargs="+", type=int, required=True, help="Consecutive X axis spacings")
    parser.add_argument("--step", type=int, required=True, help="Equal Z distance between purlin axes")
    parser.add_argument("--tops", nargs="+", type=int, required=True, help="Absolute Y tops from eave to ridge")
    parser.add_argument("--overhang", type=int, required=True, help="Z axis-to-axis distance to the outermost rafter cell")
    parser.add_argument("--spacing", type=int, default=2, help="Target minimum rafter-axis spacing within each bay")
    parser.add_argument("--wood", default="spruce", help="Vanilla family with stripped logs, slabs and stairs")
    args = parser.parse_args()
    try:
        axes, lanes = write_stages(args.out, args.bays, args.step, args.tops, args.overhang, args.spacing, args.wood)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Bent X: {axes}\nRafter X: {lanes}\nStages: {args.out.resolve()}")


if __name__ == "__main__":
    main()
