# How deep is GJ 3929 b's eclipse?

**Our main fit gives 161 ± 27 ppm, but the noise correction matters as much as the error bar.** Across 32 corrections the answer runs from 98 to 193 ppm.

| Analysis of the same four eclipses | Depth (ppm) | Eclipse time vs circular orbit |
| --- | --- | --- |
| This project, main fit | 161 ± 27 | 16 min early (+3, −5) |
| [MAST archive](https://archive.stsci.edu/hlsp/rocky-worlds), shared-depth fit | 142.5 ± 18.6 | 14 min early |
| [Connors et al. 2026](https://arxiv.org/abs/2606.07511) | 118 ± 22 | 54 ± 2 min early |

All three use the same starlight, so their differences come from the analysis. The error bars cannot be compared as if these were separate measurements.

![Combined light curve and depth comparison](figures/gj3929b-eclipse-fit.png)

## The baseline curve drives the depth

The baseline is the smooth curve that stands for detector and star drift. Changing it moves our answer more than anything else we tried:

| Baseline | Depth range (ppm) |
| --- | --- |
| Straight line | 179 to 193 |
| Exponential ramp (main fit) | 152 to 170 |
| Quadratic | 151 to 162 |
| Cubic | 98 to 132 |

Connors et al. mainly remove noise using patterns in the image pixels, which gives their 118. They also tried a cubic and got 126 ± 25. With a cubic we land near both.

A cubic can bend into the eclipse and absorb part of it, so we tested it. We removed the eclipse, shifted the real noise in time and planted known ones, 200 times each:

| Baseline | Planted (ppm) | Average found | Scatter | Quoted error | Time within 10 min |
| --- | --- | --- | --- | --- | --- |
| Exponential | 0 | 14 | 38 | 44 | does not apply |
| Exponential | 100 | 96 | 50 | 36 | 83% |
| Exponential | 160 | 168 | 29 | 26 | 99% |
| Cubic | 120 | 94 | 77 | 47 | 84% |
| Cubic | 160 | 148 | 62 | 40 | 95% |

The cubic reads 12 to 26 ppm low with about twice the scatter. That favors the exponential, but does not rule out the shallower depths. Each test reuses noise left by its own baseline, so it cannot tell which baseline is true. A standard score that penalizes extra parameters (BIC) prefers the simpler line and quadratic to both, and it ignores slow noise.

## The eclipse time is a separate disagreement

| Assumed time | Depth in our main fit (ppm) | Fit worse by (Δχ²) |
| --- | --- | --- |
| 14 min early (archive) | 164 | 0 |
| On time, circular orbit | 96 | 24 |
| 54 min early (paper) | 72 | 30 |

All 32 corrections put the eclipse 14 to 20 minutes early, including the cubic. The paper made its own fluxes from the images, so this does not show which time is right. When the paper lets each visit have its own time, it finds 48, 57, 21 and 1 minutes early, and a depth of 137 ± 23. The authors note that if the times really differ, their shared-time depth would be too shallow.

## Method

- Input is the archive's `rawFlux` and the star's position and width on the detector. The team's noise model, eclipse model and cleaned flux are never read.
- In the main fit each visit gets a line, an exponential settling ramp and the detector terms. The first 45 minutes of each visit are dropped.
- One depth and one eclipse time are shared by all visits. Any time within 80 minutes of a circular orbit is allowed, and so are negative depths.
- Error bars are widened where averaged residuals are noisier than random scatter predicts.

The main fit was chosen before seeing any depth from our own code, though the published depths were already known. Two things changed afterward:

- The first run searched only 30 minutes either side and used only the second half of visit 4. We widened both after learning of the paper's 54 minutes. The depth stayed at 161 ppm.
- We added the cubic after reading the paper.

## Limits

- The quoted ± 27 leaves out the choice of baseline.
- The photometry is the Rocky Worlds team's. This checks the noise correction and fit, not the step from images to fluxes.
- Visits 2 and 4 say little alone. Leaving out any one visit gives 150 to 171 ppm.
- The orbit's shape is fixed at rounded published values.

Reproduce with `python phase1_setup_and_ingest.py --download --fit --summary`.
