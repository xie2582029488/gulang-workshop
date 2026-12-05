"""Exact bracket overlays for the 13 frozen roof specimens, in two finishes.

Pure data API: no editor, game, fitting, scaling, or filesystem mutation.
``host_cells`` means the COMPLETE pre-bracket specimen, including its roof,
in the requested world transform. Extract that specimen before calling this
API; additional non-air blocks, missing blocks, and changed states are rejected.
Input role metadata is not trusted: output roles come from the frozen evidence.
"""
from pathlib import Path
from functools import lru_cache
import argparse
import copy
import gzip
import hashlib
import json
import re

import tangsong_roof_library as roof_library

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets" / "roof-brackets"
SCHEMA = "roof-bracket-overlay/1"
FINISHES = ("glazed", "unglazed")
FORMS = ("single-w", "single-x", "double-w", "double-x", "juan-x", "xuan",
         "juan-xuan", "ying", "juan-ying", "pyramid", "helmet", "lu", "compound")
# Filled by the reproducible evidence packager; each compressed file is frozen.
ASSET_SHA256 = {'single-w': '05c9b3bfcb1ff4ec9aef42fcf03336a06655ff9eff55ea6f870cb9ad05874f35', 'single-x': 'fca624becaee2e28fbefca1260e4723f9deec44554a8baaa918ee6254a270e7c', 'double-w': '9f57707be1a42e6ffaa0fa75d6b65379259b6e1b26f246989bb22adcbbeaa4b7', 'double-x': '130a86935e8a14e20f0af509b9f99a46f5440313cb35cedde79018cfd5c6eac2', 'juan-x': 'ed34d30f6e38f1f801e6da97fb5f4901a8dde2aff3feedf2f62599ae7a93869b', 'xuan': '34e5860d3bb831f6f17fe753f5f7bc312be75d480bacc7ceddac8d016e53ffc7', 'juan-xuan': 'a14118335a53bf3943b3faa0079cc3940d0196bd4ffb2439f118b6f0553615f3', 'ying': '90eea5196b49cb9d8c842e14063919bcc233840ec3f9a9ff19ed2a212d1fe7f8', 'juan-ying': '7e20e3c85df5052ed61a9482ee4337323ccdf888c049ba64156dda9e22b8a9fa', 'pyramid': '04463b5546d7c78d6893a965b7ddab3c4daa8cfea58f25562be26214ec8646f4', 'helmet': '8b49bf3bd7a3d5488d253a1fe37aca84ae0ea2458c7826eb4aa1094e0b27b36f', 'lu': '1699a2f2a362b5107edb8425e05363242f428862eb9e3f6985130c97cda7d9eb', 'compound': '2d3a767844c0b9eb3d486d31a7e9718f4f5436af9ab3246f1d47958f0491ce9b'}  # ASSET_DIGESTS
LIMITS = [
    "Exact recorded host only; no arbitrary dimensions, new axes, or fitting.",
    "One-jump compressed MC exterior brackets; existing primary frame retained.",
    "Not complete historical pouzuo, inner ang, ceilings, or structural engineering.",
    "Old cover states retained; only explicitly listed wooden top slabs become double.",
    "Transform checks do not establish client neighbor updates or transformed aesthetics.",
    "This overlay API neither writes an editor nor establishes whole-building mastery.",
]
_STATE = re.compile(r"[a-z0-9_.-]+:[a-z0-9_./-]+(?:\[([a-z0-9_]+=[a-z0-9_]+(?:,[a-z0-9_]+=[a-z0-9_]+)*)\])?\Z")


def canonical_state(value):
    """Require an explicit namespaced BlockState; never infer missing properties."""
    if not isinstance(value, str):
        raise ValueError("Explicit namespaced BlockState required: " + repr(value))
    return _canonical_text(value)


@lru_cache(maxsize=4096)
def _canonical_text(value):
    if not _STATE.fullmatch(value):
        raise ValueError("Explicit namespaced BlockState required: " + repr(value))
    if "[" in value:
        pairs = value.partition("[")[2][:-1].split(",")
        names = [p.partition("=")[0] for p in pairs]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate BlockState property")
    return roof_library.transform_state(value)


def _coordinates(xyz):
    if not isinstance(xyz, (list, tuple)) or len(xyz) != 3 or any(type(v) is not int for v in xyz):
        raise ValueError("Integer XYZ coordinates required")
    return tuple(xyz)


