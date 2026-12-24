"""Ingestion tests. All numbers here are made up to exercise file handling."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import h5py
import numpy as np
from astropy.table import Table

from rocky_worlds_data_challenge import phase1

TIME = np.linspace(100.0, 100.1, 50)
FLUX = np.full(50, 2.0)
ERR = np.full(50, 0.01)


class Phase1Test(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.raw = self.root / "raw"
        self.raw.mkdir()
        for name, value in {
            "PROJECT_ROOT": self.root,
            "RAW_DIR": self.raw,
            "INVENTORY_PATH": self.raw / "inventory.csv",
        }.items():
            patcher = mock.patch.object(phase1, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_h5(self, target):
        with h5py.File(target, "w") as handle:
            handle["time"] = TIME
            handle["rawFlux"] = FLUX
            handle["rawFluxErr"] = ERR
            handle["cleanedFlux"] = FLUX / 2

    def test_hdf5_uses_raw_flux(self):
        path = self.raw / "a_lc.h5"
        self.write_h5(path)
        summary = phase1.validation_summary(path)
        self.assertEqual(summary["rows"], 50)
        self.assertEqual(summary["ranges"]["flux"]["max"], 2.0)
        self.assertEqual(summary["issues"], [])

    def test_big_endian_fits(self):
        path = self.raw / "a.fits"
        Table({"time": TIME, "flux": FLUX, "flux_err": ERR}).write(path)
        self.assertTrue(phase1.load_photometry(path)["flux"].dtype.isnative)
        self.assertEqual(phase1.validation_summary(path)["issues"], [])

    def test_mast_download_then_skip(self):
        buffer = io.BytesIO()
        self.write_h5(buffer)
        with mock.patch.object(
            phase1.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(buffer.getvalue())
        ) as urlopen:
            phase1.run_mast_download()
            phase1.run_mast_download()
        self.assertEqual(urlopen.call_count, 7)
        self.assertEqual(len(phase1.find_raw_data_files()), 7)

    def test_failed_mast_download_leaves_nothing(self):
        with mock.patch.object(phase1.urllib.request, "urlopen", side_effect=OSError("down")):
            with self.assertRaises(RuntimeError):
                phase1.run_mast_download()
        self.assertEqual([p for p in self.raw.rglob("*") if p.is_file()], [])

    def test_kaggle_zip_is_unpacked(self):
        with zipfile.ZipFile(self.raw / "slug.zip", "w") as bundle:
            bundle.writestr("a.csv", "time,flux\n1,2\n")
        with (
            mock.patch.object(phase1, "kaggle_command", return_value="kaggle"),
            mock.patch.object(phase1.subprocess, "run"),
        ):
            phase1.run_kaggle_download("slug")
        self.assertEqual([p.name for p in phase1.find_raw_data_files()], ["a.csv"])


if __name__ == "__main__":
    unittest.main()
