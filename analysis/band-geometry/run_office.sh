#!/usr/bin/env bash
# Run on office: a script of this folder on the ODX Python. Copy the folder to work/band_60/scripts first.
#   run_office.sh <script.py> [args]
# In the container: /data = subset_test, /s = the USB drive (both read only), /w = work/band_60.
set -euo pipefail
W="$HOME/Projects/OrthoGen/work/band_60"
exec docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONPYCACHEPREFIX=/tmp/pyc -e OPENBLAS_NUM_THREADS=2 \
  -v "$HOME/Projects/OrthoGen/subset_test":/data:ro -v /shared/storage:/s:ro \
  -v "$HOME/Projects/OrthoGen/work/colmap_60":/colmap:ro \
  -v "$HOME/Projects/OrthoGen/work/combined_prewarp_60_full":/odx:ro -v "$W":/w -w /w \
  --entrypoint python3 webodm/nodeodx:gpu "/w/scripts/$@"
