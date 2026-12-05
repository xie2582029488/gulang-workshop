"""TL-11 bounded one-jump corner teaching experiment, NOT a whole dougong.

Two normal branches and the diagonal share a single host and a single root.
The two transverse member strings are resolved before block placement; their
overlap has one support rather than two competing blocks. This tests the
relationship of xianglie and a continuous common cross member, not the exact
incised appearance of liangong-jiaoyin, a complete inner branch, or ang work.

Local +X/+Z are outside. The local origin is ground below the corner post.
All blocks occupy local Y1..16; no local Y0 is written. Only stdlib is needed.
Run this file to print compact static checks. No files/editor are modified.
"""
from collections import Counter, deque
import json


PARAMETER_SETS = {
    "reference": {"jump": 4, "turns": 0, "origin": (0, 0, 0)},
    "wider_rotated": {"jump": 6, "turns": 1, "origin": (0, 0, 0)},
}


def _parameters(jump, turns, origin):
    if type(jump) is not int or jump not in (4, 6):
        raise ValueError("Only bounded even projection steps 4 and 6 are studied")
    if type(turns) is not int or turns not in range(4):
        raise ValueError("turns must be a quarter-turn count 0..3")
    if len(origin) != 3 or any(type(v) is not int for v in origin):
        raise ValueError("origin must have three integer coordinates")
    if origin[1] < 0:
        raise ValueError("This candidate does not write at or below world Y0")


def _point(point, turns, origin):
    x, y, z = point
    for _ in range(turns):
        x, z = -z, x
    return [x + origin[0], y + origin[1], z + origin[2]]


def _state(state, turns):
    name, separator, tail = state.partition("[")
    if not separator:
        return state
    props = dict(part.split("=", 1) for part in tail[:-1].split(","))
    directions = ["north", "east", "south", "west"]
    if "facing" in props:
        props["facing"] = directions[(directions.index(props["facing"]) + turns) % 4]
    if turns % 2 and props.get("axis") in ("x", "z"):
        props["axis"] = "z" if props["axis"] == "x" else "x"
    return name + "[" + ",".join(f"{k}={v}" for k, v in sorted(props.items())) + "]"


