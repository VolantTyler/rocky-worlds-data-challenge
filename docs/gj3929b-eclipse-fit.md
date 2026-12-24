# How deep is GJ 3929 b's eclipse?

**Our answer: 161 ± 27 ppm.** Different reasonable noise corrections give 151 to 193 ppm.

| Analysis of the same four eclipses | Depth (ppm) | Eclipse time vs circular orbit |
| --- | --- | --- |
| This project | 161 ± 27 | 16 min early (+3, −5) |
| [MAST archive](https://archive.stsci.edu/hlsp/rocky-worlds), shared-depth fit | 142.5 ± 18.6 | 14 min early |
| [Connors et al. 2026](https://arxiv.org/abs/2606.07511) | 118 ± 22 | 54 ± 2 min early |

We agree with the archive on both depth and time. We are 43 ppm deeper than the paper. All three use the same starlight, so their differences come from the analysis, and the error bars cannot be compared as if they were separate measurements.

![Combined light curve and depth comparison](figures/gj3929b-eclipse-fit.png)

## Timing is the main disagreement

The depth depends strongly on when the eclipse is assumed to happen. In our fit:

| Assumed time | Depth (ppm) | Fit worse by (Δχ²) |
| --- | --- | --- |
| 14 min early (archive) | 164 | 0 |
| On time, circular orbit | 96 | 24 |
| 54 min early (paper) | 72 | 30 |

These fluxes strongly prefer the archive's time. The paper made its own fluxes from the images, so this does not show which one is right.

## Method

- Input is the archive's `rawFlux` and the star's position and width on the detector. The team's noise model, eclipse model and cleaned flux are never read.
- Each visit gets its own baseline: a line, an exponential settling ramp and the detector terms. The first 45 minutes of each visit are dropped.
- One depth and one eclipse time are shared by all visits. Any time within 80 minutes of a circular orbit is allowed, and negative depths are allowed.
- Error bars are widened where averaged residuals are noisier than random scatter predicts.

The noise correction was chosen before seeing any depth from our fit, though the published depths were already known. One thing changed afterward. The first run searched only 30 minutes either side and used only the second half of visit 4. We widened both after learning of the paper's 54 minutes. The depth stayed at 161 ppm.

## Checks

- **24 noise corrections:** 151 to 170 ppm with an exponential ramp, 151 to 162 with a quadratic, 179 to 193 with only a straight line. Times stay between 14 and 17 minutes early.
- **Leaving out one visit:** 150 to 171 ppm. Without visit 3 the time moves to 28 minutes early.
- **Planted eclipses:** we removed the eclipse, shuffled the real noise and planted known ones, 200 times each.

| Planted (ppm) | Average found | Scatter | Quoted error | Time within 10 min |
| --- | --- | --- | --- | --- |
| 0 | 14 | 38 | 44 | does not apply |
| 100 | 96 | 50 | 36 | 83% |
| 160 | 168 | 29 | 26 | 99% |

At our depth the fit reads about 7 ppm high and the true scatter is about 29 ppm, slightly above the quoted 27.

## Limits

- The photometry is the Rocky Worlds team's. This checks the noise correction and fit, not the step from images to fluxes.
- Visits 2 and 4 say little alone. Most of the signal comes from visits 1 and 3.
- The orbit's shape is fixed at rounded published values.
- The paper's numbers come from its abstract and search excerpts. The full text was not read.

Reproduce with `python phase1_setup_and_ingest.py --download --fit --summary`.
