# Custom pipeline architecture

**Status: stages 1 to 6 are built and run on four flights** (2026-12-22). Results:
[ortho-vs-odx.md](ortho-vs-odx.md). Order of work and gates: [roadmap.md](../roadmap.md).

## Why our own

ODX gives good RGB geometry but can't make the combined product: it drops the
M3M's RGB when MS bands are present, aligns MS to RGB to only about 40 cm, and
its workaround (our prewarped carriers) resamples the MS twice and leaves the
blend out of our hands ([band-alignment.md](../odx/band-alignment.md)). We take
over the stages where that happens and use existing solvers for the rest.

## Running it

**Built 2026-12-21**, in [engine/](../../engine/run.sh). On office, one command takes a flight
folder to maps:

```bash
~/Projects/OrthoGen/work/engine_src/run.sh <flight folder> <run name>
```

`engine_src` is a copy of the repo's `engine/`; copy it again after changing the code.

- Running the same command again resumes a stopped run. `--from <stage>` redoes a stage and
  everything after it; `--hold` keeps the usual RGB lens instead of solving it.
- Each step runs in a container with a 14 GB memory limit (`MEM`) and waits its turn on
  `work/.heavy.lock`, so don't wrap the command in that lock.
- `--hold` is applied by itself when a flight has no oblique frames, or when the solved focal
  length is more than 10 px from 3705.

| Output in `work/<run name>/` | Contents |
|---|---|
| `rgb.tif` | RGB map, about 1.3 cm at 50 m, plus a transparency band |
| `ms.tif` | Red, Green, RedEdge, NIR in raw DN, about 2.6 cm, 0 = no data |
| `mask.tif` | Band 1: 0 nothing, 1 real surface, **2 surface filled in or extended, treat with care**. Band 2: number of frames that see the place |
| `dsm.tif` | Surface heights |
| `run.json` | Settings, quality checks, warnings, time and memory per step |

## Stages

| # | Stage | In → out | Tool |
|---|---|---|---|
| 1 | Ingest | Flight folder → captures with RTK position and σ, start lens, nadir/oblique flag | `ingest.py` |
| 2 | Geometry | RGB, nadir + oblique, with RTK priors → camera poses and RGB lens. Solved with a fixed lens first, then with the lens free | COLMAP, `priors.py`, `solved.py` |
| 3 | Surface | Poses + RGB, nadir + oblique → depth maps → DSM | OpenMVS depth maps, fused by `dense.py` |
| 4 | Band poses | A 3D pose for every MS frame: 53.6 ms of travel after RGB, 28.5 ms rolling shutter, a rotation per capture from Green, each band's rotation, focal length and lens fitted per flight ([band-geometry.md](band-geometry.md)) | `bands.py`, `rig.py` |
| 5 | Map | Each map pixel → surface point → sampled once in every nadir frame that sees it → average weighted by cos(angle)^60. Frames where a tree or roof hides the point are left out. The four MS bands share one set of frames and weights | `ortho.py` |
| 6 | Checks | Agreement between overlapping frames, band shift against RGB, focal length warning | `qa.py` |
| 7 | Deliver | Cloud-optimised GeoTIFF and catalogue entry | todo |

**OpenMVS replaced COLMAP for dense stereo** (measured 2026-12-21 on the test block): 56 s instead
of 28 min, with the surface 0.6 cm lower at the median and 1.3 cm spread. OpenMVS's own fusion
used over 13 GB on 60 frames, so ours is used.

Radiometric calibration will slot in before stage 5, on raw pixels. It is parked, so the maps
carry raw DN.

## Rules the design follows

- **RGB drives geometry.** It has four times the MS pixels and reconstructed
  far better in ODX ([runs.md](../odx/runs.md)).
- **Oblique frames shape the surface and nothing else** (user, 2026-12-21).
  They go into stages 2 and 3 and are left out of 4 and 5.
- **Each MS pixel is resampled once**, from the raw frame to the ground grid at
  the band's native GSD (about 2.6 cm). RGB is made at about 1.3 cm on a grid
  that nests with it.
- **Blending favours the most vertical view** and doesn't level seams per band.
  Per-band levelling distorts band ratios
  ([software-landscape.md](../reference/software-landscape.md) → "M3M work by others").
- **One set of poses and one DSM** feed both the RGB and the MS maps.

## Frames and conventions

- **Working frame:** solve in a local east-north-up frame, then convert poses and
  points to UTM zone 17N (WGS 84) minus a fixed whole-metre offset per project.
  Solving in UTM puts the ground 1.8 cm too high here, because UTM shrinks
  distances but not heights ([colmap-vs-odx.md](colmap-vs-odx.md)). The offset is stored with the project. **Orthorectification projects in
  the local frame too**: convert ground points to it first, because UTM poses
  misfit by about 0.1 px. ODX writes the same CRS for this field, but the
  cameras in its `reconstruction.json` miss the UTM scale (same doc).
- **Heights** are whatever DJI's `AbsoluteAltitude` holds, taken as is. ODX uses
  the same values, so the two compare directly. The vertical datum is unchecked.
- **Pixel centres:** COLMAP puts the centre of the first pixel at (0.5, 0.5),
  OpenCV at (0, 0). Convert at the boundary; a slip costs half a pixel.
- **Distortion:** DJI's `DewarpData` is a Brown model. Its matrices apply to
  undistorted pixels ([band-geometry.md](band-geometry.md)).
- **Orientation:** don't use the RGB `GimbalYawDegree` as is (same doc →
  "Metadata traps").

## How geometry is checked

COLMAP and ODX get the same RTK priors, so their camera positions will agree
even if the geometry is poor. Position agreement and the georeferencing
residual are therefore weak evidence. Use these as well:

1. **Withheld priors:** solve with the RTK priors of some cameras left out and
   measure how far those cameras land from their RTK positions.
2. **Surface agreement:** compare COLMAP's DSM with ODX's by median offset and
   spread, and look for a dome or tilt across the block.
3. **Intrinsics:** compare focal length and distortion between COLMAP, ODX and
   DJI. For this flight DJI gives 3713.3 px and the ODX reference run solved
   3703.9 px.
4. **Repeatability:** with and without the oblique frames, to see what they add.

Withheld priors can't see a focal length error: nadir-only solves passed that
test with the ground 2 to 3 m too low. Always pair it with 2 and 3. To check that
a surface belongs to its cameras, measure the parallax left between overlapping
orthorectified frames.

None of this proves absolute accuracy. That needs surveyed ground points.
