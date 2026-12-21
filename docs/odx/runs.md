# ODX run log

Every ODX/ODM run on `subset_test`, for comparing new runs against. The numbers
are as recorded at the time. The band-placement study is in
[band-alignment.md](band-alignment.md). How to launch a run:
[harness.md](harness.md).

**Reference run for the custom pipeline: `combined_prewarp_60_full`** (ODX
3.8.4, 2026-10-06), on office at `~/Projects/OrthoGen/work/`. See "Linux port"
below. "Architecture B" in these notes means RGB-driven geometry with our own
band placement.

## Runs 1–5 (Windows, September 2026)

Test set: `subset_test` = 60 captures (90×90 m block), all 5 bands, all RTK-fixed.
Engine: bundled ODX (native WebODM, Dockerless), CPU-only (no NVIDIA GPU), 16 cores.
Runs 1–3 on **ODX 3.7.4**; run 4 on **ODX 3.8.3** (WebODM Desktop upgraded in place).
Full per-run detail is in each run's `orthogen_run.json` + `odm_report/stats.json`
under `%USERPROFILE%\OrthoGen_work\<run>`.

| # | Run | Bands used for geometry | Key settings | Time | Imgs recon. | Feat/img | Sparse pts | Reproj. err (px) | Georef residual (avg / y-std) |
|---|-----|------------------------|--------------|------|-------------|----------|-----------|------------------|-------------------------------|
| 1 | `baseline` | ODM auto (MS band, 1296 px) | radiometric=camera+sun, ortho/dem-res=2.6, pc=high, feat=high, gps-acc=0.1 | 39.2 min | 59/60 | 1963 | 4,822 | 0.351 | 0.81 m avg / 1.77 m std |
| 2 | `rgb_sfm_medium` | RGB only (1320 px) | feat=medium, pc=low, fast-orthophoto, ortho-res=1.3, gps-acc=0.1 | 5.7 min | **60/60** | 1444 | **14,157** | **0.109** | **0.012 m avg / 0.01 m std** |
| 3 | `ms_sfm_nir_high` | 4 MS bands, **NIR** primary (1296 px) | feat=high, primary-band=NIR, pc=low, fast-orthophoto, ortho-res=1.3, gps-acc=0.1 | 58.5 min | 60/60 | 3749 | 10,876 | 0.375 | 0.67 m avg / 0.49 m y-std (z-std 1.46 m) — **DEGENERATE** |
| 4 | `ms_sfm_nir_383_gsd` | 4 MS bands, **NIR** primary (1296 px), **ODX 3.8.3** | feat=high, primary-band=NIR, pc=low, fast-orthophoto, ortho/dem-res=2.6, gps-acc=0.1 | 27.8 min | **60/60** | 3749 | **35,458** | **0.146** | **0.42 m avg / 0.40 m y-std (z-std 0.05 m)** ✓ sound |
| 5 | `combined_prelim` | RGB-primary disguise, **ODM band-align ON**, ODX 3.8.3 (20-cap prelim) | primary=Pan(RGB), feat=medium, pc=low, fast-orthophoto, ortho-res=1.3, gps-acc=0.1 | 48.6 min¹ | **20/20** | 1306 | 4,376 | 0.096 (norm) | **0.023 m avg** (CE90 1.5 cm, LE90 3.4 cm) |

¹ SfM itself was ~22 s; the 47 min was almost entirely ODM's cross-modal **ECC band alignment** — the step whose output we then measured (and rejected) below.

