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

**Limits:** Green only, one flat field, one flight, nearly constant speed. Red,
RedEdge and NIR are still to be measured ([roadmap.md](../roadmap.md) →
"Phase 2: band geometry").

## Why it could still move

- **Exposure gap.** MS fires 26.9–27.8 ms after RGB. At about 4.4 m/s that is
  about 12 cm of travel. At constant speed and height it looks like part of the
  fixed offset; at another speed it won't. A correction of speed × gap is the
  likely fix.
- **Height.** A fixed homography is exact for one ground distance. Another
  flying height or strong relief changes the part caused by the lens spacing
  and the exposure gap. A rig with a real 3D offset handles both.
- **Oblique frames don't fit.** The seven at −45° sit at dy 29–39 px instead of
  21, rising as the drone slows. They aren't used for bands, so this only
  matters if they slip into a calibration.

## What DJI supplies

| XMP tag | In | Meaning |
|---|---|---|
| `DewarpData` | every file | Focal lengths, principal point offset, Brown distortion |
| `DewarpHMatrix` | MS files | Undistorted MS pixels → RGB pixels. Good start, constant error above |
| `CalibratedHMatrix` | MS files | Aligns the MS bands to each other. Others report it cutting NIR error from 20 px to 1 px ([software-landscape.md](../reference/software-landscape.md) → "M3M work by others"); untested here |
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
- Each MS file has its own latitude and longitude, a little ahead of the RGB's.
