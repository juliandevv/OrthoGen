#!/usr/bin/env bash
# Run on office: only ODX's camera solve, on the images already staged for a run, to see what moves the focal length.
#   odx_solve_repeat.sh <staged run> <label> <image> [extra ODX options]        -> work/ortho_60/solves/<label>/cameras.json
set -euo pipefail
W="$HOME/Projects/OrthoGen/work"; SRC="$1"; L="$2"; IMG="$3"; shift 3; P="$W/ortho_60/solves"; test ! -e "$P/$L"
mkdir -p "$P/$L"; cp -a --reflink=auto "$W/$SRC/images" "$P/$L/images"
docker run --rm --cpus 20 --memory 20g --memory-swap 20g --gpus all --name "og-solve-$L" --user "$(id -u):$(id -g)" -e HOME=/tmp -e CPL_TMPDIR=/tmp -e ODM_NONINTERACTIVE=1 -e PYTHONPYCACHEPREFIX=/tmp/pyc \
  -v "$P":/p -w /code --entrypoint python3 "$IMG" /code/run.py "$L" --project-path /p --end-with opensfm --primary-band Pan --feature-quality medium --matcher-type hamming \
  --pc-quality high --orthophoto-resolution 1.3 --gps-accuracy 0.02 --auto-boundary --dsm --dem-resolution 1.3 --skip-3dmodel --skip-band-alignment "$@" > "$P/$L.log" 2>&1 || echo "exit $?"
rm -rf "$P/$L/images" "$P/$L/opensfm/undistorted" "$P/$L/opensfm/features" "$P/$L/opensfm/matches"
python3 - "$P/$L" "$L" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]+"/opensfm/reconstruction.topocentric.json")); c = [v for k, v in r[0]["cameras"].items() if k == next(iter(r[0]["shots"].values()))["camera"]][0]
z = sorted(p["coordinates"][2] for p in r[0]["points"].values())
print(f"{sys.argv[2]:22s} models {len(r)} cameras {len(r[0]['shots'])} points {len(z)}  focal {c['focal_x']*5280:7.1f} px  k1 {c['k1']:.4f}  median ground height {z[len(z)//2]:.2f} m")
PY
