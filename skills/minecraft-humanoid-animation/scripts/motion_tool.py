"""Original, standard-library-only rigid humanoid motion recipes.

Public API: inspect_model, generate_recipe, validate_recipe, mirror_recipe,
scale_recipe, compile_recipe. All functions leave their inputs untouched.
compile_recipe returns an operations list for bbmodel_edit; CLI wraps that
list in {"operations": [...]}. Coordinates always use Blockbench 5 local
conventions, including when the input model is a legacy 4.x project.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from pathlib import Path

SCHEMA = "mc-humanoid-motion/1"
BASIS = "blockbench-5-local"
UNITS = {"time": "seconds", "rotation": "degrees", "position": "model_units"}
REQUIRED_ROLES = ("body", "head", "arm_right", "arm_left", "leg_right", "leg_left")
ROLES = REQUIRED_ROLES + ("root",)
PRESETS = ("idle", "walk", "run", "attack", "cast", "hurt", "jump")
CHANNELS = ("rotation", "position", "scale")
INTERPOLATIONS = ("linear", "step", "catmullrom")
DEFAULT_DURATION = {"idle": 3.0, "walk": 1.0, "run": 0.65, "attack": 0.8,
                    "cast": 1.6, "hurt": 0.55, "jump": 1.0}
ALIASES = {
    "body": ("Body", "body", "torso", "chest", "身体"),
    "head": ("Head", "head", "头"),
    "arm_right": ("RightArm", "right_arm", "arm_right", "Right Arm", "rightArm", "右臂"),
    "arm_left": ("LeftArm", "left_arm", "arm_left", "Left Arm", "leftArm", "左臂"),
    "leg_right": ("RightLeg", "right_leg", "leg_right", "Right Leg", "rightLeg", "右腿"),
    "leg_left": ("LeftLeg", "left_leg", "leg_left", "Left Leg", "leftLeg", "左腿"),
    "root": ("root", "Root"),
}


class MotionError(ValueError):
    """An unsafe, ambiguous or invalid motion request."""


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MotionError(f"{label} must be a finite number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise MotionError(f"{label} must be a finite number")
    return value


def _style(duration, intensity):
    _number(duration, "duration")
    _number(intensity, "intensity")
    if not 0.1 <= duration <= 30:
        raise MotionError("duration must be between 0.1 and 30 seconds")
    if not 0.1 <= intensity <= 2:
        raise MotionError("intensity must be between 0.1 and 2")


def _keys(obj, required, optional, label):
    if not isinstance(obj, dict):
        raise MotionError(f"{label} must be an object")
    missing = set(required) - obj.keys()
    unknown = obj.keys() - set(required) - set(optional)
    if missing or unknown:
        raise MotionError(f"{label}: missing fields {sorted(missing)}, unknown fields {sorted(unknown)}")


def validate_recipe(recipe):
    """Validate v1 strictly, returning the original recipe without mutation.

    Validation permits any positive duration; generation and rescaling impose
    the additional 0.1..30 second style range. Loop endpoint rotations may
    differ by integer multiples of 360 degrees.
    """
    _keys(recipe, ("schema", "basis", "units", "name", "duration", "loop", "tracks", "events"), (), "recipe")
    if recipe["schema"] != SCHEMA:
        raise MotionError(f"unsupported schema: {recipe['schema']!r}")
    if recipe["basis"] != BASIS:
        raise MotionError(f"unsupported basis: {recipe['basis']!r}")
    if recipe["units"] != UNITS:
        raise MotionError("units must be seconds/degrees/model_units")
    if not isinstance(recipe["name"], str) or not recipe["name"].strip():
        raise MotionError("name must be a non-empty string")
    duration = _number(recipe["duration"], "duration")
    if duration <= 0:
        raise MotionError("duration must be positive")
    if recipe["loop"] not in ("once", "loop", "hold"):
        raise MotionError("loop must be once, loop or hold")
    if not isinstance(recipe["tracks"], list) or not recipe["tracks"]:
        raise MotionError("tracks must be a non-empty array")
    seen = set()
    for index, track in enumerate(recipe["tracks"]):
        label = f"tracks[{index}]"
        _keys(track, ("bone", "channel", "keyframes"), (), label)
        if not isinstance(track["bone"], str) or track["bone"] not in ROLES:
            raise MotionError(f"{label}: unknown semantic bone {track['bone']!r}")
        if track["channel"] not in CHANNELS:
            raise MotionError(f"{label}: unknown channel {track['channel']!r}")
        pair = (track["bone"], track["channel"])
        if pair in seen:
            raise MotionError(f"duplicate bone/channel track: {pair}")
        seen.add(pair)
        frames = track["keyframes"]
        if not isinstance(frames, list) or not frames:
            raise MotionError(f"{label}: keyframes must be a non-empty array")
        times = set()
        for j, frame in enumerate(frames):
            klabel = f"{label}.keyframes[{j}]"
            _keys(frame, ("time", "value", "interpolation"), (), klabel)
            time = _number(frame["time"], f"{klabel}.time")
            if not 0 <= time <= duration:
                raise MotionError(f"{klabel}: time outside duration")
            if time in times:
                raise MotionError(f"{label}: duplicate keyframe time {time}")
            times.add(time)
            if not isinstance(frame["value"], list) or len(frame["value"]) != 3:
                raise MotionError(f"{klabel}: value must be [x,y,z]")
            for axis in frame["value"]:
                _number(axis, f"{klabel}.value")
                if track["channel"] == "scale" and axis <= 0:
                    raise MotionError(f"{klabel}: scale components must be positive")
            if frame["interpolation"] not in INTERPOLATIONS:
                raise MotionError(f"{klabel}: unsupported interpolation")
        ordered = sorted(frames, key=lambda f: f["time"])
        if recipe["loop"] == "loop":
            if ordered[0]["time"] != 0 or ordered[-1]["time"] != duration:
                raise MotionError(f"{label}: loop must have keys at 0 and duration")
            for a, b in zip(ordered[0]["value"], ordered[-1]["value"]):
                # Reduce before subtracting to avoid overflow for finite
                # but extremely large angular values.
                if track["channel"] == "rotation":
                    delta = math.remainder(math.remainder(b, 360) - math.remainder(a, 360), 360)
                else:
                    delta = b - a
                if not math.isclose(delta, 0, abs_tol=1e-6):
                    raise MotionError(f"{label}: loop endpoints are not continuous")
    if not isinstance(recipe["events"], list):
        raise MotionError("events must be an array")
    ids = set()
    for index, event in enumerate(recipe["events"]):
        label = f"events[{index}]"
        _keys(event, ("id", "time", "kind"), (), label)
        if not isinstance(event["id"], str) or not event["id"].strip() or event["id"] in ids:
            raise MotionError(f"{label}: event id must be non-empty and unique")
        ids.add(event["id"])
        if event["kind"] != "visual_marker":
            raise MotionError(f"{label}: only visual_marker events are supported")
        if not 0 <= _number(event["time"], f"{label}.time") <= duration:
            raise MotionError(f"{label}: event time outside duration")
    return recipe


def mirror_recipe(recipe):
    """Mirror right-handed motion to the left (an involution)."""
    validate_recipe(recipe)
    result = copy.deepcopy(recipe)
    swap = {"arm_right": "arm_left", "arm_left": "arm_right",
            "leg_right": "leg_left", "leg_left": "leg_right"}
    for track in result["tracks"]:
        track["bone"] = swap.get(track["bone"], track["bone"])
        for frame in track["keyframes"]:
            x, y, z = frame["value"]
            if track["channel"] == "rotation":
                frame["value"] = [x, -y, -z]
            elif track["channel"] == "position":
                frame["value"] = [-x, y, z]
    validate_recipe(result)
    return result


def scale_recipe(recipe, duration):
    """Return a new recipe with key and event times proportionally scaled."""
    validate_recipe(recipe)
    _style(duration, 1.0)
    result = copy.deepcopy(recipe)
    old_duration = recipe["duration"]
    factor = duration / old_duration
    result["duration"] = duration
    for track in result["tracks"]:
        for frame in track["keyframes"]:
            frame["time"] = duration if frame["time"] == old_duration else frame["time"] * factor
    for event in result["events"]:
        event["time"] = duration if event["time"] == old_duration else event["time"] * factor
    validate_recipe(result)
    return result


def generate_recipe(preset, duration=None, intensity=1.0, hand="right"):
    """Generate one of seven original motions, with no source animation data.

    Rotations are local BB5 Euler offsets. Jump alone requires a shared true
    root for whole-rig translation; it must never translate just the body.
    Events are editorial visual markers, not particle/effect instructions.
    """
    if preset not in PRESETS:
        raise MotionError(f"unsupported preset: {preset!r}")
    if hand not in ("right", "left"):
        raise MotionError("hand must be right or left")
    duration = DEFAULT_DURATION[preset] if duration is None else duration
    _style(duration, intensity)
    result = {"schema": SCHEMA, "basis": BASIS, "units": dict(UNITS),
              "name": f"animation.humanoid.{preset}", "duration": duration,
              "loop": "loop" if preset in ("idle", "walk", "run") else "once",
              "tracks": [], "events": []}

    def track(bone, samples, channel="rotation", interpolation="linear"):
        result["tracks"].append({"bone": bone, "channel": channel,
            "keyframes": [{"time": duration if t == 1 else t * duration,
                           "value": [v * intensity for v in value],
                           "interpolation": interpolation} for t, value in samples]})

    def marker(identifier, t):
        result["events"].append({"id": identifier, "time": t * duration, "kind": "visual_marker"})

    if preset == "idle":
        # A quiet weight/breath cycle using rotations, not partial-rig lift.
        for bone, peak in (("body", [1.5, 0, 0.8]), ("head", [-1.5, 1, -0.8]),
                           ("arm_right", [1, 0, 1.5]), ("arm_left", [1, 0, -1.5]),
                           ("leg_right", [-0.5, 0, 0]), ("leg_left", [-0.5, 0, 0])):
            track(bone, [(0, [0, 0, 0]), (0.5, peak), (1, [0, 0, 0])], interpolation="catmullrom")
    elif preset in ("walk", "run"):
        angle = 28 if preset == "walk" else 48
        for bone, sign in (("arm_right", -1), ("arm_left", 1), ("leg_right", 1), ("leg_left", -1)):
            track(bone, [(0, [sign * angle, 0, 0]), (0.25, [0, 0, 0]),
                         (0.5, [-sign * angle, 0, 0]), (0.75, [0, 0, 0]),
                         (1, [sign * angle, 0, 0])], interpolation="catmullrom")
        lean = 4 if preset == "walk" else 11
        track("body", [(0, [lean, 0, 2]), (0.5, [lean, 0, -2]), (1, [lean, 0, 2])])
        track("head", [(0, [-lean * 0.5, 0, -1]), (0.5, [-lean * 0.5, 0, 1]), (1, [-lean * 0.5, 0, -1])])
        marker("right_contact", 0)
        marker("left_contact", 0.5)
    elif preset == "attack":
        # Wind-up, strike, overshoot, recover. No weapon assumptions.
        times = (0, 0.28, 0.48, 0.64, 1)
        for bone, values in (
            ("arm_right", ([0, 0, 0], [-70, -15, 25], [35, 20, -15], [20, 8, -5], [0, 0, 0])),
            ("arm_left", ([0, 0, 0], [-15, 0, -12], [-25, 0, -8], [-10, 0, -5], [0, 0, 0])),
            ("body", ([0, 0, 0], [-4, -16, 0], [9, 22, 0], [4, 9, 0], [0, 0, 0])),
            ("head", ([0, 0, 0], [0, 8, 0], [-5, -10, 0], [-2, -4, 0], [0, 0, 0])),
            ("leg_right", ([0, 0, 0], [-5, 0, 0], [9, 0, 0], [3, 0, 0], [0, 0, 0])),
            ("leg_left", ([0, 0, 0], [5, 0, 0], [-9, 0, 0], [-3, 0, 0], [0, 0, 0]))):
            track(bone, list(zip(times, values)))
        marker("strike", 0.48)
    elif preset == "cast":
        times = (0, 0.3, 0.55, 0.7, 1)
        for bone, values in (
            ("arm_right", ([0, 0, 0], [-55, -15, 20], [-95, 0, 8], [-85, 0, 5], [0, 0, 0])),
            ("arm_left", ([0, 0, 0], [-35, 15, -20], [-60, 0, -8], [-50, 0, -5], [0, 0, 0])),
            ("body", ([0, 0, 0], [-5, -5, 0], [4, 8, 0], [2, 4, 0], [0, 0, 0])),
            ("head", ([0, 0, 0], [-6, 0, 0], [-3, -4, 0], [0, -2, 0], [0, 0, 0]))):
            track(bone, list(zip(times, values)))
        marker("release", 0.55)
    elif preset == "hurt":
        times = (0, 0.12, 0.32, 0.6, 1)
        for bone, values in (
            ("body", ([0, 0, 0], [-3, 0, 2], [-18, -8, 5], [-7, -3, 2], [0, 0, 0])),
            ("head", ([0, 0, 0], [2, 0, 0], [-12, 6, -3], [-4, 2, -1], [0, 0, 0])),
            ("arm_right", ([0, 0, 0], [-5, 0, 3], [-30, 0, 18], [-10, 0, 8], [0, 0, 0])),
            ("arm_left", ([0, 0, 0], [-5, 0, -3], [-30, 0, -18], [-10, 0, -8], [0, 0, 0]))):
            track(bone, list(zip(times, values)))
        marker("impact", 0.12)
    else:  # jump
        times = (0, 0.2, 0.4, 0.55, 0.78, 0.88, 1)
        track("root", list(zip(times, ([0, 0, 0], [0, 0, 0], [0, 3.5, 0], [0, 5, 0],
                                      [0, 0, 0], [0, 0, 0], [0, 0, 0]))), channel="position")
        for bone, values in (
            ("body", ([0, 0, 0], [14, 0, 0], [-5, 0, 0], [-3, 0, 0], [12, 0, 0], [5, 0, 0], [0, 0, 0])),
            ("head", ([0, 0, 0], [-10, 0, 0], [3, 0, 0], [2, 0, 0], [-8, 0, 0], [-3, 0, 0], [0, 0, 0])),
            ("arm_right", ([0, 0, 0], [20, 0, 5], [-65, 0, 10], [-45, 0, 8], [15, 0, 5], [5, 0, 2], [0, 0, 0])),
            ("arm_left", ([0, 0, 0], [20, 0, -5], [-65, 0, -10], [-45, 0, -8], [15, 0, -5], [5, 0, -2], [0, 0, 0])),
            ("leg_right", ([0, 0, 0], [-10, 0, 0], [12, 0, 0], [8, 0, 0], [-10, 0, 0], [-4, 0, 0], [0, 0, 0])),
            ("leg_left", ([0, 0, 0], [-10, 0, 0], [12, 0, 0], [8, 0, 0], [-10, 0, 0], [-4, 0, 0], [0, 0, 0]))):
            track(bone, list(zip(times, values)))
        marker("takeoff", 0.2)
        marker("landing", 0.78)
    validate_recipe(result)
    return mirror_recipe(result) if hand == "left" else result


def _extract_bones(model):
    if not isinstance(model, dict):
        raise MotionError("model must be an object")
    bones, errors, warnings = {}, [], []
    listed, parents_seen = set(), {}
    groups = model.get("groups", [])
    if not isinstance(groups, list):
        errors.append("model.groups must be an array")
        groups = []

    def add(group):
        if not isinstance(group, dict) or group.get("type") in ("cube", "mesh", "locator") or "from" in group or "to" in group:
            errors.append("group entry is not a bone group")
            return None
        uuid, name = group.get("uuid"), group.get("name")
        if not isinstance(uuid, str) or not uuid or not isinstance(name, str) or not name:
            errors.append("bone groups require a non-empty uuid and name")
            return None
        if uuid in bones:
            errors.append(f"duplicate bone UUID: {uuid}")
            return uuid
        rotation = group.get("rotation", [0, 0, 0])
        if not isinstance(rotation, list) or len(rotation) != 3:
            errors.append(f"invalid rest rotation for bone: {uuid}")
            rotation = [0, 0, 0]
        else:
            try:
                for component in rotation:
                    _number(component, f"bone {uuid} rest rotation")
            except MotionError as error:
                errors.append(str(error))
                rotation = [0, 0, 0]
        if any(component != 0 for component in rotation):
            warnings.append(f"bone {uuid} has nonzero rest rotation: calibrate local axes before applying presets; arbitrary rig retargeting is not supported")
        origin = group.get("origin", [0, 0, 0])
        if not isinstance(origin, list) or len(origin) != 3:
            errors.append(f"invalid origin for bone: {uuid}")
            origin = [0, 0, 0]
        else:
            try:
                for component in origin:
                    _number(component, f"bone {uuid} origin")
            except MotionError as error:
                errors.append(str(error))
                origin = [0, 0, 0]
        bones[uuid] = {"uuid": uuid, "name": name, "parent": None,
                       "origin": list(origin), "rest_rotation": list(rotation),
                       "in_outliner": False}
        return uuid

    for group in groups:
        add(group)

    def walk(items, parent=None, ancestry=()):
        if not isinstance(items, list):
            errors.append("outliner children must be an array")
            return
        for item in items:
            if isinstance(item, str):
                uuid = item if item in bones else None  # Cube refs are not bones.
                children = []
            elif isinstance(item, dict):
                uuid = item.get("uuid")
                # 4.x embeds group objects, while 5.x often embeds UUID refs.
                if uuid not in bones and "children" in item:
                    uuid = add(item)
                elif uuid not in bones:
                    continue  # An inline cube is not a group.
                children = item.get("children", [])
            else:
                errors.append("invalid outliner entry")
                continue
            if uuid is None:
                continue
            if uuid in ancestry:
                errors.append(f"cyclic bone hierarchy: {uuid}")
                continue
            if uuid in parents_seen:
                errors.append(f"bone listed more than once in outliner: {uuid}")
                continue
            listed.add(uuid)
            parents_seen[uuid] = parent
            bones[uuid]["parent"] = parent
            bones[uuid]["in_outliner"] = True
            walk(children, uuid, ancestry + (uuid,))

    walk(model.get("outliner", []))
    for uuid in bones.keys() - listed:
        warnings.append(f"bone is absent from outliner: {uuid}")
    return list(bones.values()), listed, errors, warnings


def inspect_model(model, mapping=None):
    """Report groups, parent UUIDs, semantic mapping and any unsafe rig issues.

    Explicit mapping is a flat semantic-role -> UUID or unique EXACT-name
    object. Partial maps are permitted on rigid rigs. Segmented limb/spine
    rigs require all six roles explicitly selected; no chain collapse occurs.
    Only an outliner-listed, top-level common ancestor may be used as root.
    """
    bones, listed, errors, warnings = _extract_bones(model)
    meta = model.get("meta", {})
    if not isinstance(meta, dict):
        meta = {}
        errors.append("model.meta must be an object")
    report = {"format": meta.get("model_format", "unknown"),
              "version": meta.get("format_version", "unknown"), "basis": BASIS,
              "bones": bones, "mapping": {}, "confidence": {}, "missing": [],
              "ambiguous": {}, "errors": errors, "warnings": warnings}
    if report["format"] in ("java_block", "bedrock_block"):
        errors.append(f"{report['format']} is a block model format without supported bone animations")
    explicit = {} if mapping is None else mapping
    if not isinstance(explicit, dict):
        errors.append("explicit map must be an object of semantic roles to UUIDs or exact names")
        explicit = {}
    for role in explicit:
        if role not in ROLES:
            errors.append(f"unknown mapping role: {role}")
    by_uuid = {b["uuid"]: b for b in bones}
    by_name = {}
    for bone in bones:
        by_name.setdefault(bone["name"], []).append(bone)
    segmented = [b["uuid"] for b in bones if re.search(
        r"(?:upper[ _-]?(?:arm|leg)|lower[ _-]?(?:arm|leg)|(?:arm|leg)[ _-]?(?:upper|lower)|spine[ _-]*\d+)",
        b["name"], re.IGNORECASE)]
    spine_names = [b for b in bones if re.search(r"spine", b["name"], re.IGNORECASE)]
    if len(spine_names) > 1:
        segmented = sorted(set(segmented + [b["uuid"] for b in spine_names]))
    if segmented and not all(role in explicit for role in REQUIRED_ROLES):
        errors.append("segmented limb/spine rig requires explicit map for all six required roles; chains are not rigid-bone adapted")
    if segmented:
        warnings.append("segmented rig: explicit mapping selects individual groups only, not chain retargeting")

    for role in ROLES:
        source = "explicit" if role in explicit else "exact_name"
        if role in explicit:
            selector = explicit[role]
            if not isinstance(selector, str) or not selector:
                errors.append(f"mapping {role} must select a UUID or exact name")
                candidates = []
            elif selector in by_uuid:
                candidates = [by_uuid[selector]]
            else:
                candidates = by_name.get(selector, [])
        else:
            candidates = [b for b in bones if b["name"] in ALIASES[role]]
        if len(candidates) > 1:
            report["ambiguous"][role] = [b["uuid"] for b in candidates]
            errors.append(f"ambiguous bone role {role}: {report['ambiguous'][role]}")
        elif len(candidates) == 1:
            report["mapping"][role] = candidates[0]["uuid"]
            report["confidence"][role] = {"value": 1.0 if source == "explicit" else 0.95, "source": source}
        elif role in explicit:
            errors.append(f"explicit mapping {role} does not match a bone UUID or unique exact name")
    used = {}
    for role, uuid in report["mapping"].items():
        if uuid in used:
            errors.append(f"bone {uuid} reused by roles {used[uuid]} and {role}")
        used[uuid] = role
    root = report["mapping"].get("root")
    if root:
        valid = root in listed and by_uuid[root]["parent"] is None
        for role in REQUIRED_ROLES:
            uuid = report["mapping"].get(role)
            if not uuid:
                continue
            ancestors, visited = set(), set()
            while uuid in by_uuid and uuid not in visited:
                visited.add(uuid)
                uuid = by_uuid[uuid]["parent"]
                if uuid:
                    ancestors.add(uuid)
            valid = valid and root in ancestors
        if not valid:
            errors.append("root must be a real outliner-listed top-level group ancestral to all six mapped bones")
            report["mapping"].pop("root")
            report["confidence"].pop("root")
    for role in REQUIRED_ROLES:
        if role not in report["mapping"]:
            report["missing"].append(role)
    if report["missing"]:
        errors.append(f"missing required bone roles: {', '.join(report['missing'])}")
    if "root" not in report["mapping"]:
        warnings.append("no shared true root: whole-rig root motion (including jump) is unavailable")
    if str(report["version"]).startswith("4"):
        warnings.append("legacy 4.x input: output remains BB5-local MCP operations; do not manually flip signs")
    return report


def compile_recipe(model, recipe, mapping=None, name=None):
    """Return bbmodel_edit operations; never modify model or recipe.

    Event visual markers are intentionally not converted to particle frames.
    Compilation refuses name collisions and rigs without all six roles.
    """
    validate_recipe(recipe)
    report = inspect_model(model, mapping)
    if report["errors"]:
        raise MotionError("unsafe bone mapping: " + "; ".join(report["errors"]))
    by_uuid = {bone["uuid"]: bone for bone in report["bones"]}
    for role, uuid in report["mapping"].items():
        if not by_uuid[uuid]["in_outliner"]:
            raise MotionError(f"selected bone {role} ({uuid}) is absent from outliner")
    chosen_name = recipe["name"] if name is None else name
    if not isinstance(chosen_name, str) or not chosen_name.strip():
        raise MotionError("animation name must be a non-empty string")
    animations = model.get("animations", [])
    if not isinstance(animations, list):
        raise MotionError("model.animations must be an array")
    if any(isinstance(a, dict) and a.get("name") == chosen_name for a in animations):
        raise MotionError(f"animation name conflict: {chosen_name}")
    operations = [{"op": "add_animation", "name": chosen_name, "length": recipe["duration"],
                   "loop": recipe["loop"], "snapping": 24}]
    for track in recipe["tracks"]:
        bone = report["mapping"].get(track["bone"])
        if bone is None:
            raise MotionError(f"recipe requires {track['bone']}: no shared true root; refusing partial-body jump/root motion")
        for frame in sorted(track["keyframes"], key=lambda f: f["time"]):
            operations.append({"op": "set_keyframe", "animation": chosen_name, "bone": bone,
                               "channel": track["channel"], "time": frame["time"],
                               "value": list(frame["value"]), "interpolation": frame["interpolation"]})
    return operations


def load_json(path):
    """Read strict JSON (reject NaN/Infinity, duplicate keys and huge floats)."""
    def constant(value):
        raise MotionError(f"non-finite JSON constant: {value}")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise MotionError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    def floating(value):
        return _number(float(value), "JSON number")

    with Path(path).open("r", encoding="utf-8-sig") as file:
        return json.load(file, parse_constant=constant, object_pairs_hook=pairs, parse_float=floating)


def write_json(path, value):
    """Exclusive-create JSON; serialize fully before opening, never overwrite."""
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with Path(path).open("x", encoding="utf-8", newline="\n") as file:
        file.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect", help="inspect actual groups and safe semantic mapping")
    inspect.add_argument("model")
    inspect.add_argument("--map", dest="mapping")
    inspect.add_argument("--output", required=True)
    recipe = commands.add_parser("recipe", help="generate an original humanoid motion recipe")
    recipe.add_argument("preset", choices=PRESETS)
    recipe.add_argument("--output", required=True)
    recipe.add_argument("--duration", type=float)
    recipe.add_argument("--intensity", type=float, default=1.0)
    recipe.add_argument("--hand", choices=("right", "left"), default="right")
    compile_cmd = commands.add_parser("compile", help="emit MCP operations without modifying a model")
    compile_cmd.add_argument("model")
    compile_cmd.add_argument("recipe")
    compile_cmd.add_argument("--output", required=True)
    compile_cmd.add_argument("--map", dest="mapping")
    compile_cmd.add_argument("--name")
    args = parser.parse_args(argv)
    try:
        if args.command == "recipe":
            output = generate_recipe(args.preset, args.duration, args.intensity, args.hand)
        else:
            model = load_json(args.model)
            mapping = load_json(args.mapping) if args.mapping else None
            if args.command == "inspect":
                output = inspect_model(model, mapping)
            else:
                output = {"operations": compile_recipe(model, load_json(args.recipe), mapping, args.name)}
                for warning in inspect_model(model, mapping)["warnings"]:
                    print(f"motion_tool warning: {warning}", file=sys.stderr)
        write_json(args.output, output)
        if args.command == "inspect" and output["errors"]:
            print("inspect found errors; see report", file=sys.stderr)
            return 2
        return 0
    except (MotionError, OSError, ValueError, TypeError, OverflowError, RecursionError) as error:
        print(f"motion_tool: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
