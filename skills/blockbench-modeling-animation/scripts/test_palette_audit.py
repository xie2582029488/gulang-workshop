"""Behavior checks for masked color measurements and protected pixel detection."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from palette_audit import color_metrics, describe, compare, binary_mask


class PaletteChecks(unittest.TestCase):
    def test_linear_luminance_and_neutral_oklab(self):
        y, lab = color_metrics([[0, 0, 0], [255, 255, 255], [128, 128, 128], [255, 0, 0]])
        np.testing.assert_allclose(y, [0, 1, 0.2158605, 0.2126], atol=1e-6)
        np.testing.assert_allclose(lab[:2, 0], [0, 1], atol=1e-6)
        np.testing.assert_allclose(lab[:3, 1:], 0, atol=1e-6)

    def test_warm_cool_and_chroma(self):
        _, lab = color_metrics([[240, 160, 100], [100, 160, 240]])
        warm = lab[:, 1] * np.cos(np.deg2rad(50)) + lab[:, 2] * np.sin(np.deg2rad(50))
        self.assertGreater(warm[0], 0)
        self.assertLess(warm[1], 0)
        self.assertTrue(np.all(np.hypot(lab[:, 1], lab[:, 2]) > 0.05))

    def test_padding_transparency_and_disconnected_clusters(self):
        a = np.full((3, 4, 4), [255, 0, 0, 255], dtype=np.uint8)
        a[0, :3] = [100, 100, 100, 255]
        a[2, :3] = [100, 100, 100, 255]
        a[1, 0] = [255, 255, 255, 0]
        mask = np.zeros((3, 4), dtype=bool)
        mask[0, :3] = mask[2, :3] = True
        mask[1, 0] = True
        r = describe(a, mask)
        self.assertEqual(r['effective_nontransparent_texels'], 6)
        self.assertEqual(r['palette_rgba_count'], 1)
        self.assertEqual(r['fully_transparent_masked_texels'], 1)
        self.assertEqual(r['largest_flat_component_fraction'], 0.5)

    def test_semitransparency_is_not_composited(self):
        a = np.array([[[255, 255, 255, 128], [0, 0, 0, 255]]], dtype=np.uint8)
        r = describe(a, np.ones((1, 2), dtype=bool))
        self.assertEqual(r['semitransparent_texels'], 1)
        self.assertAlmostEqual(r['highlight_fraction'], 0.5)
        self.assertAlmostEqual(r['dark_fraction'], 0.5)

    def test_scope_checks_even_hidden_rgb_and_alpha(self):
        before = np.zeros((2, 2, 4), dtype=np.uint8)
        after = before.copy()
        roi = np.array([[True, False], [False, False]])
        after[0, 0] = [200, 100, 50, 255]
        self.assertEqual(compare(before, after, roi)['changed_outside_roi'], 0)
        after[1, 1, 0] = 1
        after[1, 0, 3] = 1
        r = compare(before, after, roi)
        self.assertEqual(r['changed_outside_roi'], 2)
        self.assertEqual(r['scope_status'], 'fail')
        with self.assertRaises(ValueError):
            compare(before[:1], after, roi)

    def test_mask_rejects_antialiasing_and_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'mask.png'
            Image.fromarray(np.array([[0, 255]], dtype=np.uint8)).save(p)
            self.assertEqual(binary_mask(p, (1, 2)).tolist(), [[False, True]])
            with self.assertRaises(ValueError):
                binary_mask(p, (2, 2))
            Image.fromarray(np.array([[0, 128]], dtype=np.uint8)).save(p)
            with self.assertRaises(ValueError):
                binary_mask(p, (1, 2))

    def test_empty_mask(self):
        r = describe(np.zeros((1, 1, 4), dtype=np.uint8), np.zeros((1, 1), dtype=bool))
        self.assertEqual(r['status'], 'empty')
        self.assertEqual(r['palette_rgba_count'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
