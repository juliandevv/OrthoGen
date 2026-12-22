# OrthoGen: RGB + multispectral orthomosaics from the Mavic 3M

Turns DJI Mavic 3M flights into orthomosaics whose RGB and four multispectral
bands sit on one co-registered grid, for vegetation-index maps.

Start with **[docs/status.md](docs/status.md)** (current state, decisions, open
risks, next actions), **[docs/roadmap.md](docs/roadmap.md)** (the custom
pipeline, phase by phase) and **[docs/assets.md](docs/assets.md)** (machines,
imagery, runs, access).

## Docs

| Doc | Contents |
|---|---|
| [brief.md](docs/brief.md) | Goal and scope, the M3M camera rig, the test flight |
| [flight-guide.md](docs/flight-guide.md) | How to fly the M3M for good maps, test flights that would answer our open questions, field checklist |

**Custom pipeline** (`docs/pipeline/`)

| Doc | Contents |
|---|---|
| [architecture.md](docs/pipeline/architecture.md) | Stages from raw images to stored maps, what each one takes and gives, which tool does it, how geometry is checked, frames and conventions |
| [colmap-vs-odx.md](docs/pipeline/colmap-vs-odx.md) | Phase 1 result: COLMAP against the ODX reference for poses and surface, the setup to use, what the oblique frames contribute, time and memory |
| [ortho-vs-odx.md](docs/pipeline/ortho-vs-odx.md) | Phase 3 result: our orthophoto against ODX 3.8.8, for band alignment, detail, position and coverage |
| [band-geometry.md](docs/pipeline/band-geometry.md) | How the MS bands sit relative to the RGB: DJI's matrices, the fixed-homography measurement, exposure gap, rolling shutter, oblique frames, metadata traps |

**ODX harness, the reference** (`docs/odx/`)

| Doc | Contents |
|---|---|
| [harness.md](docs/odx/harness.md) | Running ODX from this repo on Linux and Windows: commands, code map, launch gotchas, limits we hit |
| [runs.md](docs/odx/runs.md) | Log of every ODX run on `subset_test`: settings, times, geometry numbers, the Linux port |
| [band-alignment.md](docs/odx/band-alignment.md) | RGB↔MS placement study: ODX's own alignment, ECC prewarp, feature matching, the 60-capture ortho comparison, and corrections to it |

**Reference** (`docs/reference/`)

| Doc | Contents |
|---|---|
| [software-landscape.md](docs/reference/software-landscape.md) | State of ODX/ODM, COLMAP, OpenMVS, orthorectifiers, matchers, M3M radiometry code and Azure storage, with sources (December 2026) |

## Analysis and tools

| Path | Contents |
|---|---|
| [engine/](engine/run.sh) | **The mapping engine**: one flight folder to RGB and MS maps ([architecture.md](docs/pipeline/architecture.md) → "Running it") |
| [analysis/band-geometry/](analysis/band-geometry/band_strategies.py) | Phase 2: band matches, fixed transforms, exposure gap, and a second flight in COLMAP, run on office in `work/band_60/`; results in `results/`. `fixed_offset.py` is the first, Green-only test |
| [analysis/ortho-metric/](analysis/ortho-metric/validate.py) | Tests of `tools/measure_align.py` with known shifts, and the trace of the 6 cm offset to the prewarp; results in `results/` |
| [analysis/colmap-vs-odx/](analysis/colmap-vs-odx/common.py) | Phase 1 scripts, run on office in `work/colmap_60/`: solves (`01_` to `05_*.sh`), comparisons with ODX, independent bundle adjustment; results in `results/` |
| [analysis/ortho-build/](analysis/ortho-build/ortho.py) | Phases 2.5 and 3: 3D band poses, our orthophoto, and every comparison with ODX, run on office in `work/ortho_60/`; results in `results/` |
| [analysis/engine-audit/](analysis/engine-audit/bands_check.py) | Independent audit of the engine: band shifts with a second matcher, ODX comparison, repeat flights, surface height; results in `results/` |
| [analysis/rig-ba/](analysis/rig-ba/RESULT.md) | Rolling shutter and joint bundle adjustment on four flights, run on office in `work/rigba_60/`; write-up in `RESULT.md` |
| `orthogen/`, `orthogen.sh`, `orthogen.bat` | The ODX harness ([harness.md](docs/odx/harness.md)) |
| `tools/container.sh`, `tools/inspect.sh`, `tools/inspect.bat` | Run a project script, or the cross-band inspection tool, on the ODX Python |
| `tools/sample_resources.sh` | Log a container's CPU, memory and GPU use |
| `tools/measure_align.py` | Band alignment on an ortho, tile by tile. Validated 2026-12-21 ([band-alignment.md](docs/odx/band-alignment.md)) |
| `tools/downsample_ms_ortho.py` | Resample an ortho's MS bands to their native GSD |
| [tools/docs-check/](tools/docs-check/check_docs.py) | `check_docs.py`: broken links, `→ "Section"` references, docs and tools missing from this README. Run after editing docs |

## Quick start (office, Linux)

```bash
cd ~/Projects/OrthoGen
./orthogen.sh doctor
./orthogen.sh combined-sfm --prewarp --full --name my_run
```
