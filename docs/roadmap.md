# Custom pipeline roadmap

What to build, in what order, and what has to be true before moving on. The
design is in [pipeline/architecture.md](pipeline/architecture.md); where things
stand today is in [status.md](status.md).

Status: **done**, **in progress**, **todo**, **parked**. Gates are
**proposed** until the user agrees them, and the numbers in them are targets,
not results.

Everything runs on office against `subset_test` until Phase 4, and is judged
against the ODX run `combined_prewarp_60_full` ([odx/runs.md](odx/runs.md)),
or `combined_prewarp_60_mapfix` for the MS bands.

## Order

Phase 1 gives the poses and surface that Phase 3 needs. Phase 2 can start any
time, because its metric can be tested on the ODX orthos that already exist.
Phase 3 can start on the ODX surface if Phase 1's is late.

**As of 2026-12-22**, Phases 1 to 3 are done, Phase 4 lacks only ground points, and Phase 5 has its one
command. Next in line: ground points, then radiometry.

## Phase 1: COLMAP geometry against ODX

*Question: can COLMAP replace ODX for poses and the surface model?*

| # | Task | Status |
|---|---|---|
| 1.1 | Pin the COLMAP version and image digest. Office has `colmap/colmap:latest`, which reports 4.3.0.dev0; 4.2.1 is the oldest release to use ([reference/software-landscape.md](reference/software-landscape.md) → "COLMAP") | done (2026-12-21) |
| 1.2 | Load the 60 RGB frames, nadir and oblique, with DJI intrinsics as the start and RTK positions and σ as priors | done (2026-12-21) |
| 1.3 | Solve. Compare the incremental and global mappers | done (2026-12-21) |
| 1.4 | Compare with ODX: cameras registered, camera positions and angles, intrinsics, reprojection error in pixels at the same scale, track length | done (2026-12-21) |
| 1.5 | Withheld-prior test, and a solve without the oblique frames | done (2026-12-21) |
| 1.6 | Dense stereo → DSM on ODX's grid. Difference map, median offset, spread, dome or tilt | done (2026-12-21) |
| 1.7 | Record time and peak memory. Office has 29 GB RAM and a 16 GB GPU | done (2026-12-21) |

**Result (2026-12-21):** yes, if the flight has oblique frames
([pipeline/colmap-vs-odx.md](pipeline/colmap-vs-odx.md)). Against the gate
below: cameras, withheld priors and dome or tilt are met. The DSM isn't: it is
5.7 cm below ODX's, 3.9 cm of it from the solved cameras and about 2 cm from
ODX's surface not matching its own cameras. Audited independently the same day.
**The user accepted the offset on 2026-12-21, so this phase is closed.**

**Gate (closed 2026-12-21, DSM offset accepted as an exception):** 60/60 cameras in one model; withheld cameras land within
5 cm of RTK horizontally; DSM within 3 cm of ODX at the median with no visible
dome or tilt; any larger difference explained.

## Phase 2: band geometry

*Question: is one fixed rig good enough for all four bands, and can we measure it?*

| # | Task | Status |
|---|---|---|
| 2.1 | Validate `tools/measure_align.py` (recovered, never tested), or replace it: shift a band by known amounts from 0.5 to 60 px and check it reports them | done (2026-12-21): rewritten and validated |
| 2.2 | Run it on both ODX orthos on office, to settle the "6 cm floor" | done (2026-12-21): real, a prewarp bug. Fixed, now 2.0–2.7 cm ([odx/band-alignment.md](odx/band-alignment.md)) |
| 2.3 | Fixed Green → RGB transform | done (Green only, 2026-12-21, [pipeline/band-geometry.md](pipeline/band-geometry.md)) |
| 2.4 | Fixed transforms for Red, RedEdge and NIR, tied through Green. Compare with DJI's `CalibratedHMatrix` | done (2026-12-21, four flights): works per flight, not across flights |
| 2.5 | Turn the transforms into rig poses, and test whether a speed × exposure-gap correction helps | done (2026-12-21): every MS frame has a 3D pose, with a fixed delay and rolling shutter |

