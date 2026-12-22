# Flight guide: Mavic 3M

How to fly so the maps come out right, and which extra flights would answer our
open questions. Written 2026-12-21. **M** = measured by us, **R** = reported by the
linked source, **P** = proposed, not tested.

If you only change three things: keep Elevation Optimization on, put out surveyed
ground points once, and copy the whole card before wiping it.

## Every flight

Use an Area Route with **Ortho Collection** in DJI Pilot 2.

| Setting | Use | Why |
|---|---|---|
| Height | 50 m above ground, the same each time | About 1.3 cm RGB and 2.6 cm MS pixels (**M**, [brief](brief.md)). 150 m also works, with pixels 3 times larger |
| Overlap | 80 % front, 70 % side in the MS bands | What the test flight had: photos 9 m apart, lines 18 m apart (**M**, from its positions). Go to 80 % side over trees or buildings (**P**) |
| Speed | 4.5 m/s at 50 m | MS shoots at most [every 2 s](https://enterprise.dji.com/mavic-3-m/specs) (**R**), so 80 % front overlap allows about 0.09 × height in m/s. MS also fires about 55 ms after RGB, a 25 cm shift at this speed (**M**, [band geometry](pipeline/band-geometry.md)). DJI's advice to [fly at 15 m/s](https://fh.dji.com/user-manual/en/flight-route-library/edit-area-flight-routes.html) is for quick coverage, not for this |
| Oblique pass | **Elevation Optimization on**, every flight. Check the last frames are tilted | Without obliques our ground came out 2–3 m wrong. One frame removes the metre error, 5–7 tighten it (**M**, [COLMAP against ODX](pipeline/colmap-vs-odx.md)) |
| Gimbal | −90° for the map | Obliques are for the surface model only |
| Area | One flight line and a few captures past the field on every side | Our maps are weakest in the outer few metres, and trees there smear (**M**, [results](pipeline/ortho-vs-odx.md)) |
| Terrain Follow | On if the field isn't flat | Keeps pixel size and overlap even (**P**) |
| RTK | Fixed before takeoff and to the end. Same base or network and same mount point each time | Every frame we use has a fix. A new base can shift the whole map (**P**) |
| Sun | At least 30° high, near solar noon | [DJI's minimum](https://enterprise.dji.com/mavic-3-m/faq) (**R**). At our latitude that leaves about 2 hours a day in early November and none by mid-November (calculated), so fly clover early |
| Sky | All clear or all overcast, not broken cloud | [Moving shadows](https://udel.edu/academics/colleges/canr/cooperative-extension/fact-sheets/mapping-with-drones) look like crop differences (**R**) |
| Wind | Under about 5 m/s (**P**). Write it down | Wind [lowers measured canopy height](https://datadryad.org/dataset/doi:10.5061/dryad.s4mw6m9fq), even light wind (**R**). DJI's 12 m/s limit is for flying safely, not for mapping |
| Focus | Default, First Waypoint Focus. Don't refocus mid-flight | Refocusing can change the focal length we solve for (**P**) |
| Exposure | Auto, and leave the metadata intact | MS gain changed by up to 1.9 times within the test flight, at a fixed 1/512 s (**M**, image tags), so raw values aren't comparable without those tags |
| Dewarping | **Off** | We correct the lens ourselves. The test flight had it off (**M**) |
| Reflectance panel | Photograph it just before and just after, flat, unshaded, camera straight down | We don't use it yet, but it can't be added later. [Within 60 minutes](https://dedal.jic.ac.uk/calibration/) of the flight (**R**). Pix4D [supports only MicaSense and Sentera panels](https://support.pix4d.com/hc/en-us/articles/36000014121991) (**R**) |
| Sunlight sensor | Clean, never covered | Calibration was about [10 times worse without it](https://dedal.jic.ac.uk/calibration/) (**R**) |

**Keep** every `_D.JPG` and all four `_MS_*.TIF`, tilted frames included, in the
original folder with the original names. Don't edit, rotate or re-save them.

### What the M3M's planner can do about obliques

- **Elevation Optimization** flies to the middle of the area after the map and
  takes tilted photos ([FlightHub 2 manual](https://fh.dji.com/user-manual/en/flight-route-library/edit-area-flight-routes.html), **R**).
  A [study of 21 M3M flights](https://isprs-archives.copernicus.org/articles/XLVIII-2-W11-2025/103/2025/)
  relied on it without ground control and got about 4–5 cm vertical error at its
  check points (**R**). Our 7 tilted frames look like this pass: one line, one
  heading, 12 seconds.
- Pix4D says to [turn it off](https://support.pix4d.com/hc/en-us/articles/36000014121991),
  because tilted frames can spoil its map. **Ignore that here:** we keep them out
  of the blend.
- **Oblique Collection** flies five routes over the area, so it takes far longer.
  Use it for tests and tall objects, not whole fields.
- **Smart Oblique** was [released for the Mavic 3E](https://enterprise.dji.com/mavic-3-m/downloads).
  We found nothing from DJI saying the 3M has it.
- We couldn't open DJI's 3M manual to confirm the menus. Before a test day, check
  that Oblique Collection is offered and whether it saves the MS bands.

## Test flights, in priority order

### 1. One test day with ground points (about half a day)

Pick a block of about 200 × 200 m with some trees or a building at one edge, and a
slope if you have one. One day then answers most of our questions. Bring 6
batteries and the panel.

**Lay 10 points (1–1.5 hours).** Four near the corners, one in the middle, five
scattered between, at different heights if the ground varies. Keep them inside the
block, not on its edge.

1. Use flat, matt black-and-white checkerboards about 60 cm wide, so they show in
   the MS bands too. Pin them flat on firm ground with nothing hanging over them.
2. Measure each centre with an RTK rover on a levelled pole: fixed solution, about
   a minute. Measure all of them again after the flights. Repeats should agree
   within about 2 cm.
3. Record the antenna height, the coordinate system, and whether heights are
   **ellipsoidal or above sea level (which geoid)**. Mixing these up gives errors of
   metres to tens of metres.
4. Use the same base or network as the drone, and measure a known survey mark if
   there is one nearby. Otherwise an error in the base hits both and stays hidden.
5. Keep coordinates out of this public repo.

**Fly these.** Times are estimates for the 200 × 200 m block.

| # | Flight | Air time | What it settles |
|---|---|---|---|
| A | Standard flight, as in the table above | 12 min | Real accuracy, and whether COLMAP's or ODX's ground height is right (they differ by 5.7 cm) |
| B | Same, with the course angle turned 90° | 12 min | Alone: repeatability. With A: whether cross-hatch is worth a second battery |
| C | Same as A at 100 m, still 4.5 m/s | 7 min | Whether height changes accuracy and band alignment, and whether two heights can replace obliques |
| D | Four lines at 50 m, three times: 2, 4.5 and 9 m/s. For 9 m/s, lower front overlap to 60 % | 10 min | The 55 ms gap, and distortion from the MS cameras' rolling shutter |
| E | Oblique Collection over the trees or building, about 100 × 100 m | 15 min | Whether more tilted views fix tall objects, where bands now miss by 4 px or more |
| F | A again, at least 2 hours later, after powering off and reconnecting RTK | 12 min | How much a map changes from RTK, sun and temperature when the crop hasn't |

Photograph the panel before and after every flight. Short of time? Do A, F and B.

**With and without obliques needs no extra flight.** We leave the tilted frames out
when processing A.

**How we'll use the points (P).** First all 10 only as checkpoints, never shown to
the solver. Then one, then five as control, scored on the rest. The mapping
standard (ASPRS) asks for [at least 30 checkpoints](https://www.fgdc.gov/ngac/meetings/april-2024/asprs-positional-accuracy-standard-ngac-apr-2024.pdf)
(**R**), so 10 can expose a problem but not certify accuracy.

**Why this comes first.** On 2026-12-21, ODX 3.8.8 solved a focal length of 3470 px
instead of about 3705 on our test block and put the ground 3.3 m off, while its
cameras still matched RTK to 1 cm (**M**, [run log](odx/runs.md)). A few checkpoints would have caught it.
In a [Phantom 4 RTK study](https://pmc.ncbi.nlm.nih.gov/articles/PMC7219658), one
ground point cut a 14 cm height error to about 2 cm (**R**).

### 2. The same field again, 2 to 4 weeks later (1–2 hours)

Repeat flight A. Mark permanent spots on day 1, such as paint on concrete or
driven stakes, and measure them again.

**Settles:** whether a camera calibration can be reused, and why the bands shift
between flights. A calibration held for 7 days put the ground within 3.4 cm
(**M**), but the M3M study above found that reusing one [doubled to
tripled the height error](https://isprs-archives.copernicus.org/articles/XLVIII-2-W11-2025/103/2025/)
(**R**). Until this is settled, fly the oblique pass every time.

### 3. A full-size field with ground points (one normal job)

Fly the standard settings over a whole field with 5 ground points and keep every
file. The pipeline already runs on 386 captures. **Settles:** whether accuracy holds
across a whole field. Two flights of one field on the same day differed by about 4 cm, with a
tilt of about 4 cm per 100 m ([results](pipeline/ortho-vs-odx.md)), and only ground points can say which is right.

### 4. Plant samples for nitrogen (half a day plus lab time)

Do this when radiometry is picked up again. All of it is **P** unless marked.

1. Fly the standard flight with panel photos, as close to sampling as you can.
2. From a quick index map, pick 15–20 spots from poorest to best clover, each
   uniform for a few metres around.
3. At each, clip a 0.5 × 0.5 m square at ground level. Record its RTK position,
   canopy height and a photo. Sample the same day, after the flight.
4. Have the lab dry, weigh and test each for total N. Biomass × N % gives kg N/ha.

**Settles:** whether the index predicts nitrogen here. Expect it to flatten in
thick stands: in a [rye, clover and vetch study](https://udspace.udel.edu/items/27841df9-600c-4d51-8769-3cc6c230d140),
NDVI stopped responding at about 81 kg N/ha and NDRE at about 139 (**R**).

## Field checklist

**Before**
- [ ] Sun above 30°, steady sky, wind under about 5 m/s
- [ ] Batteries charged, card empty **and its old files backed up twice**
- [ ] Lenses and sunlight sensor clean
- [ ] Ortho Collection, RGB and all four MS bands on, 80/70 overlap, 50 m, 4.5 m/s
- [ ] Elevation Optimization on, Dewarping off
- [ ] RTK fixed; base or mount point written down
- [ ] Ground points out and measured (test days)
- [ ] Panel photographed

**During**
- [ ] RTK stays fixed. If it drops, stop and refly those lines
- [ ] Note clouds crossing the sun, and wind at the start and end
- [ ] Let it finish: the tilted photos come **last**, so don't bring it home early

**After**
- [ ] Panel photographed again
- [ ] Last frames are tilted, and each capture has 5 files
- [ ] Ground points measured again, before lifting them
- [ ] Whole card copied to two places before formatting
- [ ] Notes saved with the images: field, crop stage, wind, sky, RTK source, anything odd

## What is still uncertain

- Our measurements come from a few flights with one drone. Accuracy against the
  ground has never been checked.
- The wind limit, target size, repeat interval and sample count are judgement, not
  results.
- MS rolling shutter matters: the M3M study saw 15–30 cm horizontal errors when it wasn't
  corrected (**R**, same paper). We now correct it: 28.5 ms from top to bottom, about 13 cm of travel at 4.5 m/s
  (**M**, [band geometry](pipeline/band-geometry.md)). Flight D would check that number at several speeds.
