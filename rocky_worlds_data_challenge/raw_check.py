"""Repeat the GJ 3929 b measurement from raw readouts, and trace the 54 minutes.

Three questions, in order:

1. Do the raw detector readouts give the same eclipse time as STScI's images?
2. Do the light curves published by Connors et al. 2026 give their 54 minutes in our
   fit too? If so, the fit is not the cause.
3. If we apply their aperture and cleanup to our images, does the time move?

Questions 2 and 3 read the authors' public results, so they need a copy of
https://github.com/nicholasconnors/erebus.
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from rocky_worlds_data_challenge import eclipse_fit as ef
from rocky_worlds_data_challenge import image_fit, phase1, photometry

# Which of the 47 readouts of each exposure to use. The last is always unreliable.
READOUTS = {"all": (0, 46), "late": (12, 46), "early": (0, 24)}
SPIKE_SIGMA = 5
# The authors' settings: whole pixels around a fixed detector position (row, column).
THEIR_CENTER = (61, 69)
THEIR_RADIUS = 5
THEIR_ANNULUS = (12, 20)
THEIR_TRIM = 500
THEIR_BIN = 4
THEIR_FILES = "connors_et_al_2026/FNPCA joint fits with varied aperture size/*_5_fnpca_joint_*"
SEARCH_MIN = np.arange(-90.0, 31.0)
RAMPS_PER_DAY = (20, 40, 80, 160, 320)


def raw_folder() -> Path:
    return phase1.RAW_DIR / "raw_slopes"


def slopes(readouts: np.ndarray) -> dict[str, np.ndarray]:
    """Turn (exposure, readout, row, column) counts into counts per readout.

    No reference files are used. The dark signal and pixel-to-pixel sensitivity do not
    change during a visit, so they cannot move an eclipse. The steps between readouts
    are cleaned of cosmic rays, then combined with least-squares weights.
    """
    steps = np.diff(readouts.astype(np.float32), axis=1)
    typical = np.median(steps, axis=0)
    sigma = 1.4826 * np.median(np.abs(steps - typical), axis=0)
    spike = np.abs(steps - typical) > SPIKE_SIGMA * np.maximum(sigma, 1)
    steps = np.where(spike, typical, steps)
    frames = {}
    for name, (first, last) in READOUTS.items():
        count = last - first
        k = np.arange(1, count)
        weights = 6 * k * (count - k) / (count * (count**2 - 1))
        frames[name] = np.tensordot(steps[:, first : last - 1], weights.astype(np.float32), (1, 0))
    return frames


def _fetch(job) -> str:
    from astropy.io import fits

    observation, key = job
    name = key.rsplit("/", 1)[1]
    target = raw_folder() / name.replace(".fits", ".npz")
    if not target.exists():
        saved = sorted(photometry.image_folder().glob(f"{observation}_*.npz"))
        row, column = np.load(saved[0])["corner"]
        size = 2 * photometry.HALF_WIDTH + 1
        partial = raw_folder() / (name + ".part")
        try:
            with urllib.request.urlopen(f"{photometry.IMAGE_BUCKET}/{key}", timeout=120) as response:
                with partial.open("wb") as handle:
                    shutil.copyfileobj(response, handle, 1 << 20)
            with fits.open(partial, memmap=True, do_not_scale_image_data=True) as hdul:
                science = hdul["SCI"]
                window = science.data[:, :, row : row + size, column : column + size]
                frames = slopes(window.astype(np.float32) + science.header.get("BZERO", 0))
                table = hdul["INT_TIMES"].data
                first = hdul[0].header["INTSTART"]
                rows = np.searchsorted(table["integration_number"], np.arange(first, first + len(window)))
                frames["start"] = np.array(table["int_start_MJD_UTC"][rows], dtype=float)
        finally:
            partial.unlink(missing_ok=True)
        temporary = raw_folder() / (name + ".tmp.npz")
        np.savez(temporary, **frames)
        temporary.replace(target)
    return target.name


def download_raw() -> None:
    """Stream the raw readouts (33 GB in all) and keep only the star's cutout."""
    raw_folder().mkdir(parents=True, exist_ok=True)
    jobs = []
    for _, _, observation, _ in photometry.OBSERVATIONS:
        prefix = f"jwst/public/{observation[:7]}/{observation}/"
        url = f"{photometry.IMAGE_BUCKET}/?list-type=2&prefix={prefix}"
        with urllib.request.urlopen(url, timeout=60) as response:
            keys = re.findall(r"<Key>([^<]*_mirimage_uncal\.fits)</Key>", response.read().decode())
        jobs += [(observation, key) for key in sorted(keys)]
    with ProcessPoolExecutor(3) as pool:
        for name in pool.map(_fetch, jobs):
            print(f"Reduced: {name}", flush=True)


