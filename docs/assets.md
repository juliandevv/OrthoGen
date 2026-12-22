# Machines, imagery and runs

Where everything that isn't in this repo lives, and how to reach it. When you
create, move or copy a dataset or a run worth keeping, update this page. Status
of the work itself: [status.md](status.md). Checked 2026-12-21.

## Machines

| Machine | What it's for | Access |
|---|---|---|
| **office** (Ubuntu 26.04, 32 threads, 29 GB RAM, RTX 5070 Ti 16 GB) | All processing. About 500 GB free | `ssh office` from the laptop. Docker works without sudo |
| **Laptop** (Windows 11, 16 GB RAM, no NVIDIA GPU) | Docs, code, small checks | Local. ODX 3.8.3 in WebODM Desktop |

**From the laptop, use Windows OpenSSH** (the PowerShell tool). Git Bash's `ssh`
doesn't find the `office` alias. PowerShell mangles nested quotes, so write a
script, `scp` it over and run `ssh office 'bash /path/script.sh'`. For anything
long, start it detached on office (`nohup` or a named container) and check on it.

Office is shared with other projects, and the `harcnav` container is a running
service. Leave it alone and look at `nvidia-smi` and `free -g` before a heavy job.

**Limit every container's memory.** Office went down on 2026-12-21 while two of our
containers ran side by side without limits; a coworker reported that Docker had used
up the memory. Run one heavy job at a time and pass `--memory` and `--memory-swap`
(the same value, at most 22 GB in total), as the scripts in `analysis/ortho-build/` do.

## Repo

GitHub `juliandevv/OrthoGen`, **public**.

| Where | Branch |
|---|---|
| office `~/Projects/OrthoGen` | `linux_harness` (the engine runs from `work/engine_src`) |
| Laptop `C:\Users\devrj\OneDrive - Haggerty Creek Ltd\1-Projects\OrthoGen` | `custom-pipeline`, cut from `linux_harness` 2026-12-21 |

`linux_harness` is one commit ahead of `master` and isn't merged.

## Imagery

Never in git.

| Data | office | Laptop |
|---|---|---|
| `subset_test`: 60 captures, 300 images, 3.0 GB, plus `captures.csv` and `captures.json` | `~/Projects/OrthoGen/subset_test/`, and `subset_test.zip` beside it | `subset_test/` in the repo folder |
| Full flight `DJI_202609091043_001_Corteva`: 391 captures, 20 GB | **not found** on the main disk or the USB drive | **not found** in this project or `Mapping` |

The full flight isn't on office's USB drive either (searched 2026-12-21). It may
still be on the drone's card, another external drive or SharePoint.

**Other M3M flights**, on office's 1.9 TB USB drive, mounted at `/shared/storage`
by the user on 2026-12-21. The mount is read-write and holds other people's data:
**only read from it**, and copy what you need into `work/`. All frames sampled
have fixed RTK. Folders are named after growers, so this table gives flight IDs
only (find them with `find /shared/storage -name 'DJI_<id>*'`).

| Flight ID | Captures | Height | Top speed | Oblique frames | Use |
|---|---|---|---|---|---|
| `202609021031_006` | 70 | 50 m | 4.7 m/s | yes | Small second site, same flying as the test block |
| `202609231530_002` | 355 | 54 m | 4.6 m/s | yes | Second site at nearly full-flight size |
| `202609231508_001` | 386 | 54 m | 4.5 m/s | none seen | Same day, no obliques in the sample |
| `202609020956_002` | 154 | 150 m | 13.5 m/s | yes | Tests height and speed |
| `202609020915_001`, `202608271037_001`, `202608271200_001`, `202608271231_001` | 269–484 | 150 m | 13.6 m/s | yes | Larger flights at 150 m |

From a sample of 48 frames per flight. Some keep RGB and MS in separate
`jpg_files` and `tif_files` folders.

## Runs on office

In `~/Projects/OrthoGen/work/` (gitignored). Each has `orthogen_run.json` with
its settings.

