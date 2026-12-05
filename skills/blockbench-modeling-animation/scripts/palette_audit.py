"""Read-only masked PNG palette/OKLab audit. Atlas occupancy, not surface or visual approval."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


def rgba(path):
    with Image.open(path) as image:
        return np.array(image.convert('RGBA'))


def binary_mask(path, shape):
    a = rgba(path)
    if a.shape[:2] != shape:
        raise ValueError('Mask and texture dimensions differ; remapped UV requires correspondence first')
    if not (np.all(a[..., 3] == 255) and np.all(a[..., :3] == a[..., :1])
            and np.all((a[..., 0] == 0) | (a[..., 0] == 255))):
        raise ValueError('Mask must be opaque binary black/white, without antialiasing')
    return a[..., 0] == 255


def color_metrics(rgb):
    """sRGB bytes -> linear relative luminance and OKLab (D65)."""
    c = np.asarray(rgb, dtype=float) / 255.0
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    y = linear @ np.array([0.2126, 0.7152, 0.0722])
    lms = linear @ np.array([
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]).T
    lab = np.cbrt(lms) @ np.array([
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]).T
    return y, lab


def largest_component(a, selected):
    """Four-connected same-RGBA component in atlas space only."""
    h, w = selected.shape
    visited = np.zeros((h, w), dtype=bool)
    packed = (a[..., 0].astype(np.uint32) | (a[..., 1].astype(np.uint32) << 8)
              | (a[..., 2].astype(np.uint32) << 16) | (a[..., 3].astype(np.uint32) << 24))
    largest = 0
    for row, col in zip(*np.nonzero(selected)):
        if visited[row, col]:
            continue
        color = packed[row, col]
        queue = [(row, col)]
        visited[row, col] = True
        count = 0
        while queue:
            r, c = queue.pop()
            count += 1
            for nr, nc in ((r-1, c), (r+1, c), (r, c-1), (r, c+1)):
                if (0 <= nr < h and 0 <= nc < w and selected[nr, nc]
                        and not visited[nr, nc] and packed[nr, nc] == color):
                    visited[nr, nc] = True
                    queue.append((nr, nc))
        largest = max(largest, count)
    return largest


def describe(a, mask, dark=0.25, highlight=0.85):
    selected = mask & (a[..., 3] > 0)
    pixels = a[selected]
    count = len(pixels)
    result = {'effective_nontransparent_texels': count,
              'fully_transparent_masked_texels': int(np.sum(mask & (a[..., 3] == 0)))}
    if not count:
        return {**result, 'status': 'empty', 'palette_rgba_count': 0}
    y, lab = color_metrics(pixels[:, :3])
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    warm = lab[:, 1] * math.cos(math.radians(50)) + lab[:, 2] * math.sin(math.radians(50))
    colors, counts = np.unique(pixels, axis=0, return_counts=True)
    order = np.argsort(-counts, kind='stable')
    palette = []
    cy, clab = color_metrics(colors[:, :3])
    for i in order[:256]:
        l, aa, bb = clab[i]
        c = float(math.hypot(aa, bb))
        palette.append({'rgba': colors[i].tolist(), 'texels': int(counts[i]),
                        'fraction': float(counts[i] / count), 'Y': float(cy[i]),
                        'L': float(l), 'C': c,
                        'h_degrees': float(math.degrees(math.atan2(bb, aa)) % 360) if c >= 0.005 else None})
    def quantiles(values):
        return dict(zip(['p05', 'p50', 'p95'], map(float, np.quantile(values, [0.05, 0.5, 0.95]))))
    return {**result, 'status': 'measured', 'palette_rgba_count': len(colors),
            'palette_top_256': palette, 'palette_rows_truncated': len(colors) > 256,
            'Y': quantiles(y), 'oklab_L': quantiles(lab[:, 0]), 'oklab_C': quantiles(chroma),
            'warm_axis_50deg': quantiles(warm),
            'dark_fraction': float(np.mean(lab[:, 0] <= dark)),
            'highlight_fraction': float(np.mean(lab[:, 0] >= highlight)),
            'largest_flat_component_fraction': largest_component(a, selected) / count,
            'semitransparent_texels': int(np.sum(pixels[:, 3] < 255))}


def compare(before, after, roi):
    if before.shape != after.shape or roi.shape != after.shape[:2]:
        raise ValueError('Before, after and ROI must share dimensions and UV correspondence')
    # Include transparent RGB, alpha and atlas padding: these are also protected data.
    changed = np.any(before != after, axis=2)
    outside = int(np.sum(changed & ~roi))
    return {'changed_rgba_texels': int(np.sum(changed)),
            'changed_inside_roi': int(np.sum(changed & roi)),
            'changed_outside_roi': outside,
            'scope_status': 'fail' if outside else 'pass_snapshot_scope_only'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('texture', type=Path)
    p.add_argument('--mask', required=True, type=Path, help='Binary effective-face mask, excludes padding')
    p.add_argument('--before', type=Path)
    p.add_argument('--roi', type=Path, help='Allowed edit pixels; required with --before')
    p.add_argument('--dark', type=float, default=0.25)
    p.add_argument('--highlight', type=float, default=0.85)
    p.add_argument('--report', type=Path, help='New JSON path, never overwrite')
    args = p.parse_args()
    try:
        if bool(args.before) != bool(args.roi):
            raise ValueError('--before and --roi must be supplied together')
        if not 0 <= args.dark < args.highlight <= 1:
            raise ValueError('Require 0 <= dark < highlight <= 1')
        after = rgba(args.texture)
        mask = binary_mask(args.mask, after.shape[:2])
        result = {'measurement': 'unweighted_atlas_occupancy',
                  'thresholds': {'dark_oklab_L': args.dark, 'highlight_oklab_L': args.highlight},
                  'limitations': ['not_surface_area', 'no_uv_density_check', 'no_visual_approval',
                                  'semi_transparent_RGB_uncomposited', 'mask_and_UV_correspondence_supplied_by_caller'],
                  'candidate': describe(after, mask, args.dark, args.highlight)}
        if args.before:
            before = rgba(args.before)
            roi = binary_mask(args.roi, after.shape[:2])
            result['comparison'] = compare(before, after, roi)
            result['baseline'] = describe(before, mask, args.dark, args.highlight)
        text = json.dumps(result, ensure_ascii=False, indent=2)
        if args.report:
            with args.report.open('x', encoding='utf-8') as stream:
                stream.write(text + '\n')
        print(text)
        return 2 if result.get('comparison', {}).get('scope_status') == 'fail' else 0
    except (ValueError, OSError) as exc:
        p.exit(2, f'Audit failed: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
