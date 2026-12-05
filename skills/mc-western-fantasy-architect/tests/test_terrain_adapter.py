"""Regressions for architectural foundations at the survey handoff."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from builder_core import VoxelCanvas
from fantasy_kit import build_curved_hillside_stairway
from terrain_adapter import extend_piers_to_terrain, load_terrain_site, place_adapted_building
from validator import validate_terrain_fit


def terrain(grade, water=None):
    heights = {(x, z): grade(x, z) for x in range(16) for z in range(16)}
    host = VoxelCanvas()
    for (x, z), y in heights.items():
        host.fill((x, y - 4, z), (x, y, z), "minecraft:stone")
        if water is not None and y < water:
            host.fill((x, y + 1, z), (x, water, z), "minecraft:water[level=0]")
    site = SimpleNamespace(ground_y=lambda x, z: heights[x, z], slope=lambda x, z: 0,
                           water_y=water)
    return host, site


class TerrainAdapterTests(unittest.TestCase):
    def test_exterior_approach_overhang_and_hollow_bearings(self):
        host, site = terrain(lambda x, z: 10)
        host.fill((0, 0, 0), (15, 0, 15), "minecraft:stone")
        host.set_block(7, 4, 7, "minecraft:stone_slab[type=bottom]")
        host.set_block(7, 13, 9, "minecraft:stone")
        module = VoxelCanvas()
        module.fill((-1, 0, -2), (1, 0, 0), "minecraft:stone_bricks")
        for step, half in ((1, "lower"), (2, "upper")):
            module.set_block(0, step, 0, f"minecraft:oak_door[facing=south,half={half}]")
        module.set_block(0, 3, 0, "minecraft:oak_log")
        report = place_adapted_building(host, module, site, (7, 10, 8))
        self.assertEqual(host.get_block(7, 13, 9), "minecraft:air")
        self.assertEqual(host.get_block(7, 13, 8), "minecraft:oak_log")
        for z in (7, 8, 9):
            self.assertTrue(all(host.get_block(7, y, z) != "minecraft:air" for y in range(11)))
        self.assertEqual(host.get_block(3, 4, 7), "minecraft:air")
        self.assertTrue(validate_terrain_fit(host, site, report)["ok"])
        self.assertEqual(host.get_block(7, 4, 7), "minecraft:stone_bricks")
        host.set_block(7, 4, 7, "minecraft:stone_slab[type=bottom]")
        host.set_block(7, 14, 9, "minecraft:stone")
        issues = {issue["issue"] for issue in validate_terrain_fit(host, site, report)["issues"]}
        self.assertEqual(issues, {"floating_underside", "blocked_door_approach"})

    def test_surveyed_stair_uses_actual_apron_and_carves_full_width(self):
        stair = build_curved_hillside_stairway(width=5, rise=5, length=16, bend=2)
        host = VoxelCanvas()
        host.fill((-10, 0, -2), (10, 0, 20), "minecraft:stone")
        host.fill((-10, 10, -2), (10, 10, 20), "minecraft:grass_block")
        site = SimpleNamespace(ground_y=lambda x, z: 10, slope=lambda x, z: 0, water_y=None)
        edge = min((p for p in stair.stair_supports if p[2] == 6), key=lambda p: p[0])
        x, y, z = edge
        host.set_block(x, y + 14, z, "minecraft:stone")
        report = place_adapted_building(host, stair, site, (0, 999, 0))
        self.assertEqual(report["door_facing"], "north")
        self.assertEqual(report["stair_ports"]["entry"], (0, 10, 0))
        self.assertEqual(host.get_block(x, y + 14, z), "minecraft:air")
        self.assertTrue(validate_terrain_fit(host, site, json.loads(json.dumps(report)))["ok"])
        host.set_block(x, y + 14, z, "minecraft:stone")
        issues = validate_terrain_fit(host, site, report)["issues"]
        self.assertEqual([issue["issue"] for issue in issues], ["staircase_clearance"])

    def test_watergate_pier_reaches_the_bed_beneath_a_hollow_seabed(self):
        host, site = terrain(lambda x, z: 10, 12)
        host.fill((0, 0, 0), (15, 0, 15), "minecraft:stone")
        report = extend_piers_to_terrain(host, [[(7, 8)]], site, top_y=14, add_cutwaters=False)
        self.assertEqual(host.get_block(7, 4, 8), "minecraft:cobbled_deepslate")
        self.assertEqual(host.get_block(7, 4, 7), "minecraft:air")
        self.assertTrue(validate_terrain_fit(host, site, report)["ok"])
        host.set_block(7, 4, 8, "minecraft:air")
        self.assertEqual(validate_terrain_fit(host, site, report)["issues"][0]["issue"], "ungrounded_pier")

    def test_manifest_uses_z_rows_and_read_only_survey_fields(self):
        survey = {"schema_version": 1, "width": 3, "depth": 2, "water_y": 10,
                  "height_grid": [[8, 9, 10], [11, 12, 13]],
                  "slope_grid": [[0, 1, 2], [3, 4, 5]],
                  "hero_site": {"anchor": [2, 13, 1]}}
        with TemporaryDirectory() as directory:
            manifest = Path(directory) / "site_manifest.json"
            manifest.write_text(json.dumps(survey), encoding="utf-8")
            view = load_terrain_site(manifest)
        self.assertEqual(view.ground_y(2, 1), 13)
        self.assertEqual(view.slope(2, 1), 5)
        self.assertEqual(view.water_depth(0, 0), 2)
        self.assertEqual(view.survey_plan["hero_site"]["anchor"], (2, 13, 1))
        with self.assertRaises(TypeError):
            view.survey_plan["hero_site"]["anchor"] = ()
        with self.assertRaises(KeyError):
            view.ground_y(-1, 0)

    def test_cut_stairs_and_bearings_for_each_underbuild(self):
        def grade(x, z):
            if z <= 5:
                return 10
            if x <= 4:
                return 4
            return 8 if z <= 8 else 7

        module = VoxelCanvas()
        module.fill((-3, 2, -4), (3, 2, 0), "minecraft:spruce_log[axis=x]")
        for offset, half in ((1, "lower"), (2, "upper")):
            module.set_block(0, 2 + offset, 0, f"minecraft:spruce_door[facing=south,half={half}]")
        for style in ("stepped_masonry", "arcade_underbuild", "stilts"):
            with self.subTest(style=style):
                host, site = terrain(grade)
                report = place_adapted_building(host, module, site, [5, 100, 8], local_floor_y=2,
                                                skirt_style=style, max_cut_depth=1)
                self.assertEqual(report["world_floor_y"], 8)
                self.assertEqual(report["door_world"], (5, 9, 8))
                self.assertEqual(report["max_cut_observed"], 2)
                self.assertTrue(report["warnings"])
                self.assertIn("stairs[facing=north", host.get_block(5, 8, 9))
                self.assertTrue(validate_terrain_fit(host, site)["ok"])
                self.assertFalse(validate_terrain_fit(host, site, report, max_cut_ratio=0.01)["ok"])
                self.assertEqual(host.get_block(2, 2, 8), "minecraft:andesite")
                host.set_block(2, 6, 8, "minecraft:air")
                host.set_block(5, 9, 9, "minecraft:stone")
                issues = {issue["issue"] for issue in validate_terrain_fit(host, site)["issues"]}
                self.assertEqual(issues, {"floating_underside", "blocked_door_approach"})

    def test_deep_shore_pier_samples_each_column_and_stays_clear_of_dry_rock(self):
        def grade(x, z):
            if z <= 4:
                return 63
            return 44 if x % 2 else 48

        host, site = terrain(grade, 62)
        specs = [{"cells": [(3, 6), (4, 6)], "shore_facing": "south"},
                 {"cells": [(10, 6), (11, 6)], "shore_facing": "south"}]
        dry = {p: state for p, state in host.blocks.items() if p[2] <= 4}
        report = extend_piers_to_terrain(host, specs, site, top_y=65)
        self.assertIn((3, 6, 42), report["piers"][0]["columns"])
        self.assertIn((4, 6, 46), report["piers"][0]["columns"])
        self.assertEqual(host.get_block(3, 60, 6), "minecraft:mossy_stone_bricks")
        self.assertEqual(host.get_block(4, 63, 6), "minecraft:mossy_stone_bricks")
        self.assertEqual(host.get_block(3, 45, 7), "minecraft:cobbled_deepslate")
        self.assertNotIn("water", host.get_block(3, 58, 8))
        self.assertEqual({p: state for p, state in host.blocks.items() if p[2] <= 4}, dry)
        self.assertEqual(len(report["tie_beams"]), 1)
        self.assertTrue(validate_terrain_fit(host, site, report)["ok"])
        host.set_block(3, 52, 6, "minecraft:water[level=0]")
        host.set_block(7, report["tie_beams"][0]["y"], 6, "minecraft:water[level=0]")
        issues = {issue["issue"] for issue in validate_terrain_fit(host, site)["issues"]}
        self.assertEqual(issues, {"ungrounded_pier", "interrupted_submerged_tie_beam"})

    def test_bridge_limit_accepts_twelve_and_skips_the_entire_deep_pier(self):
        host, site = terrain(lambda x, z: 49 if x == 11 else 50, 62)
        report = extend_piers_to_terrain(
            host, [(9, 6), [(10, 6), (11, 6)]], site, top_y=65,
            mode="free_standing_bridge", add_cutwaters=False, waterline_weathering=False,
        )
        self.assertEqual([pier["status"] for pier in report["piers"]],
                         ["grounded", "depth_exceeded"])
        self.assertEqual(host.get_block(9, 60, 6), "minecraft:stone_bricks")
        self.assertEqual(host.get_block(10, 51, 6), "minecraft:water[level=0]")
        self.assertEqual(host.get_block(10, 60, 6), "minecraft:water[level=0]")
        self.assertEqual(host.get_block(11, 60, 6), "minecraft:water[level=0]")
        self.assertTrue(report["warnings"])
        result = validate_terrain_fit(host, site)
        self.assertEqual([issue["issue"] for issue in result["issues"]], ["bridge_depth_exceeded"])


if __name__ == "__main__":
    unittest.main()
