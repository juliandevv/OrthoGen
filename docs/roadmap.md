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
command. Next in line: Phase 6 (speed, memory and large maps), starting with GLOMAP. Ground points
(4.4) wait for a flight, and radiometry is parked.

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

## Phase 6: speed, memory and large maps

*Question: can the engine map thousands of captures on office without running out of memory or
leaving visible seams?* Added 2026-12-22 (user).

Where it stands (measured 2026-12-21 on office, 14 GB limit per container; times from the `eng_*`
runs, memory the higher of `eng_*` and `audit_*fix`):

| Step | 60 captures | 355 | 386 (no obliques) | Peak memory |
|---|---|---|---|---|
| COLMAP features and matching | 18 s | 71 s | 70 s | 1.1 GB, and nearly all 16 GB of the GPU |
| COLMAP solve | 28 s | 457 s | 333 s | 2.7 GB |
| Dense stereo | 55 s | 340 s | 371 s | 7 GB |
| Surface from depth maps | 25 s | 157 s | 154 s | **13.7 GB** |
| Band matching | 57 s | 284 s | 339 s | 12.2 GB at every flight size |
| Orthophoto | 42 s | 275 s | 415 s | 12.5 GB |
| Quality check | 32 s | 125 s | 135 s | 6.4 GB |

- **The solve grows fastest:** 6 times the captures took 16 times as long. The other steps grow about
  in line with the captures or slower, apart from the orthophoto on the 386-capture flight.
- **At 386 captures the solve is only 18 % of the time**, so a faster solver saves little there. It
  should matter at thousands.
- **Memory runs out in our own steps, not in COLMAP.** The surface step holds the whole map in memory.

| # | Task | Status |
|---|---|---|
| 6.1 | Test sets: the 355 and 386-capture flights alone, then solved together (741), then a real flight set of 1000 or more captures, to be found or flown | todo |
| 6.2 | GLOMAP against the current solver on those sets: time, memory, cameras solved, focal length, withheld RTK, surface height. It is COLMAP's `global_mapper`, already in our pinned image. It takes no RTK, so `pose_prior_mapper` has to follow it. On the test block both gave the same cameras in the same time ([pipeline/colmap-vs-odx.md](pipeline/colmap-vs-odx.md) → "Cameras") | todo |
| 6.3 | Take several flight folders as one map. A large field needs several batteries, and each flight needs its own band fit | todo |
| 6.4 | Surface step: write the map block by block instead of holding it in memory | todo |
| 6.5 | Split and seam, first way: one solve for the whole field, then surface and orthophoto in overlapping parts. All parts share the same cameras, so seams should not show | todo |
| 6.6 | Split and seam, second way: solve each part separately, line parts up on shared frames and RTK, blend across the overlap. Only if one solve gets too slow or too big, because parts can then disagree. Two flights of one field differed by about 4 cm | todo |
| 6.7 | Seam test: run one flight whole and in parts, then compare position, height, bands and brightness across the seams, by numbers and by eye | todo |
| 6.8 | Speed: profile band matching, orthophoto and stereo, which are 59 % of the time at 386 captures. Try the GPU for the first two | todo |

Order: 6.1 and 6.2 first, since they decide between 6.5 and 6.6. 6.4 is needed either way.

**Gate (proposed):** 1000 captures run unattended within 14 GB; time per capture no higher than at 386
(5 s); the split map within 1 RGB pixel (1.3 cm) of the unsplit one at p95, with no seam visible;
bands still meet the Phase 3 gate.

## Parked

| Item | Why | Pick up when |
|---|---|---|
| Radiometric calibration (black level, vignetting, exposure, sunlight sensor, panel) | User, 2026-12-21 | Before any map is used for nitrogen. Starting point: [reference/software-landscape.md](reference/software-landscape.md) → "Radiometry" |
| Canopy height from the surface model | Needs a bare-earth model | After Phase 4 |
| Gaussian splatting | Optimises appearance, not measurements | Only as a canopy-height experiment |
| Learned matchers (RoMa v2, LoMa) | SIFT is enough so far | If NIR or a second site fails in 2.4 or 4.3 |
