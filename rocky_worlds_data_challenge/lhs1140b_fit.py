"""Measure LHS 1140 b's eclipse depth from brightness in the JWST images.

Two of the four visits contain a stellar flare near the eclipse. The flare's rise
is left out and its tail is modeled as an exponential fade fitted together with the
eclipse and the detector drift, so the depth's error includes the flare's.

The main recipe was fixed before any depth was computed: the GJ 3929 b baseline
(line, exponential ramp, detector terms, first 45 minutes dropped) plus one fade per
flare, with the eclipse at the time a circular orbit predicts.
"""

from __future__ import annotations

import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from rocky_worlds_data_challenge import eclipse_fit as ef
from rocky_worlds_data_challenge import phase1, photometry

OBSERVATIONS = (
    # (visit, orbits since the first visit, JWST observation, trim the settling time)
    ("ecl001", 0, "jw12498001001", True),
    ("ecl002", 1, "jw12498002001", True),
    ("ecl003", 5, "jw12498003001", True),
    ("ecl004", 6, "jw12498004001", True),
)

# Cadieux et al. 2024, Table D1. The semi-major axis in stellar radii follows from
# their stellar density.
PERIOD_DAYS = 24.73723
TRANSIT_BJD = 2458399.9300
RADIUS_RATIO = 0.0733
SCALED_AXIS = 94.2
IMPACT = 0.23
# Light from behind the star reaches us later than light from in front of it.
LIGHT_DELAY_DAYS = 2 * 0.0946 * 499.005 / 86400
FIRST_ECLIPSE_BJD = TRANSIT_BJD + 114.5 * PERIOD_DAYS + LIGHT_DELAY_DAYS

# Minutes from the expected eclipse: when each flare starts and when its fade begins.
FLARES = {"ecl001": (-13.0, 4.0), "ecl002": (-97.5, -84.0)}
FADE_MINUTES = np.geomspace(4, 180, 12)
DEPTHS_PPM = np.arange(-1200.0, 1204.0, 4.0)
MAIN_RADIUS = 5


@dataclass(frozen=True)
class Recipe:
    """One way to correct the drift and the flares. The defaults are the main analysis."""

    ramp: str = "exponential"  # linear, quadratic, exponential
    trim_hours: float = 0.75
    detector_terms: bool = True
    flare: str = "one fade"  # one fade, two fades, cut
    cut_minutes: float = 60  # with "cut": how long after the fade begins to drop

    @property
    def baseline(self) -> ef.Recipe:
        return ef.Recipe(self.ramp, self.trim_hours, self.detector_terms)


def eclipse_shape(minutes_from_middle: np.ndarray) -> np.ndarray:
    """Return the planet's visible fraction: 1 outside the eclipse, 0 behind the star."""
    phase = 2 * np.pi * minutes_from_middle / (PERIOD_DAYS * 1440)
    distance = np.hypot(SCALED_AXIS * np.sin(phase), IMPACT * np.cos(phase))
    edge = np.clip((distance - 1) / RADIUS_RATIO, -1, 1)
    return 1 - (np.arccos(edge) - edge * np.sqrt(1 - edge**2)) / np.pi


def minutes_from_eclipse(segment: ef.Segment) -> np.ndarray:
    return (segment.time - FIRST_ECLIPSE_BJD - segment.epoch * PERIOD_DAYS) * 1440


def to_segments(visits, radius: int = MAIN_RADIUS) -> list[ef.Segment]:
    segments = []
    for visit in visits:
        flux = visit.fluxes[radius]
        good = ef._keep(flux, visit.detector)
        segments.append(
            ef.Segment(visit.name, visit.epoch, visit.time[good], flux[good], visit.detector[good], True)
        )
    return segments


def _kept(segment: ef.Segment, recipe: Recipe) -> np.ndarray:
    keep = (segment.time - segment.time[0]) * 24 >= recipe.trim_hours
    if segment.name in FLARES:
        begin, fade = FLARES[segment.name]
        end = fade + (recipe.cut_minutes if recipe.flare == "cut" else 0)
        minutes = minutes_from_eclipse(segment)
        keep &= (minutes < begin) | (minutes > end)
    return keep


