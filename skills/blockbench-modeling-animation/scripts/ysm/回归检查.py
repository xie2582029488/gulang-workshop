"""离线回归，不连接或改动 Blockbench 工程。"""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from 检查与提取 import extract, hierarchy, write_new, read_geometry
from 坐标与采样 import (cube_bounds, reflect_pivot, reflect_rotation, pivot_transform,
                        compose, transform_point, interior_pixel, sample_indices)


class ConversionChecks(unittest.TestCase):
    def test_encrypted_aggregate_rejected_before_any_read(self):
        for name in ['missing.ysm', 'missing.YSM', 'missing.YsM']:
            with patch.object(Path, 'read_text', side_effect=AssertionError('must not read')):
                with self.assertRaisesRegex(ValueError, 'YSMParser'):
                    read_geometry(name)

    def test_reflection_and_asymmetric_rotation(self):
        self.assertEqual(cube_bounds([2, 3, 4], [5, 6, 7]), ([-7, 3, 4], [-2, 9, 11]))
        self.assertEqual(reflect_rotation([10, 20, 30]), [-10, -20, 30])
        self.assertEqual(reflect_pivot([2, 3, 4]), [-2, 3, 4])
        # Explicit column-vector rotations: X then Y then Z, all 90 degrees.
        result = transform_point(pivot_transform([0, 0, 0], [90, 90, 90]), [2, 3, 5])
        for actual, expected in zip(result, [5, 3, -2]):
            self.assertAlmostEqual(actual, expected)

    def test_parent_composition(self):
        # Child turns (2,0,0) around (1,0,0) to (1,1,0).
        # Parent turns that around (0,1,0) to (0,2,0).
        child = pivot_transform([1, 0, 0], [0, 0, 90])
        parent = pivot_transform([0, 1, 0], [0, 0, 90])
        result = transform_point(compose(parent, child), [2, 0, 0])
        for actual, expected in zip(result, [0, 2, 0]):
            self.assertAlmostEqual(actual, expected)

    def test_uv_sentinel_borders(self):
        # Source atlas: face owns texels 8..15, surrounding texels are unrelated.
        row = ['border'] * 24
        row[8:16] = ['face'] * 8
        for start, end in [(2, 4), (4, 2)]:
            for p in [0, 0.00001, 0.5, 0.99999, 1]:
                index = interior_pixel(start, end, p, 6, 24)
                self.assertEqual(row[index], 'face')
        self.assertEqual(interior_pixel(2, 4, 0, 6, 24), 8)
        self.assertEqual(interior_pixel(4, 2, 0, 6, 24), 15)
        self.assertEqual(interior_pixel(2.25, 3.75, 1, 6, 24), 14)
        self.assertEqual(sample_indices([4, 1, 2, 3], [0, 1], [6, 4], [24, 8]), (15, 5))
        self.assertEqual(interior_pixel(0, 512, 1, 512, 2048), 2047)

    def test_invalid_uv(self):
        for args in [(1, 1, 0, 8, 32), (-1, 1, 0, 8, 32), (0, 9, 0, 8, 32),
                     (0, 1, 2, 8, 32), (0, 1, 0, 0, 32)]:
            with self.assertRaises(ValueError):
                interior_pixel(*args)

    def test_subset_ancestors_exclusions_and_source_unchanged(self):
        geometry = {'description': {'identifier': 'example'}, 'bones': [
            {'name': 'root', 'pivot': [1, 2, 3], 'rotation': [10, 20, 30], 'cubes': [{}]},
            {'name': 'arm', 'parent': 'root', 'cubes': [{'size': [1, 2, 3]}]},
            {'name': 'weapon', 'parent': 'arm', 'cubes': [{}]},
            {'name': 'leg', 'parent': 'root', 'cubes': [{}]}]}
        data = {'format_version': '1.12.0', 'minecraft:geometry': [geometry]}
        baseline = copy.deepcopy(data)
        result = extract(data, geometry, ['arm'], ['weapon'])
        bones = result['minecraft:geometry'][0]['bones']
        self.assertEqual([b['name'] for b in bones], ['root', 'arm'])
        self.assertNotIn('cubes', bones[0])
        self.assertEqual(bones[0]['rotation'], [10, 20, 30])
        self.assertEqual(bones[1]['cubes'], geometry['bones'][1]['cubes'])
        self.assertEqual(data, baseline)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '部件.json'
            write_new(path, result)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                write_new(path, {})
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(read_geometry(path)[1], result['minecraft:geometry'][0])

    def test_bad_hierarchy(self):
        for bones in [[{'name': 'a'}, {'name': 'a'}],
                      [{'name': 'a', 'parent': 'missing'}],
                      [{'name': 'a', 'parent': 'b'}, {'name': 'b', 'parent': 'a'}]]:
            with self.assertRaises(ValueError):
                hierarchy({'bones': bones})


if __name__ == '__main__':
    unittest.main(verbosity=2)
