"""Check small, explicit Java 1.20.1 joints against static model geometry.

Read a JSON file or '-' for stdin. 'blocks' entries contain integer 'xyz' and
complete 'state'. 'contacts' contains pairs of face-adjacent coordinates.
All doors are checked vertically. Optional 'double_doors' lists pairs of
lower-leaf coordinates whose hinge axes should fall at the outside jambs.
Exit 0 = passed, 1 = failed, 2 = invalid input, 3 = unknown.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from block_geometry import inspect_geometry


def _xyz(value):
    if not isinstance(value, list) or len(value) != 3 or any(type(v) != int for v in value):
        raise ValueError("Expected xyz as three integer block coordinates")
    return tuple(value)


def _pairs(document, name):
    entries = document.get(name, [])
    if not isinstance(entries, list):
        raise ValueError(f"{name} must be a list of coordinate pairs")
    for pair in entries:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"Expected two coordinates in each {name} pair")
        yield tuple(_xyz(position) for position in pair)


def _boxes(report):
    """Equivalent weighted alternatives share one geometry; retain other uncertainty."""
    boxes = set()
    for group in report["groups"]:
        candidates = []
        for alt in group["alternatives"]:
            if alt["flags"] or any(e["geometry"] != "axis_aligned_box" for e in alt["elements"]):
                return None, "non_box_or_unresolved_static_model"
            candidate = frozenset(tuple(map(tuple, e["bounds"])) for e in alt["elements"])
            if any(min(low) < 0 or max(high) > 16 for low, high in candidate):
                return None, "elements_extend_outside_cell"
            candidates.append(candidate)
        if not candidates or any(candidate != candidates[0] for candidate in candidates[1:]):
            return None, "weighted_alternatives_have_different_bounds"
        boxes.update(candidates[0])
    if "no_matching_static_model" in report["flags"]:
        return None, "no_matching_static_model"
    return boxes, None


def _union_area(rectangles):
    boundaries = sorted({edge for x0, _, x1, _ in rectangles for edge in (x0, x1)})
    area = 0.0
    for x0, x1 in zip(boundaries, boundaries[1:]):
        intervals = sorted((bottom, top) for left, bottom, right, top in rectangles
                           if left <= x0 and x1 <= right)
        end = float("-inf")
        for bottom, top in intervals:
            area += (x1 - x0) * max(0, top - max(bottom, end))
            end = max(end, top)
    return area


def _contact(a, b, cells):
    if a not in cells or b not in cells:
        raise ValueError(f"Missing explicit block for contact {a}, {b}")
    if sum(abs(u-v) for u, v in zip(a, b)) != 1:
        raise ValueError(f"Contact requires face-adjacent cells: {a}, {b}")
    a, b = sorted((a, b))
    axis = next(i for i in range(3) if a[i] != b[i])
    t, u = [i for i in range(3) if i != axis]
    result = {"cells": [a, b], "normal_axis": "xyz"[axis], "tangent_axes": "xyz"[t]+"xyz"[u],
              "contact_area_16ths2": None, "contact_area_blocks2": None,
              "normal_gap_16ths": None, "normal_gap_blocks": None,
              "weighted_model_cells": [p for p in (a, b)
                                       if "weighted_alternatives_choose_one_per_group" in cells[p]["flags"]]}
    box_a, reason_a = _boxes(cells[a])
    box_b, reason_b = _boxes(cells[b])
    if reason_a or reason_b:
        return {**result, "status": "unknown", "geometry_limits_by_cell": [reason_a, reason_b]}
    rectangles = set()
    gaps = []
    for lo, hi in box_a:
        for near, far in box_b:
            rect = max(lo[t], near[t]), max(lo[u], near[u]), min(hi[t], far[t]), min(hi[u], far[u])
            if rect[0] >= rect[2] or rect[1] >= rect[3]:
                continue
            gap = 16 + near[axis] - hi[axis]
            gaps.append(gap)
            if gap == 0:
                rectangles.add(rect)
    area = _union_area(rectangles)
    gap = min(gaps) if gaps else None
    return {**result, "status": "passed" if area else "failed",
            "relation": "face_contact" if area else ("normal_gap" if gaps else "no_projected_area"),
            "contact_area_16ths2": area, "contact_area_blocks2": area / 256,
            "normal_gap_16ths": gap, "normal_gap_blocks": gap / 16 if gap is not None else None,
            "contact_rectangles_16ths": sorted(rectangles)}


def _block_id(report):
    return report["state"].partition("[")[0] if report else ""


def _doors(cells):
    lower_positions = set()
    for (x, y, z), report in cells.items():
        if _block_id(report).endswith("_door"):
            lower_positions.add((x, y - int(report["properties"]["half"] == "upper"), z))
    for x, y, z in sorted(lower_positions):
        a, b = (x, y, z), (x, y+1, z)
        lower, upper = cells.get(a), cells.get(b)
        issues = []
        for report, expected in ((lower, "lower"), (upper, "upper")):
            if not _block_id(report).endswith("_door") or report["properties"]["half"] != expected:
                issues.append("missing_or_wrong_" + expected + "_half")
        if not issues:
            if _block_id(lower) != _block_id(upper):
                issues.append("id_mismatch")
            for prop in ("facing", "hinge", "open", "powered"):
                if lower["properties"][prop] != upper["properties"][prop]:
                    issues.append(prop + "_mismatch")
        yield {"cells": [a, b], "status": "failed" if issues else "passed", "issues": issues}


def _double_door(a, b, cells):
    lower, other = cells.get(a), cells.get(b)
    issues = []
    if not all(_block_id(r).endswith("_door") and r["properties"]["half"] == "lower"
               for r in (lower, other)):
        issues.append("expected_two_lower_door_leaves")
    else:
        first, second = lower["properties"], other["properties"]
        if _block_id(lower) != _block_id(other):
            issues.append("id_mismatch")
        if first["facing"] != second["facing"]:
            issues.append("facing_mismatch")
        right = {"east": (0, 0, 1), "north": (1, 0, 0),
                 "west": (0, 0, -1), "south": (-1, 0, 0)}[first["facing"]]
        delta = tuple(v-u for u, v in zip(a, b))
        if delta == tuple(-v for v in right):
            first, second = second, first
        elif delta != right:
            issues.append("leaves_not_side_by_side_in_door_plane")
        if (first["hinge"], second["hinge"]) != ("left", "right"):
            issues.append("hinges_do_not_land_at_outer_jambs")
    return {"cells": [a, b], "status": "failed" if issues else "passed", "issues": issues}


def check_joint(document, *, db_path=None):
    if not isinstance(document, dict) or not isinstance(document.get("blocks"), list):
        raise ValueError("Expected a JSON object containing a blocks list")
    unexpected = set(document) - {"blocks", "contacts", "double_doors"}
    if unexpected:
        raise ValueError("Unknown manifest fields: " + ", ".join(sorted(unexpected)))
    cells, states = {}, {}
    for item in document["blocks"]:
        if not isinstance(item, dict) or not isinstance(item.get("state"), str):
            raise ValueError("Each block requires xyz and a complete state string")
        at, state = _xyz(item.get("xyz")), item["state"]
        if at in cells:
            raise ValueError(f"Duplicate block coordinate {at}")
        if state not in states:
            states[state] = inspect_geometry(state, db_path=db_path, require_complete=True)
        cells[at] = states[state]
    contacts = [_contact(a, b, cells) for a, b in _pairs(document, "contacts")]
    halves = list(_doors(cells))
    doubles = [_double_door(a, b, cells) for a, b in _pairs(document, "double_doors")]
    checks = contacts + halves + doubles
    if not checks:
        raise ValueError("Supply a contact pair, a door or an explicit double-door pair")
    statuses = {check["status"] for check in checks}
    return {
        "schema": "block-joint/1",
        "status": "failed" if "failed" in statuses else ("unknown" if "unknown" in statuses else "passed"),
        "scope": ("Contact uses transformed static element volumes before texture alpha or face culling. "
                  "The minimum normal gap compares positive projected overlap only. "
                  "Placement updates, collision, fluid surfaces and load capacity require separate evidence."),
        "blocks": [{"xyz": at, "state": report["state"]} for at, report in sorted(cells.items())],
        "contacts": contacts, "door_halves": halves, "double_doors": doubles,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="JSON file, or '-' to read stdin")
    parser.add_argument("--db", help="Alternate Java 1.20.1 palette database")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.manifest == "-" else Path(args.manifest).read_text("utf-8-sig")
        report = check_joint(json.loads(raw), db_path=args.db)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    print(json.dumps(report, indent=2))
    return {"passed": 0, "failed": 1, "unknown": 3}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
