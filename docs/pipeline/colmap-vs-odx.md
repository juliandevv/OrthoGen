# COLMAP against ODX for geometry (Phase 1)

**Measured 2026-12-21** on `subset_test`, the 60 RGB frames only (53 nadir, 7
oblique), against the ODX reference `combined_prewarp_60_full`. Every number
here is from those runs unless marked otherwise. Tasks and gate:
[roadmap.md](../roadmap.md) → "Phase 1: COLMAP geometry against ODX".

**Audited 2026-12-21** by three independent checks with their own code
(conversions and priors, solves, surface). Every headline number reproduced. The
audit corrected several explanations and added tests; the text below includes
its corrections. Its scripts and logs are on office in `work/audit_60/`.

## Answer

**Yes, COLMAP can replace ODX for camera poses and the surface on this block,
if the flight has oblique frames.** Poses agree to about a centimetre, withheld
cameras land within 2.6 cm of RTK, and there is no dome.

**The surface height is uncertain by several centimetres in both tools.**
COLMAP's DSM is 5.7 cm below ODX's, nearly uniformly, which misses the proposed
3 cm gate. About 3.9 cm of that is a small difference in the solved cameras. The
other 2 cm or so is ODX's surface sitting above what its own cameras see. The
data can't show which height is right; only surveyed ground points can.
The user accepted the offset on 2026-12-21.

| Proposed gate | Result | |
|---|---|---|
| 60/60 cameras in one model | 60/60, both mappers | met |
| Withheld cameras within 5 cm of RTK horizontally | median 1.6 cm, max 2.6 cm (60 cameras, 5 folds) | met |
| DSM within 3 cm of ODX at the median | −5.7 cm | not met, **accepted** by the user 2026-12-21 |
| No visible dome or tilt | dome 0.1 cm at 50 m, tilt 2.4 cm per 100 m | met |
| Larger differences explained | 3.9 cm cameras, about 2 cm ODX's surface; why ODX's surface is high isn't known | mostly |

## Use this setup

1. **Fly oblique frames**, or hold intrinsics from a flight that had them. Nadir
   frames alone can't give a reliable focal length (below).
2. **Let the principal point move** (`ba_refine_principal_point 1`; COLMAP's
   default is off). DJI's value is off by 43 px in x on this flight.
3. **Solve in two stages:** map with DJI's intrinsics fixed, then refine
   everything ([solve_staged.sh](../../analysis/colmap-vs-odx/solve_staged.sh)).
   It takes half the time of the one-stage solve and avoids its failures.
4. **Solve in a local east-north-up frame and convert to UTM afterwards**, not
   in UTM ([frames.py](../../analysis/colmap-vs-odx/frames.py)).
5. **Camera model `OPENCV`** (no k3). `FULL_OPENCV` never finished.

## Method