| Run | Size | What it is |
|---|---|---|
| `combined_prewarp_60_full` | 27 GB | **The reference.** ODX 3.8.4, dense cloud, DSM. Keep it |
| `combined_prewarp_60_linux` | 23 GB | Same images with the older fast settings, sparse surface, no DSM |
| `colmap_60` | 20 GB | Phase 1: COLMAP solves (`sparse/`), dense stereo and DSMs (`dsm/`). Main solve `sparse/inc_enu_pp/0`, in a local east-north-up frame. No `orthogen_run.json`; settings are in `scripts/` and `logs/` ([colmap-vs-odx.md](pipeline/colmap-vs-odx.md)) |
| `combined_prewarp_60_mapfix` | 27 GB | The reference's settings with the prewarp bug fixed. Use it for MS comparisons |
| `metric_60`, `mapfix_src` | small | Ortho metric validation, and the code copy the fixed run used |
| `band_60` | 1.7 GB | Phase 2: band matches on four flights, and COLMAP solves of a second flight with Green as a free camera (`site2/sparse/rig/0`) |
| `combined_prewarp_60_odx388`, `combined_prewarp_60_odx388_lens` | | ODX 3.8.8, as solved (wrong focal length) and with the lens held. Compare with the second ([runs.md](odx/runs.md) → "ODX 3.8.8") |
| `ortho_60` | | Our first orthophotos (`p60b`), superseded by the engine's runs |
| `audit_60fix`, `audit_s2fix`, `audit_355fix`, `audit_386fix`, `audit_150fix` | 0.6–3 GB each | **The engine's current maps** of five flights ([ortho-vs-odx.md](pipeline/ortho-vs-odx.md)). Results in each `run.json` |
| `orthos` | 23 GB | **Start here to look at the maps.** Copies of the current maps of all five flights (`ours_*`: RGB, MS, DSM, mask) and the test block's five ODX orthophotos (`odx*`), ready for QGIS. Not updated by new runs |
| `eng_*`, `rs_*`, `final_*`, `audit_60`, `audit_150`, `audit_355h`, `fus_*` | about 25 GB | Earlier engine runs and before/after tests. `audit_355h` holds the focal length. Safe to delete once nobody needs the comparisons |
| `engine_src` | small | Copy of the repo's `engine/`, the one to run |
| `rigba_60` | 1.2 GB | Rolling-shutter and joint-adjustment study, with COLMAP solves of two more flights |
| `audit_60` | 6.1 GB | Audit of Phase 1: scripts, logs and extra solves |
| `smoke_linux_10` | 3.3 GB | 10-capture smoke test |

Useful files in the reference: `opensfm/reconstruction.topocentric.json` (poses,
local frame; the UTM copy `reconstruction.json` has a scale error in its cameras),
`cameras.json` (solved intrinsics), `odm_dem/dsm.tif` (1.3 cm),
`odm_orthophoto/odm_orthophoto.tif`,
`odm_georeferencing/odm_georeferenced_model.laz`, `odm_report/stats.json`.

The Windows runs from September were in `%USERPROFILE%\OrthoGen_work` and are
gone; their numbers are in [odx/runs.md](odx/runs.md).

## Docker images on office

| Image | Version | For |
|---|---|---|
| `webodm/nodeodx:gpu` | ODX 3.8.4 (image of 2026-09-24) | The harness. Don't update it: the reference was made with it |
| `webodm/nodeodx` 3.8.8, by digest only | `webodm/nodeodx@sha256:29c26321ca4674c3ad81627bda94a4ce8c25ec16a1a02c7905dbe12efa558c6c` | Comparison only. Solves a wrong focal length ([runs.md](odx/runs.md)) |
| `colmap/colmap:latest` | 4.3.0.dev0 with CUDA (2026-11-09), no Python or pycolmap | Geometry. Use it by digest: `colmap/colmap@sha256:4ffca49467bed9f1aef6944c5822d3da3b9257b3253fb4f0e22c012673185d98` |

## Related repos

| Repo | What to borrow |
|---|---|
| `juliandevv/volumes` (private; office `~/Projects/volumes`) | COLMAP scripting, dense stereo, exposure compensation, experiment and QA habits. It has no RTK priors, map coordinates, rigs or orthorectification |
