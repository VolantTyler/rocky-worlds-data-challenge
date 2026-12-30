"""Summarize the MAST files for the dashboard.

Published depths are copied from the Rocky Worlds team's catalogs. This project's
own depths come from its reports. An eclipse the archive has not published yet is
shown with this project's own numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

from rocky_worlds_data_challenge import phase1

BIN_MINUTES = 15
PPM = 1e6
# Our own measurements, best first.
OWN_REPORTS = {
    "GJ3929b": ("gj3929b_image_fit.json", "gj3929b_eclipse_fit.json"),
    "LHS1140b": ("lhs1140b_image_fit.json",),
}


def _mast_file(observation: tuple[str, str, str], product: str) -> Path:
    path = phase1.RAW_DIR / "mast" / phase1.mast_url(*observation, product).rsplit("/", 1)[1]
    if not path.exists():
        raise FileNotFoundError(path.name)
    return path


def _depth(handle, field: str) -> dict[str, float]:
    return {
        "ppm": round(float(handle[field][...].ravel()[0]), 1),
        "errorPpm": round(float(handle[f"{field}Error"][...].ravel()[0]), 1),
    }


def bin_light_curve(hours, flux, model) -> list[dict[str, float]]:
    """Average flux and model into fixed time bins, dropping bins under half full."""
    import numpy as np

    good = np.isfinite(flux) & np.isfinite(model)
    index = (hours // (BIN_MINUTES / 60)).astype(int)
    full = BIN_MINUTES / 60 / np.median(np.diff(hours))
    bins = []
    for number in np.unique(index[good]):
        here = good & (index == number)
        if here.sum() < full / 2:
            continue
        bins.append(
            {
                "hours": round(float(hours[here].mean()), 3),
                "fluxPpm": round(float((flux[here].mean() - 1) * PPM), 1),
                "errorPpm": round(float(flux[here].std(ddof=1) / here.sum() ** 0.5 * PPM), 1),
                "modelPpm": round(float((model[here].mean() - 1) * PPM), 1),
            }
        )
    return bins


def summarize_eclipse(observation: tuple[str, str, str]) -> dict[str, object]:
    """Combine one light curve with its published depth."""
    import h5py
    import numpy as np

    with h5py.File(_mast_file(observation, "lc"), "r") as handle:
        time = handle["time"][...]
        raw, astro, full, cleaned = (
            handle[name][0] for name in ("rawFlux", "astroModel", "fullModel", "cleanedFlux")
        )
        # Newer files separate the eclipse from other signals, such as stellar flares.
        eclipse = handle["eclipseModel"][0] if "eclipseModel" in handle else astro
    with h5py.File(_mast_file(observation, "eclipse-cat"), "r") as handle:
        depth = _depth(handle, "eclipseDepth")

    hours = (time - time[0]) * 24
    # MAST's recipe for removing everything but the planet's eclipse.
    eclipse_only = cleaned - astro + eclipse
    return {
        "id": observation[1],
        "version": observation[2],
        "startBjdTdb": round(float(time[0]), 5),
        "durationHours": round(float(hours[-1]), 2),
        "cadenceSeconds": round(float(np.median(np.diff(time)) * 86400), 2),
        "integrations": len(time),
        "missingIntegrations": int((~np.isfinite(raw)).sum()),
        "fittedIntegrations": int((np.isfinite(raw) & np.isfinite(full)).sum()),
        "scatterPpm": round(float(np.nanstd(raw - full) * PPM)),
        "otherSignalPpm": round(float(np.nanmax(np.abs(astro - eclipse)) * PPM)),
        "publishedDepth": depth,
        "bins": bin_light_curve(hours, eclipse_only, eclipse),
    }


def build_dashboard_summary() -> dict[str, object]:
    """Summarize every downloaded target."""
    import h5py

    targets: dict[str, dict[str, object]] = {}
    for observation in phase1.MAST_LIGHT_CURVES:
        with h5py.File(_mast_file(observation, "lc"), "r") as handle:
            name, star = (phase1._as_text(handle.attrs[key]) for key in ("PLANET", "STAR"))
        target = targets.setdefault(
            observation[0],
            {"id": observation[0].lower(), "name": name, "hostStar": star, "combinedDepth": None, "ownDepth": None, "eclipses": []},
        )
        target["eclipses"].append(summarize_eclipse(observation))

    for fit in phase1.MAST_COMBINED_FITS:
        with h5py.File(_mast_file(fit, "eclipse-cat"), "r") as handle:
            targets[fit[0]]["combinedDepth"] = {
                **_depth(handle, "sharedDepth"),
                "eclipseCount": len(handle["visit"]),
            }

    for target, names in OWN_REPORTS.items():
        path = next((p for p in (phase1.REPORTS_DIR / name for name in names) if p.exists()), None)
        if not path:
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        main = report["main"]
        targets[target]["ownDepth"] = {
            "ppm": main["depthPpm"],
            "errorPpm": max(main["minusPpm"], main["plusPpm"]),
        }
        published = {eclipse["id"] for eclipse in targets[target]["eclipses"]}
        targets[target]["eclipses"] += [
            eclipse for eclipse in report.get("unpublishedEclipses", []) if eclipse["id"] not in published
        ]

    return {
        "source": "https://archive.stsci.edu/hlsp/rocky-worlds",
        "instrument": "JWST / MIRI F1500W (15 μm)",
        "binMinutes": BIN_MINUTES,
        "targets": list(targets.values()),
    }


def write_dashboard_summary() -> Path:
    """Write the summary the dashboard imports."""
    path = phase1.PROJECT_ROOT / "dashboard" / "src" / "data" / "rockyWorldsSummary.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build_dashboard_summary(), indent=2, ensure_ascii=False, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path