def _designs(segment: ef.Segment, recipe: Recipe, keep: np.ndarray):
    """Yield an orthonormal set of drift and flare curves for every trial timescale."""
    minutes = minutes_from_eclipse(segment)[keep]
    fades = [()]
    if segment.name in FLARES and recipe.flare != "cut":
        count = {"one fade": 1, "two fades": 2}[recipe.flare]
        fades = list(itertools.combinations(FADE_MINUTES, count))
        since = minutes - FLARES[segment.name][1]
    ramps = ef.RAMP_HOURS if recipe.ramp == "exponential" else ef.RAMP_HOURS[:1]
    for ramp in ramps:
        base = ef._baseline(segment, recipe.baseline, keep, ramp)
        for fade in fades:
            if not fade:
                yield base
                continue
            curves = [np.where(since >= 0, np.exp(-np.maximum(since, 0) / f), 0) for f in fade]
            yield np.linalg.qr(np.column_stack([base, *curves]))[0]


def likelihood(segment: ef.Segment, recipe: Recipe = Recipe(), offsets_min=(0.0,)) -> dict:
    """Map ln(likelihood) over eclipse time and depth for one visit."""
    keep = _kept(segment, recipe)
    flux = segment.flux[keep] / np.median(segment.flux[keep]) - 1
    minutes = minutes_from_eclipse(segment)[keep]
    shapes = np.column_stack([eclipse_shape(minutes - offset) for offset in offsets_min])
    designs, fits = [], []
    for q in _designs(segment, recipe, keep):
        y = flux - q @ (q.T @ flux)
        s = shapes - q @ (q.T @ shapes)
        designs.append(q)
        fits.append(((s * s).sum(axis=0), s.T @ y, y @ y))
    ss, sy, yy = (np.array(x) for x in zip(*fits))
    chi = yy[:, None] - np.where(ss > 1e-9, sy**2 / np.maximum(ss, 1e-9), 0)
    best, when = np.unravel_index(chi.argmin(), chi.shape)
    q = designs[best]
    depth = sy[best, when] / max(ss[best, when], 1e-9)
    residual = flux - shapes[:, when] * depth
    residual = residual - q @ (q.T @ residual)
    extra = (recipe.ramp == "exponential") + 1
    if segment.name in FLARES:
        extra += {"one fade": 1, "two fades": 2, "cut": 0}[recipe.flare]
    free = q.shape[1] + extra
    white = float((residual @ residual / (len(residual) - free)) ** 0.5)
    inflation = ef.noise_inflation(residual, float(np.median(np.diff(minutes))))
    variance = (white * inflation) ** 2

    grid = DEPTHS_PPM / ef.PPM
    log_like = np.full((len(shapes.T), len(grid)), -np.inf)
    for one_ss, one_sy, one_yy in zip(ss, sy, yy):
        chi2 = one_yy - 2 * one_sy[:, None] * grid + one_ss[:, None] * grid**2
        log_like = np.logaddexp(log_like, -0.5 * chi2 / variance)
    count = len(residual)
    return {
        "logLike": log_like - np.log(len(fits)),
        "whitePpm": white * ef.PPM,
        "inflation": inflation,
        "bic": float(count * np.log(chi.min() / count) + free * np.log(count)),
        "keep": keep,
        "design": q,
        "residual": residual,
        "bestDepth": depth,
    }


def summarize(log_like: np.ndarray) -> dict[str, float]:
    """Turn ln(likelihood) over depth into a median, 68% range and 95% upper limit.

    The upper limit counts only depths of zero or more, which is all a planet can have.
    """
    weight = np.exp(log_like - log_like.max())

    def quantile(grid, density, share):
        return float(np.interp(share, (np.cumsum(density) - density / 2) / density.sum(), grid))

    low, mid, high = (quantile(DEPTHS_PPM, weight, p) for p in (0.16, 0.5, 0.84))
    real = DEPTHS_PPM >= 0
    return {
        "depthPpm": round(mid, 1),
        "minusPpm": round(mid - low, 1),
        "plusPpm": round(high - mid, 1),
        "upper95Ppm": round(quantile(DEPTHS_PPM[real], weight[real], 0.95), 1),
    }


def fit(segments, recipe: Recipe = Recipe(), offset_min: float = 0.0) -> dict[str, float]:
    """Fit one depth shared by the given visits, at one eclipse time."""
    return summarize(sum(likelihood(s, recipe, (offset_min,))["logLike"][0] for s in segments))


