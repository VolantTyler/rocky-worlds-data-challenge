"""Measure the eclipse depth of GJ 3929 b from the uncorrected JWST fluxes.

The fit uses only ``time``, ``rawFlux`` and the star's position and width on the
detector. It never reads the Rocky Worlds team's noise model, eclipse model or
corrected flux. The photometry itself is theirs, so this checks the noise
correction and the fit, not the step from images to fluxes.

Each visit is modeled as a baseline plus an eclipse. For a trial eclipse time and
ramp timescale the model is linear, so the baseline is solved exactly. Depth and
time are then mapped on a grid and shared by all visits.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np

from rocky_worlds_data_challenge import phase1

PPM = 1e6
TARGET = "GJ3929b"

# Transit time from Kemmer et al. 2022; geometry is rounded from Kemmer et al. and
# Beard et al. 2022. The period is the one in the MAST four-eclipse catalog.
PERIOD_DAYS = 2.6162643243
TRANSIT_BJD = 2459320.05808
RADIUS_RATIO = 0.0325
SCALED_AXIS = 17.2
IMPACT = 0.45

# Eclipse expected half an orbit after transit. The first visit is orbit 590.
FIRST_ECLIPSE_BJD = TRANSIT_BJD + 590.5 * PERIOD_DAYS
# Published fits put the eclipse 14 to 54 minutes early, so search well past both.
OFFSETS_MIN = np.arange(-80.0, 80.5, 1.0)
DEPTHS_PPM = np.arange(-400.0, 804.0, 4.0)
RAMP_HOURS = np.geomspace(0.05, 3.0, 16)
GAP_HOURS = 0.1


@dataclass(frozen=True)
class Recipe:
    """One way to correct the noise. The defaults are the main analysis."""

    ramp: str = "exponential"  # linear, quadratic, cubic, exponential
    trim_hours: float = 0.75  # settling time dropped from the start of each visit
    detector_terms: bool = True  # follow the star's position and width
    offsets_min: tuple[float, ...] = field(default=tuple(OFFSETS_MIN), repr=False)


@dataclass
class Segment:
    """An unbroken run of exposures within one visit."""

    name: str
    epoch: int
    time: np.ndarray
    flux: np.ndarray
    detector: np.ndarray
    trimmed: bool


def eclipse_shape(minutes_from_middle: np.ndarray) -> np.ndarray:
    """Return the planet's visible fraction: 1 outside the eclipse, 0 behind the star."""
    phase = 2 * np.pi * minutes_from_middle / (PERIOD_DAYS * 1440)
    distance = np.hypot(SCALED_AXIS * np.sin(phase), IMPACT * np.cos(phase))
    # The planet is tiny next to the star, so treat the star's edge as straight.
    edge = np.clip((distance - 1) / RADIUS_RATIO, -1, 1)
    hidden = (np.arccos(edge) - edge * np.sqrt(1 - edge**2)) / np.pi
    return 1 - hidden


def _keep(flux: np.ndarray, detector: np.ndarray) -> np.ndarray:
    """Drop missing values and points over 4 sigma from a running median."""
    good = np.isfinite(flux) & np.isfinite(detector).all(axis=1)
    for column in (flux, *detector.T):
        values = np.where(good, column, np.nanmedian(column[good]))
        padded = np.pad(values, 25, mode="reflect")
        middle = np.median(np.lib.stride_tricks.sliding_window_view(padded, 51), axis=1)
        residual = values - middle
        sigma = 1.4826 * np.median(np.abs(residual[good] - np.median(residual[good])))
        good &= np.abs(residual) < 4 * sigma
    return good


