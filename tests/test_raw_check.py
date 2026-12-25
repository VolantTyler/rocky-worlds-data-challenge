"""Raw readout tests. All counts here are made up."""

import unittest

import numpy as np

from rocky_worlds_data_challenge import raw_check


class RawCheckTest(unittest.TestCase):
    def test_slopes_recover_the_rate_and_ignore_a_cosmic_ray(self):
        rng = np.random.default_rng(1)
        rate = np.array([[20.0, 50.0], [100.0, 5.0]])
        ramp = 7000 + rate * np.arange(47)[:, None, None]
        readouts = ramp + rng.normal(0, 3, (80, 47, 2, 2))
        readouts[10, 20:, 0, 1] += 4000  # a cosmic ray lifts every later readout
        readouts[:, -1] -= 300  # the last readout is unreliable
        for name, frames in raw_check.slopes(readouts).items():
            np.testing.assert_allclose(frames.mean(axis=0), rate, atol=0.2, err_msg=name)
            self.assertAlmostEqual(frames[10, 0, 1], 50, delta=1)

    def test_row_steps_find_a_shifted_row(self):
        difference = np.random.default_rng(2).normal(0, 1e-5, (600, 11, 11))
        difference[300:, 4] += 2e-5
        change = raw_check.row_steps(difference, 300)
        self.assertAlmostEqual(change[3], 20, delta=2)
        self.assertLess(np.abs(np.delete(change, 3)).max(), 3)

    def test_time_scan_recovers_a_planted_eclipse(self):
        rng = np.random.default_rng(3)
        minutes = np.arange(-240, 150, 0.1)
        flux = 1 + 1e-6 * minutes + 300e-6 * raw_check.ef.eclipse_shape(minutes + 30)
        flux += rng.normal(0, 5e-4, len(minutes))
        pixels = 1 + rng.normal(0, 1e-3, (len(minutes), 11, 11))
        for split in (None, 1500):
            model = raw_check.their_model(minutes, pixels, flux, split)
            found = raw_check.time_scan([model])
            self.assertAlmostEqual(found["offsetMin"], -30, delta=5)
            self.assertAlmostEqual(found["depthPpm"], 300, delta=120)


if __name__ == "__main__":
    unittest.main()
