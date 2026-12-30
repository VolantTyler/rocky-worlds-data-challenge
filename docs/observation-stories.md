# Observation stories

The dashboard's "What does this mean?" buttons read `dashboard/src/data/stories.json`. There is one story for the project, one per planet and one per eclipse. Each planet and eclipse story says how the observation fits, helps and disagrees with other work, and links its sources.

## Add or update a story

1. Run `--summary` so the dashboard has the new data.
2. Run `.venv/bin/python -m unittest tests.test_stories`. It fails for every observation that has no story, or whose depth or file version changed since its story was written.
3. Write or reread those stories in `stories.json`, then copy the new depth and version into `basis`. Check the planet story and the overview too, since they quote the same results.

Use everyday words, give each number its uncertainty, and say so when a cause is only suspected.

## Our LHS 1140 b estimates

These come from this project, not from a publication.

**Expected depth.** We follow the recipe in section VI.2.1 of [Cadieux et al. 2024](https://arxiv.org/abs/2406.15136): a blackbody planet seen against a star of 10.1 mJy at 15 μm. We used a planet radius of 1.730 Earth radii, a distance of 14.96 pc, a star of 3096 K and an orbit of 94 to 96 stellar radii.

| Planet | Day side | Depth |
| --- | --- | --- |
| Dark, no air | 285 to 288 K | 75 to 78 ppm |
| Icy like Europa (reflects 60%), no air | 227 to 229 K | 31 to 32 ppm |
| Dark, heat spread evenly by air | 223 to 226 K | 29 to 30 ppm |

The star's brightness is uncertain by about 10%, and so are these depths.

**Measured depths.** These come from `data/reports/lhs1140b_image_fit.json`; see [lhs1140b-eclipse-fit.md](lhs1140b-eclipse-fit.md). They replace an earlier rough average of the archive's three depths, 91 ± 39 ppm.

## An eclipse the archive has not published

The fourth LHS 1140 b eclipse is shown with our own depth and light curve. When the archive releases it, add it to `MAST_LIGHT_CURVES` in `phase1.py` and rerun `--download --summary`. The published version then replaces ours and the story test asks for an update.

## Per-visit numbers for GJ 3929 b

- "Fitted together" depths are `freeDepth` in the archive's checkpoint 2 catalog: 168.2, 109.1, 162.1 and 61.9 ppm.
- Our depths are the `exponential` rows of `eachVisit` in `data/reports/gj3929b_image_fit.json`. The tests compare them with `ownPpm` in each story's `basis`. Where the two error bars differ, the stories quote the larger.
- Paper depths are from the abstract of Xue et al. 2025 and Table 2 of Connors et al. 2026 (their main FN-PCA method). Predicted depths are from Table 4 of Connors et al.
