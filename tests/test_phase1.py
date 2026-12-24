"""Ingestion tests. All numbers here are made up to exercise file handling."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import h5py
import numpy as np
from astropy.table import Table

from rocky_worlds_data_challenge import phase1, summary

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
            "REPORTS_DIR": self.root / "reports",
            "INVENTORY_PATH": self.raw / "inventory.csv",
        }.items():
            patcher = mock.patch.object(phase1, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_h5(self, target):
        with h5py.File(target, "w") as handle:
            # Same layout as MAST: one time axis, and fluxes shaped (visit, time).
            handle["time"] = TIME
            handle["time"].attrs["units"] = np.bytes_("BJD_TDB")
            handle["rawFlux"] = FLUX[None]
            handle["rawFluxErr"] = ERR[None]
            handle["cleanedFlux"] = FLUX[None] / 2

    def test_hdf5_uses_raw_flux(self):
        path = self.raw / "a_lc.h5"
        self.write_h5(path)
        summary = phase1.validation_summary(path)
        self.assertEqual(summary["rows"], 50)
        self.assertEqual(summary["ranges"]["flux"]["max"], 2.0)
        self.assertEqual(summary["units"]["time"], "BJD_TDB")
        self.assertEqual(summary["issues"], [])

    def test_validation_reports_missing_values_and_gaps(self):
        path = self.raw / "a.csv"
        path.write_text("time,flux,flux_err\n1,1,1\n2,,1\n3,1,1\n50,1,1\n")
        self.assertEqual(
            phase1.validation_summary(path)["issues"],
            ["flux: 1 missing values", "time column contains 1 gap(s) over 10x the cadence"],
        )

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
        # A light curve and a catalog for 7 eclipses, plus one combined catalog.
        self.assertEqual(urlopen.call_count, 15)
        self.assertEqual(len(phase1.find_raw_data_files()), 15)
        self.assertEqual(len(phase1.find_photometry_files()), 7)

    def test_failed_mast_download_leaves_nothing(self):
        with mock.patch.object(phase1.urllib.request, "urlopen", side_effect=OSError("down")):
            with self.assertRaises(RuntimeError):
                phase1.run_mast_download()
        self.assertEqual([p for p in self.raw.rglob("*") if p.is_file()], [])

    def test_summary_keeps_eclipse_and_removes_flare(self):
        hours = np.arange(0, 6, 0.01)
        eclipse = np.where((hours > 2) & (hours < 3), 1.0, 1.0001)
        flare = np.where(hours > 4, 0.001, 0.0)
        noise_model = np.full(hours.size, np.nan)
        noise_model[50:] = 1.0  # the archive leaves the discarded start blank
        folder = self.raw / "mast"
        folder.mkdir()
        for observation in phase1.MAST_LIGHT_CURVES:
            stem = str(folder / phase1.mast_url(*observation, "").rsplit("/", 1)[1])
            with h5py.File(stem.replace("_.h5", "_lc.h5"), "w") as handle:
                handle.attrs["PLANET"] = np.bytes_(observation[0])
                handle.attrs["STAR"] = np.bytes_("star")
                handle["time"] = 100 + hours / 24
                handle["rawFlux"] = (eclipse + flare)[None]
                handle["cleanedFlux"] = ((eclipse + flare) * noise_model)[None]
                handle["fullModel"] = ((eclipse + flare) * noise_model)[None]
                handle["astroModel"] = ((eclipse + flare) * noise_model)[None]
                handle["eclipseModel"] = (eclipse * noise_model)[None]
            with h5py.File(stem.replace("_.h5", "_eclipse-cat.h5"), "w") as handle:
                handle["eclipseDepth"] = [100.0]
                handle["eclipseDepthError"] = [10.0]
        for fit in phase1.MAST_COMBINED_FITS:
            with h5py.File(folder / phase1.mast_url(*fit, "eclipse-cat").rsplit("/", 1)[1], "w") as handle:
                handle["sharedDepth"] = 90.0
                handle["sharedDepthError"] = 5.0
                handle["visit"] = [1, 2, 3, 4]

        targets = json.loads(summary.write_dashboard_summary().read_text())["targets"]
        self.assertEqual([len(target["eclipses"]) for target in targets], [4, 3])
        self.assertEqual(targets[0]["combinedDepth"], {"ppm": 90.0, "errorPpm": 5.0, "eclipseCount": 4})
        result = targets[0]["eclipses"][0]
        self.assertEqual(result["otherSignalPpm"], 1000)
        self.assertEqual(result["fittedIntegrations"], 550)
        self.assertEqual(result["publishedDepth"], {"ppm": 100.0, "errorPpm": 10.0})
        self.assertGreaterEqual(result["bins"][0]["hours"], 0.5)
        self.assertAlmostEqual(result["bins"][-1]["fluxPpm"], 100.0)
        self.assertAlmostEqual(min(b["fluxPpm"] for b in result["bins"]), 0.0)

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