- **COLMAP** 4.3.0.dev0 by digest ([assets.md](../assets.md) → "Docker images on
  office"). The image has no Python and so no pycolmap; priors are written
  straight into COLMAP's database and models are read with our own reader.
- **Features:** SIFT on full-size images, 8,300–15,100 per image, exhaustive
  matching. ODX used 1320 px images and about 1,400 features.
- **Start:** DJI's `DewarpData`, with k1 and k2 refitted because `OPENCV` has no k3 (0.9 px RMS, 12.5 px at worst, start value only). Priors: RTK positions with each image's own sigma (about 1.0,
  1.2 and 2.1 cm in east, north and up).
- **Convention check:** ODX's own points, reprojected with our code, give a mean error of 1.341 px, the number ODX reports. Both count only errors
  under 4 px, 87 % of observations. That test can't see a pixel-centre slip,
  because the slip moves points and image centre together. The pixel centre was
  checked separately: 33,349 ODX observations matched to COLMAP's keypoints
  differ by a median of 0.007 px or less in each axis.
- **DSM:** rasterised with ODX's own tools and arguments. Run on ODX's cloud,
  the same steps reproduce ODX's `dsm.tif` to 0.1 cm.
- Scripts and results: [analysis/colmap-vs-odx/](../../analysis/colmap-vs-odx/common.py).
  Outputs on office: `work/colmap_60/`.

## Cameras

| | ODX | COLMAP incremental | COLMAP global + priors |
|---|---|---|---|
| Cameras, models | 60, 1 | 60, 1 | 60, 1 |
| Points | 14,154 | 53,653 | 52,761 |
| Track length, all / 3+ images | 3.49 / 4.86 | 4.41 / 4.46 | 4.49 / 4.50 |
| Mean reprojection error, full-size px | 1.34 | 0.95 | 0.99 |
| Focal length, px (DJI 3713.3) | 3703.9 | 3706.4 / 3705.9 (x / y) | 3706.1 / 3705.6 |
| Principal point, px (DJI 2647.0, 1969.3) | 2689.4, 1968.6 | 2689.9, 1968.2 | 2689.9, 1968.2 |
| k1, k2 | −0.1007, −0.0209 | −0.1007, −0.0216 | −0.1006, −0.0217 |
| Camera minus RTK, std E / N / U | 1.2 / 1.4 / 2.4 mm | 9.5 / 10.8 / 8.2 mm | 9.8 / 10.6 / 8.2 mm |

COLMAP discards tracks seen in only two images by default; ODX keeps them.

**COLMAP incremental minus ODX:** camera angles differ by 0.011° (std, nadir) with no
bias; positions by up to 2.9 cm; the ground point under a nadir image centre by
1.0 cm and under its corners by 2.2 cm (medians).

- **The mappers agree with each other.** The global mapper takes no position
  priors, so it needs a second step (`pose_prior_mapper` starting from its
  model) to be placed on the ground. Use either.
- **DJI's principal point doesn't fit this flight.** Held at DJI's value, cameras
  miss RTK by about 25 cm in east and north and 6 cm in height after the best
  alignment, instead of 1 cm. Both tools find the same 43 px shift from different
  starting points, and an antenna offset doesn't explain it. One flight only.
- **ODX holds cameras to RTK harder than RTK deserves** (1–2 mm against a sigma
  of 10–20 mm). COLMAP's differences change smoothly from one capture to the
  next, by up to 2.2 cm per axis, as slow RTK drift would.
- **The 7 oblique frames sit higher** than RTK says, by 1.3–2.2 cm in the
  one-stage solve and 0.6–1.3 cm in the two-stage one. Within the vertical sigma.

## Withheld priors

| Test | Withheld | Horizontal median / max | Vertical RMS / max |
|---|---|---|---|
| 5 folds of 12, all frames | 60 | 1.6 / 2.6 cm | 0.9 / 2.4 cm |
| The same 5 folds, two-stage (audit) | 60 | 1.5 / 2.7 cm | 0.7 / 1.5 cm |
| 5 folds, nadir frames only (two-stage) | 53 | 1.8 / 7.0 cm | 1.5 / 6.5 cm |
| Only 5 priors kept (corners, centre), all frames (two-stage) | 55 | 3.7 / 6.1 cm | 1.5 / 4.0 cm |
| Only 5 priors kept, nadir only (two-stage) | 48 | 4.8 / 8.0 cm | 16 / 38 cm |

**This is an easy test.** A withheld camera's nearest neighbour with a prior is
typically 9 m away, so it shows local consistency, not accuracy. It can't see a
focal length error either: the nadir-only solves pass it while their surface is
2 to 3 m too low.

## What the oblique frames contribute

They fix the focal length, and with it the height of the ground. In a flat
nadir block flown at one height, a longer focal length and a deeper ground look
the same. RTK doesn't help, because it only fixes the cameras.

| Solve | Focal length | Surface against ODX's DSM (sparse points) |
|---|---|---|
| All frames, 9 solves with RTK sigma as given | 3706–3707 px | −4.7 to −5.6 cm |
| Nadir only, focal length solved | 3862 px (3874–3923 across folds) | −2.2 m (−2.4 to −3.1 m) |
| Nadir only, DJI intrinsics held | 3713 px | −18 cm |
| Nadir only, intrinsics held from the full solve (audit) | 3706 px | within 0.4 cm of the full solve |

**With nadir frames only, the answer depends on the solver's settings.** The same
points give 3857 px with COLMAP's squared loss and separate fx and fy, 3773 px
with a robust loss, and 3729 px with a robust loss and one focal length. Dropping
the worst residuals also pulls it towards 3730. So small unmodelled errors steer
the focal length, and a formal error bar (± 25 px) doesn't describe the risk.
With the obliques, every choice gives 3706–3707 px.

**One oblique frame removes the metre-level error; more tighten it** (audit,
two-stage solves, different picks from the 7):

| Oblique frames | Focal length | Surface against ODX's DSM |
|---|---|---|
| 1 (5 picks) | 3706.6–3709.2 px | −6.8 to −10.7 cm |
| 2 (4 picks) | 3706.9–3708.4 px | −5.6 to −7.6 cm |
| 3 (3 picks) | 3707.3–3708.4 px | −6.4 to −7.4 cm |
| 5 (3 picks) | 3706.6–3707.5 px | −5.5 to −6.4 cm |
| 7 | 3706.6 px | −5.6 cm |

**A flight without obliques can reuse a calibration.** Holding intrinsics solved
from one half of the block gave the other half's height within 1 cm. **It also carried to a second flight, 7 days earlier** (`202609021031_006`, 70
captures, measured 2026-12-21): nadir frames with this block's intrinsics put the
ground 3.4 cm below that flight's own full solve, against 18.2 cm with DJI's. The
two solves agree on focal length to 1.2 px (3705.2 against 3706.4) and on the
principal point to 4 px in x. Two flights, one camera. An
error of 1 px in focal length moves the ground about 1.4 cm.