def _raw_observation(observation: str, version: str):
    """Return times, frames, bad pixels, cutout corner, file edges and UTC starts."""
    images = [np.load(path) for path in sorted(photometry.image_folder().glob(f"{observation}_*_calints.npz"))]
    files = [np.load(path) for path in sorted(raw_folder().glob(f"{observation}_*_uncal.npz"))]
    raw = [part[version] for part in files]
    if [len(part) for part in raw] != [len(part["time"]) for part in images]:
        raise ValueError(f"{observation}: raw files and images do not line up")
    bad = np.concatenate([part["bad"] for part in images]).mean(axis=0) > 0.5
    edges = np.cumsum([0] + [len(part) for part in raw])
    time, start = np.concatenate([p["time"] for p in images]), np.concatenate([p["start"] for p in files])
    return time, np.concatenate(raw), bad, images[0]["corner"], edges, start


def _measure(job) -> photometry.Visit:
    (name, epoch, observation, trimmed), version = job
    time, frames, bad, *_ = _raw_observation(observation, version)
    return photometry.measure(name, epoch, trimmed, time, frames, np.broadcast_to(bad, frames.shape))


def raw_fits() -> list[dict]:
    """Question 1: fit the eclipse in brightness measured from the raw readouts."""
    jobs, labels = [], []
    for version in READOUTS:
        with ProcessPoolExecutor(3) as pool:
            visits = list(pool.map(_measure, [(row, version) for row in photometry.OBSERVATIONS]))
        for method in image_fit.METHODS:
            for radius in (4, 5, 6, 7, 8, 9, 10) if version == "all" else (5,):
                jobs.append((image_fit.to_segments(visits, radius, method), method, radius))
                labels.append(version)
    with ProcessPoolExecutor() as pool:
        return [{"readouts": label, **row} for label, row in zip(labels, pool.map(image_fit._fit_row, jobs))]


def whole_pixel_disk(shape, center, inner, outer) -> np.ndarray:
    """Select whole pixels as the authors' code does (it leaves out the far edge)."""
    rows, columns = np.indices(shape)
    rows, columns = rows - center[0], columns - center[1]
    distance = rows**2 + columns**2
    return (distance >= inner**2) & (distance < outer**2) & (rows < outer) & (columns < outer)


def fill(frames: np.ndarray, bad: np.ndarray) -> np.ndarray:
    """Clean frames as the authors do: interpolate 5-sigma outliers in time, and bad pixels in space."""
    frames = frames.astype(float)
    order = np.arange(len(frames))
    for row, column in np.argwhere(~bad):
        values = frames[:, row, column]
        outlier = np.abs(values - np.median(values)) > 5 * values.std()
        if outlier.any():
            values[outlier] = np.interp(order[outlier], order[~outlier], values[~outlier])
    for row, column in np.argwhere(bad):
        near = np.s_[max(row - 1, 0) : row + 2, max(column - 1, 0) : column + 2]
        frames[:, row, column] = frames[(slice(None), *near)][:, ~bad[near]].mean(axis=1)
    return frames


def star_pixels(frames: np.ndarray, bad: np.ndarray, corner: np.ndarray) -> np.ndarray:
    """Return background-subtracted pixels in the authors' aperture, scaled to a total of 1."""
    center = (THEIR_CENTER[0] - corner[0], THEIR_CENTER[1] - corner[1])
    frames = fill(frames, bad)
    shape, reach = frames.shape[1:], THEIR_RADIUS
    sky = frames[:, whole_pixel_disk(shape, center, *THEIR_ANNULUS)].mean(axis=1)
    disk = whole_pixel_disk(shape, center, 0, reach)
    pixels = np.where(disk, frames - sky[:, None, None], 0)
    window = np.s_[:, center[0] - reach : center[0] + reach + 1, center[1] - reach : center[1] + reach + 1]
    pixels = pixels[window]
    return pixels / np.median(pixels.sum(axis=(1, 2)))


