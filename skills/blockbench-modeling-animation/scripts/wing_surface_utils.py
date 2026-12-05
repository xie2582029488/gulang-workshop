"""Pure geometry helpers: orient source sampling and constrain rectangular grids.

No model I/O, MCP calls, alpha dilation or implied anatomical axis. Requires numpy.
"""
import numpy as np


def orient_sampling_normal(normal, preferred, min_alignment=0.05):
    n = np.asarray(normal, dtype=float)
    p = np.asarray(preferred, dtype=float)
    if n.shape != (3,) or p.shape != (3,) or not np.isfinite([n, p]).all():
        raise ValueError('Expected two finite 3D vectors')
    if np.linalg.norm(n) < 1e-12 or np.linalg.norm(p) < 1e-12:
        raise ValueError('Zero direction')
    if not 0 < min_alignment <= 1:
        raise ValueError('min_alignment must be in (0, 1]')
    n = n / np.linalg.norm(n)
    p = p / np.linalg.norm(p)
    dot = float(n @ p)
    if abs(dot) < min_alignment:
        raise ValueError('Ambiguous anatomical side; choose a better local reference')
    return n if dot > 0 else -n


def fit_shared_grid(xy, heights, cells, max_displacement):
    """Choose coplanar cells without moving any shared height past the budget.

    xy: N x 2 coordinates of a rectangular parameter grid.
    cells: four unique node indices per rectangle (any order), proposed by caller.
    Output heights are shared by merged cells AND all adjacent unmerged triangles.
    This does not create Cube planes or validate the silhouette.
    """
    xy = np.asarray(xy, dtype=float)
    z0 = np.asarray(heights, dtype=float)
    if xy.ndim != 2 or xy.shape[1] != 2 or z0.shape != (len(xy),):
        raise ValueError('Expected N x 2 coordinates and N heights')
    if not np.isfinite(xy).all() or not np.isfinite(z0).all():
        raise ValueError('Nonfinite geometry')
    if not np.isfinite(max_displacement) or max_displacement < 0:
        raise ValueError('Invalid displacement budget')
    proposed = []
    for ci, cell in enumerate(cells):
        ids = list(cell)
        if len(ids) != 4 or len(set(ids)) != 4 or any(not isinstance(i, (int, np.integer)) or i < 0 or i >= len(xy) for i in ids):
            raise ValueError('Expected four distinct valid node indices')
        ids.sort(key=lambda i: (xy[i, 0], xy[i, 1]))
        p = xy[ids]
        rectangle = (np.allclose(p[[0, 1], 0], p[0, 0]) and
                     np.allclose(p[[2, 3], 0], p[2, 0]) and
                     np.allclose(p[[0, 2], 1], p[0, 1]) and
                     np.allclose(p[[1, 3], 1], p[1, 1]) and
                     p[2, 0] > p[0, 0] and p[1, 1] > p[0, 1])
        if not rectangle:
            raise ValueError('Constraint applies only to a rectangular parameter grid')
        row = np.zeros(len(xy)); row[ids] = [1, -1, -1, 1]
        proposed.append((ci, ids, row))
    selected = proposed.copy()
    while selected:
        A = np.stack([r[2] for r in selected])
        z = z0 - A.T @ np.linalg.lstsq(A @ A.T, A @ z0, rcond=None)[0]
        delta = abs(z - z0)
        if float(delta.max()) <= max_displacement + 1e-10:
            break
        worst = int(np.argmax(delta))
        affected = [(abs(r[2] @ z0), i) for i, r in enumerate(selected) if worst in r[1]]
        selected.pop(max(affected)[1])
    else:
        z = z0.copy()
    keep = [r[0] for r in selected]
    return {'heights': z.tolist(), 'merged_cells': keep,
            'rejected_cells': [i for i in range(len(proposed)) if i not in keep],
            'max_displacement': float(np.max(abs(z - z0))) if len(z) else 0.0,
            'max_planarity_residual': max((abs(float(r[2] @ z)) for r in selected), default=0.0)}
