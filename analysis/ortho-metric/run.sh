#!/usr/bin/env bash
# Run on office, from the repo: a Python script on the ODX Python, at most 12 CPUs and 10 GB.
#   bash analysis/ortho-metric/run.sh <script.py> [args]
# The repo is /repo, the runs are /runs and the flight is /data, all read only. The working
# folder, where relative output paths land, is work/metric_60.
set -euo pipefail
R="$(git -C "$(dirname "$0")" rev-parse --show-toplevel 2>/dev/null || pwd)"
R="${ORTHOGEN_REPO:-$R}"
B="$HOME/Projects/OrthoGen"
mkdir -p "$B/work/metric_60"
S="$1"; shift
exec docker run --rm --cpus 12 --memory 10g --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -e PYTHONDONTWRITEBYTECODE=1 -e OPENBLAS_NUM_THREADS=1 -e GDAL_CACHEMAX=256 -e PYTHONPATH=/repo/tools:/repo \
  -v "$R":/repo:ro -v "$B/work":/runs:ro -v "$B/subset_test":/data:ro -v "$B/work/metric_60":/out -w /out \
  --entrypoint python3 webodm/nodeodx:gpu "/repo/$S" "$@"
