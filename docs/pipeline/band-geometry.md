# Band geometry: MS relative to RGB

What is known about where the four MS bands sit relative to the RGB on the M3M.
Measured on `subset_test` ([brief.md](../brief.md) → "The test flight").
1 RGB px is about 1.3 cm on the ground.

## One fixed transform fits every nadir frame

**Measured 2026-12-21, Green band, all 60 captures**, SIFT matches between
undistorted RGB and MS_G (1172 or more inliers each), script
[fixed_offset.py](../../analysis/band-geometry/fixed_offset.py):

| 53 nadir captures against one fixed homography | Median | p95 | Max |
|---|---|---|---|
| Frame centre | 0.54 px | 1.00 px | |
| Frame corners | 0.80 px | 1.64 px | 2.12 px |

- DJI's `DewarpHMatrix` is off by a **constant** (+49.3, +21.1) px, about 54 px
  or 70 cm. That is also the residual seen whenever ECC failed and fell back
  to it.
- The fitted Green matrix, undistorted full-resolution MS_G pixels to RGB
  pixels (`fixed_offset.py --summary` prints it):

```
 1.702169       0.022267579    456.29965
-0.022688543    1.7061357      366.13255
-2.6116955e-06  1.4537611e-06  1
```

This replaces the September finding that the transform changes by about 6 px
from capture to capture ([band-alignment.md](../odx/band-alignment.md)).

## All four bands, four flights

**Measured 2026-12-21**, nadir captures, SIFT matches, RGB lens model from the
Phase 1 solve. Fixed parts were fitted on every other capture and scored on the
rest, using direct band-to-RGB matches that no fit used (for Green, a held-out
half of its matches). Score: median offset of each cell of a 3 × 3 grid over the
image, p95 in RGB px. One MS pixel is about 2 RGB px.

| Flight (scored captures) | Method | Green | Red | RedEdge | NIR |
|---|---|---|---|---|---|
| Test block, 50 m (26) | one fixed transform | 1.6 | 1.9 | 1.5 | 1.6 |
| | plus rotation per capture | 1.4 | 1.6 | 1.1 | 1.4 |
| `202609231530_002`, 54 m (14) | one fixed transform | 3.2 | 2.7 | 3.3 | 3.7 |
| | plus rotation per capture | 1.4 | 1.4 | 1.7 | 1.9 |
| `202609020956_002`, 150 m (13) | one fixed transform | 9.7 | 9.9 | 11.1 | 9.0 |
| | plus motion | 2.5 | 2.5 | 3.0 | 2.2 |
| | plus rotation per capture | 1.6 | 2.6 | 3.0 | 1.6 |
| `202609021031_006`, 50 m, trees and buildings (15) | one fixed transform | 7.2 | 7.3 | 7.6 | 6.1 |
| | plus rotation per capture | 4.5 | 5.8 | 7.4 | 4.6 |

"Rotation per capture" starts from the motion-corrected transform and fits three
angles to that capture's Green matches. NIR has few direct matches (11 to 56
cells per flight), so its figures are the least certain. Scripts and results:
[analysis/band-geometry](../../analysis/band-geometry/band_strategies.py).

1. **On the test block, one fixed transform per band is enough**: p95 is 2.5 cm
   or less in every band.
2. **Bands must be tied to Green per flight.** Within a flight RedEdge and NIR
   hold to Green within about 0.2 MS px, except for a drift of about 1 px through
   the 150 m flight. Between flights their centres move by up to 3.8 and 2.9 MS px.
   The cause isn't known; temperature is one guess. Red moves by 0.5 px.
3. **Slower frames shift along the flight direction.** See the next section.
4. **Anything tall misses.** On the flight with trees, ground matches fit and
   tree crowns are off by 4 px or more, even with a free homography per capture.
   A homography is exact for one plane only.

**In the engine:** each MS frame has a real 3D pose and is projected onto the surface
model. Bands are fitted to Green once per flight, each capture is corrected through
Green, and each band gets a small extra turn per capture (up to about 0.05°), because the
bands drift against each other during a flight. That took held-out RedEdge at 150 m from 9.3
to 4.1 cm.

## The exposure gap is about 55 ms, not 27

`UTCAtExposure` puts MS 27 ms after RGB. The images say about twice that:

- **From image shift, four flights:** the shift is 1.97 ± 0.04 times speed ×
  logged gap, or about 53 ms. Acceleration adds nothing measurable. Fitted on the
  other three flights, the correction cuts the 150 m flight's p95 over the frame
  from 10.5 to 3.5 px. With it, the offset at rest agrees between flights to
  1.4 px.
