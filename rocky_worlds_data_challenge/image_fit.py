"""Fit GJ 3929 b's eclipse using brightness measured from the JWST images."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from rocky_worlds_data_challenge import eclipse_fit as ef
from rocky_worlds_data_challenge import phase1
from rocky_worlds_data_challenge.photometry import RADII, Visit, measure_all

MAIN_RADIUS = 5
# The archive's and the paper's eclipse times, in minutes from a circular orbit.
ARCHIVE_MIN, PAPER_MIN = -14, -54
METHODS = {
    # Our main baseline, then the two baselines used by Connors et al. 2026.
    "exponential": ef.Recipe("exponential", 0.75, True),
    "cubic": ef.Recipe("cubic", 0.79, False),
    "image patterns": ef.Recipe("linear", 0.79, True),
}


def to_segments(visits: list[Visit], radius: int, method: str) -> list[ef.Segment]:
    """Pair one aperture's brightness with the measurements its cleanup needs."""
    segments = []
    for visit in visits:
        flux = visit.fluxes[radius]
        good = ef._keep(flux, visit.detector)
        extra = visit.patterns[radius] if method == "image patterns" else visit.detector
        segments.append(
            ef.Segment(visit.name, visit.epoch, visit.time[good], flux[good], extra[good], visit.trimmed)
        )
    return segments


def _time_map(segments, recipe) -> np.ndarray:
    return sum(ef.segment_likelihood(segment, recipe)["logLike"] for segment in segments)


def _fit_row(job) -> dict[str, object]:
    segments, method, radius = job
    recipe = METHODS[method]
    log_like = _time_map(segments, recipe)
    best = log_like.max(axis=1)
    index = {offset: int(np.flatnonzero(ef.OFFSETS_MIN == offset)[0]) for offset in (ARCHIVE_MIN, PAPER_MIN)}
    return {
        "method": method,
        "radius": radius,
        **ef.summarize(log_like, recipe.offsets_min),
        "worseAtArchiveTime": round(float(2 * (best.max() - best[index[ARCHIVE_MIN]])), 1),
        "worseAtPaperTime": round(float(2 * (best.max() - best[index[PAPER_MIN]])), 1),
        "profile": [round(float(2 * (best.max() - value)), 1) for value in best],
    }


def _planted_time(job) -> float:
    segments, recipe, found, depth, offset, seed = job
    rng = np.random.default_rng(seed)
    planted = [ef.plant_eclipse(s, recipe, found, depth, offset, rng) for s in segments]
    log_like = _time_map(planted, recipe)
    return float(ef.OFFSETS_MIN[log_like.max(axis=1).argmax()])


def time_confusion(visits, depth: float = 118, trials: int = 200) -> list[dict]:
    """Plant the paper's eclipse, then the same depth at the archive's time."""
    rows = []
    with ProcessPoolExecutor() as pool:
        for method in ("exponential", "image patterns"):
            recipe = METHODS[method]
            segments = to_segments(visits, MAIN_RADIUS, method)
            found = ef.fit(segments, recipe)
            for offset in (PAPER_MIN, ARCHIVE_MIN):
                jobs = [(segments, recipe, found, depth, offset, 7000 + n) for n in range(trials)]
                times = np.array(list(pool.map(_planted_time, jobs, chunksize=5)))
                rows.append(
                    {
                        "method": method,
                        "plantedMin": offset,
                        "plantedPpm": depth,
                        "foundWithin10Min": round(float((np.abs(times - offset) <= 10).mean()), 3),
                        "foundNearArchiveTime": round(float((np.abs(times - ARCHIVE_MIN) <= 10).mean()), 3),
                        "foundNearPaperTime": round(float((np.abs(times - PAPER_MIN) <= 10).mean()), 3),
                        "trials": trials,
                    }
                )
    return rows


