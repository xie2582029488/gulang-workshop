"""Generate and verify two complete terrain handoffs using only Python's stdlib."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from nbt_io import read_schem
from site_survey import load_site_package, save_site_package, slope_class, survey_and_plan_site
from terrain_forge import generate_natural_terrain


def check_measurements(site, plan):
    assert sum(plan["slope_counts"].values()) == site.width * site.depth
    assert plan["hero_site"] and plan["roads"] and plan["parcels"] and plan["harbor_sites"]
    assert any(vista["visible"] for vista in plan["vistas"])
    assert all(
        plan["slope_class_grid"][z][x] == slope_class(site.slope(x, z))
        for x, z in site.height_field
    )
    for crossing in plan["crossings"]:
        ax, ay, az = crossing["bank_a"]
        bx, by, bz = crossing["bank_b"]
        assert ay == site.ground_y(ax, az) and by == site.ground_y(bx, bz)
        assert not site.is_water(ax, az) and not site.is_water(bx, bz)
        section = ([(x, az) for x in range(ax + 1, bx)] if az == bz
                   else [(ax, z) for z in range(az + 1, bz)])
        assert ax == bx or az == bz
        assert crossing["span"] == len(section) + 1
        assert crossing["wet_width"] == sum(site.is_water(*point) for point in section)
        depth = max(site.water_depth(*point) for point in section)
        assert crossing["max_depth"] == depth
        modes = {"grounded_piers"} if depth <= 12 else {"clear_span", "pontoon"}
        assert crossing["bridge_mode"] in modes
    for line in plan["waterfront_bastion_lines"]:
        assert line["piers"]
        for pier in line["piers"]:
            x, y, z = pier["anchor"]
            assert y == site.water_y
            assert [x, pier["seabed_y"], z] in line["shelf_trace"]
            assert pier["seabed_y"] == site.ground_y(x, z)
            assert 1 <= pier["water_depth"] == site.water_depth(x, z) <= 12
            assert pier["footing_y"] == pier["seabed_y"] - 2
    for harbor in plan["harbor_sites"]:
        x, y, z = harbor["berth"]
        assert y == site.water_y and harbor["berth_depth"] == site.water_depth(x, z) >= 4
        assert all(not site.is_water(x, z) and site.slope(x, z) <= 0.5
                   for x, _, z in harbor["shore"])

    roads = plan["roads"]
    waypoints = plan["road_nodes"]
    crossings = {crossing["id"]: crossing for crossing in plan["crossings"]}
    assert roads[0]["from"] == "gate" and roads[-1]["to"] == "hero_approach"
    assert all(a["to"] == b["from"] for a, b in zip(roads, roads[1:]))
    reserved = set()
    for road in roads:
        path = road["points"]
        ground_path = [[x, y - 1, z] for x, y, z in path]
        assert ground_path[0] == waypoints[road["from"]] and ground_path[-1] == waypoints[road["to"]]
        assert all(y == site.ground_y(x, z) and not site.is_water(x, z) for x, y, z in ground_path)
        reserved.update((x, z) for x, _, z in path)
        if road["crossing_id"]:
            crossing = crossings[road["crossing_id"]]
            assert sorted(ground_path) == sorted([crossing["bank_a"], crossing["bank_b"]])
        else:
            assert all(abs(a[0] - b[0]) + abs(a[2] - b[2]) == 1 and abs(a[1] - b[1]) <= 1
                       for a, b in zip(path, path[1:]))

    for parcel in plan["parcels"]:
        x0, z0, x1, z1 = parcel["rect"]
        cells = {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)}
        assert cells.isdisjoint(reserved)
        assert all(site.slope(*cell) <= 0.65 and not site.is_water(*cell) for cell in cells)
        heights = [site.ground_y(*cell) for cell in cells]
        assert (parcel["min_y"], parcel["max_y"]) == (min(heights), max(heights))
        x, y, z = parcel["anchor"]
        assert (x, z) in cells and y == site.ground_y(x, z)
        reserved.update(cells)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent / "demo_output")
    args = parser.parse_args()
    assert [slope_class(value) for value in (0.25, 0.2501, 0.65, 0.6501)] == [
        "flat", "moderate", "moderate", "steep",
    ]
    for archetype, seed in (("river_valley", 7), ("coastal_headland", 11)):
        site = generate_natural_terrain(archetype, width=128, depth=128, seed=seed)
        plan = survey_and_plan_site(site, seed=seed)
        check_measurements(site, plan)
        if archetype == "river_valley":
            assert any(road["crossing_id"] for road in plan["roads"])
            assert all(crossing["bridge_mode"] == "grounded_piers" for crossing in plan["crossings"])
        else:
            assert plan["harbor_sites"] and plan["waterfront_bastion_lines"]
            assert any(len({pier["seabed_y"] for pier in line["piers"]}) > 1
                       for line in plan["waterfront_bastion_lines"])

        manifest = save_site_package(site, plan, args.out_dir / archetype, export_format="schem")
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        restored, restored_plan = load_site_package(manifest)
        assert restored_plan == plan
        assert restored.to_manifest_dict() == payload
        assert restored.height_field == site.height_field
        assert restored.surface_kind == site.surface_kind
        assert restored.slope_field == site.slope_field
        assert restored.canvas.blocks == read_schem(manifest.parent / "terrain.schem").blocks == site.canvas.blocks
        repeat = generate_natural_terrain(archetype, width=128, depth=128, seed=seed)
        assert repeat.to_manifest_dict() == site.to_manifest_dict()
        assert repeat.canvas.blocks == site.canvas.blocks
        assert survey_and_plan_site(repeat, seed=seed) == plan

        print(f"{archetype} (seed {seed}) | {len(site.canvas.blocks):,} blocks | "
              f"hero {plan['hero_site']['anchor']} | {len(plan['crossings'])} crossings | "
              f"{len(plan['harbor_sites'])} harbors | "
              f"{len(plan['waterfront_bastion_lines'])} waterfront lines | "
              f"{len(plan['roads'])} road legs | {len(plan['parcels'])} parcels")
        print(f"  {manifest}")
    print("All survey, round-trip, export, and determinism assertions passed.")


if __name__ == "__main__":
    main()
