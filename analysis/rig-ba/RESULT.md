# Rolling shutter and a joint bundle adjustment: worth having?

**Measured 2026-12-21** on office, four flights, nadir captures only. **Adopt a fixed readout time and a fixed
delay. Don't build a joint adjustment.** The map itself was not rebuilt with the change; scores are on matches.

## Findings

1. **The MS cameras have a rolling shutter of about 28.5 ms, top row first in the direction of flight.** Three
   flights with slow frames give 26, 28 and 23 ms from Green; all four together give 27.9. Red, RedEdge and NIR,
   each from its own matches to RGB, give 24 to 33 ms on the same flights. The formal error is 0.2 ms, but flights
   differ by more: take it as 28.5 ± 3.
2. **RGB has none.** Freed in the adjustment it gives 0.5 ± 0.3, 0.6 ± 0.1 and -0.1 ± 0.1 ms on three flights.
   DJI's tags agree: `ShutterType` is Mechanical for RGB and Electronic for MS.
3. **Readout explains only part of the 55 ms.** The hypothesis was a 27 ms gap plus half of a 56 ms readout. The readout is
   half that. The middle row is taken 53 ms after RGB, so the first is at about 39 ms and the last at about 68.
   About 12 ms between the logged time and the first row is still unexplained.
4. **The delay looks constant, not a multiple of the logged gap.** Four captures log 11 ms instead of 27. In the three
   that were moving, a constant 53.6 ms gives the lowest median error and 1.97 × the gap the highest. Three captures is thin evidence.
