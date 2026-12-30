# Can we see LHS 1140 b's heat?

**Not clearly yet. Four eclipses measured from the JWST images give a depth of 49 ± 34 ppm.** A dark, airless planet should give about 77 ppm, and one whose air or ice keeps the day side cool about 30. Our result is compatible with both. It is also only 1.5 error bars from no signal at all.

The fourth eclipse, from December 6, 2026, had no depth in the archive when we did this (December 27, 2026).

![Combined light curve, and depth from each eclipse](figures/lhs1140b-image-fit.png)

| Eclipse | Star | This project (ppm) | [MAST archive](https://archive.stsci.edu/hlsp/rocky-worlds) (ppm) |
| --- | --- | --- | --- |
| 1, July 10, 2026 | Flare during the eclipse | 165 ± 75 | 157 ± 51 |
| 2, August 4, 2026 | Flare just before the eclipse | 73 ± 134 | −26 ± 69 |
| 3, November 11, 2026 | Calm | 70 ± 53 | 86 ± 110 |
| 4, December 6, 2026 | Calm | −20 ± 51 | none yet |
| All four together | | **49 ± 34** | none yet |

If the depth cannot be negative, it is below 105 ppm with 95% confidence, for this noise correction.

## How it compares with predictions

| Depth | Fits worse than our best by (Δχ²) |
| --- | --- |
| 0 ppm, no heat | 2.1 |
| 30 ppm, heat shared by air, or an icy surface | 0.3 |
| 77 ppm, dark rock | 0.6 |

A difference of 4 is about two error bars, so none of these is ruled out. The predictions are our own estimates, worked out in [observation-stories.md](observation-stories.md).

## What limits the answer

**The flares.** The two calm visits alone give 23 ± 37 ppm. The two with flares give 148 ± 66. We leave out each flare's rise and fit its fade together with the eclipse, but a fade and an eclipse can imitate each other. In visit 2, a 32-minute fade with a depth of −91 ppm and a 64-minute fade with 112 ppm describe the data almost equally well.

**The noise correction.** We tried 54 combinations:

| Baseline | Flare fade fitted (ppm) | First hour of the fade cut out (ppm) |
| --- | --- | --- |
| Exponential ramp (main fit) | 49 to 71 | −56 to −22 |
| Quadratic | 37 to 84 | −25 to 26 |
| Straight line | 71 to 139 | −39 to 40 |

To see which to trust, we planted 77 ppm eclipses in the drift and flares of our main fit and measured them with other recipes, 100 times each:

| Recipe | Average found (ppm) |
| --- | --- |
| Main fit | 79 |
| Quadratic | 95 |
| Straight line | 162 |
| First hour of the fade cut out | 33 |

- Cutting out an hour reads low, because the flares last longer than that and the leftover light fills in the eclipse. We do not use those results.
- A straight line reads high if the detector really settles exponentially. With 45 minutes dropped it also describes the calm visits clearly worse (BIC higher by 37), but dropping 90 minutes removes that difference.
- This test takes our main fit as the truth, so it cannot prove that fit right. The quadratic describes the calm visits about as well, and better if 90 minutes are dropped (BIC lower by 17). It gives 79 to 84 ppm for all four visits when the detector terms are included.

**The eclipse time.** We assume a circular orbit. The orbit's stretch is only known to be below 0.043 ([Cadieux et al. 2024](https://arxiv.org/abs/2310.15490), 95% confidence), and that would allow the eclipse to move by up to 16 hours either way. Each visit lasts under 9 hours, so the eclipse could fall outside the data. Moving it by up to 120 minutes gave no convincing dip at any other time: the best positive depth improves on no eclipse by Δχ² = 2.8, close to the expected time. This limit applies to any analysis of these visits.

## Checks

- **Planted eclipses:** we put eclipses of 0, 30 and 77 ppm into the real noise, 200 times each. We got back 3, 31 and 79 on average, and the quoted error covered the truth 69 to 71% of the time, as it should. The noise is reused from our own fit, so this can miss very slow drifts.
- **Aperture:** radii of 3 to 10 pixels give 49 to 72 ppm. The 5 pixels chosen beforehand happen to give the lowest.
- **Leaving out a visit:** 23, 49, 37 and 101 ppm without visits 1, 2, 3 and 4.
- **Brightness:** after the first 50 minutes, our 5-pixel brightness matches the archive's within 28, 100 and 110 ppm (visits 1, 2 and 3) in 10-minute averages.

## What would settle it

The program [plans nine eclipses](https://www.stsci.edu/jwst-program-info/download/jwst/pdf/12498/). If the calm visits are typical, nine like them would bring the error to about 17 ppm. That would separate 30 from 77 ppm by almost three error bars, before counting the noise correction.

## Method

- We use STScI's calibrated `calints` images from JWST program 12498, and the same photometry as for [GJ 3929 b](gj3929b-eclipse-fit.md): repair bad pixels, subtract the background, and sum a 5-pixel circle on the star.
- Each visit gets a line, an exponential settling ramp and terms for the star's position and width. The first 45 minutes are dropped.
- We leave out minutes −13 to 4 (visit 1) and −97.5 to −84 (visit 2), counted from the expected eclipse. Each flare's fade is one exponential lasting 4 to 180 minutes.
- One depth is shared by all visits. Negative depths are allowed.
- Error bars average over the ramp and fade times, and are widened where averaged residuals are noisier than random scatter predicts.
- The orbit and planet size are from Cadieux et al. 2024. We add 1.6 minutes for the extra distance light travels from behind the star.

We fixed the main recipe after looking at the light curves but before computing any depth. The archive's three depths were already known. The planted-eclipse tests were chosen afterward.

Reproduce with `python phase1_setup_and_ingest.py --lhs1140b --summary`.
