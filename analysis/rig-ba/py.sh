#!/usr/bin/env bash
# Run on office: a script of this folder on the ODX Python (copy the folder to work/rigba_60/scripts first).   py.sh <script.py> [args]
# /w = work/rigba_60. Read only: /s = USB drive, /data = subset_test, /colmap, /band, /ortho, /odx = the reference.
set -euo pipefail
B="$HOME/Projects/OrthoGen"; W="$B/work/rigba_60"
exec flock "$B/work/.heavy.lock" docker run --rm --name "og-ba-$(basename "${1%.py}")-$$" --cpus 12 --memory "${MEM:-10g}" --memory-swap "${MEM:-10g}" --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e PYTHONPYCACHEPREFIX=/tmp/pyc -e OPENBLAS_NUM_THREADS="${BLAS:-1}" -e PYTHONPATH=/ortho/scripts:/band/scripts:/colmap/scripts \
  -v /shared/storage:/s:ro -v "$B/subset_test":/data:ro -v "$B/work/colmap_60":/colmap:ro -v "$B/work/band_60":/band:ro -v "$B/work/ortho_60":/ortho:ro \
  -v "$B/work/combined_prewarp_60_full":/odx:ro -v "$W":/w -w /w --entrypoint python3 webodm/nodeodx:gpu "/w/scripts/$@"
