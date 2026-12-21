"""OrthoGen command-line interface.

Run on the ODM engine's Python (has the full geo stack + opendm) via the launcher::

    ./orthogen.sh ingest --input subset_test      (Linux, inside webodm/nodeodx)
    orthogen.bat ingest --input subset_test       (Windows, WebODM Desktop venv)

Commands:
    ingest    Parse XMP, group captures by UUID, write capture table + validation.
    baseline  Stock ODM run on all 5 bands (control reference).  [--dry-run to preview]
    rgb-sfm   ODM run on RGB only -> poses + dense DSM.           [--dry-run to preview]
    doctor    Check the ODM engine paths + work dir are present.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import platform
import socket
import sys
import time
from pathlib import Path

from . import config, disguise, __version__
from .metadata import Dataset
from . import odm_runner

# --- Documented run settings (edit here; recorded into each run manifest) ---
# Baseline = stock ODM on all 5 bands, the control every later run compares to.
# Resolutions match the M3M multispectral native GSD (~2.6 cm/px at 50 m AGL);
# gps-accuracy reflects RTK-fixed positioning. Keep these stable across runs.
BASELINE_SETTINGS = {
    "radiometric-calibration": "camera+sun",  # camera cal + sunshine sensor (DLS)
    "orthophoto-resolution": 2.6,             # cm/px (MS native)
    "dem-resolution": 2.6,                    # cm/px
    "dsm": True,
    "pc-quality": "high",
    "feature-quality": "high",
    "gps-accuracy": 0.1,                       # m (RTK-fixed)
    "auto-boundary": True,                     # crop ortho to data hull
    "cog": True,                               # cloud-optimized GeoTIFF outputs
}

# RGB-only geometry (Architecture B, step 1): poses from 20 MP RGB.
# Track-reconstruction focus: feature-quality=medium (1320 px, ~= the MS
# baseline's 1296 px but from a sharper 20 MP source), and everything AFTER
# SfM turned down for speed (fast-orthophoto + pc-quality low), since the SfM
# metrics we compare come out before densify. gps-accuracy matches the baseline
# for a fair georef-residual comparison.
RGB_SFM_SETTINGS = {
    "feature-quality": "medium",              # 1320 px feature extraction
    "pc-quality": "low",                       # minimal densify (not the focus)
    "fast-orthophoto": True,                    # skip full 3D mesh
    "orthophoto-resolution": 1.3,             # cm/px (RGB native)
    "gps-accuracy": 0.1,                        # m (RTK), same as baseline
    "auto-boundary": True,
    "cog": True,
}

# MS-only geometry control (Architecture B diagnostic): drive SfM from the four
# multispectral bands (no RGB -> avoids ODM's "redundant bands" RGB trim), at the
# SAME effective feature resolution as the RGB run so the comparison isolates
# *image content* (5 MP MS vs 20 MP RGB), not the knob. feature-quality=high on the
# 5 MP MS = 1296 px, ~= the RGB run's medium (1320 px). Post-SfM turned down to match
# the RGB run (tracks come out before densify). primary-band selects which band drives
# SfM; run #1 auto-picked Green, so this defaults to NIR (highest canopy/soil contrast).
MS_SFM_SETTINGS = {
    "feature-quality": "high",                # 1296 px (~= RGB medium's 1320 px)
    "primary-band": "NIR",                     # run #1 auto=Green; NIR for veg contrast
    "pc-quality": "low",                       # match RGB run (not the focus)
    "fast-orthophoto": True,                    # match RGB run
    "orthophoto-resolution": 1.3,             # match RGB run (parity)
    "gps-accuracy": 0.1,                        # m (RTK), same as baseline
    "auto-boundary": True,
    "cog": True,
}

# Combined RGB+MS in one ODM pass via the RGB-as-primary disguise (Architecture B).
# RGB is renamed to a neutral band ("Pan") so ODM keeps it and drives SfM from the
# 20 MP RGB; the four MS bands are then aligned to it and orthorectified onto the RGB
# DSM in the same run. Geometry knobs mirror the RGB-only SfM run. Band alignment is
# LEFT ON here (ODM's global per-band homography) as the baseline; a later variant
# skips it to inject rig.py's per-capture placement instead.
COMBINED_SFM_SETTINGS = {
    "primary-band": disguise.NEUTRAL_RGB_BAND,  # the disguised RGB band
    "feature-quality": "medium",              # 1320 px (RGB geometry)
    "matcher-type": "flann",                   # pinned: Windows (no GPU) auto-picked FLANN;
                                               # with a GPU + >=32 images, auto picks hamming
    "pc-quality": "low",                       # minimal densify (not the focus)
    "fast-orthophoto": True,                    # skip full 3D mesh
    "orthophoto-resolution": 1.3,             # cm/px (RGB native)
    "gps-accuracy": 0.1,                        # m (RTK)
    "auto-boundary": True,
    "cog": True,
}

# --full: the combined run WITHOUT fast-orthophoto (applied on top of
# COMBINED_SFM_SETTINGS). ODM builds a dense cloud (OpenMVS, GPU) -> 2.5D mesh ->
# ortho, instead of a mesh from the sparse SfM points, so relief is modelled far
# better. The 3D textured model is skipped (the ortho uses the 2.5D mesh). Also: the
# GPU matcher, a DSM for later own-orthorectification, and gps-accuracy at RTK
# precision (0.1 relaxed georef to ~0.11 m in combined_prewarp_60; RTK is ~1-2 cm).
COMBINED_FULL_OVERRIDES = {
    "fast-orthophoto": None,                   # off -> dense point cloud
    "pc-quality": "high",                      # dense cloud from half-res depth maps
    "dsm": True,
    "dem-resolution": 1.3,                     # cm/px (RGB native)
    "skip-3dmodel": True,                      # ortho uses the 2.5D mesh
    "matcher-type": "hamming",                 # GPU matcher
    "gps-accuracy": 0.02,                      # m (RTK precision)
}

# Key ODM artifacts to record for verification.
_OUTPUT_ARTIFACTS = [
    "odm_orthophoto/odm_orthophoto.tif",
    "odm_dem/dsm.tif",
    "odm_report/report.pdf",
    "odm_report/stats.json",
    "opensfm/reconstruction.json",
    "cameras.json",
    "odm_georeferencing/odm_georeferenced_model.laz",
    "odm_georeferencing/proj.txt",
]


def _resolve(input_arg: str) -> Path:
    p = Path(input_arg)
    if not p.is_absolute():
        # allow bare names relative to the project root (e.g. "subset_test")
        cand = config.PROJECT_ROOT / input_arg
        p = cand if cand.exists() else p
    return p


def cmd_doctor(_args):
    problems = config.validate_engine()
    print("ODX_HOME:", config.ODX_HOME)
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("WORK_DIR:", config.WORK_DIR)
    print(f"ODM engine {config.engine_version()}: OK")
    return 0


def cmd_ingest(args):
    folder = _resolve(args.input)
    print(f"Ingesting {folder} ...")
    ds = Dataset.from_folder(folder)
    report = ds.validate()
    print(json.dumps(report, indent=2))

    out_dir = _resolve(args.out) if args.out else folder
    out_dir.mkdir(parents=True, exist_ok=True)
    ds.to_csv(out_dir / "captures.csv")
    ds.to_json(out_dir / "captures.json")
    print(f"Wrote {out_dir/'captures.csv'} and captures.json")
    # exit non-zero if any capture is incomplete
    return 0 if not report["incomplete_captures"] else 2


def _band_images(ds: Dataset, bands):
    for c in ds.captures:
        for b in bands:
            img = c.bands.get(b)
            if img:
                yield Path(img.path)


def _summarize_outputs(project_dir: Path) -> dict:
    out = {}
    for rel in _OUTPUT_ARTIFACTS:
        p = project_dir / rel
        out[rel] = {
            "exists": p.exists(),
            "size_bytes": p.stat().st_size if p.exists() else 0,
        }
    return out


def _read_benchmark(path: Path) -> dict:
    """Per-stage runtimes from ODM's benchmark.txt ("<stage> runtime: <s> seconds")."""
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            stage, _, rest = line.partition(" runtime: ")
            if rest:
                out[stage] = round(float(rest.split()[0]), 1)
    return out


