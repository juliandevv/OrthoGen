# Custom pipeline architecture

**Status: design, 2026-12-21. Nothing here is built yet** except ingest, which
the ODX harness already has. Order of work and gates:
[roadmap.md](../roadmap.md).

## Why our own

ODX gives good RGB geometry but can't make the combined product: it drops the
M3M's RGB when MS bands are present, aligns MS to RGB to only about 40 cm, and
its workaround (our prewarped carriers) resamples the MS twice and leaves the
blend out of our hands ([band-alignment.md](../odx/band-alignment.md)). We take
over the stages where that happens and use existing solvers for the rest.

## Stages

| # | Stage | In → out | Tool |
|---|---|---|---|
| 1 | Ingest | Flight folder → captures with poses, RTK σ, intrinsics, nadir/oblique flag | `orthogen/metadata.py` (the flag is new) |
| 2 | Geometry | RGB, nadir + oblique, with RTK position priors → camera poses and RGB intrinsics | COLMAP |
| 3 | Band rig | A 3D pose for every MS frame: bands tied to Green once per flight, each capture corrected through Green, 55 ms of travel after RGB ([band-geometry.md](band-geometry.md)) | Our code; COLMAP rigs as an option |
| 4 | Surface | Poses + RGB, nadir + oblique → dense cloud → DSM | COLMAP dense stereo, our rasteriser |
| 5 | Orthorectify | Raw band frame + pose + DSM → that frame on the ground grid | Our code |
| 6 | Blend | Nadir frames on the grid → one mosaic per band | Our code |
| 7 | Deliver | Mosaics → cloud-optimised GeoTIFF + catalogue entry | GDAL, later Azure |

Radiometric calibration will slot in between 1 and 5, on raw pixels. It is
parked, so stages 5 and 6 carry raw DN and must not assume otherwise.

## Rules the design follows

- **RGB drives geometry.** It has four times the MS pixels and reconstructed
  far better in ODX ([runs.md](../odx/runs.md)).
- **Oblique frames shape the surface and nothing else** (user, 2026-12-21).
  They go into stages 2 and 4 and are left out of 3, 5 and 6.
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
