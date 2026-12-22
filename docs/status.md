# Project status

Read this page first: what works now, what was decided, what is still open.
Details live in the linked docs. Update the line you change, and keep the date
on it. Machines, imagery and runs: [assets.md](assets.md). Goal and fixed
inputs: [brief.md](brief.md).

Last full review: **2026-12-22**. Stage: our own pipeline works, one command from flight
folder to maps, run on five flights and audited. Waiting on: ground points, and radiometry.

## Where things stand

- **The engine works** ([pipeline/architecture.md](pipeline/architecture.md) → "Running it"). It
  makes an RGB map, a 4-band MS map in raw DN, a surface model and a quality report. 60 captures
  take 4.5 min on office, COLMAP and checks included, 386 take 32 min.
- **Bands sit on the RGB within one MS pixel** (p95) on all five flights: 0.6–0.9 cm on the test
  block, up to 1.7 cm on the others at 50 m, 3.8 cm at 150 m. ODX gives 3.6–4.6 cm on the test block
  ([pipeline/ortho-vs-odx.md](pipeline/ortho-vs-odx.md)).
- **Two flights of one field on the same day agree to about 4 cm**, 7 cm at p95 (same doc). That is
  the figure to use when comparing dates.
- **Rolling shutter is modelled** (28.5 ms readout). A joint bundle adjustment was tested and isn't
  worth it ([pipeline/band-geometry.md](pipeline/band-geometry.md) → "Rolling shutter").
- **Known faults:** smeared trees at map edges, patch borders on large crowns, less coverage than ODX.
- **ODX 3.8.8 solves a wrong focal length** on our test block and puts the ground 3 m off. The harness
  stays on 3.8.4 ([odx/runs.md](odx/runs.md) → "ODX 3.8.8").
- **Absolute accuracy has never been checked** against ground points.

| Phase ([roadmap.md](roadmap.md)) | Status |
|---|---|
| 1 COLMAP geometry against ODX | accepted 2026-12-21 |
| 2 Band geometry | done, gate met on the maps of all five flights |
| 3 Orthorectify and blend | done; band and fine-detail targets met, coverage not |
| 4 Scale and generalise | done for flights up to 386 captures; ground points to do |
| 5 Package and store | one command done; cloud storage to do |
| 6 Speed, memory and large maps | planned 2026-12-22, not started |

## Next actions

1. **Fly the test day with ground points** ([flight-guide.md](flight-guide.md) → "Test flights, in
   priority order"). Nothing else can settle absolute position and height (user).
2. Decide whether to pick up **radiometry**. It is the next thing standing between these maps and a
   nitrogen map (user).
3. Agree the gates for Phases 2 to 6, and whether less coverage than ODX is acceptable (user).
4. **Large maps** (user, 2026-12-22): test GLOMAP on large sets, then splitting and seaming
   ([roadmap.md](roadmap.md) → "Phase 6").
5. Engine: mark or cut smeared edges, and look at crowns.

## Decisions

- **2026-12-22: no joint bundle adjustment.** It didn't improve bands, focal length or withheld RTK.
  A fixed delay and readout time are used instead.
- **2026-12-21: OpenMVS does dense stereo**, not COLMAP: 1 min instead of 28 on the test block.
- **2026-12-21: the harness stays on ODX 3.8.4.**
- **2026-12-21: build our own pipeline** (user). COLMAP for geometry, our code
  for band placement, orthorectification and blending. ODX stays as the
  reference, not the product.
- **2026-12-21: the 5.7 cm DSM offset is accepted** (user), so Phase 1 is closed
  and COLMAP supplies the geometry. Which height is right stays open (risk 6).
- **2026-12-21: use COLMAP's cameras and surface together**, never COLMAP cameras
  on ODX's DSM (audit).
- **2026-12-21: radiometry is parked** (user). Maps stay in raw DN for now.
- **2026-12-21: oblique frames are for the surface model only** (user). They
  stay out of blending and band calibration.
- **2026-12-21: processing runs on office** (user), Azure later. Maps will be
  stored in Azure.
- **2026-12-21: no splatting for index maps.** It optimises appearance, not
  measurements.
- **2026-10-06: the harness moved to Linux**, inside the `webodm/nodeodx:gpu`
  container. Windows still works on the WebODM Desktop install.
- **2026-09-23: ECC stays the default for the ODX prewarp.** Feature matching
  was more robust per capture but no better on the ODX ortho
  ([odx/band-alignment.md](odx/band-alignment.md)). The custom pipeline is
  expected to replace both with a fixed transform. The comparison behind this had the prewarp
  bug in both methods and hasn't been repeated.

## Open risks

1. **The reference run's MS bands have the prewarp bug.** Compare RGB, poses and
   surface with `combined_prewarp_60_full`, but MS maps with
   `combined_prewarp_60_mapfix`.
2. **Absolute position and height are unchecked.** COLMAP and ODX differ by about 5 cm in height, and
   repeat flights by about 4 cm (roadmap 4.4).
3. **Geometry depends on the oblique frames.** Without them the engine holds the focal length at
   3705 px. Solved values on other flights ranged from 3703.5 to 3709.7, and 5 px is about 7 cm of height at 50 m.
4. **Bands move against each other**, between flights by up to 3.8 MS px and slowly within a flight.
   Cause unknown. The engine fits both, but needs enough matches to do so.
5. **Band alignment around trees is weak**, and the mask doesn't flag every bad pixel.
6. **Memory is close to the limit on large flights:** the surface step reached 13.7 of 14 GB on 355
   captures. Flights over about 400 captures are untested. Roadmap Phase 6 is for this.
7. **The office COLMAP image is a development build** (4.3.0.dev0), pinned by digest. Repeat the
   Phase 1 solve before changing it.
8. **The full 391-capture test flight is missing** ([assets.md](assets.md) → "Imagery"). Other flights
   of that size have stood in for it.