def _transform(origin, turns, mirror_x):
    origin = _coordinates(origin)
    if type(turns) is not int or type(mirror_x) is not bool:
        raise ValueError("Integer turns and boolean mirror_x required")
    return origin, turns % 4, mirror_x


def _records(cells, allow_air=False):
    result = {}
    for c in cells:
        if not isinstance(c, dict) or "xyz" not in c or "state" not in c:
            raise ValueError("Each cell needs xyz and explicit state")
        p = _coordinates(c["xyz"])
        if p in result:
            raise ValueError("Duplicate cell coordinate: " + str(p))
        state = canonical_state(c["state"])
        result[p] = dict(c, xyz=list(p), state=state)
    if allow_air:
        result = {p: c for p, c in result.items()
                  if c["state"] not in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air")}
    elif any(c["state"] in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air") for c in result.values()):
        raise ValueError("Frozen specimen must contain only non-air cells")
    return result


def _hash(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf8")).hexdigest()


def fingerprint(cells):
    """SHA-256 of canonical XYZ + complete states; metadata/order do not affect it."""
    values = {}
    for c in cells:
        if not isinstance(c, dict) or "xyz" not in c or "state" not in c:
            raise ValueError("Each cell needs xyz and explicit state")
        p = _coordinates(c["xyz"])
        if p in values:
            raise ValueError("Duplicate cell coordinate: " + str(p))
        values[p] = canonical_state(c["state"])
    return _hash([[*p, values[p]] for p in sorted(values)
                  if values[p] not in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air")])


def records_fingerprint(cells):
    """Also includes semantic cell metadata, for evidence equality checks."""
    values = _records(cells)
    return _hash([values[p] for p in sorted(values)])


def load_overlay(form):
    if form not in FORMS or form not in ASSET_SHA256:
        raise ValueError("Unknown or unpackaged roof form; no fallback is available")
    raw = (ASSETS / (form + ".json.gz")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ASSET_SHA256[form]:
        raise ValueError("Frozen bracket overlay checksum mismatch: " + form)
    data = json.loads(gzip.decompress(raw).decode("utf8"))
    if data.get("schema") != SCHEMA or data.get("form") != form or not data.get("shared_between_finishes"):
        raise ValueError("Invalid bracket overlay identity")
    return data


def _source(form, finish):
    if finish not in FINISHES:
        raise ValueError("finish must be glazed or unglazed")
    overlay = load_overlay(form)
    _, doc = roof_library.example(form, finish)
    cells = [{k: v for k, v in c.items() if k != "layer"} for c in doc["cells"]]
    expected = overlay["finishes"][finish]
    if fingerprint(cells) != expected["host_sha256"] or records_fingerprint(cells) != expected["host_records_sha256"]:
        raise ValueError("Roof-library base no longer matches the frozen bracket host")
    return overlay, _records(cells)


def _result(overlay, base, finish):
    out = copy.deepcopy(base)
    for c in overlay["additions"]:
        p = tuple(c["xyz"])
        if p in out:
            raise ValueError("Overlay add collides with the exact base")
        out[p] = copy.deepcopy(c)
    for replacement in overlay["replacements"]:
        before, after = replacement["before"], replacement["after"]
        p = tuple(before["xyz"])
        if out.get(p) != before or tuple(after["xyz"]) != p:
            raise ValueError("Overlay replacement precondition failed")
        if (before["state"].partition("[")[0] != "minecraft:spruce_slab" or "type=top" not in before["state"]
                or after["state"] != before["state"].replace("type=top", "type=double")
                or not any(r in before.get("role", "") for r in ("rafter", "sheathing", "deck", "angle-beam"))
                or replacement["reason"] != "wooden-bearing-lower-half-closure"):
            raise ValueError("Only recorded same-material wooden top-to-double closures are permitted")
        out[p] = copy.deepcopy(after)
    cells = [out[p] for p in sorted(out)]
    expected = overlay["finishes"][finish]
    if fingerprint(cells) != expected["result_sha256"] or records_fingerprint(cells) != expected["result_records_sha256"]:
        raise ValueError("Overlay does not reproduce the recorded final specimen")
    return cells


def _world(cells, origin, turns, mirror_x):
    return roof_library.transform_cells(cells, origin, turns, mirror_x)


def _checked(form, finish, host_cells, origin, turns, mirror_x):
    origin, turns, mirror_x = _transform(origin, turns, mirror_x)
    overlay, base = _source(form, finish)
    expected = _records(_world(list(base.values()), origin, turns, mirror_x))
    actual = _records(host_cells, allow_air=True)
    mismatch = [p for p in expected if p not in actual or actual[p]["state"] != expected[p]["state"]]
    extra = sorted(actual.keys() - expected.keys())
    if mismatch or extra or len(actual) != len(expected):
        raise ValueError({"host_mismatch": [list(p) for p in mismatch[:8]],
                          "unexpected_nonair": [list(p) for p in extra[:8]],
                          "expected_cells": len(expected), "actual_cells": len(actual),
                          "action": "Supply the exact complete old specimen, including its roof; never force-fit."})
    return overlay, base, (origin, turns, mirror_x)


def example_cells(form, finish="unglazed", origin=(0, 0, 0), turns=0, mirror_x=False):
    """Return the complete frozen roof + bracket specimen, without writing it."""
    transform = _transform(origin, turns, mirror_x)
    overlay, base = _source(form, finish)
    return _world(_result(overlay, base, finish), *transform)


def apply_brackets(form, finish, host_cells, origin=(0, 0, 0), turns=0, mirror_x=False):
    """Validate an actual complete host and return its complete bracketed result.

    The supplied host already uses origin/turns/mirror_x. This function is pure,
    leaves its argument unchanged, and rejects extra non-air context. Returned
    semantic metadata is taken from the evidence, not from the input readback.
    """
    overlay, base, transform = _checked(form, finish, host_cells, origin, turns, mirror_x)
    return _world(_result(overlay, base, finish), *transform)


def bracket_delta(form, finish, host_cells, origin=(0, 0, 0), turns=0, mirror_x=False):
    """Return checked add/replace operations in host coordinates, never a blind overlay.

    An editor adapter must enforce every before_state immediately before apply
    and re-read the result. No editor or game operation is performed here.
    """
    overlay, base, transform = _checked(form, finish, host_cells, origin, turns, mirror_x)
    ops = []
    for c in _world(overlay["additions"], *transform):
        ops.append({"op": "add", "xyz": c["xyz"], "before_state": "minecraft:air", "cell": c})
    for r in overlay["replacements"]:
        before, after = _world([r["before"], r["after"]], *transform)
        ops.append({"op": "replace", "xyz": after["xyz"], "before_state": before["state"],
                    "before_role": before.get("role"), "cell": after, "reason": r["reason"]})
    final = _world(_result(overlay, base, finish), *transform)
    return {"schema": "roof-bracket-delta/1", "form": form, "finish": finish,
            "transform": {"origin": list(transform[0]), "turns": transform[1], "mirror_x": transform[2]},
            "host_sha256": fingerprint(_world(list(base.values()), *transform)),
            "result_sha256": fingerprint(final), "operations": ops,
            "counts": {"additions": len(overlay["additions"]), "replacements": len(overlay["replacements"])},
            "evidence": {"form": form, "finish": finish, "overlay_sha256": ASSET_SHA256[form]},
            "limits": list(LIMITS), "editor_written": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("example", "delta", "apply"))
    parser.add_argument("form", choices=FORMS)
    parser.add_argument("--finish", choices=FINISHES, default="unglazed")
    parser.add_argument("--host", help="JSON cell list or document with cells; required for delta/apply")
    parser.add_argument("--origin", nargs=3, type=int, default=(0, 0, 0))
    parser.add_argument("--turns", type=int, default=0)
    parser.add_argument("--mirror-x", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    dest = Path(args.out)
    if dest.exists():
        raise ValueError("Output exists; choose a new path")
    transform = dict(origin=args.origin, turns=args.turns, mirror_x=args.mirror_x)
    if args.action == "example":
        result = {"schema": "roof-bracket-example/1", "form": args.form, "finish": args.finish,
                  "cells": example_cells(args.form, args.finish, **transform), "limits": LIMITS}
    else:
        if not args.host:
            parser.error("--host is required for delta/apply")
        doc = json.loads(Path(args.host).read_text("utf-8-sig"))
        host = doc["cells"] if isinstance(doc, dict) else doc
        if args.action == "delta":
            result = bracket_delta(args.form, args.finish, host, **transform)
        else:
            result = {"schema": "roof-bracket-example/1", "form": args.form, "finish": args.finish,
                      "cells": apply_brackets(args.form, args.finish, host, **transform), "limits": LIMITS}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), "utf8")
    print(json.dumps({"out": str(dest), "editor_written": False}))


if __name__ == "__main__":
    main()
