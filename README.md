# Rocky Worlds Data Challenge

Monorepo for the Rocky Worlds DDT Data Challenge proof of concept.

The repository intentionally keeps the local data-science pipeline and the dashboard display together:

- `phase1_setup_and_ingest.py` and `rocky_worlds_data_challenge/` contain the Python pipeline scaffold.
- `dashboard/` contains the Vite, React, and Tailwind dashboard that can be edited from cloud coding threads.
- `data/` contains local runtime outputs, validation reports, and placeholder folders. Raw challenge data and secrets are not committed.

## Recommended workflow

Use this repository as the single source of truth. The older empty `rocky-worlds-ddt` repo can be retired or archived after this repo is pushed.

Cloud threads are a good fit for dashboard work because the UI uses a committed summary of the real data. The pipeline also runs in a cloud thread whose environment allows `archive.stsci.edu`. Only Kaggle downloads need your own login.

## Python pipeline

Create a virtual environment (Python 3.11 or newer) and install dependencies:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Initialize the data folders and manifest:

```bash
.venv/bin/python phase1_setup_and_ingest.py --init
```

Download the public JWST data, check it, and update the dashboard summary:

```bash
.venv/bin/python phase1_setup_and_ingest.py --download
.venv/bin/python phase1_setup_and_ingest.py --inventory --validate --scan --summary
```

No login is needed. The files come from the [Rocky Worlds page at MAST](https://archive.stsci.edu/hlsp/rocky-worlds): four real eclipses of GJ 3929 b and three of LHS 1140 b, each with the Rocky Worlds team's published depth.

Some things to know about these files:

- A few exposures have no flux, and the fourth GJ 3929 b eclipse has a 16-minute gap. The validation report lists both.
- The first two LHS 1140 b visits contain a large brightening, modeled by the team and removed on the dashboard.
- `rawFlux` is uncorrected. `cleanedFlux` has the team's noise model divided out, and is blank where they discarded data.

The Kaggle challenge took entries until August 28, 2026. Its simulated LHS 1140 b data is separate from the MAST files. To fetch it, log in and choose the Kaggle source:

```bash
mkdir -p .kaggle
KAGGLE_CONFIG_DIR="$PWD/.kaggle" .venv/bin/kaggle auth login
.venv/bin/python phase1_setup_and_ingest.py --download --source kaggle
```

Run the tests with `.venv/bin/python -m unittest discover tests`.

Generated artifacts include:

- `data/raw/inventory.csv`
- `data/reports/validation_report.json`
- `dashboard/src/data/rockyWorldsSummary.json`

## Independent eclipse measurement

```bash
.venv/bin/python phase1_setup_and_ingest.py --fit --images --summary
```

`--images` measures GJ 3929 b's brightness from the JWST images themselves, then fits the eclipse depth and time. The first run streams 6.5 GB and keeps 160 MB. `--fit` does the same fit on the Rocky Worlds team's uncorrected fluxes. Both write a report to `data/reports/` and a figure. `--raw` repeats the measurement from the raw detector readouts (it streams 33 GB, so expect a wait). See [docs/gj3929b-eclipse-fit.md](docs/gj3929b-eclipse-fit.md) for the method, results and limits.

![Fit quality against eclipse time, and depth against aperture](docs/figures/gj3929b-image-fit.png)

### LHS 1140 b

```bash
.venv/bin/python phase1_setup_and_ingest.py --lhs1140b --summary
```

This measures four eclipses of LHS 1140 b from the images, including one from December 6, 2026 that the archive has not published a depth for. The first run streams 14 GB and keeps 90 MB. After that it takes under a minute. See [docs/lhs1140b-eclipse-fit.md](docs/lhs1140b-eclipse-fit.md).

## Dashboard

The dashboard is isolated under `dashboard/` so cloud threads can make UI changes without touching local-only data credentials.

Install and run it from the repository root:

```bash
npm --prefix dashboard install
npm --prefix dashboard run dev
```

Or use the root convenience scripts:

```bash
npm run dashboard:dev
npm run dashboard:build
```

The dashboard reads `dashboard/src/data/rockyWorldsSummary.json`, which `--summary` writes. Its depths are the Rocky Worlds team's published values. It also shows this project's own measurements, and marks the one eclipse where only ours exists.

Each observation has a "What does this mean?" button with a plain-language story, kept in `dashboard/src/data/stories.json`. See [docs/observation-stories.md](docs/observation-stories.md) to add one for a new observation.

## Cloud thread guidance

See `docs/cloud-workflow.md` for the intended split between cloud-safe dashboard work and local-only data work.