- **From camera positions:** the `202609021031_006` flight solved in COLMAP with
  Green as a free camera (70 pairs, no rig or GPS constraint on Green) puts MS
  ahead of RGB by 54.6 ± 3.0 ms × speed on the 61 nadir pairs. So the shift is
  mostly travel. A small rotation with speed (about 0.01° per m/s) also shows, and
  the two are hard to separate over fields this flat.
- **DJI's own MS position tags use the 27 ms**, plus about 2 cm of lens spacing.
  At 4.4 m/s they place the MS camera about 12 cm short. Don't use them as MS
  camera positions.

Rolling shutter explains about half of the difference (next section). Few captures are slow (most fly at a constant
speed), so the slope rests on a handful of frames per flight.

## Rolling shutter

**Measured 2026-12-21** on the same four flights, scored on matches. On finished maps it
halved the error on the flight with trees ([ortho-vs-odx.md](ortho-vs-odx.md)). Method, all tables and code: [RESULT.md](../../analysis/rig-ba/RESULT.md).

- **The MS cameras read out top to bottom in 28.5 ± 3 ms**, top row first in the direction
  of flight. RGB has no such effect (0.6 ms or less).
- The middle MS row is exposed about 53 ms after RGB. Half the readout covers 14 ms of the
  26 ms the tags miss; about 12 ms has no explanation yet. The delay looks constant rather
  than a multiple of the logged gap, on only three useful captures.
- **At one steady speed a lens fit hides it**, so the test block gains only 1 to 2 mm. Where
  speed varies it matters: on the flight with trees, held-out p95 goes from 3.1 to 1.6 RGB px
  for NIR and from 3.1 to 2.1 for Green.
- Hold the readout fixed. The test block alone can't measure it.
- **MS focal length against RGB changes by up to 0.27 % between flights**, all bands together.
  Fit it once per flight. With that one number refitted, a lens from other flights gives Green
  0.8 to 2.0 px at p95, against 3.3 to 6.3 without.
- **A joint bundle adjustment of RGB and Green isn't worth it.** It doesn't improve band error,
  RGB focal length or withheld RTK, and doesn't rescue flights without oblique frames. For
  those, holding the RGB focal length near 3705 ± 2 px helps more.

## Other causes of shift

- **Height.** A fixed homography is exact for one ground distance. The lens
  spacing and the exposure gap both add parallax that depends on height.
- **Oblique frames don't fit.** The seven at −45° sit at dy 29–39 px instead of
  21, rising as the drone slows. They aren't used for bands, so this only
  matters if they slip into a calibration.

## What DJI supplies

| XMP tag | In | Meaning |
|---|---|---|
| `DewarpData` | every file | Focal lengths, principal point offset, Brown distortion |
| `DewarpHMatrix` | MS files | Undistorted MS pixels → RGB pixels. Good start, constant error above |
| `CalibratedHMatrix` | MS files | Aligns the MS bands to each other. Others report it cutting NIR error from 20 px to 1 px ([software-landscape.md](../reference/software-landscape.md) → "M3M work by others"); on the test block `inv(H_green) · H_band` maps undistorted Red, RedEdge and NIR to Green within 1.5, 3.5 and 3.2 MS px (median), against 10 to 14 px uncorrected. A start, not a replacement for a fit |
| `RelativeOpticalCenterX/Y` | MS files | Offset between MS lenses |
| `UTCAtExposure` | every file | Gives the exposure gap |

DJI publishes no 3D rotation or translation between the RGB and MS cameras.

## Matching the bands

From the September study ([band-alignment.md](../odx/band-alignment.md)):

- Bring RGB to the MS grid first, match Green to the RGB green channel, and
  apply CLAHE before SIFT.
- NIR matches RGB poorly (18 inliers or fewer). Tie Red, RedEdge and NIR to
  Green, which works well, and Green to RGB.
- ECC fails on low-contrast frames and silently returns the factory matrix.

## Metadata traps

- **RGB `GimbalYawDegree` is 180° off on alternate flight legs.** Image motion
  shows the camera facing forward on all 9 pairs checked.
- `DewarpFlag` is 0: images aren't undistorted in the camera.
- Each MS file has its own latitude and longitude, ahead of the RGB's by speed × 27 ms plus 2 cm. The images say it should be about 55 ms (above).