> **⚠ Correction (post-hoc diagnosis).** Runs #1 and #3 (the MS-driven runs) did
> **not** produce valid 3D reconstructions. Their sparse point clouds are degenerate —
> Z scattered from ~−1.2e9 to +7.7e5 m (RGB's sit in a clean ~2 m slab at field
> elevation). ODM's absurd MS "GSD" of ~62 cm/px (true optical GSD is ~2.4 cm/px) is a
> *symptom*: GSD = camera-height-above-points ÷ focal, and the points are junk. The
> cameras still landed at correct RTK positions **only because `gps-accuracy=0.1` pins
> them regardless of geometry** — so the georef residuals in the table for #1/#3 measure
> the **GPS prior, not reconstruction quality**. Root cause: MS bands downsampled to
> 1296 px (`high`) or less don't yield enough reliable matches on low-texture ag imagery.
> Prior successful M3M-MS runs were on **ultra** (2592 px). Judge MS runs by point-cloud
> Z sanity + inlier reprojection, NOT georef residual. Only run #2 (RGB) is sound **on ODX 3.7.4**.
>
> **Resolved in run #4 (ODX 3.8.3).** The MS failure was an **engine limitation, not the
> sensor**. Feature *detection* was identical across engines (3749/img); 3.8.3's
> `bundle_outlier_filtering_type: AUTO` + `triangulation_type: ROBUST` rejected the bad MS
> matches that 3.7.4 passed through to poison triangulation. On 3.8.3 the same NIR-MS run
> produces a **sound reconstruction**: points in a 1.4 m slab at field elevation, implied
> GSD 2.45 cm/px (matches optical), z-std 1.46 m → **0.05 m**, 3.3× the points, real 298 MB
> ortho. The earlier "partly inherent to the sensor" framing was too pessimistic — the
> newer engine's outlier filtering was the missing piece. (`--gsd` is still not a flag in
> 3.8.3; run 4 "specified GSD" via `--orthophoto-resolution/--dem-resolution 2.6`.)
>
> **Band co-registration (run #4 ortho, phase-correlation on 86 textured tiles vs NIR
> primary):** all bands sub-pixel — RedEdge median **0.05 px** (0.14 cm), Green 0.16 px
> (0.41 cm), Red 0.30 px (0.78 cm; slightly higher likely radiometric, not geometric).
> ODM's per-capture ECC warp fully corrects even RedEdge's 27 px physical lens offset.
> **Verdict: native MS ortho is analysis-ready for NDVI/NDRE — Architecture B (RGB-pose
> propagation) is NOT needed for band co-registration.** Caveats for a production run:
> (1) run #4 used `radiometric-calibration=none` (raw DN, not reflectance) — set
> `camera+sun` for real index work; (2) absolute georef is ~0.4 m (vs RGB's ~0.01 m) —
> fine for single-date zone mapping; revisit if multi-temporal stacking needs tighter.
>
> **RGB↔MS cross-sensor alignment (why one combined stack needs Architecture B).**
> (1) The RGB ortho (run #2) and MS ortho (run #4) are independent solves + separate DSMs;
> measured offset between them = **median 20 cm, 90th pct 38 cm, max 1.1 m**, systematic
> shift only ~3 cm → spatially-varying/relief-driven, NOT a global shift a 2D registration
> could remove. (2) Ingestion test on **ODX 3.8.3 with `--primary-band RGB` forced**: engine
> STILL trims RGB (`Skipping RGB band (60 images)`) and reconstructs from a single MS band
> (fell through to Red, 2592×1944 camera) — verified via `image_list.txt`/`camera_models.json`,
> not the misleading "will use ... from rgb band" log line. So ODM cannot co-process RGB+MS
> in one run even on 3.8.3. **Conclusion: an aligned RGB+MS stack requires custom shared-
> extrinsics + common-DSM orthorectification (Architecture B); it cannot be coerced from ODM.**

## Linux port — 60-cap ECC prewarp re-run (2026-10-06)

Machine: Ubuntu 26.04, 32 cores, 29 GB RAM, RTX 5070 Ti 16 GB. Engine: **ODX 3.8.4** in the
`webodm/nodeodx:gpu` container (`./orthogen.sh`). Both runs `combined-sfm --prewarp --align ecc`
on all 60 captures, 8 prewarp workers. **A** = straight recreation of `combined_prewarp_60`
(same settings, fast-orthophoto, matcher pinned to FLANN as Windows auto-picked without a GPU).
**B** = `--full`: no fast-orthophoto (OpenMVS dense cloud → 2.5D mesh → ortho), pc-quality high,
DSM at 1.3 cm, skip-3dmodel, **GPU hamming matcher**, **gps-accuracy 0.02**.

| Run | Staging | ODM | Total | Recon | Sparse pts | Reproj (norm) | Georef avg / CE90 |
|---|---|---|---|---|---|---|---|
| Windows `combined_prewarp_60` (3.8.3, 16 cores, CPU) | 10.3 min | 25.0 min | ~35 min | 60/60, 1 comp | — | 0.109 | 0.111 m / — |
| **A** `combined_prewarp_60_linux` | **1.5 min** | **4.8 min** | **6.3 min** | 60/60, 1 comp | 10,749 | 0.111 | 0.126 m / 0.146 m |
| **B** `combined_prewarp_60_full` | **1.5 min** | **7.1 min** | **8.6 min** | 60/60, 1 comp | 14,154 | 0.109 | 0.0025 m / 0.0022 m |

**ODM stage times (s)** — from each run's `benchmark.txt` (also in `orthogen_run.json`):

| Stage | A | B |
|---|---|---|
| opensfm | 69 | 71 (GPU hamming matching) |
| openmvs (dense) | — | 56 |
| odm_filterpoints | 0 | 8 |
| odm_meshing | 17 | 33 |
| mvs_texturing | 146 | 163 |
| odm_georeferencing | 0 | 9 |
| odm_dem | 0 | 25 |
| odm_orthophoto | 50 | 40 |
| odm_report | 1 | 10 |

**Resources** — `tools/sample_resources.sh`, 5 s `docker stats` + `nvidia-smi` samples
(`work/<run>/resources.csv`). Memory is container usage minus inactive page cache, so treat
it as an upper bound on RSS.

| Run / phase | Peak mem | Mean CPU | Peak GPU mem / util |
|---|---|---|---|
| A staging | 7.3 GiB | 13.0 cores | idle |
| A ODM | 12.2 GiB | 7.0 cores | idle (FLANN, no dense) |
| B staging | 14.8 GiB | 11.9 cores | idle |
| B ODM | 17.1 GiB | 4.6 cores | 0.9 GiB / 75 % |

Disk: A 23 GB, B 27 GB (ortho 2.2 / 2.5 GB, B's DSM 0.2 GB at 1.3 cm, LAZ 73 MB).

**Notes.**
- **Port verified:** A reproduces the Windows geometry (60/60, 1 component, reproj 0.111 vs
  0.109, georef 0.126 vs 0.111 m) at ~5.5× less wall time. The 3.8.3→3.8.4 change shows no
  meaningful SfM difference at these settings.
- **Staging 10.3 → 1.5 min** with the same 8 workers, so the Windows "under-scaling" was largely
  platform/disk-bound (spawn + NTFS/OneDrive I/O), not only thread oversubscription.
- **Full pipeline costs only +2.3 min** (dense OpenMVS on GPU + DEM). Texturing still dominates
  both runs (~2.5 min, CPU).
- **B's georef 2.5 mm is the GPS prior, not accuracy.** With `gps-accuracy 0.02` the bundle pins
  cameras to their RTK positions harder; reproj is unchanged (0.109), so geometry isn't strained,
  but the residual is now below RTK precision (~1–2 cm) and measures the prior (cf. the
  run #1/#3 caveat above). Independent check needs GCPs/checkpoints.
- **Band co-registration, measured 2026-12-21:** about 6 cm in both runs, so the dense surface
  didn't lower it. The cause was a prewarp bug; with it fixed the same run gives 2.0–2.7 cm
  ([band-alignment.md](band-alignment.md) → "The 6 cm offset: cause and fix").


## ODX 3.8.8 (2026-12-21)

**Don't move the harness to 3.8.8 unless the lens is held.** On the test block it solves a
focal length of 3470 to 3473 px in every one of four solves, with 12 or 32 threads and with two versions
of the images. ODX 3.8.4 on the same images gives 3703.2 px and COLMAP 3706.

| | 3.8.8 as solved | 3.8.8, lens held at 3.8.4's values |
|---|---|---|
| Run | `combined_prewarp_60_odx388` | `combined_prewarp_60_odx388_lens` |
| Focal length | 3470 px | 3705 px |
| Surface against COLMAP's | 3.3 m high in the west, a 3–4 m step in the east | an even 5 cm high, like 3.8.4 |
| Cameras against RTK | about 1 cm | about 1 cm |
| Time, without staging | 7.1 min | 6.5 min |

- **The cameras matched RTK in both cases**, so that check didn't show the fault. Compare the
  focal length with DJI's or an earlier solve instead.
- Which change after 3.8.4 causes it hasn't been traced. Releases 3.8.5 to 3.8.8 changed how
  RTK precision is handled and updated OpenSfM.
- To hold the lens: `combined-sfm --hold-cameras cameras.json`.
- **Hole filling had failed in the earlier Linux runs we checked** (`_full`, `_mapfix`): GDAL
  couldn't write its temporary file as a non-root user. `tools/container.sh` now sets
  `CPL_TMPDIR=/tmp`. The effect on the older results isn't known.
- Memory: unlimited, a run took the machine to 23 of 29 GB. With a 22 GB cap and
  `--max-concurrency 12` it stayed at 14 GB.

How this compares with our own map: [ortho-vs-odx.md](../pipeline/ortho-vs-odx.md).

## Notes on runs 1–3

**Run 1 — baseline (stock ODM, all 5 bands).** Reference/control. Reconstruction
succeeds with excellent sub-pixel reprojection error (0.351 px), but only ~1963
features/image and 4822 sparse points because geometry is driven by a **5 MP MS
band downsized to 1296 px**. The georeferencing residual std (~1.8 m in Y) is far
larger than the RTK precision (~1–2 cm) — i.e. the reconstruction *geometry*, not
the GPS, is the limiting factor. This is exactly the weakness Architecture B
targets: driving SfM from the 20 MP RGB should sharply increase features/points
and tighten geometry, which should also improve band co-registration.

**Run 2 — RGB-only SfM (Architecture B, step 1).** Drives geometry from the 20 MP
RGB at `feature-quality medium` (1320 px ≈ the baseline's 1296 px). Result validates
the whole premise:
- **Georef residual collapsed from ~1.8 m std to ~0.01 m** — now consistent with the
  RTK precision. The reconstruction is finally as accurate as the GPS.
- **60/60 images reconstructed** (vs 59/60), **~3× the sparse tie points** (14,157 vs
  4,822), and **~3× lower reprojection error** (0.109 vs 0.351 px).
- Finished in 5.7 min (post-SfM stages turned down: pc=low + fast-orthophoto).

Surprise worth noting: RGB detected *fewer* raw features/image (1444 vs 1963) — the
field is fairly low-texture at 1320 px. So the win was **not** raw feature count; it
was **match quality + higher overlap**: RGB keypoints match far more reliably across
views, yielding many more valid tracks and a geometrically consistent, RTK-tight
reconstruction. Feature *density* was a red herring; feature *matchability* + overlap
were the real levers.

Next: since medium already nails cm-level georef, `feature-quality high` (2640 px) is
optional headroom (denser tracks), not a necessity. The open work is band-pose
propagation + DSM-based orthorectification (Architecture B, steps 2–3).

**Ingestion check (before run 3).** Inspected run 1's `opensfm/image_list.txt` +
`cameras.json` + console log. Confirmed: ODM **trims the RGB band** when it's mixed
with single-band MS (`[WARNING] Skipping RGB band (60 images)`), so SfM ran on 60
`_MS_G.TIF` at the 2592×1944 MS camera — the 20 MP RGB never entered geometry.
`primary_band: auto` selected **Green**; Red/NIR/RedEdge were 2D-warped onto Green.
Implication: ODM's native `--primary-band=RGB` path is **closed** on this dataset —
RGB geometry must come from a RGB-only run (run 2) + our own pose propagation.

**Run 3 — MS-only, NIR primary (band-choice + input-content control).** Four MS bands,
no RGB (avoids the trim), `feature-quality high` = 1296 px ≈ run 2's 1320 px, post-SfM
matched to run 2. Only variables vs baseline: primary band (Green→NIR) + turned-down
post-SfM. Two findings:
- **Band choice matters.** NIR primary ~doubled features/img (3749 vs 1963), got 60/60
  images (vs 59/60), 2.3× the points (10,876 vs 4,822), and tightened georef y-std 3.6×
  (1.77 → 0.49 m). NIR's canopy/soil contrast is far richer than Green on this vegetated
  field — Green was a poor auto-pick.
- **But the sensor is the ceiling.** Even the best MS band sits at ~0.5 m y-std (z-std
  1.46 m) — still ~50× looser than RGB's 0.01 m. At equal ~1300 px feature resolution,
  20 MP RGB beats 5 MP MS on *content*, and no band/quality knob closes the gap.
- Cost: NIR's feature richness made matching expensive — 58.5 min despite low pc + fast
  ortho (matching is ~O(n²) in features).

**Verdict for Test C.** Both native shortcuts are ruled out (RGB trimmed; MS self-SfM
caps at ~0.5 m). RGB-driven geometry (run 2) is the only cm-level source, so band
registration must be **RGB-pose propagation + DSM orthorectification (our code)**, not
an ODM MS re-run.

Compare subsequent runs against these rows (same subset).


