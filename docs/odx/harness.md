# ODX harness

How this repo drives ODX (WebODM's engine, a fork of ODM). It produced the
reference the custom pipeline is compared with. Results: [runs.md](runs.md).

The harness calls ODX's `run.py` directly: no WebODM server and no login. It
runs on ODX's own Python, which already has numpy, rasterio, GDAL, OpenCV,
pyproj, scipy and `opendm`, so nothing needs installing.

## Running it

**Linux (office)**, inside `webodm/nodeodx:gpu`, ODX 3.8.4 at `/code`. Needs
Docker and the NVIDIA container toolkit.

```bash
./orthogen.sh <command> [args]          # OrthoGen CLI
tools/inspect.sh [args]                 # cross-band inspection tool
tools/container.sh <script.py> [args]   # any project script in the container
```

The project is mounted at `/project` and runs as your user. Environment
variables: `ORTHOGEN_IMAGE`, `ORTHOGEN_GPUS` (default `all`, empty turns the GPU
off), `ORTHOGEN_WORK` (must stay inside the project, since only that is mounted).

**Windows**, on the WebODM Desktop install (ODX 3.8.3):

```bat
orthogen.bat <command> [args]
```

## Commands

| Command | What it does |
|---|---|
| `doctor` | Check the engine paths and work folder |
| `ingest --input subset_test` | Read XMP, group the five files of each capture by `CaptureUUID`, write `captures.csv` and `captures.json`, and report completeness and RTK state |
| `baseline` | Stock ODX on all five bands (control) |
| `rgb-sfm` | ODX on RGB only: poses and surface |
| `ms-sfm [--primary-band NIR]` | ODX on the four MS bands only |
| `combined-sfm` | RGB + MS in one run, with RGB disguised as the primary band so ODX keeps it |

Useful `combined-sfm` options:

| Option | Effect |
|---|---|
| `--prewarp` | Place the MS bands on the RGB ourselves and skip ODX's alignment (which is about 40 cm off) |
| `--align ecc` or `feature` | How `--prewarp` places them. ECC is the default |
| `--full` | Dense cloud, 2.5D mesh, DSM, GPU matcher, `gps-accuracy` 0.02 |
| `--limit N` | First N captures only |
| `--dry-run` | Print the ODX command without running it (every run command has this) |

Each run writes `orthogen_run.json` with its settings, command and stage times.
To log memory and GPU use:

```bash
tools/sample_resources.sh og_run work/run/resources.csv &
ORTHOGEN_CONTAINER_NAME=og_run ./orthogen.sh combined-sfm --prewarp --name run
```

## Code map

| File | Role |
|---|---|
| `orthogen/config.py` | Engine and project paths, M3M rig facts |
| `orthogen/metadata.py` | XMP parsing, capture grouping, CSV and JSON export |
| `orthogen/odm_runner.py` | Stage images, build and run the ODX command |
| `orthogen/cli.py` | Commands |
| `orthogen/rig.py` | MS→RGB placement: undistort, factory matrix, ECC or feature matching, QA |
| `orthogen/prewarp.py` | Warp the MS bands into the raw RGB frame, in parallel |
| `orthogen/disguise.py` | Rename RGB's band in the XMP so ODX keeps it |
| `orthogen_cli.py`, `orthogen.sh`, `orthogen.bat` | Launchers |

## Limits we hit

- **ODX drops the M3M's RGB when MS bands are present**, even with
  `--primary-band RGB`. Renaming the band (`disguise.py`) avoids it.
- **ODX's own MS→RGB alignment is about 40 cm off** here
  ([band-alignment.md](band-alignment.md)).
- **MS pixels are resampled twice**: into the RGB frame, then into the ortho.
- **The georeferencing residual can mislead.** On ODX 3.7.4 the MS-only runs had
  meaningless points while the cameras still looked right, because the RTK
  prior held them ([runs.md](runs.md)). Check point heights too.

## Launch gotchas

- **Windows: don't launch `winrun.bat` as a subprocess.** It resolves its own
  paths wrongly. The harness calls `run.py` with the same environment instead,
  and `venv\Scripts` has to be first on `PATH`.
- **Windows: use the `orthogen_cli.py` launcher**, not `python -m orthogen`. The
  bundled Python ignores `PYTHONPATH`.
- **Windows: keep the work folder out of OneDrive.** Its sync locks fresh files
  and breaks ODX's cleanup.
- **There is no `--gsd` flag.** Use `--orthophoto-resolution` and
  `--dem-resolution`, in cm per pixel.