def _run_project(name: str, folder: Path, bands: list, settings: dict,
                 dry_run: bool, stager=None) -> int:
    """Shared run path: stage images, write a manifest, run ODM (logged), summarize.

    ``stager(ds, project_dir) -> int`` overrides the default hard-link staging
    (used by the combined run, which copies + disguises RGB and hard-links MS).
    """
    ds = Dataset.from_folder(folder)
    complete = [c for c in ds.captures if not c.missing_bands]
    project_parent = config.WORK_DIR
    project_dir = project_parent / name
    project_dir.mkdir(parents=True, exist_ok=True)

    staged = 0
    staging_seconds = 0.0
    if not dry_run:
        t_stage = time.time()
        if stager is not None:
            staged = stager(ds, project_dir)
        else:
            staged = odm_runner.stage_images(_band_images(ds, bands), project_dir)
        staging_seconds = time.time() - t_stage
        print(f"Staged {staged} images ({'+'.join(bands)}) into {project_dir/'images'} "
              f"in {staging_seconds/60:.1f} min")

    started = _dt.datetime.now().astimezone().isoformat()
    manifest = {
        "orthogen_version": __version__,
        "run_name": name,
        "started": started,
        "host": socket.gethostname(),
        "platform": platform.platform(),
        "odm_engine": {"path": str(config.ODX_HOME), "version": config.engine_version()},
        "input_folder": str(folder),
        "bands": bands,
        "captures_total": len(ds.captures),
        "captures_complete": len(complete),
        "images_staged": staged,
        "staging_seconds": round(staging_seconds, 1),
        "settings": settings,
        "command": odm_runner.build_command(name, project_parent, settings),
    }
    manifest_path = project_dir / "orthogen_run.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"Run manifest -> {manifest_path}")
    if dry_run:
        odm_runner.build_command(name, project_parent, settings)
        print("[dry-run] not launching ODM")
        return 0

    log_path = project_dir / "orthogen_odm_console.log"
    code, elapsed = odm_runner.run(name, project_parent, settings,
                                   log_path=log_path)

    manifest["finished"] = _dt.datetime.now().astimezone().isoformat()
    manifest["exit_code"] = code
    manifest["elapsed_seconds"] = round(elapsed, 1)
    manifest["console_log"] = str(log_path)
    manifest["outputs"] = _summarize_outputs(project_dir)
    manifest["odm_stage_seconds"] = _read_benchmark(project_dir / "benchmark.txt")
    manifest_path.write_text(json.dumps(manifest, indent=2))

    print(f"\n{'='*60}\nODM exit={code}  elapsed={elapsed/60:.1f} min")
    print(f"Project: {project_dir}")
    for rel, info in manifest["outputs"].items():
        mark = "OK " if info["exists"] else "-- "
        mb = info["size_bytes"] / 1e6
        print(f"  [{mark}] {rel}  ({mb:.1f} MB)" if info["exists"] else f"  [{mark}] {rel}")
    print(f"Manifest + log written to {project_dir}")
    return code