def _bin(values: np.ndarray) -> np.ndarray:
    count = len(values) // THEIR_BIN
    return values[: count * THEIR_BIN].reshape(count, THEIR_BIN, -1).mean(axis=1)


def _normalize(flux: np.ndarray, split: int | None) -> np.ndarray:
    parts = [flux] if split is None else [flux[:split], flux[split:]]
    return np.concatenate([part / np.median(part) for part in parts])


def their_model(minutes: np.ndarray, pixels: np.ndarray, flux: np.ndarray, split: int | None) -> dict:
    """Bin one visit and build the authors' cleanup: five image patterns and a line.

    Their visit 4 has a gap, so each side gets its own patterns, and the second
    side also gets a step and an exponential ramp.
    """
    if split is None:
        columns = [photometry.image_patterns(pixels)]
        columns = [_bin(columns[0])]
        after = None
    else:
        first, second = (_bin(photometry.image_patterns(part)) for part in (pixels[:split], pixels[split:]))
        blank = np.zeros_like
        columns = [np.vstack([first, blank(second)]), np.vstack([blank(first), second])]
        after = np.arange(len(first) + len(second)) >= len(first)
        columns.append(after[:, None].astype(float))
    time = _bin(minutes)[:, 0]
    columns += [np.ones((len(time), 1)), (time - time[0])[:, None]]
    nuisance = np.hstack([column[: len(time)] for column in columns])
    ramps = [None]
    if after is not None:
        days = (time - time[after][0]) / 1440
        ramps = [np.where(after, np.exp(-rate * np.maximum(days, 0)), 0) for rate in RAMPS_PER_DAY]
    return {"minutes": time, "flux": _bin(flux)[:, 0], "nuisance": nuisance, "ramps": ramps}


def time_scan(models: list[dict]) -> dict[str, float]:
    """Fit one shared depth at each eclipse time, with plain white noise as the authors assume."""
    rows = []
    for offset in SEARCH_MIN:
        totals = np.zeros(3)
        for model in models:
            shape = ef.eclipse_shape(model["minutes"] - offset)
            options = []
            for ramp in model["ramps"]:
                matrix = model["nuisance"] if ramp is None else np.column_stack([model["nuisance"], ramp])
                basis, _ = np.linalg.qr(matrix / np.abs(matrix).max(axis=0))
                flux = model["flux"] - basis @ (basis.T @ model["flux"])
                dip = shape - basis @ (basis.T @ shape)
                options.append((dip @ dip, dip @ flux, flux @ flux))
            totals += min(options, key=lambda t: t[2] - max(t[1], 0) ** 2 / t[0])
        rows.append((totals[1] / totals[0], totals[2] - max(totals[1], 0) ** 2 / totals[0], totals[0]))
    depth, misfit, weight = np.array(rows).T
    best = int(misfit.argmin())
    variance = misfit[best] / (sum(len(m["flux"]) for m in models) - sum(m["nuisance"].shape[1] for m in models))
    worse = (misfit - misfit[best]) / variance
    at = {name: int(np.flatnonzero(SEARCH_MIN == value)[0]) for name, value in
          (("Archive", image_fit.ARCHIVE_MIN), ("Paper", image_fit.PAPER_MIN))}
    return {
        "offsetMin": float(SEARCH_MIN[best]),
        "depthPpm": round(1e6 * depth[best]),
        "errorPpm": round(1e6 * float(np.sqrt(variance / weight[best]))),
        **{f"worseAt{name}Time": round(float(worse[index]), 1) for name, index in at.items()},
        "profile": [round(float(value), 1) for value in worse],
    }


