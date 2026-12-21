# RGB↔MS band placement in ODX

How the MS bands were placed on the RGB for the ODX path, and what was measured
(September 2026). The text below is as recorded then, with these corrections:

- **"The homography varies per capture" is wrong for nadir frames** (measured
  2026-12-21, Green band): one fixed homography fits all 53 nadir captures.
  See [band-geometry.md](../pipeline/band-geometry.md).
- **The "~6 cm ortho floor" was a bug in our prewarp**, found and fixed
  2026-12-21 (next section). It wasn't MS optics or ODX's blending.
- **ECC didn't fail in the real runs.** No Red, Green or RedEdge capture was more
  than 5 px off, and 2 NIR captures only just, because of the bug. The runs used
  `work_px=900`. At 1600, the default in `rig.py`, RedEdge fails on 39 of 60
  captures and Green on 17. That probably explains the 7 of 12 below; the sweep's
  setting wasn't recorded.
- **The feature-against-ECC comparison ran with the bug in both**, so its result
  isn't reliable. It hasn't been repeated.

## The 6 cm offset: cause and fix

`_redistort_map` in `orthogen/prewarp.py` worked out every 8th pixel and enlarged
the result with `cv2.resize`, which assumes different pixel positions. Every MS
image was written about 3.5 px off in x and −3.4 to +0.4 px down the image. The
offset turns with the flight direction, so it mostly cancels in a map-wide average.

**Measured 2026-12-21**, all 60 captures, 1235 to 1308 tiles per band, ODX 3.8.4
with the same settings. Distance of each band from RGB in the ortho:

| Run | | Red | Green | RedEdge | NIR |
|---|---|---|---|---|---|
| `combined_prewarp_60_full` (bug) | median | 5.9 cm | 6.0 cm | 5.9 cm | 5.9 cm |
| | p95 | 12.1 cm | 12.5 cm | 12.1 cm | 10.4 cm |
| `combined_prewarp_60_mapfix` (fixed) | median | 2.0 cm | 2.0 cm | 2.3 cm | 2.7 cm |
| | p95 | 4.0 cm | 4.8 cm | 7.9 cm | 7.3 cm |

7 to 11 % of tiles in the fixed run could not be measured. Per capture, before ODX,
the fix takes the median error from about 4 px to 0.9 px (Red, Green), 1.3 px
(RedEdge) and 1.8 px (NIR). All earlier `--prewarp` runs have the bug. RGB, poses
and surface don't use this code.

**The metric** is `tools/measure_align.py`, rewritten and tested with known shifts
of 0 to 100 px: bias 0.02 px or less, and at most 0.5 % of accepted tiles wrong by
more than 3 px. It counts the tiles it can't measure. The September version was
right about sizes, but its median hid local failures. **Read p90 or p95 and the
unmeasured share, not only the median.** Scripts and results:
[analysis/ortho-metric](../../analysis/ortho-metric/validate.py).

## Architecture B — RGB↔MS band placement (run 5 + custom pre-warp)