def cmd_baseline(args):
    folder = _resolve(args.input)
    settings = dict(BASELINE_SETTINGS)
    if args.pc_quality:
        settings["pc-quality"] = args.pc_quality
    if getattr(args, "primary_band", None):
        settings["primary-band"] = args.primary_band
    return _run_project(args.name, folder, config.ALL_BANDS, settings, args.dry_run)


def cmd_rgb_sfm(args):
    folder = _resolve(args.input)
    settings = dict(RGB_SFM_SETTINGS)
    if args.pc_quality:
        settings["pc-quality"] = args.pc_quality
    if args.feature_quality:
        settings["feature-quality"] = args.feature_quality
    return _run_project(args.name, folder, ["RGB"], settings, args.dry_run)


def cmd_ms_sfm(args):
    folder = _resolve(args.input)
    settings = dict(MS_SFM_SETTINGS)
    if args.feature_quality:
        settings["feature-quality"] = args.feature_quality
    if args.primary_band:
        settings["primary-band"] = args.primary_band
    if args.pc_quality:
        settings["pc-quality"] = args.pc_quality
    if args.orthophoto_resolution:
        # ODM has no --gsd flag; orthophoto/dem-resolution (cm/px) IS the GSD control.
        settings["orthophoto-resolution"] = args.orthophoto_resolution
        settings["dem-resolution"] = args.orthophoto_resolution
    return _run_project(args.name, folder, config.MS_BANDS, settings, args.dry_run)


