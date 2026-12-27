"""Measure a star's brightness from the public JWST images.

Starts from STScI's calibrated frames (``calints``), so the conversion of detector
readouts to images is the standard pipeline's. Everything after that is ours: bad
pixels, background, position and aperture sums.
"""

from __future__ import annotations

import re
import shutil
import urllib.request
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rocky_worlds_data_challenge import phase1

# STScI's public mirror of the MAST archive on Amazon S3.
IMAGE_BUCKET = "https://stpubdata.s3.us-east-1.amazonaws.com"
# GJ 3929 b. Other targets pass their own list.
OBSERVATIONS = (
    # (visit, epoch, JWST observation, trim the settling time at the start)
    ("ecl001", 0, "jw09235001001", True),
    ("ecl002", 9, "jw09235002001", True),
    ("ecl003", 79, "jw09235003001", True),
    ("ecl004", 83, "jw09235004001", True),
    ("ecl004", 83, "jw09235005001", False),
)
HALF_WIDTH = 22
RADII = (3, 4, 5, 6, 7, 8, 9, 10)
ANNULUS = (12, 20)
DO_NOT_USE = 1


def image_folder() -> Path:
    return phase1.RAW_DIR / "images"


def list_images(observation: str) -> list[str]:
    """List the science image files of one observation, in time order."""
    prefix = f"jwst/public/{observation[:7]}/{observation}/"
    url = f"{IMAGE_BUCKET}/?list-type=2&prefix={prefix}"
    with urllib.request.urlopen(url, timeout=60) as response:
        listing = response.read().decode()
    return sorted(re.findall(r"<Key>([^<]*_mirimage_calints\.fits)</Key>", listing))


def cut_out(path: Path) -> dict[str, np.ndarray]:
    """Return times and frames around the star from one image file."""
    from astropy.io import fits

    with fits.open(path, memmap=False) as hdul:
        science, quality = hdul["SCI"].data, hdul["DQ"].data
        table = hdul["INT_TIMES"].data
        first = hdul[0].header["INTSTART"]
        rows = np.searchsorted(table["integration_number"], np.arange(first, first + len(science)))
        # The images count from the MJD zero point; the light curves use full Julian dates.
        time = np.array(table["int_mid_BJD_TDB"][rows], dtype=float) + 2400000.5
    # Smooth over 3x3 pixels so a single hot pixel is not taken for the star.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # some pixels are always blank
        typical = np.nan_to_num(np.nanmedian(science[::20], axis=0))
    blocks = np.lib.stride_tricks.sliding_window_view(typical, (3, 3)).sum(axis=(2, 3))
    row, column = (int(i) + 1 for i in np.unravel_index(blocks.argmax(), blocks.shape))
    window = np.s_[:, row - HALF_WIDTH : row + HALF_WIDTH + 1, column - HALF_WIDTH : column + HALF_WIDTH + 1]
    return {
        "time": time,
        "frames": science[window].astype(np.float32),
        "bad": (quality[window] & DO_NOT_USE) > 0,
        "corner": np.array([row - HALF_WIDTH, column - HALF_WIDTH]),
    }


def _fetch(key: str) -> str:
    folder = image_folder()
    name = key.rsplit("/", 1)[1]
    target = folder / name.replace(".fits", ".npz")
    if not target.exists():
        partial = folder / (name + ".part")
        try:
            with urllib.request.urlopen(f"{IMAGE_BUCKET}/{key}", timeout=120) as response:
                with partial.open("wb") as handle:
                    shutil.copyfileobj(response, handle, 1 << 20)
            cutout = cut_out(partial)
        finally:
            partial.unlink(missing_ok=True)
        temporary = folder / (name + ".tmp.npz")
        np.savez(temporary, **cutout)
        temporary.replace(target)
    return target.name


def download_images(observations=OBSERVATIONS) -> None:
    """Download each image file (6.5 GB for GJ 3929 b) and keep only the star's cutout."""
    image_folder().mkdir(parents=True, exist_ok=True)
    keys = [key for _, _, observation, _ in observations for key in list_images(observation)]
    with ProcessPoolExecutor(3) as pool:
        for name in pool.map(_fetch, keys):
            print(f"Cut out: {name}", flush=True)


@dataclass
class Visit:
    """Brightness and image measurements for one unbroken observation."""

    name: str
    epoch: int
    trimmed: bool
    time: np.ndarray
    fluxes: dict[int, np.ndarray]  # aperture radius in pixels -> flux
    detector: np.ndarray  # position x, y and width x, y
    patterns: dict[int, np.ndarray]  # aperture radius -> strongest image patterns over time
    repaired: float  # share of aperture pixels that were replaced


