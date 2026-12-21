# Project status

Read this page first: what works now, what was decided, what is still open.
Details live in the linked docs. Update the line you change, and keep the date
on it. Machines, imagery and runs: [assets.md](assets.md). Goal and fixed
inputs: [brief.md](brief.md).

Last full review: **2026-12-21**. Stage: ODX harness working, custom pipeline
designed, Phase 1 (COLMAP geometry) accepted, Phase 2
(band geometry) measured. Phase 3 not started, waiting for the user's go-ahead.

## Where things stand

- **ODX harness works on office** (2026-10-06): all 60 test captures, RGB + 4
  MS bands, dense surface and DSM in 8.6 min with ODX 3.8.4. This run,
  `combined_prewarp_60_full`, is the reference
  ([odx/runs.md](odx/runs.md) → "Linux port").
- **RGB geometry is good.** 60/60 cameras, one model, normalised reprojection
  error 0.109. Absolute accuracy has never been checked against ground points.
- **MS sits on the RGB to 2.0–2.7 cm (median) in the ODX ortho**, 4–8 cm at p95
  (2026-12-21, run `combined_prewarp_60_mapfix`). The earlier 6 cm was a bug in our
  prewarp, now fixed ([odx/band-alignment.md](odx/band-alignment.md)).
- **One fixed transform maps Green onto RGB** to a median 0.54 px (0.7 cm) at
  the frame centre and 2.1 px at worst, over all 53 nadir captures ([pipeline/band-geometry.md](pipeline/band-geometry.md)).
- **All four bands fit within one MS pixel at p95 on the test block** with one
  transform each (2026-12-21). On three other flights that fails without a fit per
  flight, a motion correction with a 55 ms gap (tags say 27), and a real 3D pose
  for anything tall (same doc).
- **COLMAP can replace ODX for geometry on this block, given oblique frames**
  (2026-12-21, [pipeline/colmap-vs-odx.md](pipeline/colmap-vs-odx.md)). 60/60
  cameras, withheld cameras within 2.6 cm of RTK, no dome. Its DSM is 5.7 cm below ODX's, and without ground points we can't
  say which is right. **Audited the same day:** numbers reproduced, explanations
  corrected. COLMAP's cameras and surface agree to 0.3 cm, ODX's to 2.4 cm.
- **Custom pipeline:** designed ([pipeline/architecture.md](pipeline/architecture.md)).
  Geometry is tested; nothing after it is built.

| Phase ([roadmap.md](roadmap.md)) | Status |
|---|---|
| 1 COLMAP geometry against ODX | **accepted** 2026-12-21, with the 5.7 cm DSM offset |
| 2 Band geometry | all bands measured on four flights; 3D rig poses to do |
| 3 Orthorectify and blend | todo, can start on COLMAP's poses and DSM |
| 4 Scale and generalise | todo |
| 5 Package and store | todo |

## Next actions

**Don't start the next stage until the user says so** (user, 2026-12-21).

1. Phase 2, task 2.5: build 3D MS poses, then Phase 3 on COLMAP's cameras and
   surface.
2. Agree the gates for Phases 2 to 5 in the roadmap (user).

## Decisions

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
2. **Bands move against each other between flights**, by up to 3.8 MS px at the
   centre, cause unknown. Each flight needs its own fit. NIR has the fewest direct
   matches to RGB and matters most for the index.
3. **The surface comparison rests on one 90 × 90 m block**, with no ground points.
   Band geometry and the camera calibration were also tested on other flights
   ([assets.md](assets.md) → "Imagery").
4. **The full 391-capture flight is missing** from the laptop and office's main
   disk. Office's USB drive doesn't have it, but
   holds other M3M flights that can stand in for it ([assets.md](assets.md) → "Imagery").
5. **The office COLMAP image is a development build** (4.3.0.dev0). It is pinned
   by digest; repeat the Phase 1 solve before changing it.
6. **Absolute height is uncertain by several centimetres** in both COLMAP and ODX, and
   nothing but surveyed ground points can settle it (roadmap 4.4).
7. **Geometry depends on the oblique frames.** With nadir frames only, the
   focal length drifts and the ground lands 2 m or more too low. One oblique frame
   already removes the metre-level error, and holding a calibration from another
   solve works within this flight. Held on another
   flight 7 days away, it gave the ground within 3.4 cm. Untested: a full flight,
   and longer gaps. Until then, fly an oblique pass.