# Eclipse depths from docs/observation-stories.md, for comparison.
DARK_ROCK_PPM, SHARED_HEAT_PPM = 77, 30
# The archive's single-visit depths. It had none for the fourth visit on 2026-12-27.
ARCHIVE = {"ecl001": (156.6, 51.3), "ecl002": (-26.4, 69.1), "ecl003": (86.0, 110.0)}
OFFSETS_MIN = np.arange(-120.0, 121.0, 5.0)


def plant(segment: ef.Segment, recipe: Recipe, depth_ppm: float, rng) -> ef.Segment:
    """Swap the fitted eclipse for a known one, reusing the real drift, flare and noise.

    The noise is rotated in time, so its slow wobbles land somewhere new.
    """
    found = likelihood(segment, recipe)
    keep, residual = found["keep"], found["residual"]
    scale = np.median(segment.flux[keep])
    shape = eclipse_shape(minutes_from_eclipse(segment)[keep])
    smooth = segment.flux[keep] / scale - shape * found["bestDepth"] - residual
    flux = segment.flux.copy()
    noise = np.roll(residual, rng.integers(len(residual)))
    flux[keep] = scale * (smooth + noise + shape * depth_ppm / ef.PPM)
    return replace(segment, flux=flux)


def _trial(job):
    segments, recipe, depth, seed = job
    rng = np.random.default_rng(seed)
    got = fit([plant(s, recipe, depth, rng) for s in segments], recipe)
    return got["depthPpm"], got["minusPpm"], got["plusPpm"]


def recovery_test(pool, segments, recipe=Recipe(), depths=(0, 30, 77), trials=200) -> list[dict]:
    """Plant eclipses of known depth and report what the fit returns."""
    rows = []
    for depth in depths:
        jobs = [(segments, recipe, depth, 1000 * depth + n) for n in range(trials)]
        got = np.array(list(pool.map(_trial, jobs, chunksize=10)))
        inside = (got[:, 0] - got[:, 1] <= depth) & (depth <= got[:, 0] + got[:, 2])
        rows.append(
            {
                "plantedPpm": depth,
                "meanPpm": round(float(got[:, 0].mean()), 1),
                "spreadPpm": round(float(got[:, 0].std(ddof=1)), 1),
                "typicalErrorPpm": round(float(got[:, 1:].mean()), 1),
                "withinError": round(float(inside.mean()), 2),
                "trials": trials,
            }
        )
    return rows


def recipe_grid() -> list[Recipe]:
    """Return every combination of reasonable drift and flare corrections."""
    return [
        Recipe(ramp, trim, detector, flare)
        for ramp in ("linear", "quadratic", "exponential")
        for trim in (0.75, 1.0, 1.5)
        for detector in (True, False)
        for flare in ("one fade", "two fades", "cut")
    ]


def _recipe_row(job) -> dict:
    segments, recipe = job
    parts = [likelihood(s, recipe) for s in segments]
    return {
        "ramp": recipe.ramp,
        "trimHours": recipe.trim_hours,
        "detectorTerms": recipe.detector_terms,
        "flare": recipe.flare,
        **summarize(sum(part["logLike"][0] for part in parts)),
        "calmVisitsPpm": summarize(sum(p["logLike"][0] for p in parts[2:]))["depthPpm"],
        "calmVisitsBic": round(sum(p["bic"] for p in parts[2:]), 1),
    }


def flare_size(segment: ef.Segment) -> dict[str, float]:
    """Return a flare's average height, from its start until its fade begins."""
    minutes = minutes_from_eclipse(segment)
    begin, fade = FLARES[segment.name]
    before = segment.flux[(minutes > begin - 45) & (minutes < begin)].mean()
    during = segment.flux[(minutes >= begin) & (minutes <= fade)].mean()
    return {"id": segment.name, "startMin": begin, "averagePpm": round(float((during / before - 1) * ef.PPM))}


def _cross_trial(job) -> list[float]:
    segments, recipes, depth, seed = job
    rng = np.random.default_rng(seed)
    planted = [plant(s, Recipe(), depth, rng) for s in segments]
    return [fit(planted, recipe)["depthPpm"] for recipe in recipes]