The combined run (#5) and a series of measurements settle **who should do the MS→RGB
band placement: ODM, or our per-capture code.** Verdict: **our code, decisively.**

**Combined RGB-primary geometry is sound (the disguise works).** Renaming RGB's
`Camera:BandName` to `Pan` (`disguise.py`) skips ODM's M3M RGB trim, so all 5 bands
ingest and RGB drives SfM. Run #5 reproduces the RGB-only reconstruction exactly:
1 connected component, 20/20 images, georef avg **2.3 cm** (CE90 1.5 cm ≈ RTK precision),
reproj 0.096 (norm), ortho GSD 1.30 cm. Carrying the 4 MS bands costs nothing
geometrically. **ODM's SfM/pose/ortho on the RGB is exactly what we want to keep.**

> **ODM's own band alignment is structurally unfit for the M3M (~40 cm, uncorrectable).**
> Phase-correlation of run #5's ortho, ~200 textured tiles/band vs the RGB reference:
>
> | Band | Median | p90 | Max |
> |---|---|---|---|
> | Red | 30.7 px / **39.9 cm** | 62 px / 80 cm | 120 px |
> | Green | 31.7 px / **41.2 cm** | 72 px / 94 cm | 162 px |
> | NIR | 31.3 px / **40.8 cm** | 60 px / 78 cm | 87 px |
> | RedEdge | 31.2 px / **40.6 cm** | 62 px / 80 cm | 121 px |
>
> Fitting a similarity (translation+scale+rotation) to each shift field: **global
> translation only ~2 cm**, but the **residual after removing translation+scale+rotation
> is still ~40 cm** — i.e. **no single global 2D transform can fix it.** ODM computes one
> global homography per band from a few ECC samples (RedEdge got only ~2 good matches of
> 16), then stamps it across every frame; the true RGB↔MS relation is **per-capture**
> (each frame has its own dewarp + ~27 ms-motion parallax). Visually: every plant splits
> into offset ghosts and the MS footprint lands on a different shape than the RGB.
> **This is why ODM cannot make the combined stack — not tuning, a model limitation.**

**Custom per-capture pre-warp (`rig.py` + `prewarp.py`) — ~1–2 px, 20–40× better.**
Warm-start each band from the factory `DewarpHMatrix`, refine with homography ECC.
Head-to-head on captures × 4 bands (residual in RGB px ≈ 1.3 cm each):

| Method | DOF | Residual (median) | Time/refine | Note |
|---|---|---|---|---|
| dewarp only (factory H) | 0 | **55 px** (~72 cm) | 0 | basin start, not accurate alone |
| FFT / Fourier-Mellin | 4 | **90 px** ✗ | 1.8 s | *worse than nothing* — see below |
| FFT translation (phase-corr) | 2 | 13.6 px | 1.8 s | |
| euclidean ECC | 3 | 9.1 px | 2.2 s | |
| **homography ECC** | 8 | **1.25 px (~1.6 cm)** | 2.7 s | the winner |

- **The dewarp is a *basin start*, not a shortcut** — alone it's ~55 px. And its residual
  is **not** pure translation: only the 8-DOF homography reaches ~1 px (translation
  plateaus at ~14 px, euclidean ~9 px). The ~27 ms inter-band motion shows up as real
  scale/rotation/relief-parallax, not just an along-track slide.
- **Motion model barely affects compute** (1.8 → 2.7 s) — per-refine cost is dominated by
  image I/O + the 20 MP RGB undistort, not ECC iterations. So keep the accurate 8-DOF model
  and cut compute elsewhere (undistort RGB **once/capture**, parallelize).
- **FFT/Fourier-Mellin fails here** (90 px, NCC ≈ 0.04, garbage 257 px solutions): a regime
  mismatch — it needs large global rotation/scale on same-modality, well-textured images;
  we have a tiny residual, cross-band, low-texture canopy. Gradient-domain local ECC thrives
  exactly where the whole-image FFT magnitude approach collapses.

**Pre-warp product + speed (`prewarp.py`, measured on written TIFs).** Per-band residual
on the on-disk output: Green 1.06 px, Red 1.03 px, RedEdge 1.43 px, NIR 1.92 px (p90 ≤ 3.3),
coverage ~0.70 (MS FOV narrower than RGB). Speed (5280×3956 uint16 output):

| Mode | 60-cap subset | 391-cap flight (est.) |
|---|---|---|
| serial | 11.5 min | ~75 min |
| **parallel, 8 workers** | **4.5 min** | **~29 min** |

Caveats for the full flight: parallel scaling is only ~2.5× (memory/disk-write bound);
output is bulky (~23 MB/band DEFLATE-compressed carrier, ~36 GB flight — upsampling 5 MP
MS onto the 20 MP grid).

**End-to-end skip run wired + validated (`combined-sfm --prewarp`).** Disguise RGB→`Pan`,
ECC-prewarp each MS band into the **raw (distorted) RGB frame**, write 16-bit DEFLATE
carriers inheriting the RGB's `CaptureUUID` + a per-band `Camera:BandName`; ODM groups all
five, keeps Pan primary, logs **"Skipping band alignment"**, orthorectifies onto the RGB
DSM. Head-to-head on the same 20 captures (`combined_prewarp_20` vs `combined_prelim`,
phase-correlation, ~590 tiles/band):

| Metric | ODM alignment (run 5) | **`--prewarp`** |
|---|---|---|
| Band residual, median | ~40 cm | **6.1–6.5 cm** |
| Band residual, p90 | ~80–94 cm | **7.8–9.5 cm** |
| Geometry (georef avg / CE90) | 0.023 m / 1.5 cm | 0.024 m / 1.4 cm (same) |
| ODM runtime | 48.6 min | **11.6 min** |

**~6× tighter and ~4× faster** (skips ODM's 37-min ECC grind), and far more *consistent*
(p90 ~9 cm vs ~85 cm — no wild tiles). Two things mattered: (1) the **raw-frame** carriers —
the undistorted frame lands at ~13 cm because ODM undistorts again with the Pan camera
(RGB k1=−0.083) → double-undistort; re-distorting to the raw RGB grid drops it to ~6 cm.
(2) The remaining gap from the ~1–2 px per-capture figure is **ortho resampling + mosaic
blend** across overlapping captures — a ceiling of letting ODM mosaic our carriers, not a
bug. To approach per-capture accuracy would need our own per-capture orthorectification.

**Full 60-cap run (`combined_prewarp_60`, ODX 3.8.3).** Band residual **5.6–5.9 cm median /
~8 cm p90** (~1080 tiles/band) — holds at full scale, ~7× better than ODM. Recon 60/60, 1
component, reproj 0.109. Compute: **parallel prewarp staging ~10.3 min (8 workers) + ODM
25.0 min = ~35 min total**; carriers 5.8 GB (240 TIFs, DEFLATE).

Two follow-ups surfaced: (a) **staging under-scales** (10.3 min ≈ serial) — thread
oversubscription (cv2/OpenBLAS internal threads × 8 procs on 16 cores); pin workers to 1
thread (`cv2.setNumThreads(1)`, `OMP_NUM_THREADS=1`) before the 391-cap flight. (b) **georef
relaxed to ~0.11 m** (the `gps-accuracy=0.1` prior) vs RGB-only's 0.012 m at the same
reproj — RTK is ~1–2 cm, so drop `gps-accuracy` to ~0.02 to recover cm absolute (doesn't
affect the relative band co-registration). **Next: radiometric calibration (reflectance).**

## Cross-band RGB↔MS matching study (feature matching vs ECC)

Goal: improve per-capture band placement beyond the ECC step (`rig.refine_alignment`).
Residuals below are tiled gradient phase-correlation medians in the RGB pixel frame.
Visual report + inspection tool: `tools/inspect_pair.py`; artifact "Cross-Band Co-Registration".

**ECC is not reliably ~1 px — it fails often on low-contrast bands.** 12-capture sweep,
median residual and failure count (>5 px):

| Band | ECC med | ECC fails | Spectral SIFT | inliers | fails | Gray SIFT | inliers |
|---|---|---|---|---|---|---|---|
| Green | 1.10 | **3/12** | 1.02 | 934 | 0 | 1.00 | 816 |
| Red | 0.94 | 0 | 0.92 | 447 | 0 | 0.93 | 354 |
| RedEdge | 53.2 | **7/12** | 0.95 | 100 | 0 | 0.90 | 158 |
| NIR | 1.02 | 0 | 2.00 | 8 | **4/12** | 1.17 | 18 |

**Method that works (Idea A):** warp RGB into each MS band's native grid (equal
resolution/blur), reduce RGB to the spectrally-matched Bayer channel (G↔Green, R↔Red;
blue dropped — no MS overlap), CLAHE, SIFT, fit `MS_undist→RGB` directly from matches.
Sub-pixel with 0 failures on Green/Red/RedEdge. **Spectral channel helps overlap bands
(G/R) but grayscale is better for RedEdge/NIR** (grayscale is 59% green → carries canopy
structure the red channel lacks beyond RGB's range).

**NIR is the weak band for direct matching** (≤18 inliers, 33% failure). Fixed by the
**stack anchor (Idea B):** register R/RE/NIR into Green's grid (MS↔MS, same sensor,
100s of inliers), anchor Green→RGB once via the green channel, compose
`band→RGB = H_green→RGB ∘ H_band→green`. 8-capture medians: Green 1.02, Red 0.85,
RedEdge 0.95, **NIR 0.95 px (0/8 fail)**. Pooling all four bands' features into the
anchor ties Green-only — pooling not required; the value is the architecture.

**Detectors (NIR direct match):** dense detectors beat SIFT — AKAZE 128 inliers/0.95 px,
BRISK 73/0.96, KAZE 79/1.06, SIFT 13/1.00 (thin), **ORB fails** (4 inliers/27.7 px).
**CLAHE** lifts inlier counts ~37% (RedEdge SIFT 57→78). **SURF unavailable** (not in this
OpenCV build; still patented) — SIFT (free since 2020) is the right default.

**Recommendation:** replace per-band ECC with the stack anchor (SIFT/CLAHE Green anchor,
AKAZE fallback when thin, ECC as last resort); expected per-capture residual ~1 px
(~1.3 cm) flat vs ECC's variable 1–56 px. Then wire into `prewarp.py` and re-run the
60-cap ortho.

### DECISIVE 60-cap ortho test — feature vs ECC prewarp (wired: `--align feature|ecc`)

Wired the stack anchor into `prewarp.py` (`rig.feature_align_stack`, default `--align
feature`, per-band ECC fallback). Ran the full 60-cap `combined-sfm --prewarp` both ways;
measured band co-registration on the ortho with `scratchpad/measure_align.py` (GSD 1.30).

| Band | ECC med | FEAT med | ECC p90 | FEAT p90 |
|---|---|---|---|---|
| Red | 5.6 | 6.1 | 7.7 | 12.5 |
| Green | 5.9 | 6.2 | 8.3 | 12.9 |
| NIR | 5.6 | 6.0 | 8.7 | 12.5 |
| RedEdge | 5.7 | 6.1 | 8.1 | 12.4 |

Geometry identical (both 60/60 shots, reproj 0.109/0.111, georef 0.111 m) — SfM is driven
by the shared RGB/Pan, unaffected by MS placement. Scale deviation (Green): ECC 26 ppm vs
**FEAT 284 ppm**. Radial breakdown: feature is uniformly ~0.5 cm worse at every radius (not
an edge/extent artifact).

**Result: feature does NOT beat ECC on the ODM ortho — median ≈ equal (both ~6 cm), feature
slightly worse on p90 and 10× more scale variance.** Why:
- **The ortho is floor-limited (~6 cm), not registration-limited.** ECC's residual is a
  uniform ~5.7 cm across ALL bands, including the ones ECC placed at ~1 px AND the ones it
  failed on 25–58% of captures. So the floor is MS optics (~2.6 cm GSD resampled to 1.3 cm)
  + ODM's mosaic blend averaging over redundant overlap — per-capture homography quality
  barely moves it.
- **Feature's independently-fit homographies add between-capture variance.** ECC warm-starts
  from the factory DewarpHMatrix and stays near it → mutually-consistent per-capture Hs.
  SIFT+RANSAC fits each capture freely → accurate per-capture (~1 px) but more scale/projective
  jitter capture-to-capture → slightly worse mosaic consistency (p90, scale_dev). Confirmed
  on Green, which uses the bare anchor (no MS↔MS composition) and is still worse than ECC.

**Takeaway:** the per-capture robustness (fixing RedEdge/Green ECC failures) is real and
matters for single-capture products, but does NOT propagate through ODM's mosaic. To exploit
it we'd need our OWN per-capture orthorectification (bypass ODM's blend), or constrain the
feature fit to fewer DOF (affine/similarity, regularized toward factory H) to cut the
between-capture variance. For the ODM ortho path, **ECC prewarp remains marginally better +
cheaper** — keep it the default; `--align feature` stays available for robustness.

---
