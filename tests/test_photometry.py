"""Image brightness tests. All frames here are made up."""

import unittest

import numpy as np

from rocky_worlds_data_challenge import eclipse_fit as ef
from rocky_worlds_data_challenge import photometry
from rocky_worlds_data_challenge.image_fit import to_segments

SIZE = 2 * photometry.HALF_WIDTH + 1


def star(count: int, brightness, shift=0.0) -> np.ndarray:
    """Return frames of a round star on a flat background of 50."""
    rows, columns = np.indices((SIZE, SIZE)) - photometry.HALF_WIDTH
    shift = np.broadcast_to(shift, count)[:, None, None]
    shape = np.exp(-((rows - 0.2) ** 2 + (columns - shift) ** 2) / (2 * 1.5**2))
    return 50 + np.broadcast_to(brightness, count)[:, None, None] * shape


class PhotometryTest(unittest.TestCase):
    def test_aperture_has_the_area_of_a_circle(self):
        weights = photometry.aperture_weights((SIZE, SIZE), (22.3, 21.8), 5)
        self.assertAlmostEqual(weights.sum(), np.pi * 25, delta=0.2)

    def test_measures_a_change_in_brightness(self):
        brightness = np.where(np.arange(200) < 100, 1000.0, 990.0)
        frames = star(200, brightness) + np.random.default_rng(1).normal(0, 0.05, (200, SIZE, SIZE))
        visit = photometry.measure("made up", 0, False, np.arange(200.0), frames, np.zeros(frames.shape, bool))
        flux = visit.fluxes[5]
        self.assertAlmostEqual(flux[100:].mean() / flux[:100].mean(), 0.99, places=3)
        self.assertAlmostEqual(flux[:100].mean(), 1000 * 2 * np.pi * 1.5**2, delta=100)

    def test_repairs_flagged_pixels_and_spikes(self):
        clean = star(100, 1000.0) + np.random.default_rng(2).normal(0, 0.1, (100, SIZE, SIZE))
        frames, bad = clean.copy(), np.zeros(clean.shape, bool)
        frames[40, 22, 22] += 500
        frames[60, 20, 20] = np.nan
        bad[60, 20, 20] = True
        repaired, broken = photometry.repair(frames, bad)
        self.assertTrue(broken[40, 22, 22] and broken[60, 20, 20])
        self.assertLess(np.abs(repaired - clean).max(), 1)

    def test_image_patterns_follow_motion_but_not_brightness(self):
        motion = np.sin(np.arange(200) / 9) * 0.05
        dimming = np.where(np.arange(200) < 100, 1.0, 0.9)
        frames = star(200, 1000.0, motion) - 50
        steady = photometry.image_patterns(frames)
        dimmed = photometry.image_patterns(frames * dimming[:, None, None])
        self.assertGreater(abs(np.corrcoef(steady[:, 0], motion)[0, 1]), 0.99)
        self.assertGreater(abs(np.corrcoef(dimmed[:, 0], motion)[0, 1]), 0.99)

    def test_each_method_gets_its_own_measurements(self):
        n = 400
        rng = np.random.default_rng(3)
        visit = photometry.Visit(
            "made up", 0, False, ef.FIRST_ECLIPSE_BJD + np.arange(n) / 2880,
            {5: rng.normal(1, 1e-3, n)}, rng.normal(size=(n, 4)), {5: rng.normal(size=(n, 5))}, 0.0,
        )
        self.assertEqual(to_segments([visit], 5, "exponential")[0].detector.shape[1], 4)
        self.assertEqual(to_segments([visit], 5, "image patterns")[0].detector.shape[1], 5)


if __name__ == "__main__":
    unittest.main()
