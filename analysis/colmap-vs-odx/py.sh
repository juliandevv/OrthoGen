#!/usr/bin/env bash
# Run on office: one of these Python scripts on the ODX Python, with the ODX reference mounted read only.
#   py.sh <script.py> [args]
set -euo pipefail
W="${COLMAP60:-$HOME/Projects/OrthoGen/work/colmap_60}"
exec docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONPYCACHEPREFIX=/tmp/pyc \
  -e OPENBLAS_NUM_THREADS=4 \
  -v "$HOME/Projects/OrthoGen/subset_test":/data:ro \
  -v "$HOME/Projects/OrthoGen/work/combined_prewarp_60_full":/odx:ro -v "$W":/w -w /w \
  --entrypoint python3 webodm/nodeodx:gpu "/w/scripts/$@"
