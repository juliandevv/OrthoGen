#!/usr/bin/env bash
# Run on office: a script of this folder on the ODX Python (copy the folder to work/ortho_60/scripts first).
#   py.sh <script.py> [args]
# /w = work/ortho_60; everything else is read only: /data = subset_test, /runs = work, /colmap, /band, /odx = the reference.
set -euo pipefail
B="$HOME/Projects/OrthoGen"
exec docker run --rm --name "og-${1%.py}" --cpus 12 --memory 14g --memory-swap 14g --user "$(id -u):$(id -g)" -e NQ -e RIG -e HOME=/tmp -e PYTHONPYCACHEPREFIX=/tmp/pyc -e OPENBLAS_NUM_THREADS=1 -e GDAL_CACHEMAX=512 \
  -v "$B/subset_test":/data:ro -v "$B/work":/runs:ro -v "$B/work/colmap_60":/colmap:ro -v "$B/work/band_60":/band:ro \
  -v "$B/work/combined_prewarp_60_full":/odx:ro -v "$B/work/ortho_60":/w -w /w \
  --entrypoint python3 webodm/nodeodx:gpu "/w/scripts/$@"
