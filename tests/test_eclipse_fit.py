"""Eclipse fit tests. All light curves here are made up."""

import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np

from rocky_worlds_data_challenge import eclipse_fit as ef
from rocky_worlds_data_challenge import phase1

DEPTH = 600.0  # inside the fitted depth range
OFFSET = -40.0


class EclipseFitTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        rng = np.random.default_rng(1)
        for number, observation in enumerate(o for o in phase1.MAST_LIGHT_CURVES if o[0] == ef.TARGET):
            middle = ef.FIRST_ECLIPSE_BJD + (0, 9, 79, 83)[number] * ef.PERIOD_DAYS
            hours = np.arange(-3, 3, 30 / 3600)
            if number == 3:
                hours = hours[np.abs(hours - 1.5) > 0.15]  # one visit has a pause
            detector = rng.normal(size=(4, len(hours)))
            flux = 1 + 1e-3 * np.exp(-(hours + 3)) - 2e-4 * hours + 1e-4 * detector[0]
            flux += ef.eclipse_shape(hours * 60 - OFFSET) * DEPTH / 1e6
            flux += rng.normal(0, 2e-4, len(hours))
            flux[5] = np.nan
            name = phase1.mast_url(*observation, "lc").rsplit("/", 1)[1]
            with h5py.File(self.folder / name, "w") as handle:
                handle["time"] = middle + hours / 24
                handle["rawFlux"] = flux[None]
                for column, values in zip(("x", "y", "sx", "sy"), detector):
                    handle[f"centroid_{column}"] = values[None]
        self.segments = ef.load_segments(self.folder)

    def test_shape_is_flat_outside_and_empty_inside(self):
        shape = ef.eclipse_shape(np.array([-120.0, 0.0, 120.0]))
        np.testing.assert_allclose(shape, [1, 0, 1])

    def test_pause_splits_a_visit(self):
        self.assertEqual([s.epoch for s in self.segments], [0, 9, 79, 83, 83])
        self.assertEqual([s.trimmed for s in self.segments], [True] * 4 + [False])

    def test_recovers_depth_and_time(self):
        result = ef.fit(self.segments)
        self.assertAlmostEqual(result["depthPpm"], DEPTH, delta=40)
        self.assertAlmostEqual(result["offsetMin"], OFFSET, delta=2)
        # A quadratic cannot follow this ramp, so only its timing is checked.
        result = ef.fit(self.segments, ef.Recipe("quadratic"))
        self.assertAlmostEqual(result["offsetMin"], OFFSET, delta=2)

    def test_planted_eclipse_replaces_the_original(self):
        found = {"depthPpm": DEPTH, "offsetMin": OFFSET}
        rng = np.random.default_rng(2)
        planted = [ef.plant_eclipse(s, ef.Recipe(), found, 300.0, 10.0, rng) for s in self.segments]
        result = ef.fit(planted)
        self.assertAlmostEqual(result["depthPpm"], 300, delta=40)
        self.assertAlmostEqual(result["offsetMin"], 10, delta=3)


if __name__ == "__main__":
    unittest.main()
