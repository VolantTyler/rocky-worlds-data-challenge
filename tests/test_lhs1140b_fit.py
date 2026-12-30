"""LHS 1140 b fit tests. All light curves here are made up."""

import unittest

import numpy as np

from rocky_worlds_data_challenge import eclipse_fit as ef
from rocky_worlds_data_challenge import lhs1140b_fit as fit


def visit(name: str, epoch: int, depth_ppm: float, noise_ppm: float = 60) -> ef.Segment:
    """Return a made-up visit with drift, an eclipse and, in flare visits, a flare."""
    rng = np.random.default_rng(epoch)
    minutes = np.arange(-270, 255, 0.24)
    flux = 1 + fit.eclipse_shape(minutes) * depth_ppm / ef.PPM
    flux += 2e-3 * np.exp(-(minutes + 270) / 30) - 1e-6 * minutes
    if name in fit.FLARES:
        begin, fade = fit.FLARES[name]
        flux += np.where(minutes >= begin, 1.5e-3 * np.exp(-np.maximum(minutes - fade, 0) / 45), 0)
    flux += rng.normal(0, noise_ppm / ef.PPM, len(minutes))
    time = fit.FIRST_ECLIPSE_BJD + epoch * fit.PERIOD_DAYS + minutes / 1440
    return ef.Segment(name, epoch, time, 2e4 * flux, rng.normal(size=(len(minutes), 4)), True)


class Lhs1140bFitTest(unittest.TestCase):
    def test_eclipse_lasts_as_long_as_the_published_transit(self):
        minutes = np.arange(-100, 100, 0.1)
        hidden = fit.eclipse_shape(minutes) < 0.999
        # Published: 2.15 +/- 0.05 hours. The rounded orbit used here gives 2.10.
        self.assertAlmostEqual(hidden.sum() * 0.1 / 60, 2.15, delta=0.06)
        self.assertEqual(fit.eclipse_shape(np.array([0.0]))[0], 0)

    def test_visits_fall_on_the_expected_dates(self):
        # July 10, 2026, 15:39 to 24:28 UTC is when JWST watched the first eclipse.
        self.assertAlmostEqual(fit.FIRST_ECLIPSE_BJD, 2461232.344, delta=0.002)

    def test_recovers_a_known_depth_through_flares(self):
        segments = [visit(name, epoch, 300) for name, epoch, *_ in fit.OBSERVATIONS]
        for segment in segments:
            with self.subTest(visit=segment.name):
                got = fit.fit([segment])
                self.assertAlmostEqual(got["depthPpm"], 300, delta=3 * max(got["plusPpm"], 5))
        got = fit.fit(segments)
        self.assertAlmostEqual(got["depthPpm"], 300, delta=15)

    def test_no_eclipse_gives_no_depth(self):
        got = fit.fit([visit("ecl003", 5, 0), visit("ecl004", 6, 0)])
        self.assertAlmostEqual(got["depthPpm"], 0, delta=20)
        self.assertGreater(got["upper95Ppm"], 0)

    def test_planting_replaces_the_eclipse(self):
        planted = fit.plant(visit("ecl004", 6, 300), fit.Recipe(), 100, np.random.default_rng(3))
        self.assertAlmostEqual(fit.fit([planted])["depthPpm"], 100, delta=25)


if __name__ == "__main__":
    unittest.main()