def cross_test(pool, segments, depth=77, trials=100) -> list[dict]:
    """Plant eclipses in the main recipe's drift and flares, then fit other recipes.

    This shows how far each recipe would be off if the main one were right.
    """
    recipes = [Recipe(), Recipe(flare="cut"), Recipe(ramp="quadratic"), Recipe(ramp="linear")]
    jobs = [(segments, recipes, depth, seed) for seed in range(trials)]
    got = np.array(list(pool.map(_cross_trial, jobs, chunksize=5)))
    return [
        {
            "ramp": recipe.ramp,
            "flare": recipe.flare,
            "plantedPpm": depth,
            "meanPpm": round(float(column.mean()), 1),
            "spreadPpm": round(float(column.std(ddof=1)), 1),
            "trials": trials,
        }
        for recipe, column in zip(recipes, got.T)
    ]


def cleaned(segment: ef.Segment) -> tuple[np.ndarray, np.ndarray]:
    """Return minutes from the eclipse and the planet's light, drift and flare removed."""
    found = likelihood(segment)
    minutes = minutes_from_eclipse(segment)[found["keep"]]
    return minutes, found["residual"] + eclipse_shape(minutes) * found["bestDepth"]


def dashboard_eclipse(visit) -> dict[str, object]:
    """Describe one visit for the dashboard, using only our own measurements."""
    from rocky_worlds_data_challenge.summary import bin_light_curve

    segment = to_segments([visit])[0]
    found = likelihood(segment)
    depth = summarize(found["logLike"][0])
    minutes, light = cleaned(segment)
    start = minutes_from_eclipse(replace(segment, time=visit.time[:1]))[0]
    hours = (minutes - start) / 60
    model = 1 + eclipse_shape(minutes) * depth["depthPpm"] / ef.PPM
    return {
        "id": visit.name,
        "version": None,
        "startBjdTdb": round(float(visit.time[0]), 5),
        "durationHours": round(float(np.ptp(visit.time) * 24), 2),
        "cadenceSeconds": round(float(np.median(np.diff(visit.time)) * 86400), 2),
        "integrations": len(visit.time),
        "missingIntegrations": int((~np.isfinite(visit.fluxes[MAIN_RADIUS])).sum()),
        "fittedIntegrations": int(found["keep"].sum()),
        "scatterPpm": round(found["whitePpm"]),
        "otherSignalPpm": 0,
        "publishedDepth": None,
        "ownDepth": {"ppm": depth["depthPpm"], "errorPpm": max(depth["minusPpm"], depth["plusPpm"])},
        "bins": bin_light_curve(hours, 1 + light, model),
    }


