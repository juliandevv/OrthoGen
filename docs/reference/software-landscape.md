# Software landscape

What exists for each stage, researched **2026-12-21** from release notes,
repositories and forums. Results marked *reported* are the authors' own and
haven't been repeated here.

## ODX and ODM

- WebODM forked its engine as **[ODX](https://github.com/WebODM/ODX/releases)**
  in April 2026. Latest is 3.8.8 (2026-12-18). 3.8.4 trusts RTK only when it is
  fixed, and 3.8.5 reads DJI XMP more reliably. Office runs 3.8.4.
- **[ODM](https://github.com/OpenDroneMap/ODM/releases)** carries on separately,
  latest 3.6.2 (2026-08-12).
- Neither release line has a fix for M3M RGB↔MS alignment that we could find.
  ODM doesn't support reflectance panels
  ([forum](https://community.opendronemap.org/t/27084)).

## M3M work by others

- **[ODM PR 2080](https://github.com/OpenDroneMap/ODM/pull/2080)**, open and
  unmerged: uses DJI's `CalibratedHMatrix` between MS bands. *Reported:* NIR
  error from 20 px to 1 px. The cause was matching that locked onto the
  neighbouring crop row ([forum](https://community.opendronemap.org/t/26988)).
- **[Agronome-ai/ODX](https://github.com/Agronome-ai/ODX)** (AGPL), a fork with
  [M3M findings](https://github.com/Agronome-ai/ODX/blob/HEAD/DJI_M3M_FINDINGS.md).
  *Reported:*
  - Levelling seams per band puts a patchwork into NDVI. Turn it off.
  - Blending on the DSM with a weight of cos(view angle)^60 comes close to Pix4D.
  - View angle alone moves NDVI by 0.024 across a swath.
  - The fix worth building is one reconstruction that feeds both the RGB and MS
    orthos.

## COLMAP

[Changelog](https://github.com/colmap/colmap/blob/main/CHANGELOG.rst). BSD licence.

- 4.0 took in GLOMAP as the global mapper. 4.1 fixed empty depth maps on
  Blackwell GPUs (office has one). 4.2.0 fixed alignment and scale with
  position priors on rigs. 4.2.1 (2026-09-29) fixed a global-mapper regression.
  **Use 4.2.1 or later.**
- The GPU bundle adjuster (Caspar) is off by default and can't refine rig
  offsets. Ceres handles a few hundred images.
- `pycolmap-cuda12` wheels are Linux only.

## Other pieces

| Stage | Option | Licence | Use |
|---|---|---|---|
| Dense stereo | OpenMVS 2.4.0 | AGPL | What ODX uses. Fallback for COLMAP's stereo |
| Orthorectify | [Orthority](https://github.com/leftfield-geospatial/orthority) 0.7.0 | AGPL | Cross-check for our own code |
| Matching | RoMa v2, LoMa | MIT | Only if SIFT fails |
| Matching across bands | MINIMA | Apache-2.0 | Only if SIFT fails |
| Splatting | gsplat 1.5.3 | Apache-2.0 | Not for index maps |

AGPL tools are fine as separate programs or references. Copying their code into
ours would bring the licence with it.

## Radiometry

Parked, kept here as the starting point.

- **[DEDAL calibration](https://dedal.jic.ac.uk/calibration/)**
  ([code](https://zenodo.org/records/23286715), MIT, M3M only): black level,
  vignetting, gain and exposure, sunlight sensor, then a panel factor per band.
  *Reported:* 3.3–4.2 % median error per band, and about ten times worse
  without the sunlight sensor.
- Agronome *reports* the opposite for ODX's use of that sensor: `camera+sun`
  was worse than `camera`. Test it on our own flights.

## Storage in Azure

- Cloud-optimised GeoTIFFs in Blob storage with a STAC catalogue, served by
  TiTiler (MIT) if needed.
- [Planetary Computer Pro](https://learn.microsoft.com/en-us/azure/planetary-computer/microsoft-planetary-computer-pro-overview)
  is the managed version. Prices weren't found.
