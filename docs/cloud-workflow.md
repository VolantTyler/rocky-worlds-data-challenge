# Cloud Workflow

This repository is meant to support both local data work and cloud dashboard editing.

## What works well in a cloud thread

- Editing `dashboard/` React components, Tailwind classes, and layout.
- Updating `dashboard/src/data/rockyWorldsSummary.json` by running the pipeline with `--summary`.
- Running lightweight frontend checks after dependencies are installed.
- Reviewing docs, architecture notes, and planned pipeline outputs.

## What should stay local unless cloud secrets are configured

- Kaggle authentication.
- Downloading the Kaggle challenge data. The public MAST data needs no login.
- Inspecting private or large raw data files.
- Running analysis steps that depend on uncommitted local data.

## Remote setup for dashboard work

From the repository root:

```bash
npm --prefix dashboard install
npm run dashboard:dev
```

If a cloud environment blocks npm registry access with `403`, that is an environment or registry-auth problem, not proof that the project cannot run remotely. The practical options are:

- use a cloud environment with normal npm registry access,
- commit a lockfile from a successful local install so dependency resolution is stable,
- vendor or prebuild the dashboard only if registry access remains permanently blocked,
- keep dashboard edits in cloud and run the final build locally.

## Data handoff pattern

The dashboard reads a small committed file, `dashboard/src/data/rockyWorldsSummary.json`. Regenerate it from the public MAST files:

```bash
.venv/bin/python phase1_setup_and_ingest.py --download --summary
```

This needs network access to `archive.stsci.edu`.
