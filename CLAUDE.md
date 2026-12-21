# OrthoGen

The user turns DJI Mavic 3M (M3M) flights into co-registered RGB +
multispectral (MS) orthomosaics, to map clover nitrogen and write
variable-rate N prescriptions. The project is moving from an ODX harness to
its own pipeline: COLMAP for geometry, our code for bands, orthorectification
and blending, with ODX kept as the reference.

Read on demand: [docs/status.md](docs/status.md) (current state, decisions,
open risks, next actions), [docs/roadmap.md](docs/roadmap.md) (custom pipeline
phases and gates), [docs/assets.md](docs/assets.md) (machines, imagery, runs,
access), [README.md](README.md) (doc index).

## Rules

- **Processing runs on `office`**, not the laptop (16 GB RAM, no NVIDIA GPU).
  Access and folders: [docs/assets.md](docs/assets.md).
- Raw imagery and `work/` never go in git. The ODX reference run
  `combined_prewarp_60_full` is what the pipeline is judged against: don't
  overwrite or delete it.
- **Oblique frames (45° gimbal pitch) are for the surface model only.** Use
  them in SfM and dense stereo, never in blending or band calibration.
- **Radiometry is parked** (user, 2026-12-21). Keep pixel values as raw DN and
  don't build calibration until it is picked up again.
- Don't judge geometry by the georeferencing residual alone: with tight RTK
  priors it measures the prior. Use the checks in
  [docs/pipeline/architecture.md](docs/pipeline/architecture.md) → "How
  geometry is checked".
- In docs, mark claims as measured (with run, bands and capture count),
  reported (with source) or proposed.

## Workflow

- Findings go in `docs/pipeline/`, `docs/odx/` or `docs/reference/`; analysis
  scripts and their results in `analysis/`. Update the existing doc rather than
  adding one, link any new doc from `README.md`, and update `docs/status.md`
  (with the date) when the state or a decision changes. Tick tasks off in
  `docs/roadmap.md`.
- Run `python -P tools/docs-check/check_docs.py` after editing docs and fix
  what it reports.
- Claude memory is per machine. Use it only for user preferences and
  machine-local tips. Project knowledge belongs in the docs.