def run_analysis(visits, trials: int = 200) -> dict[str, object]:
    """Run the main fit and every robustness check."""
    segments = to_segments(visits)
    each = [(s.name, likelihood(s)) for s in segments]
    total = sum(part["logLike"][0] for _, part in each)

    def worse(depth):
        row = 2 * (total.max() - np.interp(depth, DEPTHS_PPM, total))
        return round(float(row), 1)

    maps = sum(likelihood(s, Recipe(), tuple(OFFSETS_MIN))["logLike"] for s in segments)
    zero = maps[:, int(np.flatnonzero(DEPTHS_PPM == 0)[0])]
    with ProcessPoolExecutor(4) as pool:
        recipes = list(pool.map(_recipe_row, [(segments, r) for r in recipe_grid()]))
        recovery = recovery_test(pool, segments, trials=trials)
        cross = cross_test(pool, segments, trials=max(trials // 2, 2))
    return {
        "target": "LHS 1140 b",
        "method": "Shared depth at the circular-orbit time; line, exponential ramp and "
        "detector terms, and one exponential fade per flare",
        "main": summarize(total),
        "comparison": [
            {"case": name, "ppm": ppm, "deltaChi2": worse(ppm)}
            for name, ppm in (("no heat", 0), ("heat shared by air", SHARED_HEAT_PPM), ("dark rock", DARK_ROCK_PPM))
        ],
        "eachVisit": [
            {
                "id": name,
                **summarize(part["logLike"][0]),
                "whitePpm": round(part["whitePpm"]),
                "noiseInflation": round(part["inflation"], 2),
            }
            for name, part in each
        ],
        "calmVisits": fit(segments[2:]),
        "flareVisits": fit(segments[:2]),
        "leaveOneOut": [
            {"without": s.name, **fit([other for other in segments if other is not s])} for s in segments
        ],
        "radii": [
            {"radius": radius, **fit(to_segments(visits, radius))} for radius in photometry.RADII
        ],
        "flares": [flare_size(s) for s in segments if s.name in FLARES],
        "timeScan": [
            {
                "offsetMin": float(offset),
                "depthPpm": float(DEPTHS_PPM[row.argmax()]),
                "betterThanNoEclipse": round(float(2 * (row.max() - none)), 1),
            }
            for offset, row, none in zip(OFFSETS_MIN, maps, zero)
        ],
        "recipes": recipes,
        "recovery": recovery,
        "crossRecovery": cross,
        # The archive has no product for this visit yet, so the dashboard shows ours.
        "unpublishedEclipses": [dashboard_eclipse(v) for v in visits if v.name not in ARCHIVE],
    }


def write_figure(result: dict, segments, path: Path) -> None:
    """Plot the combined light curve and each visit's depth."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    main = result["main"]
    minutes, light = (np.concatenate(x) for x in zip(*map(cleaned, segments)))
    light = light * ef.PPM
    edges = np.arange(-165, 166, 15)
    index = np.digitize(minutes, edges)
    bins = [index == n for n in range(1, len(edges)) if (index == n).sum() > 50]

    blue, orange, ink, muted = "#257de0", "#f47230", "#191919", "#666666"
    plt.rcParams.update({"font.size": 11, "text.color": ink, "axes.edgecolor": muted})
    figure, (left, right) = plt.subplots(1, 2, figsize=(12, 5), width_ratios=(1.2, 1))
    left.errorbar(
        [minutes[b].mean() for b in bins],
        [light[b].mean() for b in bins],
        [light[b].std(ddof=1) / b.sum() ** 0.5 for b in bins],
        fmt="o", color=blue, elinewidth=1, label="JWST, 15-minute averages",
    )
    grid = np.linspace(-165, 165, 1000)
    left.plot(grid, eclipse_shape(grid) * main["depthPpm"], color=orange, lw=2, label="Our fit")
    left.axhline(0, color=muted, lw=0.8)
    left.set(
        xlabel="Minutes from the expected middle of the eclipse",
        ylabel="Planet's light (ppm of the star)",
        title="Four eclipses of LHS 1140 b, combined",
    )
    left.set_ylim(-150, 260)
    left.legend(frameon=False, loc="upper right")

    rows = [(f"Eclipse {visit['id'][-1]}", visit, ARCHIVE.get(visit["id"])) for visit in result["eachVisit"]]
    rows.append(("All four", main, None))
    for y, (_, own, published) in enumerate(reversed(rows)):
        right.errorbar(
            own["depthPpm"], y, xerr=[[own["minusPpm"]], [own["plusPpm"]]], fmt="o", color=blue,
            ms=8, lw=2, label="This project" if y == 0 else None,
        )
        if published:
            right.errorbar(
                published[0], y - 0.25, xerr=published[1], fmt="s", color=muted, ms=6, lw=1.5,
                label="MAST archive" if y == 2 else None,
            )
    for ppm, name in ((SHARED_HEAT_PPM, "Heat shared\nby air"), (DARK_ROCK_PPM, "Dark\nrock")):
        right.axvline(ppm, color=orange, lw=1.2, ls="--")
        side = "right" if ppm == SHARED_HEAT_PPM else "left"
        right.text(ppm + (-5 if side == "right" else 5), 4.45, name, ha=side, va="bottom", fontsize=9,
                   bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    right.axvline(0, color=muted, lw=0.8)
    right.set_yticks(range(len(rows)), [row[0] for row in reversed(rows)])
    right.set(ylim=(-0.6, 5.1), xlabel="Eclipse depth (ppm)", title="Depth from each eclipse")
    right.legend(frameon=False, loc="lower right")
    for axis in (left, right):
        axis.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=150)
    plt.close(figure)


def write_lhs1140b_fit() -> Path:
    """Measure the images, run the analysis, then write its report and figure."""
    visits = photometry.measure_all(OBSERVATIONS)
    result = run_analysis(visits)
    phase1.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = phase1.REPORTS_DIR / "lhs1140b_image_fit.json"
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    write_figure(result, to_segments(visits), phase1.PROJECT_ROOT / "docs" / "figures" / "lhs1140b-image-fit.png")
    return path