def load_segments(folder: Path | None = None) -> list[Segment]:
    """Load every GJ 3929 b visit, split where the observation paused."""
    import h5py

    folder = folder or phase1.RAW_DIR / "mast"
    segments = []
    for observation in phase1.MAST_LIGHT_CURVES:
        if observation[0] != TARGET:
            continue
        path = folder / phase1.mast_url(*observation, "lc").rsplit("/", 1)[1]
        with h5py.File(path, "r") as handle:
            time = handle["time"][...]
            flux = handle["rawFlux"][0]
            detector = np.column_stack(
                [handle[f"centroid_{name}"][0] for name in ("x", "y", "sx", "sy")]
            )
        epoch = round((time.mean() - FIRST_ECLIPSE_BJD) / PERIOD_DAYS)
        starts = np.r_[0, np.flatnonzero(np.diff(time) * 24 > GAP_HOURS) + 1, len(time)]
        good = _keep(flux, detector)
        for begin, end in zip(starts[:-1], starts[1:]):
            part = np.arange(begin, end)[good[begin:end]]
            segments.append(
                Segment(
                    name=observation[1],
                    epoch=epoch,
                    time=time[part],
                    flux=flux[part],
                    detector=detector[part],
                    # After a short pause the detector has already settled.
                    trimmed=begin == 0,
                )
            )
    return segments


def _baseline(segment: Segment, recipe: Recipe, keep: np.ndarray, ramp_hours: float) -> np.ndarray:
    hours = (segment.time - segment.time[0])[keep] * 24
    x = 2 * (hours - hours[0]) / np.ptp(hours) - 1
    columns = [np.ones_like(x), x]
    if recipe.ramp in ("quadratic", "cubic"):
        columns.append(x**2)
    if recipe.ramp == "cubic":
        columns.append(x**3)
    if recipe.ramp == "exponential":
        columns.append(np.exp(-(hours - hours[0]) / ramp_hours))
    if recipe.detector_terms:
        detector = segment.detector[keep]
        columns.extend(((detector - detector.mean(axis=0)) / detector.std(axis=0)).T)
    return np.linalg.qr(np.column_stack(columns))[0]


def noise_inflation(residual: np.ndarray, cadence_minutes: float) -> float:
    """Return how far averaged residuals exceed pure white noise, at 5 to 35 minutes."""
    worst = 1.0
    for minutes in range(5, 36, 5):
        size = round(minutes / cadence_minutes)
        count = len(residual) // size
        if count < 5:
            continue
        means = residual[: count * size].reshape(count, size).mean(axis=1)
        worst = max(worst, means.std(ddof=1) / (residual.std() / size**0.5))
    return float(worst)


def segment_likelihood(segment: Segment, recipe: Recipe) -> dict[str, object]:
    """Map ln(likelihood) over eclipse time and depth for one segment."""
    keep = np.ones(len(segment.time), bool)
    if segment.trimmed:
        keep = (segment.time - segment.time[0]) * 24 >= recipe.trim_hours
    flux = segment.flux[keep] / np.median(segment.flux[keep]) - 1
    middle = FIRST_ECLIPSE_BJD + segment.epoch * PERIOD_DAYS
    minutes = (segment.time[keep] - middle) * 1440
    shapes = np.column_stack([eclipse_shape(minutes - offset) for offset in recipe.offsets_min])

    ramps = RAMP_HOURS if recipe.ramp == "exponential" else RAMP_HOURS[:1]
    fits = []
    for ramp_hours in ramps:
        q = _baseline(segment, recipe, keep, ramp_hours)
        y = flux - q @ (q.T @ flux)
        s = shapes - q @ (q.T @ shapes)
        fits.append((q, y, s, (s * s).sum(axis=0), s.T @ y, y @ y))

    # Noise level from the best model of this segment, then widened for slow noise.
    chi = np.array([yy - np.where(ss > 1e-9, sy**2 / np.maximum(ss, 1e-9), 0) for *_, ss, sy, yy in fits])
    ramp_index, time_index = np.unravel_index(chi.argmin(), chi.shape)
    q, y, s, ss, sy, _ = fits[ramp_index]
    residual = y - s[:, time_index] * sy[time_index] / ss[time_index]
    free = q.shape[1] + 2 + (recipe.ramp == "exponential")
    white = float((residual @ residual / (len(residual) - free)) ** 0.5)
    inflation = noise_inflation(residual, float(np.median(np.diff(minutes))))
    variance = (white * inflation) ** 2

    depth = DEPTHS_PPM / PPM
    log_like = np.full((len(recipe.offsets_min), len(depth)), -np.inf)
    for *_, ss, sy, yy in fits:
        chi2 = yy - 2 * sy[:, None] * depth + ss[:, None] * depth**2
        log_like = np.logaddexp(log_like, -0.5 * chi2 / variance)
    return {
        "logLike": log_like - np.log(len(fits)),
        "whitePpm": white * PPM,
        "inflation": inflation,
        "points": int(keep.sum()),
        "bic": float(len(residual) * np.log(chi.min() / len(residual)) + free * np.log(len(residual))),
    }