All 7 obliques come from one 12-second pass on one heading, so they share errors.

For the dense surface itself they add nothing measurable here: fusing only the
nadir depth maps gives the same DSM (−5.5 cm, 1.4 cm spread). This is one flat
field with 7 oblique frames over part of it, so canopy sides weren't tested.

## Surface

Dense stereo on the incremental solve, DSM on ODX's 1.3 cm grid, compared
inside the block of nadir cameras:

| Image size, source images | Offset (median) | Spread | Tilt per 100 m | Dome at 50 m | Grid cells filled, 1.3 cm / 10 cm |
|---|---|---|---|---|---|
| 1320 px (as ODX), 20 | −5.5 cm | 1.4 cm | 2.7 cm | 0.6 cm | 35 % / 98 % |
| 2640 px, 10 | −5.7 cm | 1.6 cm | 2.4 cm | 0.1 cm | 99 % / 100 % |

Spread is the scaled median absolute deviation. The map is the 2640 px run.

![COLMAP minus ODX surface](../../analysis/colmap-vs-odx/results/dsm_difference.png)

- **The offset is the same whatever the stereo settings**, and the sparse points
  show it too (−5.1 cm). It grows slightly with roughness: −5.2 cm on the
  smoothest ground, −6.5 cm on the roughest.
