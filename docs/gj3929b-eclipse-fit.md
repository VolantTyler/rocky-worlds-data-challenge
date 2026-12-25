# How deep is GJ 3929 b's eclipse, and when does it happen?

**Measured from the JWST images ourselves, the eclipse is 140 ± 21 ppm deep and comes 13 minutes early.** Starting again from the raw detector readouts gives the same answer. That agrees with the archive's time and not with the 54 minutes in Connors et al. 2026. The difference appears when raw readouts are turned into images, and we do not yet know which setting causes it. The choice of noise correction still moves the depth from 103 to 174 ppm.

| Analysis of the same four eclipses | Depth (ppm) | Eclipse time vs circular orbit |
| --- | --- | --- |
| This project, from the images | 140 ± 21 | 13 min early (± 2) |
| This project, from the raw readouts | 136 ± 22 | 14 min early (± 2) |
| This project, from the team's fluxes | 161 ± 27 | 16 min early (+3, −5) |
| [MAST archive](https://archive.stsci.edu/hlsp/rocky-worlds), shared-depth fit | 142.5 ± 18.6 | 14 min early |
| [Connors et al. 2026](https://arxiv.org/abs/2606.07511) | 118 ± 22 | 54 ± 2 min early |

All five use the same starlight, so their differences come from the analysis. The error bars cannot be compared as if these were separate measurements.

## From the images

![Fit quality against eclipse time, and depth against aperture](figures/gj3929b-image-fit.png)

We summed the star's light in 15,758 images and repeated the fit with three noise corrections. Two of them follow Connors et al. At the 5-pixel aperture:

| Noise correction | Depth (ppm) | Eclipse time | 54 min early fits worse by (Δχ²) |
| --- | --- | --- | --- |
| Exponential ramp (main fit) | 140 ± 21 | 13.3 min early | 46 |
| Cubic | 115 ± 24 | 13.6 min early | 26 |
| Image patterns (FN-PCA) and a line | 157 ± 22 | 13.5 min early | 47 |

- **Aperture:** radii of 4 to 10 pixels all give 13 to 16 minutes early. At 3 pixels the cubic and image-pattern fits are too noisy to give a time.
- **One visit at a time:** leaving out any visit still gives 13 to 14 minutes early.
- **Could we have missed 54 minutes?** We planted 118 ppm eclipses 54 minutes early in the real noise, 200 times each for the exponential and image-pattern fits. We found 99% of them within 10 minutes, and none near 14.
- **A different orbit prediction?** No. The orbit used in the paper predicts eclipses only 1.2 minutes from ours.
- **Another analysis:** [Xue et al. 2025](https://arxiv.org/abs/2508.12516) used only the first two eclipses and a different pipeline. They found about 11 to 12 minutes early.

The next section looks for the cause. When the paper lets each visit have its own time, it finds 48, 57, 21 and 1 minutes early, and a depth of 137 ± 23. Its authors note that if the times really differ, their shared-time depth would be too shallow.

Our brightness matches the team's closely for visits 2 to 4, within 26 to 61 ppm in 10-minute averages. Visit 1 differs by a slow drift that depends on aperture size. Leaving visit 1 out gives 144 ppm at 13.2 minutes early, so it does not drive the result.

## From the raw readouts

The paper started from raw detector readouts and we had started from STScI's calibrated images. So we went back to the raw readouts for all four visits (33 GB) and made our own images: the brightness of a pixel is simply how fast its signal climbs during an exposure.

**Our raw images give the same eclipse.** At the 5-pixel aperture:

| Noise correction | Depth (ppm) | Eclipse time | 54 min early fits worse by (Δχ²) |
| --- | --- | --- | --- |
| Exponential ramp (main fit) | 136 ± 22 | 13.5 min early | 38 |
| Cubic | 111 ± 27 | 13.8 min early | 21 |
| Image patterns (FN-PCA) and a line | 149 ± 24 | 13.7 min early | 36 |

Radii of 4 to 10 pixels give 12 to 15 minutes early. Using only the late part of each exposure gives 13 to 14.

### Where the 54 minutes comes from

The authors [published their code and light curves](https://github.com/nicholasconnors/erebus), which let us swap one step at a time:

| Images | Cleanup and fit | Eclipse time | Depth (ppm) |
| --- | --- | --- | --- |
| Theirs | Their recipe, in our code | 51 min early | 127 ± 21 |
| Ours, from the raw readouts | The same recipe | 13 min early | 172 ± 21 |

So the fit is not the cause. The change comes from the images.

![Fit quality with each set of images, and one detector row jumping at file ends](figures/gj3929b-raw-check.png)

JWST splits each visit into several data files. Compared with ours, some detector rows in the authors' images jump in brightness exactly where one file ends and the next begins. The jumps reach 32 ppm of the star per pixel in visit 4 and 22 in visit 3, against 7 or less in mid-file. Added over a row, that can rival the eclipse. In visits 1 and 2 the rows also drift within files, by up to 27, so the pattern is less clear there.

**The exact cause is still open.**

- The file jumps are only part of it. Letting every file have its own brightness level does not bring their light curves back to 14 minutes.
- One lead is a row-by-row background removal in the Eureka! software. The settings bundled with the authors' code turn it on, and it is worked out separately for each file. We do not know whether those settings were used for the paper, which does not mention the step. Our own rough imitation of it left the eclipse at 12 minutes early and did not remove the file jumps, so this lead is weak.
- We have not run Eureka! itself, because it needs calibration files from a server we could not reach.

## From the team's fluxes

This was our first check. It used the archive's uncorrected fluxes and 32 noise corrections, which gave 98 to 193 ppm.

![Combined light curve and depth comparison](figures/gj3929b-eclipse-fit.png)

### The baseline curve drives the depth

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

### The eclipse time in this check

All 32 corrections put the eclipse 14 to 20 minutes early, including the cubic. In the main fit, 54 minutes early is worse by Δχ² = 30.

## Method

- **Images:** we use STScI's calibrated `calints` files. We replace bad pixels and brief spikes, subtract the background measured 12 to 20 pixels out, and sum a circle fixed on the star. The main fit is the same as for the fluxes.
- **Raw readouts:** we use the `uncal` files and take the average climb per readout, skipping the first five and the last, and ignoring sudden jumps. No calibration files are applied. Those are fixed corrections, so they can change the depth slightly but cannot move an eclipse in time.
- **Fluxes:** input is the archive's `rawFlux` and the star's position and width on the detector. The team's noise model, eclipse model and cleaned flux are never read.
- In both main fits each visit gets a line, an exponential settling ramp and the detector terms. The first 45 minutes of each visit are dropped.
- One depth and one eclipse time are shared by all visits. Any time within 80 minutes of a circular orbit is allowed, and so are negative depths.
- Error bars are widened where averaged residuals are noisier than random scatter predicts.

The main fit to the fluxes was chosen before seeing any depth from our own code, though the published depths were already known. Two things changed afterward:

- The first run searched only 30 minutes either side and used only the second half of visit 4. We widened both after learning of the paper's 54 minutes. The depth stayed at 161 ppm.
- We added the cubic after reading the paper.

The image work came last, when all of these results were known.

## Limits

- The quoted errors leave out the choice of baseline.
- Our raw images skip the detector's nonlinearity correction, which STScI's images include. Both give the same eclipse.
- Our version of the authors' recipe is a close copy, not their code. It gives 51 minutes where they report 54.
- Single visits say little alone, and visit 4 says least.
- The orbit's shape is fixed at rounded published values.

Reproduce with `python phase1_setup_and_ingest.py --download --fit --images --summary`. The first `--images` run streams 6.5 GB and keeps 160 MB. After that it takes about 2.5 minutes.

To repeat the raw check, add `--raw` after `--images` has been run once. It streams 33 GB, keeps 370 MB and then takes about a minute. To include the comparison, clone [the authors' repository](https://github.com/nicholasconnors/erebus) and add `--authors-copy` with its path.