def cmd_combined_sfm(args):
    """RGB+MS in one ODM pass: disguise RGB as primary band, all 5 bands survive,
    ODM aligns MS to RGB and orthorectifies onto the RGB DSM."""
    folder = _resolve(args.input)
    settings = dict(COMBINED_SFM_SETTINGS)
    if args.full:
        settings.update(COMBINED_FULL_OVERRIDES)
        settings = {k: v for k, v in settings.items() if v is not None}
    if args.feature_quality:
        settings["feature-quality"] = args.feature_quality
    if args.pc_quality:
        settings["pc-quality"] = args.pc_quality
    if args.hold_cameras:
        settings.update({"cameras": args.hold_cameras, "use-fixed-camera-params": True})
    if args.max_concurrency:
        settings["max-concurrency"] = args.max_concurrency
    # --prewarp implies skip-band-alignment (we own the MS placement)
    if args.skip_band_alignment or args.prewarp:
        settings["skip-band-alignment"] = True

    limit = args.limit
    prewarp = args.prewarp
    work_px = args.work_px
    workers = args.prewarp_workers
    align = args.align

    def stager(ds, project_dir):
        complete = [c for c in ds.captures if not c.missing_bands]
        if limit:
            complete = complete[:limit]
        if prewarp:
            print(f"Staging {len(complete)} captures: RGB (disguised) + {align}-prewarped "
                  f"MS carriers (work_px={work_px}, workers={workers or 'auto'})")
            return odm_runner.stage_combined_prewarp(complete, project_dir,
                                                     work_px=work_px, workers=workers, align=align)
        rgb = [c.bands["RGB"].path for c in complete if c.bands.get("RGB")]
        ms = [c.bands[b].path for c in complete for b in config.MS_BANDS
              if c.bands.get(b)]
        print(f"Staging {len(complete)} captures: {len(rgb)} RGB (disguised) "
              f"+ {len(ms)} MS")
        return odm_runner.stage_combined(rgb, ms, project_dir)

    return _run_project(args.name, folder, config.ALL_BANDS, settings,
                        args.dry_run, stager=stager)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="orthogen", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="check ODM engine paths + work dir")
    d.set_defaults(func=cmd_doctor)

    i = sub.add_parser("ingest", help="parse XMP + group captures")
    i.add_argument("--input", default="subset_test", help="image folder (or name under project root)")
    i.add_argument("--out", default=None, help="output dir for captures.csv/json (default: input folder)")
    i.set_defaults(func=cmd_ingest)

    b = sub.add_parser("baseline", help="stock ODM run, all 5 bands (control)")
    b.add_argument("--input", default="subset_test")
    b.add_argument("--name", default="baseline")
    b.add_argument("--pc-quality", default=None,
                   help="override documented pc-quality (ultra/high/medium/low/lowest)")
    b.add_argument("--primary-band", default=None,
                   help="force SfM primary band (e.g. RGB) instead of auto")
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(func=cmd_baseline)

    r = sub.add_parser("rgb-sfm", help="ODM run on RGB only -> poses (track reconstruction)")
    r.add_argument("--input", default="subset_test")
    r.add_argument("--name", default="rgb_sfm_medium")
    r.add_argument("--feature-quality", default=None,
                   help="override documented feature-quality (ultra/high/medium/low/lowest)")
    r.add_argument("--pc-quality", default=None,
                   help="override documented pc-quality")
    r.add_argument("--dry-run", action="store_true")
    r.set_defaults(func=cmd_rgb_sfm)

    m = sub.add_parser("ms-sfm", help="ODM run on the 4 MS bands only, chosen primary band")
    m.add_argument("--input", default="subset_test")
    m.add_argument("--name", default="ms_sfm_nir_high")
    m.add_argument("--primary-band", default=None,
                   help="band that drives SfM (Green/Red/RedEdge/NIR); default NIR")
    m.add_argument("--feature-quality", default=None,
                   help="override documented feature-quality (ultra/high/medium/low/lowest)")
    m.add_argument("--pc-quality", default=None,
                   help="override documented pc-quality")
    m.add_argument("--orthophoto-resolution", type=float, default=None,
                   help="explicit output GSD in cm/px (sets ortho + dem resolution; ODM's real 'GSD' control)")
    m.add_argument("--dry-run", action="store_true")
    m.set_defaults(func=cmd_ms_sfm)

    c = sub.add_parser("combined-sfm",
                       help="RGB+MS one pass: disguise RGB as primary, ODM aligns MS to it")
    c.add_argument("--input", default="subset_test")
    c.add_argument("--name", default="combined_rgb_primary")
    c.add_argument("--limit", type=int, default=None,
                   help="use only the first N complete captures (quick preliminary runs)")
    c.add_argument("--full", action="store_true",
                   help="full pipeline: no fast-orthophoto (dense cloud -> 2.5D mesh), DSM, "
                        "pc-quality high, GPU matcher, gps-accuracy 0.02 (COMBINED_FULL_OVERRIDES)")
    c.add_argument("--feature-quality", default=None)
    c.add_argument("--pc-quality", default=None)
    c.add_argument("--skip-band-alignment", action="store_true",
                   help="skip ODM's band alignment (requires MS pre-warped into the RGB frame)")
    c.add_argument("--prewarp", action="store_true",
                   help="prewarp MS into the RGB frame (rig.py) and feed as carriers; "
                        "implies --skip-band-alignment")
    c.add_argument("--align", choices=["feature", "ecc"], default="ecc",
                   help="--prewarp placement: 'ecc' per-band ECC (default; best on the ODM "
                        "ortho) or 'feature' SIFT stack anchor (robust per capture, ECC fallback)")
    c.add_argument("--work-px", type=int, default=900,
                   help="ECC working resolution for --prewarp --align ecc (default 900)")
    c.add_argument("--prewarp-workers", type=int, default=None,
                   help="parallel workers for --prewarp staging (default min(8, cpu))")
    c.add_argument("--hold-cameras", default=None, metavar="CAMERAS_JSON",
                   help="hold the lens at a sound run's cameras.json (ODX 3.8.8 solves it wrongly here)")
    c.add_argument("--max-concurrency", type=int, default=None,
                   help="ODX threads (default: all). Fewer threads need less memory")
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(func=cmd_combined_sfm)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