- **Swapping cameras shows how much.** The same tie points, triangulated with
  COLMAP's cameras instead of ODX's, move down by 3.9 cm (COLMAP's points) or
  4.0 cm (ODX's points), with 1.1 cm spread.
- **The rest is ODX's surface against its own cameras** (audit). Parallax left
  between orthorectified nadir pairs shows how far each surface is from what its
  cameras see:

  | Cameras / surface | True surface minus DSM |
  |---|---|
  | COLMAP / COLMAP | −0.3 cm |
  | ODX / ODX | −2.4 cm |
  | COLMAP / ODX | −6.2 cm |

- **Which one is right?** The data can't decide. Both sets of cameras fit each other's points about
  equally well. Readjusting ODX's own points mostly moves its ground down by 1.5
  to 3 cm, a mild lean towards COLMAP, but the result depends on the loss
  function and prior weight (−3.05 to +0.3 cm).
- **Solver settings move the height.** Scaling the RTK sigma from 0.3 to 3 gives
  −6.3 to −3.6 cm. At 10 it reaches +3.0 cm, but cameras then drift by up to
  12 cm. A robust loss gives −6.2 to −7.2 cm. On top of that come errors shared by
  every setting: RTK bias, base station and antenna offset. **Assume several
  centimetres of absolute height error** until ground points say otherwise;
  formal error bars of ± 0.5 cm are far too small.
- **Coverage needs 2640 px.** COLMAP keeps one point per surface patch, so at
  1320 px the points are too sparse for a 1.3 cm grid. Looser fusion only raises
  35 % to 49 %. Outside the block COLMAP reaches less far: it fills 70 % of the
  area ODX's DSM covers.

## Watch the UTM scale

UTM shrinks horizontal distances here by 0.038 %, 4 cm per 100 m, but not
heights.

- **Solve in a local frame.** Solving directly in UTM raised COLMAP's surface by
  1.8 cm.
- **Don't take poses from ODX's `reconstruction.json`.** Its cameras lack the UTM
  scale (384 ppm too large) while its points have it, so the two don't fit: reprojection error rises from 1.34 to 1.67 px. About half
  of that is the missing scale. The rest is that UTM shrinks distances but not
  heights, which no rigid camera can follow. Use
  `reconstruction.topocentric.json`, the local frame ODX solved in.
- **Orthorectify in the local frame.** Even correctly scaled UTM poses misfit by
  about 0.1 px on average. Convert ground points to the local frame before
  projecting them into an image.
- **ODX's dense surface is about 181 ppm too large** in true UTM (audit, matched on
  cloud colour), under 1 cm at the edge of the block. Its cameras imply about
  370. Why they differ isn't known.

## Time and memory

| Step | Time | Peak RAM | Peak GPU |
|---|---|---|---|
| Features + matching | 18 s | 1.3 GB | **15.5 GB** |
| Solve: two-stage | 29 s | 0.5 GB | none |
| Solve: global + priors | 28 s | 4.4 GB | little |
| Solve: one-stage incremental | 61 s | 0.6 GB | none |
| Dense stereo, 1320 px, 20 source images | 16.7 min | 3.1 GB | 1.0 GB |
| Dense stereo, 2640 px, 10 source images | 28.3 min | 7.1 GB | 1.7 GB |
| Fusion, 1320 / 2640 px | 5 / 23 s | 2.2 / 9.2 GB | none |

RAM is COLMAP's own process; GPU is the whole card. CPU solves ran alongside
the first part of the 1320 px stereo.

For comparison, ODX's whole OpenSfM stage took 71 s and its dense stereo 56 s.
Feature extraction at full size nearly fills the 16 GB card, so nothing else
should use the GPU then. **Dense stereo is COLMAP's weak point:** about
18 times slower than ODX's OpenMVS at the same image size. At this rate the full
391-capture flight would take about 2 hours at 1320 px, or 3 at 2640 px, for
stereo alone (extrapolated).

## Fragile spots

- **The one-stage incremental mapper can go wrong** while few cameras are registered, because it refines the focal length on flat
  pairs. Four audit runs, two with all frames, left a stray model of 8–9 cameras
  beside the complete one. One nadir-only
  fold broke into 5 models, and one nadir-only solve with 5 priors and the
  principal point fixed put the ground 147 m off. All 13 two-stage runs that finished put every
  frame in one model.
- **`FULL_OPENCV`** wandered for over 5 minutes in both kinds of solve and was
  stopped. An independent adjustment with k3 changed the focal length by only
  0.6 px, so it isn't needed.

## Limits

- One flat field, one flight, 60 frames. No ground points, so nothing here
  measures absolute accuracy.
- The ODX reference is a comparison, not the truth.
- COLMAP and ODX used different feature sizes, so the reprojection errors
  compare the whole recipe, not the solvers alone.
- COLMAP is a development build. Repeat the solve before moving to a release.

## Next

- **Phase 3 can start** from `sparse/inc_enu_pp/0` and
  `dsm/inc_enu_pp_2640_utm/dsm.tif`. Use the same
  cameras and surface together: mixing COLMAP poses with ODX's DSM would put the ground 6 cm off and split
  overlapping images by about 3 cm. Project in the local frame.
- **Try OpenMVS on COLMAP's poses** if dense stereo time becomes a problem
  (proposed, not tested).
- **Phase 2:** the Green transform was fitted on pixels undistorted with DJI's
  intrinsics. Refit it with the solved ones when making rig poses (roadmap 2.5).
- **Ground points** (roadmap 4.4) are the only way to settle the height.