def summarize(log_like: np.ndarray, offsets_min) -> dict[str, float]:
    """Turn a time-depth map into a median and 68% range for each."""
    weight = np.exp(log_like - log_like.max())

    def quantiles(grid, density):
        if len(grid) == 1:
            return [float(grid[0])] * 3
        # Each grid value stands for the middle of its step.
        total = (np.cumsum(density) - density / 2) / density.sum()
        return [float(np.interp(p, total, grid)) for p in (0.16, 0.5, 0.84)]

    low, mid, high = quantiles(DEPTHS_PPM, weight.sum(axis=0))
    t_low, t_mid, t_high = quantiles(np.asarray(offsets_min), weight.sum(axis=1))
    return {
        "depthPpm": round(mid, 1),
        "minusPpm": round(mid - low, 1),
        "plusPpm": round(high - mid, 1),
        "offsetMin": round(t_mid, 1),
        "offsetMinusMin": round(t_mid - t_low, 1),
        "offsetPlusMin": round(t_high - t_mid, 1),
    }


def fit(segments: list[Segment], recipe: Recipe = Recipe()) -> dict[str, object]:
    """Fit one shared depth and eclipse time to the given segments."""
    parts = [segment_likelihood(segment, recipe) for segment in segments]
    total = sum(part["logLike"] for part in parts)
    return {
        **summarize(total, recipe.offsets_min),
        "bic": round(sum(part["bic"] for part in parts), 1),
        "segments": [
            {
                "id": segment.name,
                "points": part["points"],
                "whitePpm": round(part["whitePpm"]),
                "noiseInflation": round(part["inflation"], 2),
            }
            for segment, part in zip(segments, parts)
        ],
    }


def split_model(segment: Segment, recipe: Recipe, depth_ppm: float, offset_min: float):
    """Split a segment into its smooth baseline and noise, given a known eclipse.

    Returns the kept points, minutes from the expected eclipse, median flux,
    baseline and remaining noise.
    """
    keep = np.ones(len(segment.time), bool)
    if segment.trimmed:
        keep = (segment.time - segment.time[0]) * 24 >= recipe.trim_hours
    middle = FIRST_ECLIPSE_BJD + segment.epoch * PERIOD_DAYS
    minutes = (segment.time[keep] - middle) * 1440
    scale = np.median(segment.flux[keep])
    rest = segment.flux[keep] / scale - eclipse_shape(minutes - offset_min) * depth_ppm / PPM

    def smooth(ramp_hours):
        q = _baseline(segment, recipe, keep, ramp_hours)
        return q @ (q.T @ rest)

    ramps = RAMP_HOURS if recipe.ramp == "exponential" else RAMP_HOURS[:1]
    baseline = min(map(smooth, ramps), key=lambda model: ((rest - model) ** 2).sum())
    return keep, minutes, scale, baseline, rest - baseline