def aperture_weights(shape: tuple[int, int], center: tuple[float, float], radius: float) -> np.ndarray:
    """Return the share of each pixel inside a circle, by sampling 20x20 points a pixel."""
    steps = (np.arange(20) + 0.5) / 20 - 0.5
    y = np.arange(shape[0])[:, None] + steps - center[0]
    x = np.arange(shape[1])[:, None] + steps - center[1]
    inside = (y**2)[:, None, :, None] + (x**2)[None, :, None, :] <= radius**2
    return inside.mean(axis=(2, 3))


def repair(frames: np.ndarray, bad: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Replace flagged pixels and brief spikes with that pixel's local median in time."""
    from scipy.ndimage import median_filter

    broken = bad | ~np.isfinite(frames)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # some pixels are always blank
        typical = np.nanmedian(np.where(broken, np.nan, frames), axis=0)
    filled = np.where(broken, np.nan_to_num(typical), frames)
    smooth = median_filter(filled, size=(21, 1, 1), mode="nearest")
    residual = filled - smooth
    sigma = 1.4826 * np.median(np.abs(residual), axis=0)
    broken |= np.abs(residual) > 5 * np.maximum(sigma, 1e-12)
    return np.where(broken, smooth, frames), broken


def image_patterns(frames: np.ndarray, count: int = 5) -> np.ndarray:
    """Return the strongest pixel patterns over time (FN-PCA, Connors et al. 2025).

    Each frame is divided by its own total first, so the patterns describe how light
    moves between pixels and cannot contain a change in total brightness.
    """
    pixels = frames.reshape(len(frames), -1)
    pixels = pixels / pixels.sum(axis=1, keepdims=True)
    left, strength, _ = np.linalg.svd(pixels - pixels.mean(axis=0), full_matrices=False)
    return left[:, :count] * strength[:count]


def measure(name: str, epoch: int, trimmed: bool, time, frames, bad) -> Visit:
    """Turn cutout frames into brightness, position, width and image patterns."""
    frames, broken = repair(frames.astype(float), bad)
    rows, columns = np.indices(frames.shape[1:])
    typical = np.median(frames, axis=0)
    typical = typical - np.median(typical)
    middle = HALF_WIDTH
    near = np.hypot(rows - middle, columns - middle) <= 5
    center = tuple((typical[near] * axis[near]).sum() / typical[near].sum() for axis in (rows, columns))
    distance = np.hypot(rows - center[0], columns - center[1])

    ring = (distance >= ANNULUS[0]) & (distance <= ANNULUS[1]) & (broken.mean(axis=0) < 0.5)
    sky = frames[:, ring]
    level = np.median(sky, axis=1, keepdims=True)
    spread = 1.4826 * np.median(np.abs(sky - level), axis=1, keepdims=True)
    background = np.nanmean(np.where(np.abs(sky - level) < 4 * spread, sky, np.nan), axis=1)
    clean = frames - background[:, None, None]

    core = distance <= 5
    weight = clean[:, core]
    total = weight.sum(axis=1)
    x, y = columns[core], rows[core]
    mean_x, mean_y = (weight @ x) / total, (weight @ y) / total
    wide_x = np.sqrt((weight * (x - mean_x[:, None]) ** 2).sum(axis=1) / total)
    wide_y = np.sqrt((weight * (y - mean_y[:, None]) ** 2).sum(axis=1) / total)

    fluxes, patterns = {}, {}
    for radius in RADII:
        weights = aperture_weights(clean.shape[1:], center, radius)
        used = weights > 0
        fluxes[radius] = clean[:, used] @ weights[used]
        patterns[radius] = image_patterns(clean[:, distance <= radius])
    return Visit(
        name, epoch, trimmed, time, fluxes,
        np.column_stack([mean_x, mean_y, wide_x, wide_y]), patterns, float(broken[:, core].mean()),
    )


def _measure_observation(job) -> Visit:
    name, epoch, observation, trimmed = job
    files = sorted(image_folder().glob(f"{observation}_*_calints.npz"))
    if not files:
        raise FileNotFoundError(f"{observation} images")
    parts = [np.load(path) for path in files]
    if len({tuple(part["corner"]) for part in parts}) > 1:
        raise ValueError(f"{observation}: the star's cutout moved between files")
    time, frames, bad = (np.concatenate([part[key] for part in parts]) for key in ("time", "frames", "bad"))
    return measure(name, epoch, trimmed, time, frames, bad)


def measure_all(observations=OBSERVATIONS) -> list[Visit]:
    """Measure every observation from its saved cutouts."""
    with ProcessPoolExecutor(3) as pool:
        return list(pool.map(_measure_observation, observations))