def run_image_analysis(visits: list[Visit]) -> dict[str, object]:
    """Fit every cleanup method at every aperture, then test the timing."""
    jobs = [(to_segments(visits, radius, method), method, radius) for method in METHODS for radius in RADII]
    with ProcessPoolExecutor() as pool:
        fits = list(pool.map(_fit_row, jobs))
    main = next(f for f in fits if f["method"] == "exponential" and f["radius"] == MAIN_RADIUS)
    each, without = [], []
    paper = int(np.flatnonzero(ef.OFFSETS_MIN == PAPER_MIN)[0])
    for method, recipe in METHODS.items():
        segments = to_segments(visits, MAIN_RADIUS, method)
        for name in dict.fromkeys(s.name for s in segments):
            own = ef._short(ef.fit([s for s in segments if s.name == name], recipe))
            each.append({"method": method, "id": name, **own})
            rest = _time_map([s for s in segments if s.name != name], recipe)
            best = rest.max(axis=1)
            without.append(
                {
                    "method": method,
                    "leftOut": name,
                    **ef.summarize(rest, recipe.offsets_min),
                    "worseAtPaperTime": round(float(2 * (best.max() - best[paper])), 1),
                }
            )
    return {
        "target": "GJ 3929 b",
        "main": {key: value for key, value in main.items() if key != "profile"},
        "offsetsMin": [float(value) for value in ef.OFFSETS_MIN],
        "fits": fits,
        "eachVisit": each,
        "leaveOneOut": without,
        "timeConfusion": time_confusion(visits),
    }


def write_figure(result: dict, path: Path) -> None:
    """Plot how well each eclipse time fits, and depth against aperture."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted = "#191919", "#666666"
    colors = dict(zip(METHODS, ("#257de0", "#f47230", "#00b894")))
    markers = dict(zip(METHODS, "os^"))
    plt.rcParams.update({"font.size": 11, "text.color": ink, "axes.edgecolor": muted})
    figure, (left, right) = plt.subplots(1, 2, figsize=(12, 4.8))
    for method in METHODS:
        rows = [row for row in result["fits"] if row["method"] == method]
        main = next(row for row in rows if row["radius"] == MAIN_RADIUS)
        left.plot(result["offsetsMin"], main["profile"], color=colors[method], lw=2, label=method.capitalize())
        rows = [row for row in rows if row["radius"] > 3]
        shift = 0.12 * (list(METHODS).index(method) - 1)
        right.errorbar(
            [row["radius"] + shift for row in rows],
            [row["depthPpm"] for row in rows],
            [[row["minusPpm"] for row in rows], [row["plusPpm"] for row in rows]],
            fmt=markers[method], color=colors[method], ms=6, elinewidth=1, label=method.capitalize(),
        )
    top = max(max(row["profile"]) for row in result["fits"] if row["radius"] == MAIN_RADIUS) * 1.2
    for minutes, label in ((PAPER_MIN, "Connors et al.\n54 min early"), (ARCHIVE_MIN, "Archive\n14 min early")):
        left.axvline(minutes, color=muted, lw=1, ls="--")
        left.text(minutes + 2, top * 0.99, label, va="top", color=muted, fontsize=10)
    left.set(xlim=(-80, 40), ylim=(0, top))
    left.set(
        xlabel="Eclipse time (minutes from a circular orbit)",
        ylabel="How much worse the fit is (Δχ²)",
        title="The images prefer about 14 minutes early",
    )
    left.legend(frameon=False, loc="lower right", title="Cleanup method")
    right.set(xlabel="Aperture radius (pixels)", ylabel="Eclipse depth (ppm)", title="Depth by cleanup method", ylim=(0, 230))
    right.legend(frameon=False, loc="lower left", ncols=3, columnspacing=1, handletextpad=0.3)
    for axis in (left, right):
        axis.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=150)
    plt.close(figure)


def write_image_fit() -> Path:
    """Measure the saved cutouts, fit them, and write the report and figure."""
    result = run_image_analysis(measure_all())
    phase1.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = phase1.REPORTS_DIR / "gj3929b_image_fit.json"
    path.write_text(json.dumps(result, allow_nan=False, indent=1) + "\n", encoding="utf-8")
    write_figure(result, phase1.PROJECT_ROOT / "docs" / "figures" / "gj3929b-image-fit.png")
    return path