def plant_eclipse(
    segment: Segment, recipe: Recipe, found: dict, depth_ppm: float, offset_min: float, rng
) -> Segment:
    """Replace the eclipse found in a segment with a known one, reusing the real noise.

    The residuals are rotated in time by a random amount, which keeps their slow
    wobbles but moves them relative to the eclipse.
    """
    keep, minutes, scale, baseline, noise = split_model(
        segment, recipe, found["depthPpm"], found["offsetMin"]
    )
    noise = np.roll(noise, rng.integers(len(noise)))
    flux = segment.flux.copy()
    flux[keep] = scale * (baseline + noise + eclipse_shape(minutes - offset_min) * depth_ppm / PPM)
    return replace(segment, flux=flux)


def _recovery_trial(job) -> tuple[float, ...]:
    segments, recipe, found, depth_ppm, seed = job
    rng = np.random.default_rng(seed)
    offset = rng.uniform(-60, 20)
    result = fit([plant_eclipse(s, recipe, found, depth_ppm, offset, rng) for s in segments], recipe)
    return result["depthPpm"], result["minusPpm"], result["plusPpm"], result["offsetMin"] - offset


def recovery_test(segments, found, recipe=Recipe(), depths=(0, 100, 160), trials=200) -> list[dict]:
    """Plant eclipses of known depth and report what the fit returns."""
    from concurrent.futures import ProcessPoolExecutor

    rows = []
    with ProcessPoolExecutor() as pool:
        for depth in depths:
            jobs = [(segments, recipe, found, depth, 1000 * depth + n) for n in range(trials)]
            got = np.array(list(pool.map(_recovery_trial, jobs)))
            inside = (got[:, 0] - got[:, 1] <= depth) & (depth <= got[:, 0] + got[:, 2])
            rows.append(
                {
                    "plantedPpm": depth,
                    "meanPpm": round(float(got[:, 0].mean()), 1),
                    "spreadPpm": round(float(got[:, 0].std(ddof=1)), 1),
                    "typicalErrorPpm": round(float(got[:, 1:3].mean()), 1),
                    "withinError": round(float(inside.mean()), 2),
                    "timeWithin10Min": round(float((np.abs(got[:, 3]) < 10).mean()), 2),
                    "trials": trials,
                }
            )
    return rows


def _short(result: dict) -> dict:
    return {key: value for key, value in result.items() if key != "segments"}


def time_check(segments, recipe=Recipe()) -> list[dict]:
    """Show the depth, and how much worse the fit gets, at particular eclipse times."""
    total = sum(segment_likelihood(segment, recipe)["logLike"] for segment in segments)
    rows = []
    for label, offset in (("circular orbit", 0), ("MAST catalog", -14), ("Connors et al. 2026", -54)):
        row = total[int(np.flatnonzero(OFFSETS_MIN == offset)[0])]
        rows.append(
            {
                "time": label,
                "offsetMin": offset,
                "depthPpm": float(DEPTHS_PPM[row.argmax()]),
                "deltaChi2": round(float(2 * (total.max() - row.max())), 1),
            }
        )
    return rows


def recipe_grid() -> list[Recipe]:
    """Return every combination of reasonable noise corrections."""
    return [
        Recipe(ramp, trim, detector)
        for ramp in ("linear", "quadratic", "cubic", "exponential")
        for trim in (0.5, 0.75, 1.0, 1.25)
        for detector in (True, False)
    ]