def _local(jump):
    cells = {}
    contacts = []
    j = jump
    radius = j // 2 + 1
    span = j + 3

    def put(x, y, z, state, *participants):
        point = (x, y, z)
        if not 1 <= y < 32:
            raise ValueError(("Outside bounded vertical canvas", point))
        state = "minecraft:" + state
        if point in cells:
            if cells[point]["state"] != state:
                raise ValueError(("Conflicting shared block is forbidden", point,
                                  cells[point], state, participants))
            cells[point]["participants"].update(participants)
        else:
            cells[point] = {"state": state, "participants": set(participants)}

    def contact(x, y, z, role):
        contacts.append({"lower": [x, y, z], "upper": [x, y + 1, z], "role": role})

    def stair(face):
        return f"spruce_stairs[facing={face},half=top,shape=straight,waterlogged=false]"

    slab = "spruce_slab[type=top,waterlogged=false]"

    # A bounded platform, three real posts, two real host beams. Both returned
    # specimens are standalone instead of using a disconnected corner ornament.
    lo, hi = -span - 2, j + radius + 1
    for x in range(lo, hi + 1):
        for z in range(lo, hi + 1):
            put(x, 1, z, "stone_bricks", "host/platform")
    for x, z, tag in [(0, 0, "corner"), (-span, 0, "x-end"), (0, -span, "z-end")]:
        put(x, 2, z, "stone_bricks", f"host/{tag}-base")
        for y in range(3, 9):
            put(x, y, z, "stripped_oak_log[axis=y]", f"host/{tag}-post")
        contact(x, 1, z, f"platform-to-{tag}-base")
        contact(x, 2, z, f"{tag}-base-to-post")
        contact(x, 8, z, f"{tag}-post-to-pubofang")
    for q in range(-span + 1, 0):
        put(q, 8, 0, "stripped_oak_log[axis=x]", "host/x-lan-e")
        put(0, 8, q, "stripped_oak_log[axis=z]", "host/z-lan-e")
    for q in range(-span, 1):
        put(q, 9, 0, "oak_planks", "host/x-pubofang")
        put(0, 9, q, "oak_planks", "host/z-pubofang")

    # One root only: full base and flared upper layer. The chosen half shapes
    # retain a continuous upper contact surface.
    put(0, 10, 0, "spruce_planks", "shared/root-dou")
    put(0, 11, 0, "spruce_planks", "shared/root-dou")
    for dx, dz, face in [(-1, 0, "east"), (1, 0, "west"),
                         (0, -1, "south"), (0, 1, "north")]:
        put(dx, 11, dz, stair(face), "shared/root-dou")
    for dx in (-1, 1):
        for dz in (-1, 1):
            put(dx, 11, dz, slab, "shared/root-dou")
    contact(0, 9, 0, "pubofang-to-unique-root")
    contact(0, 10, 0, "root-foot-to-flared-head")
    contact(0, 11, 0, "root-to-shared-huagong")

    # T0 Y12: one physical X member is X huagong and Z nidaogong, and vice
    # versa. These role aliases are attached before cells are emitted.
    for axis in ("x", "z"):
        roles = (f"normal-{axis}/hua-1",
                 "normal-z/nidao" if axis == "x" else "normal-x/nidao")
        for q in range(-2, j + 1):
            state = slab if q == j else stair("west" if axis == "x" else "north") if q == j - 1 else "spruce_planks"
            put(q if axis == "x" else 0, 12, q if axis == "z" else 0, state, *roles)

    # A mirror-symmetric digital diagonal: both bridge cells join every pair
    # of diagonal center cells. This is deliberately wider than a one-block
    # axial member, and is recorded as a voxel approximation, not false 45deg
    # log grain or a corner-only floating chain.
    for i in range(j + 1):
        put(i, 12, i, slab if i == j else "spruce_planks", "diagonal/angle-hua-1")
        if i < j:
            # Keep the axis-sharing root full. Away from it, shave only the
            # lower outside edge; the complete upper bearing face is retained.
            put(i + 1, 12, i, stair("west") if i > 0 else "spruce_planks", "diagonal/angle-hua-1")
            put(i, 12, i + 1, stair("north") if i > 0 else "spruce_planks", "diagonal/angle-hua-1")

    # T1 Y13: three actual outward centers. Separate inner branches and ang
    # are intentionally absent; the short inward roots are exposed cut ends.
    for x, z, tag in [(j, 0, "normal-x"), (0, j, "normal-z"), (j, j, "diagonal")]:
        put(x, 13, z, "oak_planks", tag + "/jump-1-dou")
        contact(x, 12, z, tag + "/hua-to-dou")
        contact(x, 13, z, tag + "/dou-to-transverse")

    # T2 Y14: solve each continuous transverse string as ONE member. The
    # projected and diagonal arms are close enough to share the middle seat.
    # We test common timber and one dou, not detailed historical incised lines.
    for axis in ("x", "z"):
        normal = "normal-z" if axis == "x" else "normal-x"
        for q in range(-radius, j + radius + 1):
            if q in (-radius, j + radius):
                state = slab
            elif q in (-radius + 1, j + radius - 1):
                face = ("east" if q < 0 else "west") if axis == "x" else ("south" if q < 0 else "north")
                state = stair(face)
            else:
                state = "spruce_planks"
            roles = [f"shared/{axis}-transverse-string"]
            if -radius <= q <= radius:
                roles.append(normal + "/transverse-gong")
            if j - radius <= q <= j + radius:
                roles.append("diagonal/cross-gong-" + axis)
            if j - radius <= q <= radius:
                roles.append("shared/common-body-not-incised-reconstruction")
            x, z = (q, j) if axis == "x" else (j, q)
            put(x, 14, z, state, *roles)

        # Each common midpoint is ONE sandou, not a separately placed dou for
        # each arm. The two outer seats and common one hold the bounded tie.
        for q, seat in [(-radius + 1, "normal-end"), (j // 2, "common-end"),
                        (j + radius - 1, "diagonal-end")]:
            x, z = (q, j) if axis == "x" else (j, q)
            put(x, 15, z, "oak_planks", f"shared/{axis}-{seat}-sandou")
            contact(x, 14, z, f"{axis}/{seat}-gong-to-sandou")
            contact(x, 15, z, f"{axis}/{seat}-sandou-to-tie")
        for q in range(-radius + 1, j + radius):
            x, z = (q, j) if axis == "x" else (j, q)
            # The two tie members share a real common corner. A legal plank
            # cell occupies that joint; two incompatible log axes are refused.
            state = "spruce_planks" if (x, z) == (j, j) else f"stripped_spruce_log[axis={axis}]"
            put(x, 16, z, state, f"shared/{axis}-luohan-tie-cut-section")

    for c in contacts:
        if tuple(c["lower"]) not in cells or tuple(c["upper"]) not in cells:
            raise ValueError(("Missing declared support", c))
    return cells, contacts


def corner_frame_cells(jump=4, turns=0, origin=(0, 0, 0)):
    """Return unique xyz/state/role/participants cells, including the host."""
    _parameters(jump, turns, origin)
    cells, _ = _local(jump)
    result = []
    for point, row in sorted(cells.items()):
        participants = sorted(row["participants"])
        result.append({"xyz": _point(point, turns, origin),
                       "state": _state(row["state"], turns),
                       "role": participants[0] if len(participants) == 1 else "joint/" + "+".join(participants),
                       "participants": participants})
    return result


def corner_contacts(jump=4, turns=0, origin=(0, 0, 0)):
    """Return selected actual vertical interfaces, not force/beauty proof."""
    _parameters(jump, turns, origin)
    _, contacts = _local(jump)
    return [{"lower": _point(c["lower"], turns, origin),
             "upper": _point(c["upper"], turns, origin), "role": c["role"]} for c in contacts]


def corner_parameters(jump=4, turns=0, origin=(0, 0, 0)):
    _parameters(jump, turns, origin)
    return {"jump_projection": jump, "diagonal_plan_end": [jump, jump],
            "diagonal_plan_length": (2.0 ** 0.5) * jump,
            "transverse_radius": jump // 2 + 1, "host_span": jump + 3,
            "turns": turns, "origin": list(origin), "actual_outward_jumps": 1,
            "logic_layers": {"hua": 12, "jump_dou": 13, "transverse": 14,
                             "sandou": 15, "ties": 16},
            "implemented_relationships": ["one shared root", "direction-dependent role aliases",
                "three outward centers", "face-connected digital diagonal", "cross transverse arms",
                "two ties meet the corner", "one seat per common transverse midpoint"],
            "limits": ["one-jump teaching node, not full historic dougong",
                "digital diagonal widened for face contact", "no true 45-degree log grain",
                "small dou simplified as cubes", "common-body incision not accurately reconstructed",
                "no full inner branch or roof", "no ang, youang, baoping or jiaoshen",
                "no non-right angles or multi-ludou", "no editor or user acceptance implied"]}


def static_check(jump=4, turns=0, origin=(0, 0, 0)):
    """Check unique cells and whole occupied-cell connectivity only.

    This is deliberately not presented as shape-accurate contact, structural
    strength, historical correctness or visual quality. The caller must check
    actual shapes and editor views separately.
    """
    rows = corner_frame_cells(jump, turns, origin)
    points = {tuple(r["xyz"]) for r in rows}
    assert len(points) == len(rows)
    seen = {next(iter(points))}
    queue = deque(seen)
    while queue:
        p = queue.popleft()
        for delta in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n = tuple(a + b for a, b in zip(p, delta))
            if n in points and n not in seen:
                seen.add(n)
                queue.append(n)
    assert seen == points, ("Occupied-cell disconnected component", len(points - seen))
    by_state = Counter(r["state"].split("[")[0] for r in rows)
    return {"params": corner_parameters(jump, turns, origin), "cells": len(rows),
            "aabb_min": [min(p[k] for p in points) for k in range(3)],
            "aabb_max": [max(p[k] for p in points) for k in range(3)],
            "occupied_cell_connected": True, "contacts": len(corner_contacts(jump, turns, origin)),
            "palette_count": len({r["state"] for r in rows}), "block_type_counts": dict(by_state)}


if __name__ == "__main__":
    print(json.dumps({name: static_check(**args) for name, args in PARAMETER_SETS.items()},
                     ensure_ascii=False, indent=2))

def verified_corner_connections(jump=4,turns=0,origin=(0,0,0)):
 """One-jump right-angle node only; caller owns posts and two host beams."""
 if type(jump)!=int or type(turns)!=int or (jump,turns) not in {(4,0),(6,1)}:
  raise ValueError('Corner step/direction not editor-practiced')
 if len(origin)!=3 or any(type(v)!=int for v in origin) or not 0<=origin[1]<=208:
  raise ValueError('Integer origin and supported creation height required')
 return [r for r in corner_frame_cells(jump,turns,origin) if not any(x.startswith('host/') for x in r['participants'])]
