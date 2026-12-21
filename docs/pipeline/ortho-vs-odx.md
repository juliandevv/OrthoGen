# Our orthophoto against ODX

Phase 3 result: maps built by our own code on COLMAP's cameras and surface,
compared with ODX on the same images. **Measured 2026-12-21** on `subset_test`
(53 nadir captures blended, 7 oblique ones used for the surface only). Scripts and
results: [analysis/ortho-build](../../analysis/ortho-build/ortho.py). Our map is
`work/ortho_60/p60b` on office.

**In short:** our p95 band error is 2.5 to 5 times smaller than ODX's, and the map
keeps more of the finest detail. ODX covers more ground. Neither has been checked
against surveyed points.

## How our map is made

1. COLMAP solves the RGB cameras from all frames, with RTK priors, and makes the
   surface ([colmap-vs-odx.md](colmap-vs-odx.md)).
2. Every MS frame gets its own 3D pose: the RGB position plus the travel until MS
   fires, a rotation per capture from its Green matches, and one rotation and lens
   fit per band ([band-geometry.md](band-geometry.md)).
3. Every map pixel is projected through the surface into the raw frames and
   sampled once. ODX's combined map resamples MS twice, because our prewarp runs first.
4. Nadir frames are averaged with weight cos(angle)^60, so the most vertical view
   dominates. Pixels stay raw DN, with no seam levelling.

## Which ODX

ODX 3.8.8, the newest at the time (image digest in [assets.md](../assets.md)),
solves a wrong focal length on these images, which puts the ground 3 m off
([runs.md](../odx/runs.md) → "ODX 3.8.8"). The fair comparison is 3.8.8 with the
lens held at the value 3.8.4 solved, run `combined_prewarp_60_odx388_lens`. Its
images carry the fixed prewarp.

## Bands on RGB

`tools/measure_align.py` on the finished maps, tiles inside the area both cover, in cm:

| Map | Red | Green | RedEdge | NIR |
|---|---|---|---|---|
| **Ours**, median / p95 | 0.5 / 1.4 | 0.2 / 1.0 | 0.2 / 0.8 | 0.2 / 0.9 |
| ODX 3.8.8, lens held | 2.0 / 3.7 | 2.0 / 3.9 | 2.2 / 4.1 | 2.6 / 4.7 |
| ODX 3.8.4 (`mapfix`) | 2.0 / 3.7 | 2.0 / 4.0 | 2.2 / 4.1 | 2.6 / 4.6 |

One MS pixel is 2.6 cm, so the band gate (p95 within one pixel) is met here. Red is
the weakest; colour fringing in the RGB lens is one possible reason, untested.

The lens fit made the last step. With 3 terms per band the error on captures left out of
the fit was 1.5 to 1.9 RGB px at p95, and most of it was the same pattern in every
frame. With 9 terms it is 0.7 to 1.3.

## Detail, position and coverage

| Check | Ours | ODX 3.8.8, lens held |
|---|---|---|
| Detail kept against one raw frame, 13–26 cm features | 96 % | 102 % |
| 6.5–13 cm | 89 % | 96 % |
| 4.5–6.5 cm | 90 % | 87 % |
| 3.4–4.5 cm | 83 % | 61 % |
| Area mapped | 21,325 m² | 28,493 m² |
| Time for the map | 105 s for all bands, after 28 min of COLMAP dense stereo | 6.5 min in all, after staging |

Detail is RGB amplitude at each feature size (the sharpness and position rows were
measured on the map before the lens fit, which has the same RGB).

- **Position:** the two maps differ by 2.0 cm at the median and 4.7 cm at p95, over
  1291 of 1301 tiles. Most of the median is a small scale and shear difference: without
  it 0.9 cm remains.
- **Agreement between our own overlapping frames:** 1.3 cm at the median, in 293 of 332
  places tested. The rest could not be matched.
- **Coverage gate not met.** Our map stops where COLMAP's dense surface stops. ODX
  carries on, partly with oblique frames, and fills MS gaps with stretched pixels.

## By eye

Single plants, rows and a bare patch fall in the same place in both maps, in RGB and in
false colour. Inside the block ours looks slightly crisper and shows no colour fringes
between bands. Outside the well-covered area ours has faults: ghosting over a drainage
feature on the east side, stepped edges, and coloured fringes where bands end at
different places.

## Limits

- One flat 90 × 90 m block at one speed.
- Band error is measured between bands of the same map. It says nothing about absolute
  position, which needs ground points ([flight-guide.md](../flight-guide.md)).
- The shutter correction found later ([band-geometry.md](band-geometry.md) → "Rolling
  shutter") isn't in this map.