**Gate (proposed):** every band within 1 MS pixel (2.6 cm) of RGB at p95 on
the nadir captures, with a metric that has passed 2.1.

## Phase 3: orthorectify and blend

*Question: does resampling once and blending ourselves beat the ODX ortho?*

| # | Task | Status |
|---|---|---|
| 3.1 | Orthorectify one RGB frame onto the DSM. Cross-check against Orthority | done (2026-12-21), checked against ODX instead of Orthority |
| 3.2 | The same for the MS bands, straight from raw, at 2.6 cm | done (2026-12-21) |
| 3.3 | Blend nadir frames only, weighted towards vertical views, no seam levelling. Oblique frames excluded by the ingest flag | done (2026-12-21) |
| 3.4 | Handle occlusion and canopy edges, if 3.3 shows ghosting | partly: hidden points are left out. Smeared trees at map edges and patch borders on crowns remain |
| 3.5 | Compare with the ODX ortho: band alignment, sharpness, seams, coverage | done (2026-12-22, [pipeline/ortho-vs-odx.md](pipeline/ortho-vs-odx.md)) |

**Gate (proposed):** bands within 1 MS pixel of RGB at p95 on the mosaic, no
worse than ODX on sharpness and coverage.

**Result (2026-12-22, [pipeline/ortho-vs-odx.md](pipeline/ortho-vs-odx.md)):** bands met (0.6–0.9 cm at p95). Sharpness: better than ODX below 6.5 cm,
a few per cent softer above. **Coverage not met**: 24,476 against 28,493 m², because oblique frames and
stretched fill are left out.

## Phase 4: scale and generalise

| # | Task | Status |
|---|---|---|
| 4.1 | Find the full 391-capture flight and copy it to office ([assets.md](assets.md) → "Imagery") | searched, not found; other flights of the same size used instead |
| 4.2 | Run the whole flight: tiling, memory, time | done (2026-12-22) on flights of 355 and 386 captures: about 32 min, 14 GB |
| 4.3 | Run a second site with other relief, speed or height, to test the fixed rig. Candidates found on office ([assets.md](assets.md) → "Imagery") | done (2026-12-22): four other flights, 50 to 150 m, with and without obliques |
| 4.3b | Solve a second flight with intrinsics held from this one, to see whether a calibration carries over | done (2026-12-21): 3.4 cm in height over 7 days |
| 4.4 | Surveyed ground points for absolute accuracy | todo |

**Gate (proposed):** the full flight runs unattended on office, and the band
gate from Phase 3 holds on a second site.

**Result (2026-12-22):** both met on the flights that stand in for the missing one. Two flights of the
same field agree to about 4 cm. Absolute accuracy (4.4) is open.

## Phase 5: package and store

| # | Task | Status |
|---|---|---|
| 5.1 | One Linux container and one command from flight folder to maps | one command done, using two pinned images; a single container todo |
| 5.2 | Cloud-optimised GeoTIFFs with a STAC catalogue in Azure Blob storage | todo |
| 5.3 | Run the same container on an Azure GPU machine, for when office is busy | todo |
| 5.4 | Tile server or Planetary Computer Pro, if browsing needs one | todo |

## Parked

| Item | Why | Pick up when |
|---|---|---|
| Radiometric calibration (black level, vignetting, exposure, sunlight sensor, panel) | User, 2026-12-21 | Before any map is used for nitrogen. Starting point: [reference/software-landscape.md](reference/software-landscape.md) → "Radiometry" |
| Canopy height from the surface model | Needs a bare-earth model | After Phase 4 |
| Gaussian splatting | Optimises appearance, not measurements | Only as a canopy-height experiment |
| Learned matchers (RoMa v2, LoMa) | SIFT is enough so far | If NIR or a second site fails in 2.4 or 4.3 |