def row_steps(difference: np.ndarray, position: int, width: int = 300) -> np.ndarray | None:
    """Return how much each detector row's offset changes across one moment, in ppm a pixel."""
    before, after = difference[max(position - width, 0) : position], difference[position : position + width]
    if min(len(before), len(after)) < 60:
        return None
    disk = whole_pixel_disk((2 * THEIR_RADIUS + 1,) * 2, (THEIR_RADIUS,) * 2, 0, THEIR_RADIUS)
    change = after.mean(axis=0) - before.mean(axis=0)
    return np.array([1e6 * change[row][disk[row]].mean() for row in range(1, 2 * THEIR_RADIUS)])


def compare_with_authors(copy: Path) -> dict:
    """Questions 2 and 3: refit the authors' light curves, then swap in our images."""
    import h5py

    folder = next(copy.glob(THEIR_FILES))
    published = json.loads((folder / "GJ3929b_joint_fit.json").read_text(encoding="utf-8"))["t_sec_offset"]
    theirs, ours, steps, rows = [], [], [], {}
    visits = {}
    for name, epoch, observation, _ in photometry.OBSERVATIONS:
        visits.setdefault((name, epoch), []).append(_raw_observation(observation, "all"))
    for number, ((name, epoch), parts) in enumerate(visits.items()):
        with h5py.File(folder / f"GJ3929b_photometry_{number}.h5") as handle:
            time, flux, shares = (handle[key][:] for key in ("time", "raw_flux", "normalized_frames"))
        our_time = np.concatenate([part[0] for part in parts])
        our_pixels = np.concatenate([star_pixels(*part[1:4]) for part in parts])
        lengths = np.cumsum([0] + [len(part[0]) for part in parts])
        edges = np.concatenate([part[4][:-1] + start for part, start in zip(parts, lengths)])[1:]
        # Their clock marks the start of each exposure in UTC. Ours marks the middle, as
        # seen from the Solar System's center, which is up to 4 minutes different.
        start = np.concatenate([part[5] for part in parts])
        index = np.clip(np.searchsorted(start, time - 1e-6), 0, len(start) - 1)
        if np.abs(start[index] - time).max() > 1e-6:
            raise ValueError(f"{name}: the authors' exposures do not match ours")
        split = None if len(parts) == 1 else int(np.searchsorted(index, lengths[1]))
        minutes = (our_time[index] - ef.FIRST_ECLIPSE_BJD - epoch * ef.PERIOD_DAYS) * 1440
        our_flux = _normalize(our_pixels[index].sum(axis=(1, 2)), split)
        their_pixels = shares * flux[:, None, None] / np.median(flux)
        difference = their_pixels - our_pixels[index]
        for edge in edges:
            position = int(np.searchsorted(index, edge))
            change = row_steps(difference, position)
            if change is None or edge in lengths:
                continue
            quiet = row_steps(difference, position + 300) if position + 600 <= len(index) else None
            steps.append(
                {
                    "id": name,
                    "exposure": int(edge),
                    "rowStepsPpmPerPixel": [round(float(value), 1) for value in change],
                    "largest": round(float(np.abs(change).max()), 1),
                    "largestMidFile": None if quiet is None else round(float(np.abs(quiet).max()), 1),
                }
            )
        moves = np.array([row["rowStepsPpmPerPixel"] for row in steps if row["id"] == name])
        worst = int(np.abs(moves).max(axis=0).argmax()) + 1
        across = whole_pixel_disk((2 * THEIR_RADIUS + 1,) * 2, (THEIR_RADIUS,) * 2, 0, THEIR_RADIUS)[worst]
        size = 60
        count = len(index) // size
        series = 1e6 * difference[: count * size, worst][:, across].mean(axis=1).reshape(count, size).mean(axis=1)
        rows[name] = {
            "detectorRow": THEIR_CENTER[0] - THEIR_RADIUS + worst,
            "exposure": [int(value) for value in index[size // 2 : count * size : size]],
            "ppmPerPixel": [round(float(value), 1) for value in series - np.median(series)],
            "fileEnds": [int(edge) for edge in edges],
        }
        keep = np.s_[THEIR_TRIM:]
        late = None if split is None else split - THEIR_TRIM
        theirs.append(their_model(minutes[keep], shares[keep], flux[keep], late))
        ours.append(their_model(minutes[keep], our_pixels[index][keep], our_flux[keep], late))
    return {
        "source": "https://github.com/nicholasconnors/erebus",
        "publishedOffsetMin": round(published["nominal_value"] * 1440, 1),
        "searchMin": [float(value) for value in SEARCH_MIN],
        "theirLightCurves": time_scan(theirs),
        "ourImagesTheirRecipe": time_scan(ours),
        "fileBoundaries": steps,
        "worstRows": rows,
    }


def write_raw_check(authors_copy: Path | None) -> Path:
    """Run the raw-readout fits, and the comparison when a copy of the authors' results is given."""
    result = {"target": "GJ 3929 b", "fits": raw_fits()}
    if authors_copy:
        result["authors"] = compare_with_authors(authors_copy)
        write_figure(result["authors"], phase1.PROJECT_ROOT / "docs" / "figures" / "gj3929b-raw-check.png")
    for row in result["fits"]:
        row.pop("profile")
    path = phase1.REPORTS_DIR / "gj3929b_raw_check.json"
    path.write_text(json.dumps(result, allow_nan=False, indent=1) + "\n", encoding="utf-8")
    return path


def write_figure(authors: dict, path: Path) -> None:
    """Plot the time scans before and after the swap, and the steps at file boundaries."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, blue, orange = "#191919", "#666666", "#257de0", "#f47230"
    plt.rcParams.update({"font.size": 11, "text.color": ink, "axes.edgecolor": muted})
    figure, (left, right) = plt.subplots(1, 2, figsize=(12, 4.8))
    for key, color, label in (
        ("theirLightCurves", orange, "Their images"),
        ("ourImagesTheirRecipe", blue, "Our images, same recipe"),
    ):
        left.plot(authors["searchMin"], authors[key]["profile"], color=color, lw=2, label=label)
    left.axvline(image_fit.PAPER_MIN, color=muted, lw=1, ls="--")
    left.axvline(image_fit.ARCHIVE_MIN, color=muted, lw=1, ls="--")
    top = max(authors["ourImagesTheirRecipe"]["profile"]) * 1.25
    left.text(image_fit.PAPER_MIN + 1.5, top * 0.98, "54 min early", va="top", color=muted, fontsize=10)
    left.text(image_fit.ARCHIVE_MIN + 1.5, top * 0.98, "14 min early", va="top", color=muted, fontsize=10)
    left.set(
        xlim=(-90, 30), ylim=(0, top),
        xlabel="Eclipse time (minutes from a circular orbit)",
        ylabel="How much worse the fit is (\u0394\u03c7\u00b2)",
        title="Swapping the images moves the eclipse",
    )
    left.text(-88, authors["theirLightCurves"]["profile"][0] + 1.5, "Their images", color=ink)
    left.text(-88, authors["ourImagesTheirRecipe"]["profile"][0] + 1.5, "Our images, same recipe", color=ink)
    gap = 90
    names = ("ecl003", "ecl004")
    for number, name in enumerate(names):
        row = authors["worstRows"][name]
        lift = (len(names) - 1 - number) * gap
        exposure = np.array(row["exposure"])
        pieces = np.searchsorted(row["fileEnds"], exposure, side="right")
        for piece in np.unique(pieces):
            inside = pieces == piece
            right.plot(exposure[inside], np.array(row["ppmPerPixel"])[inside] + lift, "o-", ms=3, lw=1.5, color=orange)
        for end in row["fileEnds"]:
            if exposure[0] < end < exposure[-1]:
                right.plot([end, end], [lift - 32, lift + 32], color=muted, lw=1, ls="--")
        right.text(0, lift + 38, f"Visit {name[-1]}, detector row {row['detectorRow']}", color=ink)
    right.plot([4450, 4450], [gap - 10, gap + 10], color=ink, lw=2)
    right.text(4500, gap, "20 ppm\na pixel", va="center", fontsize=10)
    right.set(yticks=[], xlim=(-50, 5000), ylim=(-45, gap + 55), xlabel="Exposure number", title="Their images minus ours: one row jumps at file ends")
    right.spines["left"].set_visible(False)
    for axis in (left, right):
        axis.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)