def run_analysis(folder: Path | None = None, trials: int = 200) -> dict[str, object]:
    """Run the main fit and every robustness check."""
    segments = load_segments(folder)
    visits = list(dict.fromkeys(segment.name for segment in segments))
    main = fit(segments)
    recipes = []
    for recipe in recipe_grid():
        settings = {k: v for k, v in asdict(recipe).items() if k != "offsets_min"}
        recipes.append({**settings, **_short(fit(segments, recipe))})
    return {
        "target": "GJ 3929 b",
        "method": "Shared depth and time, linear baseline with exponential ramp and detector terms",
        "main": main,
        "timeCheck": time_check(segments),
        "eachVisit": [
            {"id": name, **_short(fit([s for s in segments if s.name == name]))} for name in visits
        ],
        "leaveOneOut": [
            {"without": name, **_short(fit([s for s in segments if s.name != name]))} for name in visits
        ],
        "recipes": recipes,
        "recovery": recovery_test(segments, main, trials=trials),
        # Connors et al. 2026 used a cubic baseline, so test that one the same way.
        "cubicRecovery": recovery_test(
            segments, fit(segments, Recipe("cubic")), Recipe("cubic"), depths=(120, 160), trials=trials
        ),
    }


def write_figure(result: dict, path: Path, folder: Path | None = None) -> None:
    """Plot the combined light curve and compare depths."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    main = result["main"]
    minutes, flux = [], []
    for segment in load_segments(folder):
        _, when, _, _, noise = split_model(segment, Recipe(), main["depthPpm"], main["offsetMin"])
        minutes.append(when)
        flux.append(noise + eclipse_shape(when - main["offsetMin"]) * main["depthPpm"] / PPM)
    minutes, flux = np.concatenate(minutes), np.concatenate(flux) * PPM
    edges = np.arange(-150, 91, 10)
    index = np.digitize(minutes, edges)
    bins = [index == n for n in range(1, len(edges)) if (index == n).sum() > 50]

    blue, orange, ink, muted = "#257de0", "#f47230", "#191919", "#666666"
    plt.rcParams.update({"font.size": 11, "text.color": ink, "axes.edgecolor": muted})
    figure, (left, right) = plt.subplots(1, 2, figsize=(12, 4.8), width_ratios=(1.35, 1))
    left.errorbar(
        [minutes[b].mean() for b in bins],
        [flux[b].mean() for b in bins],
        [flux[b].std(ddof=1) / b.sum() ** 0.5 for b in bins],
        fmt="o", color=blue, elinewidth=1, label="JWST, 10-minute averages",
    )
    grid = np.linspace(-150, 90, 1000)
    left.plot(grid, eclipse_shape(grid - main["offsetMin"]) * main["depthPpm"], color=orange, lw=2, label="Our fit")
    left.axhline(0, color=muted, lw=0.8)
    left.set(
        xlabel="Minutes from the time a circular orbit predicts",
        ylabel="Planet's light (ppm of the star)",
        title="Four eclipses of GJ 3929 b, combined",
    )
    left.set_ylim(-110, 380)
    left.legend(frameon=False, loc="upper right")

    depths = [recipe["depthPpm"] for recipe in result["recipes"]]
    rows = [
        ("Connors et al. 2026", 118, 22, 22, muted),
        ("MAST archive", 142.5, 20.2, 18.0, muted),
        ("Our fit", main["depthPpm"], main["minusPpm"], main["plusPpm"], blue),
    ]
    for y, (_, depth, minus, plus, color) in enumerate(rows):
        right.errorbar(depth, y, xerr=[[minus], [plus]], fmt="o", color=color, ms=8, lw=2)
        right.text(depth, y + 0.14, f"{depth:g}", ha="center")
    right.plot(depths, np.full(len(depths), 3), "|", color=blue, ms=16)
    right.set_yticks(range(4), [row[0] for row in rows] + [f"All {len(depths)} of our\ncleanup recipes"])
    right.set(xlim=(60, 230), ylim=(-0.5, 3.6), xlabel="Eclipse depth (ppm)", title="Same data, different analyses")
    for axis in (left, right):
        axis.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=150)
    plt.close(figure)


def write_eclipse_fit() -> Path:
    """Run the analysis, then write its report and figure."""
    phase1.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = phase1.REPORTS_DIR / "gj3929b_eclipse_fit.json"
    result = run_analysis()
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    write_figure(result, phase1.PROJECT_ROOT / "docs" / "figures" / "gj3929b-eclipse-fit.png")
    return path