5. **A lens was hiding the readout.** At one speed it looks like a 0.27% difference between the focal lengths in x and y.
   With it modelled, that difference agrees between all four flights (-1.65 to -1.74 thousandths against DJI's values) and
   the pixels come out square to 0.05%.

## Held-out error

p95 in RGB px (about 1.3 cm at 50 m), scored as in `rig3d.py`: shared parts from every other capture, tested on
the rest. "Now" reproduces `rig3d.py`. "New" has readout 28.5 ms and delay = logged gap + 26.6 ms.

| Flight (scored captures) | | Green | Red | RedEdge | NIR |
|---|---|---|---|---|---|
| Test block, 50 m (26) | now | 0.85 | 1.28 | 0.70 | 0.66 |
| | new | 0.73 | 1.29 | 0.68 | 0.62 |
| `202609021031_006`, 50 m, trees (30) | now | 3.05 | 3.39 | 3.37 | 3.15 |
| | new | 2.09 | 2.86 | 2.28 | 1.61 |
| `202609020956_002`, 150 m (67) | now | 1.45 | 1.72 | 2.92 | 2.44 |
| | new | 1.05 | 1.27 | 2.66 | 2.30 |
| `202609231530_002`, 54 m (52) | now | 0.75 | 0.96 | 1.08 | 1.37 |
| | new | 0.65 | 0.80 | 0.68 | 0.87 |

The gain is in frames that aren't at cruising speed. The slow test frames of the 54 m flight go from 3.1 to 0.7 px
(one capture, 8 cells). On the test block, where every frame flies at 4.4 m/s, it is about 1 to 2 mm.

**The test block can't measure the readout.** Left free there it runs to 122 ms with an absurd lens. Always hold it fixed.

## Do calibrations carry between flights?

Green, lens fitted on the other three flights, p95 in RGB px:

| Flight | Own lens | Carried, now | Carried, readout modelled | Same, plus this flight's own focal length |
|---|---|---|---|---|
| Test block | 0.73 | 3.24 | 3.31 | **0.84** |
| `202609021031_006` | 2.09 | 6.50 | 6.25 | **2.03** |
| `202609020956_002` | 1.05 | 3.66 | 3.54 | **1.15** |
| `202609231530_002` | 0.65 | 3.54 | 3.41 | **0.98** |

- **Readout isn't what changes between flights. One number is:** the MS focal length relative to RGB, by up to 0.27%.
  All four bands change together (the difference between Green and another band holds within 0.025%), so the cause is common to
  them, or it is the RGB. It doesn't follow RGB's `FocusDistance` tag. Temperature is untested. Twelve captures were enough to fit it.
- **The band shifts between flights stay unexplained.** RedEdge and NIR centres still move up to 3.8 and 2.9 MS px against
  Green, the same with and without readout. Keep fitting each band to Green once per flight.

## Turning during the readout

A rotation rate per capture takes Green's p95 to 0.36 to 0.67 px on the three open fields. It is probably real: Red and RedEdge
show the same rates on the test block (correlation 0.70 to 0.95), about 0.1 to 0.3°/s. But the other bands' scores don't
improve overall (Red on the test block 1.29 to 1.41, RedEdge 0.68 to 0.63). **Not worth it.**

## Joint adjustment

[joint_ba.py](joint_ba.py) solves RGB poses, RGB lens, tie points seen in RGB and Green, and the Green rig together, with the RTK
priors. About 45,000 points and 7,000 to 18,000 Green observations per flight, three flights. The first three rows are from
the solves with 1 in 5 RTK priors withheld; readout has a tight prior near 28.5 ms there.

| | Test block | `202609021031_006` | `202609020956_002` |
|---|---|---|---|
| Green held out, p95 px: two steps / joint, readout near 28.5 ms | 0.74 / 0.78 | 2.39 / 2.43 | 1.04 / 1.04 |
| RGB focal length, px: RGB only / joint | 3706.98 / 3706.93 | 3704.87 / 3705.05 | 3703.23 / 3703.17 |
| Withheld RTK, horizontal cm: RGB only / joint | 1.74 / 1.86 | 3.18 / 3.12 | 3.88 / 4.09 |
| **Without obliques:** focal length sd, px: RGB only / joint | 20.8 / 20.7 | 5.4 / 5.3 | 2.8 / 2.8 |
| Without obliques: ground height error, cm: RGB only / joint | -11 / -5 | +28 / +27 | -31 / -26 |
| Without obliques, RGB focal held at 3705 ± 2: height error, cm | +1 | +6 | -14 |

- **MS frames don't fix nadir-only flights.** They sit 25 to 75 cm from the RGB, look the same way and bring their own unknown
  focal length. The uncertainty of the RGB focal length doesn't move.
- Holding the RGB focal length near earlier flights' value does more, for nothing. 3705 is the middle of these same flights, so this
  test is a little generous.
- These nadir solves start from the good solution, so they don't show the 2 to 3 m drift COLMAP had from a cold start. On the test
  block an sd of 20.8 px is about 29 cm of height. Several 150 m solves stopped at the 60-iteration limit.

## The change to make

In `rig3d.py`-style code. Constants: `DELAY = 0.0536` (s, RGB to the middle MS row), `READOUT = 0.0285` (s, all bands).

1. `centre(r, b)`: `C_rgb + v * DELAY` instead of `C_rgb + v * GAP * r["dt_"+b]`.
2. When projecting ground to an MS frame (`pix`, and `project` in `geo.py` for the ortho), let the row move the camera:

   ```python
   vc = R @ v                                   # speed in the camera's axes, R includes the band rotation
   u, w = lens(X)                               # X = R (P - C), as now
   for _ in range(2):                           # two passes: error under 0.001 px at 13.5 m/s
       u, w = lens(X - vc * READOUT * ((w + .5)/H - .5))
   ```
3. When going from MS pixels to the ground (`solve`, Green side of the band matches), use one centre per pixel:
   `C + v * READOUT * ((row + .5)/H - .5)`. `ground` must accept an n × 3 `C`.
4. Store `v` with each MS pose in `rig.json`, and refit all lens terms: old ones contain the readout.

RGB stays as it is. Steps 2 and 3 must go in together with 4, or the readout is counted twice. The iteration in step 2 was checked on
synthetic points only; the scores above used the measured rows. After the change, rerun `consistency.py` and the band comparison on the map.

## Files

| Script | Does |
|---|---|
| `py.sh`, `look.py`, `tags.py`, `match_more.py` | Runner; flight metadata; matches for more captures |
| `site_prep.py`, `site_solve.sh` | COLMAP solve of another flight's RGB |
| `rs.py`, `stretch.py`, `rs_test.py` | Model; stretch against speed; readout test on Green |
| `rs_bands.py`, `rs_transfer.py`, `band_shift.py`, `odd_gap.py` | All bands; carrying lenses; band shifts; odd gaps |
| `joint_ba.py` | Joint adjustment |

Outputs are in `results/`. Data and solves are in `work/rigba_60` on office.
