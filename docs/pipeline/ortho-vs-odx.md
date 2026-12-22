# Our maps against ODX, and how good they are

Results of Phases 3 and 4: what [the engine](architecture.md) achieves, on five flights, and
how it compares with ODX. **Measured 2026-12-21 and 22**, then audited by a separate agent
with its own band matcher. Audit scripts and results:
[analysis/engine-audit](../../analysis/engine-audit/bands_check.py). Earlier comparison code:
[analysis/ortho-build](../../analysis/ortho-build/compare.py).

**In short:** on the test block our p95 band error is 5 to 7 times smaller than ODX's and
the map keeps more of the finest detail. ODX covers more ground. Repeat flights agree to
about 4 cm. Nothing has been checked against surveyed points.

## The test block, against ODX

60 captures, of which 53 nadir ones are blended. Bands measured on 1056 tiles that both
maps cover. Ours is run `audit_60fix`; ODX is 3.8.8 with the lens held
(`combined_prewarp_60_odx388_lens`), because left alone 3.8.8 solves a wrong focal length
([runs.md](../odx/runs.md) → "ODX 3.8.8").

| | Ours | ODX 3.8.8, lens held |
|---|---|---|
| Red on RGB, median / p95 | 0.2 / 0.6 cm | 2.1 / 3.6 cm |
| Green | 0.2 / 0.8 cm | 2.0 / 3.9 cm |
| RedEdge | 0.2 / 0.6 cm | 2.2 / 4.1 cm |
| NIR | 0.2 / 0.7 cm | 2.6 / 4.6 cm |
| Detail kept, 13–26 cm features | 96 % | 102 % |
| 6.5–13 cm | 90 % | 96 % |
| 4.5–6.5 cm | 91 % | 87 % |
| 3.4–4.5 cm | 84 % | 61 % |
| Area, RGB | 24,476 m² | 28,493 m² |
| Area, all bands | 20,133 m² | 26,706 m², part of it smeared fill |
| Processing time | 4.5 min | 6.5 min, plus staging |

- One MS pixel is 2.6 cm. ODX 3.8.4 (`mapfix`) gives the same band errors as 3.8.8.
- **Detail** is RGB amplitude at each feature size against one raw frame. It can include noise.
- **Position:** the maps differ by 1.7 cm at the median and 2.8 cm at p95. After removing
  scale and shear, 0.6 cm.
- **Coverage gate not met.** ODX goes further partly by blending oblique frames and by filling MS
  gaps with stretched pixels. We leave both out on purpose.

**Why ours is closer:** every MS frame has its own 3D pose with the camera's timing and rolling
shutter, instead of a flat warp onto the RGB, and each map pixel is read once from the raw frame.
ODX's route resamples MS twice.

## Five flights

| Flight | Captures (oblique) | Run | Bands on RGB, p95 per band | Own frames agree, median / p95 | Time |
|---|---|---|---|---|---|
| Test block, 50 m | 60 (7) | `audit_60fix` | 0.6–0.9 cm | 1.1 / 1.9 cm | 4.5 min |
| `202609021031_006`, 50 m, trees and buildings | 70 (9) | `audit_s2fix` | 1.3–1.7 cm | 1.0 / 2.3 cm | 5.6 min |
| `202609231530_002`, 54 m, 11 ha | 355 (36) | `audit_355fix` | 0.7–1.0 cm | 1.0 / 1.6 cm | 30 min |
| `202609231508_001`, 54 m, 13 ha | 386 (0) | `audit_386fix` | 1.3–1.5 cm | 1.0 / 1.6 cm | 32 min |
| `202609020956_002`, 150 m, 13.5 m/s, 36 ha | 154 (15) | `audit_150fix` | 3.6–3.8 cm | 3.2 / 7.8 cm | not timed |

Every flight is within one MS pixel (2.6 cm at 50 m, about 7 cm at 150 m) at p95. Every frame was
solved, and memory stayed under the 14 GB limit.

- **Places without a clear match** are left out of those figures: up to a quarter of tiles in
  RedEdge and NIR on the large fields. With larger tiles the audit could measure them: NIR
  p95 is 0.9 cm on the 355-capture flight and 2.2 cm on the 386-capture one.
- **Around trees it is worse.** On the flight with trees, the places the normal check can't match
  reach about 10 cm in RedEdge and NIR.
- **Rolling shutter** halved the error on that flight's map, from 2.6–3.3 to 1.3–1.5 cm (before
  the drift correction below). The other two 50 m flights checked changed by under 1 mm.
- **Bands turn slowly against each other in flight.** At 150 m this put RedEdge 9.7 cm off, most at
  the start. Each band now gets a small turn of its own per capture, which brought it to 3.6 cm.
  Warming up is one guess at the cause.

## Repeat flights: about 4 cm

`202609231530_002` and `202609231508_001` cover the same field on the same day. Between their maps:

| | Median | p95 |
|---|---|---|
| Horizontal | 3.9 cm | 7.1 cm |
| Height | 4.7 cm | tilted by about 4 cm per 100 m |

- **The height offset comes from the focal length.** The second flight has no oblique frames, so its
  focal length was held. Holding the first one's too removed the offset (4.7 to −0.3 cm).
- **The horizontal difference and the tilt stayed.** RTK is the likely cause, not proven.

Expect about 4 cm, and up to 7 cm in 95 % of places (12 cm at most), when comparing dates. The 1 cm figures above are about
bands within one map. Absolute position needs ground points ([flight-guide.md](../flight-guide.md)).

## By eye

Rows, single plants and tracks fall in the same place in our map and ODX's, in RGB and in false
colour, with no visible seams or band fringes in crops. Known faults:

- **Trees at the edge of a map are smeared**, because few frames see them. This is the worst fault.
  The mask flags only part of it: in one bad spot a quarter of the pixels were marked as good.
- Large crowns show patch borders and small block-shaped holes. A roof corner can be ragged.
- The outer few metres of a block look wavy, and MS ends inside RGB because its view is narrower.

For a field map, clip to the field boundary and keep the flight lines one line past it.

## Surface height

The ground's true height is unknown ([colmap-vs-odx.md](colmap-vs-odx.md)). Within a flight, matching
overlapping frames says the surface sits 2 to 3 cm above what the cameras see at 50 m, and 10 cm
at 150 m. COLMAP's own tie points show less: 0.5 cm the other way at 50 m, and 3 cm at 150 m. The effect on
the map is small, about 0.5 cm at 50 m, but the engine's `surface_matches_cameras` check fails at 150 m and
sits at its limit on the test block.

The cause is mostly unknown. Fusion keeps the highest point per cell, and centring it instead
([fusion_centred.patch](../../analysis/engine-audit/fusion_centred.patch), runs `fus_60` and `fus_150`)
only took the 3.0 cm to 2.3 and the 10.2 cm to 8.7, with the bands unchanged. Not adopted: small gain, and its
memory use on large flights is untested.
